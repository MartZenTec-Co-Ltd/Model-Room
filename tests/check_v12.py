"""Continuous scheduling, explicit moderation, GGUF lifecycle and download boundaries."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from room_conversation import run_conversation,PASS
from room_group import Member,Target,DiscussionControl
from room_llama import LocalModel,gguf_files,LlamaManager,validate_model
from room_model_downloads import download_gguf,SafeRedirect
from room_preferences import validate_preferences
from room_providers import Profile,ask_profile
from room_agents import detect_agents,LocalAgent
from room_core import RoomStore
from room_buddy import CodeBuddyClient
from room_core import ReplyError


def seats(): return tuple(Target(Member(str(i),f'AI{i}')) for i in range(3))


class ConversationTests(unittest.TestCase):
    def test_only_moderator_remaining_ends_instead_of_hanging(self):
        control=DiscussionControl()
        def call(target,*args):
            if target.member.id!='0': raise ReplyError('fixture unavailable')
            return '@AI1 please respond',{}
        result=run_conversation('topic',seats()[:2],[],False,'',control,call,lambda *args:None,
                                cooldown=.01,moderator_id='0')
        self.assertIn('不足两位',result)

    def test_continues_beyond_four_rounds_and_accepts_human_pause(self):
        control=DiscussionControl(); records=[]; messages=[]; paused=[False]
        lock=threading.Lock()
        def call(target,text,context):
            with lock: records.append((target.member.name,text,context))
            return target.member.name+' says something',{}
        def emit(kind,author,body,details):
            if kind=='line' and author.startswith('AI'):
                messages.append(body)
                if len(messages)==15: control.request_pause()
                if len(messages)>=35: control.stop()
            if kind=='phase' and body=='已暂停，等你发言':
                paused[0]=True; control.add_human('Human','NEW HUMAN REQUIREMENT',resume=True)
        result=run_conversation('topic',seats(),[],False,'',control,call,emit,cooldown=.01)
        self.assertEqual(result,'讨论已停止')
        self.assertGreaterEqual(len(messages),35)
        self.assertTrue(paused[0])
        self.assertTrue(any('NEW HUMAN REQUIREMENT' in context for _,_,context in records))
        self.assertTrue(any('AI1 says something' in context for name,_,context in records if name!='AI1'))
        self.assertTrue(all('用户明确开启了主持模式' not in text for _,text,_ in records))
        self.assertTrue(all('第 1 轮' not in text for _,text,_ in records))

    def test_moderator_is_used_only_when_explicitly_selected(self):
        control=DiscussionControl(); seen=[]
        def call(target,text,context):
            seen.append((target.member.id,'用户明确开启了主持模式' in text))
            return '@AI2 please respond' if target.member.id=='0' else 'A reply',{}
        def emit(kind,author,body,details):
            if len(seen)>=8: control.stop()
        run_conversation('topic',seats(),[],False,'',control,call,emit,cooldown=.01,moderator_id='0')
        self.assertGreaterEqual(len(seen),8)
        self.assertEqual(seen[:4],[('0',True),('2',False),('0',True),('2',False)])

    def test_no_hidden_requests_while_paused(self):
        control=DiscussionControl(); control.request_pause(); called=[]
        def run():
            run_conversation('topic',seats(),[],False,'',control,
                lambda *args:called.append(True),lambda *args:None,cooldown=.01)
        thread=threading.Thread(target=run); thread.start(); time.sleep(.15)
        self.assertEqual(called,[])
        control.stop(); thread.join(2)
        self.assertFalse(thread.is_alive())

    def test_all_silent_members_wait_for_user_instead_of_spamming(self):
        control=DiscussionControl(); count=[0]
        def call(*args): count[0]+=1; return PASS,{}
        def emit(kind,author,body,details):
            if kind=='phase' and body=='已暂停，等你发言': control.stop()
        run_conversation('topic',seats(),[],False,'',control,call,emit,cooldown=.01)
        self.assertLessEqual(count[0],4)

    def test_failed_member_isolated_and_beta_default_has_no_host(self):
        options=validate_preferences({})
        self.assertFalse(options['moderator_enabled'])
        control=DiscussionControl(); calls=[]
        def call(target,*args):
            calls.append(target.member.id)
            if target.member.id=='0': raise ValueError('fixture failure')
            return 'A useful reply',{}
        def emit(*args):
            if len(calls)>=12: control.stop()
        run_conversation('topic',seats(),[],False,'',control,call,emit,cooldown=.01)
        self.assertEqual(calls.count('0'),1)
        self.assertGreater(calls.count('1'),3)


class BuddyTests(unittest.TestCase):
    def test_headless_chat_disables_tools_and_uses_stdin(self):
        flags='--tools --disallowedTools --setting-sources --mcp-config --output-format --strict-mcp-config --no-session-persistence'
        created=[]
        class Process:
            returncode=0
            def __init__(self,command,**kwargs):
                created.append((command,kwargs,self))
                self.prompt=None
            def communicate(self,prompt,timeout):
                self.prompt=prompt
                return json.dumps({'result':'Fixture answer','usage':{'input_tokens':5}}),''
        profile=Profile('buddy','Buddy','fixture','configured',transport='codebuddy-cli')
        client=CodeBuddyClient()
        with patch('room_buddy.launcher',return_value=(('fixture',),'')),patch('room_buddy.subprocess.run') as help_call,patch('room_buddy.subprocess.Popen',Process):
            help_call.return_value=type('Result',(),{'returncode':0,'stdout':flags,'stderr':''})()
            reply=client.ask(profile,'HELLO HUMAN','PEER REFERENCE',personality='Careful reviewer')
        self.assertEqual(reply.body,'Fixture answer')
        command,kwargs,process=created[0]
        self.assertEqual(command[command.index('--tools')+1],'')
        self.assertEqual(command[command.index('--disallowedTools')+1],'*')
        self.assertEqual(command[command.index('--setting-sources')+1],'')
        self.assertIn('--strict-mcp-config',command)
        self.assertIn('--no-session-persistence',command)
        self.assertFalse(kwargs.get('shell',False))
        self.assertIn('HELLO HUMAN',process.prompt)
        self.assertIn('PEER REFERENCE',process.prompt)
        self.assertNotIn('HELLO HUMAN',command)
        client.close()

    def test_unsupported_cli_does_not_send_chat(self):
        profile=Profile('buddy','Buddy','fixture','configured',transport='codebuddy-cli')
        client=CodeBuddyClient()
        with patch('room_buddy.launcher',return_value=(('fixture',),'')),patch('room_buddy.subprocess.run') as help_call,patch('room_buddy.subprocess.Popen') as start:
            help_call.return_value=type('Result',(),{'returncode':0,'stdout':'--help only','stderr':''})()
            with self.assertRaises(ReplyError): client.ask(profile,'test','')
            start.assert_not_called()
        client.close()


class GGUFTests(unittest.TestCase):
    def test_shards_header_limits_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            directory=Path(directory)
            first=directory/'model-00001-of-00002.gguf'
            first.write_bytes(b'GGUF'+struct.pack('<IQQ',3,1,1))
            with self.assertRaises(OSError): gguf_files(first)
            second=directory/'model-00002-of-00002.gguf'; second.write_bytes(first.read_bytes())
            self.assertEqual(len(gguf_files(first)),2)
            with self.assertRaises(ValueError): gguf_files(second)
            model=LocalModel('test','Test',str(first))
            self.assertEqual(validate_model(model),48)
            with self.assertRaises(ValueError): validate_model(replace(model,context=16))
            with self.assertRaises(ValueError): validate_model(replace(model,max_tokens=8192))
            projected=directory/'mmproj-f16.gguf'; projected.write_bytes(first.read_bytes())
            with self.assertRaises(ValueError): gguf_files(projected)

    def test_model_connections_do_not_fall_back_to_unowned_http_ports(self):
        with tempfile.TemporaryDirectory() as directory:
            manager=LlamaManager(directory)
            profile=Profile('llama-absent','Local','http://127.0.0.1:1','absent',transport='llama-cpp')
            with self.assertRaises(Exception): ask_profile(profile,'x','',llama_client=manager)
            manager.close()

    def test_gguf_download_integrity_and_no_overwrite(self):
        body=b'GGUF'+struct.pack('<IQQ',3,0,0)+b'fixture'
        class Response(io.BytesIO):
            status=200
            headers={}
        item={'repo':'owner/model','revision':'a'*40,'name':'small.gguf','size':len(body),'sha256':hashlib.sha256(body).hexdigest()}
        with tempfile.TemporaryDirectory() as directory:
            with patch('room_model_downloads.open_url',return_value=Response(body)):
                path=download_gguf(item,directory)
            self.assertEqual(Path(path).read_bytes(),body)
            with self.assertRaises(ValueError): download_gguf(item,directory)
            bad={**item,'name':'bad.gguf','sha256':'0'*64}
            with patch('room_model_downloads.open_url',return_value=Response(body)):
                with self.assertRaises(ValueError): download_gguf(bad,directory)
            self.assertFalse((Path(directory)/'owner--model/bad.gguf').exists())
            with self.assertRaises(ValueError): download_gguf({**item,'name':'../../outside.gguf'},directory)

    def test_cross_host_redirect_strips_hf_token(self):
        import urllib.request
        request=urllib.request.Request('https://huggingface.co/a',headers={'Authorization':'Bearer fixture'})
        redirected=SafeRedirect().redirect_request(request,None,302,'ok',{},'https://cdn.example.invalid/a')
        self.assertFalse(redirected.has_header('Authorization'))
        with self.assertRaises(ValueError): SafeRedirect().redirect_request(request,None,302,'ok',{},'http://example.invalid/a')

    def test_desktop_detection_is_distinct_from_cli(self):
        with patch('room_agents.codex_path',return_value=None),patch('room_agents.launcher',return_value=((),'')),patch('room_agents.find_desktop',return_value='/fixture/desktop'):
            rows=detect_agents()
        self.assertEqual({row.kind for row in rows},{'codex','claude','dsh','codebuddy','workbuddy','doubao'})
        self.assertTrue(all('CLI/API' in row.status for row in rows if row.kind in {'workbuddy','doubao'}))


if __name__=='__main__': unittest.main()

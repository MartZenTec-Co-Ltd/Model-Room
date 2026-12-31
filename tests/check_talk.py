"""Ordinary messages never invoke commands or multi-member routing."""
import os,sys,time,traceback,tempfile,json,tkinter as tk
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from model_room import RoomWindow
from room_core import RoomStore
from room_providers import Profile,save_profiles
from room_group import Member,save_members,HUMAN_ONLY
from room_preferences import save_preferences
from room_home import TALK


def run(snapshot=None):
    with tempfile.TemporaryDirectory() as d:
        os.environ['MODELROOM_DATA_DIR']=d
        store=RoomStore(Path(d))
        save_preferences(store,dict(auto_detect_agents=False,language='zh-Hans',mode='light'))
        profiles=[Profile('test'+str(i),name,'http://127.0.0.1:1/v1','model'+str(i))
                  for i,name in enumerate(['写作助手','评审助手'])]
        save_profiles(store,profiles,profiles[0].id)
        save_members(store,store.rooms()[0].id,[Member(p.id,p.name,p.id,p.model) for p in profiles])
        root=tk.Tk()
        root.attributes('-alpha',0)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(''.join(traceback.format_exception(*args)))
        app=RoomWindow(root,store)
        def wait(condition):
            deadline=time.monotonic()+6
            while not condition() and time.monotonic()<deadline:
                root.update()
                time.sleep(.01)
            assert not errors,errors
            assert condition()
        try:
            home=app.shell.home
            home.modes[TALK].invoke()
            root.update()
            assert home.choice=='写作助手'
            home.select_model(HUMAN_ONLY)
            room=app.current_room
            talk=app.talk
            with patch('model_room.ask_profile',return_value=SimpleNamespace(body='收到！',details={})) as ask:
                app.work_mode.set(True)
                app.web_search.set(True)
                app.share_history.set(True)
                app.allow_edit.set(True)
                home.entry.insert('1.0','周末骑行，大家想走哪条路线？')
                home.submit()
                assert app.shell.active=='talk'
                assert app.sessions.mode(room.id)=='talk'
                app.lan.start('127.0.0.1',0)
                invite=app.lan.invite(room.id,store.latest_message(room.id))
                app.publish_room(room.id)
                def guest(action,data=None,key=''):
                    c=HTTPConnection(*app.lan.address,timeout=4)
                    try:
                        c.request('POST' if data else 'GET','/r/'+invite.token+'/'+action,
                                  json.dumps(data) if data else None,
                                  {'Content-Type':'application/json','Authorization':'Bearer '+key})
                        r=c.getresponse()
                        assert r.status==(202 if action=='messages' else 200),r.status
                        return json.loads(r.read())
                    finally: c.close()
                key=guest('join',{'name':'小林'})['session']
                guest('messages',{'text':'沿河那条吧，树荫多，路上也方便休息。'},key)
                wait(lambda:len(store.recent(room.id))==2)
                talk.entry.insert('1.0','好，那就周六早上八点在桥头集合。')
                talk.send_btn.invoke()
                root.update()
                shared=guest('state',key=key)['messages']
                assert len(shared)==2 and '周六' in shared[-1]['body']
                talk.status()
                app.lan.revoke(room.id)
                app.lan.close()
                for msg in ('/plan 保持原样','@全体 只发给群友'):
                    talk.entry.insert('1.0',msg)
                    talk.send_btn.invoke()
                    assert store.recent(room.id)[-1].body==msg
                assert not app.running and not app.agent_window and not ask.called
                assert app.composer.get('1.0','end-1c')==''
                talk.picker.current(1)
                talk.picker.event_generate('<<ComboboxSelected>>')
                root.update()
                assert talk.target.get()=='评审助手'
                for msg in ('@全体 问候','再说一次'):
                    talk.entry.insert('1.0',msg)
                    talk.send_btn.invoke()
                    wait(lambda:not app.running)
                    assert ask.call_args.args[0].name=='评审助手'
                    assert ask.call_args.args[1]==msg
                    assert '群友' not in ask.call_args.args[2] and '沿河' not in ask.call_args.args[2]
                assert '问候' in ask.call_args.args[2] and ask.call_count==2
                assert app.agent_window is None
                app.append_message(room.id,'讨论','测试讨论不应被导出')
                out=Path(d)/'chat.txt'
                with patch('model_room.filedialog.asksaveasfilename',return_value=str(out)):
                    app.download_history()
                exported=out.read_text(encoding='utf-8')
                assert '收到！' in exported and '沿河' in exported and '测试讨论不应被导出' not in exported
                talk.target.set(HUMAN_ONLY)
                talk.entry.insert('1.0','未发出的草稿')
                app.shell.switch('chat')
                assert not app.work_mode.get() and not app.discussing
                app.new_room()
                app.shell.switch('talk')
                assert not talk.text() and talk.target.get()=='评审助手'
                app.shell.show('home')
                root.update()
                assert home.choice=='评审助手'
                if snapshot: snapshot(root,'home26')
                ask.return_value=SimpleNamespace(body='可以按时间、人物和地点分组。先选一张最能代表这次旅行的照片，再用三到五张细节照串起故事。',details={})
                home.entry.insert('1.0','旅行照片太多，怎么整理成一本相册？')
                home.submit()
                wait(lambda:not app.running)
                assert ask.call_args.args[0].model=='model1'
                assert '问候' not in ask.call_args.args[2]
                if snapshot: snapshot(root,'talk26')
                talk.target.set(HUMAN_ONLY)
                talk.entry.insert('1.0','只发给朋友')
                talk.send_btn.invoke()
                assert ask.call_count==3
                app.shell.switch('auto')
                app.shell.switch('talk')
                assert talk.target.get()=='评审助手'
                app.activate_room(room)
                app.shell.switch('talk')
                assert talk.text()=='未发出的草稿' and talk.target.get()==HUMAN_ONLY
                assert not errors,errors
        finally:
            app.running=False
            app.close()
        # Reopen the same database, then remove the model and all direct connections.
        store=RoomStore(Path(d))
        root=tk.Tk()
        root.attributes('-alpha',0)
        app=RoomWindow(root,store)
        try:
            app.shell.home.set_mode(TALK)
            assert app.shell.home.choice=='评审助手'
            app.shell.switch('talk')
            assert app.talk.target.get()=='评审助手'
            # Previous versions recorded only the recipient scope, not the preference.
            from room_talk import default_target,participants
            from room_group import Target
            previous=Member('legacy-seat','曾用名字',profiles[1].id,profiles[1].model)
            legacy=store.add_room('旧版')
            save_members(store,legacy.id,[previous])
            store.add(legacy.id,'你','旧消息',(Target(previous,profiles[1]).scope,),details={'talk':True})
            store.add(legacy.id,'你','群聊',details={'talk':True})
            store.set_settings(talk_last_model='')
            assert default_target(app,participants(app))=='评审助手'
            assert '旧消息' not in store.setting('talk_last_model')
            save_profiles(store,profiles[:1],profiles[0].id)
            app.refresh_connections()
            assert app.talk.target.get()=='写作助手'
            only_cli=Profile('cli','Agent','','configured',transport='custom-cli')
            save_profiles(store,[only_cli],only_cli.id)
            app.refresh_connections()
            assert app.talk.target.get()==HUMAN_ONLY
        finally:
            app.close()
    print('PASS: human messages, guest, literal commands, single model, isolated history and drafts')


if __name__=='__main__': run()

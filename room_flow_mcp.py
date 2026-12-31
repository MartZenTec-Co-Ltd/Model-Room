"""MCP stdio bridge and single-use client. Neither endpoint has approval rights."""
import http.client
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time

VERSION='2025-03-26'
INFO={'name':'model-room','version':'2.0.0-beta.6'}
LIMIT=1024*1024
TOOLS=[
    dict(name='workflow_status',description='Get the local workflow phase only.',
         inputSchema={'type':'object','properties':{},'additionalProperties':False}),
    dict(name='workflow_draft',description='Submit a goal for local user review. Never starts or approves work.',
         inputSchema={'type':'object','properties':{'goal':{'type':'string','maxLength':16000}},
                      'required':['goal'],'additionalProperties':False})]


def bridge(name,args):
    url=os.environ.get('MODELROOM_URL','')
    token=os.environ.get('MODELROOM_TOKEN','')
    match=re.fullmatch(r'http://127\.0\.0\.1:(\d{1,5})',url)
    if not match or not token: raise ValueError('Missing local connection')
    headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'}
    http=http_client(int(match[1]))
    try:
        if name=='workflow_status' and args=={}:
            http.request('GET','/v1/status',headers=headers)
        elif name=='workflow_draft' and isinstance(args,dict) and set(args)=={'goal'} and isinstance(args['goal'],str) and args['goal'].strip():
            http.request('POST','/v1/inbox',json.dumps(dict(kind='workflow',message=args['goal']),ensure_ascii=False).encode(),headers)
        else: raise ValueError('Unknown tool or invalid arguments')
        res=http.getresponse()
        if res.status not in (200,202): raise ValueError('Local request rejected')
        return res.read(8192).decode()
    finally: http.close()


def http_client(port):
    return http.client.HTTPConnection('127.0.0.1',port,timeout=5)


def serve():
    ready=False
    while line:=sys.stdin.buffer.readline(LIMIT+1):
        if len(line)>LIMIT: break
        reply={'jsonrpc':'2.0','id':None}
        try:
            request=json.loads(line)
            if 'id' not in request: continue
            reply['id']=request['id']
            method=request['method']
            params=request.get('params',{})
            if method=='initialize':
                version=params.get('protocolVersion')
                result=dict(protocolVersion=version if version in ('2024-11-05',VERSION,'2025-06-18','2025-11-25') else VERSION,
                            capabilities={'tools':{}},serverInfo=INFO)
                ready=True
            elif method=='ping': result={}
            elif ready and method=='tools/list': result={'tools':TOOLS}
            elif ready and method=='tools/call':
                try:
                    value=bridge(params['name'],params.get('arguments',{}))
                    result=dict(content=[{'type':'text','text':value}])
                except Exception:
                    result=dict(isError=True,content=[{'type':'text','text':'Check Model Room, token and arguments.'}])
            else: reply['error']=dict(code=-32601,message='Unsupported method')
            if 'error' not in reply: reply['result']=result
        except (ValueError,TypeError,KeyError,AttributeError): reply['error']=dict(code=-32600,message='Invalid request')
        print(json.dumps(reply),flush=True)


def invoke(argv,tool,args,flow):
    """Call exactly the tool confirmed locally. Ignore server requests for client actions."""
    if not argv or not all(isinstance(s,str) for s in argv) or not Path(argv[0]).is_absolute() or not Path(argv[0]).is_file():
        raise ValueError('MCP 需要本机程序的绝对路径。')
    if Path(argv[0]).suffix.lower() in ('.bat','.cmd','.ps1') or (os.name=='nt' and Path(argv[0]).suffix.lower()!='.exe'):
        raise ValueError('请直接选择可执行程序。')
    if not isinstance(args,dict) or not tool: raise ValueError('请填写工具名与 JSON 对象。')
    env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','HOME','USERPROFILE','SYSTEMROOT','TEMP','TMP','LANG','LOCALAPPDATA','APPDATA','WINDIR'}}
    end=time.monotonic()+120
    with tempfile.TemporaryDirectory(prefix='ModelRoom-MCP-') as tmp:
        proc=subprocess.Popen(argv,cwd=tmp,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        messages=queue.Queue(32)
        def read():
            try:
                while True:
                    line=proc.stdout.readline(LIMIT+1)
                    if len(line)>LIMIT: line=b''
                    messages.put(line,timeout=1)
                    if not line: return
            except (OSError,ValueError,queue.Full): return
        threading.Thread(target=read,daemon=True).start()
        def rpc(num,method,**params):
            flow.check()
            msg=dict(jsonrpc='2.0',method=method,params=params)
            if num: msg['id']=num
            proc.stdin.write(json.dumps(msg).encode()+b'\n')
            proc.stdin.flush()
            if not num: return
            while time.monotonic()<end:
                flow.check()
                try: line=messages.get(timeout=.1)
                except queue.Empty: continue
                if not line: raise ValueError('MCP 进程退出或响应过长。')
                item=json.loads(line)
                if item.get('id')!=num or 'method' in item: continue
                if 'error' in item: raise ValueError('MCP 请求失败 · '+method)
                return item['result']
            raise ValueError('MCP 等待超时。')
        def watchdog():
            while proc.poll() is None:
                if flow.stopped.wait(.25) or time.monotonic()>end:
                    proc.kill()
                    break
        threading.Thread(target=watchdog,daemon=True).start()
        try:
            rpc(1,'initialize',protocolVersion=VERSION,capabilities={},clientInfo=INFO)
            rpc(None,'notifications/initialized')
            listing=rpc(2,'tools/list')
            if not any(t.get('name')==tool for t in listing['tools']): raise ValueError('MCP 未列出此工具。')
            result=rpc(3,'tools/call',name=tool,arguments=args)
            if result.get('isError'): raise ValueError('MCP 工具执行失败。')
            return '\n'.join(c['text'] for c in result.get('content',[]) if c.get('type')=='text')[:64000]
        finally:
            if proc.poll() is None: proc.kill()
            proc.wait()
            proc.stdin.close()
            proc.stdout.close()


if __name__=='__main__': serve()

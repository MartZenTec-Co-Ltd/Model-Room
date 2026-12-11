"""Owned llama.cpp processes, GGUF validation and private loopback connections."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import queue
import re
import secrets
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from uuid import uuid4

from room_core import ReplyError, chat_completion, _NoRedirect
from room_platform import child_environment, find_program


@dataclass(frozen=True)
class LocalModel:
    id: str
    name: str
    path: str
    context: int = 4096
    gpu_layers: int = 0
    threads: int = 4
    template: str = ''
    max_tokens: int = 512


def load_local_models(store):
    try:
        return [LocalModel(**row) for row in json.loads(store.setting('local_gguf_models','[]'))]
    except (ValueError,TypeError):
        return []


def save_local_models(store,models):
    store.set_settings(local_gguf_models=json.dumps([asdict(model) for model in models],ensure_ascii=False))


def gguf_files(path):
    path=Path(path).expanduser().resolve(strict=True)
    if path.suffix.lower()!='.gguf' or path.name.lower().startswith('mmproj'):
        raise ValueError('请选择文字模型的 GGUF，不能选择 mmproj 视觉投影文件。')
    files=[path]
    if split:=re.fullmatch(r'(.+)-(\d{5})-of-(\d{5})\.gguf',path.name,re.I):
        if split[2]!='00001':
            raise ValueError('分片模型请选择 00001 第一分片。')
        count=int(split[3])
        if not 1<=count<=1024:
            raise ValueError('GGUF 分片数量无效。')
        files=[path.with_name(f'{split[1]}-{index:05d}-of-{count:05d}.gguf') for index in range(1,count+1)]
    for part in files:
        with part.open('rb') as stream:
            header=stream.read(24)
        if len(header)!=24 or header[:4]!=b'GGUF' or struct.unpack('<I',header[4:8])[0] not in (2,3):
            raise ValueError('文件不是支持的 GGUF v2/v3 模型。')
    return files


def validate_model(model):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',model.id) or not model.name.strip() or len(model.name)>28:
        raise ValueError('模型名称或标识无效。')
    if not 512<=model.context<=131072 or not 1<=model.threads<=256 or not -1<=model.gpu_layers<=1000 or not 16<=model.max_tokens<model.context:
        raise ValueError('上下文为 512–131072，线程为 1–256，GPU 层数为 -1–1000。')
    if model.template not in {'','chatml','llama3','gemma','deepseek','phi3'}:
        raise ValueError('请选择支持的聊天模板，通常使用模型内置模板。')
    return sum(path.stat().st_size for path in gguf_files(model.path))


def available_memory():
    try:
        if os.name=='nt':
            import ctypes
            class Memory(ctypes.Structure):
                _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong),
                          *[(key,ctypes.c_ulonglong) for key in ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]]
            memory=Memory(); memory.length=ctypes.sizeof(memory)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
                return memory.total,memory.available
        return os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES'), os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_AVPHYS_PAGES')
    except (OSError,ValueError,AttributeError):
        return 0,0


def detect_llama(selected='',directory=None):
    candidates=[]
    if selected:
        candidates.append(Path(selected).expanduser())
    else:
        if found:=find_program('llama-server.exe' if os.name=='nt' else 'llama-server'):
            candidates.append(Path(found))
        if directory:
            candidates.extend(sorted((Path(directory)/'engines').glob('**/llama-server.exe' if os.name=='nt' else '**/llama-server')))
    return next((str(path.resolve()) for path in candidates if path.is_file()),'')


class LlamaManager:
    def __init__(self,directory,engine=''):
        self.directory=Path(directory)
        self.engine=engine
        self.lock=threading.RLock()
        self.instances={}
        self.events=queue.Queue()
        self.closed=False

    def states(self):
        with self.lock:
            return {key:row['state'] for key,row in self.instances.items()}

    def start(self,model):
        validate_model(model)
        engine=detect_llama(self.engine,self.directory)
        if not engine:
            raise ReplyError('未找到 llama-server，请检测、选择或下载 llama.cpp 引擎。')
        with self.lock:
            if self.closed:
                raise ReplyError('本机模型管理器已关闭。')
            if model.id in self.instances:
                raise ReplyError('该模型已启动或正在启动。')
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0)); port=listener.getsockname()[1]
            temp=tempfile.TemporaryDirectory(prefix='ModelRoom-llama-')
            key=secrets.token_urlsafe(32)
            keyfile=Path(temp.name)/'api.key'
            keyfile.write_text(key,encoding='utf-8')
            if os.name!='nt': keyfile.chmod(0o600)
            logfile=Path(temp.name)/'engine.log'
            command=[engine,'--model',str(Path(model.path).expanduser().resolve()),'--host','127.0.0.1',
                     '--port',str(port),'--alias',model.id,'--ctx-size',str(model.context),
                     '--gpu-layers',str(model.gpu_layers),'--threads',str(model.threads),'--parallel','1',
                     '--api-key-file',str(keyfile),'--no-webui']
            if model.template:
                command+=['--chat-template',model.template]
            row={'model':model,'state':'starting','port':port,'key':key,'temporary':temp,
                 'process':None,'cancel':threading.Event(),'log':logfile}
            try:
                with logfile.open('wb') as output:
                    row['process']=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=output,stderr=output,
                        cwd=temp.name,env=child_environment(),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            except OSError:
                temp.cleanup()
                raise ReplyError('无法启动 llama-server，请检查引擎及依赖文件。') from None
            self.instances[model.id]=row
            self.events.put((model.id,'starting',''))
            threading.Thread(target=self._watch,args=(model.id,row),daemon=True,name='ModelRoom-llama-watch').start()

    def _watch(self,key,row):
        deadline=time.monotonic()+300
        while not row['cancel'].wait(.25) and time.monotonic()<deadline:
            if row['process'].poll() is not None:
                break
            try:
                data=self._json(row,'/v1/models',timeout=2)
                if any(item.get('id')==row['model'].id for item in data.get('data',[])):
                    with self.lock:
                        if self.instances.get(key) is row and not row['cancel'].is_set():
                            row['state']='running'
                            self.events.put((key,'running',''))
                    while not row['cancel'].wait(.5):
                        if row['process'].poll() is not None:
                            break
                    if row['cancel'].is_set():
                        return
                    break
            except (OSError,ValueError):
                pass
        if row['cancel'].is_set():
            return
        # Keep raw engine paths/logs local; do not insert them into shared chat.
        with self.lock:
            if self.instances.get(key) is not row:
                return
            row['state']='failed'
            self.events.put((key,'failed','模型加载或进程运行失败。请检查架构支持、内存、模板和引擎日志。'))
        self._end_process(row)

    @staticmethod
    def _json(row,path,payload=None,*,timeout=30):
        request=urllib.request.Request(f'http://127.0.0.1:{row["port"]}'+path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={'Authorization':'Bearer '+row['key'],'Content-Type':'application/json'})
        with urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect()).open(request,timeout=timeout) as response:
            return json.load(response)

    def ask(self,profile,text,context,*,personality=''):
        key=profile.id.removeprefix('llama-')
        with self.lock:
            row=self.instances.get(key)
            if not row or row['state']!='running' or row['process'].poll() is not None:
                raise ReplyError('本机 GGUF 模型尚未启动，请在设置的本机模型页面启动。')
            endpoint=f'http://127.0.0.1:{row["port"]}/v1/chat/completions'
            credential=row['key']
            model=row['model']
        # Retain the latest context within this particular GGUF's real tokenizer budget.
        def tokens(content):
            result=self._json(row,'/tokenize',{'content':content,'add_special':True})
            return len(result.get('tokens',[]))
        budget=model.context-model.max_tokens-256
        base_tokens=tokens(text+personality)
        if base_tokens>=budget:
            raise ReplyError('提问或性格设定超过本机模型的上下文，请缩短内容或增加上下文配置。')
        limit=max(0,budget-base_tokens)
        if tokens(context)>limit:
            low,high=0,len(context)
            while low<high:
                middle=(low+high+1)//2
                if tokens(context[-middle:])<=limit: low=middle
                else: high=middle-1
            context=context[-low:] if low else ''
        result=chat_completion(text,context,endpoint=endpoint,speaker=profile.name,profile_id=profile.history_id,
            model=key,key=credential,options={'max_tokens':model.max_tokens},thinking='本机模型默认',personality=personality,
            request_timeout=300)
        return result

    @staticmethod
    def _end_process(row):
        process=row.get('process')
        if process is not None and process.poll() is None:
            try: process.terminate()
            except OSError: return
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=5)

    def stop(self,key):
        with self.lock:
            row=self.instances.pop(key,None)
        if row:
            row['cancel'].set()
            self._end_process(row)
            row['temporary'].cleanup()
            self.events.put((key,'stopped',''))

    def close(self):
        self.closed=True
        with self.lock: keys=list(self.instances)
        for key in keys: self.stop(key)

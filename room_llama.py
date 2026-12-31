"""Owned llama.cpp processes, GGUF validation and private loopback connections."""
from dataclasses import asdict, dataclass, replace
import http.client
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
from room_gguf_api import LocalAPI,ContextExceeded
import room_compute as compute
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
    compute: str = 'auto'
    device: str = ''


def load_local_models(store):
    try:
        rows=json.loads(store.setting('local_gguf_models','[]'))
        models=[]
        for row in rows:
            if not isinstance(row,dict): return []
            row.setdefault('compute','manual' if row.get('gpu_layers',0) else 'cpu')
            models.append(LocalModel(**row))
        return models
    except (ValueError,TypeError):
        return []


def save_local_models(store,models):
    store.set_settings(local_gguf_models=json.dumps([asdict(model) for model in models],ensure_ascii=False))


def import_gguf(store, filename):
    """Register a local file by reference, independent of engine availability."""
    path=Path(filename).expanduser().resolve(strict=True)
    split=re.fullmatch(r'(.+)-\d{5}-of-(\d{5})(\.gguf)',path.name,re.I)
    if split:
        path=path.with_name(f'{split[1]}-00001-of-{split[2]}{split[3]}')
    if not path.is_file():
        raise FileNotFoundError(2,os.strerror(2),str(path))
    parts=gguf_files(path)
    for part in parts:
        with part.open('rb') as stream:
            header=stream.read(24)
            _,_,tensors,metadata=struct.unpack('<4sIQQ',header)
            if not tensors or part.stat().st_size < 24 + 24*tensors + 13*metadata:
                raise ValueError('GGUF 文件不完整或没有模型权重。')
    models=load_local_models(store)
    if not models and json.loads(store.setting('local_gguf_models','[]')) != []:
        raise ValueError('无法读取原有模型配置，未覆盖。')
    for model in models:
        if Path(model.path).expanduser().resolve()==path:
            return models,model,'这个模型已经导入，已选中原配置。'
    # Preserve the member/profile id when a missing file was moved or re-downloaded.
    missing=[m for m in models if Path(m.path).name==path.name and not Path(m.path).exists()]
    if len(missing)==1:
        model=replace(missing[0],path=str(path))
        models=[model if m.id==model.id else m for m in models]
        status='已更新失效路径，保留原模型配置。'
    else:
        stem=(split[1] if split else path.stem).strip() or 'GGUF'
        names={m.name.casefold() for m in models}
        name=stem[:28]
        i=1
        while name.casefold() in names:
            i+=1
            suffix=f' ({i})'
            name=stem[:28-len(suffix)]+suffix
        model=LocalModel(uuid4().hex,name,str(path))
        models.append(model)
        status='已导入并保存。点击「启动模型」加载，无需登录。'
    validate_model(model)
    save_local_models(store,models)
    return models,model,status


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
        files=[path.with_name(f'{split[1]}-{index:05d}-of-{count:05d}{path.suffix}') for index in range(1,count+1)]
    for part in files:
        with part.open('rb') as stream:
            header=stream.read(24)
        if len(header)!=24 or header[:4]!=b'GGUF' or struct.unpack('<I',header[4:8])[0] not in (2,3):
            raise ValueError('文件不是支持的 GGUF v2/v3 模型。')
    return files


def validate_model(model):
    if model.compute not in compute.MODES or (model.device and not compute.DEVICE.fullmatch(model.device)):
        raise ValueError('无效的计算模式或设备。')
    if model.compute=='manual' and model.gpu_layers==0:
        raise ValueError('手动模式请设置 GPU 层数为 1–1000 或 -1。')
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
    return next((str(path.resolve()) for path in candidates if path.is_file() and (os.name=='nt' or os.access(path,os.X_OK))),'')


def _context_error(detail):
    raw=detail.lower()
    if not any(k in raw for k in (b'context size',b'context length',b'exceed_context',b'context_length_exceeded',
                                  b'context window',b'n_prompt_tokens',b'too many tokens')):
        return None
    try:
        obj=json.loads(detail)
        obj=obj.get('error',obj) if isinstance(obj,dict) else {}
        if not isinstance(obj,dict): obj={}
    except (ValueError,RecursionError):
        obj={}
    def count(key, pattern):
        n=obj.get(key)
        if type(n) is int and 0<n<10**9: return n
        match=re.search(pattern,raw)
        return int(match[1]) if match else None
    return ContextExceeded(count('n_prompt_tokens',rb'request\s*\((\d{1,9}) tokens'),
                           count('n_ctx',rb'context size\s*\((\d{1,9}) tokens'))


def _engine_error(exc, timeout):
    if isinstance(exc, urllib.error.HTTPError):
        hint = {400: '请检查上下文长度、聊天模板和引擎版本。',
                401: '本机会话已失效，请重新启动该模型。',
                503: '模型正在加载或忙碌，请稍后重试。'}.get(exc.code, '请检查本机模型状态。')
        if exc.code in (400,413,500):
            try:
                detail=exc.read(8192).lower()
                context_error=_context_error(detail)
                if context_error:
                    exc.close()
                    return context_error
                elif b'tool' in detail or b'template' in detail:
                    hint='引擎无法处理工具或聊天模板。请使用支持工具的 GGUF 及其内置模板。'
            except (OSError,http.client.HTTPException):
                pass
        exc.close()
        return ReplyError(f'本机引擎返回 HTTP {exc.code}。{hint}')
    if isinstance(getattr(exc, 'reason', exc), TimeoutError):
        return ReplyError(f'本机引擎已连续 {timeout:g} 秒没有响应。请先单独运行该模型，或缩短聊天上下文。')
    if isinstance(exc, ValueError):
        return ReplyError('本机引擎返回了无法解析的数据，请检查 llama.cpp 版本及聊天模板。')
    return ReplyError('本机引擎连接中断，请检查模型是否仍在运行和可用内存。')


def _collect_calls(pending, fragments):
    if not isinstance(fragments,list):
        raise ReplyError('本机模型返回的工具调用格式无效。')
    for pos,part in enumerate(fragments):
        if not isinstance(part,dict) or part.get('type') not in (None,'function'):
            raise ReplyError('工具类型无效。')
        index=part.get('index',pos)
        if type(index) is not int or not 0<=index<128:
            raise ReplyError('工具调用序号无效。')
        call=pending.setdefault(index,dict(id='',type='function',function=dict(name='',arguments='')))
        fn=part.get('function') or {}
        if not isinstance(fn,dict):
            raise ReplyError('工具调用缺少函数信息。')
        for dest,field,value in ((call,'id',part.get('id')),(call['function'],'name',fn.get('name')),
                                 (call['function'],'arguments',fn.get('arguments'))):
            if value is None: continue
            if not isinstance(value,str):
                raise ReplyError('工具调用片段无效。')
            if field!='arguments' and dest[field]==value: continue
            dest[field]+=value


def _validated_calls(pending, payload, finish):
    if finish not in ('tool_calls','stop'):
        raise ReplyError('工具调用未完整生成，请调高最大回复 tokens 后重试。')
    names={tool['function']['name'] for tool in payload.get('tools',[])}
    choice=payload.get('tool_choice')
    if isinstance(choice,dict):
        names.intersection_update([choice['function']['name']])
    ids=set()
    calls=[]
    for i in sorted(pending):
        call=pending[i]
        fn=call['function']
        if choice=='none' or fn['name'] not in names:
            raise ReplyError('模型请求了未声明的工具，已停止转发。')
        call['id']=call['id'] or 'call_'+uuid4().hex
        if call['id'] in ids or len(call['id'])>256:
            raise ReplyError('模型返回重复或无效的工具调用 ID。')
        ids.add(call['id'])
        try:
            if not isinstance(json.loads(fn['arguments']),dict):
                raise ValueError
        except (ValueError,RecursionError):
            raise ReplyError('工具参数不是完整的 JSON 对象，请调高最大回复 tokens 或重试。') from None
        calls.append(call)
    if not calls or (payload.get('parallel_tool_calls') is False and len(calls)>1):
        raise ReplyError('引擎返回的工具数量不符合请求。')
    return calls


def _read_completion(response, limit, on_text=None, payload=None):
    """Buffer only visible output. Never pass a broken stream to Agent actions."""
    streamed = 'text/event-stream' in response.headers.get('Content-Type', '').lower()

    def events():
        if not streamed:
            yield json.load(response)
            return
        for raw in response:
            if not raw.startswith(b'data:'):
                continue
            data = raw[5:].strip()
            if data == b'[DONE]':
                return
            if data:
                yield json.loads(data)

    meta, parts, pending = {}, [], {}
    finish = None
    reasoning = False
    for event in events():
        if not isinstance(event, dict):
            raise ValueError('invalid packet')
        if 'error' in event:
            issue=_context_error(json.dumps(event).encode())
            if issue: raise issue
            raise ReplyError('本机引擎生成失败，请检查剩余内存、上下文长度及模型模板。')
        for field in ('id', 'model', 'usage'):
            if event.get(field):
                meta[field] = event[field]
        choices = event.get('choices')
        if choices == []:  # optional usage packet
            continue
        if not isinstance(choices, list) or not isinstance(choices[0], dict):
            raise ValueError('invalid choice')
        choice = choices[0]
        finish = choice.get('finish_reason') or finish
        delta = choice.get('delta') or choice.get('message') or {}
        if not isinstance(delta, dict):
            raise ValueError('invalid message')
        reasoning |= bool(delta.get('reasoning_content') or delta.get('reasoning'))
        if delta.get('tool_calls'):
            _collect_calls(pending,delta['tool_calls'])
        text = delta.get('content')
        if text is not None:
            if not isinstance(text, str):
                raise ValueError('invalid content')
            parts.append(text)
            if text and on_text:
                on_text(text)
    if streamed and not finish:
        raise ReplyError('本机输出流提前中断，未使用不完整的回复。请检查引擎状态后重试。')
    if not isinstance(meta.get('usage', {}), dict):
        raise ValueError('invalid usage')
    answer = ''.join(parts).strip()
    if pending or finish=='tool_calls':
        calls=_validated_calls(pending,payload or {},finish)
        meta['choices']=[{'message':{'content':answer or None,'tool_calls':calls},'finish_reason':'tool_calls'}]
        return meta
    if not answer:
        if finish == 'length' or meta.get('usage', {}).get('completion_tokens') == limit:
            raise ReplyError(f'已用满 {limit} 个输出 token，仍未生成正文。请提高本机模型的输出上限或缩短问题。')
        if reasoning:
            raise ReplyError('本机模型只返回了思考内容。请检查聊天模板或更新 llama.cpp 后重试。')
        raise ReplyError('本机模型没有生成正文，请检查 GGUF 聊天模板是否与模型匹配。')
    meta['choices'] = [{'message': {'content': answer}, 'finish_reason': finish}]
    return meta


def _local_completion(endpoint, headers, payload, timeout, on_text=None):
    # Use socket inactivity, not total time to generate all tokens on a slow CPU.
    body = dict(payload, stream=True, stream_options={'include_usage': True},
                chat_template_kwargs={'enable_thinking': False}, reasoning_budget=0)
    request = urllib.request.Request(endpoint, data=json.dumps(body).encode(),
        headers={**headers, 'Content-Type': 'application/json', 'Accept': 'text/event-stream'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    start = time.monotonic()
    try:
        with opener.open(request, timeout=timeout) as response:
            result = _read_completion(response, payload['max_tokens'], on_text, payload)
            return result, response.status, response.headers.get('x-request-id'), time.monotonic()-start
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise _engine_error(exc, timeout) from None


class LlamaManager:
    def __init__(self,directory,engine=''):
        self.directory=Path(directory)
        self.engine=engine
        self.lock=threading.RLock()
        self.instances={}
        self.api=LocalAPI(_local_completion)
        self.events=queue.Queue()
        self.closed=False

    def states(self):
        with self.lock:
            return {key:row['state'] for key,row in self.instances.items()}

    def share(self, key, enabled):
        with self.lock:
            if not enabled:
                self.api.remove(key)
                return
            row=self.instances.get(key)
            if self.closed or not row or row['state']!='running' or row['process'].poll() is not None:
                raise ReplyError('请先启动并等待模型加载完成。')
            self.api.add(row)

    def start(self,model):
        validate_model(model)
        engine=detect_llama(self.engine,self.directory)
        if not engine:
            raise ReplyError('未找到 llama-server，请检测、选择或下载 llama.cpp 引擎。')
        if self.states().get(model.id)=='failed':
            self.stop(model.id)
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
                     '--threads',str(model.threads),'--parallel','1',
                     '--api-key-file',str(keyfile),'--no-webui']
            if model.template:
                command+=['--chat-template',model.template]
            row={'model':model,'state':'starting','port':port,'key':key,'temporary':temp,
                 'process':None,'cancel':threading.Event(),'log':logfile}
            self.instances[model.id]=row
            self.events.put((model.id,'starting',''))
            threading.Thread(target=self._launch,args=(model.id,row,command),daemon=True,name='ModelRoom-llama-watch').start()

    def compute_status(self,key):
        with self.lock:
            return compute.status(self.instances.get(key))

    def _launch(self,key,row,command):
        model=row['model']
        error='无法启动 llama-server，请检查引擎及依赖文件。'
        try:
            try:
                help_text,devices=compute.probe(command[0])
            except subprocess.TimeoutExpired:
                if model.compute not in ('auto','cpu'):
                    raise ReplyError('GPU 检测超时，请检查驱动。')
                help_text,devices='',()
            flags,device=compute.choose(model,help_text,devices)
            for attempt in range(2):
                with self.lock:
                    if self.instances.get(key) is not row or self.closed: return
                    row['device']=device
                    row['fallback']=bool(attempt)
                    with row['log'].open('wb') as output:
                        row['process']=subprocess.Popen(command+flags,stdin=subprocess.DEVNULL,stdout=output,stderr=output,
                            cwd=row['temporary'].name,env=child_environment(),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                if self._watch(key,row) is not False: return
                if model.compute!='auto' or not device or row['cancel'].is_set(): break
                self._end_process(row)
                flags,device=compute.choose(replace(model,compute='cpu'),help_text,())
            error='模型加载或进程运行失败。请检查架构支持、内存、模板和引擎日志。'
        except ReplyError as exc:
            error=str(exc)
        except (OSError,ValueError,subprocess.SubprocessError):
            pass
        self._failed(key,row,error)

    def _failed(self,key,row,error):
        with self.lock:
            if self.instances.get(key) is not row: return
            row['state']='failed'
            self.api.remove(key)
            self.events.put((key,'failed',error))
        self._end_process(row)

    def _watch(self,key,row):
        deadline=time.monotonic()+300
        while not row['cancel'].wait(.25) and time.monotonic()<deadline:
            if row['process'].poll() is not None:
                break
            try:
                data=self._json(row,'/v1/models',timeout=2)
                match=next((item for item in data.get('data',[]) if item.get('id')==row['model'].id),None)
                if match:
                    meta=match.get('meta')
                    capacity=meta.get('n_ctx') if isinstance(meta,dict) else None
                    stats=compute.offload_stats(row['log'])
                    if row['model'].compute in ('gpu','manual') and stats and not stats[0]:
                        raise ReplyError('GPU 未加载任何层，请减少层数或选择 CPU。')
                    with self.lock:
                        if self.instances.get(key) is row and not row['cancel'].is_set():
                            row['offload']=stats
                            if type(capacity) is int and capacity>0:
                                row['capacity']=capacity
                            row['state']='running'
                            self.events.put((key,'running',''))
                    while not row['cancel'].wait(.5):
                        if row['process'].poll() is not None:
                            break
                    if row['cancel'].is_set():
                        return
                    break
            except (OSError,ValueError,http.client.HTTPException):
                pass
        if row['cancel'].is_set():
            return
        if row['state']=='starting':
            return False
        self._failed(key,row,'模型加载或进程运行失败。请检查架构支持、内存、模板和引擎日志。')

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
            try:
                result=self._json(row,'/tokenize',{'content':content,'add_special':True},timeout=60)
                if not isinstance(result,dict) or not isinstance(result.get('tokens'),list):
                    raise ValueError('invalid token count')
                return len(result['tokens'])
            except (OSError, ValueError, http.client.HTTPException) as exc:
                raise _engine_error(exc, 60) from None
        budget=row.get('capacity',model.context)-model.max_tokens-256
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
            model=key,key=credential,options={'max_tokens':model.max_tokens},thinking='直接回答（本机）',personality=personality,
            request_timeout=600,completion_transport=_local_completion)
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
            self.api.remove(key)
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

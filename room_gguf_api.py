"""Loopback chat and function-call relay. Only the client can execute tools."""
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import secrets
import threading
import time
from uuid import uuid4

from room_core import ReplyError


class ContextExceeded(ReplyError):
    """Only return counts, never raw engine diagnostics or prompt fragments."""
    def __init__(self, requested=None, capacity=None):
        self.requested = requested
        self.capacity = capacity
        super().__init__(self.describe())

    def describe(self, reserve=0):
        text = '本机模型上下文不足。'
        if self.requested and self.capacity:
            text += f'输入 {self.requested} tokens，当前容量 {self.capacity} tokens。'
            needed = self.requested + reserve
            # Leave space for subsequent tool results as well as this completion.
            target = next((n for n in (4096,8192,16384,32768,65536,131072)
                           if n>self.capacity and n>=needed+max(1024,needed//4)),None)
            if target:
                text += f'若模型与内存允许，在「本地 API」停止模型，选择 {target} 后重启并重新共享。'
        return text+'也可减少工具或新建会话。'


class LocalAPI:
    def __init__(self, transport, port=11435):
        self.transport = transport
        self.port = port
        self._lock = threading.RLock()
        self._server = None
        self._routes = {}
        self._token = ''

    def add(self, row):
        with self._lock:
            if self._server is None:
                try:
                    server = _Server(('127.0.0.1', self.port), _Handler)
                except OSError:
                    server = _Server(('127.0.0.1', 0), _Handler)
                server.owner = self
                self._server = server
                self._token = 'mr-' + secrets.token_urlsafe(32)
                threading.Thread(target=server.serve_forever, args=(.05,), daemon=True,
                                 name='ModelRoom-GGUF-API').start()
            self._routes.setdefault(row['model'].id, (row, threading.BoundedSemaphore(1)))

    def remove(self, key):
        with self._lock:
            self._routes.pop(key, None)
            if not self._routes and self._server:
                server, self._server = self._server, None
                self._token = ''
                server.shutdown()
                server.server_close()

    def info(self):
        with self._lock:
            url = f'http://127.0.0.1:{self._server.server_port}/v1' if self._server else ''
            return url, tuple(self._routes)

    def rotate(self):
        with self._lock:
            if self._server:
                self._token = 'mr-' + secrets.token_urlsafe(32)

    def token(self):
        with self._lock:
            return self._token

    def authorize(self, server, auth):
        with self._lock:
            if server is self._server and self._token and hmac.compare_digest(
                    auth.encode(), ('Bearer ' + self._token).encode()):
                return {key: entry for key, entry in self._routes.items()
                        if entry[0]['state'] == 'running' and entry[0]['process'].poll() is None}
        return None


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        # Never print request data or tracebacks in the desktop process.
        pass


class RequestIssue(ValueError):
    """Only fixed, non-sensitive diagnostics may be sent to clients."""


def _name(value):
    if not isinstance(value,str) or not value.strip() or len(value)>256:
        raise RequestIssue('Invalid function name or tool call ID.')
    return value


def _functions(data):
    tools=data.get('tools') or []
    if data.get('functions'):
        raise RequestIssue('Use OpenAI tools instead of legacy functions.')
    if not isinstance(tools,list):
        raise RequestIssue('tools must be an array of function definitions.')
    result=[]
    names=set()
    for item in tools:
        if not isinstance(item,dict) or item.get('type')!='function' or not isinstance(item.get('function'),dict):
            raise RequestIssue('Only OpenAI function tools are supported.')
        fn=item['function']
        name=_name(fn.get('name'))
        params=fn.get('parameters',{'type':'object','properties':{}})
        if name in names or not isinstance(params,dict) or not isinstance(fn.get('description',''),str):
            raise RequestIssue('Check for duplicate tools and invalid function schemas.')
        names.add(name)
        desc=dict(name=name,parameters=params,description=fn.get('description',''))
        if type(fn.get('strict')) is bool:
            desc['strict']=fn['strict']
        result.append(dict(type='function',function=desc))
    return result,names


def _history_call(call):
    if not isinstance(call,dict) or call.get('type','function')!='function' or not isinstance(call.get('function'),dict):
        raise RequestIssue('Invalid assistant tool_calls entry.')
    fn=call['function']
    args=fn.get('arguments','{}')
    if isinstance(args,dict):
        args=json.dumps(args,ensure_ascii=False)
    if not isinstance(args,str):
        raise RequestIssue('Invalid function arguments in history.')
    return dict(id=_name(call.get('id')),type='function',function=dict(name=_name(fn.get('name')),arguments=args))


def _payload(data, model):
    messages = data.get('messages')
    if not isinstance(messages, list) or not messages:
        raise RequestIssue('messages must be a nonempty array.')
    tools,names=_functions(data)
    clean = []
    for msg in messages:
        if not isinstance(msg, dict) or msg.get('role') not in ('system','developer','assistant','user','tool'):
            raise RequestIssue('Unknown role in messages.')
        role=msg['role']
        text = msg.get('content')
        if isinstance(text, list):
            if not all(isinstance(p,dict) and p.get('type')=='text' and isinstance(p.get('text'),str) for p in text):
                raise RequestIssue('Only text content is supported. Remove images, audio or file blocks.')
            text = ''.join(p['text'] for p in text)
        entry={'role':'system' if role=='developer' else role}
        if role=='assistant' and msg.get('tool_calls'):
            if not isinstance(msg['tool_calls'],list):
                raise RequestIssue('tool_calls must be an array.')
            entry['tool_calls']=[_history_call(c) for c in msg['tool_calls']]
            if text is None: text=''
        if role=='tool':
            entry['tool_call_id']=_name(msg.get('tool_call_id'))
            if msg.get('name'): entry['name']=_name(msg['name'])
        if not isinstance(text, str):
            raise RequestIssue('Expected text content or an assistant tool call.')
        entry['content']=text
        clean.append(entry)
    limit = data.get('max_completion_tokens')
    if limit is None: limit=data.get('max_tokens')
    if limit is None: limit=model.max_tokens
    if type(limit) is not int or limit < 1 or data.get('n', 1) != 1:
        raise RequestIssue('Use a positive output token limit and n=1.')
    result = dict(model=model.id, messages=clean, max_tokens=min(limit, model.max_tokens))
    choice=data.get('tool_choice')
    if choice is None: choice='auto'
    if isinstance(choice,dict):
        fn=choice.get('function')
        if choice.get('type')!='function' or not isinstance(fn,dict) or _name(fn.get('name')) not in names:
            raise RequestIssue('tool_choice must reference a declared function.')
        choice=dict(type='function',function=dict(name=fn['name']))
    elif choice not in ('auto','none','required') or (choice=='required' and not tools):
        raise RequestIssue('Invalid tool_choice.')
    if tools:
        result.update(tools=tools,tool_choice=choice)
        if type(data.get('parallel_tool_calls')) is bool:
            result['parallel_tool_calls']=data['parallel_tool_calls']
    for field, maximum in [('temperature', 2), ('top_p', 1)]:
        value = data.get(field)
        if value is not None:
            if type(value) not in (float, int) or not 0 <= value <= maximum or not math.isfinite(value):
                raise RequestIssue('Use temperature 0–2 and top_p 0–1.')
            result[field] = value
    stop = data.get('stop')
    if stop is not None:
        if isinstance(stop, str):
            stop = [stop]
        if not isinstance(stop, list) or len(stop)>4 or not all(isinstance(s,str) and s for s in stop):
            raise RequestIssue('Use at most four nonempty stop strings.')
        result['stop'] = stop
    return result


class _Handler(BaseHTTPRequestHandler):
    server_version = 'ModelRoom'
    sys_version = ''

    def setup(self):
        super().setup()
        self.connection.settimeout(15)
        self.streaming = False

    def log_message(self, *args):
        pass

    def headers_for(self, status, mime, size=None):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        if size is not None:
            self.send_header('Content-Length', str(size))
        self.end_headers()

    def reply(self, value, status=200):
        body = json.dumps(value).encode()
        self.headers_for(status, 'application/json', len(body))
        self.wfile.write(body)

    def event(self, value):
        self.wfile.write(b'data: ' + json.dumps(value).encode() + b'\n\n')

    def fail(self, status, msg):
        data = {'error': {'message': msg, 'type': 'local_api_error', 'code': status}}
        if self.streaming:
            self.event(data)
        else:
            self.reply(data, status)

    def routes(self):
        if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}' or 'Origin' in self.headers:
            return None
        return self.server.owner.authorize(self.server, self.headers.get('Authorization',''))

    def do_GET(self):
        routes = self.routes()
        if routes is None:
            return self.fail(401, 'Use the loopback URL and a valid Bearer key.')
        if self.path != '/v1/models':
            return self.fail(404, 'Unknown endpoint.')
        self.reply({'object':'list', 'data':[dict(id=k, object='model', created=0, owned_by='local',
                     name=row['model'].name, context_length=row.get('capacity',row['model'].context),
                     max_output_tokens=row['model'].max_tokens) for k,(row,_) in routes.items()]})

    def do_POST(self):
        if self.routes() is None:
            return self.fail(401, 'Use the loopback URL and a valid Bearer key.')
        if self.path != '/v1/chat/completions':
            return self.fail(404, 'Unknown endpoint.')
        if 'Transfer-Encoding' in self.headers or len(self.headers.get_all('Content-Length', [])) != 1:
            return self.fail(411, 'Content-Length required.')
        try:
            size = int(self.headers['Content-Length'])
            if not 0 < size <= 1048576:
                return self.fail(413, 'JSON body must be 1 to 1048576 bytes.')
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not isinstance(data.get('model'), str):
                raise ValueError
            model_id = data['model']
            routes = self.routes()
            if routes is None:
                return self.fail(401, 'API key expired.')
            if model_id not in routes:
                return self.fail(404, 'Model not shared. Check /v1/models.')
            route = routes[model_id]
            row, slot = route
            payload = _payload(data, row['model'])
            stream = data.get('stream', False)
            options = data.get('stream_options') or {}
            if type(stream) is not bool or not isinstance(options, dict):
                raise ValueError
        except RequestIssue as exc:
            return self.fail(400, str(exc))
        except (ValueError, TypeError, RecursionError):
            return self.fail(400, 'Invalid JSON, model ID or stream options.')
        if not slot.acquire(blocking=False):
            return self.fail(429, 'This model is busy. Retry later.')
        try:
            meta = dict(id='chatcmpl-' + uuid4().hex, created=int(time.time()), model=model_id,
                        object='chat.completion.chunk' if stream else 'chat.completion')

            def check():
                if (self.routes() or {}).get(model_id) is not route:
                    raise ReplyError('Model or key revoked.')

            def chunk(delta, finish=None):
                check()
                if not self.streaming:
                    self.streaming = True
                    self.headers_for(200, 'text/event-stream; charset=utf-8')
                    self.event(dict(meta, choices=[dict(index=0, delta={'role':'assistant'}, finish_reason=None)]))
                self.event(dict(meta, choices=[dict(index=0, delta=delta, finish_reason=finish)]))

            check()
            result, *_ = self.server.owner.transport(
                f'http://127.0.0.1:{row["port"]}/v1/chat/completions',
                {'Authorization':'Bearer ' + row['key']}, payload,
                1800 if row.get('capacity',row['model'].context)>=16384 else 600,
                (lambda text: chunk({'content':text})) if stream else None)
            check()
            choice = result['choices'][0]
            calls = choice['message'].get('tool_calls', [])
            finish = choice.get('finish_reason') or 'stop'
            usage = {k:v for k,v in result.get('usage', {}).items()
                     if k in ('prompt_tokens','completion_tokens','total_tokens') and type(v) is int}
            if stream:
                if calls:
                    chunk({'tool_calls':[dict(call,index=i) for i,call in enumerate(calls)]})
                chunk({}, finish)
                if options.get('include_usage'):
                    self.event(dict(meta, choices=[], usage=usage))
                self.wfile.write(b'data: [DONE]\n\n')
            else:
                msg = dict(role='assistant', content=choice['message']['content'])
                if calls:
                    msg['tool_calls']=calls
                self.reply(dict(meta, choices=[dict(index=0, message=msg, finish_reason=finish)], usage=usage))
        except ContextExceeded as exc:
            problem = {'message':exc.describe(payload['max_tokens']), 'type':'invalid_request_error',
                       'code':'context_length_exceeded', 'param':'messages'}
            if exc.requested: problem['n_prompt_tokens']=exc.requested
            if exc.capacity: problem['n_ctx']=exc.capacity
            if self.streaming:
                self.event({'error':problem})
            else:
                self.reply({'error':problem},400)
        except ReplyError as exc:
            self.fail(502, str(exc))
        finally:
            slot.release()

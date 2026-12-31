"""Loopback-only private inbox. Remote callers can submit drafts, never approve tools."""
import hmac,json,queue,secrets,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from room_version import VERSION

class Interop:
    workflow='idle'
    def __init__(self): self.server=None; self.token=''; self.inbox=queue.Queue(maxsize=32)
    def start(self):
        if self.server: return
        owner=self; self.token=secrets.token_urlsafe(32)
        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                super().setup(); self.connection.settimeout(3)
            def log_message(self,*args): pass
            def reply(self,status,value):
                body=json.dumps(value,ensure_ascii=False).encode()
                self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8')
                self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body)
            def authorized(self):
                if not owner.server: return False
                expected=f'127.0.0.1:{owner.server.server_port}'
                return (self.headers.get('Host')==expected and not self.headers.get('Origin') and hmac.compare_digest(self.headers.get('Authorization','').encode(),'Bearer '.encode()+owner.token.encode()))
            def do_GET(self):
                if not self.authorized(): self.reply(403,{'error':'forbidden'}); return
                if self.path=='/v1/status': self.reply(200,{'application':'Model Room','version':VERSION,'scope':'local draft inbox','can_approve':False,'workflow':owner.workflow})
                else: self.reply(404,{'error':'not found'})
            def do_POST(self):
                if not self.authorized(): self.reply(403,{'error':'forbidden'}); return
                if self.path!='/v1/inbox': self.reply(404,{'error':'not found'}); return
                try:
                    length=int(self.headers.get('Content-Length','0'))
                    if not 1<=length<=64000: raise ValueError()
                    value=json.loads(self.rfile.read(length)); message=value['message']; kind=value.get('kind','message')
                    if not isinstance(message,str) or not 1<=len(message)<=16000 or kind not in {'message','task','workflow'}: raise ValueError()
                    owner.inbox.put_nowait({'kind':kind,'message':message})
                except queue.Full: self.reply(429,{'error':'inbox full'}); return
                except (ValueError,KeyError,TypeError): self.reply(400,{'error':'invalid draft'}); return
                self.reply(202,{'accepted':True,'requires_local_user':True})
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.daemon_threads=True
        threading.Thread(target=self.server.serve_forever,daemon=True,name='ModelRoom-private-inbox').start()
    def connection(self):
        return {'base_url':f'http://127.0.0.1:{self.server.server_port}','token':self.token} if self.server else {}
    def close(self):
        server=self.server; self.token=''
        if server: server.shutdown(); server.server_close()
        self.server=None
        while not self.inbox.empty():
            try: self.inbox.get_nowait()
            except queue.Empty: break

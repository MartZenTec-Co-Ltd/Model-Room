"""Run a full two-member desktop session against local OpenAI-compatible fixtures."""
import json,os,sys,threading,tempfile,time,tkinter as tk,traceback
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from room_providers import Profile,save_profiles
from room_group import Member,save_members,ALL_MEMBERS
from room_core import RoomStore
from room_preferences import save_preferences
from model_room import RoomWindow
from room_locale import LANGUAGES

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        message=payload['messages'][-1]['content']
        name=payload['model']
        if 'Decide how best' in message:
            obj={'mode':'answer','answer':'你好！'} if '问好' in message else {
                'mode':'team','jobs':[{'member':0,'task':'整理季度业务亮点'},{'member':1,'task':'复核数据口径，提出风险提示'}]}
        elif 'Produce a concrete contribution' in message:
            obj={'note':name+' result'}
        else:
            assert 'writer result' in message and 'reviewer result' in message
            obj={'answer':'已整理汇报提纲。建议按目标、进度和风险三部分展开，提交前请补充实际数据。',
                 'actions':[dict(tool='write_file',arguments=dict(path='brief.md',content='# 季度汇报\n\n1. 目标与关键指标\n2. 进度与差距\n3. 风险与下一步'))]}
        data=json.dumps({'choices':[{'message':{'content':json.dumps(obj,ensure_ascii=False)},'finish_reason':'stop'}]}).encode()
        self.send_response(200)
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

def run(snapshot=None):
    with tempfile.TemporaryDirectory() as d,ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        path=Path(d)
        os.environ['MODELROOM_DATA_DIR']=d
        store=RoomStore(path)
        save_preferences(store,dict(auto_detect_agents=False,language='zh-Hans',mode='light'))
        base='http://127.0.0.1:'+str(server.server_port)+'/v1'
        profiles=[Profile('fixture'+str(i),name,base,model) for i,(name,model) in enumerate([('写作助手','writer'),('评审助手','reviewer')])]
        save_profiles(store,profiles,profiles[0].id)
        save_members(store,store.rooms()[0].id,[Member(p.id,p.name,p.id,p.model) for p in profiles])
        root=tk.Tk()
        root.attributes('-alpha',0)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(''.join(traceback.format_exception(*args)))
        app=RoomWindow(root,store)
        def settle(panel):
            deadline=time.monotonic()+10
            while panel.stage=='working' and time.monotonic()<deadline:
                root.update()
                time.sleep(.015)
            root.update()
            assert not errors,errors
            assert panel.stage!='working',panel.log.get('1.0','end')
        try:
            home=app.shell.home
            assert home.mode==3
            root.update()
            if snapshot: snapshot(root,'home24')
            home.entry.insert('1.0','帮我做季度汇报，让两个模型分工整理并输出 Markdown')
            home.submit()
            panel=app.shell.auto_panel
            settle(panel)
            assert panel.stage=='review',panel.log.get('1.0','end')
            assert not home.content().strip()
            assert panel.approve.instate(['disabled'])
            if snapshot: snapshot(root,'auto24')
            with patch('room_auto_ui.filedialog.askdirectory',return_value=d):
                panel.folder.invoke()
                panel.folder.invoke()
            root.update()
            assert not (path/'brief.md').exists()
            assert panel.approve.instate(['!disabled']) and panel.approve.winfo_ismapped()
            assert not errors, errors
            assert panel.log.get('1.0','end').count('交付预览')==1, repr(panel.log.get('1.0','end'))
            assert '\n交付预览\n' in panel.log.get('1.0','end')
            panel.reject.invoke()
            assert not app.running and not (path/'brief.md').exists()
            panel.send_btn.invoke()
            settle(panel)
            panel.staging=d
            panel.preview()
            panel.approve.invoke()
            assert '季度汇报' in (path/'brief.md').read_text(encoding='utf8')
            assert not app.running and panel.stage=='idle'
            panel.entry.insert('1.0','问好')
            panel.send_btn.invoke()
            settle(panel)
            assert panel.stage=='idle' and '你好！' in panel.log.get('1.0','end')
            assert store.db.execute('select count(*) from auto_turns').fetchone()[0]==2
            assert not store.recent(app.current_room.id)
            app.shell.show('home')
            home.set_mode(2)
            home.entry.insert('1.0','请讨论')
            home.submit()
            root.update()
            assert app.recipient.get()==ALL_MEMBERS and app.shell.active=='chat' and not app.running
            if snapshot: snapshot(root,'chat24')
            app.new_room()
            assert home.mode==3
            for lang in LANGUAGES:
                app.apply_preferences({**app.preferences,'language':lang,'mode':'dark'})
                app.shell.show('auto')
                root.geometry('1050x740')
                root.update()
                panel=app.shell.auto_panel
                for w in [panel.entry,panel.send_btn,*app.shell.switches.values()]:
                    assert w.winfo_ismapped() and w.winfo_width()>=w.winfo_reqwidth(),(lang,w)
            assert not errors,errors
        finally:
            app.running=False
            app.close()
            server.shutdown()
    print('PASS: Auto mode, loopback team, return, commit, direct answer, model discussion and five languages')

if __name__=='__main__': run()

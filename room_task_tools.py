"""Local-admin tool broker. Preparing a request never executes it."""
from dataclasses import dataclass
import difflib,hashlib,json,os,stat,subprocess,tempfile,threading,time
from pathlib import Path
import urllib.request
from urllib.parse import urlsplit
from uuid import uuid4
from room_platform import child_environment

class ToolError(ValueError): pass
TOOLS=('list_files','read_file','write_file','run_command','fetch_url','search_skills','install_skill','create_folder','create_presentation','open_file','capture_screen','create_document','desktop_inspect','desktop_action')
BLOCKED={'.git','.svn','.ssh','.aws','.codex','keys','runtime','node_modules','__pycache__'}
MAX_BYTES=256*1024

def digest(value): return hashlib.sha256(value).hexdigest()

@dataclass(frozen=True)
class Proposal:
    id:str
    tool:str
    arguments:str
    preview:str
    before:str=''

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None

class ToolBroker:
    def __init__(self,workspace,audit_dir,*,read_only=False,desktop_target=None,skill_dir=None):
        self.skill_dir=Path(skill_dir) if skill_dir else None
        self.root=Path(workspace).expanduser().resolve(strict=True)
        if not self.root.is_dir(): raise ToolError('请选择有效项目目录。')
        self.audit_dir=Path(audit_dir); self.audit_dir.mkdir(parents=True,exist_ok=True)
        self.audit=self.audit_dir/(uuid4().hex+'.jsonl')
        self.requests={}; self.lock=threading.Lock(); self.process=None; self.read_only=read_only; self.desktop_target=desktop_target

    def path(self,value,*,directory=False):
        if not isinstance(value,str) or not value or '\x00' in value: raise ToolError('路径无效。')
        relative=Path(value)
        if relative.is_absolute() or relative.drive or '..' in relative.parts or ':' in value: raise ToolError('只能使用项目内相对路径。')
        if any(p.lower() in BLOCKED or p.lower().startswith('.env') or p.lower().endswith(('.key','.pem')) for p in relative.parts):
            raise ToolError('这个目录或敏感文件不提供给 Agent 工具。')
        candidate=self.root/relative
        current=self.root
        for part in relative.parts:
            current=current/part
            if current.exists() or current.is_symlink():
                info=current.lstat()
                if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:
                    raise ToolError('不允许通过符号链接或重解析点访问文件。')
                if current.is_file() and info.st_nlink>1: raise ToolError('不允许修改或读取硬链接文件。')
        if not candidate.resolve().is_relative_to(self.root): raise ToolError('路径超出项目目录。')
        return candidate

    def bytes(self,path):
        if path.stat().st_size>MAX_BYTES: raise ToolError('单个文字文件上限 256 KB。')
        value=path.read_bytes()
        if b'\x00' in value: raise ToolError('仅支持 UTF-8 文字文件。')
        value.decode('utf-8-sig')
        return value

    def prepare(self,action):
        # Canonical JSON disconnects the reviewed proposal from mutable model output.
        if not isinstance(action,dict): raise ToolError('工具操作须为 JSON 对象。')
        tool=action.get('tool'); args=action.get('arguments',{})
        if tool not in TOOLS or not isinstance(args,dict): raise ToolError('未知工具或参数格式。')
        if self.read_only and tool not in {'read_file','list_files','fetch_url','search_skills'}: raise ToolError('计划模式禁止修改、命令与桌面操作。')
        args=json.loads(json.dumps(args,ensure_ascii=False)); before=''
        if tool=='search_skills':
            query=args.get('query','')
            if not isinstance(query,str) or not 2<=len(query.strip())<=120: raise ToolError('技能检索内容须为 2–120 字。')
            args={'query':query.strip()}; preview='SEARCH SKILLS on GitHub\n'+query+'\n查询内容将发送到 GitHub。'
        elif tool=='install_skill':
            from room_skill_catalog import parse_skill
            text=args.get('content'); source=args.get('source')
            if not isinstance(source,str) or not source.startswith('https://') or len(source)>1008: raise ToolError('请提供 HTTPS 技能来源。')
            skill=parse_skill(text); args={'content':text,'source':source}
            preview='INSTALL DECLARATIVE SKILL\n模型提供的来源（未验证）: '+source+'\nSHA-256: '+digest(text.encode('utf-8'))+'\n完整内容:\n'+text+'\n技能只作为参考，不自动授予权限或运行脚本。'
            if self.skill_dir:
                args['directory']=str(self.skill_dir)
                preview='Skills → '+str(self.skill_dir)+'\n'+preview
        elif tool in {'desktop_inspect','desktop_action'}:
            if not self.desktop_target: raise ToolError('请由本机用户先选择目标窗口。')
            from room_desktop import verify,control
            target=verify(self.desktop_target)
            if tool=='desktop_inspect':
                args={}; preview='INSPECT '+target['title']+'\n将列出标准控件的名称、输入框标识与尺寸并提供给模型。'
            elif args.get('action')=='type_message':
                from room_input import normalize,fields
                from room_locale import tr
                submit=args.get('submit','fill')
                if submit not in ('fill','enter','ctrl_enter'): raise ToolError('Invalid shortcut')
                rows=[r for r in fields(target) if r['id']==args.get('field')]
                if len(rows)!=1: raise ToolError(tr('输入框已变化，请重新检测。'))
                args=dict(action='type_message',target=dict(target),field=rows[0]['id'],submit=submit,text=normalize(args.get('text')))
                label=tr('仅填入') if submit=='fill' else tr('填入并发送')+' · '+{'enter':'Enter','ctrl_enter':'Ctrl + Enter'}[submit]
                preview=label+'\n'+target['title']+' · PID '+str(target['pid'])+'\n'+json.dumps(rows[0],ensure_ascii=False)+'\n\n'+args['text']
            else:
                if args.get('action') not in {'click','set_text'} or type(args.get('control')) is not int or not isinstance(args.get('class'),str) or not isinstance(args.get('label',''),str): raise ToolError('桌面操作参数无效。')
                row=control(target,args['control'],args['class'],args.get('label',''))
                if args['action']=='set_text' and (not isinstance(args.get('text'),str) or len(args['text'])>4000): raise ToolError('输入文字上限 4,000 字。')
                preview='DESKTOP '+args['action']+'\n窗口: '+target['title']+'\n控件: '+json.dumps(row,ensure_ascii=False)+'\n完整参数: '+json.dumps(args,ensure_ascii=False,indent=2)+'\n目标程序可能保存、发送或修改数据；请检查后核准。'
        elif tool in {'create_folder','create_presentation','open_file','capture_screen','create_document'}:
            path=self.path(args.get('path',''))
            if tool in {'create_presentation','capture_screen','create_folder','create_document'} and path.exists(): raise ToolError('目标已存在，请使用新名称。')
            if not path.parent.is_dir(): raise ToolError('父目录不存在。')
            if tool=='create_document':
                from room_document import validate
                title,paragraphs=validate(args)
                if path.suffix.lower()!='.docx': raise ToolError('Word 文档须使用 .docx。')
                preview='CREATE DOCX '+str(path)+'\n'+json.dumps({'title':title,'paragraphs':paragraphs},ensure_ascii=False,indent=2)
            elif tool=='create_presentation':
                from room_presentation import validate
                slides=validate(args)
                if path.suffix.lower()!='.pptx': raise ToolError('演示文件须使用 .pptx。')
                preview='CREATE PPTX '+str(path)+'\n'+json.dumps(slides,ensure_ascii=False,indent=2)
            elif tool=='capture_screen':
                if path.suffix.lower()!='.png': raise ToolError('截图须保存为 .png。')
                preview='SCREENSHOT '+str(path)+'\n将截取当前整个桌面；可能含私密内容。图片只保存本地，不自动发送给模型。'
            elif tool=='open_file':
                if not path.is_file() or path.suffix.lower() not in {'.pptx','.docx','.pdf','.txt','.md','.png','.jpg'}: raise ToolError('仅可打开常见文档或图片。')
                preview='OPEN '+str(path)+'\n使用本机默认应用；需要安装相应软件。'
            else: preview='CREATE FOLDER '+str(path)
        elif tool in {'read_file','write_file','list_files'}:
            path=self.path(args.get('path','.'))
            if tool=='write_file':
                content=args.get('content')
                if not isinstance(content,str) or len(content.encode('utf-8'))>MAX_BYTES: raise ToolError('写入内容上限 256 KB。')
                if not path.parent.is_dir(): raise ToolError('父目录不存在，请先由用户创建目录。')
                old=self.bytes(path) if path.exists() else None
                before=digest(old) if old is not None else 'absent'
                previous=old.decode('utf-8-sig') if old is not None else ''
                patch=''.join(difflib.unified_diff(previous.splitlines(True),content.splitlines(True),fromfile=args['path'],tofile=args['path']))
                preview='WRITE '+str(path)+'\n\n'+(patch or '(内容不变)')
            elif tool=='read_file':
                if not path.is_file(): raise ToolError('文件不存在。')
                before=digest(self.bytes(path))
                preview='READ '+str(path)+'\n文件内容将发送给你选择的任务模型。'
            else:
                if not path.is_dir(): raise ToolError('目录不存在。')
                preview='LIST '+str(path)+'\n仅列出这一层最多 100 项，名称会发送给任务模型。'
        elif tool=='run_command':
            argv=args.get('argv'); timeout=args.get('timeout',60)
            if not isinstance(argv,list) or not argv or len(argv)>64 or not all(isinstance(a,str) and '\x00' not in a for a in argv): raise ToolError('命令须为字符串参数数组。')
            if type(timeout) is not int or not 1<=timeout<=120: raise ToolError('命令超时为 1–120 秒。')
            args={'argv':argv,'timeout':timeout}
            preview='COMMAND\n'+json.dumps(args,ensure_ascii=False,indent=2)+'\n工作目录：'+str(self.root)+'\n此命令具有你的本机账号权限，可能访问项目以外的文件及网络；请完整检查参数。'
        else:
            url=args.get('url',''); parts=urlsplit(url)
            if parts.scheme!='https' or not parts.hostname or parts.username or parts.password or parts.fragment: raise ToolError('仅支持不含账号、密码和片段的 HTTPS URL。')
            args={'url':url}
            preview='NETWORK GET\n'+url+'\n目标主机：'+parts.hostname+'\n不发送账号密钥，不跟随重定向。回复最多 256 KB，将发送给任务模型。'
        proposal=Proposal(uuid4().hex,tool,json.dumps(args,ensure_ascii=False,sort_keys=True),preview,before)
        with self.lock: self.requests[proposal.id]=proposal
        return proposal

    def record(self,p,status):
        row={'time':time.time(),'id':p.id,'tool':p.tool,'arguments_sha256':digest(p.arguments.encode()),'status':status}
        with self.audit.open('a',encoding='utf-8') as f: f.write(json.dumps(row)+'\n')

    def reject(self,proposal):
        with self.lock: stored=self.requests.pop(proposal.id,None)
        if stored!=proposal: raise ToolError('核准请求已过期。')
        self.record(proposal,'rejected')

    def execute(self,proposal,*,approved=False,stopped=None):
        with self.lock: stored=self.requests.pop(proposal.id,None)
        if stored!=proposal: raise ToolError('核准请求已过期或已执行。')
        if not approved or (stopped and stopped.is_set()):
            self.record(proposal,'denied'); raise ToolError('本机用户未核准，操作未执行。')
        args=json.loads(proposal.arguments); tool=proposal.tool
        if self.read_only and tool not in {'read_file','list_files','fetch_url','search_skills'}: raise ToolError('计划模式禁止执行此工具。')
        try:
            if tool=='search_skills':
                from room_skill_catalog import search
                result={'candidates':search(args['query'])}
            elif tool=='install_skill':
                from room_core import data_dir
                from room_skill_catalog import install
                result=install(args.get('directory',data_dir()/'skills'),args['content'],args['source'])
            elif tool in {'desktop_inspect','desktop_action'}:
                from room_desktop import inspect,act
                if stopped and stopped.is_set(): raise ToolError('任务已停止。')
                if tool=='desktop_inspect':
                    result=inspect(self.desktop_target)
                    if os.name=='nt':
                        from room_input import fields
                        try: result['editors']=fields(self.desktop_target)
                        except (OSError,ValueError): result['editors']=[]
                elif args.get('action')=='type_message':
                    from room_input import invoke
                    if args['target']!=self.desktop_target: raise ToolError('窗口已变化或最小化，请重新选择。')
                    result=invoke(args['target'],args['submit'],args['field'],args['text'],stopped)
                    result['note']='Input verified. Delivery and remote execution unconfirmed. Do not retry.'
                else: result=act(self.desktop_target,args)
            elif tool in {'create_folder','create_presentation','open_file','capture_screen','create_document'}:
                path=self.path(args['path'])
                if tool=='open_file':
                    if os.name=='nt': os.startfile(str(path))
                    else: subprocess.Popen(['open' if __import__('sys').platform=='darwin' else 'xdg-open',str(path)],env=child_environment())
                    result={'opened':args['path'],'application':'system association'}
                else:
                    if path.exists(): raise ToolError('目标已存在，请重新提案。')
                    if tool=='create_folder': path.mkdir(); result={'created':args['path']}
                    else:
                        fd,name=tempfile.mkstemp(suffix=path.suffix,dir=path.parent); os.close(fd)
                        try:
                            if tool=='create_document':
                                from room_document import create_docx
                                create_docx(name,args)
                            elif tool=='create_presentation':
                                from room_presentation import create_pptx
                                create_pptx(name,args)
                            else:
                                from PIL import ImageGrab
                                ImageGrab.grab().save(name,'PNG')
                            self.path(args['path'])
                            if path.exists() or (stopped and stopped.is_set()): raise ToolError('目标改变或任务已停止。')
                            os.rename(name,path)
                        finally:
                            if os.path.exists(name): os.unlink(name)
                        result={'created':args['path'],'format':path.suffix,'bytes':path.stat().st_size}
            elif tool in {'write_file','read_file','list_files'}:
                path=self.path(args.get('path','.'))
                if tool=='write_file':
                    old=self.bytes(path) if path.exists() else None
                    if (digest(old) if old is not None else 'absent')!=proposal.before: raise ToolError('文件已在核准期间改变，请重新提案。')
                    fd,name=tempfile.mkstemp(prefix='.modelroom-',dir=path.parent)
                    try:
                        with os.fdopen(fd,'wb') as f: f.write(args['content'].encode('utf-8'))
                        if old is not None: os.chmod(name,stat.S_IMODE(path.stat().st_mode))
                        self.path(args['path'])
                        now=self.bytes(path) if path.exists() else None
                        if (digest(now) if now is not None else 'absent')!=proposal.before: raise ToolError('文件已改变，请重新提案。')
                        if stopped and stopped.is_set(): raise ToolError('任务已停止，修改未提交。')
                        os.replace(name,path)
                    finally:
                        if os.path.exists(name): os.unlink(name)
                    result={'written':args['path'],'sha256':digest(args['content'].encode())}
                elif tool=='read_file':
                    body=self.bytes(path)
                    if digest(body)!=proposal.before: raise ToolError('文件已在核准期间改变，请重新申请读取。')
                    result={'path':args['path'],'content':body.decode('utf-8-sig')}
                else:
                    result={'entries':sorted(p.name+('/' if p.is_dir() else '') for p in path.iterdir() if not p.name.startswith('.') and p.name.lower() not in BLOCKED)[:100]}
            elif tool=='run_command':
                argv=args['argv']
                if os.name=='nt' and Path(argv[0]).suffix.lower() in {'.cmd','.bat'}: raise ToolError('请显式选择原生可执行程序；不隐式调用命令包装脚本。')
                env=child_environment()
                for key in list(env):
                    if any(s in key.upper() for s in ('TOKEN','SECRET','PASSWORD','API_KEY')): env.pop(key,None)
                with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
                    with self.lock:
                        if stopped and stopped.is_set(): raise ToolError('任务已停止。')
                        self.process=subprocess.Popen(argv,cwd=self.root,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),start_new_session=os.name!='nt')
                        process=self.process
                    try:
                        deadline=time.monotonic()+args['timeout']
                        while process.poll() is None:
                            if (stopped and stopped.wait(.05)) or time.monotonic()>deadline:
                                self.cancel(); raise ToolError('命令已停止或超时；已完成的操作不会自动撤销。')
                            if stopped is None: time.sleep(.05)
                        out.seek(0); err.seek(0)
                        result={'exit_code':process.returncode,'stdout':out.read(32000).decode('utf-8',errors='replace'),'stderr':err.read(16000).decode('utf-8',errors='replace')}
                    finally:
                        if process.poll() is None: self.cancel()
                        with self.lock: self.process=None
            else:
                request=urllib.request.Request(args['url'],headers={'User-Agent':'ModelRoom-Agent-Beta'})
                with urllib.request.build_opener(NoRedirect()).open(request,timeout=15) as response:
                    body=response.read(MAX_BYTES+1)
                    result={'url':args['url'],'status':response.status,'truncated':len(body)>MAX_BYTES,'text':body[:MAX_BYTES].decode('utf-8',errors='replace')}
            self.record(proposal,'executed'); return result
        except Exception:
            self.record(proposal,'failed'); raise

    def cancel(self):
        with self.lock: process=self.process
        if process and process.poll() is None:
            if os.name=='nt':
                subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=8)
            else:
                import signal
                try: os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError: pass

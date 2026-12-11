"""Manual local-agent form, independent of auto-discovery."""
import json
import tkinter as tk
from tkinter import ttk,filedialog
from uuid import uuid4
from room_locale import tr,EnumCombo
from room_agents import LocalAgent,launcher
from room_providers import Profile,save_profiles
from room_core import ReplyError
from room_custom_agent import configuration

KINDS={'Codex':'codex','Claude Code':'claude','DeepSeek Harness':'dsh','CodeBuddy CLI':'codebuddy','自定义 CLI':'custom'}

def open_editor(owner):
    if owner.busy or owner.room.running: return
    window=tk.Toplevel(owner.window); window.title(tr('手动添加 / 编辑 Agent')); window.transient(owner.window.winfo_toplevel())
    window.geometry('640x620'); window.minsize(580,580)
    panel=ttk.Frame(window,padding=16); panel.pack(fill='both',expand=True)
    current=owner.current if owner.current.transport=='custom-cli' else None
    kind=tk.StringVar(value='自定义 CLI' if current else 'Claude Code')
    name=tk.StringVar(value=current.name if current else '')
    path=tk.StringVar(value=current.base if current else '')
    model=tk.StringVar(value=current.model if current else 'configured')
    config=configuration(current.cli_config) if current else {}
    mode=tk.StringVar(value=config.get('input','stdin')); output=tk.StringVar(value=config.get('output','text'))
    field=tk.StringVar(value=config.get('field','result')); cwd=tk.StringVar(value=config.get('cwd',''))
    timeout=tk.StringVar(value=str(config.get('timeout',180)))
    window.agent_fields={'kind':kind,'name':name,'path':path,'model':model,'mode':mode,'output':output,'field':field,'cwd':cwd,'timeout':timeout}
    def row(label):
        frame=ttk.Frame(panel); frame.pack(fill='x',pady=4)
        ttk.Label(frame,text=tr(label),width=18,wraplength=145,justify="left").pack(side='left')
        return frame
    EnumCombo(row('Agent 类型'),textvariable=kind,values=tuple(KINDS),state='readonly').pack(side='left',fill='x',expand=True)
    for label,var in [('连接名称',name),('可执行文件',path),('聊天模型 ID',model)]:
        frame=row(label); ttk.Entry(frame,textvariable=var).pack(side='left',fill='x',expand=True)
        if var is path:
            def browse():
                chosen=filedialog.askopenfilename(parent=window)
                if chosen: path.set(chosen)
            ttk.Button(frame,text=tr('浏览'),command=browse).pack(side='right',padx=4)
    ttk.Label(panel,text=tr('以下参数仅用于自定义 CLI；专用适配器自动配置调用方式。'),wraplength=570).pack(anchor='w',pady=7)
    ttk.Label(panel,text=tr('参数 JSON 数组：{model} 为模型，{prompt} 为提问。')).pack(anchor='w')
    args=tk.Text(panel,height=3,wrap='word'); args.pack(fill='x',pady=4)
    args.insert('1.0',json.dumps(config.get('args',[]),ensure_ascii=False))
    window.agent_arguments=args
    for label,var,values in [('输入方式',mode,('stdin','argument')),('输出格式',output,('text','json'))]:
        ttk.Combobox(row(label),textvariable=var,values=values,state='readonly').pack(side='left',fill='x',expand=True)
    for label,var in [('JSON 回复字段',field),('工作目录（空白为临时目录）',cwd),('超时（秒）',timeout)]:
        ttk.Entry(row(label),textvariable=var).pack(side='left',fill='x',expand=True)
    ttk.Label(panel,text=tr('自定义 CLI 需支持一次性非交互文字输入输出。工具和文件权限由该 Agent 自身配置；请勿在参数中填写金钥。'),wraplength=570,justify='left').pack(anchor='w',pady=8)
    status=tk.StringVar(); ttk.Label(panel,textvariable=status,wraplength=570).pack(anchor='w')
    footer=ttk.Frame(panel); footer.pack(side='bottom',fill='x',pady=(10,0))
    def save():
        try:
            k=KINDS[kind.get()]; title=name.get().strip(); executable=path.get().strip()
            if not executable: raise ReplyError('请选择程序路径。')
            if k!='custom':
                row=LocalAgent(k,title or kind.get(),executable,'已选择程序（尚未验证）')
                owner.agent_results=[a for a in owner.agent_results if a.kind!=k]+[row]
                owner.draw_agents(); owner.agent_tree.selection_set(k); owner.pick_agent(); owner.connect_agent()
                window.destroy(); return
            if not title or len(title)>28 or '@' in title or title.casefold() in {'codex','all','你','系统','两位','联网搜索'}:
                raise ReplyError('请填写独立的连接名称（1–28 字符）。')
            if any(p.name.casefold()==title.casefold() and (not current or p.id!=current.id) for p in owner.room.profiles):
                raise ReplyError('这个连接名称已被使用。')
            if not launcher('custom',executable)[0]: raise ReplyError('请选择原生可执行程序或 Node.js 入口文件。')
            raw=json.dumps({'args':json.loads(args.get('1.0','end-1c')),'input':mode.get(),'output':output.get(),
                            'field':field.get(),'cwd':cwd.get().strip(),'timeout':int(timeout.get())},ensure_ascii=False)
            configuration(raw)
            profile=Profile(current.id if current else uuid4().hex,title,executable,model.get().strip() or 'configured',transport='custom-cli',cli_config=raw)
            profiles=[p for p in owner.room.profiles if p.id!=profile.id]+[profile]
            save_profiles(owner.room.store,profiles,owner.room.active_id)
            owner.room.refresh_connections(); owner.show_profile(profile)
            owner.tabs.select(0); owner.status('本机连接已保存。请到「管理 AI 成员」把它加入本群。'); window.destroy()
        except (ReplyError,ValueError,TypeError) as e: status.set(str(e))
    ttk.Button(footer,text=tr('取消'),command=window.destroy).pack(side='right')
    ttk.Button(footer,text=tr('保存连接'),command=save).pack(side='right',padx=8)
    window.save_agent=save
    return window

"""Local administration console for multi-agent projects."""
import json
import os
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from uuid import uuid4

import room_style as p
from room_controls import ToggleSwitch, SettingsScroll
from room_core import data_dir, ReplyError
from room_flow import Flow, FlowError, Job, MODES, SCENES, validate, dump
from room_flow_adapters import registry, Adapters, HAND, MCP
from room_llama import available_memory
from room_locale import tr


def bar(parent,pady=4):
    row=ttk.Frame(parent)
    row.pack(fill='x',pady=pady)
    return row


def button(parent,label,cmd,side='left',primary=False):
    b=ttk.Button(parent,text=tr(label),command=cmd,style='RunFlow.TButton' if primary else 'TButton')
    b.pack(side=side,padx=3)
    return b


def editor(parent,height,readonly=False):
    w=tk.Text(parent,wrap='word',height=height,width=1,highlightthickness=1,highlightbackground=p.LINE,
              highlightcolor=p.ACCENT,bd=0,padx=12,pady=9,bg=p.BACKGROUND,fg=p.INK,
              font=(p.FONT,10),insertbackground=p.ACCENT,spacing3=3,undo=not readonly)
    w.pack(fill='both',expand=readonly,pady=4)
    if readonly: w.configure(state='disabled')
    return w


def show(w,text,append=False):
    w.configure(state='normal')
    if not append: w.delete('1.0','end')
    w.insert('end',text)
    w.see('end' if append else '1.0')
    w.configure(state='disabled')


def section(parent,index,title):
    row=bar(parent,(10,4))
    tk.Label(row,text=' '+index+' ',fg=p.ACCENT,bg=p.ACCENT_PALE,font=(p.FONT,10,'bold')).pack(side='left')
    ttk.Label(row,text=tr(title),font=(p.FONT,11,'bold')).pack(side='left',padx=9)
    return row


def combo(parent,items,width=12):
    return ttk.Combobox(parent,values=list(items),state='readonly',width=width)


def table(parent,headers,widths,height):
    body=bar(parent)
    tree=ttk.Treeview(body,columns=list(map(str,range(len(headers)))),show='headings',height=height)
    scroll=ttk.Scrollbar(body,command=tree.yview)
    scroll.pack(side='right',fill='y')
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(fill='x',expand=True)
    for i,(name,width) in enumerate(zip(headers,widths)):
        tree.heading(str(i),text=tr(name),anchor='w')
        tree.column(str(i),width=width,minwidth=38)
    return tree


class FlowPanel:
    def __init__(self,parent,room):
        self.room,self.root=room,room.root
        self.running=False
        self.pending=self.flow=self.clients=None
        self.input_dialog=None
        self.events=queue.Queue()
        self.rows=[]
        self.names=[]
        self.targets={}
        self.status=tk.StringVar(value=tr('就绪'))
        self.auto=tk.BooleanVar(value=True)
        self.metrics=tk.StringVar()
        style=ttk.Style()
        style.configure('RunFlow.TButton',background=p.ACCENT,foreground='white',font=(p.FONT,10,'bold'),padding=(18,9))
        style.map('RunFlow.TButton',background=[('disabled',p.BACKGROUND),('active',p.blend(p.ACCENT,'#000000',.12))],
                  foreground=[('disabled',p.MUTED),('!disabled','white')])
        wrap=ttk.Frame(parent,padding=(18,10))
        wrap.pack(fill='both',expand=True)
        head=bar(wrap,(2,12))
        ttk.Label(head,textvariable=self.room.room_title,font=(p.FONT,13,'bold'),width=15).pack(side='left')
        self.start_button=button(head,'开始协作',self.start,'right',True)
        self.cancel_button=button(head,'停止',self.stop,'right')
        self.cancel_button.state(['disabled'])
        self.demo_button=button(head,'离线演示',lambda:self.start(True),'right')
        if os.name=='nt': self.input_button=button(head,'桌面输入',self.desktop,'right')
        ttk.Label(head,textvariable=self.status,foreground=p.ACCENT).pack(side='left',padx=14)
        style.configure('Flow.TNotebook.Tab',padding=(13,9))
        style.map('Flow.TNotebook.Tab',padding=[('selected',(13,9)),('!selected',(13,9))])
        self.tabs=ttk.Notebook(wrap,style='Flow.TNotebook')
        self.tabs.pack(fill='both',expand=True)
        self.pages=[]
        for title in ('组建团队','执行看板','本机核准','成员与接入'):
            page=ttk.Frame(self.tabs)
            self.pages.append(page)
            self.tabs.add(page,text=tr(title))
        setup,board,approval,services=self.pages
        self.scroll=SettingsScroll(setup,padding=(10,4))
        self.scroll.pack(fill='both',expand=True)
        self.setup(self.scroll.panel)
        self.board(board)
        self.approvals(approval)
        box=SettingsScroll(services,padding=(10,4))
        box.pack(fill='both',expand=True)
        self.services(box.panel)
        self.refresh()
        self.scenario()
        self.tick()

    def setup(self,parent):
        row=section(parent,'01','项目目标')
        self.scene=combo(row,map(tr,SCENES),14)
        self.scene.current(0)
        self.scene.pack(side='right')
        self.scene.bind('<<ComboboxSelected>>',lambda _:self.scenario())
        ttk.Label(row,text=tr('场景'),foreground=p.MUTED).pack(side='right',padx=8)
        self.goal=editor(parent,2)
        row=bar(parent)
        ttk.Label(row,text=tr('验收标准')).pack(side='left',padx=(0,8))
        self.criteria=ttk.Entry(row,width=5)
        self.criteria.pack(side='left',fill='x',expand=True)
        self.criteria.insert(0,tr('列出交付物、验证结果和未解决的问题'))
        row=section(parent,'02','主管与审核')
        ToggleSwitch(row,self.auto).pack(side='right')
        ttk.Label(row,text=tr('自动派工')).pack(side='right',padx=6)
        row=bar(parent)
        self.lead,self.review=combo(row,[]),combo(row,[])
        for name,w in [('主管',self.lead),('审核者',self.review)]:
            ttk.Label(row,text=tr(name)).pack(side='left',padx=(0,6))
            w.pack(side='left',fill='x',expand=True,padx=(0,8))
        row=section(parent,'03','岗位与依赖')
        button(row,'＋',self.add,'right')
        button(row,'−',self.remove,'right')
        ttk.Label(row,text=tr('等待岗位编号，例如 1,2。留空可并行。'),foreground=p.MUTED).pack(side='right',padx=6)
        self.grid=ttk.Frame(parent)
        self.grid.pack(fill='x')
        for col,name in enumerate(('#','岗位','执行者','执行方式','等待','具体分工')):
            ttk.Label(self.grid,text=tr(name),foreground=p.MUTED).grid(row=0,column=col,sticky='w',padx=4,pady=4)
            self.grid.columnconfigure(col,weight=(0,2,5,2,1,5)[col])
        row=section(parent,'04','资源与工作区')
        button(row,'运行选项',self.toggle_limits,'right')
        row=self.limit_row=ttk.Frame(parent)
        self.limits=[]
        for label,lo,hi,value in [('并发',1,4,2),('调用上限',3,200,24),('返工上限',0,5,1)]:
            ttk.Label(row,text=tr(label)).pack(side='left',padx=(9,4))
            box=ttk.Spinbox(row,from_=lo,to=hi,width=4)
            box.set(value)
            box.pack(side='left')
            self.limits.append(box)
        row=self.workspace_row=bar(parent)
        button(row,'选择目录',self.choose)
        button(row,'保存团队',self.save,'right')
        button(row,'载入团队',self.restore,'right')
        self.workspace=ttk.Label(row,foreground=p.MUTED,width=1)
        self.workspace.pack(side='left',padx=8,fill='x',expand=True)
        ttk.Label(parent,text=tr('自动派工仅在相同执行方式的已选成员间调整。关闭后按表执行。'),foreground=p.MUTED,wraplength=620).pack(anchor='w',pady=6)

    def toggle_limits(self):
        if self.limit_row.winfo_manager():
            self.limit_row.pack_forget()
        else:
            self.limit_row.pack(fill='x',before=self.workspace_row,pady=4)

    def choose(self):
        self.room.choose_folder()
        self.refresh()

    def scenario(self):
        roles=list(SCENES.values())[self.scene.current()]
        self.clear()
        for i,role in enumerate(roles):
            deps=','.join(str(k+1) for k in range(i)) if i==len(roles)-1 and len(roles)>2 else ''
            self.add(tr(role),after=deps)

    def clear(self):
        while self.rows: self.remove(True)

    def remove(self,all_rows=False):
        if len(self.rows)>1 or (all_rows and self.rows):
            for widget in self.rows.pop(): widget.destroy()

    def add(self,role='',member=None,mode=None,after='',task=''):
        i=len(self.rows)
        if i>=8: return
        number=ttk.Label(self.grid,text=str(i+1),foreground=p.ACCENT)
        job=ttk.Entry(self.grid,width=8)
        job.insert(0,role)
        who=combo(self.grid,self.targets,10)
        who.set(member if member is not None else self.names[i%len(self.names)] if self.names else '')
        how=combo(self.grid,[],10)
        deps=ttk.Entry(self.grid,width=4)
        deps.insert(0,after)
        desc=ttk.Entry(self.grid,width=7)
        desc.insert(0,task)
        row=(number,job,who,how,deps,desc)
        self.rows.append(row)
        for col,w in enumerate(row): w.grid(row=i+1,column=col,sticky='ew',padx=3,pady=3)
        who.bind('<<ComboboxSelected>>',lambda _:self.options(row))
        self.options(row)
        if mode: how.set(tr(mode))

    def options(self,row):
        who,how=row[2:4]
        target=self.targets.get(who.get())
        choices=[tr(m) for m in target.modes] if target else []
        how.configure(values=choices)
        if how.get() not in choices: how.set(choices[0] if choices else '')

    def refresh(self):
        if self.running: return
        self.workspace.configure(text=self.room.directory or tr('未关联项目目录'))
        self.targets=registry(self.room)
        self.names=[name for name,t in self.targets.items() if MODES[0] in t.modes]
        for widget in (self.lead,self.review):
            widget.configure(values=self.names)
            if not widget.get() and self.names: widget.current(0)
        for row in self.rows:
            row[2].configure(values=list(self.targets))
            self.options(row)
        self.inventory.delete(*self.inventory.get_children())
        for name,t in self.targets.items():
            state=tr('已找到程序 · 未验证认证') if t.path and t.kind!=HAND else t.kind
            self.inventory.insert('','end',values=(name,state,' · '.join(map(tr,t.modes))))
        for item in self.room.detected_agents:
            if not item.path: self.inventory.insert('','end',values=(item.name,'—',tr(item.status)))
        self.connection()

    def jobs(self):
        jobs=[]
        for i,(_,role,who,how,deps,task) in enumerate(self.rows,1):
            target=self.targets.get(who.get())
            mode=next((m for m in MODES if tr(m)==how.get()),'')
            if not target or mode not in target.modes: raise FlowError('请重新选择执行者与执行方式。')
            after=tuple(v.strip() for v in deps.get().replace('，',',').split(',') if v.strip())
            jobs.append(Job(str(i),role.get(),who.get(),mode,task.get(),after))
        validate(jobs)
        return jobs

    def save(self):
        try: jobs=self.jobs()
        except FlowError as e: return self.error(str(e))
        value=dict(lead=self.lead.get(),review=self.review.get(),auto=self.auto.get(),scene=self.scene.current(),
                   jobs=[vars(j) for j in jobs],limits=[w.get() for w in self.limits])
        self.room.store.set_settings(flow_team=json.dumps(value))
        self.status.set(tr('已保存'))

    def restore(self):
        value=json.loads(self.room.store.setting('flow_team','{}'))
        if not value: return self.error('尚未保存团队。')
        self.lead.set(value['lead'])
        self.review.set(value['review'])
        self.auto.set(value['auto'])
        self.scene.current(value['scene'])
        for w,v in zip(self.limits,value['limits']): w.set(v)
        self.clear()
        for j in value['jobs']:
            self.add(j['role'],j['member'],j['mode'],','.join(j['after']),j['task'])

    def snapshot_draft(self):
        roles=[(role.get(),who.get(),next((m for m in MODES if tr(m)==how.get()),''),
                deps.get(),task.get()) for _,role,who,how,deps,task in self.rows]
        return (self.goal.get('1.0','end-1c'),self.criteria.get(),self.lead.get(),
                self.review.get(),self.auto.get(),self.scene.current(),[w.get() for w in self.limits],roles)

    def restore_draft(self,data):
        goal,criteria,lead,review,auto,scene,limits,roles=data
        self.goal.insert('1.0',goal)
        self.criteria.delete(0,'end')
        self.criteria.insert(0,criteria)
        self.lead.set(lead)
        self.review.set(review)
        self.auto.set(auto)
        self.scene.current(scene)
        for widget,value in zip(self.limits,limits): widget.set(value)
        self.clear()
        for role in roles: self.add(*role)

    def draft(self,text):
        self.tabs.select(0)
        self.goal.delete('1.0','end')
        self.goal.insert('1.0',text)
        self.goal.focus_set()

    def board(self,page):
        row=bar(page,(14,6))
        button(row,'导出报告',self.export,'right')
        button(row,'依赖图',self.graph,'right')
        ttk.Label(row,textvariable=self.metrics,foreground=p.MUTED).pack(side='left',padx=8)
        self.steps=table(page,('#','岗位','执行者','等待','进度'),(45,105,180,90,90),5)
        for tag,color in [('已验收',p.GREEN),('执行中',p.ACCENT),('返工',p.ACCENT)]:
            self.steps.tag_configure(tag,foreground=color)
        self.log=editor(page,4,True)
        self.log.tag_configure('label',font=(p.FONT,10,'bold'),foreground=p.ACCENT)

    def graph(self):
        if not self.steps.get_children(): return
        window=tk.Toplevel(self.root)
        window.title(tr('依赖图'))
        window.geometry('890x510')
        window.minsize(480,320)
        window.transient(self.root)
        canvas=tk.Canvas(window,highlightthickness=0,bg=p.BACKGROUND)
        scroll=ttk.Scrollbar(window,orient='horizontal',command=canvas.xview)
        scroll.pack(side='bottom',fill='x')
        scroll_y=ttk.Scrollbar(window,command=canvas.yview)
        scroll_y.pack(side='right',fill='y')
        canvas.configure(xscrollcommand=scroll.set,yscrollcommand=scroll_y.set)
        canvas.pack(fill='both',expand=True)
        def draw():
            if not self.steps.winfo_exists():
                window.destroy()
                return
            canvas.delete('all')
            ids=self.steps.get_children()
            deps={k:[a for a in self.steps.set(k,'3').split(',') if a in ids] for k in ids}
            layer={}
            for _ in ids:
                for k in ids:
                    if all(a in layer for a in deps[k]):
                        layer[k]=max((layer[a]+1 for a in deps[k]),default=0)
            groups=[[k for k in ids if layer[k]==d] for d in range(max(layer.values(),default=0)+1)]
            height=max(canvas.winfo_height(),max(map(len,groups))*104+40)
            width=max(canvas.winfo_width(),len(groups)*256+20)
            coords={}
            for i,group in enumerate(groups):
                for r,k in enumerate(group):
                    coords[k]=(width*(i+.5)/len(groups)-99,height/2+(r-len(group)/2)*104+11)
            for k,(x,y) in coords.items():
                for a in deps[k]:
                    u,v=coords[a]
                    canvas.create_line(u+198,v+41,u+227,v+41,x-29,y+41,x,y+41,
                                       fill=p.MUTED,smooth=True,width=1.5,arrow='last')
            for k,(x,y) in coords.items():
                role,member,state=(self.steps.set(k,str(i)) for i in (1,2,4))
                color=p.GREEN if state==tr('已验收') else p.MUTED if state==tr('等待') else p.ACCENT
                canvas.create_rectangle(x,y,x+198,y+82,outline=p.LINE,fill=p.SURFACE)
                canvas.create_rectangle(x,y,x+3,y+82,outline='',fill=color)
                for top,text,ink,bold in [(16,k+'   '+role[:15],p.INK,True),(40,member[:22],p.MUTED,False),(64,state,color,False)]:
                    canvas.create_text(x+14,y+top,text=text,anchor='w',fill=ink,font=(p.FONT,10,'bold' if bold else 'normal'))
            canvas.configure(scrollregion=(0,0,width,height))
            window.after(900,draw)
        window.after(60,draw)
        return window

    def desktop(self):
        if self.running and (not self.pending or self.pending.desktop is None): return
        if self.input_dialog and self.input_dialog.top.winfo_exists():
            return self.input_dialog.top.lift()
        from room_input_ui import InputDialog
        if self.pending:
            self.input_dialog=InputDialog(self.root,self.pending.text,path=self.pending.desktop,stopped=self.flow.stopped)
        else:
            self.input_dialog=InputDialog(self.root,self.goal.get('1.0','end-1c'))

    def paste_reply(self):
        if not self.pending or not self.pending.response: return
        try: text=self.root.clipboard_get()
        except tk.TclError: return self.error('请填写交接内容。')
        self.reply.insert('insert',text)

    def approvals(self,page):
        row=bar(page,(12,6))
        self.qtitle=ttk.Label(row,font=(p.FONT,11,'bold'),text=tr('暂无待核准操作'))
        button(row,'复制',lambda:self.copy(self.pending.text if self.pending else ''),'right')
        self.qtitle.pack(side='left',fill='x',expand=True)
        self.details=editor(page,4,True)
        self.reply_label=ttk.Label(page,text=tr('交接回复或工具参数'),foreground=p.MUTED)
        self.reply_label.pack(anchor='w',pady=4)
        self.reply=editor(page,3)
        row=bar(page)
        self.yes=button(row,'核准',lambda:self.decide(True),'right',True)
        self.no=button(row,'拒绝',lambda:self.decide(False),'right')
        self.paste=button(row,'粘贴回复',self.paste_reply)
        self.clear_question()

    def services(self,page):
        row=section(page,'01','可用成员')
        button(row,'重新检测',self.room.start_agent_detection,'right')
        self.inventory=table(page,('执行者','连接','执行方式'),(220,115,300),6)
        ttk.Label(page,foreground=p.MUTED,wraplength=620,text=tr('桌面输入可填入任务并按发送键。请复制应用回复，回到核准页粘贴。' if os.name=='nt' else '仅桌面程序使用人工交接。配置连接或启动 GGUF 后重新进入本页。')).pack(anchor='w',pady=5)
        section(page,'02','本机任务收件箱')
        row=bar(page)
        self.bridge=button(row,'启用',self.toggle)
        self.copytoken=button(row,'复制连接信息',lambda:self.copy(dump(self.room.interop.connection())))
        self.url=ttk.Label(row,foreground=p.MUTED)
        self.url.pack(side='left',padx=8)
        ttk.Label(page,text='room_flow_mcp.py    /    MODELROOM_URL   +   MODELROOM_TOKEN',foreground=p.MUTED).pack(anchor='w')
        section(page,'03','MCP 工具')
        ttk.Label(page,wraplength=650,text=tr('仅运行可信程序。填程序和参数的 JSON 数组，工具参数在核准时填写。'),foreground=p.MUTED).pack(anchor='w')
        row=bar(page)
        self.argv=ttk.Entry(row,width=12)
        self.argv.pack(side='left',expand=True,fill='x')
        ttk.Label(row,text=tr('工具名')).pack(side='left',padx=8)
        self.tool=ttk.Entry(row,width=18)
        self.tool.pack(side='left')

    def toggle(self):
        try:
            if self.room.interop.server: self.room.interop.close()
            else: self.room.interop.start()
            self.connection()
        except OSError as exc: self.error(str(exc))

    def connection(self):
        info=self.room.interop.connection()
        self.bridge.configure(text=tr('关闭' if info else '启用'))
        self.url.configure(text=info.get('base_url',tr('未开启')))
        self.copytoken.configure(state='normal' if info else 'disabled')

    def copy(self,text):
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)

    def export(self):
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension='.md',initialfile='ModelRoom-flow.md')
        if path:
            try: Path(path).write_text(self.log.get('1.0','end-1c'),encoding='utf-8')
            except OSError as e: self.error(str(e))

    def error(self,text):
        messagebox.showwarning(tr('协作编排'),tr(text),parent=self.root)

    def start(self,demo=False):
        if self.running: return
        if self.room.running: return self.error('请等待当前任务结束。')
        self.refresh()
        goal=self.goal.get('1.0','end-1c').strip()
        criteria=self.criteria.get()
        lead,review=self.lead.get(),self.review.get()
        auto=self.auto.get()
        folder=self.room.directory
        self.clients=None
        try:
            argv=[]
            if demo:
                goal=tr('离线演示')+' · '+tr('研究报告')
                criteria='Offline demo'
                lead=review='Demo'
                auto=False
                jobs=[Job('1','Research','Demo A',MODES[0]),Job('2','Check','Demo B',MODES[0]),
                      Job('3','Report','Demo C',MODES[0],after=('1','2'))]
                parallel,budget,retries=2,12,1
                self.round=0
                call,delegate=self.simulate,None
            else:
                if not goal or len(goal)>16000: raise FlowError('任务目标为 1–16,000 字。')
                jobs=self.jobs()
                if review not in self.names or (auto and lead not in self.names):
                    raise FlowError('请选择已配置的主管和审核者。')
                if any(j.mode in MODES[1:3] for j in jobs) and not (folder and Path(folder).is_dir()):
                    raise FlowError('请选择有效项目目录。')
                if any(j.mode==MODES[4] for j in jobs):
                    argv=json.loads(self.argv.get() or '[]')
                    if not isinstance(argv,list) or not argv or not self.tool.get().strip(): raise FlowError('请填写 MCP 程序与工具名。')
                parallel,budget,retries=(int(w.get()) for w in self.limits)
                self.clients=Adapters(self.targets,self.room.local_models,argv,self.tool.get().strip())
                call,delegate=self.clients.call,self.clients.delegate
            self.flow=Flow(call,delegate,self.emit,folder or '—',data_dir()/'flow-audit',
                           parallel=parallel,budget=budget,retries=retries)
            if self.clients:
                self.clients.flow=self.flow
                if any(j.mode==MODES[1] for j in jobs):
                    from room_skill_catalog import library
                    self.flow.installed=library(self.room.store)
            if not demo:
                info=tr('开始后会向所选成员发送任务和相关成果。使用第三方服务可能产生费用。')+'\n\n'
                info+=(lead+' → ' if auto else '')+' / '.join(dict.fromkeys(j.member for j in jobs))+' → '+review+'\n\n'+goal[:800]
                if not messagebox.askokcancel(tr('开始协作'),info,parent=self.root): return
            folder_log=data_dir()/'agent-tasks'
            folder_log.mkdir(parents=True,exist_ok=True)
            self.log_path=folder_log/(uuid4().hex+'.jsonl')
        except (ValueError,OSError) as exc: return self.error(str(exc))
        if not demo: self.room.session_started('flow',goal,self.log_path)
        self.running=self.room.running=True
        if os.name=='nt': self.input_button.state(['disabled'])
        self.room.update_controls()
        self.demo=demo
        self.phase('离线演示' if demo else '执行中')
        self.tabs.select(1)
        for i in (0,3): self.tabs.tab(i,state='disabled')
        for b in (self.start_button,self.demo_button): b.state(['disabled'])
        self.cancel_button.state(['!disabled'])
        self.steps.delete(*self.steps.get_children())
        show(self.log,'')
        self.plan(jobs)
        def run():
            try:
                result=self.flow.run(goal,jobs,lead,review,criteria,auto)
                self.emit('finished',('已验收',result))
            except Exception as e:
                reason=str(e) if isinstance(e,(ValueError,ReplyError,OSError)) else type(e).__name__
                self.emit('finished',('任务已停止' if self.cancelled else '失败',reason))
        self.cancelled=False
        threading.Thread(target=run,name='RoomFlow',daemon=True).start()

    def simulate(self,member,prompt,context):
        time.sleep(.45)
        if member=='Demo':
            self.round+=1
            if self.round==1:
                return dump(dict(approved=False,summary='Demo · Evidence missing',revise={'1':'Add evidence'}))
            return dump(dict(approved=True,summary='Demo · Revised 1 → 3. Reused 2.',revise={}))
        return member+' · '+('Revision' if 'Revision needed' in prompt else 'Draft')

    def emit(self,event,value):
        self.events.put((event,value))

    def phase(self,value):
        self.status.set(('DEMO  ·  ' if self.demo else '')+tr(value))
        self.room.interop.workflow=value

    def stop(self):
        if not self.running: return
        self.cancelled=True
        self.flow.stop()
        if self.clients: self.clients.stop()
        self.clear_question()
        self.tabs.select(1)
        self.cancel_button.state(['disabled'])
        self.phase('正在停止')

    def clear_question(self):
        if self.input_dialog and self.input_dialog.top.winfo_exists(): self.input_dialog.cancel()
        if os.name=='nt' and self.running: self.input_button.state(['disabled'])
        self.paste.state(['disabled'])
        self.pending=None
        show(self.details,'')
        self.qtitle.configure(text=tr('暂无待核准操作'))
        self.reply.configure(state='normal')
        self.reply.delete('1.0','end')
        self.reply.configure(state='disabled')
        for b in (self.yes,self.no): b.state(['disabled'])

    def decide(self,yes):
        if not self.pending: return
        if not self.flow.decide(self.pending.id,yes,self.reply.get('1.0','end-1c')):
            return self.error('请填写交接内容。')
        self.clear_question()
        self.tabs.select(1)
        self.phase(self.prior)

    def plan(self,jobs):
        self.steps.delete(*self.steps.get_children())
        for j in jobs:
            self.steps.insert('','end',iid=j.id,values=(j.id,j.role,j.member,','.join(j.after) or '—',tr('等待')))

    def record(self,item):
        if self.log_path:
            try:
                with self.log_path.open('a',encoding='utf-8') as f: f.write(json.dumps(item,ensure_ascii=False)+'\n')
            except OSError:
                self.log_path=None
                self.error('无法保存记录，请手动导出。')
        self.log.configure(state='normal')
        self.log.insert('end','##  '+str(item['time'])+'s   /   '+item['stage']+'   ·   '+item['who']+'\n','label')
        self.log.insert('end',item['text']+'\n\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def event(self,key,value):
        if key=='phase': self.phase(value)
        elif key=='plan': self.plan(value)
        elif key=='step':
            num,state,member=value
            self.steps.set(num,'4',tr(state))
            self.steps.item(num,tags=(state,))
            self.steps.see(num)
        elif key=='log': self.record(value)
        elif key=='question' and not self.flow.stopped.is_set():
            self.pending=value
            self.prior=self.room.interop.workflow
            self.phase('等待核准')
            self.qtitle.configure(text=tr(value.title))
            show(self.details,value.text)
            if value.response:
                self.reply.configure(state='normal')
                self.paste.state(['!disabled'])
            for b in (self.yes,self.no): b.state(['!disabled'])
            self.room.shell.show('flow')
            self.tabs.select(2)
            if value.desktop is not None and os.name=='nt':
                self.input_button.state(['!disabled'])
                self.reply_label.configure(text=tr('桌面输入可填入任务并按发送键。请复制应用回复，回到核准页粘贴。'),wraplength=560)
                self.desktop()
            else: self.reply_label.configure(text=tr('交接回复或工具参数'))
        elif key=='finished':
            state,note=value
            self.clear_question()
            self.phase(state)
            self.record(dict(stage=tr(state),who='Model Room',text=tr(note),time=round(time.monotonic()-self.flow.start_time,2)))
            self.running=self.room.running=False
            if os.name=='nt': self.input_button.state(['!disabled'])
            self.room.update_controls()
            self.cancel_button.state(['disabled'])
            for b in (self.start_button,self.demo_button): b.state(['!disabled'])
            for i in (0,3): self.tabs.tab(i,state='normal')
            self.tabs.select(1)
            if state!='已验收':
                for num in self.steps.get_children():
                    if self.steps.set(num,'4') in (tr('执行中'),tr('等待')): self.steps.set(num,'4',tr('任务已停止'))

    def tick(self):
        if not self.tabs.winfo_exists(): return
        for _ in range(60):
            try: event=self.events.get_nowait()
            except queue.Empty: break
            self.event(*event)
        if self.running:
            ram=available_memory()[1]/2**30
            secs=int(time.monotonic()-self.flow.start_time)
            info=f'{secs//60:02}:{secs%60:02}    ·    {self.flow.count} / {self.flow.budget}    ·    '+tr('可用内存')+f' {ram:.1f} GB'
            self.metrics.set(info)
        if self.tabs.winfo_exists():
            self.root.after(100 if self.running else 300,self.tick)

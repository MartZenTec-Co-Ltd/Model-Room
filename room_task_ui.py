"""Windows-first task workbench; approval events are handled only on the local Tk UI."""
import json,os,queue,threading,tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from tempfile import TemporaryDirectory
from room_locale import tr
from room_controls import ToggleSwitch
import room_style as p
from room_core import CODEX,ReplyError,data_dir
from room_group import snapshot_targets,Member,Target
from room_providers import ask_profile
from room_task_tools import ToolBroker,ToolError
from room_task_runner import run_task,TaskControl,load_skill,PROTOCOL

class TaskWindow:
    def __init__(self,room,parent=None):
        self.room=room; self.running=False; self.control=None; self.broker=None; self.pending=None
        self.events=queue.Queue(); self.skills=[]; self.targets={}; self.closed=False; self.images=[]; self.desktop_targets=[]; self.desktop_selection=tk.StringVar(value='')
        self.embedded=parent is not None; self.source_room=room.current_room.id
        self.last_plan=''; self.last_plan_topic=''; self.task_snapshot=''; self.permission=tk.StringVar(value='执行 / 逐次核准'); self.auto_skills=tk.BooleanVar(value=True)
        if self.embedded:
            self.window=ttk.Frame(parent); self.window.pack(fill='both',expand=True)
        else:
            self.window=tk.Toplevel(room.root); self.window.title(tr('Agent 工作台 · 本机管理员'))
            self.window.geometry('1120x780'); self.window.minsize(980,700); self.window.protocol('WM_DELETE_WINDOW',self.close)
        self.workspace=tk.StringVar(value=room.directory or ''); self.summary=tk.StringVar(); self.executor=tk.StringVar()
        self.session_file=None
        self.steps=tk.StringVar(value='12'); self.parallel=tk.StringVar(value='2'); self.phase=tk.StringVar(value=tr('就绪'))
        self.tool_flags={tool:tk.BooleanVar(value=tool in {'list_files','read_file','write_file','fetch_url','search_skills','install_skill','create_folder','create_presentation','open_file','create_document'}) for tool in ('list_files','read_file','write_file','run_command','fetch_url','search_skills','install_skill','create_folder','create_presentation','open_file','capture_screen','create_document','desktop_inspect','desktop_action')}
        modes=ttk.Frame(self.window,padding=(16,9)); modes.pack(fill='x')
        from room_locale import EnumCombo
        ttk.Label(modes,textvariable=room.room_title,font=(p.FONT,13,'bold'),width=19).pack(side='left',padx=(0,9))
        self.permission_picker=EnumCombo(modes,textvariable=self.permission,values=('计划 / 只读','执行 / 逐次核准'),state='readonly',width=22)
        self.permission_picker.pack(side='left')
        self.use_plan_button=ttk.Button(modes,text=tr('使用本计划执行'),command=self.use_plan)
        style=ttk.Style(self.window)
        style.configure('StartTask.TButton',background=p.ACCENT,foreground='white',font=(p.FONT,10,'bold'),padding=(18,9))
        style.map('StartTask.TButton',background=[('disabled',p.BACKGROUND),('active',p.blend(p.ACCENT,'#000000',.12))],
                  foreground=[('disabled',p.MUTED),('active','white')])
        self.header=ttk.Frame(self.window,padding=(16,0,16,10)); self.header.pack(fill='x')
        ttk.Button(self.header,text=tr('选择工作区'),command=self.choose_workspace).pack(side='left')
        ttk.Label(self.header,textvariable=self.workspace,width=1).pack(side='left',padx=9,fill='x',expand=True)
        ttk.Button(self.header,text=tr('工具与成员'),command=self.toggle_tools).pack(side='right')
        ttk.Label(self.header,textvariable=self.executor,width=20,anchor='e').pack(side='right',padx=8)
        panes=ttk.Panedwindow(self.window,orient='horizontal'); panes.pack(fill='both',expand=True,padx=14)
        sidebar=ttk.Frame(panes); right=ttk.Frame(panes); panes.add(right,weight=3)
        self.panes,self.sidebar=panes,sidebar
        scroll=ttk.Scrollbar(sidebar,orient='vertical'); scroll.pack(side='right',fill='y')
        canvas=tk.Canvas(sidebar,width=300,highlightthickness=0,yscrollcommand=scroll.set); canvas.pack(fill='both',expand=True)
        scroll.configure(command=canvas.yview)
        left=ttk.Frame(canvas,padding=(0,0,12,0)); item=canvas.create_window(0,0,window=left,anchor='nw')
        left.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(item,width=e.width))
        ttk.Label(left,text=tr('项目目录')).pack(anchor='w')
        ttk.Entry(left,textvariable=self.workspace).pack(fill='x',pady=3)
        ttk.Button(left,text=tr('选择项目目录'),command=self.choose_workspace).pack(anchor='e')
        ttk.Label(left,text=tr('电脑操作目标窗口')).pack(anchor='w',pady=(8,2))
        self.desktop_picker=ttk.Combobox(left,textvariable=self.desktop_selection,state='readonly' if os.name=='nt' else 'disabled'); self.desktop_picker.pack(fill='x')
        ttk.Button(left,text=tr('刷新可选窗口'),command=self.refresh_desktop,state='normal' if os.name=='nt' else 'disabled').pack(anchor='e',pady=3)
        desktop_note='电脑操作默认关闭；只能操作你选择的窗口，仍须逐次核准。' if os.name=='nt' else '本平台暂不支持窗口控件操作；文件和命令工具仍可逐项核准。'
        ttk.Label(left,text=tr(desktop_note),wraplength=260).pack(anchor='w')
        ttk.Label(left,text=tr('参与协商的 Agent')).pack(anchor='w',pady=(10,3))
        self.roster=tk.Listbox(left,height=4,selectmode='extended',exportselection=False); self.roster.pack(fill='x')
        self.refresh_targets()
        for label,var in [('总结模型',self.summary),('执行模型',self.executor)]:
            ttk.Label(left,text=tr(label)).pack(anchor='w',pady=(7,2))
            ttk.Combobox(left,textvariable=var,values=list(self.targets),state='readonly').pack(fill='x')
        row=ttk.Frame(left); row.pack(fill='x',pady=9)
        ttk.Label(row,text=tr('最大操作步数')).pack(side='left'); ttk.Entry(row,textvariable=self.steps,width=5).pack(side='right')
        row=ttk.Frame(left); row.pack(fill='x')
        ttk.Label(row,text=tr('协商并发数')).pack(side='left'); ttk.Entry(row,textvariable=self.parallel,width=5).pack(side='right')
        ttk.Label(left,text=tr('可申请的工具（每次仍须核准）')).pack(anchor='w',pady=(12,4))
        for tool,label in [('list_files','列目录'),('read_file','读取文件'),('write_file','写入文件'),('run_command','运行命令'),('fetch_url','联网取资料'),('search_skills','联网检索技能'),('install_skill','安装声明式技能'),('create_folder','新建资料夹'),('create_presentation','生成 PPT'),('open_file','打开本机文档'),('capture_screen','截图'),('create_document','创建 Word 文档'),('desktop_inspect','查看目标窗口控件'),('desktop_action','操作目标窗口')]:
            row=ttk.Frame(left); row.pack(fill='x',pady=2)
            ttk.Label(row,text=tr(label)).pack(side='left')
            switch=ToggleSwitch(row,variable=self.tool_flags[tool]); switch.pack(side='right')
            if os.name!='nt' and tool in {'desktop_inspect','desktop_action'}: switch.set_enabled(False)
        row=ttk.Frame(left); row.pack(fill='x',pady=(8,0))
        ttk.Label(row,text=tr('原生技能自动匹配')).pack(side='left'); ToggleSwitch(row,self.auto_skills).pack(side='right')
        ttk.Label(left,text=tr('Skill / 声明式插件')).pack(anchor='w',pady=(10,3))
        self.skill_list=tk.Listbox(left,height=3,selectmode='extended',exportselection=False); self.skill_list.pack(fill='x')
        row=ttk.Frame(left); row.pack(fill='x',pady=4)
        ttk.Button(row,text=tr('导入技能'),command=self.import_skill).pack(side='left')
        ttk.Button(row,text=tr('查看技能'),command=self.inspect_skill).pack(side='left',padx=4)
        ttk.Label(left,text=tr('本版插件为 MD / JSON 指令包，不运行插件代码。'),wraplength=270).pack(anchor='w')
        self.load_saved_skills()
        heading=ttk.Frame(right)
        heading.pack(fill='x')
        ttk.Label(heading,text=tr('任务目标')).pack(side='left')
        if os.name=='nt':
            ttk.Button(heading,text=tr('桌面输入'),command=self.desktop_message).pack(side='right')
        self.task=tk.Text(right,height=3,width=1,wrap='word',padx=14,pady=12,bd=0,font=(p.FONT,11),
                          highlightthickness=1,highlightcolor=p.ACCENT,highlightbackground=p.LINE)
        self.task.pack(fill='x',pady=4)
        tabs=ttk.Notebook(right); tabs.pack(fill='both',expand=True,pady=(6,0))
        history=ttk.Frame(tabs); approval=ttk.Frame(tabs); tabs.add(history,text=tr('任务过程')); tabs.add(approval,text=tr('等待核准 / 修改差异'))
        self.tabs=tabs; self.approval_page=approval
        self.transcript=self.text_panel(history)
        self.review=self.text_panel(approval)
        ttk.Label(approval,text=tr('给执行模型的补充要求')).pack(anchor='w',pady=(5,0))
        self.note=tk.Text(approval,height=2,wrap='word'); self.note.pack(fill='x',pady=3)
        row=ttk.Frame(approval); row.pack(fill='x',pady=5)
        self.approve_button=ttk.Button(row,text=tr('核准本次操作'),command=lambda:self.decide(True),state='disabled'); self.approve_button.pack(side='right')
        self.reject_button=ttk.Button(row,text=tr('拒绝并反馈'),command=lambda:self.decide(False),state='disabled'); self.reject_button.pack(side='right',padx=6)
        footer=ttk.Frame(self.window,padding=12); footer.pack(side='bottom',fill='x',before=panes)
        ttk.Separator(self.window).pack(side='bottom',fill='x',before=panes,pady=(8,0))
        self.start_button=ttk.Button(footer,text=tr('开始任务'),command=self.start,style='StartTask.TButton'); self.start_button.pack(side='right')
        self.stop_button=ttk.Button(footer,text=tr('停止任务'),command=self.stop,state='disabled'); self.stop_button.pack(side='right',padx=6)
        self.demo_button=ttk.Button(footer,text=tr('流程演示（无模型调用）'),command=lambda:self.start(demo=True)); self.demo_button.pack(side='right')
        ttk.Label(footer,textvariable=self.phase,width=1).pack(side='left',fill='x',expand=True)
        self.write(self.transcript,tr('在上方输入任务，开始后可在这里查看进度。请在核准前检查文件路径和命令。'))
        self.poll_job=self.window.after(80,self.poll)

    def toggle_tools(self):
        if str(self.sidebar) in self.panes.panes():
            self.panes.forget(self.sidebar)
        else:
            self.panes.insert(0,self.sidebar,weight=1)
            self.panes.sashpos(0,min(325,self.panes.winfo_width()//2))

    def text_panel(self,parent):
        frame=ttk.Frame(parent); frame.pack(fill='both',expand=True)
        scroll=ttk.Scrollbar(frame); scroll.pack(side='right',fill='y')
        widget=tk.Text(frame,width=1,height=2,padx=14,pady=14,bd=0,highlightthickness=0,spacing3=4,
                       wrap='word',state='disabled',yscrollcommand=scroll.set,font=(p.FONT,10))
        widget.pack(fill='both',expand=True)
        scroll.configure(command=widget.yview); return widget

    @staticmethod
    def write(widget,value,clear=False):
        widget.configure(state='normal')
        if clear: widget.delete('1.0','end')
        widget.insert('end',value+'\n\n'); widget.see('end'); widget.configure(state='disabled')

    def refresh_targets(self):
        # Reading saved credentials stays on the Tk thread. They never enter transcripts.
        for target in snapshot_targets(self.room.members,self.room.profiles):
            if target.profile and target.profile.transport in {'custom-cli','dsh-cli'}: continue
            self.targets[target.member.name]=target; self.roster.insert('end',target.member.name)
        if self.targets:
            names=list(self.targets); self.summary.set(names[0]); self.executor.set(names[-1]); self.roster.select_set(0,'end')

    def desktop_message(self):
        from room_input_ui import InputDialog
        if self.running or self.room.running: return
        index=self.desktop_picker.current()
        target=self.desktop_targets[index] if 0<=index<len(self.desktop_targets) else None
        InputDialog(self.window,self.task.get('1.0','end-1c'),target=target)

    def refresh_desktop(self):
        if self.running: return
        from room_desktop import windows
        self.desktop_targets=windows(); labels=[str(i+1)+' · '+row['title'][:80] for i,row in enumerate(self.desktop_targets)]
        self.desktop_picker.configure(values=labels); self.desktop_selection.set('')

    def choose_workspace(self):
        if self.running: return
        selected=filedialog.askdirectory(parent=self.window)
        if selected: self.workspace.set(selected)

    def load_saved_skills(self):
        from room_native_skills import native_skills
        from room_skill_catalog import library
        self.skill_list.delete(0,'end')
        self.skills=library(self.room.store)
        for path in sorted((Path(__file__).parent/'examples/agent-skills').glob('*.json')):
            skill=load_skill(path)
            if not any(s['name']==skill['name'] for s in self.skills): self.skills.append(skill)
        self.skills=[s for s in self.skills if not s.get('native')]
        self.skills=native_skills()+[s for s in self.skills if s['name'] not in {n['name'] for n in native_skills()}]
        for skill in self.skills: self.skill_list.insert('end',skill['name'])

    def import_skill(self):
        if self.running: return
        selected=filedialog.askopenfilename(parent=self.window,filetypes=[('Skill','*.md *.json')])
        if not selected: return
        try:
            skill=load_skill(selected)
            self.write(self.review,json.dumps(skill,ensure_ascii=False,indent=2),clear=True); self.tabs.select(self.approval_page)
            if not messagebox.askyesno(tr('导入技能'),tr('将此技能保存到本机？它不会自动取得工具权限。'),parent=self.window): return
            self.skills.append(skill); self.skill_list.insert('end',skill['name'])
            saved=json.loads(self.room.store.setting('agent_skills','[]'))
            self.room.store.set_settings(agent_skills=json.dumps([*saved,skill],ensure_ascii=False))
        except (OSError,ValueError) as e: self.phase.set(str(e))

    def inspect_skill(self):
        selected=self.skill_list.curselection()
        self.write(self.review,json.dumps([self.skills[i] for i in selected],ensure_ascii=False,indent=2),clear=True); self.tabs.select(self.approval_page)

    def start(self,demo=False):
        if self.running or self.room.running: return
        try:
            steps=int(self.steps.get()); parallel=int(self.parallel.get())
            if not 1<=steps<=100 or not 1<=parallel<=4: raise ToolError('步数为 1–100，并发数为 1–4。')
            topic=self.task.get('1.0','end-1c').strip()
            if demo and not topic: topic=tr('先讨论方案，再在项目目录创建一个简单的说明文件。')
            if not topic or len(topic)>16000: raise ToolError('任务目标为 1–16,000 字。')
            chosen=[self.targets[self.roster.get(i)] for i in self.roster.curselection()]
            if not demo and not chosen: raise ToolError('请选择参与协商的成员。')
            if not demo and (self.summary.get() not in self.targets or self.executor.get() not in self.targets): raise ToolError('请选择总结和执行模型。')
            if not demo and (self.tool_flags['desktop_inspect'].get() or self.tool_flags['desktop_action'].get()) and self.desktop_picker.current()<0:
                raise ToolError('请刷新并选择目标窗口，或关闭电脑操作工具。')
            planning=self.permission.get()=='计划 / 只读'
            index=self.desktop_picker.current()
            desktop=self.desktop_targets[index] if 0<=index<len(self.desktop_targets) else None
            from room_skill_catalog import directory
            broker=ToolBroker(self.workspace.get(),data_dir()/'agent-audit',read_only=planning,desktop_target=desktop,skill_dir=directory(self.room.store))
            tools=tuple(key for key,value in self.tool_flags.items() if value.get())
            from room_native_skills import choose_skills
            from room_skill_catalog import installed
            active_skills=choose_skills(topic,[self.skills[i] for i in self.skill_list.curselection()],self.auto_skills.get(),self.skills+installed(directory(self.room.store)))
            skills='\n\n'.join(json.dumps(s,ensure_ascii=False) for s in active_skills)
        except (ValueError,OSError) as e: self.phase.set(str(e)); return
        self.broker=broker; self.control=TaskControl(); self.pending=None
        previous_plan=self.last_plan if topic==self.last_plan_topic else ''
        self.task_snapshot=topic
        from uuid import uuid4
        session_dir=data_dir()/'agent-tasks'; session_dir.mkdir(parents=True,exist_ok=True)
        self.session_file=session_dir/(uuid4().hex+'.jsonl')
        if not demo: self.room.session_started('agent',topic,self.session_file)
        self.running=self.room.running=True; self.room.update_controls(); self.start_button.configure(state='disabled'); self.demo_button.configure(state='disabled'); self.stop_button.configure(state='normal')
        if demo:
            target=Target(Member('demo','流程演示 · 无模型')); chosen=[target]; summary=executor=target
            count=[0]
            def call(target,prompt,context):
                if not prompt.startswith(PROTOCOL): return '这是流程演示，不调用任何 AI；真实任务使用你配置的模型。'
                actions=[{'tool':'list_files','arguments':{'path':'.'},'reason':'演示项目目录读取核准'},
                         {'tool':'write_file','arguments':{'path':'modelroom-agent-demo.txt','content':'Model Room Agent approval demo\nCreated only after local administrator approval.\n'},'reason':'演示差异预览与核准写入'},
                         {'done':True,'summary':'演示已结束。请检查已核准操作的观察结果；拒绝的操作不会执行。'}]
                result=actions[min(count[0],2)]; count[0]+=1; return json.dumps(result,ensure_ascii=False)
        else:
            summary=self.targets[self.summary.get()]; executor=self.targets[self.executor.get()]
            images=list(self.images)
            codex_path=self.room.store.setting('codex_executable')
            def call(target,prompt,context):
                if images and (target.profile is None or target.profile.transport not in {'openai','anthropic'}): raise ReplyError('图片任务请使用支持视觉的 API 模型。')
                if target.member.id==CODEX:
                    with TemporaryDirectory(prefix='ModelRoom-Agent-model-') as empty:
                        return self.room.codex.ask(prompt,context,empty,False,codex_path,personality=target.member.personality)
                response=ask_profile(target.profile,prompt,context,target.key,personality=target.member.personality,
                    claude_client=self.room.claude,buddy_client=self.room.buddy,llama_client=self.room.local_models,images=images)
                return response.body
        self.write(self.transcript,'\n'+tr('新任务')+' · '+('DEMO / NO MODEL' if demo else topic)+'\n'+tr('项目目录')+': '+str(broker.root))
        self.write(self.transcript,tr('启用技能')+': '+', '.join(s['name'] for s in active_skills))
        self.permission_picker.configure(state='disabled')
        self.phase.set(tr('多模型协商'))
        def worker():
            try:
                result=run_task(('[DEMO / NO MODEL] '+topic) if demo else topic,chosen,summary,executor,call,broker,self.control,lambda event,value:self.events.put((event,value)),enabled_tools=tools,steps=steps,concurrency=parallel,skills=skills,plan_only=planning,previous_plan=previous_plan)
            except Exception as e: result=tr('任务未完成')+' · '+(str(e) if isinstance(e,(ReplyError,ValueError,OSError)) else tr('请检查模型连接。'))
            self.events.put(('done',result))
        threading.Thread(target=worker,daemon=True,name='ModelRoom-task').start()

    def decide(self,approved):
        if not self.pending or not self.control: return
        if self.control.answer(self.pending.id,approved,self.note.get('1.0','end-1c')):
            self.pending=None; self.approve_button.configure(state='disabled'); self.reject_button.configure(state='disabled')
            self.note.delete('1.0','end'); self.phase.set(tr('已核准' if approved else '已拒绝'))

    def poll(self):
        if self.closed: return
        try:
            while True:
                kind,value=self.events.get_nowait()
                if kind=='log':
                    self.write(self.transcript,f'[{value["stage"]}] {value["who"]}\n{value["text"]}')
                    if value['stage']=='plan':
                        self.last_plan=value['text']
                        self.last_plan_topic=self.task_snapshot
                        self.use_plan_button.pack(side='right')
                    if self.session_file:
                        try:
                            with self.session_file.open('a',encoding='utf-8') as f: f.write(json.dumps(value,ensure_ascii=False)+'\n')
                        except OSError: self.phase.set(tr('任务记录保存失败，当前界面仍可查看。'))
                elif kind=='phase': self.phase.set(tr(value))
                elif kind=='approval':
                    if self.control.stopped.is_set(): continue
                    if self.embedded: self.room.shell.show('agent')
                    self.pending=value; self.write(self.review,value.preview,clear=True); self.tabs.select(self.approval_page)
                    self.approve_button.configure(state='normal'); self.reject_button.configure(state='normal'); self.phase.set(tr('等待本机管理员核准'))
                elif kind=='done':
                    self.running=self.room.running=False; self.room.update_controls(); self.phase.set(value)
                    self.permission_picker.configure(state='readonly')
                    self.pending=None; self.approve_button.configure(state='disabled'); self.reject_button.configure(state='disabled')
                    self.start_button.configure(state='normal'); self.demo_button.configure(state='normal'); self.stop_button.configure(state='disabled')
                    self.write(self.transcript,value+'\nAudit: '+str(self.broker.audit))
                    if self.tool_flags['install_skill'].get():
                        selected={self.skills[i]['name'] for i in self.skill_list.curselection()}
                        self.load_saved_skills()
                        for i,skill in enumerate(self.skills):
                            if skill['name'] in selected: self.skill_list.selection_set(i)
                        if self.room.shell.active=='skills': self.room.shell.refresh_skills()
        except queue.Empty: pass
        self.poll_job=self.window.after(80,self.poll)

    def use_plan(self):
        if not self.running and self.last_plan:
            self.permission.set('执行 / 逐次核准'); self.phase.set(tr('计划已载入；点击开始后仍逐次核准。'))

    def stop(self):
        if self.control: self.control.stop()
        self.pending=None; self.approve_button.configure(state='disabled'); self.reject_button.configure(state='disabled')
        if self.broker: threading.Thread(target=self.broker.cancel,daemon=True).start()
        self.phase.set(tr('停止后续操作，等待已发出的请求结束…'))

    def shutdown(self):
        self.closed=True
        if self.control: self.control.stop()
        if self.broker: threading.Thread(target=self.broker.cancel,daemon=True).start()
        self.window.after_cancel(self.poll_job)

    def close(self):
        if self.running:
            if messagebox.askyesno(tr('停止任务'),tr('停止任务并等待当前请求结束？已执行的操作不会自动撤销。'),parent=self.window): self.stop()
            return
        self.shutdown(); self.window.destroy(); self.room.agent_window=None
        if self.embedded: self.room.shell.show("chat")

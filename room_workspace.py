"""Native desktop workspace inspired by project/session/plan Agent interfaces."""
import json,tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from room_locale import tr
from room_core import data_dir
from room_native_skills import native_skills
from room_task_tools import ToolBroker
from room_materials import snapshot
import room_style as palette
from room_home import Chip,logo,MODES,ICONS,AUTO,TALK

class WorkspaceShell:
    def __init__(self,room):
        self.room=room; self.active='chat'; self.project_base=None; self.file_paths={}
        self.sidebar=tk.Frame(room.root,width=236,bg=palette.SIDEBAR); self.sidebar.pack(side='left',fill='y'); self.sidebar.pack_propagate(False)
        self.mark=logo(33)
        tk.Label(self.sidebar,text='  Model Room',image=self.mark,compound='left',bg=palette.SIDEBAR,fg=palette.INK,font=(palette.FONT,14,'bold')).pack(anchor='w',padx=18,pady=(17,16))
        self.nav={}
        self.flow_panel=None
        self.auto_panel=None
        for key,icon,title,command in [
                ('home','edit','新聊天',room.new_room),
                ('skills','layers','技能库',lambda:self.show('skills')),
                ('files','folder','项目文件',lambda:self.show('files')),
                ('history','clock','任务记录',lambda:self.show('history'))]:
            b=Chip(self.sidebar,tr(title),command,icon,'nav')
            b.pack(fill='x',padx=12,pady=1)
            self.nav[key]=b
        tk.Frame(self.sidebar,height=1,bg=palette.LINE).pack(fill='x',padx=20,pady=(16,8))
        self.content=ttk.Frame(room.root); self.content.pack(fill='both',expand=True)
        top=tk.Frame(self.content,bg=palette.SURFACE,padx=15,pady=8); top.pack(fill='x')
        Chip(top,'',self.toggle_sidebar,'panel','flat').pack(side='left',padx=(0,8))
        self.breadcrumb=tk.StringVar()
        self.switches={}
        self.modes=tk.Frame(top,bg=palette.SURFACE)
        for i,key in enumerate(('agent','flow','chat','auto','talk')):
            chip=Chip(self.modes,tr(MODES[i]),lambda k=key:self.switch(k),ICONS[i],'segment')
            chip.pack(side='left',padx=1,**({'before':self.switches['agent']} if i in (AUTO,TALK) else {}))
            self.switches[key]=chip
        self.back=Chip(top,'',lambda:self.show('home'),'back','flat')
        self.api_panel=None
        self.api_return='chat'
        self.api_button=tk.Button(top,command=self.toggle_api_page,font=(palette.FONT,10),
            relief='flat',bd=0,highlightthickness=1,highlightcolor=palette.ACCENT,
            padx=10,pady=7,cursor='hand2',activebackground=palette.HOVER,activeforeground=palette.INK)
        self.api_button.pack(side='right',padx=(14,0))
        self.refresh_api_badge()
        self.crumb=ttk.Label(top,textvariable=self.breadcrumb,font=(palette.FONT,10),foreground=palette.MUTED)
        self.body=ttk.Frame(self.content); self.body.pack(fill='both',expand=True)
        self.pages={key:ttk.Frame(self.body) for key in (*self.nav,*self.switches,'api')}
        self.chat_host=self.pages['chat']; self.agent_host=self.pages['agent']
        self.build_skills(); self.build_files(); self.build_history(); self.show('chat')

    def toggle_sidebar(self):
        if self.sidebar.winfo_manager(): self.sidebar.pack_forget()
        else: self.sidebar.pack(side='left',fill='y',before=self.content)

    def refresh_api_badge(self):
        _,ids=self.room.local_models.api.info()
        state=(len(ids),self.active=='api')
        if getattr(self,'_badge',None)==state: return
        self._badge=state
        shade=palette.blend(palette.SURFACE,palette.GREEN,.12) if ids else palette.SURFACE
        text=tr('本地 API')+'   ·   '+(str(len(ids)) if ids else tr('未开启'))
        self.api_button.configure(text=('●  ' if ids else '○  ')+text,bg=shade,
            fg=palette.GREEN if ids else palette.MUTED,highlightbackground=palette.ACCENT if state[1] else shade)

    def switch(self,key):
        if key=='chat' and not self.room.running and self.active!='chat':
            from room_group import ALL_MEMBERS
            self.room.work_mode.set(False)
            self.room.recipient.set(ALL_MEMBERS)
            self.room.update_controls()
        if key=='agent': self.room.open_agent_workbench()
        else: self.show(key)

    def leave_session(self):
        # Save draft text in memory only. Do not carry targets or approval state between chats.
        drafts={}
        self.room.talk.save_draft()
        if self.auto_panel is not None and self.auto_panel.key is not None:
            self.room.auto_drafts[self.auto_panel.key]=self.auto_panel.entry.get('1.0','end-1c')
        if self.active in self.switches or self.active=='home': drafts['page']=self.active
        agent=self.room.agent_window
        if agent:
            drafts['agent']=(agent.task.get('1.0','end-1c'),agent.workspace.get(),agent.permission.get(),
                             agent.executor.get(),agent.summary.get(),[agent.roster.get(i) for i in agent.roster.curselection()],agent.images)
            agent.shutdown()
            agent.window.destroy()
            self.room.agent_window=None
        f=self.flow_panel
        if f:
            drafts['flow']=f.snapshot_draft()
            for child in self.pages['flow'].winfo_children(): child.destroy()
            self.flow_panel=None
        self.room.sessions.drafts.setdefault(self.room.current_room.id,{}).update(drafts)

    def restore_agent(self,agent):
        key=self.room.current_room.id
        draft=self.room.sessions.drafts.get(key,{}).get('agent')
        log=self.room.sessions.transcript(key,'agent')
        if log:
            agent.write(agent.transcript,log,clear=True)
            agent.task.delete('1.0','end')
        if draft:
            goal,workspace,policy,executor,summary,chosen,agent.images=draft
            agent.workspace.set(workspace)
            agent.permission.set(policy)
            agent.task.delete('1.0','end')
            agent.task.insert('1.0',goal)
            agent.executor.set(executor if executor in agent.targets else '')
            agent.summary.set(summary if summary in agent.targets else '')
            agent.roster.selection_clear(0,'end')
            for i,name in enumerate(agent.targets):
                if name in chosen: agent.roster.selection_set(i)

    def toggle_api_page(self):
        if self.active=='api':
            self.show(self.api_return if self.api_return!='agent' or self.room.agent_window else 'chat')
        else:
            self.show('api')

    def show(self,page):
        if page=='talk' and self.room.discussing:
            self.room.root.bell()
            return
        if self.auto_panel and self.auto_panel.stage=='review' and page!='auto':
            self.auto_panel.wrap.bell()
            return
        if self.active=='talk' and page!='talk':
            self.room.talk.save_draft()
            if page=='home' and self.home.mode==TALK: self.home.choice=''
        if page=='auto':
            if self.auto_panel is None:
                from room_auto_ui import AutoPanel
                self.auto_panel=AutoPanel(self.pages['auto'],self.room)
            self.auto_panel.refresh()
        if page=='flow':
            if self.flow_panel is None:
                from room_flow_ui import FlowPanel,show
                self.flow_panel=FlowPanel(self.pages['flow'],self.room)
                key=self.room.current_room.id
                draft=self.room.sessions.drafts.get(key,{}).get('flow')
                if draft: self.flow_panel.restore_draft(draft)
                log=self.room.sessions.transcript(key,'flow')
                if log:
                    show(self.flow_panel.log,log)
                    self.flow_panel.tabs.select(1)
            self.flow_panel.refresh()
        if page=='api':
            if self.active!='api': self.api_return=self.active
            if self.api_panel is None:
                from room_local_ui import LocalModelsPanel
                self.api_panel=LocalModelsPanel(self.pages['api'],self.room,workspace=True)
            self.api_panel.reload_models()
        entering_talk=page=='talk' and self.active!='talk'
        for frame in self.pages.values(): frame.pack_forget()
        self.pages[page].pack(fill='both',expand=True); self.active=page
        self.refresh_api_badge()
        self.crumb.pack_forget()
        self.back.pack_forget()
        self.modes.pack_forget()
        if page!='home':
            self.back.pack(side='left',padx=(0,6))
            if page in self.switches:
                self.modes.pack(side='left')
                for key,chip in self.switches.items():
                    chip.selected=key==page
                    chip.draw()
            else:
                self.breadcrumb.set(tr('本地 API') if page=='api' else self.nav[page].title)
                self.crumb.pack(side='left')
        for key,b in self.nav.items():
            b.selected=key==page
            b.draw()
        if page in self.switches and hasattr(self,'home') and list(self.switches)[self.home.mode]!=page:
            self.home.set_mode(list(self.switches).index(page))
        if page=='home':
            self.home.refresh()
            self.home.entry.focus_set()
        if page=='talk':
            self.room.talk.refresh(entering=entering_talk)
            self.room.talk.entry.focus_set()
        if page=='skills': self.refresh_skills()
        if page=='files': self.refresh_files()
        if page=='history': self.refresh_history()

    def build_skills(self):
        panel=self.pages['skills']
        ttk.Label(panel,text=tr('原生 Skills'),font=(palette.FONT,18,'bold')).pack(anchor='w',padx=22,pady=(20,7))
        ttk.Label(panel,text=tr('默认内置技能自动匹配任务；技能不会取得执行或核准权限。'),wraplength=700).pack(anchor='w',padx=22,pady=(0,12))
        path=ttk.Frame(panel)
        path.pack(fill='x',padx=22,pady=(0,12))
        ttk.Label(path,text=tr('技能下载目录')).pack(side='left',padx=(0,8))
        self.skill_path=tk.StringVar()
        ttk.Entry(path,textvariable=self.skill_path,width=12,state='readonly').pack(side='left',fill='x',expand=True)
        ttk.Button(path,text=tr('选择目录'),command=self.change_skills).pack(side='left',padx=6)
        ttk.Button(path,text=tr('恢复默认'),command=lambda:self.change_skills(True)).pack(side='left')
        self.skill_tree=ttk.Treeview(panel,columns=('name','description','tools'),show='headings',height=8)
        for col,title,width in [('name','技能',160),('description','用途',230),('tools','工具声明',320)]: self.skill_tree.heading(col,text=tr(title)); self.skill_tree.column(col,width=width)
        self.skill_tree.pack(fill='both',expand=True,padx=22)
        row=ttk.Frame(panel); row.pack(fill='x',padx=22,pady=14)
        for title,command in [('查看技能',self.inspect_skill),('导入 SKILL.md',self.import_skill),('在任务中使用',self.use_skill)]: ttk.Button(row,text=tr(title),command=command).pack(side='left',padx=(0,7))

    def change_skills(self,reset=False):
        from room_skill_catalog import set_directory
        if self.room.running:
            return messagebox.showwarning('Skills',tr('请等待当前任务结束。'),parent=self.room.root)
        selected='' if reset else filedialog.askdirectory(parent=self.room.root,title=tr('技能下载目录'),mustexist=True)
        if not reset and not selected: return
        try:
            set_directory(self.room.store,selected)
            self.refresh_skills()
            if self.room.agent_window: self.room.agent_window.load_saved_skills()
        except (ValueError,OSError) as exc: messagebox.showwarning('Skills',tr(str(exc)),parent=self.room.root)

    def refresh_skills(self):
        from room_skill_catalog import directory,library
        self.skill_path.set(str(directory(self.room.store)))
        self.skill_values=native_skills()+library(self.room.store)
        self.skill_tree.delete(*self.skill_tree.get_children())
        for i,s in enumerate(self.skill_values): self.skill_tree.insert('', 'end',iid=str(i),values=('/'+s['name'],s.get('description','Imported'),', '.join(s.get('tools',[]))))
    def inspect_skill(self):
        selected=self.skill_tree.selection()
        if not selected: return
        skill=self.skill_values[int(selected[0])]
        window=tk.Toplevel(self.room.root); window.title(skill['name']); window.geometry('750x500')
        text=tk.Text(window,wrap='word'); text.pack(fill='both',expand=True); text.insert('1.0',json.dumps(skill,ensure_ascii=False,indent=2)); text.configure(state='disabled')
    def import_skill(self):
        self.room.open_agent_workbench()
        if self.room.agent_window: self.room.agent_window.import_skill()
    def use_skill(self):
        selected=self.skill_tree.selection()
        if not selected: return
        name=self.skill_values[int(selected[0])]['name']; self.room.open_agent_workbench()
        if self.room.agent_window:
            for i,s in enumerate(self.room.agent_window.skills):
                if s['name']==name: self.room.agent_window.skill_list.selection_set(i)

    def build_files(self):
        panel=self.pages['files']; row=ttk.Frame(panel,padding=18); row.pack(fill='x')
        ttk.Label(row,text=tr('项目文件'),font=(palette.FONT,17,'bold')).pack(side='left')
        ttk.Button(row,text=tr('选择项目目录'),command=self.room.choose_folder).pack(side='right')
        ttk.Button(row,text=tr('刷新'),command=self.refresh_files).pack(side='right',padx=5)
        self.folder_label=tk.StringVar(); ttk.Label(panel,textvariable=self.folder_label).pack(anchor='w',padx=20)
        self.file_tree=ttk.Treeview(panel,show='tree'); self.file_tree.pack(fill='both',expand=True,padx=20,pady=12)
        self.file_tree.bind('<<TreeviewOpen>>',self.expand_folder)
        ttk.Button(panel,text=tr('将文件附加到输入框'),command=self.attach_file).pack(anchor='e',padx=20,pady=(0,18))
    def populate(self,parent,relative):
        if not self.project_base: return
        from room_task_tools import BLOCKED
        base=Path(self.project_base)/relative
        for path in sorted(base.iterdir(),key=lambda p:(not p.is_dir(),p.name.casefold()))[:150]:
            if path.name.startswith('.') or path.name.casefold() in BLOCKED or path.is_symlink(): continue
            info=path.lstat()
            if getattr(info,'st_file_attributes',0)&0x400: continue
            identifier=self.file_tree.insert(parent,'end',text=path.name+('/' if path.is_dir() else ''))
            self.file_paths[identifier]=path.relative_to(self.project_base)
            if path.is_dir(): self.file_tree.insert(identifier,'end',text='…')
    def refresh_files(self):
        self.file_tree.delete(*self.file_tree.get_children()); self.file_paths={}
        self.project_base=self.room.directory
        self.folder_label.set(self.project_base or tr('请先选择项目目录。'))
        if self.project_base:
            try: self.populate('','.')
            except OSError: self.folder_label.set(tr('无法读取目录。'))
    def expand_folder(self,_event=None):
        item=self.file_tree.focus(); relative=self.file_paths.get(item)
        if relative is None: return
        children=self.file_tree.get_children(item)
        if len(children)==1 and self.file_tree.item(children[0],'text')=='…':
            self.file_tree.delete(children[0])
            try: self.populate(item,relative)
            except OSError: pass
    def attach_file(self):
        if self.room.running: return
        selected=self.file_tree.selection()
        if not selected: return
        relative=self.file_paths.get(selected[0])
        if relative is None: return
        try:
            broker=ToolBroker(self.project_base,data_dir()/'agent-audit')
            path=broker.path(str(relative))
            if not path.is_file(): return
            if len(self.room.material_ui.items)>=12: raise ValueError('每条消息最多 12 个附件。')
            self.room.material_ui.items.append(snapshot(path,data_dir())); self.room.material_ui.refresh(); self.show('chat')
        except (OSError,ValueError) as e: messagebox.showinfo(tr('附件'),str(e),parent=self.room.root)

    def build_history(self):
        panel=self.pages['history']; ttk.Label(panel,text=tr('本机任务记录'),font=(palette.FONT,18,'bold')).pack(anchor='w',padx=20,pady=20)
        self.history=ttk.Treeview(panel,columns=('id','goal'),show='headings',height=8)
        self.history.heading('id',text=tr('任务')); self.history.heading('goal',text=tr('任务目标')); self.history.column('id',width=150)
        self.history.pack(fill='both',expand=True,padx=20)
        row=ttk.Frame(panel); row.pack(fill='x',padx=20,pady=18)
        ttk.Button(row,text=tr('查看记录'),command=self.inspect_history).pack(side='left')
        ttk.Button(row,text=tr('载入为新任务'),command=self.restore_history).pack(side='left',padx=8)
        ttk.Label(row,text=tr('历史核准永不恢复，也不会自动执行。'),wraplength=350).pack(side='left')
    def refresh_history(self):
        self.history.delete(*self.history.get_children()); self.history_files=[]
        folder=data_dir()/'agent-tasks'
        for path in sorted(folder.glob('*.jsonl'),key=lambda p:p.stat().st_mtime,reverse=True)[:30]:
            try:
                with path.open(encoding='utf-8') as f: first=json.loads(f.readline())
                i=len(self.history_files); self.history_files.append(path); self.history.insert('','end',iid=str(i),values=(path.stem[:10],first.get('text','')[:100]))
            except (OSError,ValueError): continue
    def history_text(self):
        selected=self.history.selection()
        if not selected: return ''
        path=self.history_files[int(selected[0])]
        with path.open(encoding='utf-8') as f: return f.read(2_000_000)
    def inspect_history(self):
        text=self.history_text()
        if not text: return
        window=tk.Toplevel(self.room.root); window.title(tr('任务记录')); window.geometry('800x600')
        widget=tk.Text(window,wrap='word'); widget.pack(fill='both',expand=True); widget.insert('1.0',text); widget.configure(state='disabled')
    def restore_history(self):
        if self.room.running: return
        text=self.history_text()
        if not text: return
        first=json.loads(text.splitlines()[0]); self.room.open_agent_workbench()
        if self.room.agent_window:
            task=self.room.agent_window; task.task.delete('1.0','end'); task.task.insert('1.0',first.get('text','')[:16000]); task.last_plan=''

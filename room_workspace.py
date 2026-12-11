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

class WorkspaceShell:
    def __init__(self,room):
        self.room=room; self.active='chat'; self.project_base=None; self.file_paths={}
        self.sidebar=tk.Frame(room.root,width=238,bg=palette.SIDEBAR); self.sidebar.pack(side='left',fill='y'); self.sidebar.pack_propagate(False)
        tk.Label(self.sidebar,text='Model Room',bg=palette.SIDEBAR,fg=palette.INK,font=(palette.FONT,15,'bold')).pack(anchor='w',padx=20,pady=(22,3))
        tk.Label(self.sidebar,text=tr('多模型 Agent · 本机工作空间'),bg=palette.SIDEBAR,fg=palette.MUTED).pack(anchor='w',padx=18,pady=(0,12))
        self.nav={}
        for key,icon,title,command in [('chat','◌','对话',lambda:self.show('chat')),('agent','◇','Agent 工作台',room.open_agent_workbench),('skills','◇','Skills 技能',lambda:self.show('skills')),('files','▱','项目文件',lambda:self.show('files')),('history','◷','任务记录',lambda:self.show('history'))]:
            b=ttk.Button(self.sidebar,text=icon+'  '+tr(title),command=command,style='Nav.TButton'); b.pack(fill='x',padx=12,pady=2); self.nav[key]=b
        ttk.Separator(self.sidebar).pack(fill='x',padx=16,pady=10)
        self.content=ttk.Frame(room.root); self.content.pack(fill='both',expand=True)
        top=ttk.Frame(self.content,padding=(24,15)); top.pack(fill='x')
        self.breadcrumb=tk.StringVar(value='Model Room  /  Chat')
        ttk.Label(top,textvariable=self.breadcrumb,font=(palette.FONT,11,'bold')).pack(side='left')
        ttk.Label(top,text=tr('本机管理员 · 逐次核准'),foreground=palette.MUTED).pack(side='right')
        ttk.Separator(self.content).pack(fill='x')
        self.body=ttk.Frame(self.content); self.body.pack(fill='both',expand=True)
        self.pages={key:ttk.Frame(self.body) for key in ('chat','agent','skills','files','history')}
        self.chat_host=self.pages['chat']; self.agent_host=self.pages['agent']
        self.build_skills(); self.build_files(); self.build_history(); self.show('chat')

    def show(self,page):
        for frame in self.pages.values(): frame.pack_forget()
        self.pages[page].pack(fill='both',expand=True); self.active=page
        self.breadcrumb.set('Model Room  /  '+{'chat':'Chat','agent':'Agent','skills':'Skills','files':'Files','history':'Activity'}[page])
        for key,b in self.nav.items(): b.configure(style='SelectedNav.TButton' if key==page else 'Nav.TButton')
        if page=='skills': self.refresh_skills()
        if page=='files': self.refresh_files()
        if page=='history': self.refresh_history()

    def build_skills(self):
        panel=self.pages['skills']
        ttk.Label(panel,text=tr('原生 Skills'),font=(palette.FONT,18,'bold')).pack(anchor='w',padx=22,pady=(20,7))
        ttk.Label(panel,text=tr('默认内置技能自动匹配任务；技能不会取得执行或核准权限。'),wraplength=700).pack(anchor='w',padx=22,pady=(0,12))
        self.skill_tree=ttk.Treeview(panel,columns=('name','description','tools'),show='headings',height=9)
        for col,title,width in [('name','技能',160),('description','用途',230),('tools','工具声明',320)]: self.skill_tree.heading(col,text=tr(title)); self.skill_tree.column(col,width=width)
        self.skill_tree.pack(fill='both',expand=True,padx=22)
        row=ttk.Frame(panel); row.pack(fill='x',padx=22,pady=14)
        for title,command in [('查看技能',self.inspect_skill),('导入 SKILL.md',self.import_skill),('在任务中使用',self.use_skill)]: ttk.Button(row,text=tr(title),command=command).pack(side='left',padx=(0,7))

    def refresh_skills(self):
        self.skill_values=native_skills()
        try: self.skill_values+=json.loads(self.room.store.setting('agent_skills','[]'))
        except ValueError: pass
        self.skill_tree.delete(*self.skill_tree.get_children())
        for i,s in enumerate(self.skill_values): self.skill_tree.insert('', 'end',iid=str(i),values=('/'+s['name'],s.get('description','Imported'),', '.join(s['tools'])))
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

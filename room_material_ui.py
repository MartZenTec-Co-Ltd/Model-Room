"""Composer attachment menu, local reference library and private inbox settings."""
import json,tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from pathlib import Path
from uuid import uuid4
from room_materials import snapshot,Library,reference_text,images_for,import_history
from room_core import data_dir
from room_locale import tr
from room_controls import ToggleSwitch

class ChatSwitch(ToggleSwitch):
    def configure(self,cnf=None,**kwargs):
        state=kwargs.get('state')
        if state is not None and hasattr(self,'enabled'): self.set_enabled(state!='disabled')
        return super().configure(cnf,**kwargs)
    config=configure

class ComposerTools:
    def __init__(self,room,parent,*,compact=False):
        self.room=room
        if not hasattr(room,'attachment_items'): room.attachment_items={}
        self.library=Library(room.store)
        row=ttk.Frame(parent); row.pack(fill='x',padx=12 if compact else 22,pady=(3,4) if compact else (0,4))
        self.plus=ttk.Button(row,text='＋',width=3,command=self.menu); self.plus.pack(side='left')
        ttk.Button(row,text=tr('附件 / 资料'),command=self.manage).pack(side='left',padx=5)
        self.label=tk.StringVar(); ttk.Label(row,textvariable=self.label,wraplength=430).pack(side='left')
        self.refresh()
    @property
    def items(self): return self.room.attachment_items.setdefault(self.room.current_room.id,[])
    def refresh(self): self.label.set(tr('已选资料')+f': {len(self.items)} · '+tr('发送时提供给所选模型') if self.items else '')
    def menu(self):
        if self.room.running: return
        menu=tk.Menu(self.room.root,tearoff=False)
        for title,command in [('上传文件',self.attach),('上传图片',lambda:self.attach(True)),('截图',self.capture),('新建资料夹',self.folder),('技能',self.skills),('导入对话',self.history),('资料库',self.manage),('计划',lambda:self.template('请先分析目标、约束和执行步骤，等待我确认后再执行。')),('创作 PPT',lambda:self.template('请讨论并制作一份可编辑的 PPT，使用 create_presentation 工具生成 .pptx，完成后申请打开。主题：')),('私有接口',lambda:interop_dialog(self.room))]:
            menu.add_command(label=tr(title),command=command)
        menu.tk_popup(self.plus.winfo_rootx(),self.plus.winfo_rooty()+self.plus.winfo_height())
    def attach(self,image=False):
        selected=filedialog.askopenfilenames(parent=self.room.root,filetypes=[('Image','*.png *.jpg *.jpeg *.webp *.bmp')] if image else [('Documents','*.txt *.md *.json *.csv *.docx *.pptx *.py *.js *.html'),('All','*.*')])
        errors=[]
        for path in selected:
            try:
                if len(self.items)>=12: raise ValueError('每条消息最多 12 个附件。')
                self.items.append(snapshot(path,data_dir()))
            except (ValueError,OSError) as e: errors.append(str(e))
        self.refresh()
        if errors: messagebox.showinfo(tr('附件'), '\n'.join(errors),parent=self.room.root)
    def capture(self):
        if not messagebox.askyesno(tr('截图'),tr('截取当前整个屏幕并附到消息？发送前可以移除，截图可能含私密信息。'),parent=self.room.root): return
        self.room.root.withdraw()
        def capture_now():
            try:
                from PIL import ImageGrab
                folder=data_dir()/'captures'; folder.mkdir(parents=True,exist_ok=True)
                path=folder/(uuid4().hex+'.png'); ImageGrab.grab().save(path)
                self.items.append(snapshot(path,data_dir())); self.refresh()
            except (OSError,ValueError) as e: self.room.activity.set(str(e))
            finally: self.room.root.deiconify()
        self.room.root.after(300,capture_now)
    def folder(self):
        if not self.room.directory: self.room.activity.set(tr('请先选择项目目录。')); return
        name=simpledialog.askstring(tr('新建资料夹'),tr('文件夹名称（仅一级名称）'),parent=self.room.root)
        if not name: return
        if name in {'.','..'} or any(c in name for c in '/\\:'):
            self.room.activity.set(tr('名称无效。')); return
        try: (Path(self.room.directory)/name).mkdir(); self.room.activity.set(tr('资料夹已创建。'))
        except OSError as e: self.room.activity.set(str(e))
    def skills(self): self.room.open_agent_workbench(); self.room.agent_window.import_skill()
    def template(self,text): self.room.work_mode.set(True); self.room.composer.delete('1.0','end'); self.room.composer.insert('1.0',text)
    def history(self):
        source=filedialog.askopenfilename(parent=self.room.root,filetypes=[('Model Room JSON','*.json')])
        if not source: return
        try:
            rows=import_history(source,self.room.store)
            if not messagebox.askyesno(tr('导入对话'),tr('导入到当前群聊？只导入文字，不导入配置、权限或执行操作。')+f' ({len(rows)})',parent=self.room.root): return
            for author,body in rows: self.room.append_message(self.room.current_room.id,'导入 · '+author,body,details={'imported':True})
        except (ValueError,OSError) as e: self.room.activity.set(str(e))
    def manage(self):
        window=tk.Toplevel(self.room.root); window.title(tr('附件与本地资料库')); window.geometry('700x460')
        items=self.items; saved=self.library.items(); listing=tk.Listbox(window,selectmode='extended',exportselection=False); listing.pack(fill='both',expand=True,padx=12,pady=12)
        entries=[('pending',i) for i in items]+[('library',i) for i in saved]
        for kind,item in entries: listing.insert('end',('✓ ' if kind=='pending' else '📚 ')+item['name'])
        def chosen(): return [entries[i][1] for i in listing.curselection()]
        def add():
            ids={i['id'] for i in items}
            items.extend(i for i in chosen() if i['id'] not in ids and len(items)<12); self.refresh(); window.destroy()
        def remove():
            ids={i['id'] for i in chosen()}; items[:]=[i for i in items if i['id'] not in ids]; self.refresh(); window.destroy()
        def find():
            query=simpledialog.askstring(tr('资料库'),tr('搜索文字'),parent=window)
            if query:
                results=self.library.search(query); listing.selection_clear(0,'end')
                for n,(kind,item) in enumerate(entries):
                    if kind=='library' and any(i['id']==item['id'] for i in results): listing.selection_set(n)
        def unindex():
            ids={i['id'] for i in chosen()}
            self.room.store.set_settings(material_library=json.dumps([i for i in self.library.items() if i['id'] not in ids],ensure_ascii=False)); window.destroy()
        row=ttk.Frame(window); row.pack(fill='x',padx=12,pady=12)
        for title,command in [('加入本条消息',add),('从本条消息移除',remove),('存入资料库',lambda:(self.library.add(chosen()),window.destroy())),('移出资料库',unindex),('搜索',find)]: ttk.Button(row,text=tr(title),command=command).pack(side='left',padx=3)
        ttk.Label(window,text=tr('资料库保存在本机；只有加入消息并发送的资料才会交给模型。'),wraplength=650).pack(pady=8)
    def payload(self): return reference_text(self.items),images_for(self.items)
    def launch_task(self):
        try: references,images=self.payload()
        except ValueError as e: self.room.activity.set(str(e)); return
        self.room.open_agent_workbench()
        if not self.room.agent_window: return
        window=self.room.agent_window
        text=self.room.composer.get('1.0','end-1c')
        window.task.delete('1.0','end'); window.task.insert('1.0',text+('\n\nAttached references (first 12,000 characters):\n'+references[:12000] if references else ''))
        window.images=images
        if images:
            eligible=[(i,name) for i,name in enumerate(window.targets) if window.targets[name].profile and window.targets[name].profile.transport in {'openai','anthropic'}]
            window.roster.selection_clear(0,'end')
            for i,name in eligible: window.roster.selection_set(i)
            if eligible:
                window.summary.set(eligible[0][1]); window.executor.set(eligible[-1][1])
            else: window.phase.set(tr('请先配置支持视觉的 API 模型。'))
        window.window.lift()

def interop_dialog(room):
    window=tk.Toplevel(room.root); window.title(tr('私有接口 · 仅本机')); window.geometry('600x300')
    panel=ttk.Frame(window,padding=20); panel.pack(fill='both',expand=True)
    enabled=tk.BooleanVar(value=bool(room.interop.server)); status=tk.StringVar()
    def update():
        try:
            if enabled.get(): room.interop.start()
            else: room.interop.close()
            info=room.interop.connection(); status.set(info.get('base_url',tr('已关闭')))
        except OSError as e: status.set(str(e)); enabled.set(False)
    row=ttk.Frame(panel); row.pack(fill='x'); ttk.Label(row,text=tr('启用本机私有接口')).pack(side='left'); ToggleSwitch(row,enabled,command=update).pack(side='right')
    ttk.Label(panel,textvariable=status).pack(anchor='w',pady=14)
    ttk.Label(panel,text=tr('仅监听 127.0.0.1，Bearer token 鉴权。外部软件只能投递草稿，不能发起执行或核准操作。重启后默认关闭，密钥重新生成。'),wraplength=550).pack(anchor='w')
    def copy():
        room.root.clipboard_clear(); room.root.clipboard_append(json.dumps(room.interop.connection(),indent=2))
    ttk.Button(panel,text=tr('复制连接信息（含密钥）'),command=copy).pack(anchor='e',pady=14); update()

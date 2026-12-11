"""Local GGUF lifecycle and opt-in downloads; all Tk access stays on the main thread."""
from dataclasses import replace
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
from uuid import uuid4
import webbrowser

from room_controls import SettingsScroll,ToggleSwitch
from room_core import data_dir
from room_llama import LocalModel,load_local_models,save_local_models,detect_llama,available_memory,validate_model
from room_llama_runtime import install_runtime
from room_model_downloads import list_gguf,download_gguf
from room_locale import tr,DisplayVar,EnumCombo
import room_style as palette


class LocalModelsPanel:
    def __init__(self,parent,room):
        self.room=room
        self.manager=room.local_models
        self.frame=ttk.Frame(parent); self.frame.pack(fill='both',expand=True)
        self.scroll=SettingsScroll(self.frame)
        self.scroll.pack(fill='both',expand=True)
        panel=self.scroll.panel
        self.models=load_local_models(room.store)
        self.results=queue.Queue()
        self.busy=False
        self.cancel=threading.Event()
        self.selected_id=None
        self.engine=tk.StringVar(value=room.store.setting('llama_executable') or detect_llama(directory=data_dir()))
        self.name=tk.StringVar(); self.path=tk.StringVar()
        self.context=tk.StringVar(value='4096'); self.layers=tk.StringVar(value='0')
        self.threads=tk.StringVar(value='4'); self.tokens=tk.StringVar(value='512')
        self.template=tk.StringVar(value='')
        self.repo=tk.StringVar(value='ggml-org/gemma-3-1b-it-GGUF')
        self.token=tk.StringVar(); self.file=tk.StringVar()
        self.destination=tk.StringVar(value=room.store.setting('gguf_download_directory') or str(data_dir()/'models'))
        self.license_ok=tk.BooleanVar(value=False)
        self.status=DisplayVar(value='每个模型独立启动，可同时运行多个模型。文件大小不包含上下文缓存和运行开销。')
        ttk.Label(panel,text=tr('本机 GGUF 模型'),font=(palette.FONT,17,'bold')).pack(anchor='w',pady=(0,10))
        self.note(panel,'基于 llama.cpp。选择引擎、导入 GGUF、启动后加入群聊；支持多个独立进程，不自动下载大模型。')
        total,free=available_memory()
        self.memory=ttk.Label(panel,text=tr('内存')+f' {total/1024**3:.1f} GiB · '+tr('当前可用')+f' {free/1024**3:.1f} GiB')
        self.memory.pack(anchor='w',pady=8)
        ttk.Label(panel,text='llama-server').pack(anchor='w',pady=(12,5))
        ttk.Entry(panel,textvariable=self.engine).pack(fill='x')
        self.buttons(panel,('自动检测引擎',self.detect_engine),('选择引擎',self.choose_engine),('保存引擎',self.save_engine))
        self.buttons(panel,('下载 CPU 引擎',lambda:self.get_engine('cpu')),('下载 Vulkan 引擎',lambda:self.get_engine('vulkan')))
        ttk.Separator(panel).pack(fill='x',pady=15)
        self.tree=ttk.Treeview(panel,columns=('name','state'),show='headings',height=5,selectmode='browse')
        self.tree.heading('name',text=tr('本机模型')); self.tree.heading('state',text=tr('运行状态'))
        self.tree.column('name',width=270); self.tree.column('state',width=120)
        self.tree.pack(fill='x')
        self.tree.bind('<<TreeviewSelect>>',self.select)
        self.buttons(panel,('导入 GGUF',self.import_model),('保存模型配置',self.save_model),('移除配置',self.remove_model))
        self.buttons(panel,('启动模型',self.start_model),('停止模型',self.stop_model),('加入本群',self.join_room),('查看引擎日志',self.show_log))
        self.buttons(panel,('全部启动',self.start_all),('全部停止',self.stop_all))
        for caption,variable in (('模型名称',self.name),('GGUF 路径',self.path)):
            ttk.Label(panel,text=tr(caption)).pack(anchor='w',pady=(9,4))
            ttk.Entry(panel,textvariable=variable).pack(fill='x')
        grid=ttk.Frame(panel); grid.pack(fill='x',pady=10)
        for index,(caption,var) in enumerate((('上下文 tokens',self.context),('GPU 层数（0=CPU，-1=尽量全部）',self.layers),('CPU 线程',self.threads),('最大回复 tokens',self.tokens))):
            ttk.Label(grid,text=tr(caption),wraplength=250).grid(row=index,column=0,sticky='w',pady=4)
            ttk.Entry(grid,textvariable=var,width=12).grid(row=index,column=1,sticky='w',padx=14,pady=4)
        ttk.Label(panel,text=tr('聊天模板（留空使用模型内置）')).pack(anchor='w',pady=(5,4))
        ttk.Combobox(panel,textvariable=self.template,values=('','chatml','llama3','gemma','deepseek','phi3'),state='readonly').pack(fill='x')
        self.note(panel,'GPU 加速需要对应引擎和驱动。多个进程共享内存/显存；Gemma、DeepSeek、Kimi 仅支持当前引擎兼容且资源足够的 GGUF。')
        ttk.Separator(panel).pack(fill='x',pady=18)
        ttk.Label(panel,text=tr('下载 GGUF'),font=(palette.FONT,13,'bold')).pack(anchor='w')
        ttk.Label(panel,text=tr('Hugging Face 仓库（owner/name）')).pack(anchor='w',pady=(10,4))
        ttk.Combobox(panel,textvariable=self.repo,values=('ggml-org/gemma-3-1b-it-GGUF',
            'bartowski/DeepSeek-R1-Distill-Qwen-1.5B-GGUF','unsloth/Kimi-K2-Thinking-GGUF')).pack(fill='x')
        ttk.Label(panel,text=tr('Hugging Face Token（可选，仅内存保存）')).pack(anchor='w',pady=(10,4))
        ttk.Entry(panel,textvariable=self.token,show='●').pack(fill='x')
        self.buttons(panel,('读取 GGUF 文件',self.lookup),('模型说明与许可证',lambda:webbrowser.open('https://huggingface.co/'+self.repo.get().strip())))
        self.files=ttk.Combobox(panel,textvariable=self.file,state='readonly')
        self.files.pack(fill='x')
        ttk.Label(panel,text=tr('下载目录')).pack(anchor='w',pady=(10,4))
        ttk.Entry(panel,textvariable=self.destination).pack(fill='x')
        self.buttons(panel,('选择下载目录',self.pick_destination))
        row=ttk.Frame(panel); row.pack(fill='x',pady=10)
        ttk.Label(row,text=tr('我已确认模型许可证和使用条件'),wraplength=400).pack(side='left')
        ToggleSwitch(row,self.license_ok,label=tr('我已确认模型许可证和使用条件')).pack(side='right')
        self.buttons(panel,('下载选中文件',self.download),('取消下载',self.cancel.set))
        ttk.Label(panel,textvariable=self.status,wraplength=540,foreground=palette.MUTED,justify='left').pack(fill='x',pady=12)
        self.file_rows=[]
        self.draw()
        self.job=self.frame.after(120,self.poll)
        self.frame.bind('<Destroy>',self.destroyed,add='+')

    @staticmethod
    def note(panel,text):
        ttk.Label(panel,text=tr(text),wraplength=540,foreground=palette.MUTED,justify='left').pack(fill='x',pady=7)

    @staticmethod
    def buttons(panel,*actions):
        row=ttk.Frame(panel); row.pack(fill='x',pady=(8,0))
        for caption,command in actions:
            ttk.Button(row,text=tr(caption),command=command).pack(side='left',padx=(0,6))

    def selected(self):
        ids=self.tree.selection()
        return next((model for model in self.models if ids and model.id==ids[0]),None)

    def draw(self):
        selected=self.tree.selection()
        states=self.manager.states()
        self.tree.delete(*self.tree.get_children())
        labels={'starting':'正在加载','running':'运行中','failed':'启动失败','stopped':'已停止'}
        for model in self.models:
            self.tree.insert('', 'end',iid=model.id,values=(model.name,tr(labels.get(states.get(model.id,'stopped'),'已停止'))))
        if selected and selected[0] in self.tree.get_children(): self.tree.selection_set(selected[0])

    def select(self,_event=None):
        if model:=self.selected():
            self.selected_id=model.id
            for var,value in ((self.name,model.name),(self.path,model.path),(self.context,model.context),
                              (self.layers,model.gpu_layers),(self.threads,model.threads),(self.tokens,model.max_tokens),(self.template,model.template)):
                var.set(str(value))

    def import_model(self):
        path=filedialog.askopenfilename(parent=self.frame.winfo_toplevel(),title=tr('导入 GGUF'),filetypes=[('GGUF','*.gguf')])
        if path:
            self.selected_id=None
            self.tree.selection_remove(*self.tree.selection())
            self.name.set(Path(path).stem[:28]); self.path.set(path)
            self.status.set('请选择配置后保存模型；不会自动启动。')

    def save_model(self):
        if self.room.running:
            self.status.set('请先停止讨论再修改模型配置。'); return
        try:
            model=LocalModel(self.selected_id or uuid4().hex,self.name.get().strip(),self.path.get().strip(),
                int(self.context.get()),int(self.layers.get()),int(self.threads.get()),self.template.get(),int(self.tokens.get()))
            validate_model(model)
            if model.id in self.manager.states():
                raise ValueError('请先停止模型，再修改它的运行配置。')
            updated=[model if row.id==model.id else row for row in self.models]
            if not any(row.id==model.id for row in self.models): updated.append(model)
            save_local_models(self.room.store,updated); self.models=updated
            self.draw(); self.tree.selection_set(model.id); self.select()
            self.status.set('模型配置已保存。')
        except (OSError,ValueError) as error: self.status.set(str(error))

    def remove_model(self):
        if model:=self.selected():
            if model.id in self.manager.states():
                self.status.set('请先停止模型。'); return
            self.models=[row for row in self.models if row.id!=model.id]
            save_local_models(self.room.store,self.models); self.draw()
            self.selected_id=None
            self.status.set('配置已移除，GGUF 文件保留。')

    def detect_engine(self):
        self.engine.set(detect_llama(directory=data_dir()))
        self.status.set('已找到引擎，保存后可使用。' if self.engine.get() else '未找到引擎，可选择程序或下载官方版本。')

    def choose_engine(self):
        path=filedialog.askopenfilename(parent=self.frame.winfo_toplevel(),title=tr('选择引擎'))
        if path: self.engine.set(path)

    def save_engine(self):
        if not detect_llama(self.engine.get()): self.status.set('引擎路径无效。'); return False
        self.room.store.set_settings(llama_executable=self.engine.get())
        self.manager.engine=self.engine.get()
        self.status.set('引擎路径已保存。')
        return True

    def run(self,work,done):
        if self.busy: self.status.set('请等待当前下载或查询结束。'); return
        self.busy=True; self.cancel.clear()
        def task():
            try: self.results.put(('done',work(),done))
            except Exception as error: self.results.put(('error',str(error),None))
        threading.Thread(target=task,daemon=True).start()

    def get_engine(self,flavor):
        self.status.set('正在下载并校验官方 llama.cpp 引擎…')
        def completed(path): self.engine.set(path); self.save_engine()
        self.run(lambda:install_runtime(flavor,data_dir()),completed)

    def start_model(self):
        if self.room.running: self.status.set('请先停止讨论再启动模型。'); return
        if model:=self.selected(): self.start_models([model])

    def start_all(self):
        if self.room.running: self.status.set('请先停止讨论再启动模型。'); return
        self.start_models([model for model in self.models if model.id not in self.manager.states()])

    def start_models(self,models):
        if not models:
            self.status.set('请先导入并保存模型配置。'); return
        try:
            size=sum(validate_model(model) for model in models)
            total,free=available_memory()
            if free and size>free*.7 and not messagebox.askyesno(tr('本机模型'),tr('模型文件合计接近或超过可用内存，实际还需要上下文缓存。仍要尝试启动吗？'),parent=self.frame.winfo_toplevel()):
                return
            if not self.save_engine(): return
            for model in models: self.manager.start(model)
            self.draw()
            self.status.set('正在加载模型，完成后可加入群聊。')
        except (OSError,ValueError,RuntimeError) as error: self.status.set(str(error))
        except Exception as error: self.status.set(str(error))

    def stop_model(self):
        if self.room.running: self.status.set('请先停止讨论，再停止模型。'); return
        if model:=self.selected(): self.manager.stop(model.id); self.draw()

    def stop_all(self):
        if self.room.running: self.status.set('请先停止讨论，再停止模型。'); return
        for key in list(self.manager.states()): self.manager.stop(key)
        self.draw()

    def join_room(self):
        from room_group import Member,save_members,MAX_MEMBERS
        if self.room.running: self.status.set('请先停止讨论再更改群成员。'); return
        model=self.selected()
        if not model or self.manager.states().get(model.id)!='running': self.status.set('请先启动并等待模型加载完成。'); return
        self.room.sync_local_connections()
        profile=next((row for row in self.room.profiles if row.id=='llama-'+model.id),None)
        if not profile: return
        if any(member.provider_id==profile.id for member in self.room.members): self.status.set('这个模型已在本群。'); return
        if len(self.room.members)>=MAX_MEMBERS: self.status.set('本群模型席位已满。'); return
        name=model.name
        if name.casefold() in {member.name.casefold() for member in self.room.members}: name=name[:22]+' '+model.id[:4]
        save_members(self.room.store,self.room.current_room.id,[*self.room.members,Member(uuid4().hex,name,profile.id,model.id)])
        self.room.refresh_connections(); self.status.set('本机模型已加入当前群聊。')

    def show_log(self):
        model=self.selected()
        row=self.manager.instances.get(model.id) if model else None
        if row and row['log'].exists():
            with row['log'].open('rb') as log:
                log.seek(max(0,row['log'].stat().st_size-6000))
                text=log.read().decode('utf-8',errors='replace')
            messagebox.showinfo(tr('引擎日志（仅本机）'),text,parent=self.frame.winfo_toplevel())

    def lookup(self):
        repo,token=self.repo.get().strip(),self.token.get().strip()
        def completed(rows):
            self.license_ok.set(False)
            self.file_rows=rows
            self.files.configure(values=[row['name']+f" · {row['size']/1024**3:.2f} GiB" for row in rows])
            self.files.current(0); self.status.set('请选择所需量化或分片，确认许可证后下载。')
        self.run(lambda:list_gguf(repo,token),completed)

    def pick_destination(self):
        path=filedialog.askdirectory(parent=self.frame.winfo_toplevel(),initialdir=self.destination.get() if Path(self.destination.get()).is_dir() else str(Path.home()))
        if path: self.destination.set(path)

    def download(self):
        if not self.license_ok.get(): self.status.set('请先查看并确认模型许可证和使用条件。'); return
        index=self.files.current()
        if index<0 or index>=len(self.file_rows): self.status.set('请先读取并选择一个 GGUF 文件。'); return
        item=dict(self.file_rows[index]); directory=self.destination.get(); token=self.token.get().strip()
        if item['repo']!=self.repo.get().strip():
            self.status.set('仓库已改变，请重新读取文件列表。'); return
        self.room.store.set_settings(gguf_download_directory=directory)
        import time
        last=[0.0]
        def progress(done,total):
            if time.monotonic()-last[0]>.2 or done==total:
                self.results.put(('progress',f'{done/1024**2:.1f} / {total/1024**2:.1f} MiB',None)); last[0]=time.monotonic()
        def completed(path):
            self.path.set(path); self.name.set(Path(path).stem[:28]); self.selected_id=None
            self.tree.selection_remove(*self.tree.selection())
            self.status.set('GGUF 下载完成并校验。分片模型需下载所有分片，再保存第一分片。')
        self.run(lambda:download_gguf(item,directory,token=token,cancel=self.cancel,progress=progress),completed)

    def poll(self):
        for _ in range(30):
            try: kind,value,done=self.results.get_nowait()
            except queue.Empty: break
            if kind=='progress': self.status.set(value)
            else:
                self.busy=False
                if kind=='done': done(value)
                else: self.status.set(value)
        states=self.manager.states()
        if getattr(self,'last_states',None)!=states:
            self.last_states=states; self.draw()
        self.job=self.frame.after(120,self.poll)

    def destroyed(self,event):
        if event.widget is self.frame:
            self.cancel.set()
            if self.job: self.frame.after_cancel(self.job); self.job=None

"""Local GGUF lifecycle and opt-in downloads; all Tk access stays on the main thread."""
from dataclasses import replace
from pathlib import Path
import os
import sys
import room_compute as compute
import queue
import sqlite3
import threading
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
from uuid import uuid4
import webbrowser

from room_controls import SettingsScroll,ToggleSwitch
from room_core import data_dir,ReplyError
from room_llama import LocalModel,load_local_models,save_local_models,detect_llama,available_memory,validate_model,import_gguf
from room_llama_runtime import install_runtime
from room_model_downloads import list_gguf,download_gguf
from room_locale import tr,DisplayVar,EnumCombo
import room_style as palette


class LocalModelsPanel:
    def __init__(self,parent,room,*,workspace=False):
        self.room=room
        self.workspace=workspace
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
        if workspace:
            self.build_workspace(panel)
            self.job=self.frame.after(200,self.poll)
            self.frame.bind('<Destroy>',self.destroyed,add='+')
            return
        self.repo=tk.StringVar(value='ggml-org/gemma-3-1b-it-GGUF')
        self.token=tk.StringVar(); self.file=tk.StringVar()
        self.destination=tk.StringVar(value=room.store.setting('gguf_download_directory') or str(data_dir()/'models'))
        self.license_ok=tk.BooleanVar(value=False)
        self.status=DisplayVar(value='选择 GGUF 后立即保存到列表。无需登录，启动时才加载权重。')
        ttk.Label(panel,text=tr('本机 GGUF 模型'),font=(palette.FONT,17,'bold')).pack(anchor='w',pady=(0,10))
        self.note(panel,'基于 llama.cpp。选择引擎、导入 GGUF、启动后加入群聊；支持多个独立进程，不自动下载大模型。')
        total,free=available_memory()
        self.memory=ttk.Label(panel,text=tr('内存')+f' {total/1024**3:.1f} GiB · '+tr('当前可用')+f' {free/1024**3:.1f} GiB')
        self.memory.pack(anchor='w',pady=8)
        ttk.Label(panel,text='llama-server').pack(anchor='w',pady=(12,5))
        ttk.Entry(panel,textvariable=self.engine).pack(fill='x')
        self.buttons(panel,('自动检测引擎',self.detect_engine),('选择引擎',self.choose_engine),('保存引擎',self.save_engine))
        if os.name=='nt':
            self.buttons(panel,('下载 CPU 引擎',lambda:self.get_engine('cpu')),('下载 Vulkan 引擎',lambda:self.get_engine('vulkan')))
        elif sys.platform.startswith('linux'):
            self.note(panel,'Linux · llama-server   /   Vulkan · CUDA · HIP (ROCm)')
        ttk.Separator(panel).pack(fill='x',pady=15)
        self.tree=ttk.Treeview(panel,columns=('name','state'),show='headings',height=5,selectmode='browse')
        self.tree.heading('name',text=tr('本机模型')); self.tree.heading('state',text=tr('运行状态'))
        self.tree.column('name',width=270); self.tree.column('state',width=120)
        self.tree.pack(fill='x')
        self.tree.bind('<<TreeviewSelect>>',self.select)
        self.buttons(panel,('导入 GGUF',self.import_model),('保存模型配置',self.save_model),('移除配置',self.remove_model))
        ttk.Label(panel,textvariable=self.status,wraplength=510,foreground=palette.ACCENT,justify='left').pack(fill='x',pady=(6,0))
        self.buttons(panel,('启动模型',self.start_model),('停止模型',self.stop_model),('加入本群',self.join_room),('查看引擎日志',self.show_log))
        self.buttons(panel,('全部启动',self.start_all),('全部停止',self.stop_all))
        self.build_compute(panel)
        self.build_api(panel)
        for caption,variable in (('模型名称',self.name),('GGUF 路径',self.path)):
            ttk.Label(panel,text=tr(caption)).pack(anchor='w',pady=(9,4))
            ttk.Entry(panel,textvariable=variable).pack(fill='x')
        grid=ttk.Frame(panel); grid.pack(fill='x',pady=10)
        for index,(caption,var) in enumerate((('上下文 tokens',self.context),('CPU 线程',self.threads),('最大回复 tokens',self.tokens))):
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
        if self.models:
            self.tree.selection_set(self.models[0].id)
            self.select()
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

    def build_workspace(self,panel):
        self.status=DisplayVar(value='')
        head=ttk.Frame(panel)
        head.pack(fill='x',pady=(0,12))
        ttk.Button(head,text='←  '+tr('返回'),command=self.room.shell.toggle_api_page).pack(side='left',padx=(0,12))
        ttk.Label(head,text=tr('本地 API'),font=(palette.FONT,19,'bold')).pack(side='left')
        self.import_button=ttk.Button(head,text='＋  '+tr('导入 GGUF'),command=self.import_model,style='API.TButton')
        self.import_button.pack(side='right')
        self.options_button=ttk.Button(head,text=tr('模型设置'),command=self.open_model_settings)
        self.options_button.pack(side='right',padx=8)
        table=ttk.Frame(panel)
        table.pack(fill='x')
        self.tree=ttk.Treeview(table,columns=('name','state'),show='headings',height=3,selectmode='browse')
        self.tree.heading('name',text=tr('本机模型'),anchor='w')
        self.tree.heading('state',text=tr('运行状态'),anchor='w')
        self.tree.column('name',width=350,minwidth=120)
        self.tree.column('state',width=190,minwidth=115,stretch=False)
        bar=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y')
        self.tree.pack(fill='x',expand=True)
        self.tree.bind('<<TreeviewSelect>>',self.select)
        controls=ttk.Frame(panel)
        controls.pack(fill='x',pady=(10,0))
        self.start_button=ttk.Button(controls,text=tr('启动模型'),command=self.start_model)
        self.start_button.pack(side='left')
        self.stop_button=ttk.Button(controls,text=tr('停止模型'),command=self.stop_model)
        self.stop_button.pack(side='left',padx=8)
        self.capacity=tk.StringVar()
        self.capacity_picker=ttk.Combobox(controls,textvariable=self.capacity,width=10,state='disabled',
            values=('4096','8192','16384','32768','65536','131072'))
        self.capacity_picker.pack(side='right')
        self.capacity_picker.bind('<<ComboboxSelected>>',self.set_capacity)
        ttk.Label(controls,text=tr('上下文 tokens')).pack(side='right',padx=10)
        self.build_compute(panel)
        ttk.Label(panel,textvariable=self.status,foreground=palette.MUTED,wraplength=675,justify='left').pack(anchor='w',pady=(7,0))
        self.build_api(panel)

    def build_compute(self,panel):
        row=ttk.Frame(panel)
        row.pack(fill='x',pady=(11,0))
        self.devices=()
        self.device_id=''
        self.mode=ttk.Combobox(row,width=13,state='readonly',values=(
            tr('自动选择'),'CPU','GPU',tr('手动分层')))
        self.mode.current(0)
        self.mode.pack(side='left',padx=(0,7))
        self.mode.bind('<<ComboboxSelected>>',self.change_compute)
        self.scan=ttk.Button(row,text=tr('检测显卡'),command=self.detect_devices)
        self.scan.pack(side='right',padx=(7,0))
        self.layer_box=ttk.Frame(row)
        ttk.Label(self.layer_box,text=tr('GPU 层数')).pack(side='left',padx=5)
        self.layer_input=ttk.Spinbox(self.layer_box,from_=1,to=1000,width=5,textvariable=self.layers,command=self.change_compute)
        self.layer_input.pack(side='left')
        self.layer_input.bind('<Return>',self.change_compute)
        self.layer_input.bind('<FocusOut>',self.change_compute)
        self.device_picker=ttk.Combobox(row,width=9,state='readonly')
        self.device_picker.pack(side='left',fill='x',expand=True)
        self.device_picker.bind('<<ComboboxSelected>>',self.pick_gpu)
        self.runtime=ttk.Label(panel,foreground=palette.ACCENT,wraplength=670 if self.workspace else 480)
        self.runtime.pack(fill='x',pady=(4,0))
        self.device_labels()

    def device_labels(self):
        self.device_keys=['']+[d.id for d in self.devices]
        names=[tr('自动选卡')]+[d.label() for d in self.devices]
        if self.device_id and self.device_id not in self.device_keys:
            names.append(self.device_id)
            self.device_keys.append(self.device_id)
        self.device_picker.configure(values=names)
        self.device_picker.current(self.device_keys.index(self.device_id))

    def detect_devices(self):
        if self.busy: return
        if self.workspace:
            self.engine.set(self.room.store.setting('llama_executable') or detect_llama(directory=data_dir()))
        engine=detect_llama(self.engine.get(),data_dir())
        if not engine:
            self.status.set('未找到引擎，可选择程序或下载官方版本。')
            if self.workspace: self.open_model_settings()
            return
        self.runtime.configure(text=tr('正在检测显卡…'))
        def done(devices):
            self.devices=devices
            self.device_labels()
            self.update_compute()
            if not devices:
                self.runtime.configure(text=tr('当前引擎未找到可用 GPU，请检查驱动及 llama-server 后端，或选择 CPU。'))
            elif not self.selected() or not self.manager.compute_status(self.selected().id):
                self.runtime.configure(text='GPU × '+str(len(devices))+'   ·   '+tr('自动选卡')+'   '+compute.preferred(devices).label())
        self.run(lambda:compute.probe(engine)[1],done)

    def pick_gpu(self,_event=None):
        self.device_id=self.device_keys[self.device_picker.current()]
        self.change_compute()

    def update_compute(self):
        model=self.selected()
        locked=not model or self.manager.states().get(model.id) in ('starting','running')
        self.mode.configure(state='disabled' if locked else 'readonly')
        self.device_picker.configure(state='readonly' if not locked and self.mode.current()>=2 else 'disabled')
        if self.mode.current()==3:
            if not self.layer_box.winfo_manager():
                self.layer_box.pack(side='right',before=self.device_picker)
            self.layer_input.configure(state='disabled' if locked else 'normal')
        else: self.layer_box.pack_forget()
        actual=self.manager.compute_status(model.id) if model else ''
        if actual:
            self.runtime.configure(text=tr('实际运行')+'   '+actual)
        elif locked:
            self.runtime.configure(text='')
        elif self.mode.current()==3:
            self.runtime.configure(text=tr('手动模式请设置 GPU 层数为 1–1000 或 -1。'))
        else:
            self.runtime.configure(text=tr('选择 GPU 模式后可指定显卡。自动模式优先独显。'))

    def change_compute(self,_event=None):
        model=self.selected()
        if not model or self.manager.states().get(model.id) in ('starting','running'): return False
        mode=compute.MODES[self.mode.current()]
        if mode in ('auto','cpu'):
            self.device_id=''
            self.device_labels()
        if mode=='manual' and self.layers.get()=='0': self.layers.set('1')
        self.update_compute()
        try:
            changed=replace(model,compute=mode,device=self.device_id,
                gpu_layers=int(self.layers.get()) if mode=='manual' else 0)
            validate_model(changed)
            if changed==model: return True
            if self.room.running: raise ValueError('请先停止讨论再修改模型配置。')
            if load_local_models(self.room.store)!=self.models:
                raise ValueError('模型配置已变化，请重新打开设置。')
            updated=[changed if m.id==model.id else m for m in self.models]
            save_local_models(self.room.store,updated)
            self.models=updated
            self.status.set('模型配置已保存。')
            return True
        except (OSError,ValueError,sqlite3.Error) as exc:
            self.status.set(tr(str(exc)))
            return False

    def set_capacity(self,_event=None):
        model=self.selected()
        if not model: return
        if self.room.running or self.manager.states().get(model.id) in ('starting','running'):
            self.refresh_api()
            self.status.set('请先停止模型，再修改它的运行配置。')
            return
        try:
            current=load_local_models(self.room.store)
            if current!=self.models:
                self.reload_models()
                self.status.set('模型配置已变化，请重新打开设置。')
                return
            changed=replace(model,context=int(self.capacity.get()))
            validate_model(changed)
            updated=[changed if m.id==model.id else m for m in current]
            save_local_models(self.room.store,updated)
            self.models=updated
            self.context.set(str(changed.context))
            self.refresh_api()
            self.status.set('模型配置已保存。')
        except (OSError,ValueError,sqlite3.Error) as exc:
            self.refresh_api()
            self.status.set(tr(str(exc)))

    def open_model_settings(self):
        self.room.open_settings('localmodels')
        if self.room.settings_window and self.selected():
            panel=self.room.settings_window.local_panel
            if panel.tree.exists(self.selected().id):
                panel.tree.selection_set(self.selected().id)
                panel.tree.see(self.selected().id)

    def reload_models(self):
        self.models=load_local_models(self.room.store)
        self.engine.set(self.room.store.setting('llama_executable') or detect_llama(directory=data_dir()))
        states=self.manager.states()
        _,shared=self.manager.api.info()
        ids=[m.id for m in self.models]
        target=next((key for key in (self.selected_id,*shared,*[k for k in ids if states.get(k)=='running'],*ids) if key in ids),None)
        self.draw()
        if target:
            self.tree.selection_set(target)
            self.tree.see(target)
            self.select()
        else:
            self.selected_id=None
            self.status.set('请先导入并保存模型配置。')

    def build_api(self, panel):
        if self.workspace:
            self.build_large_api(panel)
            return
        box=ttk.LabelFrame(panel,text=tr('本地 API')+'  ·  OpenAI Chat Completions',padding=12)
        box.pack(fill='x',pady=(14,6))
        row=ttk.Frame(box)
        row.pack(fill='x')
        self.api_enabled=tk.BooleanVar(value=False)
        label=tr('共享所选模型')
        self.api_switch=ToggleSwitch(row,self.api_enabled,label=label,command=self.toggle_api)
        self.api_switch.pack(side='right')
        self.api_label=ttk.Label(row,text=label,wraplength=380)
        self.api_label.pack(side='left')
        self.api_note=ttk.Label(box,wraplength=490,foreground=palette.MUTED,justify='left')
        self.api_note.pack(fill='x',pady=(4,0))
        self.api_fields=ttk.Frame(box)
        self.api_fields.columnconfigure(1,weight=1)
        self.api_url=tk.StringVar()
        self.api_id=tk.StringVar()
        for i,(name,var) in enumerate((('Base URL',self.api_url),('Model ID',self.api_id))):
            ttk.Label(self.api_fields,text=name).grid(row=i,column=0,sticky='w',padx=(0,8))
            ttk.Entry(self.api_fields,textvariable=var,state='readonly',width=14).grid(row=i,column=1,sticky='ew',pady=3)
            ttk.Button(self.api_fields,text=tr('复制'),width=8,command=lambda v=var:self.copy_api(v.get())).grid(row=i,column=2,padx=(6,0))
        actions=ttk.Frame(self.api_fields)
        actions.grid(row=2,column=0,columnspan=3,sticky='w',pady=(5,0))
        for title,callback in (('复制 API 密钥',lambda:self.copy_api(self.manager.api.token())),
                               ('复制完整链接',lambda:self.copy_api(self.api_url.get()+'/chat/completions')),
                               ('重置密钥',self.reset_api)):
            ttk.Button(actions,text=tr(title),command=callback).pack(side='left',padx=(0,5))
        self.api_status=ttk.Label(box,foreground=palette.ACCENT,wraplength=470)

    def build_large_api(self,panel):
        box=ttk.Frame(panel,padding=(18,14),style='API.TFrame')
        box.pack(fill='x',pady=(15,0))
        header=ttk.Frame(box)
        header.pack(fill='x')
        self.api_enabled=tk.BooleanVar(value=False)
        self.api_switch=ToggleSwitch(header,self.api_enabled,label=tr('共享所选模型'),command=self.toggle_api)
        self.api_switch.pack(side='right')
        self.api_label=ttk.Label(header,font=(palette.FONT,13,'bold'),wraplength=530)
        self.api_label.pack(side='left')
        self.api_note=ttk.Label(box,foreground=palette.MUTED,wraplength=600,justify='left')
        self.api_note.pack(fill='x',pady=(3,10))
        self.api_fields=ttk.Frame(box)
        self.api_fields.pack(fill='x')
        self.api_fields.columnconfigure(1,weight=1)
        self.api_url=tk.StringVar()
        self.api_id=tk.StringVar()
        self.api_full=tk.StringVar()
        self.copy_buttons=[]
        for i,(title,var) in enumerate((('Base URL',self.api_url),('Model ID',self.api_id),('Chat URL',self.api_full))):
            ttk.Label(self.api_fields,text=title,font=(palette.FONT,10,'bold')).grid(row=i,column=0,sticky='w',padx=(0,14))
            entry=tk.Entry(self.api_fields,textvariable=var,state='readonly',width=10,relief='flat',bd=8,
                           font=('Consolas',11),fg=palette.INK,readonlybackground=palette.BACKGROUND)
            entry.grid(row=i,column=1,sticky='ew',pady=4)
            copy=ttk.Button(self.api_fields,text=tr('复制'),style='API.TButton',command=lambda v=var:self.copy_api(v.get()))
            copy.grid(row=i,column=2,padx=(10,0),sticky='ew')
            self.copy_buttons.append(copy)
        footer=ttk.Frame(box)
        footer.pack(fill='x',pady=(10,0))
        key=ttk.Button(footer,text=tr('复制 API 密钥'),style='API.TButton',command=lambda:self.copy_api(self.manager.api.token()))
        key.pack(side='left')
        reset=ttk.Button(footer,text=tr('重置密钥'),command=self.reset_api)
        reset.pack(side='left',padx=10)
        self.copy_buttons.extend((key,reset))
        self.api_status=ttk.Label(box,foreground=palette.ACCENT,wraplength=550)
        ttk.Label(footer,text='OpenAI  /  Chat Completions',foreground=palette.MUTED).pack(side='right')

    def api_message(self, text):
        self.api_status.configure(text=tr(text))
        self.api_status.pack(fill='x',pady=(4,0))

    def refresh_api(self):
        self.update_compute()
        model=self.selected()
        url,ids=self.manager.api.info()
        active=bool(model and model.id in ids)
        ready=bool(model and self.manager.states().get(model.id)=='running')
        self.api_status.pack_forget()
        self.api_switch.set_enabled(ready)
        self.api_enabled.set(active)
        self.api_label.configure(text=tr('共享所选模型')+('  ·  '+model.name if model else ''))
        self.api_url.set(url if active else '')
        self.api_id.set(model.id if active else '')
        note=tr('仅本机可用。密钥可调用全部已共享模型。')+'  '+tr('已共享')+f' {len(ids)}'
        if not ready:
            note=tr('请先启动并等待模型加载完成。')+'  '+note
        self.api_note.configure(text=note)
        if self.workspace:
            self.api_full.set(url+'/chat/completions' if active else '')
            for button in self.copy_buttons:
                button.configure(state='normal' if active else 'disabled')
            state=self.manager.states().get(model.id) if model else None
            with self.manager.lock:
                row=self.manager.instances.get(model.id,{}) if model else {}
                self.capacity.set(str(row.get('capacity',row.get('model',model).context)) if model else '')
            self.capacity_picker.configure(state='readonly' if model and state not in ('starting','running') else 'disabled')
            if state=='running':
                self.status.set('API 已开启，可复制下方连接信息。' if active else '打开下方开关即可共享模型。')
            elif state!='failed':
                self.status.set('正在加载' if state=='starting' else '请先启动并等待模型加载完成。' if model else '请先导入并保存模型配置。')
            self.start_button.configure(state='normal' if model and state not in ('running','starting') else 'disabled')
            self.stop_button.configure(state='normal' if state else 'disabled')
            if not model:
                self.api_note.configure(text=tr('请先导入并保存模型配置。'))
            return
        if active:
            self.api_fields.pack(fill='x',pady=(6,0))
        else:
            self.api_fields.pack_forget()

    def toggle_api(self):
        model=self.selected()
        try:
            if model:
                self.manager.share(model.id,self.api_enabled.get())
        except OSError:
            self.refresh_api()
            self.api_message('无法打开本机端口，请检查端口限制。')
            return
        except ReplyError as exc:
            self.refresh_api()
            self.api_message(str(exc))
            return
        self.draw()
        self.room.shell.refresh_api_badge()

    def copy_api(self,value):
        if value and self.api_enabled.get():
            self.frame.clipboard_clear()
            self.frame.clipboard_append(value)
            self.api_message('已复制到剪贴板')

    def reset_api(self):
        if messagebox.askyesno(tr('重置密钥'),tr('全部调用方都需要更换密钥。继续吗？'),parent=self.frame.winfo_toplevel()):
            self.manager.api.rotate()
            self.api_message('密钥已重置，请重新复制。')

    def selected(self):
        ids=self.tree.selection()
        return next((model for model in self.models if ids and model.id==ids[0]),None)

    def draw(self):
        states=self.manager.states()
        _,shared=self.manager.api.info()
        ids={model.id for model in self.models}
        for item in self.tree.get_children():
            if item not in ids: self.tree.delete(item)
        labels={'starting':'正在加载','running':'运行中','failed':'启动失败','stopped':'已停止'}
        for model in self.models:
            values=(model.name,tr(labels.get(states.get(model.id,'stopped'),'已停止'))+(' · API' if model.id in shared else ''))
            if self.tree.exists(model.id): self.tree.item(model.id,values=values)
            else: self.tree.insert('', 'end',iid=model.id,values=values)
        self.refresh_api()

    def select(self,_event=None):
        if model:=self.selected():
            self.selected_id=model.id
            self.mode.current(compute.MODES.index(model.compute) if model.compute in compute.MODES else 0)
            self.device_id=model.device
            self.device_labels()
            for var,value in ((self.name,model.name),(self.path,model.path),(self.context,model.context),
                              (self.layers,model.gpu_layers),(self.threads,model.threads),(self.tokens,model.max_tokens),(self.template,model.template)):
                var.set(str(value))
        self.refresh_api()

    def import_model(self):
        if self.room.running:
            self.status.set('请先停止讨论再修改模型配置。')
            return
        path=filedialog.askopenfilename(parent=self.frame.winfo_toplevel(),title=tr('导入 GGUF'),filetypes=[('GGUF','*.gguf')])
        if path: self.register_file(path)

    def register_file(self,path):
        try:
            models,model,status=import_gguf(self.room.store,path)
        except (OSError,ValueError,sqlite3.Error,RuntimeError) as error:
            reason=tr(str(error))
            if isinstance(error,FileNotFoundError) and error.filename:
                reason=tr('缺少文件或分片')+' · '+Path(error.filename).name
            self.status.set(tr('导入 GGUF 失败')+' · '+reason)
            messagebox.showerror(tr('导入 GGUF 失败'),Path(path).name+'\n'+reason,parent=self.frame.winfo_toplevel())
            return False
        self.models=models
        self.selected_id=model.id
        self.draw()
        self.tree.selection_set(model.id)
        self.tree.focus(model.id)
        self.tree.see(model.id)
        self.select()
        self.status.set(status)
        self.scroll.canvas.yview_moveto(0)
        return True

    def save_model(self):
        if self.room.running:
            self.status.set('请先停止讨论再修改模型配置。'); return
        try:
            model=LocalModel(self.selected_id or uuid4().hex,self.name.get().strip(),self.path.get().strip(),
                int(self.context.get()),int(self.layers.get()) if self.mode.current()==3 else 0,
                int(self.threads.get()),self.template.get(),int(self.tokens.get()),compute.MODES[self.mode.current()],self.device_id)
            validate_model(model)
            if self.manager.states().get(model.id)=='failed':
                self.manager.stop(model.id)
            if model.id in self.manager.states():
                raise ValueError('请先停止模型，再修改它的运行配置。')
            current=load_local_models(self.room.store)
            if current!=self.models: raise ValueError('模型配置已变化，请重新打开设置。')
            updated=[model if row.id==model.id else row for row in current]
            if not any(row.id==model.id for row in current): updated.append(model)
            save_local_models(self.room.store,updated); self.models=updated
            self.draw(); self.tree.selection_set(model.id); self.select()
            self.status.set('模型配置已保存。')
        except (OSError,ValueError,sqlite3.Error) as error: self.status.set(tr(str(error)))

    def remove_model(self):
        if self.room.running:
            self.status.set('请先停止讨论再修改模型配置。'); return
        if model:=self.selected():
            if self.manager.states().get(model.id)=='failed': self.manager.stop(model.id)
            if model.id in self.manager.states():
                self.status.set('请先停止模型。'); return
            if load_local_models(self.room.store)!=self.models:
                self.status.set('模型配置已变化，请重新打开设置。'); return
            updated=[row for row in self.models if row.id!=model.id]
            try: save_local_models(self.room.store,updated)
            except sqlite3.Error as error: self.status.set(str(error)); return
            self.models=updated
            self.selected_id=None
            self.draw()
            self.name.set(''); self.path.set('')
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
        if self.selected() and not self.change_compute(): return
        if model:=self.selected(): self.start_models([model])
        else: self.status.set('请先导入并保存模型配置。')

    def start_all(self):
        if self.room.running: self.status.set('请先停止讨论再启动模型。'); return
        if self.selected() and self.manager.states().get(self.selected().id) not in ('running','starting') and not self.change_compute(): return
        self.start_models([model for model in self.models if self.manager.states().get(model.id) not in {'starting','running'}])

    def start_models(self,models):
        if not models:
            self.status.set('请先导入并保存模型配置。'); return
        try:
            size=sum(validate_model(model) for model in models)
            total,free=available_memory()
            if free and size>free*.7 and not messagebox.askyesno(tr('本机模型'),tr('模型文件合计接近或超过可用内存，实际还需要上下文缓存。仍要尝试启动吗？'),parent=self.frame.winfo_toplevel()):
                return
            if self.workspace:
                self.engine.set(self.room.store.setting('llama_executable') or detect_llama(directory=data_dir()))
                if not self.engine.get():
                    self.status.set('未找到引擎，可选择程序或下载官方版本。')
                    self.open_model_settings()
                    return
            if not self.save_engine(): return
            for model in models: self.manager.start(model)
            self.draw()
            self.status.set('正在加载' if self.workspace else '正在加载模型，完成后可加入群聊。')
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
            self.register_file(path)
        self.run(lambda:download_gguf(item,directory,token=token,cancel=self.cancel,progress=progress),completed)

    def poll(self):
        if self.workspace and not self.frame.winfo_viewable():
            self.job=self.frame.after(300,self.poll)
            return
        if self.workspace and load_local_models(self.room.store)!=self.models:
            self.reload_models()
        shared=self.manager.api.info()[1]
        if shared!=getattr(self,'last_shared',()):
            self.last_shared=shared
            self.draw()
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
            if not self.workspace and self.selected_id and states.get(self.selected_id)=='running':
                self.status.set('模型已启动，可以加入本群。')
        self.job=self.frame.after(350 if self.workspace else 120,self.poll)

    def destroyed(self,event):
        if event.widget is self.frame:
            self.cancel.set()
            if self.job: self.frame.after_cancel(self.job); self.job=None

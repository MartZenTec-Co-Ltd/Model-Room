"""Review a single message and target locally before handing it to a desktop app."""
import queue
import threading
import tkinter as tk
from tkinter import ttk,messagebox
from room_locale import tr
from room_input import candidates,fields,invoke,normalize
import room_style as p


class InputDialog:
    def __init__(self,parent,message='',path='',target=None,stopped=None):
        self.target=target
        self.path=path
        self.stopped=stopped or threading.Event()
        self.closed=threading.Event()
        self.rows=[]
        self.busy=False
        self.queue=queue.Queue()
        self.top=win=tk.Toplevel(parent)
        win.title('Model Room  /  '+tr('桌面输入'))
        win.transient(parent.winfo_toplevel())
        win.geometry('730x550')
        win.minsize(630,480)
        win.protocol('WM_DELETE_WINDOW',self.cancel)
        box=ttk.Frame(win,padding=20)
        box.pack(fill='both',expand=True)
        ttk.Label(box,text=tr('发送到桌面应用'),font=(p.FONT,16,'bold')).pack(anchor='w')
        ttk.Label(box,text=tr('先打开目标会话并清空输入框。多行内容合并为一行，发送前请核对。'),
                  wraplength=565,foreground=p.MUTED).pack(anchor='w',pady=(4,14))
        line=ttk.Frame(box)
        line.pack(fill='x')
        self.refresh=ttk.Button(line,text=tr('刷新可选窗口'),command=self.reload)
        self.refresh.pack(side='right',padx=(8,0))
        self.select=ttk.Combobox(line,width=12,state='readonly')
        self.select.pack(side='left',expand=True,fill='x')
        self.select.bind('<<ComboboxSelected>>',lambda _:self.scan())
        self.editor=ttk.Combobox(box,width=12,state='readonly')
        self.editor.pack(fill='x',pady=8)
        self.editor.bind('<<ComboboxSelected>>',lambda _:self.enable())
        self.text=tk.Text(box,height=5,width=1,wrap='word',bd=0,padx=12,pady=10,highlightthickness=1,
                          highlightbackground=p.LINE,highlightcolor=p.ACCENT,bg=p.BACKGROUND,fg=p.INK,
                          insertbackground=p.ACCENT,font=(p.FONT,11),undo=True)
        self.text.pack(fill='both',expand=True,pady=6)
        self.text.insert('1.0',message)
        self.info=tk.StringVar()
        ttk.Label(box,textvariable=self.info,wraplength=560,foreground=p.ACCENT).pack(anchor='w',pady=8)
        ttk.Separator(box).pack(fill='x',pady=6)
        footer=ttk.Frame(box)
        footer.pack(fill='x')
        self.hotkey=ttk.Combobox(footer,values=['Enter','Ctrl + Enter'],state='readonly',width=12)
        self.hotkey.current(0)
        self.hotkey.pack(side='left')
        self.submit=ttk.Button(footer,text=tr('填入并发送'),command=lambda:self.send(True))
        self.fill=ttk.Button(footer,text=tr('仅填入'),command=lambda:self.send(False))
        self.close=ttk.Button(footer,text=tr('关闭'),command=self.cancel)
        for b in (self.submit,self.fill,self.close): b.pack(side='right',padx=3)
        win.grab_set()
        self.reload()
        win.after(80,self.poll)

    def is_set(self):
        return self.closed.is_set() or self.stopped.is_set()

    def cancel(self):
        self.closed.set()
        if self.top.winfo_exists(): self.top.destroy()

    def reload(self):
        if self.busy: return
        self.rows=[]
        self.editor.set('')
        self.editor.configure(values=[])
        self.options=candidates(self.path)
        self.select.configure(values=[f'{exe}   /   {w["title"]}   ·   PID {w["pid"]}' for w,exe in self.options])
        self.select.set('')
        picked=next((i for i,(w,_) in enumerate(self.options) if w==self.target),None)
        if picked is None and self.path and len(self.options)==1: picked=0
        if picked is not None:
            self.select.current(picked)
            self.scan()
        else:
            self.info.set(tr('选择接收任务的窗口。' if self.options else '请打开目标应用并刷新窗口。'))
            self.enable()

    def enable(self):
        ready=not self.busy and self.editor.current()>=0 and not self.is_set()
        for w in (self.submit,self.fill): w.configure(state='normal' if ready else 'disabled')
        for w in (self.select,self.editor,self.hotkey): w.configure(state='disabled' if self.busy else 'readonly')
        self.refresh.configure(state='disabled' if self.busy else 'normal')
        self.text.configure(state='disabled' if self.busy else 'normal')

    def request(self,action,func):
        self.busy=True
        self.enable()
        def worker():
            try: self.queue.put((action,func(),None))
            except Exception as e: self.queue.put((action,None,str(e) if isinstance(e,(ValueError,OSError)) else type(e).__name__))
        threading.Thread(target=worker,daemon=True).start()

    def scan(self):
        if self.busy or self.select.current()<0: return
        self.target=self.options[self.select.current()][0]
        self.rows=[]
        self.editor.configure(values=[])
        self.editor.set('')
        self.info.set(tr('正在检测输入框…'))
        self.request('scan',lambda:fields(self.target))

    def poll(self):
        if self.is_set(): return self.cancel()
        try: action,result,error=self.queue.get_nowait()
        except queue.Empty: pass
        else:
            self.busy=False
            if error:
                self.editor.set('')
                self.editor.configure(values=[])
                self.info.set(error)
            elif action=='scan':
                self.rows=result
                self.editor.configure(values=[f'{i+1}   ·   {r["framework"]}    {r["w"]} × {r["h"]}    (x {r["x"]}, y {r["y"]})' for i,r in enumerate(result)])
                if len(result)==1: self.editor.current(0)
                self.info.set(tr('请选择输入框并确认目标应用的发送快捷键。' if result else '未检测到输入框。请打开会话、点一下输入框后刷新。'))
            else:
                self.editor.set('')
                self.editor.configure(values=[])
                self.info.set(tr('已填入。请在目标窗口手动发送。' if action=='fill' else '已按发送键，请在目标窗口确认。复制回复后回到核准页。'))
                self.select.set('')
                self.close.configure(text=tr('完成'))
            self.enable()
        self.top.after(80,self.poll)

    def send(self,submit):
        if self.busy or self.is_set() or self.editor.current()<0: return
        row=self.rows[self.editor.current()]
        try: message=normalize(self.text.get('1.0','end-1c'))
        except ValueError as e:
            self.info.set(str(e))
            return
        self.text.delete('1.0','end')
        self.text.insert('1.0',message)
        action=('ctrl_enter' if self.hotkey.current()==1 else 'enter') if submit else 'fill'
        label=(tr('填入并发送')+'  ·  '+self.hotkey.get()) if submit else tr('仅填入')
        target=self.target.copy()
        confirm=self.select.get()+'\n'+self.editor.get()+'\n\n'+tr('请核对上方窗口和已整理的全文。提交后可能产生费用。')
        if not messagebox.askokcancel(label,confirm,parent=self.top,default='cancel'): return
        if self.is_set(): return
        self.info.set(tr('若窗口未切换，请在 8 秒内点击目标输入框。'))
        self.request(action,lambda:invoke(target,action,row['id'],message,self))

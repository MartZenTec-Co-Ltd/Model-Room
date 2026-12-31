"""Auto mode. Only the main Tk thread reads settings, records events or approves work."""
import queue
import json
import threading
import tkinter as tk
from tkinter import ttk,filedialog
from room_auto import Calls,Review,available,dispatch
from room_core import ReplyError
from room_locale import tr
import room_style as p


class AutoPanel:
    def __init__(self,parent,room):
        self.room=room
        self.db=room.store.db
        with self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS auto_turns(
                id INTEGER PRIMARY KEY,room TEXT,scope TEXT,question TEXT,answer TEXT,route TEXT,status TEXT)""")
        self.key=None
        self.drafts=room.auto_drafts
        self.calls=None
        self.pending=None
        self.review=None
        self.staging=None
        self.events=queue.Queue()
        self.trace=[]
        self.status=tk.StringVar()
        wrap=ttk.Frame(parent,padding=(24,10,24,14))
        wrap.pack(fill='both',expand=True)
        self.wrap=wrap
        row=ttk.Frame(wrap)
        row.pack(fill='x',pady=(0,10))
        ttk.Label(row,textvariable=room.room_title,font=(p.FONT,14,'bold')).pack(side='left')
        self.members=ttk.Button(row,text=tr('管理 AI 成员'),command=room.open_members)
        self.members.pack(side='right')
        self.caption=ttk.Label(row,foreground=p.MUTED,width=1,anchor='e')
        self.caption.pack(side='right',fill='x',expand=True,padx=8)
        footer=ttk.Frame(wrap)
        footer.pack(side='bottom',fill='x',pady=(8,0))
        self.send_btn=ttk.Button(footer,text=tr('发送'),style='API.TButton',command=self.send)
        self.stop_btn=ttk.Button(footer,text=tr('停止'),command=self.stop)
        self.folder=ttk.Button(footer,text=tr('选择工作区'),command=self.choose)
        self.approve=ttk.Button(footer,text=tr('最终核准'),style='API.TButton',command=lambda:self.decide(True))
        self.reject=ttk.Button(footer,text=tr('退回修改'),command=lambda:self.decide(False))
        self.state=ttk.Label(footer,textvariable=self.status,foreground=p.MUTED,width=1)
        self.entry=tk.Text(wrap,height=3,width=1,bd=0,wrap='word',padx=12,pady=10,
                           font=(p.FONT,11),highlightbackground=p.LINE,highlightthickness=1,
                           highlightcolor=p.ACCENT,undo=True)
        self.entry.bind('<Return>',self.enter)
        self.entry.bind('<Control-Return>',self.enter)
        self.tools=ttk.Frame(wrap)
        self.plus=ttk.Button(self.tools,text='＋',width=3,command=room.material_ui.menu)
        self.plus.pack(side='left')
        ttk.Button(self.tools,text=tr('附件 / 资料'),command=room.material_ui.manage).pack(side='left',padx=4)
        ttk.Label(self.tools,textvariable=room.material_ui.label,foreground=p.MUTED,width=1).pack(side='left',fill='x',expand=True)
        self.view=ttk.Frame(wrap)
        scroll=ttk.Scrollbar(self.view)
        scroll.pack(side='right',fill='y')
        self.log=tk.Text(self.view,width=1,height=2,wrap='word',padx=14,pady=8,bd=0,
                         spacing3=6,bg=p.SURFACE,fg=p.INK,font=(p.FONT,11),state='disabled',
                         yscrollcommand=scroll.set)
        scroll.configure(command=self.log.yview)
        self.log.pack(fill='both',expand=True)
        self.log.tag_configure('head',foreground=p.INK,font=(p.FONT,11,'bold'),spacing1=12)
        self.log.tag_configure('info',foreground=p.MUTED,font=(p.FONT,10))
        self.log.tag_configure('action',foreground=p.INK,background=p.SOFT,font=(p.FONT,10))
        self.log.tag_configure('file',foreground=p.INK,background=p.SOFT,font=(p.FONT,10,'bold'),spacing1=10)
        self.log.tag_configure('error',foreground='#db604e')
        self.controls('idle')
        self.view.pack(fill='both',expand=True)

    def controls(self,state):
        self.stage=state
        for w in (self.approve,self.reject,self.folder,self.send_btn,self.stop_btn,self.state):
            w.pack_forget()
        self.tools.pack_forget()
        self.entry.pack_forget()
        self.members.configure(state='normal' if state=='idle' else 'disabled')
        if state=='idle':
            self.entry.pack(side='bottom',fill='x',before=self.view if self.view.winfo_manager() else None)
            self.tools.pack(side='bottom',fill='x',pady=5,before=self.view if self.view.winfo_manager() else None)
            self.send_btn.pack(side='right')
        elif state=='working':
            self.stop_btn.configure(state='normal')
            self.stop_btn.pack(side='right')
        elif state=='review':
            self.approve.pack(side='right')
            self.reject.pack(side='right',padx=6)
            if self.pending[2]: self.folder.pack(side='right',padx=6)
            self.approve.configure(state='normal' if self.review or not self.pending[2] else 'disabled')
        self.state.pack(side='left',fill='x',expand=True)

    def line(self,text,tag='',clear=False):
        self.log.configure(state='normal')
        if clear: self.log.delete('1.0','end')
        self.log.insert('end',str(text)+'\n',tag)
        self.log.configure(state='disabled')
        self.log.see('end')

    def refresh(self):
        key=self.room.current_room.id
        if self.key!=key:
            if self.key is not None: self.drafts[self.key]=self.entry.get('1.0','end-1c')
            self.entry.delete('1.0','end')
            self.entry.insert('1.0',self.drafts.get(key,''))
            self.entry.edit_reset()
            self.key=key
            self.line('',clear=True)
            rows=self.db.execute('SELECT question,answer,route,status FROM auto_turns WHERE room=? ORDER BY id DESC LIMIT 30',(key,)).fetchall()
            for q,a,r,s in reversed(rows):
                self.line(q,'head')
                self.line(r,'info')
                self.line(a)
                if s: self.line(s,'info')
            if not rows: self.line(tr('提问可直接得到回答。需要执行时，先查看分工和交付内容，再一次核准。'),'info')
            self.status.set(tr('发送后自动分工，可能产生模型费用。'))
        if self.stage=='idle':
            self.caption.configure(text=' · '.join(available(self.room)) or tr('请先配置可用的聊天成员。'))

    def enter(self,event):
        if event.state&1 or not self.room.preferences['send_with_enter'] and not event.state&4: return
        self.send()
        return 'break'

    def send(self):
        if self.room.running or self.stage!='idle': return
        try:
            refs,images=self.room.material_ui.payload()
            self.start(self.entry.get('1.0','end-1c').strip(),refs,images)
        except (ValueError,OSError,ReplyError) as e: self.line(str(e),'error')

    def start(self,text,refs,images):
        if self.room.running or self.stage!='idle': return False
        if not text or len(text)>16000:
            self.line(tr('任务目标为 1–16,000 字。'),'error')
            return False
        roster=available(self.room,bool(images))
        if not roster:
            self.line(tr('图片任务请使用支持视觉的 API 模型。' if images else '请先配置可用的聊天成员。'),'error')
            return False
        if len(refs)>16000:
            self.line(tr('资料太长，请缩短到一万六千字以内。'),'error')
            return False
        if self.log.get('1.0','end-1c').strip()==tr('提问可直接得到回答。需要执行时，先查看分工和交付内容，再一次核准。'):
            self.line('',clear=True)
        from room_skill_catalog import library
        skills=library(self.room.store)
        self.scope=next(iter(roster.values()))[1].scope
        rows=self.db.execute('SELECT question,answer FROM auto_turns WHERE room=? AND scope=? ORDER BY id DESC LIMIT 4',(self.key,self.scope)).fetchall()
        history=[dict(request=q[:1200],answer=a[:2200]) for q,a in reversed(rows)]
        self.question=text
        self.trace=[]
        self.calls=Calls(self.room,roster,images)
        self.pending=self.review=None
        self.staging=self.room.directory or ''
        self.room.session_started('auto',text)
        self.room.running=True
        self.room.update_controls()
        self.controls('working')
        if self.entry.get('1.0','end-1c').strip()==text: self.entry.delete('1.0','end')
        self.line(text,'head')
        self.caption.configure(text=' · '.join(roster))
        self.status.set(tr('判断任务'))
        models={name:ep.profile.model if ep.profile else name for name,(ep,_) in roster.items()}
        calls=self.calls
        def worker():
            try:
                result=dispatch(text,models,calls,lambda k,v:self.events.put((k,v)),calls.stopped,refs,history,skills)
                self.events.put(('result',result))
            except Exception as e:
                self.events.put(('error',str(e) if isinstance(e,(ValueError,ReplyError)) else type(e).__name__))
        threading.Thread(target=worker,daemon=True,name='AutoRoom').start()
        self.wrap.after(60,self.poll)
        return True

    def stop(self):
        if self.stage!='working' or not self.calls: return
        self.calls.stopped.set()
        threading.Thread(target=self.calls.stop,daemon=True).start()
        self.stop_btn.configure(state='disabled')
        self.status.set(tr('停止后续操作，等待已发出的请求结束…'))

    def poll(self):
        while not self.events.empty():
            k,v=self.events.get_nowait()
            if k=='phase': self.status.set(v)
            if k in ('phase','line'):
                self.trace.append(v)
                self.line(v,'info')
                continue
            if self.calls.stopped.is_set() or k=='error':
                self.line(tr('任务已停止') if self.calls.stopped.is_set() else v,'error')
                self.entry.insert('1.0',self.question)
                self.idle()
                return
            self.pending=v
            if v[0]=='answer':
                self.line(v[1])
                self.save('')
                self.idle()
            else:
                self.room.shell.show('auto')
                self.preview_start=self.log.index('end-1c')
                self.preview()
            return
        self.wrap.after(80,self.poll)

    def choose(self):
        choice=filedialog.askdirectory(parent=self.wrap,title=tr('选择工作区'),mustexist=True)
        if choice:
            self.staging=choice
            self.preview()

    def preview(self):
        self.review=None
        _,answer,actions=self.pending
        self.log.configure(state='normal')
        # Keep Tk's mandatory last newline. Deleting through 'end' can
        # also remove the preceding separator and shift the next preview.
        self.log.delete(self.preview_start,'end-1c')
        self.log.configure(state='disabled')
        self.line(tr('交付预览'),'head')
        self.line(answer)
        self.status.set(tr('等待最终核准'))
        if actions:
            for a in actions:
                if not isinstance(a,dict) or not isinstance(a.get('arguments'),dict): continue
                args=a['arguments']
                self.line('  '+str(args.get('path','')),'file')
                if a.get('tool')=='write_file':
                    text=str(args.get('content',''))
                elif a.get('tool')=='create_folder':
                    text=tr('新建资料夹')
                else:
                    text=json.dumps({k:v for k,v in args.items() if k!='path'},ensure_ascii=False,indent=2)
                self.line(text,'action')
            if not self.staging:
                self.status.set(tr('请选择保存目录后核准。'))
            else:
                try:
                    self.review=Review.prepare(self.staging,actions)
                    self.line(tr('保存到')+'   '+str(self.review.broker.root),'info')
                except (ValueError,OSError,TypeError) as e:
                    self.line(str(e),'error')
                    self.status.set(tr('请检查目录或退回修改。'))
        self.controls('review')

    def decide(self,approved):
        if self.stage!='review' or self.pending is None: return
        if approved and self.pending[2] and not self.review: return
        self.controls('committing')
        try:
            saved=self.review.decide(approved) if self.review else []
        except Exception as e:
            self.line(str(e),'error')
            self.idle()
            return
        if approved:
            note=tr('已核准')+('\n'+'\n'.join(saved) if saved else '')
            self.line(note,'head')
            self.save(note)
        else:
            self.line(tr('已退回，未执行。可修改原请求后重新发送。'),'info')
            self.entry.delete('1.0','end')
            self.entry.insert('1.0',self.question)
        self.idle()

    def save(self,note):
        import sqlite3
        try:
            with self.db:
                self.db.execute('INSERT INTO auto_turns(room,scope,question,answer,route,status) VALUES (?,?,?,?,?,?)',
                                (self.key,self.scope,self.question,self.pending[1],'\n'.join(self.trace),note))
        except sqlite3.Error: self.line(tr('任务记录保存失败，当前界面仍可查看。'),'error')

    def idle(self):
        self.calls=self.pending=self.review=None
        self.room.running=False
        self.room.update_controls()
        self.controls('idle')
        self.status.set(tr('发送后自动分工，可能产生模型费用。'))
        self.entry.focus_set()

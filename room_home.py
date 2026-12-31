"""Task-first landing page. The existing chat, Agent and workflow own execution."""
import os
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox,font
from PIL import Image, ImageDraw, ImageTk
import room_style as p
from room_locale import tr

from room_auto import AUTO, available
from room_core import ReplyError
from room_group import ALL_MEMBERS,HUMAN_ONLY
from room_talk import participants,default_target,caption
TALK=4
MODES=('个人任务','团队协作','模型讨论','自动','聊天')
ICONS=('agent','network','people','spark','chat')
SAMPLES=(
    (('文档处理','doc','帮我整理这份资料，生成一份结构清晰的 Word 文档。'),
     ('演示文稿','slides','请制作一份可编辑的 PPT，主题是'),
     ('数据分析','bars','分析附件中的数据，标出异常并列出依据。'),
     ('检查代码','code','检查项目代码，按影响程度列出问题和修复建议。')),
    (('软件开发','code','分工开发并测试以下功能。'),
     ('研究报告','doc','收集论据并交叉核查，撰写研究报告。'),
     ('内容制作','slides','设计创意方向、视觉方案和文案。'),
     ('代码审查','bars','核查代码，设计测试并提出修改建议。')),
    (('头脑风暴','spark','给我三个不同的思路，分别说明利弊。'),
     ('归纳要点','doc','提炼主要观点和下一步行动。'),
     ('翻译','globe','翻译以下内容，并保留原来的语气。'),
     ('解释代码','code','逐段解释以下代码，指出需要注意的地方。')),
    (('归纳要点','doc','提炼主要观点和下一步行动。'),
     ('演示文稿','slides','请制作一份可编辑的 PPT，主题是'),
     ('研究报告','bars','收集论据并交叉核查，撰写研究报告。'),
     ('检查代码','code','检查项目代码，按影响程度列出问题和修复建议。')),
    ()
)


def rounded(canvas,x,y,w,h,r,color,border='',width=1):
    pts=[x+r,y,x+w-r,y,x+w,y,x+w,y+r,x+w,y+h-r,x+w,y+h,x+w-r,y+h,x+r,y+h,x,y+h,x,y+h-r,x,y+r,x,y]
    canvas.create_polygon(pts,smooth=True,splinesteps=24,fill=color,outline=border,width=width)


def glyph(w,name,x,y,color):
    def line(*pts):
        w.create_line(*[v+(x if i%2==0 else y) for i,v in enumerate(pts)],fill=color,width=1.55,capstyle='round',joinstyle='round')
    def box(a,b,c,d): w.create_rectangle(x+a,y+b,x+c,y+d,outline=color,width=1.4)
    if name=='search':
        w.create_oval(x+2,y+2,x+13,y+13,outline=color,width=1.5)
        line(12,12,16,16)
    elif name=='back':
        line(11,3,5,9,11,15)
    elif name=='doc':
        line(3,1,11,1,15,5,15,17,3,17,3,1)
        line(10,1,10,6,15,6)
        line(6,10,12,10)
        line(6,13,10,13)
    elif name=='slides':
        box(2,3,16,13)
        line(9,14,9,17)
        line(6,17,12,17)
    elif name=='bars':
        for a,b in [(3,10),(9,4),(15,7)]: line(a,b,a,15)
    elif name=='code':
        line(5,5,1,9,5,13)
        line(13,5,17,9,13,13)
        line(11,2,7,16)
    elif name=='spark':
        line(8,1,10,7,16,9,10,11,8,17,6,11,1,9,6,7,8,1)
        line(14,1,14,5)
        line(12,3,16,3)
    elif name=='clock':
        w.create_oval(x+1,y+1,x+17,y+17,outline=color,width=1.4)
        line(9,5,9,9,12,11)
    elif name=='panel':
        box(1,2,17,16)
        line(7,2,7,16)
    elif name=='up':
        line(9,16,9,2)
        line(3,8,9,2,15,8)
    elif name=='agent':
        box(2,5,16,16)
        line(9,2,9,5)
        line(6,9,6,11)
        line(12,9,12,11)
    elif name=='layers':
        line(1,6,9,2,17,6,9,10,1,6)
        line(1,10,9,14,17,10)
        line(1,13,9,17,17,13)
    else: p.draw_icon(w,name,x,y,color,18)


def logo(size):
    # Three overlapping conversation tiles, also used in the navigation rail.
    s=size*4
    img=Image.new('RGBA',(s,s))
    draw=ImageDraw.Draw(img)
    for i,offset in enumerate((0,12,24)):
        tone=p.blend(p.ACCENT,p.SURFACE,(.55,.27,0)[i])
        x=int((4+offset)*s/64)
        y=int((20-offset*.65)*s/64)
        w=int(.49*s)
        draw.rounded_rectangle((x,y,x+w,y+w),radius=int(.14*s),fill=tone)
        if i==2:
            for j in (0,1):
                cx=int(x+w*(.36+.28*j))
                cy=int(y+w*.49)
                r=int(s*.032)
                draw.ellipse((cx-r,cy-r,cx+r,cy+r),fill='white')
            draw.polygon([(x+w*.2,y+w*.94),(x+w*.2,y+w*1.16),(x+w*.45,y+w*.94)],fill=tone)
    return ImageTk.PhotoImage(img.resize((size,size),Image.Resampling.LANCZOS))


class Chip(tk.Canvas):
    def __init__(self,parent,title,cmd,icon='',kind='chip',size=10):
        self.title=title
        self.cmd=cmd
        self.icon=icon
        self.kind=kind
        self.selected=False
        self.hover=False
        self.face=font.Font(family=p.FONT,size=size,weight='normal')
        self.base=parent.cget('bg')
        h={'nav':39,'send':38,'flat':32,'segment':34}.get(kind,34)
        width=self.face.measure(title)+(48 if icon else 32) if title else h
        super().__init__(parent,bg=self.base,bd=0,highlightthickness=0,cursor='hand2',
                         width=width,height=h,takefocus=1)
        self.bind('<Configure>',self.draw)
        for key in ('<ButtonRelease-1>','<Return>','<space>'): self.bind(key,lambda _:self.invoke())
        for key in ('<Enter>','<FocusIn>'): self.bind(key,lambda _:self.over(True))
        for key in ('<Leave>','<FocusOut>'): self.bind(key,lambda _:self.over(False))

    def invoke(self):
        self.cmd()
        return 'break'

    def over(self,value):
        self.hover=value
        self.draw()

    def draw(self,_=None):
        w,h=self.winfo_width(),self.winfo_height()
        if w<=1: return
        self.delete('all')
        fill=p.HOVER if self.hover else self.base
        fg=p.INK
        if self.kind=='send':
            fill=p.ACCENT if self.selected or self.hover else p.blend(p.MUTED,p.SURFACE,.5)
            fg='#ffffff'
        elif self.kind=='segment' and self.selected:
            fill,fg=p.ACCENT_PALE,p.ACCENT
        elif self.kind=='nav' and self.selected:
            fill,fg=p.ACCENT_PALE,p.ACCENT
        elif self.kind=='flat': fg=p.MUTED if not self.hover else p.INK
        if self.selected and self.kind in ('segment','nav'):
            fg=p.blend(p.ACCENT,p.INK,.50 if p.SURFACE!='#ffffff' else .26)
        if self.kind=='send':
            self.create_oval(1,1,w-1,h-1,fill=fill,outline='')
        else:
            rounded(self,1,1,w-2,h-2,9 if self.kind in ('nav','flat') else (h-2)/2,fill,
                    p.LINE if self.kind=='chip' else '')
        if self.icon:
            glyph(self,self.icon,12 if self.title else (w-18)//2,h//2-9,fg)
        if self.title:
            self.create_text(38 if self.icon else w//2,h//2,text=self.title,
                             font=self.face,anchor='w' if self.icon else 'center',fill=fg)


class Home:
    def __init__(self,room,parent):
        self.room=room
        self.parent=parent
        self.mode=0
        self.template=None
        self.drafts={}
        self.room_id=None
        self.model=tk.StringVar()
        self.policy=tk.StringVar(value=tr('逐次核准'))
        self.outer=tk.Frame(parent,bg=p.SURFACE)
        self.outer.place(relx=.5,rely=.455,anchor='center',relwidth=.88)
        parent.bind('<Configure>',lambda e:self.outer.place_configure(width=min(0,910-round(e.width*.88))))
        self.heading=tk.Label(self.outer,bg=p.SURFACE,fg=p.INK,font=(p.FONT,22,'bold'))
        self.heading.pack()
        tabs=tk.Frame(self.outer,bg=p.SURFACE,padx=3,pady=3)
        tabs.pack(pady=(14,30))
        self.modes=[]
        for i,(name,icon) in enumerate(zip(MODES,ICONS)):
            c=Chip(tabs,tr(name),lambda i=i:self.set_mode(i),icon,'segment')
            c.pack(side='left',**({'before':self.modes[0]} if i in (AUTO,TALK) else {}))
            self.modes.append(c)
        self.actions=tk.Frame(self.outer,bg=p.SURFACE)
        self.actions.pack(fill='x',pady=(0,9))
        self.card=tk.Canvas(self.outer,height=205,bg=p.SURFACE,highlightthickness=0)
        self.card.pack(fill='x')
        self.card.bind('<Configure>',self.paint)
        self.entry=tk.Text(self.card,height=3,width=1,bg=p.SURFACE,fg=p.INK,bd=0,highlightthickness=0,
                           insertbackground=p.ACCENT,font=(p.FONT,12),undo=True,wrap='word',spacing3=4)
        self.entry.place(x=22,y=20,relwidth=1,width=-44,height=78)
        self.hint=tk.Label(self.card,bg=p.SURFACE,fg=p.MUTED,bd=0,font=(p.FONT,12),cursor='xterm')
        self.hint.bind('<Button-1>',lambda _:self.entry.focus_set())
        self.entry.bind('<<Modified>>',self.changed)
        self.entry.bind('<Control-Return>',lambda _:self.submit())
        self.entry.bind('<Return>',lambda e:self.submit() if self.mode in (AUTO,TALK) and not e.state&1 and self.room.preferences['send_with_enter'] else None)
        self.entry.bind('<FocusIn>',self.paint)
        self.entry.bind('<FocusOut>',self.paint)
        self.tools=tk.Frame(self.card,bg=p.SURFACE)
        self.tools.place(x=14,y=104,relwidth=1,width=-28,height=40)
        self.plus=Chip(self.tools,'',self.add,'plus','flat')
        self.plus.pack(side='left')
        self.send=Chip(self.tools,'',self.submit,'up','send')
        self.send.pack(side='right')
        arrow=Image.new('RGBA',(68,36))
        ImageDraw.Draw(arrow).line([(25,10),(41,26),(57,10)],width=6,fill=p.MUTED)
        self.caret=ImageTk.PhotoImage(arrow.resize((17,9),Image.Resampling.LANCZOS))
        self.pick=tk.Menubutton(self.tools,textvariable=self.model,bg=p.SURFACE,fg=p.INK,font=(p.FONT,10),bd=0,
                                activebackground=p.SOFT,activeforeground=p.INK,relief='flat',cursor='hand2',padx=10,pady=5,image=self.caret,compound='right',indicatoron=False)
        self.pick.pack(side='right',padx=8)
        self.menu=tk.Menu(self.pick,tearoff=False)
        self.pick.configure(menu=self.menu)
        self.files=tk.Button(self.tools,text='',command=self.room.material_ui.manage,bg=p.SURFACE,
                             activebackground=p.SOFT,fg=p.ACCENT,relief='flat',cursor='hand2',bd=0)
        self.footer=tk.Frame(self.card,bg=p.SOFT)
        self.footer.place(x=13,y=160,relwidth=1,width=-26,height=35)
        self.audience=tk.Label(self.footer,bg=p.SOFT,fg=p.MUTED,font=(p.FONT,9))
        self.folder=Chip(self.footer,tr('选择工作区'),self.choose,'folder','flat')
        self.folder.pack(side='left')
        self.access=tk.Menubutton(self.footer,textvariable=self.policy,bg=p.SOFT,fg=p.MUTED,font=(p.FONT,10),
                                  activebackground=p.HOVER,activeforeground=p.INK,bd=0,relief='flat',cursor='hand2',image=self.caret,compound='right',indicatoron=False)
        self.access.pack(side='left',padx=8)
        modes=tk.Menu(self.access,tearoff=False)
        self.access.configure(menu=modes)
        for label in ('逐次核准','计划 / 只读'):
            modes.add_radiobutton(label=tr(label),value=tr(label),variable=self.policy)
        tk.Label(self.footer,text='Ctrl + Enter',font=(p.FONT,9),bg=p.SOFT,fg=p.MUTED).pack(side='right',padx=8)
        bottom=tk.Frame(self.outer,bg=p.SURFACE)
        bottom.pack(fill='x',pady=(8,0))
        self.open_button=Chip(bottom,'',self.open_mode,'open','flat',9)
        self.open_button.pack(side='right')
        self.notice=tk.Label(bottom,bg=p.SURFACE,fg=p.MUTED,font=(p.FONT,9),wraplength=505)
        self.notice.pack(side='left',padx=10)
        self.room.material_ui.label.trace_add('write',lambda *_:self.attach_count() if self.outer.winfo_exists() else None)
        self.choice=''
        self.set_mode(AUTO)
        self.entry.edit_modified(False)

    def paint(self,_=None):
        canvas=self.card
        w=canvas.winfo_width()
        if w<20:return
        canvas.delete('all')
        rounded(canvas,1,2,w-2,202,20,p.SOFT)
        color=p.blend(p.ACCENT,p.SURFACE,.48) if self.entry.focus_get()==self.entry else p.LINE
        rounded(canvas,1,2,w-2,152,19,p.SURFACE,color,1.5)

    def content(self):
        return self.entry.get('1.0','end-1c')

    def changed(self,_=None):
        self.entry.edit_modified(False)
        self.send.selected=bool(self.content().strip())
        self.send.draw()
        if self.content(): self.hint.place_forget()
        else:
            self.hint.configure(text=tr(('描述任务，或选择上方模板','描述要交给团队的目标','输入讨论主题，邀请模型交流','直接提问或描述任务，我来安排分工','输入聊天消息…')[self.mode]))
            self.hint.place(x=24,y=22)
            self.hint.lift()

    def set_mode(self,index):
        self.mode=index
        self.heading.configure(text=tr('开始聊天' if index==TALK else '我能帮你做什么？'))
        b=self.open_button
        b.title=tr(('打开工作台','组建团队','进入讨论','自动记录','进入聊天')[index])
        b.configure(width=b.face.measure(b.title)+50)
        b.draw()
        self.template=None
        for i,c in enumerate(self.modes):
            c.selected=i==index
            c.draw()
        for w in self.actions.winfo_children(): w.destroy()
        if index==TALK:
            self.audience.pack(side='left',padx=10)
            self.plus.pack_forget()
            self.folder.pack_forget()
            Chip(self.actions,tr('局域网参会'),self.room.open_lan,'network','chip',9).pack(side='left')
            Chip(self.actions,tr('管理 AI 成员'),self.room.open_members,'people','chip',9).pack(side='left',padx=6)
            self.choice=''
        else:
            self.audience.pack_forget()
            if not self.plus.winfo_manager(): self.plus.pack(side='left')
            if not self.folder.winfo_manager(): self.folder.pack(side='left')
        if index!=TALK and os.name=='nt':
            Chip(self.actions,tr('桌面输入'),self.desktop,'slides','chip',9).pack(side='right')
        for i,(name,icon,_) in enumerate(SAMPLES[index]):
            Chip(self.actions,tr(name),lambda i=i:self.sample(i),icon,'chip',9).pack(side='left',padx=(0,6))
        self.access.pack_forget()
        if index==0: self.access.pack(side='left',padx=6)
        self.notice.configure(text=tr(('先检查任务与权限，再开始执行。','下一步选择团队并核对分工。','可选择自由讨论，随时暂停或插话。','发送后可调用当前成员并共享附件，可能产生费用。','直接向模型提问，或选择「仅群内发言」和朋友聊天。')[index]))
        if index==2: self.choice=ALL_MEMBERS
        self.changed()
        self.refresh()

    def refresh(self):
        room=self.room
        if self.room_id!=room.current_room.id:
            if self.room_id is not None: self.drafts[self.room_id]=self.content()
            self.policy.set(tr('逐次核准'))
            self.room_id=room.current_room.id
            self.entry.delete('1.0','end')
            self.entry.insert('1.0',self.drafts.get(self.room_id,''))
            self.entry.edit_reset()
            self.choice=''
            self.template=None
        self.folder.title=(Path(room.directory).name or room.directory)[:18] if room.directory else tr('选择工作区')
        self.folder.configure(width=self.folder.face.measure(self.folder.title)+50)
        self.folder.draw()
        self.menu.delete(0,'end')
        if self.mode==AUTO:
            roster=available(room)
            self.model.set(tr('自动分配')+' · '+str(len(roster)) if roster else tr('管理 AI 成员'))
            for name in roster: self.menu.add_command(label=name,state='disabled')
            self.menu.add_command(label=tr('管理 AI 成员'),command=room.open_members)
            self.menu.add_command(label=tr('设置'),command=room.open_settings)
        elif self.mode==TALK:
            self.update_audience()
            choices=participants(room)
            for name in choices:
                self.menu.add_command(label=caption(name,choices),command=lambda n=name:self.select_model(n))
            if choices: self.menu.add_separator()
            self.menu.add_command(label=tr(HUMAN_ONLY),command=lambda:self.select_model(HUMAN_ONLY))
            self.select_model(self.choice if self.choice in choices or self.choice==HUMAN_ONLY else default_target(room,choices))
        elif self.mode==1:
            self.model.set(tr('团队设置'))
            self.menu.add_command(label=tr('组建团队'),command=self.submit)
        else:
            members=[m for m in room.members if self.mode==2 or not any(pf.id==m.provider_id and pf.transport in ('dsh-cli','custom-cli') for pf in room.profiles)]
            if self.mode==2:
                self.menu.add_command(label=tr(ALL_MEMBERS),command=lambda:self.select_model(ALL_MEMBERS))
            valid=[m.name for m in members]+([ALL_MEMBERS] if self.mode==2 else [])
            if self.choice not in valid: self.choice=ALL_MEMBERS if self.mode==2 else members[0].name if members else ''
            for m in members:
                name=m.name+('  /  '+m.model if m.model and m.name!=m.model else '')
                self.menu.add_command(label=name,command=lambda n=m.name:self.select_model(n))
            if members: self.menu.add_separator()
            self.menu.add_command(label=tr('管理 AI 成员'),command=room.open_members)
            self.menu.add_command(label=tr('设置'),command=room.open_settings)
            self.model.set(tr(ALL_MEMBERS) if self.choice==ALL_MEMBERS else self.choice or tr('管理 AI 成员'))
        self.attach_count()

    def update_audience(self):
        if self.mode!=TALK: return
        shared=self.room.lan.share_cutoff(self.room.current_room.id) is not None
        label=tr('局域网共享中，访客可见' if shared else '未开启局域网共享')
        if self.audience.cget('text')!=label: self.audience.configure(text=label,fg=p.GREEN if shared else p.MUTED)

    def select_model(self,name):
        self.choice=name
        self.model.set(tr(name) if name in (ALL_MEMBERS,HUMAN_ONLY) else name)
        if self.mode==TALK:
            self.model.set(caption(name,participants(self.room)))
            self.notice.configure(text=tr('仅群内发言，不调用 AI。' if name==HUMAN_ONLY else '仅向所选模型提问，可能产生费用。'))

    def attach_count(self):
        count=len(self.room.material_ui.items)
        if count and self.mode!=TALK:
            self.files.configure(text=tr('附件')+'  '+str(count))
            self.files.pack(side='left',padx=4)
        else: self.files.pack_forget()

    def add(self):
        m=tk.Menu(self.outer,tearoff=False)
        tools=self.room.material_ui
        for name,cmd in [('上传文件',tools.attach),('上传图片',lambda:tools.attach(True)),('截图',tools.capture),
                         ('资料库',tools.manage),('技能',lambda:self.room.shell.show('skills')),('选择目录',self.choose)]:
            m.add_command(label=tr(name),command=cmd)
        m.tk_popup(self.plus.winfo_rootx(),self.plus.winfo_rooty()+36)

    def sample(self,i):
        sample=tr(SAMPLES[self.mode][i][2])
        if self.mode==1: self.template=i
        if not self.content().strip() or self.content() in [tr(s[2]) for row in SAMPLES for s in row]:
            self.entry.delete('1.0','end')
        else: self.entry.insert('end','\n')
        self.entry.insert('end',sample)
        self.entry.focus_set()
        self.entry.see('end')

    def choose(self):
        self.room.choose_folder()
        self.refresh()

    def desktop(self):
        from room_input_ui import InputDialog
        if not self.room.running: InputDialog(self.outer,self.content())

    def submit(self):
        self.route()
        return 'break'

    def open_mode(self):
        if self.mode==TALK:
            self.room.shell.show('talk')
            if self.room.shell.active=='talk' and not self.room.talk.text(): self.room.talk.target.set(self.choice)
        elif self.mode==AUTO: self.room.shell.show('auto')
        elif self.content().strip(): self.submit()
        else: self.room.shell.switch(('agent','flow','chat')[self.mode])

    def route(self):
        room=self.room
        text=self.content().strip()
        if room.running: return self.notice.configure(text=tr('请等待当前任务结束。'))
        if not text:
            self.entry.focus_set()
            return self.notice.configure(text=tr('请先输入任务内容。'))
        self.refresh()
        if self.mode==TALK:
            talk=room.talk
            room.shell.show('talk')
            if talk.text() and talk.text()!=text and not messagebox.askyesno(tr('聊天'),tr('替换已有聊天草稿？'),parent=room.root): return
            talk.target.set(self.choice)
            talk.entry.delete('1.0','end')
            talk.entry.insert('1.0',text)
            if talk.send():
                self.entry.delete('1.0','end')
                self.entry.edit_reset()
            return
        try: refs,images=room.material_ui.payload()
        except (OSError,ValueError) as exc: return self.notice.configure(text=str(exc))
        if self.mode==AUTO:
            room.shell.show('auto')
            panel=room.shell.auto_panel
            if panel.entry.get('1.0','end-1c').strip() not in ('',text):
                if not messagebox.askyesno(tr('自动'),tr('替换已有任务草稿？'),parent=room.root): return
            panel.entry.delete('1.0','end')
            panel.entry.insert('1.0',text)
            try:
                if panel.start(text,refs,images):
                    self.entry.delete('1.0','end')
                    self.entry.edit_reset()
                    self.drafts[self.room_id]=''
            except (ValueError,OSError,ReplyError) as exc:
                panel.line(str(exc),'error')
            return
        if self.mode==1:
            if images: return self.notice.configure(text=tr('团队任务仅支持文字资料，请移除图片。'))
            before=room.shell.flow_panel
            if before and before.goal.get('1.0','end-1c').strip() and not messagebox.askyesno(tr('协作编排'),tr('替换已有任务草稿？'),parent=room.root): return
            room.shell.show('flow')
            panel=room.shell.flow_panel
            if self.template is not None:
                panel.scene.current(self.template)
                panel.scenario()
            panel.draft(text+('\n\n'+refs[:12000] if refs else ''))
            return
        if not self.choice: return room.open_members()
        if self.mode==2:
            if room.composer.get('1.0','end-1c').strip() and not messagebox.askyesno(tr('对话'),tr('替换已有任务草稿？'),parent=room.root): return
            room.shell.show('chat')
            room.work_mode.set(False)
            room.recipient.set(self.choice)
            room.suggest(text)
            room.composer.focus_set()
            return
        if room.agent_window and room.agent_window.task.get('1.0','end-1c').strip() not in ('',text) and not messagebox.askyesno(tr('Agent 工作台'),tr('替换已有任务草稿？'),parent=room.root): return
        room.open_agent_workbench()
        agent=room.agent_window
        if not agent: return
        if self.choice not in agent.targets:
            return messagebox.showwarning('Model Room',tr('请重新选择执行者与执行方式。'),parent=room.root)
        agent.workspace.set(room.directory or '')
        agent.task.delete('1.0','end')
        agent.task.insert('1.0',text+('\n\n'+refs[:12000] if refs else ''))
        agent.images=images
        agent.permission.set('计划 / 只读' if self.policy.get()==tr('计划 / 只读') else '执行 / 逐次核准')
        agent.roster.selection_clear(0,'end')
        agent.roster.selection_set(list(agent.targets).index(self.choice))
        agent.executor.set(self.choice)
        agent.summary.set(self.choice)
        agent.task.focus_set()

"""Direct model chat with an explicit people-only alternative."""
import json
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from room_core import ReplyError
from room_group import HUMAN_ONLY, DiscussionControl, Member, Target, snapshot_targets
from room_locale import EnumCombo, tr
import room_style as p


def identity(profile,member):
    # A display name can change or be reused for another provider.
    return [profile.id,profile.transport,profile.fingerprint,member.model,member.id]


def previous_selection(room):
    """Resolve beta.5's most recent direct recipient without reading message bodies."""
    rows=room.store.db.execute("""
        SELECT m.room, m.recipients, d.details FROM messages m
        JOIN message_details d ON m.id=d.message_id
        WHERE m.author='你' AND m.recipients!='[]' ORDER BY m.id DESC
    """)
    profiles={p.id:p for p in room.profiles if p.transport in ('openai','anthropic','llama-cpp')}
    for key,recipients,details in rows:
        try:
            if not json.loads(details).get('talk'): continue
            scopes=json.loads(recipients)
            for row in room.store.group(key) or ():
                member=Member(**row)
                profile=profiles.get(member.provider_id)
                if profile and scopes==[Target(member,profile).scope]:
                    return identity(profile,member)
            return None
        except (ValueError,TypeError,AttributeError):
            continue
    return None


def last_model(room):
    saved=room.store.setting('talk_last_model')
    if not saved:
        saved=json.dumps(previous_selection(room))
        room.store.set_settings(talk_last_model=saved)
    try:
        value=json.loads(saved)
    except ValueError:
        return None
    if isinstance(value,list) and len(value)==5 and all(isinstance(v,str) for v in value):
        return value
    return None


def participants(room):
    # Direct models never change membership in Discussion, Auto or Team.
    profiles={x.id:x for x in room.profiles if x.transport in ('openai','anthropic','llama-cpp')}
    choices={m.name:m for m in room.members if m.provider_id in profiles and m.model and m.name!=HUMAN_ONLY}
    seen={(m.provider_id,m.model) for m in choices.values()}
    last=last_model(room)
    for profile in profiles.values():
        models=[profile.model]
        if last and last[:3]==[profile.id,profile.transport,profile.fingerprint] and (
                last[3] in profile.models or (last[4]!=profile.id and not profile.models)):
            models.append(last[3])
        for model in models:
            if not model or (profile.id,model) in seen: continue
            name=profile.name if model==profile.model else profile.name+' · '+model
            base=name
            i=1
            while name in choices or name==HUMAN_ONLY:
                i+=1
                name=base+' ('+str(i)+')'
            choices[name]=Member(profile.id,name,profile.id,model)
            seen.add((profile.id,model))
    return choices


def default_target(room,choices):
    last=last_model(room)
    profiles={p.id:p for p in room.profiles}
    if last:
        matches=[name for name,m in choices.items() if identity(profiles[m.provider_id],m)[:4]==last[:4]]
        if matches:
            return next((name for name in matches if choices[name].id==last[4]),matches[0])
    active=room.active_profile()
    return next((name for name,m in choices.items() if (m.provider_id,m.model)==(active.id,active.model)),
                next(iter(choices),HUMAN_ONLY))


def caption(name,choices):
    if name==HUMAN_ONLY: return tr(name)
    member=choices.get(name)
    if member and member.model.casefold() not in name.casefold():
        return name+' · '+member.model
    return name


class ModelPicker(EnumCombo):
    choices={}

    def caption(self,value):
        return caption(value,self.choices)


class Talk:
    def __init__(self, room, parent, button):
        self.room=room
        self.key=None
        self.target=tk.StringVar(value=HUMAN_ONLY)
        head=tk.Frame(parent,bg=p.SURFACE)
        head.pack(fill='x',padx=24,pady=15)
        self.invite=button(head,'局域网参会',room.open_lan,icon='network',compact=True)
        self.invite.pack(side='right')
        button(head,'导出记录',room.download_history,icon='download',compact=True).pack(side='right',padx=8)
        tk.Label(head,textvariable=room.room_title,bg=p.SURFACE,fg=p.INK,
                 font=(p.FONT,15,'bold'),anchor='w').pack(side='left',fill='x',expand=True)
        footer=tk.Frame(parent,bg=p.SURFACE)
        footer.pack(side='bottom',fill='x',padx=24,pady=(12,14))
        box=tk.Frame(footer,highlightthickness=1,highlightbackground=p.LINE,highlightcolor=p.ACCENT,bg=p.SURFACE)
        box.pack(fill='x')
        self.entry=tk.Text(box,height=3,wrap='word',font=(p.FONT,room.preferences['message_font_size']),
                           fg=p.INK,bg=p.SURFACE,insertbackground=p.ACCENT,bd=0,highlightthickness=0,
                           undo=True,padx=12,pady=10)
        self.entry.pack(fill='x')
        self.entry.bind('<Return>',self.enter)
        self.entry.bind('<Control-Return>',self.enter)
        self.entry.bind('<FocusIn>',lambda _:box.configure(highlightbackground=p.ACCENT))
        self.entry.bind('<FocusOut>',lambda _:box.configure(highlightbackground=p.LINE))
        bar=tk.Frame(box,bg=p.SURFACE)
        bar.pack(fill='x',padx=10,pady=(0,10))
        self.send_btn=button(bar,'发送',self.send,primary=True,icon='send')
        self.send_btn.pack(side='right')
        self.picker=ModelPicker(bar,textvariable=self.target,state='readonly',width=30)
        self.picker.pack(side='left')
        self.people=button(bar,'管理 AI 成员',room.open_members,compact=True,icon='people')
        self.people.pack(side='left',padx=10)
        self.note=tk.Label(footer,bg=p.SURFACE,fg=p.MUTED,anchor='w',font=(p.FONT,9))
        self.note.pack(fill='x',pady=(6,0))
        self.target.trace_add('write',lambda *_:self.status())
        self.last=None

    def status(self):
        shared=self.room.lan.share_cutoff(self.room.current_room.id) is not None
        status=(shared,self.target.get(),self.room.running,len(self.room.online_guests))
        if status==self.last: return
        self.last=status
        audience=(tr('局域网共享中，访客可见')+' · '+str(status[-1]) if shared else tr('未开启局域网共享'))
        hint=tr('不调用 AI') if self.target.get()==HUMAN_ONLY else tr('仅向所选模型提问，可能产生费用。')
        if self.room.running: hint=tr('请等待当前任务结束。')
        self.note.configure(text=audience+'   ·   '+hint,fg=p.GREEN if shared else p.MUTED)
        self.picker.configure(state='disabled' if self.room.running else 'readonly')
        for b in (self.send_btn,self.people): b.configure(state='disabled' if self.room.running else 'normal')

    def text(self):
        return self.entry.get('1.0','end-1c').strip()

    def save_draft(self):
        if self.key is not None:
            self.room.talk_drafts[self.key]=self.entry.get('1.0','end-1c')
            if self.text(): self.room.talk_recipients[self.key]=self.target.get()
            else: self.room.talk_recipients.pop(self.key,None)

    def refresh(self,entering=False):
        room=self.room
        changed=self.key!=room.current_room.id
        if changed:
            self.save_draft()
            self.key=room.current_room.id
            self.entry.delete('1.0','end')
            self.entry.insert('1.0',room.talk_drafts.get(self.key,''))
            self.entry.edit_reset()
        self.picker.choices=choices=participants(room)
        names=(*choices,HUMAN_ONLY)
        self.picker.configure(values=names)
        if changed or entering:
            saved=room.talk_recipients.get(self.key) if self.text() else None
            self.target.set(saved if saved in names else default_target(room,choices))
        elif self.target.get() not in names:
            self.target.set(default_target(room,choices))
        self.timeline.load([m for m in room.store.recent(self.key) if m.details.get('talk') or m.details.get('public_note')])
        self.last=None
        self.status()

    def enter(self,event):
        if event.state&1 or not self.room.preferences['send_with_enter'] and not event.state&4: return
        self.send()
        return 'break'

    def send(self):
        room=self.room
        text=self.text()
        if room.running or not text or self.key!=room.current_room.id or room.shell.active!='talk': return False
        if len(text)>16000:
            messagebox.showinfo(tr('消息太长'),tr('请把这条消息拆成每段 16,000 字以内。'),parent=room.root)
            return False
        name=self.target.get()
        if name==HUMAN_ONLY:
            room.append_message(self.key,'你',text,details={'talk':True})
        else:
            member=participants(room).get(name)
            if not member: return False
            try:
                targets=snapshot_targets([member],room.profiles)
            except (ReplyError,ValueError,OSError) as exc:
                messagebox.showerror(tr('聊天'),str(exc),parent=room.root)
                return False
            scope=targets[0].scope
            model_id=identity(targets[0].profile,member)
            history=[m for m in room.store.recent(self.key) if m.details.get('talk') and
                     m.details.get('talk_model',model_id)==model_id and
                     (scope in m.recipients or m.details.get('profile_id')==scope)]
            room.append_message(self.key,'你',text,(scope,),details={'talk':True,'talk_model':model_id,'audience':[name]})
            room.store.set_settings(talk_last_model=json.dumps(model_id))
            room.control=DiscussionControl(1)
            room.running=True
            room.discussing=False
            room.activity.set('等待成员回复…')
            room.update_controls()
            threading.Thread(target=room.dispatch,args=(text,targets,history,'',False,False,1,'',None,room.control),
                             kwargs={'talk':model_id},daemon=True).start()
        self.entry.delete('1.0','end')
        self.entry.edit_reset()
        room.talk_drafts[self.key]=''
        room.talk_recipients.pop(self.key,None)
        self.entry.focus_set()
        return True

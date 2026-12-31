"""Local session labels and links to existing task logs. No network access."""
import json
import re
from dataclasses import replace

from room_core import data_dir
from room_locale import tr


def short_title(value):
    """Select a topic phrase, skipping common filler and credential patterns."""
    value=re.split(r'\n\s*\n|\x60{3}',value[:1600],maxsplit=1)[0]
    value=re.sub(r'(?i)(?:api[_ -]?key|password|secret|token|bearer|authorization|密码|密钥|金钥)\s*[:=：]?\s*\S+', ' ', value)
    value=re.sub(r'(?i)(?:https?://|www\.|[a-z]:[\\/]|/|sk-|gh[pousr]_)\S+|\S+@\S+|[A-Za-z\d_=-]{24,}|\d{7,}', ' ', value)
    value=re.sub(r'(?m)^\s*(?:@\S+\s+|[#*>\x60~]+\s*)+', '', value)
    for part in re.split(r'[。\n！？?!；;]|(?<=\w)\.\s+',value):
        part=' '.join(part.split()).strip('，,:：、。.-— ')
        part=re.sub(r'^(?:(?:你好|您好|麻烦你?|我想要?|我需要|请问|请你?|能不能|能否|可以|帮我|给我|替我|一下|(?:做|写|制作|生成|创建)(?:一个|一份|个))[\s，,：:]*)+', '', part)
        part=re.sub(r'(?i)^(?:(?:hello|hi|please|could you|can you|help me|i need|write|create|make|a|an|the)\b[\s,:]*)+', '',part)
        part=re.sub(r'^(整理|分析|检查|总结|优化|改写|翻译|比较|修复|设计)(?:一下)?(?:这份|这个|以下的?)?', r'\1', part)
        part=re.sub(r'(?:谢谢|好吗|吧|呢|可以吗|お願いします|해주세요|주세요)$','',part).strip(' ，,:：。')
        if not part or part.casefold() in {'谢谢','你好','thanks','ok','好的','在吗','test','こんにちは','안녕하세요'}:
            continue
        if not any(ch.isalpha() for ch in part): continue
        first=re.split('[，,：:]',part)[0].strip()
        if len(first)>=6: part=first
        limit=16 if re.search('[一-龥ぁ-ヿ가-힣]',part) else 32
        if len(part)>limit:
            head=part[:limit]
            if head.rfind(' ')>=limit*.6: head=head.rsplit(' ',1)[0]
            part=head.rstrip(' -，的与和、')+'…'
        return part
    return ''


def unique(label,rooms,exclude=None):
    taken={r.name.casefold() for r in rooms if r.id!=exclude}
    if label.casefold() not in taken: return label
    index=2
    while True:
        suffix=' · '+str(index)
        name=label[:36-len(suffix)]+suffix
        if name.casefold() not in taken: return name
        index+=1


class Sessions:
    def __init__(self, store):
        self.store=store
        self.db=store.db
        self.drafts={}
        with self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS session_views (
                room TEXT PRIMARY KEY, pending INTEGER DEFAULT 0, generated INTEGER DEFAULT 0,
                mode TEXT DEFAULT 'chat', touched INTEGER DEFAULT 0,
                agent_log TEXT DEFAULT '', flow_log TEXT DEFAULT '')""")
            # Leave imported and named conversations unchanged.
            self.db.execute("""INSERT OR IGNORE INTO session_views(room,pending)
                SELECT id,1 FROM rooms WHERE id='' AND name='通用群聊' AND directory=''
                AND NOT EXISTS(SELECT 1 FROM messages WHERE room='')""")

    def pending(self,room):
        result=self.db.execute('SELECT pending FROM session_views WHERE room=?',(room,)).fetchone()
        return bool(result and result[0])

    def ordered(self):
        order=dict(self.db.execute('SELECT room,touched FROM session_views'))
        return sorted(self.store.rooms(),key=lambda r:order.get(r.id,0),reverse=True)

    def create(self):
        rooms=self.store.rooms()
        if self.pending(''):
            rooms=[replace(r,name=tr('未命名聊天')) if r.id=='' else r for r in rooms]
        room=self.store.add_room(unique(tr('未命名聊天'),rooms))
        with self.db:
            self.db.execute("INSERT INTO session_views(room,pending,mode,touched) SELECT ?,1,'home',coalesce(max(touched),0)+1 FROM session_views",(room.id,))
        return room

    def rename(self,room,name):
        with self.db:
            self.db.execute('UPDATE rooms SET name=? WHERE id=?',(name,room.id))
            self.db.execute('UPDATE session_views SET pending=0,generated=0 WHERE room=?',(room.id,))
        return replace(room,name=name)

    def shared_name(self,room):
        # A title derived from an earlier private request is outside LAN history cutoffs.
        row=self.db.execute('SELECT generated FROM session_views WHERE room=?',(room.id,)).fetchone()
        return 'Model Room' if row and row[0] else room.name

    def mode(self,room):
        row=self.db.execute('SELECT mode FROM session_views WHERE room=?',(room,)).fetchone()
        return row[0] if row and row[0] in ('agent','flow','home','auto','talk') else 'chat'

    def started(self,room,mode,topic,log=None):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO session_views(room) VALUES (?)",(room.id,))
            self.db.execute("UPDATE session_views SET mode=?,touched=(SELECT max(touched)+1 FROM session_views) WHERE room=?",(mode,room.id))
            if log and mode in ('agent','flow'):
                self.db.execute('UPDATE session_views SET '+mode+'_log=? WHERE room=?',(log.name,room.id))
            if self.pending(room.id) and (label:=short_title(topic)):
                room=replace(room,name=unique(label,self.store.rooms(),room.id))
                self.db.execute('UPDATE rooms SET name=? WHERE id=?',(room.name,room.id))
                self.db.execute('UPDATE session_views SET pending=0,generated=1 WHERE room=?',(room.id,))
        return room

    def transcript(self,room,mode):
        if mode not in ('agent','flow'): return ''
        row=self.db.execute('SELECT '+mode+'_log FROM session_views WHERE room=?',(room,)).fetchone()
        if not row or not re.fullmatch(r'[a-f0-9]{32}\.jsonl',row[0]): return ''
        path=data_dir()/'agent-tasks'/row[0]
        if path.is_symlink(): return ''
        try:
            with path.open(encoding='utf8') as f:
                lines=f.read(500000).splitlines()
        except (OSError,UnicodeError): return ''
        parts=[]
        for line in lines:
            try: item=json.loads(line)
            except ValueError: continue
            if isinstance(item,dict):
                parts.append(f"[{item.get('stage','')}] {item.get('who','')}\n{item.get('text','')}")
        return '\n\n'.join(parts)

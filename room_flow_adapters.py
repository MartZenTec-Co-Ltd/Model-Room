"""Snapshots of locally selected connections. No credential material in plans or history."""
from dataclasses import dataclass, replace
import os
import json
from pathlib import Path
import tempfile
import threading

from room_core import CodexClient
from room_agents import HarnessClient
from room_claude import ClaudeCodeClient
from room_locale import tr
from room_flow import MODES, FlowError, Result, dump, structured
from room_flow_mcp import invoke
from room_providers import Profile, ask_profile
from room_task_tools import ToolBroker

HAND='Manual'
MCP='MCP · stdio'


@dataclass(frozen=True)
class Endpoint:
    kind: str
    profile: object=None
    personality: str=''
    path: str=''

    @property
    def modes(self):
        if self.kind==HAND:
            return (MODES[5],MODES[3]) if os.name=='nt' and self.path else (MODES[3],)
        if self.kind=='desktop': return (MODES[5],)
        if self.kind=='mcp': return (MODES[4],)
        if self.kind in ('codex','dsh-cli','claude-cli'): return MODES[:3]
        return MODES[:2]


def registry(room):
    found={}
    for agent in room.detected_agents:
        if not agent.path: continue
        if agent.kind in ('workbuddy','doubao'):
            found[agent.name]=Endpoint(HAND,path=agent.path)
        elif agent.kind=='codex':
            found['Codex']=Endpoint('codex',path=agent.path)
        elif agent.kind in ('claude','dsh','codebuddy'):
            kind=agent.kind+'-cli'
            profile=Profile('local-'+agent.kind,agent.name,agent.path,'configured',transport=kind)
            found[agent.name]=Endpoint(kind,profile,path=agent.path)
    states=room.local_models.states()
    def register(name,p,personality=''):
        if not p.model or (p.transport=='llama-cpp' and states.get(p.id.removeprefix('llama-'))!='running'): return
        label=name+'  /  '+p.model
        if label in found:
            if found[label].profile==p: return
            label+=' · '+p.id
        found[label]=Endpoint(p.transport,p,personality)
    profiles={p.id:p for p in room.profiles}
    for member in room.members:
        if p:=profiles.get(member.provider_id):
            register(member.name,replace(p,model=member.model,name=member.name),member.personality)
    for p in profiles.values(): register(p.name,p)
    found[HAND]=Endpoint(HAND)
    if os.name=='nt': found['Windows · Desktop']=Endpoint('desktop')
    found[MCP]=Endpoint('mcp')
    return found


def collect(folder,audit):
    broker=ToolBroker(folder,audit)
    files={}
    size=0
    for i,item in enumerate(Path(folder).rglob('*')):
        if i>=500: raise FlowError('临时目录项目过多，请拆分任务。')
        relative=item.relative_to(folder)
        if any(s.startswith('.') or s in ('node_modules','__pycache__') for s in relative.parts): continue
        if item.suffix.lower() not in {'.py','.txt','.md','.html','.css','.ts','.tsx','.js','.jsx','.json','.rs','.go','.csv','.java','.cpp','.h','.c','.vue','.sql','.yaml','.yml'}: continue
        path=broker.path(str(relative))
        if not path.is_file(): continue
        raw=broker.bytes(path)
        size+=len(raw)
        if len(files)>=20 or size>512000: raise FlowError('一次交付最多 20 个文字文件，共 500 KB。')
        files[relative.as_posix()]=raw.decode('utf-8-sig')
    return files


class Adapters:
    def __init__(self,targets,models,argv=(),tool=''):
        self.targets,self.models=targets,models
        self.argv,self.tool=argv,tool
        self.active=set()
        self.lock=threading.Lock()
        self.closed=False
        self.flow=None

    def stop(self):
        with self.lock:
            self.closed=True
            clients=list(self.active)
        for client in clients: client.close()

    def request(self,target,prompt,context,folder,write=False):
        p=target.profile
        clients={'codex':CodexClient,'dsh-cli':HarnessClient,'claude-cli':ClaudeCodeClient}
        if target.kind not in clients:
            if target.kind=='custom-cli':
                if not self.flow.confirm('自定义 CLI · 仅允许可信程序',p.base+'\n'+p.cli_config+'\n'+prompt+'\n'+context)[0]:
                    raise FlowError('未授权自定义 CLI。')
            return ask_profile(p,prompt,context,personality=target.personality,llama_client=self.models).body
        client=clients[target.kind]()
        with self.lock:
            if self.closed: raise FlowError('任务已停止')
            self.active.add(client)
        try:
            if target.kind=='codex':
                return client.ask(prompt,context,folder,write,target.path,personality=target.personality)
            if target.kind=='claude-cli':
                return client.ask(p,prompt,context,personality=target.personality,staging=folder if write else None).body
            return client.ask(p,prompt,context,p.credential()[0],personality=target.personality,
                              staging=folder if write else None).body
        finally:
            client.close()
            with self.lock: self.active.discard(client)

    def call(self,name,prompt,context):
        target=self.targets[name]
        if MODES[0] not in target.modes: raise FlowError('此成员不能直接回答。')
        with tempfile.TemporaryDirectory(prefix='Room-Read-') as tmp:
            return self.request(target,prompt,context,tmp)

    def delegate(self,j,prompt,context,flow):
        target=self.targets[j.member]
        if j.mode not in target.modes: raise FlowError('执行模式与成员不兼容。')
        if j.mode==MODES[5]:
            content=prompt if not j.after and 'Revision needed:' not in prompt else prompt+'\n'+context
            ok,reply=flow.confirm(j.role+' · '+j.member,content,True,desktop=target.path)
            if not ok: raise FlowError('人工交接被拒绝。')
            return Result(reply)
        if j.mode==MODES[4]:
            info=dump(self.argv)+'\n'+self.tool+'\n'+prompt+'\n'+context
            ok,reply=flow.confirm('MCP · 填写工具参数 JSON',info,True)
            if not ok: raise FlowError('未授权 MCP。')
            args=structured(reply)
            if not flow.confirm('MCP · 启动本机程序并调用工具',dump(self.argv)+'\n'+self.tool+'\n'+dump(args))[0]:
                raise FlowError('未授权 MCP。')
            result=invoke(self.argv,self.tool,args,flow)
            if not flow.confirm('将工具结果发送给下游与审核者',result)[0]: raise FlowError('交付被拒绝。')
            return Result(result)
        with tempfile.TemporaryDirectory(prefix='Room-Stage-') as tmp:
            notice=('本次将授权第三方 Agent 在空白临时目录使用原生工具。其内部操作不逐步核准。'
                    '临时目录不是系统沙箱，请只运行可信程序。仅收集常用 UTF-8 代码和文档，临时目录随后删除。\n')
            executable=target.path or (target.profile.base if target.profile else target.kind)
            if not flow.confirm(j.member+' · '+j.role,tr(notice.strip())+'\n'+executable+'\n'+tmp+'\n'+prompt+'\n'+context)[0]:
                raise FlowError('未授权外部工作区。')
            text=self.request(target,prompt+'\nCreate deliverables in the current temporary folder only. Use UTF-8 text files only.',context,tmp,True)
            flow.check()
            files=collect(tmp,flow.audit)
            if not flow.confirm('将成果发送给下游与审核者',text+'\n'+dump(files))[0]: raise FlowError('交付被拒绝。')
            return Result(text,files)

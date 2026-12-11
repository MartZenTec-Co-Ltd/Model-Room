"""Explicit user-configured one-shot CLI bridge. No shell interpretation."""
import json
import os
from pathlib import Path
import subprocess
import threading
from tempfile import TemporaryDirectory
from room_core import DeepSeekReply,ReplyError
from room_agents import launcher
from room_platform import child_environment
from room_personality import personality_instruction


def configuration(value):
    try:
        data=json.loads(value)
        args=data.get('args',[])
        if not isinstance(args,list) or not all(isinstance(a,str) and '\x00' not in a for a in args): raise ValueError()
        if data.get('input','stdin') not in {'stdin','argument'}: raise ValueError()
        if data.get('input')=='argument' and not any('{prompt}' in a for a in args): raise ValueError()
        if data.get('output','text') not in {'text','json'}: raise ValueError()
        if not isinstance(data.get('field','result'),str): raise ValueError()
        if not 5<=int(data.get('timeout',180))<=600: raise ValueError()
        if data.get('cwd') and not Path(data['cwd']).is_dir(): raise ValueError()
        return data
    except (ValueError,TypeError,AttributeError):
        raise ReplyError('CLI 配置无效：参数须为 JSON 字符串数组，超时为 5–600 秒。') from None


class CustomAgentClient:
    def __init__(self):
        self.lock=threading.Lock(); self.processes=set(); self.closed=False

    def ask(self,profile,text,context,*,personality=''):
        config=configuration(profile.cli_config)
        prefix,_=launcher('custom',profile.base)
        if not prefix: raise ReplyError('找不到可调用程序。请选择原生程序或 Node.js 入口；不直接运行 CMD/BAT。')
        prompt=('You are '+profile.name+'. Reply to the conversation in the user’s language.\n'
                +personality_instruction(personality)+'\nReference conversation:\n'+context+'\nNew message:\n'+text)
        arguments=[a.replace('{model}',profile.model).replace('{prompt}',prompt) for a in config.get('args',[])]
        env=child_environment()
        for name in ('DEEPSEEK_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY','BRAVE_SEARCH_API_KEY','HF_TOKEN','GH_TOKEN','GITHUB_TOKEN'):
            env.pop(name,None)
        process=None
        try:
            with TemporaryDirectory(prefix='ModelRoom-Agent-') as temporary:
                with self.lock:
                    if self.closed: raise ReplyError('房间已关闭。')
                    process=subprocess.Popen([*prefix,*arguments],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                        text=True,encoding='utf-8',errors='replace',cwd=config.get('cwd') or temporary,env=env,
                        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    self.processes.add(process)
                try:
                    output,_=process.communicate(prompt if config.get('input','stdin')=='stdin' else '',timeout=int(config.get('timeout',180)))
                except subprocess.TimeoutExpired:
                    process.kill(); process.communicate()
                    raise ReplyError('自定义 Agent 等待超时，请检查是否启用一次性非交互模式。') from None
                if process.returncode: raise ReplyError('自定义 Agent 调用失败，请检查程序参数、登录与权限；原始错误未发送到群聊。')
                if config.get('output')=='json':
                    try:
                        result=json.loads(output)
                        for field in config.get('field','result').split('.'): result=result[field]
                        output=result
                    except (ValueError,KeyError,TypeError): raise ReplyError('Agent JSON 输出字段不匹配。') from None
                if not isinstance(output,str) or not output.strip(): raise ReplyError('Agent 没有返回文字回复。')
                return DeepSeekReply(output.strip(),{'endpoint':'local://custom-agent','model':profile.model,'status':'CLI 0'})
        except OSError: raise ReplyError('无法启动自定义 Agent，请检查程序及运行环境。') from None
        finally:
            if process:
                with self.lock: self.processes.discard(process)

    def close(self):
        with self.lock:
            self.closed=True
            for p in self.processes:
                if p.poll() is None: p.kill()

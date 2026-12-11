"""Tencent's documented CodeBuddy headless CLI, with tools and MCP disabled."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading
import time
from room_agents import launcher
from room_core import DeepSeekReply,ReplyError
from room_platform import child_environment
from room_personality import personality_instruction


class CodeBuddyClient:
    def __init__(self):
        self.lock=threading.Lock()
        self.processes=set()
        self.capabilities={}
        self.closed=False

    def ask(self,profile,text,context,*,personality=''):
        prefix,_=launcher('codebuddy',profile.base)
        if not prefix:
            raise ReplyError('未找到 CodeBuddy CLI。WorkBuddy 桌面程序需另配官方 CLI 或 API。')
        with self.lock: known=self.capabilities.get(prefix)
        if known is None:
            try:
                result=subprocess.run([*prefix,'--help'],stdin=subprocess.DEVNULL,capture_output=True,
                    text=True,encoding='utf-8',errors='replace',timeout=15,env=child_environment(),
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            except (OSError,subprocess.TimeoutExpired):
                raise ReplyError('无法验证 CodeBuddy CLI 的纯聊天参数。') from None
            help_text=result.stdout+result.stderr
            known=result.returncode==0 and all(flag in help_text for flag in ('--tools','--disallowedTools','--setting-sources','--mcp-config','--output-format','--strict-mcp-config','--no-session-persistence'))
            with self.lock: self.capabilities[prefix]=known
        if not known:
            raise ReplyError('这个 CodeBuddy CLI 版本缺少必要的纯聊天参数，请更新或使用 API 连接。')
        env=child_environment()
        env['CODEBUDDY_CODE_DISABLE_BACKGROUND_TASKS']='1'
        for name in ('DEEPSEEK_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY','BRAVE_SEARCH_API_KEY'):
            env.pop(name,None)
        prompt=('你是群聊成员 '+profile.name+'。这里只讨论给定材料，不调用工具、不访问本地文件。'
                +personality_instruction(personality)+'\n参考对话\n'+context+'\n用户消息\n'+text)
        process=None; started=time.perf_counter()
        try:
            with TemporaryDirectory(prefix='ModelRoom-CodeBuddy-') as directory:
                mcp=Path(directory)/'empty-mcp.json'; mcp.write_text('{"mcpServers":{}}')
                command=[*prefix,'-p','--output-format','json','--tools','','--disallowedTools','*',
                         '--setting-sources','','--strict-mcp-config','--mcp-config',str(mcp),'--no-session-persistence']
                if profile.model and profile.model!='configured': command+=['--model',profile.model]
                with self.lock:
                    if self.closed: raise ReplyError('房间已关闭。')
                    process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                        text=True,encoding='utf-8',errors='replace',cwd=directory,env=env,
                        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    self.processes.add(process)
                try: output,_=process.communicate(prompt,timeout=180)
                except subprocess.TimeoutExpired:
                    process.kill(); process.communicate()
                    raise ReplyError('CodeBuddy CLI 等待超时。') from None
                if process.returncode:
                    raise ReplyError('CodeBuddy CLI 未完成请求，请检查登录、额度和版本。')
                try: response=json.loads(output)
                except ValueError: raise ReplyError('CodeBuddy CLI 未返回有效 JSON。') from None
                if not isinstance(response,dict) or response.get('is_error') or not isinstance(response.get('result'),str) or not response['result'].strip():
                    raise ReplyError('CodeBuddy CLI 未返回可读取的聊天回复。')
                usage=response.get('usage') or {}
                return DeepSeekReply(response['result'].strip(),{'endpoint':'local://codebuddy','model':profile.model,
                    'status':'CLI 0','elapsed':round(time.perf_counter()-started,2),
                    'prompt_tokens':usage.get('input_tokens'),'completion_tokens':usage.get('output_tokens')})
        except OSError:
            raise ReplyError('无法启动 CodeBuddy CLI。') from None
        finally:
            if process:
                with self.lock: self.processes.discard(process)

    def close(self):
        with self.lock:
            self.closed=True
            for process in self.processes:
                if process.poll() is None: process.kill()

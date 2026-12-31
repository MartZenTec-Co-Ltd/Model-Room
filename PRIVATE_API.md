# Private local interface / 本机私有互通接口

## v2.0.0-beta.6 · MCP

在协作编排的「成员与接入」开启收件箱，复制连接信息。将 base_url 和 token 分别放入外部 MCP 客户端的临时环境变量 MODELROOM_URL、MODELROOM_TOKEN。用本机 Python 3.11+ 启动随包提供的 room_flow_mcp.py。仅这个可选的独立桥接程序需要 Python，Windows 主程序不需要。重新开启后更新地址与令牌，复制后清理剪贴板。

Enable the local inbox under Orchestration → Integrations. Configure a trusted stdio MCP host to launch the following process with fresh per-session environment values. Avoid storing actual tokens in files.

~~~json
{"command":"python","args":["/absolute/path/room_flow_mcp.py"],"env":{"MODELROOM_URL":"<base_url>","MODELROOM_TOKEN":"<token>"}}
~~~

- `workflow_status({})` returns the phase from GET /v1/status. It omits goals and results.
- `workflow_draft({"goal":"Prepare a test plan"})` posts a draft to /v1/inbox with kind workflow. Acceptance means queued. The local user must import, start and approve it. A busy room defers drafts. No remote approval, execution, stop or result access.
- To use a client tool as a worker, choose **MCP · stdio**. Enter a trusted absolute executable with fixed arguments such as `["C:/Tools/python.exe","C:/Tools/local_server.py"]` and an exact tool name. Supply a JSON object at handoff, check the program and arguments and approve once. A trusted server can use your account permissions. No OS isolation. The first page of tools/list must contain the tool. Text only, 120 s timeout, 1 MiB per line, 64,000 characters for returned text. No automatic retries or approval.
- 作为客户端，在执行者中选 MCP · stdio，填本机可信程序及固定参数的 JSON 数组和工具名。收到交接时填写参数对象，核对并批准。本机程序可使用当前用户权限。结果只取文字，分享给后续成员前需核准。

## Loopback HTTP


Version: v1, experimental. 本接口只供你自己的本机软件对接，默认关闭，仅限本机。可用独立的 MCP 桥接程序。

在「设置 → 通用 → 私有接口」或聊天框＋菜单开启，然后点击「复制连接信息（含密钥）」。获取 `base_url` 和 `token`；不要把 token 放进截图、GitHub、URL 查询参数或日志。每次重新开启都会重新生成 token。

Enable under Settings → General → Private interface, or the composer + menu. Copy the connection information locally. The service binds only to `127.0.0.1` on an automatically allocated port, uses an ephemeral Bearer token and switches off on app exit. Do not expose it through a proxy, LAN bind or port forwarding.

All requests require `Authorization: Bearer <token>`. Browser Origin requests are rejected; no permissive CORS. Body limit: 64,000 bytes; draft limit: 16,000 characters; inbox: 32 entries.

| Method | Path | Result |
| --- | --- | --- |
| GET | `/v1/status` | Application/version/scope only; no private transcripts |
| POST | `/v1/inbox` | Accept a text draft: `{"kind":"message","message":"..."}` or `kind: "task"` |

成功投递返回 HTTP 202，表示进入本机收件队列。用户须确认载入输入框，再手动发送或准备任务。投递不等于模型回复、任务执行或操作核准。接口不存在 `/approve`、`/execute`、文件读取或聊天记录导出端点。所有实际工具操作仍由本机用户在核准界面决定。

An HTTP 202 means queued, not executed. The local user must accept the draft, then send/start separately. There are no remote approval, execution, file-read or transcript endpoints.

```python
import json
import urllib.request

# Paste your local connection values here at runtime. Never commit a real token.
base_url = input("Local base_url: ").rstrip("/")
from getpass import getpass
token = getpass("Local token: ")
request = urllib.request.Request(
    base_url + "/v1/inbox",
    data=json.dumps({"kind": "task", "message": "Please draft a project presentation."}).encode(),
    headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
)
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open(request, timeout=5) as response:
    print(response.status)  # 202 = queued for local review
```

繁體：僅本機、臨時金鑰、預設關閉。投遞草稿不會自動執行；本機使用者保留核准權。

日本語：ローカル専用・一時トークン・初期無効。下書きの送信だけで、自動実行や承認はできません。

한국어: 로컬 전용, 임시 토큰, 기본 꺼짐. 초안 제출만 가능하며 자동 실행이나 승인은 불가능합니다.

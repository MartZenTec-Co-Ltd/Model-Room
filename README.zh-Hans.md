# Model Room · 多模型 Agent 工作空间

**[下载 Windows x64 独立版](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases/download/v2.0.0-beta.6/ModelRoom-v2.0.0-beta.6-Windows-x64.exe)** · [v2.0.0-beta.6](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases/tag/v2.0.0-beta.6)

## 一个聊天，五种模式

选择 **聊天**，直接输入问题。程序会在本机记住你上次在聊天里发消息给哪个模型，重启后仍会选中它。首次使用或找不到原模型时，优先选择当前连接的模型，其次是列表中的第一个模型。发送前可在输入框下方切换。选择 **仅群内发言** 可与真人聊天，不会调用 AI 或清除上次使用的模型。点 **局域网参会** 邀请朋友。共享期间，新消息和模型回复对访客可见。

按 **Ctrl + N** 新建聊天，默认选中 **自动**。输入「请根据附件做季度汇报，生成一份 Word 文档」，按 **Ctrl + Enter** 或发送箭头即可开始。当前聊天里首个可用成员判断需求，普通问题直接回答，任务可交给一个 Agent，或由 2–3 个成员并行分工后汇总。只有一个可用成员时由它独立完成。

**发送后**，参与的成员可能收到请求和附件，模型调用可能产生费用。负责判断的成员可参考本聊天中相同连接最近四次自动问答。**最终核准** 前可以查看分工、内容、文件名和保存目录。点 **退回修改** 可重新编辑请求。自动模式仅在核准后在所选目录新建最多八项，包括文本、代码、Word、PPT 和文件夹。覆盖文件、命令和桌面操作请用 **个人任务** 逐次核准。

想自己安排角色时选 **团队协作**。让模型互相交流时选 **模型讨论 → 全体成员 → 自由讨论**，可随时暂停、插话或结束。

**我的聊天** 按最近使用顺序显示。新聊天第一次发送有效消息或启动任务后，软件在本机从首句提取标题。点放大镜查找标题，按 **F2** 重命名。手动命名会保留。自动标题仅在本机显示，局域网访客看到的名称是 Model Room。草稿在本次运行期间保留，重启后可查聊天和已保存的任务记录。

## 从新聊天开始

1. 在 **新聊天** 里选个人任务、团队协作或模型讨论。点模板后可以改文字，点 **＋** 加资料。按 **Ctrl + Enter** 或向上箭头进入下一页。核对后才开始任务或发送消息。
2. 个人任务可以先选 **计划 / 只读**。在 **个人任务 → 工具与成员** 调整模型和工具。在 **团队协作 → 运行选项** 调整并发、调用和返工上限。群聊的联网和历史分享开关在 **对话选项**。
3. **桌面输入（Windows）** 可以给没有 API 的应用交任务。先打开目标会话，清空输入框。点首页的 **桌面输入**，选窗口和输入框，第一次建议用 **仅填入**。它只填预览文字，多行会合为一行，不会上传附件。核对目标应用的发送键是 Enter 还是 Ctrl + Enter，再用 **填入并发送**。请在目标应用确认结果，按键不代表送达。切勿发密码或密钥。
4. 在协作编排中将执行方式设为 **桌面输入**。第三方应用可能使用其自身的操作权限和额度。请复制回复，回到 **本机核准 → 粘贴回复**，检查后再交给团队。无法识别输入框时改用 **人工交接**。
5. 在 **技能库 → 技能下载目录 → 选择目录** 设置本机可写目录。新安装的技能使用该目录。切换目录不会移动旧文件，选回原位置即可重新使用。

## v2.0.0-beta.6 · 协作编排预览版

1. 首页选 **团队协作 → 组建团队 → 离线演示**，核准示例分工。看板展示 A、B 并行执行，C 汇总，审核退回 A 后只重做 A 和 C。演示用固定内容，不访问模型或项目。
2. 正式使用时，先在设置中配置连接，在本地 API 中启动 GGUF，或在 **成员与接入** 检测命令行程序。找到程序仅说明已安装，登录和额度由各服务管理。主管与审核者需要能输出 JSON。
3. 输入目标和验收标准，选场景、主管、审核者和 1–8 个岗位。把测试岗的「等待」填为 `1,2`，它会等前两岗完成。自动派工仅在相同模式的已选执行者之间调整，关掉后按表执行。保存团队会记住分工，不保存本轮核准。
4. **直接回答** 交付文字。**原生 Agent** 可选技能并提议在项目内读写或制作 Word、PPT，每项经你核准后立即执行。**外部工作区** 让 Codex、Claude Code 或 DeepSeek Harness 在空白临时目录使用原生工具。仅有桌面程序的 WorkBuddy 和豆包使用 **人工交接**，复制任务到对方窗口后粘贴回复。MCP 接入见 [PRIVATE_API.md](PRIVATE_API.md)。
5. 执行看板可查看依赖图和导出报告。并发 1–4，同名成员依次执行。审核可退回指定岗位及后续依赖，最多 5 轮。调用上限统计调度次数，不代表费用或第三方内部调用。停止后不再派工，已提交的修改和费用不会撤销。

**权限边界** 任务、依赖成果和审核材料可能发给所选服务。长材料会截短，审核结论需自行验证。外部程序按任务授权，其内部操作不逐步弹窗，临时目录不提供系统级隔离。仅收集常用 UTF-8 文件，最多 20 份、共 500 KB。核准分享后可送审，验收后逐项确认写入项目。临时目录会删除。报告与执行记录保存在本机，分享前请检查敏感内容。

### 本地 GGUF 计算模式

停止模型，在 **本地 API → 检测显卡** 选择自动、CPU、GPU 或手动分层，再启动。自动优先独显，无可用设备时选 CPU。GPU 可指定设备，手动可设层数。看「实际运行」核对卸载层数，问号表示引擎没有给出确认。Windows 可选 CPU 或 Vulkan 引擎，Linux 请提供匹配驱动和后端的 llama-server。AMD 可尝试 Vulkan 或 HIP/ROCm，NVIDIA 可尝试 CUDA 或 Vulkan。切换显卡不会扩大上下文，遇到请求过长仍要调整上下文或减少工具。

[Linux · CLI / AppImage / DEB](LINUX-BETA.zh-Hans.md) · [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md)

## 本地 GGUF API · Windows 预览版

1. 点击主窗口右上角的**本地 API**，导入或选择 GGUF，启动后打开**共享所选模型**。右上角会显示已共享的模型数量。再次点击可返回原页面。高级选项仍在「模型设置」里。
2. 其他本机软件选择「OpenAI 兼容 / Chat Completions」，分别复制 **Base URL、Model ID、API 密钥**。若对方要求完整请求地址，改用「复制完整链接」，不要重复拼接路径。
3. 逐个开启可共享多个模型。同一把密钥能调用所有已共享模型。「重置密钥」会撤销旧密钥。关闭最后一个共享模型或退出程序后，密钥失效，下次开启请重新复制。

Harness 长请求可在「本地 API」页停止模型后调整**上下文 tokens**。选择后按模型自动保存，重启并重新共享即可。运行时优先显示引擎报告的容量。输入 15,752 加上 512 个回复 token，在 16,384 下只剩 120 个。如果模型和内存允许，可选 32,768，为工具结果留出空间。超限返回 HTTP 400 和 `context_length_exceeded`，不会擅自删除指令或工具。

仅限本机，默认地址为 `http://127.0.0.1:11435/v1`，实际以界面为准。DeepSeek Harness 选择「自定义模型 API」，Provider ID 填 `model-room`，显示名称填 `Model Room Local`，协议选 `OpenAI Chat Completions`。复制 Base URL、API 密钥及 Model ID。重启共享后需换用新密钥。

兼容的模型和模板支持普通与流式文本、工具调用及结果回传。Model Room 只转发完整调用，审批和执行由 Harness 等客户端负责。本接口不开放群聊记录，不支持图片或浏览器跨域访问。若上下文不足，先减少工具或新建会话，也可按内存情况停止模型、增大上下文后重新启动。下方是 Python 3 测试示例。

`GET /v1/models` · `POST /v1/chat/completions` · `Authorization: Bearer <API_KEY>`

```python
import getpass, json, re, urllib.request

base = input("Base URL: ").strip().rstrip("/")
if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/v1", base):
    raise ValueError("Copy the local Base URL from Model Room")
model = input("Model ID: ").strip()
key = getpass.getpass("API key: ").strip()
body = {"model": model, "messages": [{"role": "user", "content": "Hello!"}]}
req = urllib.request.Request(base + "/chat/completions", json.dumps(body).encode(),
    {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open(req, timeout=900) as reply:
    print(json.load(reply)["choices"][0]["message"]["content"])
```

**1.9.0-dev.3** · 本机 GGUF 默认请求直接回答，后台流式接收，完成后显示正文。CPU 较慢时，先在「发送给」里单选一个模型。生成超过五分钟也能继续，连续十分钟没有收到数据才会触发读取超时。

在设置的「本机 GGUF 模型」中点击「导入 GGUF」，选中文件就会保存，无需登录。点击「启动模型」，运行后点「加入本群」。重复导入同一路径会选中原配置。

> v2.0 本地开发版可提议检索 GitHub 技能仓库并安装经审核的声明式 SKILL.md。来源由模型提供，未经验证；检索、读取和安装均需核准。电脑控件目前仅支持部分 Windows 程序，Linux/macOS 图形控制尚未实现。

> Linux 源码预览：[Linux 内测构建与终端指南](LINUX-BETA.zh-Hans.md)。

Model Room 是一个让人和多个 AI 模型共同讨论、规划并处理本地任务的桌面软件。v2.0.0-beta.6 为 **Windows x64 预发布版**，EXE 已内置 Python；API 账号、本地模型和可选 llama.cpp 引擎需自行配置。

## 开始使用

1. 从 [Releases](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases) 下载 Windows EXE，打开「设置 → 连接」添加 API 或支持的本机 CLI。
2. 添加群成员、选择项目目录，打开「个人任务 → 打开工作台」，选择讨论成员、总结模型和执行模型。
3. 「计划」模式只检查经核准的只读资料；「执行」模式逐项提出文件、命令、联网或桌面操作，由本机用户核准或拒绝。
4. 在 Skills 中选择规划、审查、Word、PPT 等技能；用＋添加支持的资料和图片。原有群聊与持续讨论保留。

详见[测试指南](TESTING.md)、[本机互通接口](PRIVATE_API.md)和[性格设置](PERSONALITIES.zh-Hans.md)。

## 能力和限制

- 多个模型可协商、互评，并由指定模型总结和执行。API/CLI 需各自账号，可能产生费用；GGUF 需自行准备引擎、模型及足够内存。
- 工作台支持项目文件、Word DOCX、PPTX、HTTPS 资料、命令及部分 Windows 控件。电脑操作默认关闭，仅可操作用户选定窗口的**标准 Button/Edit 控件**，不是通用浏览器或全桌面自动化。
- 工作台的操作经本机核准；获准命令拥有当前用户权限，可能访问项目以外，**不是系统沙箱**。外部 CLI 遵循自己的权限机制。普通聊天中另有「允许 Codex 改文件」旧开关：开启后该请求授权 Codex 修改工作区，不会对每个修改逐次询问；如需工作台逐项审核，请保持关闭。
- Skills 为声明式指令，不执行任意插件脚本。自定义 CLI 和 DSH 可用于群聊，本版不作为工作台受控执行器。WorkBuddy、豆包桌面检测不等于直接接入对话。
- 支持文字、DOCX、PPTX 资料；暂不提取 PDF。图片需视觉 API 模型。本机私有接口默认关闭、仅接收草稿，不可远程执行或核准。

## 平台与数据

**v2.0 仅验证并打包 Windows x64**。Linux/macOS 源码和构建脚本保留，本版尚未构建验证；已有 v1.1 安装包属于旧版。

预发布版数据位于 `%LOCALAPPDATA%\ModelRoom-Beta`，与正式版数据分开。请勿公开 API 密钥、聊天记录、截图和整个数据目录。项目使用 MIT 许可证。

[English](README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

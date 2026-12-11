# Model Room · 多模型 Agent 工作空间

Model Room 是一个让人和多个 AI 模型共同讨论、规划并处理本地任务的桌面软件。v1.8.0-beta.1 为 **Windows x64 预发布版**，EXE 已内置 Python；API 账号、本地模型和可选 llama.cpp 引擎需自行配置。

## 开始使用

1. 从 [Releases](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases) 下载 Windows EXE，打开「设置 → 连接」添加 API 或支持的本机 CLI。
2. 添加群成员、选择项目目录，打开「Agent 工作台」，选择讨论成员、总结模型和执行模型。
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

**v1.8 仅验证并打包 Windows x64**。Linux/macOS 源码和构建脚本保留，本版尚未构建验证；已有 v1.1 安装包属于旧版。

预发布版数据位于 `%LOCALAPPDATA%\ModelRoom-Beta`，与正式版数据分开。请勿公开 API 密钥、聊天记录、截图和整个数据目录。项目使用 MIT 许可证。

[English](README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

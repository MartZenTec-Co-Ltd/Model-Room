# Linux 内测构建指南

## v2.0.0-beta.6 · 本地 GGUF 计算模式

停止模型，在 **本地 API → 检测显卡** 选择自动、CPU、GPU 或手动分层，再启动。自动优先独显，无可用设备时选 CPU。GPU 可指定设备，手动可设层数。看「实际运行」核对卸载层数，问号表示引擎没有给出确认。Windows 可选 CPU 或 Vulkan 引擎，Linux 请提供匹配驱动和后端的 llama-server。AMD 可尝试 Vulkan 或 HIP/ROCm，NVIDIA 可尝试 CUDA 或 Vulkan。切换显卡不会扩大上下文，遇到请求过长仍要调整上下文或减少工具。

~~~sh
modelroom-terminal --list-devices
modelroom-terminal --workspace . --gguf ./model.gguf --compute auto
modelroom-terminal --workspace . --gguf ./model.gguf --compute cpu
modelroom-terminal --workspace . --gguf ./model.gguf --compute gpu --device Vulkan0
modelroom-terminal --workspace . --gguf ./model.gguf --compute manual --device Vulkan0 --gpu-layers 8
~~~

`Vulkan0` → `--list-devices`  ·  `--engine /path/to/llama-server`  ·  [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md)


这是尚未在 Linux 实机验证的 v2.0 源码预览，不含现成的 AppImage 或 DEB。需要 x86_64 Linux、图形桌面，以及构建时的网络连接。Linux 图形桌面应使用 X11 或 XWayland；纯终端模式不需要显示器。

在 Debian / Kali 上，安装 `python3`、`python3-venv`、`python3-pip`、`python3-tk`、`dpkg-dev`、`squashfs-tools`。在源码目录运行：

```sh
bash build-linux-beta.sh
```

脚本创建独立虚拟环境、安装构建依赖、运行离线检查，然后在 `release/` 生成 AppImage 和 DEB。构建工具下载后会核对固定 SHA-256；如果上游更换文件，不会继续执行。安装 DEB：`sudo apt install ./release/model-room-beta_2.0.0~beta.6_amd64.deb`。运行 AppImage 前执行 `chmod +x release/*.AppImage`；部分系统缺少 FUSE 时可用 `APPIMAGE_EXTRACT_AND_RUN=1 ./release/ModelRoom-v2.0.0-beta.6-Linux-x86_64.AppImage`。

## 终端交互

先在图形版“设置 → 连接”配置模型及密钥。随后使用 `modelroom-terminal --list` 列出受支持连接，运行 `modelroom-terminal --workspace /你的/项目目录`。AppImage 使用 `./ModelRoom-v2.0.0-beta.6-Linux-x86_64.AppImage --terminal --workspace /你的/项目目录`。输入任务后回车，输入 `/quit` 退出；详细选项见 `--terminal --help`。可用 `--members 名称1,名称2 --summary 名称1 --executor 名称2` 选择讨论、总结和执行模型。

终端版的每项工具操作都需在交互式终端明确输入 `YES` 批准；默认不启用命令和联网取资料，可分别使用 `--allow-command` 与 `--allow-network` 开启提案，仍需逐次批准。`--plan` 强制只读。命令具有当前账号权限，不是系统沙箱。终端支持已配置的 API、Codex、Claude Code 和 CodeBuddy；DSH、自定义 CLI暂未接入终端工作台。不同任务之间不自动保留终端对话上下文。

本版没有 Linux 窗口控件自动化：图形界面中相关开关禁用。文件、Word/PPT 和命令功能不等于可以操作任意图形应用。模型账号、密钥和本地模型需自行配置；数据默认位于 `~/.local/share/modelroom-beta`（可由 `XDG_DATA_HOME` 更改）。

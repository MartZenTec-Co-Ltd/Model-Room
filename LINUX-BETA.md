# Linux beta build

## v2.0.0-beta.6 · Local GGUF compute

Stop the model, open **Local API → Detect GPUs**, choose Auto, CPU, GPU or Manual layers and restart. Auto prefers discrete GPUs and falls back to CPU when no device is available. GPU mode lets you pin a device. A question mark means offloading is unconfirmed. Windows offers CPU and Vulkan downloads. Supply a compatible llama-server and drivers on Linux. Try Vulkan or HIP/ROCm for AMD and CUDA or Vulkan for NVIDIA. Long requests still need more context or fewer tools.

~~~sh
modelroom-terminal --list-devices
modelroom-terminal --workspace . --gguf ./model.gguf --compute auto
modelroom-terminal --workspace . --gguf ./model.gguf --compute cpu
modelroom-terminal --workspace . --gguf ./model.gguf --compute gpu --device Vulkan0
modelroom-terminal --workspace . --gguf ./model.gguf --compute manual --device Vulkan0 --gpu-layers 8
~~~

`Vulkan0` → `--list-devices`  ·  `--engine /path/to/llama-server`  ·  [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md)


This source preview has not been verified on Linux and does not contain prebuilt packages. It targets x86_64 Linux with a graphical desktop (X11 or XWayland); terminal mode does not require a display. A build requires network access.

On Debian/Kali, install `python3`, `python3-venv`, `python3-pip`, `python3-tk`, `dpkg-dev` and `squashfs-tools`, then run `bash build-linux-beta.sh` from this source directory. It creates a virtual environment, installs build dependencies, runs offline checks and creates an AppImage and a DEB in `release/`. Downloaded build tools must match their pinned SHA-256 hashes. Install the DEB with `sudo apt install ./release/model-room-beta_2.0.0~beta.6_amd64.deb`. Make the AppImage executable with `chmod +x release/*.AppImage`; where FUSE is unavailable, prefix it with `APPIMAGE_EXTRACT_AND_RUN=1`.

Configure models and credentials in the graphical Settings first. Run `modelroom-terminal --list` and then `modelroom-terminal --workspace /path/to/project`; enter a task or `/quit`. With the AppImage, pass `--terminal --workspace /path/to/project`. Use `--terminal --help` for options, including `--members`, `--summary` and `--executor`. Each tool proposal requires typing `YES` in an interactive terminal. Commands and HTTPS fetch proposals require `--allow-command` and `--allow-network`, respectively, and still require individual approval. `--plan` is read-only. Commands run with your user privileges and are not sandboxed.

Terminal tasks support configured APIs, Codex, Claude Code and CodeBuddy. DSH and custom CLI agents are not yet supported by the terminal workbench; terminal tasks do not automatically carry conversation context across separate tasks. Linux window-control automation is unavailable and the corresponding graphical controls are disabled. Data is stored under `~/.local/share/modelroom-beta` unless `XDG_DATA_HOME` is set. See [简体中文](LINUX-BETA.zh-Hans.md) · [繁體中文](LINUX-BETA.zh-Hant.md) · [日本語](LINUX-BETA.ja.md) · [한국어](LINUX-BETA.ko.md).

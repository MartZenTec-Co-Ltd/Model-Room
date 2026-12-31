# Linux 內測建置

## v2.0.0-beta.6 · 本機 GGUF 運算模式

停止模型，從本機 API 偵測顯示卡，選自動、CPU、GPU 或手動分層並重新啟動。自動優先使用獨立顯示卡，無可用裝置則使用 CPU。問號表示引擎未確認卸載層數。Windows 可選 CPU 或 Vulkan 引擎，Linux 需提供相容的 llama-server 與驅動。AMD 可選 Vulkan 或 HIP/ROCm，NVIDIA 可選 CUDA 或 Vulkan。過長的請求仍須調整上下文或減少工具。

~~~sh
modelroom-terminal --list-devices
modelroom-terminal --workspace . --gguf ./model.gguf --compute auto
modelroom-terminal --workspace . --gguf ./model.gguf --compute cpu
modelroom-terminal --workspace . --gguf ./model.gguf --compute gpu --device Vulkan0
modelroom-terminal --workspace . --gguf ./model.gguf --compute manual --device Vulkan0 --gpu-layers 8
~~~

`Vulkan0` → `--list-devices`  ·  `--engine /path/to/llama-server`  ·  [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md)


這是尚未在 Linux 驗證的 x86_64 原始碼預覽，沒有預先建好的套件。Debian / Kali 安裝 `python3`、`python3-venv`、`python3-pip`、`python3-tk`、`dpkg-dev`、`squashfs-tools` 後，在原始碼目錄執行 `bash build-linux-beta.sh`；AppImage 和 DEB 會輸出至 `release/`。建置需要網路，下載工具會核對固定 SHA-256。DEB 可用 `sudo apt install ./release/model-room-beta_2.0.0~beta.6_amd64.deb` 安裝；AppImage 先以 `chmod +x` 設為可執行，無 FUSE 時可設定 `APPIMAGE_EXTRACT_AND_RUN=1`。

先在圖形版設定模型，再以 `modelroom-terminal --list` 檢視連線，執行 `modelroom-terminal --workspace /專案目錄` 輸入任務；`/quit` 離開。AppImage 加上 `--terminal`；其他選項見 `--terminal --help`。工具操作均須逐項輸入 `YES` 核准；命令與網路提案須明確啟用，命令具有目前使用者權限，並非沙箱。`--plan` 為唯讀。不同任務不會自動繼承終端對話。DSH、自訂 CLI尚未接入終端工作台；Linux 視窗控件自動化尚未實作。詳細步驟見 [English](LINUX-BETA.md) 或 [简体中文](LINUX-BETA.zh-Hans.md)。

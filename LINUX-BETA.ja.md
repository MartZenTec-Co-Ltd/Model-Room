# Linux ベータ版のビルド

## v2.0.0-beta.6 · ローカル GGUF の計算モード

モデル停止後にローカル API から GPU を検出し、自動、CPU、GPU、手動レイヤーを選択して再起動します。自動は単体 GPU を優先し、利用できない場合は CPU を使います。疑問符はオフロード未確認です。Windows は CPU と Vulkan 版を取得できます。Linux は対応する llama-server とドライバーを用意します。AMD は Vulkan または HIP/ROCm、NVIDIA は CUDA または Vulkan を試してください。長い入力にはコンテキストの調整が必要です。

~~~sh
modelroom-terminal --list-devices
modelroom-terminal --workspace . --gguf ./model.gguf --compute auto
modelroom-terminal --workspace . --gguf ./model.gguf --compute cpu
modelroom-terminal --workspace . --gguf ./model.gguf --compute gpu --device Vulkan0
modelroom-terminal --workspace . --gguf ./model.gguf --compute manual --device Vulkan0 --gpu-layers 8
~~~

`Vulkan0` → `--list-devices`  ·  `--engine /path/to/llama-server`  ·  [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md)


これは Linux 上で未検証の x86_64 ソースプレビューで、ビルド済みパッケージは含まれません。Debian / Kali で `python3`、`python3-venv`、`python3-pip`、`python3-tk`、`dpkg-dev`、`squashfs-tools` を用意し、ソースディレクトリで `bash build-linux-beta.sh` を実行します。AppImage と DEB は `release/` に生成されます。ダウンロードしたビルドツールの SHA-256 を照合します。DEB は `sudo apt install ./release/model-room-beta_2.0.0~beta.6_amd64.deb` でインストールできます。AppImage には実行権限が必要です。FUSE がない場合は `APPIMAGE_EXTRACT_AND_RUN=1` を設定します。

GUI の設定でモデルを登録し、`modelroom-terminal --list` で接続を確認後、`modelroom-terminal --workspace /path/to/project` でタスクを入力します。終了は `/quit`。AppImage では `--terminal` を指定し、オプションは `--terminal --help` を参照してください。各ツール操作には `YES` による個別承認が必要です。コマンドとネットワーク取得の提案は明示的に有効化します。コマンドはユーザー権限で実行され、サンドボックスではありません。`--plan` は読み取り専用です。タスク間で会話文脈は自動継承されません。DSH、カスタム CLI と Linux のウィンドウ操作は端末ワークベンチでは未対応です。詳細は [English](LINUX-BETA.md) を参照してください。

# Linux 베타 빌드

## v2.0.0-beta.6 · 로컬 GGUF 연산 모드

모델을 중지하고 로컬 API에서 GPU 검색 후 자동, CPU, GPU 또는 레이어 지정을 선택해 재시작하세요. 자동 모드는 외장 GPU를 우선하고 장치가 없으면 CPU를 사용합니다. 물음표는 오프로딩을 확인하지 못했다는 뜻입니다. Windows에서는 CPU와 Vulkan을 다운로드할 수 있습니다. Linux에서는 호환되는 llama-server와 드라이버가 필요합니다. AMD는 Vulkan 또는 HIP/ROCm, NVIDIA는 CUDA 또는 Vulkan을 사용해 보세요. 긴 요청은 컨텍스트 조정이 필요합니다.

~~~sh
modelroom-terminal --list-devices
modelroom-terminal --workspace . --gguf ./model.gguf --compute auto
modelroom-terminal --workspace . --gguf ./model.gguf --compute cpu
modelroom-terminal --workspace . --gguf ./model.gguf --compute gpu --device Vulkan0
modelroom-terminal --workspace . --gguf ./model.gguf --compute manual --device Vulkan0 --gpu-layers 8
~~~

`Vulkan0` → `--list-devices`  ·  `--engine /path/to/llama-server`  ·  [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md)


이 소스는 Linux에서 아직 검증하지 않은 x86_64 미리보기이며 미리 빌드된 패키지를 포함하지 않습니다. Debian / Kali에서 `python3`, `python3-venv`, `python3-pip`, `python3-tk`, `dpkg-dev`, `squashfs-tools`를 설치하고 소스 폴더에서 `bash build-linux-beta.sh`를 실행하세요. AppImage와 DEB는 `release/`에 생성됩니다. 다운로드한 빌드 도구는 고정 SHA-256으로 확인합니다. DEB는 `sudo apt install ./release/model-room-beta_2.0.0~beta.6_amd64.deb`로 설치합니다. AppImage에 실행 권한을 부여하고 FUSE가 없으면 `APPIMAGE_EXTRACT_AND_RUN=1`을 설정하세요.

GUI 설정에서 모델을 구성한 뒤 `modelroom-terminal --list`로 연결을 확인하고 `modelroom-terminal --workspace /path/to/project`에서 작업을 입력합니다. 종료는 `/quit`입니다. AppImage에는 `--terminal`을 붙이고 옵션은 `--terminal --help`를 확인하세요. 각 도구 요청은 대화형 터미널에서 `YES`로 개별 승인해야 합니다. 명령과 네트워크 요청은 별도 활성화가 필요하며 명령은 현재 사용자 권한으로 실행됩니다. 샌드박스가 아닙니다. `--plan`은 읽기 전용입니다. 별도 작업 간 대화 문맥은 자동 유지되지 않습니다. DSH, 사용자 지정 CLI 및 Linux 창 제어는 터미널 작업 공간에서 아직 지원하지 않습니다. 자세한 설명은 [English](LINUX-BETA.md)를 참고하세요.

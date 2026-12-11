# Model Room · 다중 모델 Agent 작업 공간

사람과 여러 AI가 토론·계획하고 로컬 작업을 수행하는 실험적 데스크톱 앱입니다. v1.8.0-beta.1은 **Windows x64 사전 공개 버전**이며 EXE에 Python이 포함됩니다. 모델 API 계정, GGUF와 llama.cpp는 별도 설정이 필요합니다.

[Releases](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases)에서 EXE를 받고 설정에서 연결·그룹 구성원·프로젝트를 지정하세요. Agent에서 토론 참여자, 요약 모델, 실행 모델을 선택합니다. 계획 모드는 승인된 읽기만, 실행 모드는 도구별 로컬 승인을 사용합니다. 기존 그룹 대화, Skills, Word/PPT, 첨부 기능도 제공합니다.

데스크톱 조작은 기본 꺼짐이며 선택한 Windows 창의 표준 Button/Edit만 지원합니다. 범용 브라우저 자동화는 아닙니다. 승인된 명령은 사용자 권한으로 실행되며 OS 샌드박스가 아닙니다. 외부 CLI는 자체 권한 체계를 사용합니다. 일반 대화의 ‘Codex 파일 수정 허용’은 해당 요청의 작업 공간 쓰기를 허용하며 매 수정마다 묻지 않습니다. 개별 승인이 필요하면 끄고 Agent 작업대를 사용하세요. DSH/사용자 CLI는 이번 버전에서 대화용이며 WorkBuddy/豆包 데스크톱 감지는 직접 연결을 뜻하지 않습니다.

Skills는 선언형 지침이며 임의 플러그인 코드를 실행하지 않습니다. PDF 추출은 미지원, 이미지는 호환 비전 API가 필요합니다. 로컬 API는 기본 꺼짐이며 초안만 받습니다. [테스트](TESTING.md) · [로컬 API](PRIVATE_API.md) · [성격](PERSONALITIES.ko.md).

이번 버전은 Windows x64만 검증·배포합니다. Linux/macOS 소스와 빌드 스크립트는 제공하지만 v1.8 패키지는 검증하지 않았습니다. 데이터는 `%LOCALAPPDATA%\ModelRoom-Beta`에 저장되며 키와 개인 자료를 공개하지 마세요. MIT.

[English](README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

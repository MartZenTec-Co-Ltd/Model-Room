# Model Room · 多模型 Agent 工作空間

讓人與多個 AI 共同討論、規劃並處理本機任務。v1.8.0-beta.1 是 **Windows x64 預發布版**，EXE 內含 Python；模型帳號、GGUF 和可選 llama.cpp 須自行設定。

下載 [Windows EXE](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases)，在設定中加入連線、加入群成員並選擇專案目錄。進入 Agent 工作台，指定討論成員、總結模型和執行模型；計畫模式檢查核准的唯讀資料，執行模式逐項向本機使用者提出工具操作。群聊、Skills、Word/PPT 與附件保留。

桌面工具預設關閉，僅支援所選 Windows 視窗的標準按鈕和文字框，並非通用電腦自動化。核准的命令以使用者權限執行，工作台不是作業系統沙箱。外部 CLI 使用自己的權限機制。普通群聊的「允許 Codex 改檔案」會授權該次工作區寫入，並非每次修改均詢問；需要逐項核准請保持關閉並使用工作台。DSH/自訂 CLI 在本版屬群聊連線；WorkBuddy/豆包桌面偵測不等於直接對話。

Skills 是宣告式指令，不執行任意插件程式。PDF 文字提取尚未支援；圖片需相容視覺 API。私有介面預設關閉且僅接收草稿。[測試指南](TESTING.md) · [私有介面](PRIVATE_API.md) · [性格設定](PERSONALITIES.zh-Hant.md)。

本版僅 Windows x64 已打包測試；Linux/macOS 提供原始碼和建置腳本，尚無 v1.8 成品。資料位於 `%LOCALAPPDATA%\ModelRoom-Beta`，請勿公開金鑰與私人資料。MIT 授權。

[English](README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

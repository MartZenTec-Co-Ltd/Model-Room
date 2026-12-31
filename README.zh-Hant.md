# Model Room · 多模型 Agent 工作空間

**[下載 Windows x64 獨立版](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases/download/v2.0.0-beta.6/ModelRoom-v2.0.0-beta.6-Windows-x64.exe)** · [v2.0.0-beta.6](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases/tag/v2.0.0-beta.6)

## 一個聊天，五種模式

選擇 **聊天**，直接輸入問題。程式會在本機記住上次在聊天中傳送訊息給哪個模型，重新開啟後仍會選取它。初次使用或找不到原模型時，優先選取目前連線的模型，其次是清單中的第一個模型。選 **僅群內發言** 可與真人聊天，不會呼叫 AI 或清除上次使用的模型。透過區域網路邀請朋友後，分享期間的新訊息和模型回覆對訪客可見。

按 **Ctrl + N** 新增聊天，預設選取 **自動**。輸入「請依附件整理季度報告，建立 Word 文件」，按 **Ctrl + Enter** 或傳送箭頭即可開始。目前聊天的第一位可用成員判斷需求。一般問題直接回答，任務交給單一 Agent，或由 2–3 位成員平行分工後彙整。只有一位成員可用時由它獨立完成。

**傳送後**，參與成員可能收到要求和附件，模型呼叫可能產生費用。負責判斷的成員可參考此聊天中相同連線最近四次自動問答。**最終核准** 前可檢查分工、內容、檔名和儲存位置。按 **退回修改** 可重新編輯要求。核准後最多在所選目錄新增八個項目，包括文字、程式碼、Word、PPT 和資料夾。覆寫檔案、命令與桌面操作請用 **個人任務** 逐次核准。

要指定角色請選 **團隊協作**。選 **模型討論 → 全體成員 → 自由討論** 可讓模型互相交流，隨時暫停、發言或結束。

**我的聊天** 依最近使用順序排列。首次傳送有效訊息或啟動任務後，軟體會在本機從首句擷取標題。按放大鏡搜尋標題，按 **F2** 重新命名。手動名稱會保留。自動標題只在本機顯示，區域網路訪客看到的是 Model Room。草稿僅在本次執行期間保留，重新開啟後仍可查看聊天和已儲存的任務紀錄。

## 從新增聊天開始

1. 在 **新增聊天** 選個人任務、團隊協作或模型討論。點選範本後可以修改文字，按 **＋** 加入資料。用 **Ctrl + Enter** 或向上箭頭前往下一頁，確認後再執行或傳送。
2. 個人任務可先選唯讀計畫。在 Agent 工作台的 **工具與成員** 設定模型和工具。在協作編排的 **執行選項** 調整並行數、呼叫和重做上限。群聊的連網及歷史分享開關在 **對話選項**。
3. **桌面輸入（Windows）** 適用於沒有 API 的應用程式。先開啟目標對話並清空輸入框。在首頁選桌面輸入，指定視窗和輸入框。建議先用 **僅填入**。只會輸入預覽文字，多行合併為一行，附件不會上傳。確認傳送鍵是 Enter 或 Ctrl + Enter，再選 **填入並傳送**。請到目標視窗確認是否送達。勿輸入密碼或金鑰。
4. 團隊可選桌面輸入作為執行方式。第三方程式使用自身權限和額度。複製回覆後回到核准頁，按 **貼上回覆**，檢查後才交給團隊。無法偵測輸入框時請用人工交接。
5. 在 Skills 的 **技能下載資料夾** 選擇可寫入的本機資料夾。新技能儲存在該處。原有檔案不會搬移，切回原資料夾即可使用。

## v2.0.0-beta.6 · 協作編排預覽版

1. 從首頁開啟 **團隊協作 → 組建團隊 → 離線示範** 並核准分工。A、B 並行，C 彙整。退回 A 後只重做 A 和 C。示範使用固定內容，不呼叫模型或存取專案。
2. 在設定中新增連線、在本機 API 啟動 GGUF，或在 **成員與連接** 偵測命令列工具。找到程式不表示已登入。主管與審核者須支援 JSON。
3. 輸入目標與驗收標準，選擇情境、主管、審核者和 1–8 個職務。測試的「等待」填 `1,2` 代表等前兩項完成。自動派工僅在相同模式的已選成員間調整。關閉後按表執行。可儲存分工，核准不會沿用。
4. **直接回答** 提供文字。**原生 Agent** 可選技能並提議在專案內讀寫或製作 Word、PPT，核准後立即執行。**外部工作區** 讓 Codex、Claude Code 或 DeepSeek Harness 在空白暫存目錄使用內建工具。僅有桌面程式時，WorkBuddy 和豆包使用 **人工交接**，複製任務後貼回結果。MCP 見 [PRIVATE_API.md](PRIVATE_API.md)。
5. 執行看板提供相依圖與報告匯出。並行 1–4，同名成員依序執行。審核可退回指定職務與後續相依工作，最多 5 輪。呼叫上限不含外部程式內部呼叫，無法限制費用。停止不會撤銷已完成的修改。

**權限** 目標與相關成果可能傳送給所選服務。長內容可能截短，請自行驗證。外部程式按任務授權，不逐步核准。暫存目錄不提供系統隔離。只收集常用 UTF-8 檔案，最多 20 份、共 500 KB。核准分享後可送審，驗收後逐檔確認寫入專案。暫存目錄會刪除。分享記錄前請檢查機密資料。

### 本機 GGUF 運算模式

停止模型，從本機 API 偵測顯示卡，選自動、CPU、GPU 或手動分層並重新啟動。自動優先使用獨立顯示卡，無可用裝置則使用 CPU。問號表示引擎未確認卸載層數。Windows 可選 CPU 或 Vulkan 引擎，Linux 需提供相容的 llama-server 與驅動。AMD 可選 Vulkan 或 HIP/ROCm，NVIDIA 可選 CUDA 或 Vulkan。過長的請求仍須調整上下文或減少工具。

[Linux · CLI / AppImage / DEB](LINUX-BETA.zh-Hant.md) · [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md)

## 本機 GGUF API · Windows 預覽版

1. 按一下主視窗右上角的**本機 API**，匯入或選取 GGUF，啟動後開啟**共用所選模型**。右上角會顯示共用模型數量，再按一次即可返回原頁面。進階選項仍在「模型設定」。
2. 其他本機軟體選擇相容 OpenAI 的 Chat Completions，分別複製 **Base URL、Model ID、API 金鑰**。需要完整網址時請用「複製完整連結」，避免重複附加路徑。
3. 可逐一共用多個模型。同一金鑰可呼叫全部共用模型。重設金鑰即可撤銷舊金鑰。停止最後一個共用模型或退出程式後，請於下次啟用時重新複製金鑰。

在「本機 API」停止模型後可調整**上下文 tokens**，自動儲存後重新啟動並共用。執行時優先顯示引擎回報的容量。輸入 15,752 加上 512 個回覆 token，在 16,384 下只剩 120 個。若模型與記憶體允許，可選 32,768，為工具結果預留空間。超限時回傳 HTTP 400 與 `context_length_exceeded`，不會自行刪減指令或工具。

僅限本機，預設為 `http://127.0.0.1:11435/v1`，實際以畫面為準。DeepSeek Harness 的 Provider ID 填 `model-room`，顯示名稱填 `Model Room Local`，協定選 `OpenAI Chat Completions`。複製 Base URL、API 金鑰及 Model ID。重新啟用共用後請更新金鑰。

相容的模型與範本支援一般與串流文字、工具呼叫和結果回傳。核准與執行由用戶端負責。本介面不開放群聊記錄，不支援圖片或瀏覽器跨來源存取。若上下文不足，請減少工具、另開會話或依記憶體容量調高上下文後重新啟動模型。以下為 Python 3 測試範例。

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

**1.9.0-dev.3** · 本機 GGUF 預設請求直接回答，在背景串流接收，完成後顯示正文。CPU 較慢時，請先單選一個模型。生成超過五分鐘仍可繼續，連續十分鐘沒有收到資料才會觸發讀取逾時。

在本機模型設定中選擇匯入 GGUF，選檔後立刻儲存，無需登入。啟動模型後加入群聊。重複匯入同一路徑會選取原設定。

> v2.0 本機開發版可提議搜尋 GitHub 技能倉庫並安裝經審核的宣告式 SKILL.md。來源由模型提供、尚未驗證；搜尋、讀取及安裝均需核准。目前僅支援部分 Windows 控件，Linux/macOS 圖形控制尚未實作。

> Linux 原始碼預覽：[Linux 內測建置與終端指南](LINUX-BETA.zh-Hant.md)。

讓人與多個 AI 共同討論、規劃並處理本機任務。v2.0.0-beta.6 是 **Windows x64 預發布版**，EXE 內含 Python；模型帳號、GGUF 和可選 llama.cpp 須自行設定。

下載 [Windows EXE](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases)，在設定中加入連線、加入群成員並選擇專案目錄。進入 Agent 工作台，指定討論成員、總結模型和執行模型；計畫模式檢查核准的唯讀資料，執行模式逐項向本機使用者提出工具操作。群聊、Skills、Word/PPT 與附件保留。

桌面工具預設關閉，僅支援所選 Windows 視窗的標準按鈕和文字框，並非通用電腦自動化。核准的命令以使用者權限執行，工作台不是作業系統沙箱。外部 CLI 使用自己的權限機制。普通群聊的「允許 Codex 改檔案」會授權該次工作區寫入，並非每次修改均詢問；需要逐項核准請保持關閉並使用工作台。DSH/自訂 CLI 在本版屬群聊連線；WorkBuddy/豆包桌面偵測不等於直接對話。

Skills 是宣告式指令，不執行任意插件程式。PDF 文字提取尚未支援；圖片需相容視覺 API。私有介面預設關閉且僅接收草稿。[測試指南](TESTING.md) · [私有介面](PRIVATE_API.md) · [性格設定](PERSONALITIES.zh-Hant.md)。

本版僅 Windows x64 已打包測試；Linux/macOS 提供原始碼和建置腳本，尚無 v2.0 成品。資料位於 `%LOCALAPPDATA%\ModelRoom-Beta`，請勿公開金鑰與私人資料。MIT 授權。

[English](README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

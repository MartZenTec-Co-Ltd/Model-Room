# Model Room · Multi-Agent Workspace

**[Download for Windows x64](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases/download/v2.0.0-beta.6/ModelRoom-v2.0.0-beta.6-Windows-x64.exe)** · [v2.0.0-beta.6](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases/tag/v2.0.0-beta.6)

## One chat, five modes

Open **Chat** and type a question. Chat remembers the last model you messaged on this device, even after a restart. On first use or if that model is missing, it prefers the active connection, then the first listed model. Change the recipient below the input field. The people-only option makes no AI calls and preserves the previous model. Invite friends over the LAN. While sharing, guests can see new messages and model replies.

Press **Ctrl + N** to start in **Auto**. Try “Turn the attached notes into a quarterly report in Word.” Press **Ctrl + Enter** or the send arrow to start. The first eligible member of this chat decides whether to answer directly, assign one Agent or split work between two or three members in parallel and combine their results. A single available member can work alone.

Sending may share your request and attachments with participants and incur model fees. The coordinator can use the last four Auto exchanges for this chat and connection. Review the assignments, contents, filenames and destination, then choose **Approve** once or **Revise** to edit the request. Auto can create up to eight new items in the selected folder after approval, including text, source code, Word files, slide decks and folders. Use **Task** for individual approvals on overwrites, commands and desktop actions.

Use **Team** to assign roles yourself. Choose **Discussion → Everyone → Discuss** to let models talk to one another. Pause, join in or stop at any time.

**My chats** lists recent sessions first. Sending the first meaningful message or starting a task creates a short local title from the opening request. Search by title with the magnifier. Press **F2** to rename. Manual names are preserved. LAN guests see Model Room in place of generated titles. Drafts last until you quit. Saved conversations and task logs remain available after restart.

## Start a task

1. In **New chat**, choose Task, Team or Discussion. Edit a template or enter your own request. Use **+** for references. **Ctrl + Enter** or the up arrow opens a draft for review. Start or send from the next screen.
2. Choose read-only planning to start. **Task → Tools & team** contains tools and model assignments. **Team → Run settings** controls parallelism, calls and revisions. **Chat options** contains search and history sharing.
3. **Desktop input (Windows)** can pass a prompt to apps without an API. Open the intended conversation and clear the editor. Select the window and editor in Desktop input. Try **Fill only** first. Only preview text is entered, with lines joined and no attachments. Verify the app’s shortcut (Enter or Ctrl + Enter) before using **Fill and send**. Check delivery in the app. Never enter credentials.
4. For team tasks choose Desktop input as the execution mode. External apps use their own permissions and quotas. Copy the result into the local approval page with **Paste reply** and review it before sharing. Use manual handoff if the editor cannot be identified.
5. Choose a writable local **Skill download folder** in Skills. New installations use this folder. Existing files stay where they are. Switch back to use them again.

## v2.0.0-beta.6 · Agent orchestration preview

1. Open **Team → Set up team → Offline demo** and approve the sample plan. A and B run in parallel. C combines their work. When the reviewer returns A, only A and C repeat. The demo uses fixed responses, with no model or project access.
2. Configure connections in Settings, start GGUF models in Local API, or rescan local programs under **Integrations**. Detection does not verify authentication. Use a lead and reviewer that can return JSON.
3. Enter a goal, acceptance criteria, preset and 1–8 roles. Enter `1,2` under Wait to start integration after both roles finish. Auto-assignment redistributes tasks only among selected workers in the same mode. Turn it off to fix assignments. Save team retains assignments without approvals.
4. **Direct reply** produces text. **Native Agent** selects skills and proposes file operations or Word and PowerPoint documents. Each approved action runs immediately in your project. **External workspace** uses Codex, Claude Code or DeepSeek Harness tools in an empty temporary folder. For desktop-only WorkBuddy and Doubao, **Manual handoff** lets you copy a task and paste the result. See [PRIVATE_API.md](PRIVATE_API.md) for MCP.
5. The progress tab has a dependency map and report export. Up to four workers run concurrently. Identical worker names are serialized. A reviewer can send roles and their dependents back for up to five revisions. The dispatch limit does not cap billing or internal agent calls. Stopping cannot undo completed changes or charges.

**Access** Selected services can receive the goal, dependencies and review material. Long evidence may be shortened. Verify the review yourself. External tools receive per-task authorization without per-step prompts. A temporary folder provides no OS isolation. Only common UTF-8 sources and documents are collected, up to 20 files and 500 KB in total. Approve sharing before review and each project write after acceptance. Temporary folders are deleted. Check logs for private data before sharing.

### Local GGUF compute

Stop the model, open **Local API → Detect GPUs**, choose Auto, CPU, GPU or Manual layers and restart. Auto prefers discrete GPUs and falls back to CPU when no device is available. GPU mode lets you pin a device. A question mark means offloading is unconfirmed. Windows offers CPU and Vulkan downloads. Supply a compatible llama-server and drivers on Linux. Try Vulkan or HIP/ROCm for AMD and CUDA or Vulkan for NVIDIA. Long requests still need more context or fewer tools.

[Linux · CLI / AppImage / DEB](LINUX-BETA.md) · [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md)

## Local GGUF API · Windows beta

1. Click **Local API** in the upper right of the main window. Import or select a GGUF, start it, and turn on **Share selected model**. The button shows how many models are shared. Click it again to return. Model settings still contains the advanced options.
2. In a local desktop client, choose OpenAI-compatible Chat Completions. Copy **Base URL**, **Model ID** and **API key**. If the client wants the complete endpoint, use **Copy full URL** instead of adding the path twice.
3. Share additional models one at a time. One key can call every shared model. Reset the key to revoke old access. Closing the last share or exiting the app expires the key. Copy the new key next time.

For long Harness prompts, stop the model, select **Context tokens** on the Local API page, then restart and share it. The selection is saved per model. The running value reflects engine capacity when available. Leave room for tool results and output. A 15,752-token prompt with 512 output tokens leaves just 120 tokens at 16,384. Try 32,768 if the model and memory permit. The relay reports overflows as HTTP 400 with `context_length_exceeded`. It does not discard instructions or tools to fit.

Loopback only. Use the displayed URL, normally `http://127.0.0.1:11435/v1`. For DeepSeek Harness, set Provider ID to `model-room`, display name to `Model Room Local`, and protocol to `OpenAI Chat Completions`. Enter Base URL, API key and Model ID. Copy the new key after restarting sharing.

Text and function calls work with compatible models and templates in streaming and JSON mode. The relay forwards complete calls and tool results. Only the client handles approval and execution. It cannot access room history through this endpoint. Images and browser cross-origin requests are unsupported. If the prompt exceeds the context, enable fewer tools, start a new conversation, or increase the model context within memory limits. Test with Python 3 below.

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

**1.9.0-dev.3** · Local GGUF chat now requests a direct answer and reads the stream in the background. The chat shows the completed reply. On slower CPUs, try one model first. A generation can take more than five minutes. The read timeout is ten minutes without data.

Choose Import GGUF in local model settings. The file is registered immediately without signing in. Start the model and add it to the group once running. Importing the same path again selects the existing entry.

> The v2.0 local development beta can propose GitHub repository searches and install reviewed declarative SKILL.md content. Source URLs are model-supplied and not verified. Each search, fetch and installation requires approval. Windows standard controls only; Linux/macOS GUI control is not yet implemented.

> Linux source preview: [Linux beta build and terminal guide](LINUX-BETA.md).

Model Room is an experimental desktop workspace for people and multiple AI models to discuss, plan and carry out local tasks. The v2.0.0-beta.6 prerelease provides a **standalone Windows x64 executable**; Python is included. Model/API accounts and optional llama.cpp engines and model weights are configured separately.

## Start here

1. Download the Windows EXE from [Releases](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases), run it and open **Settings → Connections** to add models or a supported local CLI.
2. Add group members, choose a project folder, then open **Agent**. Select discussion participants, a summary model and an execution model.
3. Use **Plan** to explore approved read-only references, or **Build** to propose actions. Review each brokered file, command, network or desktop operation locally before accepting or rejecting it.
4. Use **Skills** for planning, code review, Word, presentations and other workflows. Use `+` to add supported documents/images, open the reference library or import chat history. Group chat and continuous discussion remain available.

See [testing guide](TESTING.md), [private local API](PRIVATE_API.md) and [personality guide](PERSONALITIES.md).

## Capabilities and boundaries

- Several configured models can discuss, review each other, and work under nominated summary/execution roles. Provider API/CLI access and charges depend on your account. Local GGUF models need llama.cpp and enough RAM/VRAM; weights are not included.
- The Agent broker can request project file operations, a Word DOCX or PPTX, an HTTPS reference, an explicit command, and supported Windows controls. Agent desktop tools require a locally chosen window, are disabled by default, and support **standard Windows Button/Edit controls**, not general browser or desktop automation. Screenshots may contain private data.
- Plan mode blocks brokered writes, commands and desktop actions. Build mode asks per brokered operation. Approved commands run with your user privileges and may access outside the project: **the broker is not an OS sandbox**. External CLI agents have their own permissions. The separate legacy “Allow Codex to modify files” chat switch authorizes Codex workspace writes for that request and does not ask for every edit; leave it off to retain per-operation Agent review.
- Skills are declarative instructions, not executable plugin packages. Custom CLI and DSH remain group-chat connections and are not controlled executors in the Agent workbench. WorkBuddy and Doubao desktop detection is not a direct desktop chat integration. See provider-specific setup in [connections](#connections).
- Text, DOCX and PPTX references are supported; PDF extraction is not. Images require a compatible vision API. The private interface is off by default, loopback-only and accepts drafts only; it cannot approve or execute.

## Connections

Use a provider preset or compatible API endpoint and enter your own key; list or manually choose a model. Codex / Claude Code / DSH / CodeBuddy have separate local CLI detection and configuration where supported. Custom one-shot CLI needs its own documented arguments. Desktop app detection alone does not provide a programmable interface. Keep credentials and personal conversations out of bug reports.

## Platforms and data

The **v2.0 prerelease is tested and packaged for Windows x64 only**. Linux/macOS source and native build scripts are provided, but their v2.0 packages have not been built or verified. Previously published v1.1 packages are separate older versions.

This prerelease uses `%LOCALAPPDATA%\ModelRoom-Beta`, separate from stable data. Local logs, project contents, screenshots and chat can be sensitive; do not publish your data directory. See [security notes](BETA_NOTES.md) and [third-party notices](THIRD_PARTY_NOTICES.md). MIT license.


[English](README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

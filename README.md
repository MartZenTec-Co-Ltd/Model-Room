# Model Room · Multi-Agent Workspace

Model Room is an experimental desktop workspace for people and multiple AI models to discuss, plan and carry out local tasks. The v1.8.0-beta.1 prerelease provides a **standalone Windows x64 executable**; Python is included. Model/API accounts and optional llama.cpp engines and model weights are configured separately.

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

The **v1.8 prerelease is tested and packaged for Windows x64 only**. Linux/macOS source and native build scripts are provided, but their v1.8 packages have not been built or verified. Previously published v1.1 packages are separate older versions.

This prerelease uses `%LOCALAPPDATA%\ModelRoom-Beta`, separate from stable data. Local logs, project contents, screenshots and chat can be sensitive; do not publish your data directory. See [security notes](BETA_NOTES.md) and [third-party notices](THIRD_PARTY_NOTICES.md). MIT license.


[English](README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

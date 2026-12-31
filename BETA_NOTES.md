# Model Room v2.0.0-beta.6 · Windows x64 public prerelease

Chat remembers the last direct model locally. Human-only messages leave that choice intact. Existing Auto, Task, Team and Discussion modes are unchanged. Windows x64 prerelease.

## v2.0.0-beta.5 · Windows x64 internal preview

Chat is next to Auto. Choose human messages or an optional single text model. Invite LAN guests and export the chat from the same page. Auto, Task, Team and Discussion remain available. Local testing only.

## v2.0.0-beta.4 · Windows x64 internal preview

New chats start in Auto. Send once to get a direct answer, a single draft or a combined result from up to three parallel contributors. Review new files together before saving. Model requests can incur charges on send. For manual controls, choose Task, Team or Discussion. [Quick start](README.md).

## v2.0.0-beta.3 · Internal Windows preview

Unified Task, Team and Chat in a single workspace. Added local title suggestions, search, recency ordering and per-chat links to task logs. Manual titles are preserved. This beta is for local testing only.

## v2.0.0-beta.3 · Internal preview

Start with a task, a team or a chat. Review drafts before dispatch. Expand Tools & team, Chat options and Run settings only when needed. Choose where new skills are installed. Windows desktop input can fill a selected editor and optionally press a verified send shortcut. Delivery and reply review remain manual. [Walkthrough](README.md).

Local test only. No public release. Keep a backup of important workspaces. Try the offline example before enabling third-party tools.

| Priority | Feature | Coverage |
|---|---|---|
| P0 | Multi-agent project | Dedicated team, progress, approval and integration tabs. Five scenes. Dependencies, bounded parallelism, structured review and targeted rework. |
| P0 | Native and external workers | Native tools with local approval, Codex / DSH / Claude Code staging adapters, provider APIs, local GGUF, manual desktop handoff. |
| P0 | External controls | Local authenticated draft and phase endpoints, limited MCP stdio server and client. No remote approval. |
| P1 | Visibility | Live dependency diagram, available RAM, dispatch limit, local GPU detection and offload status. No drag-and-drop graph, price tracking or system-wide resource quotas. |
| P2 | Future | Distributed jobs, marketplace, dedicated ComfyUI adapter and unattended desktop integrations are outside this build. |

The default team is a starting point. Use a configured connection for each automatic role. Select different names to run concurrently. Third-party CLI programs require their own compatible version and authentication. The Claude staging adapter requests Read, Edit and Write tools with a twelve-turn cap. See the [Claude CLI reference](https://code.claude.com/docs/en/cli-reference). No third-party logins are bundled.

Windows tests use a temporary project and synthetic endpoints. DeepSeek Harness headless reported an authentication error on the test host. Live external task completion remains unverified. Linux x86_64 build scripts and macOS sources are included without prebuilt packages. See [README](README.md) and [简体中文](README.zh-Hans.md).

## Earlier versions

### Local v1.8.1 Linux source beta — not published

Linux packages are not yet built or tested. See LINUX-BETA.md. The historical notes below describe the earlier Windows release.

### Model Room v1.8.0-beta.1 · Windows Agent prerelease

Model Room now brings multi-model discussion, nominated summary/execution models and locally approved tools into an Agent workspace. Includes Windows x64 standalone EXE, ten declarative Skills, project context, Word/PPT creation, limited Windows control and local draft-only interoperability. Group chat remains available.

This is a beta/prerelease, not a claim of unrestricted computer control. Plan mode blocks brokered modifications; approved commands have user privileges and external CLIs maintain their own policies. The legacy ordinary-chat Codex edit switch authorizes workspace writes for that request without per-edit approval. See the README for details.

Only Windows x64 binaries are provided for v1.8. Linux/macOS native build scripts are unverified in this version. Model accounts and local weights are separate. Release assets must not contain credentials, personal data, downloaded GGUFs or transcripts.

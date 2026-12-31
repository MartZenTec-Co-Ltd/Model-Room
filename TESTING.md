## 2.0.0-beta.6 · Chat model preference

Run `python tests/check_talk.py` to check first use, new chats, reopening the database, beta.5 recipient recovery, removing profiles, human-only drafts, LAN and single-model replies.

## 2.0.0-beta.5 · Chat verification

Run `python tests/check_talk.py` with a desktop. It uses a loopback LAN guest and simulated model replies to verify literal text, single-model routing, isolated history, export and draft restoration.

## 2.0.0-beta.4 · Offline checks

Run `python tests/check_auto.py` for direct replies, assignments, concurrency, cancellation, review and collisions. Run `python tests/check_auto_ui.py` with a desktop for the loopback two-model test, changing destination twice, returning a draft, approving it, checking the file, a follow-up question and Discussion in a five-language UI. The fixtures consume no provider credits.

## 2.0.0-beta.3 · Local verification

Run `python tests/check_sessions.py` to cover title creation, duplicate titles, manual overrides, local history, search, draft isolation and five-language navigation.

## Home and app handoff

Run `python tests/check_home.py` and `python tests/check_desktop_input.py`. Check sidebar, approvals, mode changes and a writable skill folder. In a disposable Windows editor try Fill only with Unicode text. Confirm a second attempt leaves the draft untouched. Test Enter and Ctrl + Enter in a local mock, never a production conversation. Check the reply manually.

1. Run `python tests/check_flow.py`, `python tests/check_flow_ui.py`, `python tests/check_compute.py` and `python tests/check_local_api.py`. The UI test requires a desktop.
2. Run the offline example. Decline the plan once, then approve and inspect the diagram. Only roles 1 and 3 should repeat. Stop while a question is pending.
3. In a scratch project, try a direct reply followed by a native document proposal. Check the target path before approving. Keep credentials and personal information out of test tasks and reports.
4. For external integration, verify CLI login first. Check each staging directory, sharing prompt and destination diff with disposable text files. Try an invalid key and an absent program. Verify no credentials appear in logs.
5. On each target host verify device enumeration, manual layer count, actual GPU offload and CPU-only generation. Linux and NVIDIA still need on-device verification.

# Testing / 测试

## Windows

- Run the EXE without a separately installed Python. Exercise navigation, the composer, settings, all five languages, both themes, resizing and background images.
- Configure a real model account yourself and verify connections, group discussion and Agent tasks. API usage may incur provider charges.
- Use a disposable test directory and a harmless test application. In the Agent workbench, verify that rejecting each requested operation prevents it and that approved operations have the expected result. Test document creation and supported standard Windows controls.
- Check Plan mode, task cancellation, Skills, project files, attachments and task history. Never use passwords or sensitive windows for an initial test.
- The legacy chat setting that allows Codex to modify files grants workspace write access to that request; it does not prompt for every edit. External agents follow their own permission policies.

请在无敏感信息的测试目录与测试程序中检查五种语言、主题、会话、模型连接、技能、文档生成和电脑操作。Agent 工作台中的操作应逐项核准；拒绝后不得执行。首次测试不要使用密码或敏感窗口。旧聊天界面的 Codex 写入开关和外部 Agent 遵循各自权限规则。

## Other platforms / 其他平台

Linux and macOS have source and build scripts; the v1.8 Windows prerelease does not include tested binaries for them.
Linux 和 macOS 保留源码与构建脚本，本次 Windows 预发布不包含经过测试的其他平台安装包。

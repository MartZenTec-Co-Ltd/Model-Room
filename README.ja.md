# Model Room · マルチモデル Agent ワークスペース

人と複数の AI が相談・計画し、ローカルの作業を進める実験的デスクトップアプリです。v1.8.0-beta.1 は **Windows x64 プレリリース**で、EXE に Python が含まれます。モデルの API アカウント、GGUF、llama.cpp は別途必要です。

[Releases](https://github.com/MartZenTec-Co-Ltd/Model-Room/releases) から入手し、設定で接続、グループメンバーとプロジェクトを指定。Agent で相談メンバー・要約モデル・実行モデルを選びます。計画は承認済みの読取、実行は各操作をローカル利用者が承認。従来の会話、Skills、Word/PPT、添付も利用できます。

デスクトップ操作は初期無効で、選択窓の標準 Windows Button/Edit のみ対応。汎用ブラウザー操作ではありません。承認コマンドはユーザー権限で動き、OS サンドボックスではありません。外部 CLI は各自の権限機構を使用します。通常チャットの「Codex に編集を許可」はその要求の作業領域書込を許可し、編集ごとの確認はありません。個別承認にはオフのまま Agent を使用してください。DSH/カスタム CLI は本版では会話用、WorkBuddy/豆包デスクトップ検出は直接接続ではありません。

Skills は宣言型指示で任意のプラグインコードは実行しません。PDF 抽出未対応、画像には対応 API が必要。ローカル API は初期無効で下書き受信のみ。[テスト](TESTING.md) · [ローカル API](PRIVATE_API.md) · [性格](PERSONALITIES.ja.md)。

本版で検証・配布するのは Windows x64 のみ。Linux/macOS はソースとビルドスクリプトのみです。データは `%LOCALAPPDATA%\ModelRoom-Beta` に保存。秘密鍵や個人データを公開しないでください。MIT。

[English](README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

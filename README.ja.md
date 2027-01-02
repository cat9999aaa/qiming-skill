# 啓明 + 煉峰

候補版は [JSON Lines 仕様と実行例](native/docs/loop.md)を公開しています。`qiming reforge loop info` で対応版を確認し、`qiming reforge loop insights` で繰り返す失敗とフィードバックを確認できます。画面は同梱せず、外部クライアントから利用できます。

<img src="site/assets/dual-mark.svg" width="64" alt="Qiming and Reforge" />

開発 Agent が **前回の作業を続けられる** ように、重複した文脈を減らします。**開発結果を記録** し、繰り返す失敗を見つけ、次の手を提案します。

[官网 / Website](https://qiming.dashen.wang/) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

**AI 最严厉的父亲** · [dashen.wang](https://dashen.wang/) · [@dashen_wang](https://x.com/dashen_wang) · © 2026–2027 王大神

公平で開かれた AI 研究を支持し、Anthropic による非対称な研究制限に反対します。この声明は MIT が許諾する権利を制限せず、MITNC の採用を意味しません。 [MIT](LICENSE) · [MITNC](https://github.com/the-shop/mitnc)

## ローカル自動学習（候補版）

展開した候補版のフォルダーで最初のコマンドを実行します。Windows は .\qiming.exe、Linux は ./qiming を使います。Python、サーバー、モデル契約は不要です。

```sh
qiming reforge loop demo
qiming reforge loop
```

デモは一時データベースで模擬データ 16 組を学習・検証します。jobs の 2 件目で policy が変わり、3 件目は pinned で元のタスクを再開します。4 件目で切り戻しを確認します。

2 番目のコマンドでローカル保存を開始します。現在のスレッドを識別できる Codex 環境では、そのタスクとツールのメタデータを収集します。継続するには qiming reforge loop watch を使います。ツールの応答は独立検証に含めません。ホストの検証経路を接続すると、独立した 16 組ごとに自動評価し、勝った関連付けルールを次の新規タスクから適用します。

[CLI](native/README.md) · [Host API](native/docs/loop.md)

## ネイティブ版の使い方

対象プロジェクトで変更のプレビューを確認してから導入します。既存のファイルを残し、前回の続きから作業できます。

```sh
qiming init --root . --dry-run
qiming init --root .
```

**Blood ネイティブ CLI v1.0.1：** Linux x86_64（v1.0.1 以降は glibc 2.36 以上、v1.0.0 は 2.38 以上）向け。sudo、Python、npm、モデル契約は不要です。[ソースからのビルド手順](native/README.md)もあります。

```sh
curl -fsSL https://github.com/cat9999aaa/qiming-skill/releases/latest/download/install.sh | sh
```

<details>
<summary>旧版資料：Skill で導入する v0.3 のプロジェクト用シード</summary>

## 啓明 Qiming Skill

[![Tests](https://github.com/cat9999aaa/qiming-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/cat9999aaa/qiming-skill/actions/workflows/tests.yml) · Python 3.11+ · [v0.3.0](https://github.com/cat9999aaa/qiming-skill/releases/tag/v0.3.0)

[简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

Qiming は、AI を使い始める人にも分かるプロジェクトローカルな管理 Skill です。既存のフォルダーを Agent が理解し、作業、知識、継続的に使うツール、検証状態をそのプロジェクトに残します。Agent や会話、PC が変わってもプロジェクトの入口から続けられます。

私と Agent Dark源が実際のプロジェクト管理で作ったテンプレートから育ちました。「啓明」には明けの明星という意味もあります。導入後の各プロジェクトは独立したインスタンスを持ち、元の種の保管場所に依存しません。

## 導入

対象プロジェクトで実行：

```sh
npx skills add cat9999aaa/qiming-skill --skill qiming
```

新しい CLI は簡体字中国語（既定）、繁体字中国語、英語、日本語に対応します。環境変数 `QIMING_LANG` に `zh-CN`、`zh-TW`、`en`、`ja` のいずれかを指定するか、コマンドごとに `--lang ja` を指定できます。ローカライズするのはヘルプと人向け CLI メッセージのみで、機械用 JSON、診断フィールド、ユーザー記録、プロジェクトルールは変更されません。

その後 Agent に伝えます：

> `$qiming` を今のディレクトリで有効にしてください。既存の資料と規則を読み、構造を残したまま、このプロジェクト専用の入口と次の作業を作ってください。

Skill のインストールだけでは、他のディレクトリを管理しません。初回は Python 3.11+ が必要です。YAML/frontmatter の依存関係は `skills/qiming/scripts/requirements.lock` を参照してください。

## 適用範囲

「会員」は有料プランではなく、継続的に保守する独立した対象です。スクリプト、Skill、プログラム、MCP、手順も対象になれます。緊急時はインスタンスの `qiming.py log` で既存の作業記録に時刻付きイベントを追加できます。認証情報は安全な保管先への参照だけを残します。

OpenCode/GLM-5.3 の現場報告は一件ありますが、全 Agent・OS の動作を証明するものではありません。

公式サイト：[始める](https://qiming.dashen.wang/ja/start/) · [活用分野](https://qiming.dashen.wang/ja/domains/) · [実例](https://qiming.dashen.wang/ja/cases/) · [記事](https://qiming.dashen.wang/ja/articles/) · [報告](https://qiming.dashen.wang/ja/feedback/) · [更新](https://qiming.dashen.wang/ja/updates/)

## 1 コマンドで導入、安全に更新

新規プロジェクトで実行します。再実行しても既存の規則や資料を上書きしません。Windows は py -3 を使用。標準 JSON は PyYAML 不要です。

```sh
python3 .agents/skills/qiming/scripts/qiming.py init --root . --hosts auto
```

[Quickstart](skills/qiming/references/quickstart.md) · [Profile](skills/qiming/references/profile.md) · [Upgrade](skills/qiming/references/evolve.md) · [Recovery](skills/qiming/references/recover.md) · [Audit remediation](REMEDIATION.md)

| Host | Project binding | Runtime check (2026-10-01) |
| --- | --- | --- |
| Codex | .agents/skills/qiming-user | Fresh-session continuity smoke passed |
| Claude Code | .claude/skills/qiming-user | Fresh-session continuity smoke passed |
| Gemini CLI | .gemini/skills/qiming-user | Not run: authentication required |
| Cursor | .cursor/skills/qiming-user | Format / binding tests only |
| OpenCode | .opencode/skills/qiming-user | One field report; full behavior retest pending |

The two smoke checks used synthetic project records. They are not the complete 34-scenario matrix. CI verifies automated tool tests on three operating systems; consult Actions for the actual run result.

Operational guides: [English quickstart](skills/qiming/references/quickstart.en.md), [tools](skills/qiming/references/tools.en.md), [profile](skills/qiming/references/profile.en.md), [adaptation](skills/qiming/references/adapt.en.md). Other references and generated guidance remain primarily Chinese.

Version/update checks: `python3 .qiming/qiming-user/scripts/qiming.py version --workspace-manifest .qiming/workspace.json` and `python3 .qiming/qiming-user/scripts/qiming.py check-update --workspace-manifest .qiming/workspace.json`. [Guide](skills/qiming/references/updates.en.md). This release uses the preview channel; checks never overwrite project rules.

## v0.3.0 の変更内容

- プロジェクトとパッケージのバージョンを分けて表示し、公式更新を照会します。
- 同じタスクの会話、プロジェクト、作業ディレクトリを確認して引き継ぎます。
- 入口の更新で未確認の範囲を明示し、独立した子プロジェクトの境界を守ります。
- 既存ルール・構成・タスク・会員 ID を保つ更新プレビューを使用します。

プレビュー版です。Windows の検証は未完了です。詳細と使い方、検証範囲は公式更新履歴をご覧ください。

[Changelog](https://qiming.dashen.wang/ja/updates/) · [v0.3.0](https://github.com/cat9999aaa/qiming-skill/releases/tag/v0.3.0)

</details>

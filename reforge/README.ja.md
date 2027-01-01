<div align="center">

<img src="assets/banner.svg" alt="Approval Debt" width="100%">

# Reforge — 承認負債ツールキット

**仕事を進めよう。手続きそのものを成果にしない。**

[简体中文](README.md) · [繁體中文](README.zh-TW.md) · [English](README.en.md) · **日本語**

</div>

CLI のヘルプは簡体字中国語（既定）、繁体字中国語、英語、日本語に対応します。他の引数の前に `--lang zh-CN|zh-TW|en|ja` を置くか、`QIMING_LANG` を設定してください。機械可読 JSON は変更しません。ネイティブ比較器：`./native/reforge --lang ja --help`。

自律型開発チームのための、継続的に改善する実用ツールキットです。重複した内部承認、同じ情報の再読込、不要な再テスト、引き継ぎ、過剰設計を見つけます。実際のアクセス権やホスト・サービスの強制的な安全制御を解除するものではありません。

## クイックスタート

```bash
python audit.py examples/events.jsonl
python -m unittest discover -s tests -v
python orca_workflow.py --help
```

| コンポーネント | 用途 |
|---|---|
| [Reforge](native/README.md) | Blood ネイティブ比較器と [外部学習ループ](rsi.py)と独立評価、複数モデル対応（[接続ガイド](docs/rsi.md)） |
| [AGENTS.md](AGENTS.md) | 簡潔で成果を重視するプロジェクト指針 |
| [Skill](skills/approval-debt/SKILL.md) | 実証に基づく作業フローの見直し |
| [監査CLI](audit.py) | 明示分類済みイベントの読み取り専用分析 |
| [Observer](hooks/observe.py) | 承認を行わないメタデータ検証 |
| [MCP](mcp_server.py) | 任意の読み取り専用監査ツール |
| [Orcaアダプター](orca_workflow.py) | Bot単位の実行モード、直接送信、応答待ち |
| [3環境の接続ガイド](docs/integrations.md) | Orca・Codex・OpenCode 2 |
| [通信ガイド](docs/communication.md) | 直接通信、グループ、異種フレームワーク、永続化 |
| [日次記録](daily/2027-01-02.md) | 事例とルールの変更点 |

MCPを使う場合は `python -m pip install -r requirements-mcp.txt` を実行し、`python tests/mcp_smoke.py` で確認します。クライアントに stdio コマンド `python /absolute/path/mcp_server.py` を設定してください。

既存の権限ポリシーを上書きしないでください。監査の入力は匿名のタスクID、範囲ID、イベント種別、実測時間に限定します。秘密鍵、パスワード、非公開の指示、業務データを送らないでください。監査結果は改善候補であり、実行権限ではありません。

日々の振り返りでは実際に判明した冗長なルールを削除・置換し、例外を増やし続けません。新しい事実がなければ変更なしと明記します。

MIT · [変更履歴](CHANGELOG.md)

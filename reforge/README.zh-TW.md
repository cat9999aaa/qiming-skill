<div align="center">

# 煉峰 · Reforge / 審批債工具箱

**完成工作，而不是把手續本身當成成果。**

[简体中文](README.md) · **繁體中文** · [English](README.en.md) · [日本語](README.ja.md)

</div>

持續改善 AI 開發團隊的流程：找出重複的內部審批、重複讀取上下文、無意義測試、過度設計與交接。它不授予新權限，不改變宿主的授權與安全邊界。

## 快速使用

在 `reforge/` 目錄：

```sh
python audit.py --lang zh-TW examples/events.jsonl
python -m unittest discover -s tests -v
python orca_workflow.py --lang zh-TW --help
python route.py --lang zh-TW --help
python rsi.py --lang zh-TW --help
```

提供四種 CLI 說明語言：`zh-CN`（預設）、`zh-TW`、`en`、`ja`。將 `--lang` 放在其他參數之前；亦可設定 `QIMING_LANG`。JSON 欄位與機器可讀結果維持不變。

| 元件 | 用途 |
|---|---|
| [Blood 原生核心](native/README.md) | 比較獨立評測結果，完成優先，同等完成時比較時間 |
| [學習迴圈](docs/rsi.md) | 多模型、獨立裁判、凍結候選與保留集 |
| [AGENTS.md](AGENTS.md) | 精簡、以實際結果為中心的專案指引 |
| [Skill](skills/approval-debt/SKILL.md) | 以實證自查多餘工作流程 |
| [審計 CLI](audit.py) | 離線統計已分類的流程事件 |
| [Observer](hooks/observe.py) | 僅驗證明確提交的去識別化中繼資料 |
| [MCP](mcp_server.py) | 可選唯讀審計接口 |
| [三端接入](docs/integrations.md) | Codex、OpenCode、Orca 原生配接 |
| [通信](docs/communication.md) | 直接訊息與完成回執 |
| [每日紀錄](daily/2027-01-02.md) | 實例、精簡規則及證據界限 |

本工具不自動接管宿主權限、測試與發布流程。應使用已授權的專案工作流程；只有客觀證據才能支持策略替換，不以測試數量、提交數量或速度取代實際成果。

MIT · [變更記錄](CHANGELOG.md)。

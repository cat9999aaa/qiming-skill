# 啟明 + 煉峰

<img src="site/assets/dual-mark.svg" width="64" alt="Qiming and Reforge" />

讓程式 Agent **接續上次的工作**，少讀重複內容。**記錄開發結果**，找出反覆失敗的地方，推薦下一步。

[官网 / Website](https://qiming.dashen.wang/) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

**AI 最严厉的父亲** · [dashen.wang](https://dashen.wang/) · [@dashen_wang](https://x.com/dashen_wang) · © 2026–2027 王大神

我們支持公平、開放的 AI 研究，反對 Anthropic 不對稱的研究限制。此聲明不限制 MIT 授予的任何權利，也不代表採用 MITNC 授權。 [MIT](LICENSE) · [MITNC](https://github.com/the-shop/mitnc)

## 在單機試跑一次自動學習（候選版）

解壓縮含原生程式與 reforge 目錄的候選套件，安裝 Python 3.11 以上版本，在解壓縮目錄執行下方指令。也可在候選分支依原生建置指南編譯後從儲存庫根目錄執行。

```sh
python -m reforge.loop demo
```

示範使用 16 組模擬回條，前 8 組學習，後 8 組獨立檢驗。查看 jobs，第二項的 policy 已變，第三項回到首個任務，顯示 pinned 並保留原值，第四項驗證回復。全程共用同一 engine。

示範使用暫存目錄。實際任務需要宿主一次接好輸入、結果與獨立驗收回呼。之後由本機自動評估，勝出的關聯規則從新任務生效，無需伺服器或再次編譯。

[CLI](native/README.md) · [Host API](reforge/LOCAL.md)

## 如何使用原生版

在你的專案內先預覽，再啟用；保留原有檔案，接著上次的進度工作。

```sh
qiming init --root . --dry-run
qiming init --root .
```

**Blood 原生 CLI v1.0.1：** Linux x86_64（glibc 2.36+；自 v1.0.1 起，v1.0.0 需要 2.38），無需 Python、npm 或模型訂閱，安裝至目前使用者，無需 sudo。亦可[從原始碼建置](native/README.md)。

```sh
curl -fsSL https://github.com/cat9999aaa/qiming-skill/releases/latest/download/install.sh | sh
```

<details>
<summary>舊版資料：透過 Skill 安裝的 v0.3 專案種子</summary>

## 啟明 Skill

[![Tests](https://github.com/cat9999aaa/qiming-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/cat9999aaa/qiming-skill/actions/workflows/tests.yml) · Python 3.11+ · [v0.3.0](https://github.com/cat9999aaa/qiming-skill/releases/tag/v0.3.0)

[简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

啟明是面向 AI 新手的專案本地管理 Skill。讓 Agent 從既有資料夾了解現況，再把任務、知識、長期工具與驗證狀態留在專案裡。換 Agent、換對話或換電腦時，都能從專案自己的入口接續。

啟明由我和 Agent Dark源在真實專案管理中累積而成；名字也有啟明星的意義。每個接入的專案都有獨立實例，之後不依賴安裝種子的倉庫。

## 開始

在目標專案執行：

```sh
npx skills add cat9999aaa/qiming-skill --skill qiming
```

新版命令列介面支援簡中（預設）、繁中、英文、日文。將環境變數 `QIMING_LANG` 設為 `zh-CN`、`zh-TW`、`en` 或 `ja`，或每次用 `--lang zh-TW` 覆寫。僅說明與人讀提示在地化；機器 JSON、診斷欄位、使用者紀錄及專案規則不翻譯。

再告訴 Agent：

> `$qiming` 在目前目錄啟用啟明。先閱讀既有資料和專案規則，保留原結構，建立本專案的獨立實例與下一步。

安裝種子不會自動接管其他目錄。首次執行需要 Python 3.11+；YAML/frontmatter 依賴見 `skills/qiming/scripts/requirements.lock`。

## 工作與範圍

「會員」是需要長期維護的獨立對象，不是付費訂閱。腳本、Skill、程式、MCP 和流程可從專案工作中發展為會員。緊急時可用實例的 `qiming.py log` 向既有工作紀錄追加帶時間的事件，仍經過交易與衝突檢查。帳戶卡只保存安全儲存的憑據參照。

既有結構與本地自訂優先保留。跨 Agent 讀取有一份 OpenCode/GLM-5.3 現場報告，完整宿主矩陣仍待驗證。

官網：[開始使用](https://qiming.dashen.wang/zh-TW/start/) · [領域](https://qiming.dashen.wang/zh-TW/domains/) · [案例](https://qiming.dashen.wang/zh-TW/cases/) · [文章](https://qiming.dashen.wang/zh-TW/articles/) · [回饋](https://qiming.dashen.wang/zh-TW/feedback/) · [更新](https://qiming.dashen.wang/zh-TW/updates/)

## 一條命令接入與安全升級

新專案可用以下命令；重複執行不會覆蓋既有規則或資料。Windows 使用 py -3。預設 JSON 無須 PyYAML。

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

## v0.3.0 更新了什麼

- 分別查看專案實例與安裝套件版本，按需查詢官方新版。
- 接續同任務前核對對話、專案及目錄，留下成果與下一步。
- 入口更新明列未檢查的紀錄，獨立子專案不借用父專案身分。
- 舊專案先預覽再升級，保留規則、目錄、任務與會員 ID。

本版為預發行；Windows 驗收未完成。完整改動、用法及驗證範圍見官網更新紀錄。

[Changelog](https://qiming.dashen.wang/zh-TW/updates/) · [v0.3.0](https://github.com/cat9999aaa/qiming-skill/releases/tag/v0.3.0)

</details>

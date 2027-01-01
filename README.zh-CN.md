<p align="center"><img width="900" src="site/assets/dual-drops.svg" alt="Qiming and Reforge — dual engine"/></p>

# 启明 + 炼峰

**让 Agent 向前推进。让每次结果留下证据。**

[简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

启明保留项目的方向与上下文；炼峰用真实反馈衡量开发流程的速度与质量。不是再加一层流程，而是让已有工作越做越顺。

- **启明** — 理解现场、保留上下文、接续工作。现有 Skill 可用，Blood 原生候选验证中。
- **炼峰** — 用结果、时间与质量反馈辨别重复工作，让改进可以回放、比较。Blood 候选，尚未全员部署。

[🌐 查看实测战绩](https://qiming.dashen.wang/#battle-records) · [Evidence data](site/battle_records.json)

```sh
npx skills add cat9999aaa/qiming-skill --skill qiming
```

安装种子，不会自动接管项目。进入目标目录后明确启用。炼峰为独立候选，尚未公开安装。

**AI 最严厉的父亲** · [dashen.wang](https://dashen.wang/) · [@dashen_wang](https://x.com/dashen_wang)

© 2026–2027 王大神. Existing MIT copyright and contributor attribution remain intact.

**OPEN RESEARCH / MIT** — 我们支持公平、开放的 AI 研究，反对 Anthropic 不对称的研究限制。此声明不限制 MIT 授予的任何权利，也不代表采用 MITNC 许可。 [MIT](LICENSE) · [MITNC initiative](https://github.com/the-shop/mitnc)

---

## 启明 Skill

[![Tests](https://github.com/cat9999aaa/qiming-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/cat9999aaa/qiming-skill/actions/workflows/tests.yml) · Python 3.11+ · [v0.3.0](https://github.com/cat9999aaa/qiming-skill/releases/tag/v0.3.0)

[简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

启明是面向 AI 新手的项目本地管理 Skill。把已有文件夹交给 Agent，它先理解现场，再把任务、知识、长期维护的工具和验证状态留在项目中。换 Agent、换会话或换电脑时，从项目自己的入口接着做。

启明由我和 Agent Dark源在管理真实项目时沉淀而来。“启明”也取启明星的方向感。每个接入项目持有独立实例，后续不依赖安装种子的仓库。

## 开始

在目标项目运行：

```sh
npx skills add cat9999aaa/qiming-skill --skill qiming
```

然后对 Agent 说：

> `$qiming` 在当前目录启用启明。先看已有资料和项目规则，保留原结构，建立本项目的独立实例与下一步。

安装种子不会自动接管其他目录。首次运行需 Python 3.11+；YAML/frontmatter 依赖见 `skills/qiming/scripts/requirements.lock`。

## 工作与边界

“会员”是长期维护的独立对象，不是付费订阅。脚本、Skill、程序、MCP、流程等可以从项目工作中成长为会员。紧急时可用项目实例的 `qiming.py log` 向已有工作记录快速追加带时间的事件，仍经过事务和冲突检查。账户卡只保留安全存储的凭据引用。

已有项目结构和自定义优先保留。跨 Agent 读取有一份 OpenCode/GLM-5.3 现场报告，完整宿主矩阵仍待验证；不要把“安装成功”当作“所有场景通过”。

想先看懂它适合什么，可以在[文章栏目](https://qiming.dashen.wang/articles/)读[完整介绍与 Omarchy 本地 AI 实战教程](https://qiming.dashen.wang/articles/organize-your-work/)。

官网：[开始使用](https://qiming.dashen.wang/start/) · [领域](https://qiming.dashen.wang/domains/) · [真实案例](https://qiming.dashen.wang/cases/) · [文章](https://qiming.dashen.wang/articles/) · [用户反馈](https://qiming.dashen.wang/feedback/) · [更新日志](https://qiming.dashen.wang/updates/)

## 一条命令接入与安全升级

新项目使用下面的命令；已有项目重复执行不会覆盖原规则或资料。Windows 用 py -3 代替 python3。默认 JSON 无需 PyYAML。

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

## v0.3.0 更新了什么

- 查看项目实例和安装包各自的版本，按需查询官方新版。
- 续接同一任务前核对会话、项目和目录，交接时留下成果与下一步。
- 入口刷新明确列出未检查的记录，独立子项目不会借用父项目身份。
- 旧项目先预览再升级，保留原规则、目录、任务与会员 ID。

本版为预发布；Windows 验收未完成。完整改动、用法及验证范围见官网更新日志。

[Changelog](https://qiming.dashen.wang/updates/) · [v0.3.0](https://github.com/cat9999aaa/qiming-skill/releases/tag/v0.3.0)

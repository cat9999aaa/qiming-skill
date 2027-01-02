# 启明 + 炼峰

候选版公开 [JSON 行协议与示例](native/docs/loop.md)。用 `qiming reforge loop info` 协商版本，`qiming reforge loop insights` 查看重复失败和反馈。启明不带前端，社区客户端可独立接入。

<img src="site/assets/dual-mark.svg" width="64" alt="Qiming and Reforge" />

让编程 Agent **接着上次的工作**，少读重复内容。**记录开发结果**，找出反复失败的地方，推荐下一步。

[官网 / Website](https://qiming.dashen.wang/) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

**AI 最严厉的父亲** · [dashen.wang](https://dashen.wang/) · [@dashen_wang](https://x.com/dashen_wang) · © 2026–2027 王大神

我们支持公平、开放的 AI 研究，反对 Anthropic 不对称的研究限制。此声明不限制 MIT 授予的任何权利，也不代表采用 MITNC 许可。 [MIT](LICENSE) · [MITNC](https://github.com/the-shop/mitnc)

## 单机炼化（候选版）

在候选版解压目录运行第一条命令即可试用。Windows 用 .\qiming.exe，Linux 用 ./qiming。原生闭环无需 Python、服务器或模型订阅。

```sh
qiming reforge loop demo
qiming reforge loop
```

演示在临时库学习并验证 16 组合成样本。查看 jobs，第二项换用新 policy，第三项接回原任务并显示 pinned，第四项验证回退。

第二条命令启动本地库。在能识别当前线程的 Codex 环境中会采集本次会话的任务和工具元数据。持续采集用 qiming reforge loop watch。普通工具记录不计作独立验收。真实宿主接好验收通道后，每凑齐 16 个有效独立组自动评测，胜出的关联规则从新任务开始生效。

[CLI](native/README.md) · [Host API](native/docs/loop.md)

## 原生版怎么用

在自己的项目里运行两条命令：先预览，再启用。它保留已有文件，之后可以从上一次的工作继续。

```sh
qiming init --root . --dry-run
qiming init --root .
```

**Blood 原生 CLI v1.0.1：** Linux x86_64（glibc 2.36+；由 v1.0.1 起，v1.0.0 需要 2.38），不需要 Python、npm 或模型订阅。安装到当前用户，无需 sudo。也可以[从源码构建](native/README.md)。

```sh
curl -fsSL https://github.com/cat9999aaa/qiming-skill/releases/latest/download/install.sh | sh
```

<details>
<summary>旧版资料：通过 Skill 安装的 v0.3 工作区种子</summary>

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

新版命令行界面支持简体中文（默认）、繁体中文、英文、日文。将环境变量 `QIMING_LANG` 设置为 `zh-CN`、`zh-TW`、`en` 或 `ja`，或每次用 `--lang en` 覆盖（如 `qiming.py --lang en --help`）。仅帮助和人读提示本地化；机器 JSON、诊断字段、用户记录和项目规则不被翻译。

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

</details>

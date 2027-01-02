# 启明 + 炼峰

**长期目标**　启明是极限轻量的通用人机双向经验学习引擎。让任何程序经公开协议调用小而可执行的个人策略，让用户从可追溯的结果中学会更有效的做法。引擎和离线安装包不带前端，社区可独立开发界面和连接器。

沿原始任务轨迹，从用户原话经实际执行者计到可用结果。保留必要授权和验证，减少无效转交、排队、重复请示和意图漂移。每次改动用同任务独立验收衡量完成率、保真度、返工和用户收益，同时比较耗时、必要与冗余跳数、可移植性、内存、完整安装包、引擎和函数的字节数。证据不足就保留原策略。

<img src="site/assets/dual-mark.svg" width="64" alt="Qiming and Reforge" />

让编程 Agent **接着上次的工作**，少读重复内容。**记录开发结果**，找出反复失败的地方，推荐下一步。

[官网 / Website](https://qiming.dashen.wang/) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

**AI 最严厉的父亲** · [dashen.wang](https://dashen.wang/) · [@dashen_wang](https://x.com/dashen_wang) · © 2026–2027 王大神

我们支持公平、开放的 AI 研究，反对 Anthropic 不对称的研究限制。此声明不限制 MIT 授予的任何权利，也不代表采用 MITNC 许可。 [MIT](LICENSE) · [MITNC](https://github.com/the-shop/mitnc)

## 安装与渠道

本分支试验版为 **1.2.0-rc.11**。新增[诊断查询顺序学习](native/docs/loop.md#learn-which-diagnostic-to-request-first)。接入后自动按已核验的真实结果选择先查哪一项，保留另一项作后备。用 `qiming reforge loop probe-status` 加上宿主相同的 `--home` 和 `--scope` 可核对轮次和指纹。它不能授权重跑或发布。

[正式版 v1.0.1](https://github.com/cat9999aaa/qiming-skill/releases/latest) 提供 Linux x86_64 稳定下载。下文单机学习和通用事件接口需要 **1.2.0-rc.10 或更新的候选版**。当前分支提供候选源码和[实测流程](native/docs/loop.md#per-release-animation-check)。安装前请在 [GitHub Releases](https://github.com/cat9999aaa/qiming-skill/releases) 确认存在同名 Pre-release 和对应摘要。旧版 Skill 的版本号不能用来判断程序升级。

Windows 宿主可以选择[本地任务边界切换](native/docs/loop.md#task-boundaries-on-windows)。首次使用和正常任务不需要安装评测工具。独立评测未通过前，不能宣称生成质量或端到端速度改善。

选对应系统的完整离线包。先用 `Get-FileHash -Algorithm SHA256` 或 `sha256sum` 核对发布页摘要，再解压到独立目录。Windows x64 直接运行 `.\qiming.exe reforge loop demo`。Linux x86_64 需要 glibc 2.36 或以上，在解压目录执行以下命令。

```sh
sh install.sh --local-assets .
"$HOME/.local/bin/qiming" reforge loop demo
```

**本轮变化**　新增 [逐行事件协议与可运行示例](native/docs/loop.md)、按任务回放和反馈。修正版本来源、安装降级、输入异常及 Windows 绑定。搜索会校验源文件并复用索引元数据，仍读取正文。更新无须迁移工作区。策略按兼容接口独立加载，老任务沿用原绑定。

**已测范围**　Windows x64 原生构建使用过实际 Codex 会话。五种工作区绑定在临时项目测试，OpenCode 和 ORCA 仅核对回调契约。Linux 构建与无 Python 安装证据见对应预发行说明。Windows 和 macOS 的 Python 回归不代表 macOS 已有原生制品。缺独立验收的事件不会训练归并策略。重复失败提示仅描述观测关联。没有证据证明索引在小样本上提速。

**更新和回退**　`qiming check-update --text` 默认只查稳定版，加 `--channel preview` 可查预发行。`qiming updates off` 可关闭提示。自动安装默认关闭。Windows 保留旧目录，回退时切回旧程序。Linux 在同一安装前缀保有备份时运行 `sh install.sh --rollback`。用 `qiming reforge loop rollback` 单独回退有上一版本的策略。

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

## Qiming / 启明

[![Tests](https://github.com/cat9999aaa/qiming-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/cat9999aaa/qiming-skill/actions/workflows/tests.yml) · Python 3.11+ · [v0.3.0](https://github.com/cat9999aaa/qiming-skill/releases/tag/v0.3.0)

Official website / 官网：https://qiming.dashen.wang/

Articles and the Omarchy local AI walkthrough (Simplified Chinese): https://qiming.dashen.wang/articles/organize-your-work/

**Read in your language:** [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

Qiming is a project-local AI management Skill for people starting with AI and people continuing complex work. It reads the working directory you choose, preserves existing files and conventions, and creates a self-contained instance for that project. Work, managed objects (“会员”), knowledge, and reusable tools remain yours.

我和我的 Agent Dark源在管理真实项目时，逐步沉淀出目录、规则、脚本与经验，启明从这套管理模板长出来。我用“启明”这个名字，也因为启明星会在天亮前指明方向。它希望让没用过 AI 的人从一个文件夹、一件事开始。首次接入后，每个项目持有自己的实例；后续工作不依赖安装种子的仓库。已有项目原地接续，原件和本地定制优先。

## Install the seed / 安装种子

Official source: https://github.com/cat9999aaa/qiming-skill. From the project where you want the seed available:

```sh
npx skills add cat9999aaa/qiming-skill --skill qiming
```

新版命令行界面支持简体中文（默认）、繁体中文、英文、日文。将环境变量 `QIMING_LANG` 设置为 `zh-CN`、`zh-TW`、`en` 或 `ja`，或每次用 `--lang en` 覆盖（如 `qiming.py --lang en --help`）。仅帮助和人读提示本地化；机器 JSON、诊断字段、用户记录和项目规则不被翻译。

This installs a Skill through the [Skills CLI](https://github.com/vercel-labs/skills). It does not adopt or modify the project by itself. Choose the agent when the installer prompts you. First use needs Python 3.11+; YAML and frontmatter support use the pinned PyYAML version in `skills/qiming/scripts/requirements.lock`.

Then, in the target project directory, tell your agent:

> `$qiming` 在当前目录启用启明。先阅读已有文件和项目指令，保留原结构，建立本项目的独立实例与下一步。

To delegate installation to an agent:

> 请从 https://github.com/cat9999aaa/qiming-skill 安装 qiming Skill 到当前项目，先检查 Python 3.11+。保留已有文件和项目指令；安装后等我明确要求“在当前目录启用启明”再执行首次适配。

## What remains in your project / 项目里留下什么

- `.qiming/workspace.json` identifies this project's instance.
- The project-owned `qiming-user` Skill and short entry retain rules and current work.
- `AGENTS.md`, `CLAUDE.md`, and `GEMINI.md` point new sessions to the local context where supported.
- Members and work records are created as actual objects and tasks require them, not as an empty fixed tree.
- Account records retain secure credential references only. Never place passwords or keys in ordinary project documents.

“Member” means a user-owned object that needs long-term maintenance, not a paid plan. A project may gain scripts, Skills, programs, MCPs, workflows, and knowledge under its own ownership.

## Scope and verification / 范围与验证

The seed operates only when you explicitly ask to adopt or repair Qiming in a chosen project. Each adopted project has its own local instance. Installing the seed does not enable Qiming in other directories.

Project scope and continuity have automated checks and a targeted Codex trial. The complete cross-agent matrix and other OS/agent combinations have not been verified; do not infer universal compatibility from installation support.

The website source and four-language static output are under `site/`. See `site/README.md` for local preview and release configuration.

Explore the separate [getting started](https://qiming.dashen.wang/en/start/), [use cases](https://qiming.dashen.wang/en/domains/), [real cases](https://qiming.dashen.wang/en/cases/), [field feedback](https://qiming.dashen.wang/en/feedback/), and [changelog](https://qiming.dashen.wang/en/updates/) pages.

## Start now / 现在接入

```sh
python3 .agents/skills/qiming/scripts/qiming.py init --root . --goal "完成当前项目的第一项任务" --hosts auto
```

默认 JSON 流程只需要 Python 3.11+；Windows 使用 `py -3`。安装路径不同时请替换。旧项目使用新安装包的 `upgrade_preview` / `upgrade`，本地规则、ID 与目录保持独立。

[完整入门](skills/qiming/references/quickstart.md) · [升级](skills/qiming/references/evolve.md) · [整改核验与边界](REMEDIATION.md) · [公开测试](CONTRIBUTING.md)

2026-10-01：Codex 和 Claude Code 的真实新会话接续抽查通过；Gemini CLI 需要登录，本次未验证；Cursor / OpenCode 完整行为矩阵待测。三系统 CI 结果见上方 Actions，不能从文件格式支持推断全部宿主兼容。

Operational guides: [English quickstart](skills/qiming/references/quickstart.en.md), [tools](skills/qiming/references/tools.en.md), [profile](skills/qiming/references/profile.en.md), [adaptation](skills/qiming/references/adapt.en.md). Other references and generated guidance remain primarily Chinese.

Version/update checks: `python3 .qiming/qiming-user/scripts/qiming.py version --workspace-manifest .qiming/workspace.json` and `python3 .qiming/qiming-user/scripts/qiming.py check-update --workspace-manifest .qiming/workspace.json`. [Guide](skills/qiming/references/updates.en.md). This release uses the preview channel; checks never overwrite project rules.

## What changed in v0.3.0

- Report project-instance and package versions separately, and check official updates on request.
- Verify task-conversation, project and directory identity before resuming or splitting work.
- Show unchecked context explicitly and respect independent child-project boundaries.
- Preview upgrades while retaining existing rules, layout, tasks and member IDs.

This is a preview release; Windows validation is incomplete. See the official changelog for details, usage and verification limits.

[Changelog](https://qiming.dashen.wang/en/updates/) · [v0.3.0](https://github.com/cat9999aaa/qiming-skill/releases/tag/v0.3.0)

</details>

<div align="center">

<img src="assets/banner.svg" alt="Approval Debt" width="100%">

# 炼峰 · Reforge / 审批债工具箱

[炼化使用说明](../native/docs/refine.md) · 原生动作策略、本地接续、历史盲测和回退。

**别把完成任务变成审批流程的开发任务。**

**简体中文** · [繁體中文](README.zh-TW.md) · [English](README.en.md) · [日本語](README.ja.md)

![Version](https://img.shields.io/badge/version-0.2-amber) ![Python](https://img.shields.io/badge/Python-3.10%2B-blue) ![License](https://img.shields.io/badge/license-MIT-green)

</div>

CLI 帮助支持简中（默认）、繁中、英文和日文：将 `--lang zh-TW|en|ja|zh-CN` 放在其他参数之前，或设置 `QIMING_LANG`。机器可读 JSON 不变。原生比较器可运行 `./native/reforge --lang en --help`。

## ⚡ 这是什么？

一个持续维护的 AI 开发团队反过度流程工具箱。它识别重复的**团队工作流程**审批、重复上下文加载、重复测试与过度设计。它不代替真正的权限边界，不改变宿主授权，也不提供绕过平台控制的方法。

| 组件 | 用途 |
|---|---|
| [炼峰 · Reforge](native/README.md) | 原生 Blood 客观比较器、[外置学习循环](rsi.py)：独立裁判、复合模型、冻结候选盲测；[接入方法](docs/rsi.md) |
| [AGENTS.md](AGENTS.md) | 五条精简项目指导，按实际项目授权调整 |
| [Skill](skills/approval-debt/SKILL.md) | 一次自查：发现 → 证据 → 删减 → 验证 |
| [审计 CLI](audit.py) | 离线统计明确分类的重复流程事件 |
| [Observer](hooks/observe.py) | 只输出显式传入且校验后的元数据，不做批准/拒绝 |
| [MCP](mcp_server.py) | 可选、只读的审计接口；需要官方 Python SDK |
| [Orca CLI 小工具](orca_workflow.py) | 指定 Bot 执行模式、直达发送、关联等待 |
| [三端接入](docs/integrations.md) | Codex / OpenCode 2 / Orca 原生配置与调用 |
| [最短通信](docs/communication.md) | Orca / A2A / MCP / NATS 选择与实测方法 |
| [每日记录](daily/2027-01-02.md) | 实例、精简规则、证据与限制 |

## 🚀 3 分钟试用

```bash
python audit.py examples/events.jsonl
python -m unittest discover -s tests -v
```

在合适的项目内按需导入 Skill；不要覆盖已有项目规则。Observer 可由已授权的工作流适配器调用：

```bash
printf '%s\n' '{"task":"demo","scope":"dev","kind":"workflow_approval","minutes":2}' | python hooks/observe.py
```

本工具不自动装进宿主的审批 Hook：各框架的事件和信任机制不同。适配器只应提交去标识化任务元数据，不提交命令、密码、密钥、提示词原文或业务数据。输出不代表工具权限。

可选 MCP：按照 [官方 Python SDK](https://github.com/modelcontextprotocol/python-sdk) 安装 `mcp`，在客户端配置 stdio 命令 `python /absolute/path/mcp_server.py`。该接口接受显式分类事件，返回汇总，不操作任何文件、服务器或授权。

## 🔗 原生三端

见[三端接入指南](docs/integrations.md)。Codex/OpenCode 配置片段在 adapters/，按需合并而非覆盖。Orca 工具运行 `python orca_workflow.py --help`。

## 🗓️ 每日迭代

每天在实际任务中使用 Skill 与审计工具，收集真正新发生的案例。已证实的重复规则优先删除或替换，不增加新的免责条款。没有新增证据时不编造新规则。开发检查与正式发布验收分开。

参考：[DORA: Streamlining change approval](https://dora.dev/capabilities/streamlining-change-approval/) · [YAGNI](https://martinfowler.com/bliki/Yagni.html) · [OpenCode plugins](https://opencode.ai/docs/build/plugins/server/) · [Codex hooks](https://developers.openai.com/docs/hooks)

## English

Approval Debt helps coding teams reduce redundant **local workflow** approvals, repeated context loading, busywork and unnecessary architecture without changing actual security controls. It provides a compact project guide, portable Skill, read-only audit CLI, generic observer and optional MCP adapter. Logs are synthetic or anonymized; results are leads for improving a team's process, not authorization to act.

MIT · See [CHANGELOG](CHANGELOG.md).

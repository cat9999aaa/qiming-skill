# Qiming + Reforge

The candidate exposes a [JSON Lines protocol and examples](native/docs/loop.md). Use `qiming reforge loop info` to negotiate and `qiming reforge loop insights` to inspect repeated errors and feedback. Community interfaces run separately. No UI ships with the engine.

<img src="site/assets/dual-mark.svg" width="64" alt="Qiming and Reforge" />

Give coding agents **continuity** without repeated context. **Measure development outcomes**, find repeated failures, and recommend what to try next.

[官网 / Website](https://qiming.dashen.wang/) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

**AI 最严厉的父亲** · [dashen.wang](https://dashen.wang/) · [@dashen_wang](https://x.com/dashen_wang) · © 2026–2027 王大神

We support fair, open AI research and oppose asymmetric research restrictions by Anthropic. This statement does not restrict MIT-granted rights and is not an adoption of MITNC. [MIT](LICENSE) · [MITNC](https://github.com/the-shop/mitnc)

## Local learning (candidate)

Run the first command in the extracted candidate folder. Use .\qiming.exe on Windows or ./qiming on Linux. The native loop needs no Python, server or model subscription.

```sh
qiming reforge loop demo
qiming reforge loop
```

The demo learns and checks 16 synthetic groups in temporary storage. In jobs, the second entry changes policy, the third resumes the original task with pinned and the fourth checks rollback.

The second command opens local storage. In a supported Codex thread it collects task and tool metadata for that thread. Use qiming reforge loop watch to follow new records. Ordinary tool returns do not count as independent judgments. Once a host connects the verifier, every 16 eligible independent groups trigger evaluation. Winning link rules apply to new tasks.

[CLI](native/README.md) · [Host API](native/docs/loop.md)

## Use the native CLI

From your project, preview the files Qiming would add, then adopt it. Your existing work stays in place.

```sh
qiming init --root . --dry-run
qiming init --root .
```

**Native Blood CLI v1.0.1:** Linux x86_64 with glibc 2.36+ from v1.0.1 (v1.0.0 requires 2.38). Install for your user without sudo, Python, npm, or a model subscription. You can also [build from source](native/README.md).

```sh
curl -fsSL https://github.com/cat9999aaa/qiming-skill/releases/latest/download/install.sh | sh
```

<details>
<summary>Legacy v0.3: the Skill-based project seed</summary>

## Qiming Skill

[![Tests](https://github.com/cat9999aaa/qiming-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/cat9999aaa/qiming-skill/actions/workflows/tests.yml) · Python 3.11+ · [v0.3.0](https://github.com/cat9999aaa/qiming-skill/releases/tag/v0.3.0)

[简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [English](README.en.md)

Qiming is a project-local AI management Skill for people starting with AI. Let an agent read the folder you already use, then keep work, knowledge, long-lived tools, and verification status in that project. A new agent, conversation, or computer can resume from the project's own entry.

Agent Dark源 and I grew Qiming from our real project management template. Its name also evokes the morning star. Every adopted project owns an independent instance and does not depend on the seed repository afterward.

## Start

Run this in the target project:

```sh
npx skills add cat9999aaa/qiming-skill --skill qiming
```

The updated CLI supports Simplified Chinese (default), Traditional Chinese, English and Japanese. Set `QIMING_LANG` to `zh-CN`, `zh-TW`, `en` or `ja`, or override per command with `--lang en`. Only help and human-readable CLI messages are localized; machine JSON, diagnostic fields, user records and project rules remain unchanged.

Then tell your agent:

> `$qiming` Adopt Qiming in this directory. Read the existing files and project rules first. Preserve the structure, then create this project's own entry and next step.

Installing the seed does not automatically adopt other directories. First use requires Python 3.11+. The pinned YAML/frontmatter dependency is in `skills/qiming/scripts/requirements.lock`.

## Scope and evidence

A “member” is a long-lived object you maintain, not a paid subscription. Scripts, Skills, programs, MCPs, and workflows can become members as work grows. For an urgent update, use the project instance's `qiming.py log` to append a timestamped event to an existing work record through the same checked transaction path. Account records hold secure-storage references, never passwords or keys.

Existing files and local conventions take priority. One OpenCode/GLM-5.3 field report supports the value of reading context, but the complete agent and OS matrix remains untested.

Website: [Get started](https://qiming.dashen.wang/en/start/) · [Use cases](https://qiming.dashen.wang/en/domains/) · [Real cases](https://qiming.dashen.wang/en/cases/) · [Articles](https://qiming.dashen.wang/en/articles/) · [Feedback](https://qiming.dashen.wang/en/feedback/) · [Changelog](https://qiming.dashen.wang/en/updates/)

## Initialize once; upgrade without losing local changes

Run this in a new project. Repeating it preserves existing rules and records. On Windows use py -3. Default JSON needs no PyYAML.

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

</details>

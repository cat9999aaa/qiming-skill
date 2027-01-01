<div align="center">

<img src="assets/banner.svg" alt="Approval Debt" width="100%">

# Reforge · Approval Debt toolkit

**Ship the work, not the bureaucracy.**

[简体中文](README.md) · [繁體中文](README.zh-TW.md) · **English** · [日本語](README.ja.md)

</div>

CLI help supports Simplified Chinese (default), Traditional Chinese, English and Japanese. Put `--lang zh-CN|zh-TW|en|ja` before other arguments, or set `QIMING_LANG`. Machine-readable JSON stays unchanged. Native comparator: `./native/reforge --lang en --help`.

Approval Debt is a continuously maintained toolkit for autonomous engineering teams. It helps identify repeated local workflow approvals, duplicated context and testing, pointless handoffs, and unrequested architecture. It does not grant permissions or replace provider/host security controls.

## Quick start

```bash
python audit.py examples/events.jsonl
python -m unittest discover -s tests -v
python orca_workflow.py --help
```

| Component | Purpose |
|---|---|
| [Reforge](native/README.md) | Native Blood comparator + [external learning loop](rsi.py) and held-out evaluator; [integration guide](docs/rsi.md) |
| [AGENTS.md](AGENTS.md) | Compact, outcome-focused project rules |
| [Skill](skills/approval-debt/SKILL.md) | Evidence-first workflow review |
| [Audit CLI](audit.py) | Read-only analysis of classified events |
| [Observer](hooks/observe.py) | Validate metadata without approving actions |
| [MCP server](mcp_server.py) | Optional read-only audit tool |
| [Orca adapter](orca_workflow.py) | Targeted execution mode, direct chat, correlated wait |
| [Three-harness guide](docs/integrations.md) | Orca, Codex, OpenCode 2 |
| [Communication guide](docs/communication.md) | Direct, group, cross-framework, durable routes |
| [Daily log](daily/2027-01-02.md) | Cases and rule deltas |

Install the optional MCP SDK with `python -m pip install -r requirements-mcp.txt`; run `python tests/mcp_smoke.py`, then configure your client with `python /absolute/path/mcp_server.py` using stdio.

Supplement your existing policies rather than replacing them. Keep observer input to opaque task/scope IDs, event kind and elapsed minutes. Never feed it credentials, private prompts, raw tool payloads or sensitive business data. The audit returns review leads, not permission decisions.

Every daily review promotes only evidence-based improvements. Remove or replace redundant local rules instead of accumulating exceptions. If nothing changed, say so.

MIT · [Changelog](CHANGELOG.md)

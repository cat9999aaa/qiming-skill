# Qiming 1.0 evidence roadmap

This is a release-candidate roadmap, not a stable release announcement.

## Current baseline & first experiment

- Preview 0.3.0, baseline commit 6c5c5a1b6f3a23b8b6534fa40e81d91f4ad8c47e.
- Fresh synthetic workspace, Linux, Python 3.12: generated AGENTS.md + START.md + conventions.md + local SKILL.md total 5,751 bytes; lean candidate 2,880 bytes (-49.9%). Bytes are not tokens or inference latency. Baseline 233 test cases pass; candidate 235 pass, including two tests for the new behavior. The single init timings are not a statistically valid speed comparison.
- The source already has project-owned state, fingerprints, transactions, recovery, search, upgrade preview and knowledge review dates. The missing element is feedback on the utility and lifecycle of constraints, not another large prompt.
- Initial audit is read-only: exact text redundancy, structured-key conflicts, expiry and evidence omissions. It makes no semantic or performance claims and never silently removes user-authored rules.

## Three decisions

- Preserve durable project design principles; retire irrelevant or contradicted preferences rather than adding absolute rules.
- Define measurable project goals; validate actual task outcomes against the same baseline.
- Empirically test new rules, alternatives and capability additions; maintain failed attempts and revisit when circumstances change.

Reference: [Lauren Tan](https://x.com/poteto/status/2137630422595231887), [OpenAI guidance](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra), [Anthropic context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents), [AGENTS.md empirical study](https://arxiv.org/abs/2602.11988). The reported effects in these sources are not Qiming results.

## Multi-model race

Use isolated worktrees and fixed task fixtures drawn from representative real engineering workflows. Never expose private project information in this public repo. Compare four conditions: no Qiming (control), v0.3, lean Qiming, lean + principles/goals/empirical research. After a Blood implementation, add the equivalent Blood-backed candidate. Keep model, task, checkout SHA, tools, budgets and acceptance checks constant per comparison. Run multiple repetitions per model/task, stronger and lighter models measured separately. Collect actual outcome pass rate, wall time, reported token usage where available, unnecessary interventions, invalid persistent restrictions and recovery after model/session change. No invented metrics: unknown means unmeasured. A failed run is a result, not a reason to change the acceptance test.

## Blood rewrite and events

Evaluate the official [Blood language](https://github.com/anomalyco/blood) in a pinned isolated toolchain. Its current pre-alpha status makes compatibility and cross-platform test evidence essential. Port a small pure rule-audit or state-transition module first, with parity against Python and explicit error handling. Only migrate the rest after proving compatibility with existing project data, recovery, and host entry points. Avoid changing unrelated project behavior during migration. Retain Python compatibility until the Blood implementation meets the same tests.

Assess host events as optional adapters, not mandatory extra hooks: user changes (task scope vs durable preference), relevant tool result, completed/interrupted task, and session resume. Prefer no-op/cheap deterministic handling when there is no new state. Do not infer authorization from arbitrary text or elevate temporary user feedback to a permanent prohibition. Evaluate the latency and reliability cost of callbacks before selecting a mechanism. [Claude Code hooks](https://code.claude.com/docs/en/hooks), [Codex plugin lifecycle hooks](https://developers.openai.com/plugins/build/plugins), [OpenCode V2 plugin migration](https://opencode.ai/docs/build/plugins/migrate-v1/).

## Formal release gates

Parity with prior supported state and recovery tests, existing-project upgrade and rollback safety, cross-platform validation, practical multi-model task/outcome evidence, reproducible installation, and source-to-release traceability. Preserve existing public routes and documentation; evaluate a dark crimson, blood-drop visual direction through actual mobile and desktop previews. Do not label a preview stable before the evidence is complete.

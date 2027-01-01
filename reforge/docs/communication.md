# Direct communication / 最短通信链路

## Principle
One task, one directly accountable worker, one correlated result. Don't confuse a message receipt with completion.

```mermaid
flowchart LR
  A[Coordinator] -->|task + correlation ID| B[Target worker]
  B -->|result + same ID| A
  B -. progress summary .-> G[Team group]
  B -->|tool request| M[MCP tools]
```

| Scenario | Start here | Why |
| --- | --- | --- |
| Same Orca or paired host | Native orchestration mail to exact agent | No additional Run required for ordinary messages |
| Team briefing | Native group and targeted mentions | One announcement, direct responses from members |
| Different Agent frameworks | A2A 1.0 direct task interface | Task lifecycle, streaming, asynchronous callbacks |
| Shared functional capabilities | MCP tools/resources | Share tools without a new message relay |
| Need durable offline work delivery | Existing queue first; NATS JetStream if missing | Acknowledged consumption and redelivery |

## Orca specifics
The documented `orca orchestration send --to <target> --subject <topic> --body <message>` is for ordinary mail, not proof of execution. Terminal workers read mail via the native check mechanism; chat sessions can receive it directly. Native group posting originates on the hosting computer for groups with paired remote members. Verify the installed version and supported target handles before testing.

For structured chat agents, recent Orca versions also expose `orca agent send` and `orca agent wait <request-id>`. The latter reports whether the correlated turn finished successfully; inspect the actual reply for task evidence. Check the installed CLI version before using these commands. Use the native request ID rather than sending duplicate recovery messages.

Use a tracked worker dispatch when durable task ownership, explicit completion, or dependencies are needed; a short self-contained request should not require creating a separate workflow. Orca's default Worker configuration can add an unnecessary handoff if every small task is automatically delegated. Preserve parallel workers when the work is genuinely independent.

## Configuration as code
Orca documents a gradually rolling-out `~/.orca/settings.json` for portable preferences with hot reload; it does not manage credentials, permission settings or experimental configuration. `orca bot set` supports model and reasoning-effort changes. Installed Orca 1.4.326 help also lists `--code-work self|workers|default` and `--questions chat|needs-you|default`. For short authorized tasks choose direct self-execution; reserve workers for genuinely independent work. Question routing is only a presentation/workflow preference, not approval. These switches are version- and authorization-dependent. Use documented keys and installed-version help; preserve local user settings and do not alter an active runtime database.

## Minimal measurement
Use a harmless synthetic correlation ID; measure sender timestamp, receipt, first response and result. One confirmation per distinct outcome, not per intermediate step. Compare direct delivery with existing group/queue mechanisms across real devices, including temporary disconnect. Keep unacknowledged messages distinct from failed tasks. Never infer an agent performed work merely because its message was stored.

These are researched candidates, not benchmark results. Do not publish private infrastructure inventory or raw messages. Use real measurements before claiming latency savings.

## Primary documentation
- [Orca orchestration](https://orca.dev/docs/cli/orchestration)
- [Orca CLI reference](https://orca.dev/docs/cli/reference)
- [Orca settings reference](https://orca.dev/docs/settings)
- [Orca groups and bots](https://orca.dev/docs/bots)
- [A2A 1.0](https://a2a-protocol.org/v1.0.0/specification/)
- [MCP 2026-07-28 architecture](https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture)
- [NATS JetStream](https://docs.nats.io/concepts/jetstream)

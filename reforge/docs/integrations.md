# Native adapters / 三端接入

| Harness | Guidance | Programmatic action | Result |
|---|---|---|---|
| Orca | Bot persona and project AGENTS | `bot set`, `agent send` | `agent wait` on same host and request |
| Codex | AGENTS and portable Skill | `codex exec`, SDK, app-server | JSON/stream events and actual turn result |
| OpenCode 2 | `instructions` + same Skill | V2 SDK session methods | Generated client event streams |

## Orca

Installed 1.4.326 supports the targeted `--code-work self|workers|default` switch, `agent send` and `agent wait`. The wrapper does not install or start Orca, guess bot names, change privileges, or resend messages. Existing tasks and host permissions remain authoritative.

```bash
python orca_workflow.py --help
python orca_workflow.py profile --bot 'example-admin' --mode self
python orca_workflow.py send --session SESSION_ID --environment HOST_ID --text 'Synthetic correlation TEST-01; acknowledge it'
python orca_workflow.py wait --request RETURNED_REQUEST_ID --environment HOST_ID --timeout 60
```

Use `--binary orca-ide` before the subcommand on Linux outside the native Orca terminal. A paired **client** directory is not a paired **server** write capability. For a remote bot use its documented owner-authorized host interface. Only apply the per-bot profile to identified roles; do not mass-change workers. Read the actual CLI output; a received message and completed turn are distinct.

## Codex

Read [config reference](https://developers.openai.com/codex/config-reference), [SDK](https://learn.chatgpt.com/docs/codex-sdk), [App Server](https://learn.chatgpt.com/docs/app-server), and [Hooks](https://learn.chatgpt.com/docs/hooks).
The example TOML is a merge fragment for a supported, dedicated development profile, not a replacement global config. Codex's app server exposes JSON-RPC configuration read/write and streamed turn events; its old MCP server command was removed. Use the same shared Skill/AGENTS and existing permissions. New local/plugin hooks require the host's trust process; the generic metadata observer is not an automatic approval handler.

## OpenCode 2

Merge [opencode2.example.json](../adapters/opencode2.example.json) into the appropriate V2 configuration only when the AGENTS.md resolves to the intended project instructions. Keep agent models, existing permission rules and provider configuration intact. Check the config with `opencode debug config --standalone` where supported. For app integration use the released [V2 SDK](https://opencode.ai/docs/build/sdk) and [V2 server plugin hooks](https://opencode.ai/docs/build/plugins/server/), not V1 plugin code. The V2 API and schema should be read for the actual installed version.

## Verification scope

The Python command adapter is tested for exact CLI argument construction; Orca commands were verified in installed-version help. The CLI/MCP audit tool is executable without Orca or a model. Cross-host live behavior depends on the actual caller/target's access and session state. The adapter does not claim to have installed or executed a model on every host.

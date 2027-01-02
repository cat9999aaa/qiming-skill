# Keep AGENTS.md, CLAUDE.md and GEMINI.md in sync

## Find one rule that changes

Say the project now runs `npm run check` instead of `npm test`. Three copied setup guides give an agent three chances to find the old command. Keep the shared instruction in `AGENTS.md`. Leave host-specific notes in their existing files.

## Preview the references

From the project directory, inspect the plan without writing files.

```
qiming init --root . --entry all --dry-run
```

After checking the plan and your write permissions, omit `--dry-run` to apply it. Review the diff. The managed region of `CLAUDE.md` points to `@AGENTS.md`. The one in `GEMINI.md` points to `@./AGENTS.md`. Check that handwritten notes survived, including any older instructions that need reconciliation.

## Catch context drift

Start a fresh session in each host. Ask it to identify the test command and its source without running anything. If a host still names the old command, check for nearer instructions and confirm that this host reads those references. A file on disk cannot prove what the host loaded.

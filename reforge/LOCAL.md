# Local task policies · candidate

The native engine executes a bounded integer program for thread links. This
optional Python 3.11+ host uses only the standard library. Use the **matching
candidate checkout** and native build. A standalone stable executable does
not contain this Python package.

## First run

From a complete candidate bundle, run `python -m reforge.loop demo`. For a
source build, first follow [the native build guide](../native/README.md).
Leave the binary in `native/build` or pass `--exe PATH`. The demo discards its
temporary directory. It proves task binding and rollback on synthetic traffic.
It does not train on your account.

## Connect once at the trusted host boundary

Use a stable, private scope per project and task family. Feed **sanitized**
callbacks, never entire chat exports, headers, secrets, or raw tool responses.
The example assumes a host that has already checked the sender and task scope.
Only an independently observed thread receipt may set the expected parent.

```python
from contextlib import closing
from reforge.loop import Host, Client

client = Client("codex")  # machine, model and plan may be supplied by the host
with closing(Host("./qiming", "notes")) as h:
    result = h.event(client, dict(turn_id="job1", call_id="m1", kind="input",
        subject="Re: Notes", text="Review", context=[dict(id="r1", subject="Notes")]))
    print(result["policy"], result["load"], result["answer"]["link"])
    h.event(client, dict(turn_id="job1", call_id="t1", kind="tool", step="render",
        action="render", exitCode=0, elapsed_ms=81, evidence="file1"))
    # Only from the trusted verifier's separate callback
    h.verify(client, "job1", "m1", group="thread1", expected="r1", evidence="receipt1")
```

On Windows use `./qiming.exe`. Use `task_id` for a persistent job spanning
multiple turns. Otherwise supply the ID pair shown below. Keep the same
machine alias, client and task throughout a job. A client switch creates a
separate job. Use a distinct event ID per callback and a stable logical step
per operation. Missing model, plan, measured duration and feedback stay unknown.

| Client | Job | Event |
| --- | --- | --- |
| codex | turn_id | call_id |
| opencode | sessionID | messageID |
| orca | taskId | eventId |

For non-Python hosts connect two private JSONL pipes to
`python -m reforge.loop run --client codex --scope notes` (event dictionaries)
and `python -m reforge.loop verify --client codex --scope notes`
(receipts with task, uid, group, expected and evidence). Never expose the second
pipe to the assistant. A host without hooks can invoke these at dispatch and at
verification. Nothing here installs global hooks, grants authority or watches
other clients. The host owns input redaction, trustworthy grouping and evidence.
A successful tool process alone cannot certify delivery.

- Input context is an ordered array of root IDs and subjects. Include sender
  and recipient on both sides for directional evidence. An empty expected ID
  means independently verified absence of a parent.
- Report a tool's step, action, exitCode, status, elapsed_ms, rework count,
  checkpoint and evidence when known. Use missing for a required input.
  For transient failures, `h.resume(client, task, step)` returns backoff,
  resume with the checkpoint, or deduplicate after a proven success.
  `h.measured(client, event, callback)` times an already-authorized local
  callback and reserves the step before invoking it. Return a mapping of
  outcome fields. An interrupted attempt stays reserved for reconciliation.
  Only the host can authorize new work. No background retries.
- For delivery report artifact, received, accepted and evidence. Publication
  also requires action publish, linked and indexed. Feedback is one of adopt,
  edit, reject or abandon. These observations support diagnosis. Only verified
  link outcomes can train the current program.

## Storage and recovery

One local directory (default `~/.qiming/refinement`, override with `--home`)
contains the SQLite inbox, task pins, engine and policy digests, tool outcomes,
verified samples and an atomic active pointer per scope. Keep the directory
and binary under the trusted user's control on a local disk outside repositories.
Hashes detect corruption and incompatible engines. They cannot authenticate
an adversary able to replace the entire store or host.

The verifier reserves 16 independent groups before searching in `distill/`.
One example per job, group, root and input is eligible. The first eight drive
search with development error frequencies. The remaining eight are sealed
for paired validation. Both splits must contain links and non-links. Require a
strict gain on the held groups with no regressions or new false links on either
split. Before activation the host also checks explicit replies, ambiguous
ties and each reserved batch's development cases. This extra veto never
trains on a held group. A late result cannot overwrite a newer epoch. A failed or interrupted
experiment keeps its reservation. Future receipts can form a new batch.
No model, outside service or manual experiment path is required.

The active pack binds the weights, development priorities, receipt, scope and
engine digest. Each new task checks it. Existing jobs keep their original pack.
A damaged active pack can fall back to the last verified parent on a new job.
A damaged pinned pack stops the affected job. `python -m reforge.loop status`
reports the active digests. `python -m reforge.loop rollback` restores the
previous pack for future jobs. Pass the same scope and home as the client.

The local forum receives allowlisted, content-addressed summaries. A host
may call `h.mirror(path)` for an optional separate mounted board. It is
one-way. Never share the database, raw experiment files or trusted pointers.
There is no remote policy import. Host changes and new native features still
require software updates.

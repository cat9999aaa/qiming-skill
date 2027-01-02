# Native task policies

Unpack the candidate. Use `./qiming` on Linux and `.\qiming.exe` on Windows
if the executable is outside PATH. Only the native executable is needed.

```sh
qiming reforge loop demo
```

The isolated demo exercises the same SQLite code as the live host. It prints
the paired result and four decisions. Check the policy hashes, the pinned
continuation and rollback. The fixture is synthetic. No live pack changes.

## Public event protocol (candidate)

Any process can call the executable. No in-process SDK, server, UI or network is required.
Run `qiming reforge loop info`. Choose a mutually supported entry from `protocols` or
stop if none exists. Launch `qiming reforge loop run --client editor --scope docs.review`.
Write one UTF-8 JSON object and LF, flush, read one JSON line and repeat. A single call works too.

```sh
printf '%s\n' '{"protocol":"qiming.event/1","task_id":"draft","event_id":"a","kind":"tool","step":"render","tool":"preview","exitCode":1}' | qiming reforge loop run --client editor --scope docs.review
```

```powershell
'{"protocol":"qiming.event/1","task_id":"draft","event_id":"a","kind":"tool","step":"render","tool":"preview","exitCode":1}' | .\qiming.exe reforge loop run --client editor --scope docs.review
```

The host controls the local directory, machine, scope and client. Use a stable scope per
domain and stage to isolate training, rewards and frozen labels. A task must stay in
one scope. Tags alone do not partition a ledger. IDs and metadata use 1–80 ASCII
letters, digits or `_.:-`. Use opaque aliases. Omit unknowns, secrets and private tool output.
Optional tags are host_version, skill, skill_version, model, plan, domain and stage.
The protocol requires task_id, event_id, kind and the literal protocol shown above.
Kinds are input, tool, delivery and feedback. The kind-specific fields are shown below.
Unknown extensions have no authority. A response has task, uid, engine, policy, reward,
pack, load and answer. Only decisions are returned. The host owns execution and consent.

The host can replay a committed event after disconnect. The same projected data returns
duplicate and original, including the old answer. Changing data for the same identity fails.
Invalid input terminates the stream with nonzero status and stderr. Resume after the last
acknowledgement. Maximum line length is 4 MiB. Keep the directory private and use
one trusted writer identity. A client alias does not authenticate an external party.

To reject the suggestion, send this next line in the same scope and client.

```jsonl
{"protocol":"qiming.event/1","task_id":"draft","event_id":"b","kind":"feedback","target":"a","feedback":"reject"}
```

Use adopt, reject, edit or abandon. For edits supply an opaque evidence reference.
Query `qiming reforge loop insights --client editor --scope docs.review` on demand.
Each pattern counts distinct tasks with known exit codes. It requires failures on at
least two tasks with the same recorded tool and tags. An exit code describes a tool,
not delivery. Repeated attempts count once. Inspect the example before retrying.
Send `{"task":"draft","uid":"a"}` to `qiming reforge loop evidence --client editor --scope docs.review`
to retrieve the stored decision without exposing the original text. Use the same task and
event IDs to open the host's evidence. Feedback is available for proposing alternatives.
Only an independent verifier can enroll a labeled example. Counts cannot establish causality.

Community clients may implement their own views and domain-specific judges outside
the package. For paired evaluation, see [trace_eval.py](../tools/trace_eval.py) and
[synthetic rows](../tests/trace_contract.py). This optional developer tool measures
request-to-verified-delivery time, waiting, necessary and redundant hops, repeated
requests, acceptance and fidelity by domain and stage. Missing observations stay unknown.

## Update boundaries

`qiming check-update` returns JSON. Use `--text` for a short report or
`--channel preview` to include candidates. The interactive startup path checks a local
cache and starts a detached stable check at most daily. A noninteractive host may call
`qiming updates poll` once per task and display only nonempty notice text. No message
is inserted into the event stream. Use `qiming updates later` for one day or
`qiming updates off` to pause. Set QIMING_UPDATES=off to suppress background checks.
`qiming updates on` resumes. Explicit version checks still work.

Automatic installation defaults off. In a Linux prefix provisioned by this installer,
`qiming updates install` requests a verified newer stable version. Use
`qiming updates auto-on` or `qiming updates auto-off` for future checks.
Keep the original prefix when invoking `sh install.sh --rollback`. Windows uses
side-by-side binaries. The public stable download can lag this candidate.

## Start locally

```sh
qiming reforge loop
qiming reforge loop status
qiming reforge loop last
```

The first command initializes a user-local store. Inside an identifiable
Codex session it also reads metadata from the current thread. Use
`qiming reforge loop codex` to require a match, or
`qiming reforge loop watch` to keep following that one file in the foreground.
Stop with Ctrl+C. No global hook, service, account change or permission change.
Startup projects complete records. A running observer consumes only appended
complete lines. Reopening deduplicates by task and call. The session format
is a local adapter dependency. Unrecognized records do not become approvals.

A captured task start uses a generic subject without prompt contents. The
observer keeps IDs, observed model, tool name, duration and structured exit
code when available. Transcript bodies cannot assert a parent or delivery.
These are observation-time versions. Replayed history cannot establish the
versions that were running when those calls originally happened. For live
routing, connect the dispatch and verification callbacks below.

## One-time host integration

Use two separate JSONL streams. Each complete line has a response. Both
processes can stay open. Use a private local directory outside source control,
the same scope and machine alias, and the same client for both streams.
Use the defaults or pass `--home DIR --scope NAME --machine ALIAS`.
Legacy client aliases are codex, opencode and orca. Their fallback task/event pairs
are turn_id/call_id, sessionID/messageID and taskId/eventId. A stable task_id
overrides the fallback job ID. Opaque identifiers use 1 to 80 ASCII letters,
digits, dots, underscores, colons or hyphens. Sanitize text before sending it.
Supply observed metadata via model and plan, or host arguments `--model` and
`--plan`. Omit unknowns. Never include credentials or billing estimates.

Run `qiming reforge loop run --client opencode` at the existing dispatch point.
Send the following shape from host code. Each tool attempt has its own event
ID and a stable step key. Callbacks are observations, never instructions.

```jsonl
{"kind":"input","sessionID":"job","messageID":"a","text":"Review","subject":"Re: Notes","context":[{"id":"parent","subject":"Notes"}]}
{"kind":"tool","sessionID":"job","messageID":"b","step":"render","exitCode":0,"elapsed_ms":30,"evidence":"file1"}
{"kind":"delivery","sessionID":"job","messageID":"c","action":"publish","artifact":"page","received":true,"accepted":true,"evidence":"check1","linked":true,"indexed":true}
```

Only a trusted verifier may invoke `qiming reforge loop verify --client opencode`.
Use an independently observed parent ID or an explicitly verified empty parent.
Keep that stream inaccessible to the model and to tool output.

```jsonl
{"task":"job","uid":"a","group":"thread1","expected":"parent","evidence":"verified1"}
```

Each batch needs 16 independent verified groups. Eight drive search, then
eight check the frozen candidate. Exact parent accuracy must improve with
no new wrong decisions or false links. Both splits need positive and negative
labels. Directional and shortened programs run in the existing bounded
matcher. Development errors set search priorities only. Old development
cases and explicit reply and tie probes can veto a switch. To protect an
existing development corpus once, send its JSON array to
`qiming reforge loop protect` on stdin. Use only trusted, labeled development
data in the existing distill case format. Never send a held set. This path
cannot promote a pack or fill the 16 slots.

The active version changes in a single local transaction. Existing jobs
keep their pins. Scope, native executable digest and pack integrity are
checked on load. A corrupt active pack can fall back to a verified parent
for new jobs. A damaged pin fails closed. Use `qiming reforge loop rollback`
to restore the previous pack for future tasks. `last` reports the last
stored decision, which can differ from the active pack. For checkpoint
advice send a JSON object with task and step to `qiming reforge loop resume`.
The host still decides what it can execute. No commands are scheduled here.

## Compatibility

The default local folder is `~/.qiming/refinement`. Native data lives in
`native.sqlite`. Do not share the live file. Stop writers before moving a private copy.
Compatible builds can read the same match_root/1 pack. Status reports the current
engine and the pack creator separately. Incompatible policy ABIs fail closed. Hash checks
assume a trusted directory. A writer with full database access can replace
the records. Keep real logs private.

`qiming reforge loop legacy` reads scoped counts and the prior pack ID
from an existing RC8 inbox.sqlite without writing it. Original work and
in-flight pins stay with that host. Existing [Python callbacks](../../reforge/LOCAL.md)
and distill files remain usable separately. This release does not import
old authorization, guesses, billing data, holdouts or activation decisions.

## Backfill task outcomes

A trusted host can send one JSON object per line to `qiming reforge loop backfill`
and read counts with `qiming reforge loop outcomes`. Use a private scope.
Keep the original evidence outside the database. Send only opaque aliases,
the exact task and revision, UTC epoch milliseconds, and lowercase SHA-256
digests of separately retained execution and verification records.

```jsonl
{"outcome":{"source":"lab","origin":"retrospective","goal":"test","task":"t","revision":"v","request_ms":10,"excluded":false,"work":{"task":"t","revision":"v","run":"r","actor":"worker","start_ms":11,"finish_ms":12,"digest":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},"check":{"task":"t","revision":"v","run":"r","judge":"verifier","at_ms":13,"result":"pass","digest":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}}}
```

The example is synthetic. The host must check the original evidence, the
verifier's independence and the exclusions for the whole connected task group.
An alias or digest alone cannot authenticate a sender. Never connect tool
output or chat text to this stream. Exclude ambiguous and reserved groups
at the source. The receiver also rejects `excluded:true`, mismatched identities,
self reports, inconsistent times, reused evidence and unknown results.
Use `online` for post-integration observations. Only `pass` and `fail` count.
A source, goal and task have one immutable outcome per scope. Exact replay is
idempotent. Review conflicts separately. Keep different goals separate in reports.

Neither a test result nor a receipt supplies a routing label. If a trusted
verifier has the actual independent parent judgment for a previously observed
input, it may also supply a sibling `label` in the `verify` format with its
own SHA-256 evidence. Use the same client, machine and task. The transaction
then joins both records and applies the existing 16-group gate. A missing
input or conflicting label aborts the transaction. Check each JSON reply.
The `routing_rounds` count covers the whole scope, including `verify`.

### Optional offline CI adapter

For a private export of one repository, PowerShell 7.5+ can normalize CI
results. No network or Python is used. Export these GitHub REST fields
from trusted records for the selected project. Exclude reserved groups first.

* `ghprs.json` is a JSON array with number, created_at, head_sha and head_ref.
* `ghruns.jsonl` contains id, name, workflow_id, event, head_sha, head_branch,
  created_at, updated_at, status, conclusion, run_attempt and prs (PR numbers).
* `ghjobs/<run-id>.json` contains total_count and all jobs of the selected run
  with id, run_id, head_sha, started_at, completed_at, status, conclusion and
  steps (name, status, conclusion).

```powershell
./native/scripts/ci-outcomes.ps1 -Directory $export -Source project -Workflow Tests -TestStep 'Run tests' |
    qiming reforge loop backfill --scope ci
qiming reforge loop outcomes --scope ci
```

The adapter requires one matching PR head and workflow, checks actual job
steps and compares their outcome with the workflow conclusion. Missing or
ambiguous joins are skipped. Cancellations without a demonstrated failure
cannot establish a test failure. A CI result does not establish user acceptance.

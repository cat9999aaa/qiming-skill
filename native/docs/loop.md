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

## Task boundaries on Windows

The optional [PowerShell 7.5+ adapter](../scripts/boundary.ps1) takes one legacy
Codex callback on stdin and returns one JSON response. The host provides
absolute, disjoint paths on a local disk. It provisions an immutable
`<sha256>/qiming.exe` for each verified release and atomically replaces
`approved.json` in its trusted catalog. Its shape is
`{"initial":"1.2.0-rc.1","releases":[{"version":"1.2.0-rc.1","sha256":"<64 lowercase hex>"}]}`.
Keep previous versions approved while tasks use them. Do not grant the
producer write access to the catalog or adapter state. The initial selection
is the host's existing installation. Its channel can differ from the update channel.

```powershell
'{"task_id":"draft","call_id":"a","kind":"input","text":"Review"}' |
  ./native/scripts/boundary.ps1 -Catalog $trusted -State $private
```

The host may opt into `-AutoUpdate` and separately `-Channel preview`.
No remote fetch or global installation occurs. The next new task sees the
approved update after fingerprint, version and startup checks. Inspect
`version`, `change`, `reason`, `event.engine`, `event.policy` and `event.load`.
A damaged active binary can fall back to its previous approved version for
new work. Continuations fail closed if their binary is missing. On an ambiguous
acknowledgement, keep both IDs for an idempotent replay. Test with
`./native/tests/boundary_contract.ps1 $older $newer` on compatible preview builds.

## Measuring the path to a usable result

Wire the optional [host projection](../tools/task_trace.py) into the existing
event exporter. Reuse the original opaque task ID, revision digest and the
source clock. Map a unique run and event ID, never prompts or credentials.
Emit request, handoff, queue, start, retry, repeat and finish where observed.
Only claim complete coverage for kinds the host actually tracks. Keep the
independent judgment stream separate. See [the executable fixture](../tests/trace_contract.py).

```sh
python native/tools/task_trace.py "$events" > "$traces"
python native/tools/trace_eval.py "$traces" --judgments "$reviews" --sha256 "$review_digest"
```

Report failures, missing observations and coverage alongside `strict_pairs`.
Only `strict_delivery_delta_ms` compares independently accepted and faithful
deliveries with known matching conditions. Negative differences mean earlier
delivery on this subset. Compare within one difficulty, domain, model, plan,
runner, stage and original request. Keep quality and feedback visible even when
latency improves. The [CI adapter](../tools/ci_trace.py) measures installation
from dispatch through the separate verification job. Commit counts describe
workload. They cannot establish a user benefit.

[Polling experiments](../tools/poll_policy.py) are local to one workflow.
Use observation on complete job timestamps from trusted single-attempt
receipts. Mutable workflow update times are unsuitable. Separate unique
revisions chronologically, freeze inputs and baseline, fit on development
only, then call evaluate once on the reserved tail. Keep the old schedule
if the gate fails or provenance is unclear. Replays estimate notification
lag under an ideal clock. Never skip a verdict or infer user delivery.

## Per-release animation check

This is a developer experiment outside the engine and install package. Use
two distinct model IDs with explicit effort settings, independent sessions
and a private output path outside Git. The runner never invokes a model API.
Use a sandboxed, disposable host with a local Chromium and Playwright for Node.
Set EDGE to an installed executable path if needed.

```sh
python native/tools/animation_trial.py prepare "$trial" --previous "$old" --candidate "$new" \
  --pairs 8 --tier "$strong" "$high" --tier "$fast" "$low"
# Record the printed digest as $pin before generation.
node native/tools/render_trial.cjs "$trial/runs" $(cd "$trial/runs" && printf '%s\n' x*)
python native/tools/animation_trial.py blind "$trial" --lock "$pin"
# Run the independent reviewer before grading.
python native/tools/animation_trial.py grade "$trial" --lock "$pin" --evidence "$aggregate"
python native/tools/animation_trial.py release "$aggregate" "$new"
```

Between prepare and render, the trusted host gives each fresh producer only
its request.json and one write of raw.html, with no preview, network, reuse
or repair round. Limit each to 600 seconds. Save timing.json alongside the
output with model, effort, unique anonymous session, duration_ms, sha256 of
the original HTML and observed usage. Keep failures. The reviewer sees only
blind/*.png in order within each work. Write scores.json keyed by its blind
IDs, e.g. `{"p01":{"scores":[3,3,2,2,3,3,4],"note":"..."}}`.
Rate bird recognition, bicycle structure, pose, pedal/wheel sync, fluidity,
composition and rendering from 0 (broken) to 4 (excellent). Sampling can alias
wheel motion. Inspect real playback, browser diagnostics and the seam separately.
The original [SVG exercise](https://simonwillison.net/2024/Oct/25/pelicans-on-a-bicycle/)
inspired this local animated task. Never train on benchmark output or scores.

The grade command returns 2 for insufficient evidence or an unsuccessful test.
A one-sided paired sign test requires p below .05 above a margin of −2/28
against both controls within every tier, at least five pairs and no failed
renders. Report the exact deltas. For a tagged stable build, a trusted
maintainer supplies only the version study aggregate at
`native/releases/<version>.quality.json`. The publish job checks the candidate
binary SHA and recomputes the comparisons. The publisher must authenticate
the original evidence. Build-only runs exercise the contract without
publishing. A synthetic test pass cannot certify visual quality.

Run a **separate** study by replacing `--previous "$old"` with
`--learned "$snapshot/native.sqlite"` and omitting `--evidence`.
The arms are no engine, the current binary with a fresh log and default
policy, and that same binary with a previously promoted policy. Only use a
closed, trusted animation-scope snapshot with independent, real, disjoint
labels. Never expose snapshots to producers. The tool checks the recorded
win and applied pack. It cannot verify human provenance. Zero rounds means
learning was untested. Unchanged decisions cannot establish learning benefits.
No arm receives additional feedback. Changes to feedback or tools require
a new frozen protocol.

## Learn which diagnostic to request first

The RC11 experiment adds one small native policy for two read-only probes.
It has no permission to run programs or approve work. Hosts can use this
without GitHub, network access, Python, a model or an extra service.
Use one private directory and scope per project, workflow and goal.
Only a trusted verifier may supply labels. An authenticated caller owns
the association between a task, both actual observations and their outcome.

```sh
printf '%s\n' '{"task":"0123456789012345678901234567890123456789","signal":1}' |
  qiming reforge loop probe --home "$private" --scope checks
qiming reforge loop probe-status --home "$private" --scope checks
```

Use one opaque 40-hex group ID, e.g. a repository revision. The first
request pins the order for the whole group. Replaying the group with a
different binary signal fails. A new task reads the active policy. A JSON
reply contains first (0 or 1), mask, policy digest and load (loaded or pinned).
Try that source first and retain fallback. A miss never means success.

After independent verification of **both** probes, send one line on
`qiming reforge loop probe-verify --home "$private" --scope checks`
with task, signal, integer winner (0 or 1) and the lowercase 64-hex SHA-256 of
the private evidence. Only enroll groups with exactly one informative source.
Do not turn missing, ambiguous or untrusted evidence into a label.
Identical submissions deduplicate. Reusing evidence or changing a label fails.
The core validates the record and binding. It cannot authenticate the sender.

The two bits in mask select the first probe for each signal. The cold order
starts with source 0. The first eight distinct verified groups
of a round select the lowest first-miss count among four orders that
introduce no new miss. That choice freezes before the next eight labels.
Both halves need both signal classes, both winners and strictly fewer
misses. A regression on any observed case, including history, vetoes the
switch. SQLite saves the counts, pin, evidence digest and round report.
The next new task sees the winner without rebuilding. To reverse a switch
use `qiming reforge loop probe-rollback --home "$private" --scope checks`.
An unfinished round then cannot reactivate the withdrawn order.
This stream is independent of parent matching, authorization and rendering.

### Optional GitHub integration

A trusted host can call [diagnose-job.ps1](../scripts/diagnose-job.ps1)
at a completed failed workflow, using PowerShell 7.5+ and the existing gh
login. Pass authenticated metadata only, never an arbitrary chat or log.
Use one representative job per head and workflow. Prefer the lowest-ID
failure, otherwise the lowest-ID cancellation. Exclude reruns and reserved
groups. Run from the repository root or the extracted archive.

```powershell
./native/scripts/diagnose-job.ps1 -Engine $binary -Directory $private `
  -Repository $repository -Workflow $workflowId -RunId $runId -JobId $job.id `
  -Revision $job.head_sha -Attempt $job.run_attempt -Conclusion $job.conclusion
```

The scope is gha. followed by the workflow ID. Source 0 checks named failed
steps. Source 1 looks for specific runner acquisition or time limit messages
in check annotations. The script returns a short finding, selected order,
fingerprint, elapsed times and any verification receipt. A provisional finding
is advice only. Only one source is consulted on an ordinary first hit after
learning. For the initial order, misses and a deterministic audit sample
(heads ending in 0), both checks run. Only unambiguous pairs enter learning.
Keep provider evidence locally. A host already holding both full responses
should reuse them directly and skip network lookups. This adapter has no
retry, install or publish action. Workflows with different semantics need
a separate scope and an appropriate verifier.

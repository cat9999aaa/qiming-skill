"""Single-machine, task-pinned refinement host. No daemon or network client."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys
import time

from . import distill as d, forum, inbox
from .callbacks import Client, advise, key, project

ABI = "match_root/1"
BATCH = 16
DEFAULT = Path.home() / ".qiming" / "refinement"
SCHEMA = """
CREATE TABLE IF NOT EXISTS packs(hash TEXT PRIMARY KEY, body BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS head(scope TEXT PRIMARY KEY, active TEXT, previous TEXT, epoch INTEGER);
CREATE TABLE IF NOT EXISTS pins(scope TEXT, job TEXT, hash TEXT, PRIMARY KEY(scope,job));
CREATE TABLE IF NOT EXISTS events(
  seq INTEGER PRIMARY KEY, scope TEXT, job TEXT, uid TEXT, at REAL, payload BLOB, result BLOB,
  mirrored INTEGER DEFAULT 0, UNIQUE(scope,job,uid));
CREATE TABLE IF NOT EXISTS steps(scope TEXT, job TEXT, step TEXT, state BLOB,
  PRIMARY KEY(scope,job,step));
CREATE TABLE IF NOT EXISTS attempts(scope TEXT, job TEXT, step TEXT, uid TEXT,
  PRIMARY KEY(scope,job,step), UNIQUE(scope,job,uid));
CREATE TABLE IF NOT EXISTS samples(scope TEXT, job TEXT, uid TEXT, evidence TEXT, sample BLOB,
  PRIMARY KEY(scope,job,uid), UNIQUE(scope,evidence));
CREATE TABLE IF NOT EXISTS regression(scope TEXT, id TEXT, sample BLOB, PRIMARY KEY(scope,id));
CREATE TABLE IF NOT EXISTS seen(scope TEXT, fingerprint TEXT, PRIMARY KEY(scope,fingerprint));
CREATE TABLE IF NOT EXISTS rounds(scope TEXT, id TEXT PRIMARY KEY, status TEXT, result BLOB);
CREATE TABLE IF NOT EXISTS load_failures(scope TEXT, job TEXT, uid TEXT, at REAL, reason TEXT);
CREATE TABLE IF NOT EXISTS switches(scope TEXT, at REAL, old TEXT, new TEXT, reason TEXT);
"""


def ref(obj):
    return d.digest(d.encode(obj))


class Host:
    def __init__(self, exe, scope, home=DEFAULT):
        self.scope = key(scope)
        self.exe = Path(exe).resolve(strict=True)
        self.home = Path(home).resolve()
        if self.home.anchor.startswith("\\\\"):
            raise ValueError("use local storage")
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.engine = d.digest(self.exe.read_bytes())
        self.db = inbox.open_journal(self.home / "inbox.sqlite")
        self.db.executescript(SCHEMA)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if not self.head():
                base = self.store((1, 1, 1), {}, None)
                self.sql("INSERT INTO head VALUES(?,?,NULL,0)", base)

    def close(self):
        self.db.close()

    def sql(self, statement, *args):
        return self.db.execute(statement, (self.scope, *args))

    def head(self):
        return self.sql("SELECT active,previous,epoch FROM head WHERE scope=?").fetchone()

    def store(self, weights, reward, receipt):
        body = d.encode(dict(abi=ABI, scope=self.scope, engine=self.engine,
                             weights=d.checked(weights), reward=reward, receipt=receipt))
        sha = d.digest(body)
        self.db.execute("INSERT OR IGNORE INTO packs VALUES(?,?)", (sha, body))
        self.load(sha)
        return sha

    def load(self, sha):
        row = self.db.execute("SELECT body FROM packs WHERE hash=?", (sha,)).fetchone()
        if not row or d.digest(row[0]) != sha:
            raise ValueError("damaged policy")
        pack = json.loads(row[0])
        if (pack["abi"], pack["scope"], pack["engine"]) != (ABI, self.scope, self.engine):
            raise ValueError("incompatible policy")
        d.checked(pack["weights"])
        return pack

    def switch(self, new, reason):
        old, _, epoch = self.head()
        self.load(new)
        self.sql("INSERT INTO switches VALUES(?,?,?,?,?)", time.time(), old, new, reason)
        self.db.execute("UPDATE head SET active=?, previous=?, epoch=? WHERE scope=?",
                        (new, old if reason == "won" else None, epoch + 1, self.scope))

    def rollback(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.switch(self.head()[1], "rollback")

    def bind(self, job):
        if d.digest(self.exe.read_bytes()) != self.engine:
            raise ValueError("engine changed")
        pin = self.sql("SELECT hash FROM pins WHERE scope=? AND job=?", job).fetchone()
        if pin:
            return pin[0], self.load(pin[0]), "pinned"
        sha, parent, _ = self.head()
        status = "loaded"
        try:
            pack = self.load(sha)
        except ValueError:
            if not parent:
                raise
            self.switch(parent, "fallback")
            sha, pack, status = parent, self.load(parent), "fallback"
        self.sql("INSERT INTO pins VALUES(?,?,?)", job, sha)
        return sha, pack, status

    def event(self, client, data, *, _binding=None):
        meta, job_id, uid = client.event(data)
        job = ref([key(client.machine), client.runner, job_id])
        kind, row = data["kind"], project(data)
        for field in (client.model, client.plan):
            if field is not None:
                key(field)
        payload = json.dumps(dict(client=meta, task=job_id, kind=kind, data=row),
                             sort_keys=True, allow_nan=False).encode()
        started = time.perf_counter_ns()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            old = self.sql("SELECT payload,result FROM events WHERE scope=? AND job=? AND uid=?",
                           job, uid).fetchone()
            if old:
                if old[0] != payload:
                    raise ValueError("conflicting callback")
                return dict(json.loads(old[1]), duplicate=True)
            try:
                sha, pack, status = self.bind(job)
            except ValueError as exc:
                self.db.rollback()
                with self.db:
                    self.sql("INSERT INTO load_failures VALUES(?,?,?,?,?)", job, uid,
                             time.time(), str(exc))
                raise
            now = time.time()
            if kind == "input":
                # Namespace external IDs while keeping the original callback locally.
                entry = dict(row, id=ref([job, uid])[:32])
                answer = inbox.observe(self.db, self.exe, self.scope, entry, pack["weights"])
            else:
                step = row.get("step")
                state = self.sql("SELECT state FROM steps WHERE scope=? AND job=? AND step=?",
                                 job, step).fetchone()
                answer = advise(kind, row, json.loads(state[0]) if state else {}, now)
                if kind == "tool" and answer["action"] != "deduplicate":
                    self.sql("INSERT OR REPLACE INTO steps VALUES(?,?,?,?)",
                             job, step, d.encode(answer))
            if d.digest(self.exe.read_bytes()) != self.engine:
                raise ValueError("runner changed during dispatch")
            if _binding is not None:
                if _binding[0] != sha:
                    raise ValueError("tool binding changed")
                status = _binding[2]
            result = dict(task=job_id, uid=uid, engine=self.engine, pack=sha, load=status,
                          policy=ref(pack["weights"]), reward=ref(pack["reward"]), answer=answer,
                          host_ns=time.perf_counter_ns()-started)
            self.sql("INSERT INTO events(scope,job,uid,at,payload,result) VALUES(?,?,?,?,?,?)",
                     job, uid, now, payload, d.encode(result))
        try:
            self.mirror()
        except OSError:
            result["mirror_pending"] = True
        return result

    def measured(self, client, data, call):
        """Observe a host-approved call once. Never schedule it or replay a duplicate."""
        meta, task, uid = client.event(data)
        job = ref([key(meta["machine"]), client.runner, task])
        step = key(data["step"])
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.sql("SELECT 1 FROM events WHERE scope=? AND job=? AND uid=?", job, uid).fetchone():
                raise ValueError("attempt already observed")
            state = self.resume(client, task, step)
            if state["action"] not in ("start", "resume"):
                raise ValueError("step not ready")
            binding = self.bind(job)
            self.sql("INSERT INTO attempts VALUES(?,?,?,?)", job, step, uid)
        start = time.perf_counter_ns()
        try:
            result = call(state.get("checkpoint"))
        except Exception:
            self.event(client, dict(data, kind="tool", exitCode=1,
                                    elapsed_ms=(time.perf_counter_ns()-start)//1000000), _binding=binding)
            raise
        keys = ("exitCode", "status", "evidence", "checkpoint", "transient")
        outcome = {k: result[k] for k in keys if k in result}
        receipt = self.event(client, dict(data, **outcome, kind="tool",
                                          elapsed_ms=(time.perf_counter_ns()-start)//1000000),
                             _binding=binding)
        with self.db:
            self.sql("DELETE FROM attempts WHERE scope=? AND job=? AND step=?", job, step)
        return receipt

    def resume(self, client, task, step):
        job = ref([client.machine, client.runner, key(task)])
        prior = self.sql("SELECT state FROM steps WHERE scope=? AND job=? AND step=?",
                         job, key(step)).fetchone()
        state = json.loads(prior[0]) if prior else dict(action="start")
        if state["action"] == "backoff" and time.time() >= state["retry_at"]:
            state["action"] = "resume"
        if state["action"] == "done":
            state["action"] = "deduplicate"
        return state

    def mirror(self, board=None):
        # Rebuildable, one-way summaries. No board file is trusted as an input.
        root = self.home / "forum" if board is None else Path(board).resolve()
        if board is not None and (root.is_relative_to(self.home) or self.home.is_relative_to(root)):
            raise ValueError("separate summary destination required")
        if board is not None:
            for result, in self.sql("SELECT result FROM rounds WHERE scope=? AND result IS NOT NULL"):
                report = json.loads(result)
                forum.record(root, "candidates", report["candidate"])
                forum.record(root, "comparisons", dict(report, promotable=report["promoted"]))
        pending = " AND mirrored=0" if board is None else ""
        rows = self.sql("SELECT seq,job,uid,payload,result FROM events WHERE scope=?" + pending)
        for seq, job, uid, blob, result in rows.fetchall():
            r = json.loads(blob)["data"]
            a = json.loads(result)["answer"]
            failed = (bool(r.get("exitCode")) or r.get("status", 0) >= 400 or
                      a["action"] in ("backoff", "missing_input", "verify") or
                      r.get("feedback") in ("reject", "abandon", "edit"))
            public = dict(id=ref([self.scope, job, uid]), task=job, error=failed,
                          exitCode=r.get("exitCode"), feedback=r.get("feedback"))
            forum.record(root, "traces", public)
            if failed:
                forum.record(root, "failures", public)
            if board is None:
                with self.db:
                    self.db.execute("UPDATE events SET mirrored=1 WHERE seq=?", (seq,))

    def verify(self, client, task, uid, *, group, expected, evidence):
        """Independent receipt channel. Never call from model text or tool JSON."""
        job = ref([key(client.machine), client.runner, key(task)])
        entry_id = ref([job, key(uid)])[:32]
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.sql("""SELECT original FROM journal
                WHERE scope=? AND uid=? AND source='observation'""", entry_id).fetchone()
            if not row:
                raise ValueError("missing input")
            case = dict(group=key(group), event=json.loads(row[0]), expected=expected)
            raw = d.encode(case)
            d.corpus(d.encode([case]))
            old = self.sql("SELECT evidence,sample FROM samples WHERE scope=? AND job=? AND uid=?",
                           job, uid).fetchone()
            if old and old != (evidence, raw):
                raise ValueError("conflicting independent receipt")
            if not old:
                self.sql("INSERT INTO samples VALUES(?,?,?,?,?)", job, uid, key(evidence), raw)
        return self.learn()

    def reserve(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            head = self.head()
            base = self.load(head[0])["weights"]
            taken = {r[0] for r in self.sql("SELECT fingerprint FROM seen WHERE scope=?")}
            selected, keys = [], set()
            for job, blob in self.sql("SELECT job,sample FROM samples WHERE scope=? ORDER BY rowid"):
                sample = json.loads(blob)
                # One example per independent group. Reserve roots and inputs across
                # every attempt, including rejected candidates and rolled-back packs.
                marks = d.fingerprints(d.corpus(d.encode([sample]))[1]) | {job}
                if not marks.isdisjoint(taken) or not marks.isdisjoint(keys):
                    continue
                keys.update(marks)
                selected.append(sample)
                if len(selected) == BATCH:
                    break
            if len(selected) != BATCH:
                return
            rid = ref([self.scope, head, selected])
            self.db.executemany("INSERT INTO seen VALUES(?,?)", ((self.scope, k) for k in keys))
            self.sql("INSERT INTO rounds VALUES(?,?,'reserved',NULL)", rid)
            for sample in selected[:BATCH//2]:
                self.sql("INSERT INTO regression VALUES(?,?,?)", sample["event"]["id"], d.encode(sample))
            return head, base, rid, selected

    def regressions(self, base, winner):
        """Additional veto only. Replay prior development inputs off the serving path."""
        # Keep explicit replies and ambiguous ties even in a batch with no replies.
        root = dict(id="a", subject="Outline")
        probes = [dict(event=dict(id=f"probe{i}", subject="Re: Outline", text="", context=ctx),
                       expected=expected)
                  for i, (ctx, expected) in enumerate((([root], "a"), ([root, dict(root, id="b")], "")))]
        rows = self.sql("SELECT sample FROM regression WHERE scope=? ORDER BY rowid")
        failures = total = 0
        batch = probes
        while batch:
            old = d.measure(self.exe, batch, base)
            new = d.measure(self.exe, batch, winner)
            failures += len((new[1] - old[1]) | (new[2] - old[2]))
            total += len(batch)
            batch = [json.loads(r[0]) for r in rows.fetchmany(64)]
        return dict(total=total, regressions=failures)

    def learn(self):
        batch = self.reserve()
        if not batch:
            return
        head, base, rid, rows = batch
        folder = self.home / "distill" / rid
        folder.mkdir(parents=True)
        dev, held = folder / "dev.json", folder / "held.json"
        dev.write_bytes(d.encode(rows[:BATCH//2]))
        held.write_bytes(d.encode(rows[BATCH//2:]))
        d.freeze(dev, held, folder, self.scope, baseline=base)
        # Add direction without dropping the reply feature. The independent
        # judge and all previously reserved holdouts remain unchanged.
        report = d.run(self.exe, dev, held, folder, proposals=[(1, 1, 1, 1)], budget=8)
        if report["binary"] != self.engine:
            raise ValueError("experiment engine mismatch")
        winner = inbox.policy(self.exe, self.scope, folder)
        history = json.loads((folder / "finalist.json").read_bytes())["history"]
        reward = d.priority(history[0])
        fit = next(m for m in history if tuple(m["weights"]) == winner)
        won = (report["promotable"] and report["fixes"] > 0 and
               not report["regressions"] and not report["new_false_links"] and
               all({bool(x["expected"]) for x in side} == {False, True}
                   for side in (rows[:BATCH//2], rows[BATCH//2:])) and
               not fit.get("regressions") and not fit.get("new_false_links"))
        if won:
            report["retention"] = self.regressions(base, winner)
            won = not report["retention"]["regressions"]
        if d.digest(self.exe.read_bytes()) != self.engine:
            raise ValueError("engine changed before activation")
        report.update(round=rid, reward=reward, promoted=False)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            state = "rejected"
            if self.head() != head:
                state = "stale"
            elif won:
                receipt = ref([head, rid, report])
                self.switch(self.store(winner, reward, receipt), "won")
                report.update(promoted=True, pack=self.head()[0])
                state = "won"
            self.db.execute("UPDATE rounds SET status=?,result=? WHERE id=?",
                            (state, d.encode(report), rid))
        forum.record(self.home / "forum", "candidates", fit)
        forum.record(self.home / "forum", "comparisons", dict(report, promotable=report["promoted"]))
        return report

    def status(self):
        current, previous, epoch = self.head()
        pack = self.load(current)
        return dict(scope=self.scope, engine=self.engine, pack=current, previous=previous,
                    epoch=epoch, policy=ref(pack["weights"]), reward=ref(pack["reward"]),
                    load_failures=self.sql("SELECT count(*) FROM load_failures WHERE scope=?").fetchone()[0],
                    events=self.sql("SELECT count(*) FROM events WHERE scope=?").fetchone()[0],
                    rounds=dict(self.sql("SELECT status,count(*) FROM rounds WHERE scope=? GROUP BY status")))


def demo(exe):
    """Isolated synthetic jobs, real native decisions, no user's database."""
    import tempfile

    a, b = Client("codex"), Client("opencode")
    with tempfile.TemporaryDirectory() as root:
        def send(client, task, uid):
            payload = (dict(turn_id=task, call_id=uid) if client == a else
                       dict(sessionID=task, messageID=uid))
            payload.update(kind="input", subject="Garden", text="Draft", sender="b", recipient="a",
                           context=[dict(id="r", subject="Garden", sender="a", recipient="b")])
            with closing(Host(exe, "demo", root)) as h:
                return h.event(client, payload)

        first = send(a, "first", "first-input")
        with closing(Host(exe, "demo", root)) as h:
            for i in range(BATCH):
                name = f"seed{i}"
                title = f"Section {i}"
                target = f"root{i}"
                reverse = i % 4 != 0
                h.event(a, dict(turn_id=name, call_id="input", kind="input", text=name,
                                sender="b" if reverse else "a", recipient="a" if reverse else "b",
                                subject=title, context=[dict(id=target, subject=title,
                                                             sender="a", recipient="b")]))
                report = h.verify(a, name, "input", group=name, expected=target if reverse else "",
                                  evidence=f"receipt{i}")
            if not report or not report["promoted"]:
                raise RuntimeError("expected a strict paired improvement")
        second = send(b, "second", "second-input")
        pinned = send(a, "first", "continuation")
        with closing(Host(exe, "demo", root)) as h:
            h.rollback()
        restored = send(b, "third", "restored")
        jobs = [first, second, pinned, restored]
        if (len({r["engine"] for r in jobs}) != 1 or
                [r["answer"]["link"] for r in jobs] != ["", "r", "", ""] or
                first["pack"] != pinned["pack"] or pinned["pack"] != restored["pack"] or
                first["pack"] == second["pack"] or pinned["load"] != "pinned"):
            raise RuntimeError("binding mismatch")
        return dict(synthetic=True, engine=first["engine"], before=report["baseline"]["passed"],
                    after=report["candidate"]["passed"], total=report["candidate"]["total"],
                    jobs=[dict(task=r["task"], load=r["load"], policy=r["policy"],
                               reward=r["reward"], link=r["answer"]["link"]) for r in jobs])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("demo", "run", "verify", "status", "rollback"))
    p.add_argument("--exe", type=Path)
    p.add_argument("--home", type=Path, default=DEFAULT)
    p.add_argument("--scope", default="default")
    p.add_argument("--client", choices=("codex", "opencode", "orca"), default="codex")
    p.add_argument("--machine", default="local")
    p.add_argument("--model")
    p.add_argument("--plan")
    args = p.parse_args()
    base = Path(__file__).resolve().parents[1]
    name = "qiming.exe" if sys.platform == "win32" else "qiming"
    exe = args.exe or (base / name if (base / name).is_file() else base / "native/build" / name)
    if not exe.is_file():
        p.error("provide the matching native build with --exe or unpack the complete bundle")
    if args.command == "demo":
        print(json.dumps(demo(exe), indent=2))
        return
    client = Client(args.client, args.machine, args.model, args.plan)
    with closing(Host(exe, args.scope, args.home)) as host:
        if args.command in ("status", "rollback"):
            if args.command == "rollback":
                host.rollback()
            print(json.dumps(host.status()))
            return
        for line in sys.stdin.buffer:
            if not line.strip():
                continue
            data = json.loads(line)
            result = (host.event(client, data) if args.command == "run"
                      else host.verify(client, **data))
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()

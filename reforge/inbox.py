"""Local event journal and reversible task projection for qiming reforge refine."""
import argparse
import json
from pathlib import Path
import re
import sqlite3
import sys

from .distill import GOAL, checked, digest, invoke
from .forum import record


def policy(exe, scope, experiment=None, rollback=False):
    """Use a validated scoped result, or its frozen parent on rollback."""
    if experiment is None:
        if rollback:
            raise ValueError("rollback requires an experiment")
        return (1, 1, 1)
    d = Path(experiment)
    result = json.loads((d / "result.json").read_bytes())
    final = json.loads((d / "finalist.json").read_bytes())
    lock = final["lock"]
    if (lock["goal"] != GOAL or lock != json.loads((d / "lock.json").read_bytes()) or
            scope != result["scope"] or scope != lock["scope"] or
            result["cases_sha256"] != lock["holdout"] or
            digest(Path(exe).read_bytes()) != result["binary"] or
            result["binary"] != final["binary"]):
        raise ValueError("policy does not match scope, cases or binary")
    if rollback or not result["promotable"]:
        return checked(lock["baseline"])
    if result["selected"] != final["policy"]:
        raise ValueError("policy differs from frozen finalist")
    return checked(result["selected"])


def open_journal(path):
    db = sqlite3.connect(path, timeout=15)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS journal(
            seq INTEGER PRIMARY KEY, scope TEXT, uid TEXT, source TEXT,
            original BLOB, decisions TEXT, UNIQUE(scope,uid));
        CREATE TABLE IF NOT EXISTS tasks(
            scope TEXT, id TEXT, subject TEXT, revision INTEGER,
            state TEXT, pending TEXT, PRIMARY KEY(scope,id));
        CREATE TABLE IF NOT EXISTS changes(
            scope TEXT, task TEXT, revision INTEGER, uid TEXT,
            fragment TEXT, kind TEXT, PRIMARY KEY(scope,task,revision));
        CREATE TABLE IF NOT EXISTS operation_names(
            scope TEXT, task TEXT, alias TEXT, correction TEXT,
            PRIMARY KEY(scope,task,alias));
        CREATE VIEW IF NOT EXISTS ready AS
            SELECT t.scope,t.id,t.subject,t.revision,c.uid,c.fragment
            FROM tasks t JOIN changes c ON c.scope=t.scope AND c.task=t.id
            AND c.revision=t.revision WHERE t.state='ready';
        CREATE VIEW IF NOT EXISTS review AS
            SELECT j.seq,j.scope,j.uid,j.original,d.value AS decision
            FROM journal j,json_each(j.decisions) d
            WHERE json_extract(d.value,'$.action') IN ('review','ask');
    """)
    return db


def bind_correction(db, scope, task, alias, correction, *, confirmed=False):
    """Trusted host callback after an explicit correction. Never parse a grant."""
    if (confirmed is not True or not isinstance(alias, str) or
            not re.fullmatch(r"[\w -]+", alias) or not alias.strip() or len(alias.encode()) > 64):
        raise ValueError("require a confirmed operation name")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT original FROM journal JOIN tasks USING(scope)
                       WHERE scope=? AND uid=? AND source='owner' AND id=?
                       AND state='ready'""", (scope, correction, task)).fetchone()
        if not row or alias.casefold() not in json.loads(row[0])["text"].casefold():
            raise ValueError("missing owner correction or live task")
        db.execute("INSERT OR REPLACE INTO operation_names VALUES(?,?,?,?)",
                   (scope, task, alias.strip(), correction))


def operation_names(db, scope):
    return [dict(root=root, alias=name, source="owner", correction=uid, active=True, scope=scope)
            for root, name, uid in db.execute("""SELECT task,alias,correction FROM operation_names
                JOIN tasks ON tasks.id=operation_names.task AND tasks.scope=operation_names.scope
                WHERE tasks.scope=? AND tasks.state='ready'""", (scope,))]



def observe(db, exe, scope, entry, weights):
    """One host-projected observation in the caller's event transaction."""
    if not db.in_transaction:
        raise ValueError("observation needs an event transaction")
    if set(entry) - {"id", "text", "subject", "sender", "recipient", "context"}:
        raise ValueError("unexpected input fields")
    answer, = invoke(exe, [entry], weights)[0]
    db.execute("INSERT INTO journal(scope,uid,source,original,decisions) VALUES(?,?,?,?,?)",
               (scope, entry["id"], "observation", json.dumps(entry).encode(), json.dumps([answer])))
    return answer


def ingest(db, exe, scope, raw, *, source="archive", local=False,
           weights=(1, 1, 1), board=None, hold=None):
    """The caller supplies provenance and scope out of band. Never eval text."""
    msg = json.loads(raw)
    uid, text = msg["id"], msg["text"]
    if not (scope and isinstance(uid, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", uid)
            and isinstance(text, str) and source in ("archive", "owner", "judge")):
        raise ValueError("invalid envelope")
    with db:
        db.execute("BEGIN IMMEDIATE")
        seen = db.execute("SELECT source,original,decisions FROM journal WHERE scope=? AND uid=?",
                          (scope, uid)).fetchone()
        if seen:
            if seen[:2] != (source, raw):
                raise ValueError("reused event id with different content or source")
            return json.loads(seen[2])
        parts = [text]
        # Preserve the complete quote context for the native scanner. A sentence
        # inside a quotation must never become a separately authorized event.
        quoted = any(ch in text for ch in "\"'“”‘’「」『』`")
        if source == "owner" and not quoted and hold is None:
            parts = [s.strip() for s in re.split(r"(?<=[。！？!?；])|\n", text) if s.strip()] or [text]
        names = operation_names(db, scope) if source == "owner" and len(parts) == 1 else []
        decisions = []
        for i, part in enumerate(parts):
            fid = f"{uid}:{i}"
            subject = msg.get("subject", "").strip()
            target = msg.get("target", "") if source != "archive" else ""
            roots = db.execute(
                "SELECT id,subject,revision,state,pending FROM tasks WHERE scope=? ORDER BY rowid",
                (scope,)).fetchall()
            active = [r for r in roots if r[3] != "complete" or r[0] == target]
            context = [dict(id=k, subject=s) for k, s, *_ in active]
            if names and not target and not subject:
                key = re.sub(r"[。！!.]$", "", part).strip().casefold()
                named = [b["root"] for b in names if b["alias"].casefold() == key]
                if len(named) == 1:
                    target = named[0]
            if not target and source == "owner":
                # Elliptical corrections can bind only a single live draft.
                continuation = re.match(
                    r"改[为成]|更正|换成|不对，|应该是|继续|再把|暂停|停止|取消|"
                    r"(?:change|instead|replace|stop|cancel) ", part, re.I)
                if not subject and not continuation:
                    subject = part[:96]
                matches = [k for k, s, *_ in active
                           if (subject and s == subject) or (not subject and continuation)]
                if len(matches) == 1:
                    target = matches[0]
            current = next((r for r in roots if r[0] == target), None)
            if target and not current:
                raise ValueError("unknown root in scope")
            event = dict(id=fid, text=part, source=source, subject=subject,
                         target=target, context=context, reversible=True,
                         authorized=source == "owner" and local and not quoted)
            if source == "owner":
                event["conflict"] = msg.get("conflict", False)
            if source == "judge":
                if not current or type(msg.get("revision")) is not int:
                    raise ValueError("judge must bind a root and revision")
                if msg["revision"] == current[2]:
                    for key in ("accepted", "received", "sent", "evidence", "blocked"):
                        if key in msg:
                            event[key] = msg[key]
            if current and source == "owner" and current[3] in ("ready", "wait"):
                previous = db.execute(
                    "SELECT fragment FROM changes WHERE scope=? AND task=? AND revision=?",
                    (scope, target, current[2])).fetchone()
                event["duplicate"] = bool(previous and previous[0] == part)
            row = invoke(exe, [event], weights, scope=scope, bindings=names,
                         holds=[] if hold is None else [hold])[0][0]
            if hold is not None and row["action"] == "queue":
                row["action"] = "review"
            kind, action = row["kind"], row["action"]
            if action == "hold" and not target and source == "owner":
                # A local stop can address at most one unambiguous open draft.
                if len(active) == 1 and not msg.get("subject"):
                    current = active[0]
                    row["link"] = target = current[0]
                else:
                    row["action"] = action = "review"
            if not subject and not target and action in ("hold", "ask"):
                row["action"] = action = "review"
            if current and current[4] and action in ("wait", "complete"):
                row["action"] = action = "review"
            if current and current[4] and action == "queue":
                if msg.get("resolves") != current[4] or kind != "revision":
                    row["action"] = action = "review"
            if source == "owner" and local and current and action in ("ask", "hold"):
                db.execute("UPDATE tasks SET state=?,pending=? WHERE scope=? AND id=?",
                           ("held", uid, scope, target))
            if action == "queue":
                root = target or fid
                revision = current[2]+1 if current else 1
                db.execute("INSERT INTO changes VALUES(?,?,?,?,?,?)",
                           (scope, root, revision, uid, part, kind))
                db.execute("""INSERT INTO tasks VALUES(?,?,?,?,'ready',NULL)
                              ON CONFLICT(scope,id) DO UPDATE SET revision=excluded.revision,
                              state='ready',pending=NULL""", (scope, root, subject, revision))
                row.update(task=root, revision=revision)
            if source == "judge" and action in ("complete", "wait") and not current[4]:
                db.execute("UPDATE tasks SET state=? WHERE scope=? AND id=?",
                           (action, scope, target))
            decisions.append(row)
        db.execute("INSERT INTO journal(scope,uid,source,original,decisions) VALUES(?,?,?,?,?)",
                   (scope, uid, source, raw, json.dumps(decisions)))
    if board:
        record(board, "traces", msg)
        if msg.get("error") or msg.get("exitCode") or msg.get("feedback") in ("reject", "abandon"):
            record(board, "failures", msg)
    return decisions


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("exe", type=Path)
    p.add_argument("journal", type=Path)
    p.add_argument("--scope", required=True)
    p.add_argument("--source", choices=("archive", "owner", "judge"), default="archive")
    p.add_argument("--project-local", action="store_true", help="update local drafts only")
    p.add_argument("--experiment", type=Path)
    p.add_argument("--rollback", action="store_true")
    p.add_argument("--board", type=Path)
    args = p.parse_args()
    exe = args.exe.resolve(strict=True)
    weights = policy(exe, args.scope, args.experiment, args.rollback)
    journal = args.journal.resolve()
    if journal.anchor.startswith("\\\\") or (args.board and journal.is_relative_to(args.board.resolve())):
        p.error("keep the raw journal on local storage outside the shared board")
    db = open_journal(journal)
    try:
        for raw in sys.stdin.buffer:
            if raw.strip():
                print(json.dumps(ingest(db, exe, args.scope, raw, source=args.source,
                                        local=args.project_local, weights=weights,
                                        board=args.board)), flush=True)
    finally:
        db.close()


if __name__ == "__main__":
    main()

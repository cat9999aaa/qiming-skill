//! Single-record transaction journal. Only the shared operations lock authorizes mutations.
mod files;
mod journal;
mod lock;

use crate::{Context, Failure};
use journal::{Journal, State};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{fmt::Display, fs, io, path::Path};

type Outcome<T> = Result<T, Failure>;
fn io_error(e: impl Display) -> Failure {
    Failure::new("error", "IO_ERROR", e.to_string())
}
fn conflict(code: &str, msg: &str) -> Failure {
    Failure::new("conflict", code, msg)
}
fn digest(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

fn reply(result: Value, changed: Value) -> Value {
    json!({"status":"ok","result":result,"diagnostics":[],"changed":changed})
}

fn problem(path: &Path, status: &str, code: &str, msg: &str) -> Value {
    json!({"status":status,"result":{"journal_ref":path},"changed":[],
        "diagnostics":[{"code":code,"message":msg,"locator":path,"retryable":false,"details":{}}]})
}

fn recover_first(path: &Path) -> Value {
    problem(
        path,
        "conflict",
        "RECOVERY_REQUIRED",
        "Inspect and reconcile the unfinished transaction",
    )
}

pub fn journal_work_ref(control: &Path, args: &Value) -> Outcome<Value> {
    let Some(supplied) = args.get("journal_ref") else {
        return args
            .get("work_ref")
            .filter(|v| v.is_object() && args["event_id"].is_string())
            .cloned()
            .ok_or_else(|| {
                Failure::new(
                    "error",
                    "INVALID_INPUT",
                    "Supply journal_ref, or work_ref and event_id",
                )
            });
    };
    let path = journal::from_ref(control, supplied)?;
    Journal::load(&path)?
        .map(|j| j.work_ref)
        .ok_or_else(|| conflict("NOT_FOUND", "Transaction journal does not exist"))
}

pub fn pending(ctx: &Context, event_id: &str) -> Outcome<Option<Value>> {
    match fs::symlink_metadata(ctx.control.join("operations")) {
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(io_error(e)),
        Ok(_) => (),
    }
    files::operations(&ctx.control, false)?;
    let path = journal::path_for(ctx, event_id);
    if let Some(j) = Journal::load(&path)? {
        j.belongs(ctx)?;
        if j.state.pending() {
            if lock::held(&ctx.control.join("operations"))? {
                return Ok(Some(problem(
                    &path,
                    "conflict",
                    "LOCKED",
                    "Operation lock is held; inspect the owner and its journal",
                )));
            }
            return Ok(Some(recover_first(&path)));
        }
    }
    Ok(None)
}

// A new event on this record must not obscure an earlier write awaiting reconciliation.
fn other_pending(ctx: &Context, dir: &Path, own: &Path) -> Outcome<Option<Value>> {
    let prefix = journal::prefix(&ctx.workspace_id, &ctx.work_ref);
    for entry in fs::read_dir(dir).map_err(io_error)? {
        let entry = entry.map_err(io_error)?;
        let filename = entry.file_name();
        let Some(s) = filename.to_str() else { continue };
        let path = entry.path();
        if s.starts_with(&prefix)
            && s.ends_with(".json")
            && path != own
            && let Some(j) = Journal::load(&path)?
            && j.state.pending()
        {
            return Ok(Some(recover_first(&path)));
        }
    }
    Ok(None)
}

fn check_scope(ctx: &Context) -> Outcome<()> {
    let manifest = ctx.control.join("workspace.json");
    let (_, _, identity) = crate::fixture_root(&ctx.root, &manifest, &Value::Null)?;
    let current = crate::target::context(&ctx.root, &manifest, &ctx.work_ref)?;
    if identity != ctx.workspace_id
        || current.workspace_id != ctx.workspace_id
        || current.target != ctx.target
    {
        return Err(conflict(
            "SCOPE_MISMATCH",
            "Target or workspace binding changed",
        ));
    }
    match fs::symlink_metadata(ctx.control.join("migration.json")) {
        Ok(_) => Err(conflict(
            "RECOVERY_REQUIRED",
            "Unfinished workspace migration blocks this write",
        )),
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(()),
        Err(e) => Err(io_error(e)),
    }
}

// Test binaries expose exact durable boundaries, release binaries contain no pause hook.
fn checkpoint(phase: &str) {
    #[cfg(feature = "fault-injection")]
    if std::env::var("QIMING_TEST_PAUSE").as_deref() == Ok(phase) {
        eprintln!("QIMING_TEST_PAUSE={phase}");
        loop {
            std::thread::park();
        }
    }
    #[cfg(not(feature = "fault-injection"))]
    let _ = phase;
}

fn finish(ctx: &Context, path: &Path, j: &mut Journal, rollback: bool) -> Outcome<Value> {
    check_scope(ctx)?;
    let current = j.target_state(&ctx.target)?;
    if current == "changed" {
        return Ok(problem(
            path,
            "conflict",
            "WRITE_CONFLICT",
            "Current target matches neither journal fingerprint",
        ));
    }
    if rollback && !matches!(j.state, State::RolledBack | State::RollingBack) {
        j.state = State::RollingBack;
        j.save(path)?;
    }
    let (desired, output, old_sha, new_sha) = if rollback {
        ("old", j.before.as_bytes(), &j.new_sha256, &j.old_sha256)
    } else {
        ("desired", j.after.as_bytes(), &j.old_sha256, &j.new_sha256)
    };
    let mut changed = vec![];
    if current != desired {
        files::replace(&ctx.target, output, Some(old_sha))?;
        changed.push(json!({"path":ctx.target,"before_sha256":old_sha,"after_sha256":new_sha}));
        checkpoint("replaced");
    } else {
        // A process can die between rename and the directory fsync. Establish durability
        // even when finding the desired bytes already installed during recovery.
        files::sync_dir(ctx.target.parent().expect("checked target parent"))?;
    }
    j.state = if rollback {
        State::RolledBack
    } else {
        State::Completed
    };
    j.save(path)?;
    let mut result = json!({"journal_ref":path,"event_id":j.event_id});
    if rollback {
        result["state"] = json!("rolled_back");
    } else {
        result["steps"] = json!(["done"]);
    }
    Ok(reply(result, json!(changed)))
}

fn finish_report(ctx: &Context, path: &Path, j: &mut Journal, rollback: bool) -> Value {
    match finish(ctx, path, j, rollback) {
        Ok(body) => body,
        Err(e) if e.status == "conflict" => problem(path, &e.status, &e.code, &e.message),
        Err(e) => problem(path, "partial", "RECOVERY_REQUIRED", &e.message),
    }
}

fn same_event(a: &[u8], b: &[u8], id: &str) -> bool {
    fn details(bytes: &[u8], id: &str) -> Option<Value> {
        let value: Value = serde_json::from_slice(bytes).ok()?;
        let (collection, key, fields): (&str, &str, &[&str]) = match id.strip_prefix("handoff:") {
            Some(key) => (
                "handoffs",
                key,
                &["done", "next", "evidence", "evidence_sha256"],
            ),
            None => ("events", id, &["kind", "summary"]),
        };
        let item = value[collection]
            .as_array()?
            .iter()
            .find(|i| i["id"] == key)?;
        let parts: Option<Vec<_>> = fields.iter().map(|f| item.get(*f).cloned()).collect();
        parts.map(Value::Array)
    }
    details(a, id).is_some_and(|left| Some(left) == details(b, id))
}

pub fn commit(ctx: &Context, before: &[u8], after: &[u8], event_id: &str) -> Outcome<Value> {
    check_scope(ctx)?;
    let dir = files::operations(&ctx.control, true)?;
    let path = journal::path_for(ctx, event_id);
    let run = path
        .file_stem()
        .and_then(|s| s.to_str())
        .expect("native journal name");
    let _lock = lock::Lock::acquire(&dir, run, false)?;
    check_scope(ctx)?;
    if let Some(id) = event_id.strip_prefix("handoff:") {
        crate::site::verify_candidate(ctx, after, id)?;
    }
    if let Some(problem) = other_pending(ctx, &dir, &path)? {
        return Ok(problem);
    }
    if let Some(existing) = Journal::load(&path)? {
        existing.belongs(ctx)?;
        if existing.state.pending() {
            return Ok(recover_first(&path));
        }
        if !same_event(existing.after.as_bytes(), after, event_id) {
            return Ok(problem(
                &path,
                "conflict",
                "WRITE_CONFLICT",
                "Event ID already has different content in its journal",
            ));
        }
        if existing.state == State::Completed {
            let current = files::read(&ctx.target)?;
            if current
                .as_deref()
                .is_some_and(|b| same_event(b, after, event_id))
            {
                return Ok(reply(
                    json!({"event_id":event_id,"already_recorded":true}),
                    json!([]),
                ));
            }
            return Ok(problem(
                &path,
                "conflict",
                "WRITE_CONFLICT",
                "Previously committed event is absent or changed",
            ));
        }
    }
    if files::read(&ctx.target)?.as_deref() != Some(before) {
        return Err(conflict(
            "WRITE_CONFLICT",
            "Work record changed since it was read",
        ));
    }
    let mut j = Journal::new(ctx, before, after, event_id)?;
    if let Err(e) = j.save(&path) {
        // The rename may already be visible if only its directory fsync failed.
        if path.exists() {
            return Ok(problem(&path, "partial", "RECOVERY_REQUIRED", &e.message));
        }
        return Err(e);
    }
    checkpoint("prepared");
    Ok(finish_report(ctx, &path, &mut j, false))
}

fn verify_site(ctx: &Context, j: &Journal, mode: &str) -> Outcome<()> {
    let Some(id) = j.event_id.strip_prefix("handoff:") else {
        return Ok(());
    };
    if mode == "resume" && j.state.pending() {
        return crate::site::verify_candidate(ctx, j.after.as_bytes(), id);
    }
    let attrs: Value = serde_json::from_str(&j.before)
        .map_err(|_| conflict("JOURNAL_INVALID", "Invalid handoff work record"))?;
    let id = attrs["members"]
        .as_array()
        .filter(|m| m.len() == 1)
        .and_then(|m| m[0].as_str())
        .ok_or_else(|| conflict("SCOPE_MISMATCH", "Handoff must belong to exactly one site"))?;
    crate::site::verify_registered(ctx, id)
}

pub fn reconcile(ctx: &Context, args: &Value) -> Outcome<Value> {
    let mode = args["mode"]
        .as_str()
        .filter(|s| matches!(*s, "inspect" | "resume" | "rollback"))
        .ok_or_else(|| Failure::new("error", "INVALID_INPUT", "Unsupported reconcile mode"))?;
    let dir = files::operations(&ctx.control, false)?;
    let path = if let Some(r) = args.get("journal_ref") {
        journal::from_ref(&ctx.control, r)?
    } else {
        journal::path_for(
            ctx,
            args["event_id"]
                .as_str()
                .ok_or_else(|| Failure::new("error", "INVALID_INPUT", "Expected event_id"))?,
        )
    };
    let run = path
        .file_stem()
        .and_then(|s| s.to_str())
        .expect("native journal name");
    let load = || -> Outcome<Journal> {
        let j = Journal::load(&path)?
            .ok_or_else(|| conflict("NOT_FOUND", "Transaction journal does not exist"))?;
        j.belongs(ctx)?;
        if args.get("event_id").is_some_and(|v| v != &j.event_id) {
            return Err(conflict(
                "SCOPE_MISMATCH",
                "Event ID disagrees with the supplied journal",
            ));
        }
        Ok(j)
    };
    let snapshot = load()?;
    if mode == "inspect" {
        return Ok(reply(
            json!({"journal_ref":path,"state":snapshot.state,"targets":[snapshot.target_state(&ctx.target)?]}),
            json!([]),
        ));
    }
    verify_site(ctx, &snapshot, mode)?;
    drop(snapshot);
    let _lock = lock::Lock::acquire(&dir, run, true)?;
    check_scope(ctx)?;
    let mut j = load()?;
    verify_site(ctx, &j, mode)?;
    let rollback = mode == "rollback";
    if !rollback && j.state == State::Completed {
        return Ok(reply(
            json!({"journal_ref":path,"already_completed":true}),
            json!([]),
        ));
    }
    if !rollback && j.state == State::RolledBack {
        return Ok(problem(
            &path,
            "conflict",
            "WRITE_CONFLICT",
            "Transaction was rolled back",
        ));
    }
    if !rollback && j.state == State::RollingBack {
        return Ok(problem(
            &path,
            "conflict",
            "RECOVERY_REQUIRED",
            "Complete the interrupted rollback",
        ));
    }
    if rollback && j.state == State::RolledBack {
        return Ok(reply(
            json!({"journal_ref":path,"state":"rolled_back","already_rolled_back":true}),
            json!([]),
        ));
    }
    if let Some(problem) = other_pending(ctx, &dir, &path)? {
        return Ok(problem);
    }
    Ok(finish_report(ctx, &path, &mut j, rollback))
}

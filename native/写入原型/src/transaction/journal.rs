use super::{Outcome, conflict, digest, files, io_error};
use crate::Context;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::path::{Path, PathBuf};

const PROTOCOL: &str = "qiming.native-event-journal/1";

pub(super) fn prefix(workspace: &str, work_ref: &Value) -> String {
    // The collection resolver accepts equivalent paths such as work/./a.json.
    // They must share the pending transaction even if a caller spells its ref differently.
    let normalized: PathBuf = Path::new(work_ref["path"].as_str().unwrap_or(""))
        .components()
        .collect();
    let key = serde_json::to_vec(&(workspace, &work_ref["root"], normalized))
        .expect("JSON values serialize");
    format!("qiming-write-{}-", digest(&key))
}

fn name(workspace: &str, work_ref: &Value, event: &str) -> String {
    format!(
        "{}{}.json",
        prefix(workspace, work_ref),
        digest(event.as_bytes())
    )
}

pub(super) fn path_for(ctx: &Context, event: &str) -> PathBuf {
    ctx.control
        .join("operations")
        .join(name(&ctx.workspace_id, &ctx.work_ref, event))
}

pub(super) fn from_ref(control: &Path, supplied: &Value) -> Outcome<PathBuf> {
    let p = supplied
        .as_str()
        .ok_or_else(|| conflict("INVALID_INPUT", "Expected string journal_ref"))?;
    let path = std::env::current_dir().map_err(io_error)?.join(p);
    let operations = files::operations(control, false)?;
    if path.parent() != Some(operations.as_path())
        || !path
            .file_name()
            .and_then(|s| s.to_str())
            .is_some_and(valid_name)
    {
        return Err(conflict(
            "PATH_ESCAPE",
            "Expected a native journal in this workspace's operations directory",
        ));
    }
    Ok(path)
}

fn valid_name(name: &str) -> bool {
    let Some(parts) = name
        .strip_prefix("qiming-write-")
        .and_then(|s| s.strip_suffix(".json"))
        .and_then(|s| s.split_once('-'))
    else {
        return false;
    };
    [parts.0, parts.1].iter().all(|s| {
        s.len() == 64
            && s.bytes()
                .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
    })
}

#[derive(Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub(super) enum State {
    Prepared,
    Completed,
    RollingBack,
    RolledBack,
}

impl State {
    pub(super) fn pending(self) -> bool {
        matches!(self, Self::Prepared | Self::RollingBack)
    }
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Journal {
    protocol: String,
    workspace_id: String,
    pub(super) work_ref: Value,
    root: PathBuf,
    target: PathBuf,
    pub(super) event_id: String,
    pub(super) state: State,
    pub(super) old_sha256: String,
    pub(super) new_sha256: String,
    pub(super) before: String,
    pub(super) after: String,
}

impl Journal {
    pub(super) fn new(ctx: &Context, before: &[u8], after: &[u8], event_id: &str) -> Outcome<Self> {
        let utf8 = |b: &[u8]| {
            String::from_utf8(b.to_vec())
                .map_err(|_| conflict("INVALID_INPUT", "Work record is not UTF-8 JSON"))
        };
        Ok(Self {
            protocol: PROTOCOL.into(),
            workspace_id: ctx.workspace_id.clone(),
            work_ref: ctx.work_ref.clone(),
            root: ctx.root.clone(),
            target: ctx.target.clone(),
            event_id: event_id.to_string(),
            state: State::Prepared,
            old_sha256: digest(before),
            new_sha256: digest(after),
            before: utf8(before)?,
            after: utf8(after)?,
        })
    }

    pub(super) fn load(path: &Path) -> Outcome<Option<Self>> {
        let Some(bytes) = files::read(path)? else {
            return Ok(None);
        };
        let j: Self = serde_json::from_slice(&bytes)
            .map_err(|_| conflict("JOURNAL_INVALID", "Invalid native transaction journal"))?;
        if j.protocol != PROTOCOL
            || path.file_name().and_then(|n| n.to_str())
                != Some(name(&j.workspace_id, &j.work_ref, &j.event_id).as_str())
            || digest(j.before.as_bytes()) != j.old_sha256
            || digest(j.after.as_bytes()) != j.new_sha256
            || j.old_sha256 == j.new_sha256
        {
            return Err(conflict(
                "JOURNAL_INVALID",
                "Journal identity or stored content fingerprint failed validation",
            ));
        }
        Ok(Some(j))
    }

    pub(super) fn belongs(&self, ctx: &Context) -> Outcome<()> {
        if self.workspace_id != ctx.workspace_id
            || prefix(&self.workspace_id, &self.work_ref)
                != prefix(&ctx.workspace_id, &ctx.work_ref)
            || self.target != ctx.target
            || self.root != ctx.root
        {
            return Err(conflict(
                "SCOPE_MISMATCH",
                "Journal belongs to a different work record or workspace",
            ));
        }
        Ok(())
    }

    pub(super) fn save(&self, path: &Path) -> Outcome<()> {
        let mut bytes = serde_json::to_vec(self).map_err(io_error)?;
        bytes.push(b'\n');
        files::replace(path, &bytes, None)
    }

    pub(super) fn target_state(&self, path: &Path) -> Outcome<&'static str> {
        Ok(match files::read(path)?.as_deref().map(digest) {
            Some(actual) if actual == self.old_sha256 => "old",
            Some(actual) if actual == self.new_sha256 => "desired",
            _ => "changed",
        })
    }
}

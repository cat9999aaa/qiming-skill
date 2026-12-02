use crate::manifest::{Record, parser_limit};
use serde_json::{Value, json};
use std::{
    collections::BTreeSet,
    fs, io,
    path::{Path, PathBuf},
};

pub type ScopeResult = Result<Value, &'static str>;

fn conflict(reason: &str) -> Value {
    json!({"status":"conflict", "active":false, "reason":reason})
}

fn invalid_root(detail: &str) -> Value {
    json!({"status":"conflict", "active":false, "reason":"invalid-project-root", "detail":detail})
}

fn unsupported_path() -> &'static str {
    "path resolution exceeds this prototype; use the project Python CLI"
}

fn resolve(path: &Path) -> Result<PathBuf, &'static str> {
    // An empty pathlib.Path denotes the current directory.
    let path = if path.as_os_str().is_empty() {
        Path::new(".")
    } else {
        path
    };
    let resolved = fs::canonicalize(path).map_err(|_| unsupported_path())?;
    resolved.to_str().ok_or("non-UTF-8 resolved path")?;
    Ok(resolved)
}

fn scope_root(root: &Path, control: &Path, start_dir: &Path, id: &str) -> ScopeResult {
    if !root.is_dir() || !control.starts_with(root) {
        return Ok(invalid_root(
            "Control directory must remain inside its owning project",
        ));
    }
    let start = resolve(start_dir)?;
    if !start.starts_with(root) {
        return Ok(json!({"status":"outside", "active":false, "project_root":root}));
    }
    for dir in start.ancestors().take_while(|dir| *dir != root) {
        for marker in [".qiming/workspace.json", ".git"] {
            if dir
                .join(marker)
                .try_exists()
                .map_err(|_| unsupported_path())?
            {
                return Ok(
                    json!({"status":"nested-project", "active":false, "project_root":root, "boundary":dir}),
                );
            }
        }
    }
    Ok(json!({"status":"active", "active":true, "workspace_id":id, "project_root":root}))
}

pub fn check(manifest_path: &Path, start_dir: &Path) -> ScopeResult {
    let not_ready = || conflict("instance-not-ready");
    match fs::metadata(manifest_path) {
        Ok(meta) if !meta.is_file() => return Ok(not_ready()),
        Err(err) if err.kind() == io::ErrorKind::NotFound => {
            // Python resolves paths non-strictly. A missing intermediate directory or a
            // dangling link may hide a different lexical target (e.g. missing/../file).
            let parent = manifest_path.parent().ok_or_else(unsupported_path)?;
            resolve(parent)?;
            if fs::symlink_metadata(manifest_path)
                .is_err_and(|error| error.kind() == io::ErrorKind::NotFound)
            {
                return Ok(not_ready());
            }
            return Err(unsupported_path());
        }
        Err(_) => return Err(unsupported_path()),
        Ok(_) => (),
    }
    let path = resolve(manifest_path)?;
    let control = path.parent().ok_or_else(unsupported_path)?;
    let raw = fs::read(&path).map_err(|_| unsupported_path())?;
    let value = match serde_json::from_slice::<Record>(&raw) {
        Ok(Record(value)) => value,
        Err(error) if parser_limit(&error) => {
            return Err("manifest exceeds this JSON parser's supported input");
        }
        Err(_) => return Ok(not_ready()),
    };
    let Some(id) = value["workspace_id"].as_str() else {
        return Ok(not_ready());
    };
    if value["protocol"] != "qiming.workspace/1" || value["state"] != "ready" {
        return Ok(not_ready());
    }
    let root = if !value["project_root"].is_null() {
        let relative = value["project_root"].as_str().map(Path::new);
        match relative {
            Some(p) if !p.as_os_str().is_empty() && p.is_relative() => resolve(&control.join(p))?,
            _ => {
                return Ok(invalid_root(
                    "project_root must be relative to the control directory",
                ));
            }
        }
    } else if control.file_name().is_some_and(|name| name == ".qiming") {
        control.parent().ok_or_else(unsupported_path)?.to_owned()
    } else {
        // Legacy custom layouts may have several configured roots, only one owning ancestor.
        let mut candidates = BTreeSet::new();
        if let Some(roots) = value.get("roots") {
            for config in roots
                .as_object()
                .ok_or("unsupported legacy roots type")?
                .values()
            {
                if let Some(location) = config["location"].as_str() {
                    let candidate = resolve(&control.join(location))?;
                    if control.starts_with(&candidate) {
                        candidates.insert(candidate);
                    }
                }
            }
        }
        if candidates.len() != 1 {
            return Ok(invalid_root(
                "Legacy custom layout requires an explicit project_root",
            ));
        }
        candidates.pop_first().unwrap()
    };
    scope_root(&root, control, start_dir, id)
}

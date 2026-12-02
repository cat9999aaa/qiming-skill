use crate::{Context, Failure, manifest::Record};
use glob::Pattern;
use serde_json::Value;
use std::{
    fs::{self, OpenOptions},
    io::{ErrorKind, Read},
    os::unix::{
        fs::{MetadataExt, OpenOptionsExt},
        io::AsRawFd,
    },
    path::{Component, Path, PathBuf},
};

fn invalid(message: impl Into<String>) -> Failure {
    Failure::new("error", "INVALID_INPUT", message)
}

fn scope(message: &str) -> Failure {
    Failure::new("conflict", "SCOPE_MISMATCH", message)
}

fn relative(path: &str) -> bool {
    !path.is_empty()
        && !path.contains('\0')
        && Path::new(path)
            .components()
            .all(|p| matches!(p, Component::CurDir | Component::Normal(_)))
}

fn file_options(directory: bool) -> OpenOptions {
    let mut opts = OpenOptions::new();
    opts.read(true).custom_flags(
        libc::O_NOFOLLOW | libc::O_NONBLOCK | if directory { libc::O_DIRECTORY } else { 0 },
    );
    opts
}

// Pin each parent while opening its child. O_NOFOLLOW also applies to the leaf,
// so replacing a pathname with a symlink between checks cannot redirect reads.
pub fn read_bytes(root: &Path, path: &Path) -> Result<Vec<u8>, Failure> {
    let relative = path
        .strip_prefix(root)
        .map_err(|_| scope("path escapes isolated root"))?;
    let mut parts = relative.components().peekable();
    let mut current = file_options(true)
        .open(root)
        .map_err(|e| invalid(e.to_string()))?;
    while let Some(part) = parts.next() {
        let Component::Normal(name) = part else {
            return Err(invalid("file path must be relative inside registered root"));
        };
        let entry = PathBuf::from(format!("/proc/self/fd/{}", current.as_raw_fd())).join(name);
        let child = file_options(parts.peek().is_some())
            .open(&entry)
            .map_err(|e| {
                if e.raw_os_error() == Some(libc::ELOOP) {
                    invalid("symlink in file path")
                } else {
                    invalid(e.to_string())
                }
            })?;
        current = child;
    }
    let meta = current.metadata().map_err(|e| invalid(e.to_string()))?;
    if !meta.is_file() || meta.nlink() != 1 {
        return Err(invalid("target is not an unshared regular file"));
    }
    let mut bytes = Vec::new();
    current
        .read_to_end(&mut bytes)
        .map_err(|e| invalid(e.to_string()))?;
    Ok(bytes)
}

fn read_record(root: &Path, path: &Path) -> Result<Value, Failure> {
    serde_json::from_slice::<Record>(&read_bytes(root, path)?)
        .map(|record| record.0)
        .map_err(|e| invalid(e.to_string()))
}

// A root location may legitimately be ".." from the manifest's directory.
// Check each component before allowing it to participate in a parent traversal.
fn location(root: &Path, control: &Path, value: &str) -> Result<PathBuf, Failure> {
    let path = Path::new(value);
    let (mut current, suffix) = if path.is_absolute() {
        (
            root.to_owned(),
            path.strip_prefix(root)
                .map_err(|_| scope("root location escapes isolated root"))?,
        )
    } else {
        (control.to_owned(), path)
    };
    for part in suffix.components() {
        match part {
            Component::Normal(name) => {
                current.push(name);
                let meta = fs::symlink_metadata(&current).map_err(|e| invalid(e.to_string()))?;
                if meta.is_symlink() {
                    return Err(invalid("symlink in file path"));
                }
                if !meta.is_dir() {
                    return Err(invalid("root location is not a directory"));
                }
            }
            Component::CurDir => {}
            Component::ParentDir if current != root => {
                current.pop();
            }
            _ => return Err(scope("root location escapes isolated root")),
        }
    }
    Ok(current)
}

fn parts(path: &Path) -> Vec<&str> {
    path.components()
        .filter_map(|p| match p {
            Component::Normal(name) => name.to_str(),
            _ => None,
        })
        .collect()
}

fn glob(path: &[&str], pattern: &str) -> Result<bool, Failure> {
    let mut matched = vec![false; path.len() + 1];
    matched[0] = true;
    for rule in parts(Path::new(pattern)) {
        if rule == "**" {
            for n in 1..matched.len() {
                matched[n] |= matched[n - 1];
            }
        } else {
            let mut normalized = rule.to_owned();
            while normalized.contains("**") {
                normalized = normalized.replace("**", "*");
            }
            let pat =
                Pattern::new(&normalized).map_err(|_| invalid("unsupported filename glob"))?;
            for n in (1..matched.len()).rev() {
                matched[n] = matched[n - 1] && pat.matches(path[n - 1]);
            }
            matched[0] = false;
        }
    }
    Ok(matched[path.len()])
}

fn excluded(path: &Path, rules: Option<&Value>) -> Result<bool, Failure> {
    let Some(rules) = rules else {
        return Ok(false);
    };
    let invalid_exclusion = || invalid("exclude must be a list of patterns");
    let names = parts(path);
    let normalized = names.join("/");
    for rule in rules.as_array().ok_or_else(invalid_exclusion)? {
        let rule = rule.as_str().ok_or_else(invalid_exclusion)?;
        if !relative(rule) {
            return Err(invalid("unsafe exclusion pattern"));
        }
        if glob(&names, rule)?
            || normalized.starts_with(&format!("{}/", rule.trim_end_matches('/')))
        {
            return Ok(true);
        }
        if !rule.contains('/') {
            for name in &names {
                if glob(&[*name], rule)? {
                    return Ok(true);
                }
            }
        }
    }
    Ok(false)
}

fn within_collection(
    profile: &Value,
    collection: &Value,
    directory: &Path,
    requested: &str,
) -> Result<bool, Failure> {
    if !relative(requested) {
        return Ok(false);
    }
    let pattern = collection
        .get("pattern")
        .map_or(Some("**/*.json"), Value::as_str)
        .filter(|p| relative(p))
        .ok_or_else(|| invalid("unsafe collection pattern"))?;
    let path = PathBuf::from_iter(parts(Path::new(requested)));
    let Ok(local) = path.strip_prefix(directory) else {
        return Ok(false);
    };
    Ok(glob(&parts(local), pattern)?
        && !excluded(&path, profile["scope_rules"].get("exclude"))?
        && !excluded(local, collection.get("exclude"))?)
}

fn configuration(root: &Path, manifest: &Path) -> Result<(Value, Value), Failure> {
    let control = manifest
        .parent()
        .filter(|p| p.starts_with(root))
        .ok_or_else(|| scope("workspace manifest escapes isolated root"))?;
    let cfg = read_record(root, manifest)?;
    if cfg["protocol"] != "qiming.workspace/1" {
        return Err(Failure::new(
            "conflict",
            "UNSUPPORTED_PROTOCOL",
            "Unsupported workspace protocol",
        ));
    }
    if cfg["state"] == "repair_required" {
        return Err(Failure::new(
            "conflict",
            "RECOVERY_REQUIRED",
            "Workspace requires repair",
        ));
    }
    cfg["workspace_id"]
        .as_str()
        .filter(|s| !s.trim().is_empty())
        .ok_or_else(|| invalid("workspace_id is required"))?;
    let project = cfg["project_root"]
        .as_str()
        .ok_or_else(|| invalid("project_root is required"))?;
    if location(root, control, project)? != root {
        return Err(scope("workspace project_root differs from isolated root"));
    }
    let profile_ref = cfg["profile"]
        .as_str()
        .filter(|s| relative(s))
        .ok_or_else(|| invalid("profile path must remain in the control directory"))?;
    let profile = read_record(root, &control.join(profile_ref))?;
    if profile["protocol"] != "qiming.profile/1"
        || !profile["collections"].is_object()
        || !profile["mappings"].is_object()
    {
        return Err(invalid(
            "profile requires protocol, collections and mappings",
        ));
    }
    Ok((cfg, profile))
}

pub(crate) fn site_member(ctx: &Context, member_id: &str) -> Result<Value, Failure> {
    if member_id.is_empty() || member_id.contains(['/', '\0']) || matches!(member_id, "." | "..") {
        return Err(invalid("member_id must be a single file name"));
    }
    let (cfg, profile) = configuration(&ctx.root, &ctx.control.join("workspace.json"))?;
    if cfg["workspace_id"] != ctx.workspace_id {
        return Err(scope("Workspace identity changed"));
    }
    let members = &profile["collections"]["members"];
    if members["codec"] != "json" {
        return Err(scope("members must be a mapped JSON collection"));
    }
    let alias = members["root"]
        .as_str()
        .ok_or_else(|| invalid("members collection has no root"))?;
    let entry = &cfg["roots"][alias];
    let location_text = entry["location"]
        .as_str()
        .ok_or_else(|| invalid("members root is not registered"))?;
    let base = location(&ctx.root, &ctx.control, location_text)?;
    let directory = members
        .get("directory")
        .map_or(Some("."), Value::as_str)
        .filter(|d| relative(d))
        .ok_or_else(|| invalid("unsafe members collection directory"))?;
    let directory = PathBuf::from_iter(parts(Path::new(directory)));
    let relative = directory.join(format!("{member_id}.json"));
    if !within_collection(
        &profile,
        members,
        &directory,
        relative
            .to_str()
            .ok_or_else(|| invalid("invalid member path"))?,
    )? {
        return Err(scope("member is outside the mapped members collection"));
    }
    let member = read_record(&ctx.root, &base.join(relative))?;
    if member["type"] != "member" || member["id"] != member_id {
        return Err(scope("mapped member identity differs from requested site"));
    }
    Ok(member)
}

pub fn context(root: &Path, manifest: &Path, work_ref: &Value) -> Result<Context, Failure> {
    let (cfg, profile) = configuration(root, manifest)?;
    let control = manifest.parent().expect("verified control directory");
    let workspace_id = cfg["workspace_id"]
        .as_str()
        .expect("verified workspace identity");
    let work = profile["collections"]
        .get("work")
        .ok_or_else(|| invalid("'work'"))?;
    let alias = work["root"]
        .as_str()
        .ok_or_else(|| invalid("work collection has no root"))?;
    if work["codec"] != "json" || work_ref["root"] != alias {
        return Err(scope(
            "This work collection is read-only or has a different root; log requires a mapped JSON work record. Keep Markdown content and map a JSON sidecar explicitly.",
        ));
    }
    let directory_text = work["directory"]
        .as_str()
        .filter(|p| relative(p))
        .ok_or_else(|| invalid("unsafe work collection directory"))?;
    let directory = PathBuf::from_iter(parts(Path::new(directory_text)));
    let requested = work_ref["path"]
        .as_str()
        .ok_or_else(|| invalid("invalid file locator"))?;
    if !within_collection(&profile, work, &directory, requested)? {
        let mut problem = scope("target is outside the mapped work collection");
        problem.hint = Some(format!(
            "work_ref.path is relative to registered root '{alias}', not the collection directory. Include directory '{directory_text}', e.g. {}/w-0001.json; check codec and exclusions too.",
            if directory.as_os_str().is_empty() {
                ".".to_owned()
            } else {
                directory.display().to_string()
            }
        ));
        return Err(problem);
    }
    if work_ref["kind"] != "file" {
        return Err(invalid("invalid file locator"));
    }
    let entry = &cfg["roots"][alias];
    if entry["access"] != "read-write" {
        return Err(invalid("root is unavailable or read-only"));
    }
    let base = location(
        root,
        control,
        entry["location"]
            .as_str()
            .ok_or_else(|| invalid(format!("root alias lacks location: {alias}")))?,
    )?;
    let mut target = base;
    for name in parts(Path::new(requested)) {
        target.push(name);
        match fs::symlink_metadata(&target) {
            Ok(meta) if meta.is_symlink() => return Err(invalid("symlink in file path")),
            Ok(_) => (),
            Err(e) if e.kind() == ErrorKind::NotFound => {
                return Err(Failure::new(
                    "conflict",
                    "NOT_FOUND",
                    "work record does not exist",
                ));
            }
            Err(e) => return Err(invalid(e.to_string())),
        }
    }
    let meta = fs::symlink_metadata(&target).map_err(|e| invalid(e.to_string()))?;
    if !meta.is_file() || meta.nlink() != 1 {
        return Err(invalid("target is not an unshared regular file"));
    }
    Ok(Context {
        root: root.to_owned(),
        control: control.to_owned(),
        target,
        workspace_id: workspace_id.to_owned(),
        work_ref: work_ref.clone(),
    })
}

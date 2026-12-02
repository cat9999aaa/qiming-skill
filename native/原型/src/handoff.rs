//! Read a registered site's latest handoff from the owning management workspace.
use crate::{envelope, manifest::Record, scope, search, search_store::Store};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    env, fs, io,
    path::{Component, Path, PathBuf},
    process::Command,
};

type Failure = (&'static str, String);
type Result<T> = std::result::Result<T, Failure>;

fn invalid(message: impl Into<String>) -> Failure {
    ("INVALID_INPUT", message.into())
}

fn required<'a>(value: &'a Value, key: &str) -> Result<&'a str> {
    value[key]
        .as_str()
        .filter(|s| !s.is_empty())
        .ok_or_else(|| invalid(format!("Missing string field: {key}")))
}

fn read_json(path: &Path) -> Result<Value> {
    let bytes = fs::read(path).map_err(|e| ("IO_ERROR", format!("{}: {e}", path.display())))?;
    serde_json::from_slice::<Record>(&bytes)
        .map(|r| r.0)
        .map_err(|_| invalid(format!("Invalid JSON: {}", path.display())))
}

fn exact_record(
    store: &Store,
    manifest: &Path,
    workspace: &str,
    collection: &str,
    key: &str,
) -> Result<Option<(Value, Value)>> {
    let args =
        json!({"ref":{"workspace_id":workspace,"id":key},"collections":[collection],"limit":2});
    let reply = search::run(manifest, &args, "");
    if reply["status"] != "ok" {
        return Err((
            "INCOMPLETE_LOOKUP",
            format!(
                "Cannot establish a unique record in {collection}: {}",
                reply["diagnostics"]
            ),
        ));
    }
    let items = reply["result"]["items"]
        .as_array()
        .ok_or_else(|| invalid("Missing search items"))?;
    let item = match items.as_slice() {
        [] => return Ok(None),
        [item] => item,
        _ => {
            return Err((
                "AMBIGUOUS_RECORD",
                format!("Multiple {collection} records have ID {key}"),
            ));
        }
    };
    let raw = store
        .raw_record(&item["record_locator"])
        .map_err(|_| invalid("Cannot read registered record"))?;
    if item["record_fingerprint"] != format!("{:x}", Sha256::digest(&raw)) {
        return Err((
            "SOURCE_CHANGED",
            format!("Record changed after lookup: {key}"),
        ));
    }
    let record = serde_json::from_slice::<Record>(&raw)
        .map_err(|_| invalid("Site handoff requires a JSON record"))?
        .0;
    Ok(Some((record, item["record_locator"].clone())))
}

fn verify_site(site: &Value) -> Result<(PathBuf, Value)> {
    let dir = fs::canonicalize(required(site, "source_root")?)
        .map_err(|_| invalid("Site source root missing"))?;
    if env::current_dir().and_then(fs::canonicalize).ok().as_ref() != Some(&dir) {
        return Err((
            "SCOPE_MISMATCH",
            "Run this request in the registered site's source directory".into(),
        ));
    }
    let cli = env::var_os("ORCA_CLI_COMMAND").unwrap_or_else(|| "orca-ide".into());
    let proc = Command::new(cli)
        .args(["worktree", "current", "--environment", "local", "--json"])
        .output()
        .map_err(|e| ("HOST_UNAVAILABLE", e.to_string()))?;
    let response: Value = serde_json::from_slice(&proc.stdout).map_err(|_| {
        (
            "HOST_UNAVAILABLE",
            "Cannot read current Orca workspace".into(),
        )
    })?;
    let row = &response["result"]["worktree"];
    if !proc.status.success()
        || response["ok"] != true
        || row["path"].as_str() != dir.to_str()
        || row["projectId"] != required(site, "orca_project_id")?
        || row["address"]["environment"] != "local"
        || row["address"]["worktree"] != required(site, "orca_selector")?
    {
        return Err((
            "SCOPE_MISMATCH",
            "Current Orca project, address and source directory must match this member".into(),
        ));
    }
    Ok((
        dir,
        json!({"project_id":row["projectId"],"worktree":row["address"]["worktree"]}),
    ))
}

// Only fingerprint ordinary files. Missing, moved or changed evidence remains visible.
fn open_registered(path: &Path) -> io::Result<fs::File> {
    if fs::canonicalize(path)? != path || !fs::metadata(path)?.is_file() {
        return Err(io::Error::other(
            "not a regular file at its registered path",
        ));
    }
    fs::File::open(path)
}

fn fingerprint(path: &Path, expected: Option<&str>, hash: io::Result<String>) -> Value {
    let state = match (&hash, expected) {
        (Err(_), _) => "unavailable",
        (Ok(_), None) => "no_saved_fingerprint",
        (Ok(current), Some(saved)) if current == saved => "verified",
        _ => "changed",
    };
    json!({"path":path,"expected_sha256":expected,"actual_sha256":hash.ok(),"state":state})
}

fn evidence(path: &Path, expected: Option<&str>) -> Value {
    let hash = open_registered(path).and_then(|mut file| {
        let mut hasher = Sha256::new();
        io::copy(&mut file, &mut hasher)?;
        Ok(format!("{:x}", hasher.finalize()))
    });
    fingerprint(path, expected, hash)
}

fn historical_reports(
    manifest: &Path,
    catalog: &str,
    member_id: &str,
    dir: &Path,
    registered: &[PathBuf],
) -> Result<Vec<Value>> {
    let control = manifest
        .parent()
        .ok_or_else(|| invalid("Missing control directory"))?;
    let scope = scope::check(manifest, control).map_err(invalid)?;
    if scope["active"] != true {
        return Err(invalid("Cannot establish catalog scope"));
    }
    let root = Path::new(required(&scope, "project_root")?);
    let relative = Path::new(catalog);
    if relative.is_absolute()
        || relative
            .components()
            .any(|part| part == Component::ParentDir)
    {
        return Err(invalid(
            "report_catalog must be relative to the management project",
        ));
    }
    let catalog_file = fs::canonicalize(root.join(relative))
        .map_err(|_| invalid("Cannot locate the report catalog"))?;
    if !catalog_file.starts_with(root) {
        return Err(invalid("Report catalog is outside the management project"));
    }
    let catalog = read_json(&catalog_file)?;
    let site = &catalog["sites"][member_id];
    if site["source_root"].as_str() != dir.to_str() {
        return Err((
            "SCOPE_MISMATCH",
            "Catalog site identity differs from registered member".into(),
        ));
    }
    let observations = site["recorded_observations"]
        .as_array()
        .ok_or_else(|| invalid("Missing recorded observations"))?;
    let mut out = Vec::new();
    for entry in observations {
        let report = &entry["report"];
        let path = Path::new(required(report, "path")?);
        if !path.is_absolute()
            || path.extension().is_none_or(|x| x != "json")
            || path.components().any(|x| x == Component::ParentDir)
            || !(path.starts_with(dir) || registered.iter().any(|p| p.parent() == path.parent()))
        {
            return Err(invalid(
                "Historical report is outside registered site evidence directories",
            ));
        }
        let expected = Some(required(report, "sha256")?);
        let data = open_registered(path).and_then(|mut file| {
            let mut bytes = Vec::new();
            io::Read::read_to_end(&mut file, &mut bytes)?;
            Ok(bytes)
        });
        let mut item = match data {
            Err(error) => fingerprint(path, expected, Err(error)),
            Ok(bytes) => {
                let hash = format!("{:x}", Sha256::digest(&bytes));
                let mut item = fingerprint(path, expected, Ok(hash));
                if item["state"] == "verified" {
                    let raw: Value = serde_json::from_slice(&bytes)
                        .map_err(|_| invalid("Invalid browser report JSON"))?;
                    let summary = &raw["summary"];
                    if !raw["passed"].is_boolean()
                        || !summary["passedPages"].is_u64()
                        || !raw["expectedPageCount"].is_u64()
                    {
                        return Err(invalid("Unsupported historical browser report format"));
                    }
                    item["recorded_at"] = raw["at"].clone();
                    item["historical_passed"] = raw["passed"].clone();
                    item["passed_pages"] = summary["passedPages"].clone();
                    item["expected_pages"] = raw["expectedPageCount"].clone();
                    item["broken_images"] = summary["totalBrokenImages"].clone();
                    item["failed_interactions"] = summary["failedInteractionProfiles"].clone();
                }
                item
            }
        };
        item["catalog_path"] = json!(relative);
        out.push(item);
    }
    Ok(out)
}

fn history(site: &Value, member_id: &str, dir: &Path) -> Result<Value> {
    let manifest_path = Path::new(required(site, "history_manifest")?);
    let control = manifest_path
        .parent()
        .ok_or_else(|| invalid("Missing history control directory"))?;
    let scope = scope::check(manifest_path, control).map_err(invalid)?;
    if scope["active"] != true || !dir.starts_with(required(&scope, "project_root")?) {
        return Err((
            "SCOPE_MISMATCH",
            "Site and registered history workspace differ".into(),
        ));
    }
    let mut out =
        json!({"workspace_id":scope["workspace_id"],"manifest":manifest_path,"work":null});
    if site["history_work"].is_null() {
        return Ok(out);
    }
    let settings = read_json(manifest_path)?;
    let profile = control
        .join(required(&settings, "profile")?)
        .canonicalize()
        .map_err(|_| invalid("Missing history profile"))?;
    if !profile.starts_with(control) {
        return Err(invalid("History profile outside its control directory"));
    }
    let profile = read_json(&profile)?;
    let alias = required(&profile["collections"]["work"], "root")?;
    let root = control
        .join(required(&settings["roots"][alias], "location")?)
        .canonicalize()
        .map_err(|_| invalid("Missing history work root"))?;
    let path = Path::new(required(site, "history_work")?);
    let relative = path
        .strip_prefix(&root)
        .map_err(|_| invalid("History work is outside its registered root"))?;
    let store = Store::open(manifest_path).map_err(|_| invalid("Invalid history workspace"))?;
    let raw = store
        .raw_record(&json!({"kind":"file","collection":"work","root":alias,"path":relative}))
        .map_err(|_| invalid("Cannot read registered history work"))?;
    let record = serde_json::from_slice::<Record>(&raw)
        .map_err(|_| invalid("Invalid history work"))?
        .0;
    if record["type"] != "work"
        || !(record["members"]
            .as_array()
            .is_some_and(|v| v.iter().any(|m| m == member_id))
            || record["extensions"]["member_id"] == member_id)
    {
        return Err((
            "SCOPE_MISMATCH",
            "Shared history task has no membership link to this site".into(),
        ));
    }
    out["work"] = json!({"id":record["id"],"path":path,"verified_utc":record["verified_utc"],"sha256":format!("{:x}",Sha256::digest(raw))});
    Ok(out)
}

fn summarize(manifest: &Path, args: &Value) -> Result<Value> {
    let member_id = required(args, "member_id")?;
    let manifest = fs::canonicalize(manifest).map_err(|_| invalid("Workspace manifest missing"))?;
    let settings = read_json(&manifest)?;
    if settings["protocol"] != "qiming.workspace/1" || settings["state"] != "ready" {
        return Err(invalid("Workspace is not ready"));
    }
    let workspace = required(&settings, "workspace_id")?;
    let store = Store::open(&manifest).map_err(|_| invalid("Cannot load project profile"))?;
    let member_collection = args["member_collection"].as_str().unwrap_or("members");
    let work_collection = args["work_collection"].as_str().unwrap_or("work");
    let (member, member_locator) =
        exact_record(&store, &manifest, workspace, member_collection, member_id)?
            .ok_or_else(|| invalid("Site member not found in this workspace"))?;
    let site = &member["extensions"]["site_handoff"];
    let (dir, host) = verify_site(site)?;
    let history = history(site, member_id, &dir)?;
    let work_id = format!("handoff-{member_id}");
    let work = exact_record(&store, &manifest, workspace, work_collection, &work_id)?;
    let (state, done, next, id, at, paths, hashes, locator) = if let Some((work, loc)) = &work {
        if work["type"] != "work" || work["members"] != json!([member_id]) {
            return Err(("SCOPE_MISMATCH", "Handoff belongs to another member".into()));
        }
        let e = work["handoffs"]
            .as_array()
            .and_then(|v| v.last())
            .ok_or_else(|| invalid("Registered handoff has no events"))?;
        (
            "handoff",
            required(e, "done")?,
            required(e, "next")?,
            Some(required(e, "id")?),
            e.get("at"),
            &e["evidence"],
            &e["evidence_sha256"],
            Some(loc),
        )
    } else {
        (
            "baseline",
            required(&site["baseline"], "done")?,
            required(&site["baseline"], "next")?,
            None,
            None,
            &site["evidence"],
            &site["evidence_sha256"],
            None,
        )
    };
    let registered = site["evidence"]
        .as_array()
        .ok_or_else(|| invalid("Member evidence must be an array"))?
        .iter()
        .map(|p| {
            p.as_str()
                .map(|s| dir.join(s))
                .ok_or_else(|| invalid("Invalid registered evidence path"))
        })
        .collect::<Result<Vec<_>>>()?;
    let mut files = Vec::new();
    for p in paths
        .as_array()
        .filter(|a| !a.is_empty())
        .ok_or_else(|| invalid("No handoff evidence"))?
    {
        let raw = p
            .as_str()
            .ok_or_else(|| invalid("Invalid handoff evidence path"))?;
        let path = dir.join(raw);
        if path.components().any(|c| c == Component::ParentDir)
            || !(path.starts_with(&dir) || registered.contains(&path))
        {
            return Err((
                "SCOPE_MISMATCH",
                "Evidence belongs to a different site".into(),
            ));
        }
        files.push(evidence(
            &path,
            hashes
                .get(raw)
                .or_else(|| hashes.get(path.to_string_lossy().as_ref()))
                .and_then(Value::as_str),
        ));
    }
    let reports = match args.get("report_catalog") {
        Some(value) => historical_reports(
            &manifest,
            value
                .as_str()
                .ok_or_else(|| invalid("Invalid report_catalog"))?,
            member_id,
            &dir,
            &registered,
        )?,
        None => Vec::new(),
    };
    Ok(
        json!({"workspace_id":workspace,"member_id":member_id,"name":member["name"],"source_root":dir,
        "orca":host,"member_record":member_locator,"work_record":locator,"basis":state,"handoff_id":id,
        "saved_at":at,"done":done,"next":next,"evidence":files,"historical_reports":reports,
        "history":history,"history_note":site["history_note"]}),
    )
}

pub fn run(manifest: &Path, args: &Value, id: &str) -> Value {
    match summarize(manifest, args) {
        Ok(result) => {
            let complete = ["evidence", "historical_reports"].iter().all(|k| {
                result[k]
                    .as_array()
                    .is_some_and(|a| a.iter().all(|v| v["state"] == "verified"))
            });
            if complete {
                envelope(id, "ok", result, json!([]))
            } else {
                envelope(
                    id,
                    "partial",
                    result,
                    json!([{"code":"EVIDENCE_NOT_VERIFIED","message":"Inspect each evidence fingerprint before continuing"}]),
                )
            }
        }
        Err((code, message)) => {
            let status = if matches!(
                code,
                "SCOPE_MISMATCH" | "SOURCE_CHANGED" | "AMBIGUOUS_RECORD" | "INCOMPLETE_LOOKUP"
            ) {
                "conflict"
            } else {
                "error"
            };
            envelope(
                id,
                status,
                Value::Null,
                json!([{"code":code,"message":message}]),
            )
        }
    }
}

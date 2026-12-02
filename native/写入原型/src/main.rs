mod event;
#[path = "../../原型/src/manifest.rs"]
mod manifest;
#[path = "../../原型/src/scope.rs"]
mod scope;
mod site;
mod target;
mod transaction;

use serde_json::{Value, json};
use std::{
    env,
    io::{self, Read},
    path::{Path, PathBuf},
    process::ExitCode,
};

pub struct Context {
    pub root: PathBuf,
    pub control: PathBuf,
    pub target: PathBuf,
    pub workspace_id: String,
    pub work_ref: Value,
}

#[derive(Debug)]
pub struct Failure {
    pub status: String,
    pub code: String,
    pub message: String,
    pub hint: Option<String>,
    pub locator: Option<String>,
}

impl Failure {
    pub fn new(status: &str, code: &str, message: impl Into<String>) -> Self {
        Self {
            status: status.into(),
            code: code.into(),
            message: message.into(),
            hint: None,
            locator: None,
        }
    }

    fn response(self) -> Value {
        let mut diag = json!({"code":self.code,"message":self.message,"locator":self.locator,
            "retryable":false,"details":{}});
        if let Some(hint) = self.hint {
            diag["hint"] = hint.into();
        }
        json!({"status":self.status,"result":null,"changed":[],"diagnostics":[diag]})
    }
}

fn invalid(reason: &str) -> Failure {
    Failure::new("error", "INVALID_INPUT", reason)
}

fn scope_error(reason: &str) -> Failure {
    Failure::new("conflict", "SCOPE_MISMATCH", reason)
}

fn record(root: &Path, path: &Path) -> Result<Value, Failure> {
    let data = target::read_bytes(root, path)?;
    serde_json::from_slice::<manifest::Record>(&data)
        .map(|r| r.0)
        .map_err(|_| invalid("Invalid or ambiguous JSON object"))
}

// Reject the write before creating locks, directories or transaction files. A copied
// workspace may keep its original ID, so both the identity and directory must match.
fn fixture_root(
    root: &Path,
    requested: &Path,
    args: &Value,
) -> Result<(PathBuf, PathBuf, String), Failure> {
    if !root.is_absolute()
        || root
            != root
                .canonicalize()
                .map_err(|_| scope_error("Unknown isolated root"))?
        || env::current_dir().ok().as_deref() != Some(root)
    {
        return Err(scope_error("Run from the exact isolated root"));
    }
    let marker = root.join(".qiming-write-fixture.json");
    let manifest = root.join(".qiming/workspace.json");
    let requested = root.join(requested);
    if requested != manifest
        || [&marker, &manifest]
            .into_iter()
            .any(|p| !p.is_file() || p.canonicalize().ok().as_ref() != Some(p))
    {
        return Err(scope_error(
            "The request must name this marked fixture's workspace manifest",
        ));
    }
    let marker = record(root, &marker)?;
    let checked = scope::check(&manifest, root).map_err(scope_error)?;
    let id = checked["workspace_id"]
        .as_str()
        .filter(|id| !id.is_empty())
        .ok_or_else(|| scope_error("No active workspace at this fixture root"))?;
    if checked["active"] != true
        || checked["project_root"].as_str() != root.to_str()
        || marker["protocol"] != "qiming.write-fixture/1"
        || marker["workspace_id"] != id
        || ["workspace_id", "expected_workspace_id"]
            .iter()
            .any(|k| args.get(*k).is_some_and(|v| v != id))
    {
        return Err(scope_error(
            "The fixture marker, project root and workspace identity must agree",
        ));
    }
    Ok((root.to_owned(), manifest, id.to_owned()))
}

fn dispatch(request: &Value, root: &Path) -> Result<Value, Failure> {
    let args = &request["args"];
    if request["protocol"] != "qiming.tool/1" || !args.is_object() {
        return Err(invalid("Invalid request protocol or arguments"));
    }
    let op = request["op"].as_str().unwrap_or("");
    if !matches!(op, "log_event" | "handoff_save" | "reconcile") {
        return Err(invalid("Unsupported operation"));
    }
    let path = request["workspace_manifest"]
        .as_str()
        .ok_or_else(|| invalid("Missing workspace_manifest"))?;
    let (root, manifest, id) = fixture_root(root, Path::new(path), args)?;
    let work_ref = if op == "log_event" {
        event::validate_args(args)?;
        args["work_ref"].clone()
    } else if op == "handoff_save" {
        args["work_ref"].clone()
    } else {
        transaction::journal_work_ref(manifest.parent().expect("fixture manifest parent"), args)?
    };
    if work_ref
        .get("workspace_id")
        .is_some_and(|v| v != id.as_str())
    {
        return Err(scope_error(
            "The work reference belongs to another workspace",
        ));
    }
    let ctx = target::context(&root, &manifest, &work_ref)?;
    if ctx.workspace_id != id {
        return Err(scope_error("Workspace identity changed"));
    }
    if op == "log_event" {
        event::log(&ctx, args)
    } else if op == "handoff_save" {
        site::save(&ctx, args)
    } else {
        if args.get("work_ref").is_some_and(|v| v != &work_ref) {
            return Err(scope_error(
                "The supplied work reference differs from the journal",
            ));
        }
        transaction::reconcile(&ctx, args)
    }
}

fn protocol_response(id: &str, result: Result<Value, Failure>) -> Value {
    let mut body = result.unwrap_or_else(Failure::response);
    for diag in body["diagnostics"].as_array_mut().into_iter().flatten() {
        if diag.get("hint").is_none() {
            let hint = match diag["code"].as_str() {
                Some("WRITE_CONFLICT") => {
                    "Re-read the file and compare changes before preparing a new plan."
                }
                Some("INVALID_INPUT") => {
                    "Check operation arguments against references/tools.md and references/quickstart.md."
                }
                Some("IO_ERROR") => {
                    "Check file permissions and paths; retry only after resolving the cause."
                }
                Some("SECRET_VALUE_FORBIDDEN") => {
                    "Use credential_ref with a provider and opaque ID; never paste the credential value."
                }
                Some("SCOPE_MISMATCH") => {
                    "Check profile.json collection root, directory, codec and exclusions."
                }
                _ => "Inspect the named record and diagnostic details before retrying.",
            };
            diag["hint"] = hint.into();
        }
    }
    json!({"protocol":"qiming.tool/1","request_id":id,"status":body["status"],"result":body["result"],
        "diagnostics":body["diagnostics"],"changed":body["changed"],"run_id":body["run_id"]})
}

fn main() -> ExitCode {
    let argv: Vec<_> = env::args_os().skip(1).collect();
    let [flag, root, input] = argv.as_slice() else {
        eprintln!("usage: qiming-write --isolated-root /absolute/fixture --stdin");
        return ExitCode::from(2);
    };
    if flag != "--isolated-root" || input != "--stdin" {
        return ExitCode::from(2);
    }
    let mut data = Vec::new();
    let req = io::stdin()
        .read_to_end(&mut data)
        .ok()
        .and_then(|_| serde_json::from_slice::<manifest::Record>(&data).ok());
    let reply = match req {
        Some(manifest::Record(request)) => protocol_response(
            request["request_id"].as_str().unwrap_or(""),
            dispatch(&request, Path::new(root)),
        ),
        None => protocol_response("", Err(invalid("Unable to read a valid JSON request"))),
    };
    println!("{reply}");
    ExitCode::from(match reply["status"].as_str() {
        Some("ok" | "ok_with_warnings") => 0,
        Some("conflict") => 3,
        Some("partial") => 4,
        _ => 2,
    })
}

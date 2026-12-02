mod handoff;
mod manifest;
mod scope;
mod search;
mod search_store;

use serde_json::{Value, json};
use std::{
    fs,
    io::{self, Read},
    path::Path,
    process::ExitCode,
};

const PROTOCOL: &str = "qiming.tool/1";

fn envelope(id: &str, status: &str, result: Value, diagnostics: Value) -> Value {
    json!({"protocol":PROTOCOL,"request_id":id,"status":status,"result":result,
        "diagnostics":diagnostics,"changed":[],"run_id":null})
}

fn error(id: &str, code: &str, message: &str) -> Value {
    let hint = if code == "INVALID_INPUT" {
        "Check operation arguments against references/tools.md and references/quickstart.md."
    } else {
        "Use the authoritative project Python CLI for this input."
    };
    envelope(
        id,
        "error",
        Value::Null,
        json!([{"code":code,"message":message,"locator":null,
        "retryable":false,"details":{},"hint":hint}]),
    )
}

fn dispatch(request: Value) -> Value {
    if !request.is_object() {
        return error("", "INVALID_INPUT", "Unable to read a valid JSON request");
    }
    let id = request["request_id"].as_str().unwrap_or("");
    if request["protocol"] != PROTOCOL || !request["args"].is_object() {
        return error(id, "INVALID_INPUT", "Invalid request protocol or arguments");
    }
    let op = request["op"].as_str();
    if !matches!(op, Some("scope_check" | "search" | "handoff_summary")) {
        return error(
            id,
            "UNSUPPORTED_OPERATION",
            "Supported operations: scope_check, search, handoff_summary",
        );
    }
    let check_path = |object: &Value, key: &str| {
        if object.get(key).is_none() {
            return Some(error(id, "INVALID_INPUT", &format!("'{key}'")));
        }
        if object[key].as_str().is_none() {
            return Some(error(
                id,
                "UNSUPPORTED_INPUT",
                "path arguments must be strings",
            ));
        }
        None
    };
    if let Some(reply) = check_path(&request, "workspace_manifest") {
        if op == Some("search")
            && let Some(path) = request.get("workspace_manifest")
        {
            return error(
                id,
                "INVALID_INPUT",
                &format!(
                    "argument should be a str or an os.PathLike object where __fspath__ returns a str, not '{}'",
                    search::py_type(path)
                ),
            );
        }
        return reply;
    }
    let manifest = Path::new(request["workspace_manifest"].as_str().unwrap());
    match op {
        Some("search") => return search::run(manifest, &request["args"], id),
        Some("handoff_summary") => return handoff::run(manifest, &request["args"], id),
        _ => {}
    }
    if let Some(reply) = check_path(&request["args"], "start_dir") {
        return reply;
    }
    let start = request["args"]["start_dir"].as_str().unwrap();
    match scope::check(manifest, Path::new(start)) {
        Ok(scope) => envelope(id, "ok", scope, json!([])),
        Err(reason) => error(id, "UNSUPPORTED_INPUT", reason),
    }
}

fn main() -> ExitCode {
    let mut args = std::env::args_os().skip(1);
    let read = match (args.next(), args.next(), args.next()) {
        (Some(flag), None, None) if flag == "--stdin" => {
            let mut bytes = Vec::new();
            io::stdin().read_to_end(&mut bytes).map(|_| bytes)
        }
        (Some(flag), Some(path), None) if flag == "--request" => fs::read(path),
        _ => {
            eprintln!("usage: qiming-scope --stdin | --request FILE");
            return ExitCode::from(2);
        }
    };
    let invalid = || error("", "INVALID_INPUT", "Unable to read a valid JSON request");
    let reply = match read {
        Ok(bytes) => match serde_json::from_slice::<Value>(&bytes) {
            Ok(request) => dispatch(request),
            Err(reason)
                if manifest::parser_limit(&reason)
                    || bytes.windows(3).any(|word| word == b"NaN")
                    || bytes.windows(8).any(|word| word == b"Infinity") =>
            {
                error(
                    "",
                    "UNSUPPORTED_INPUT",
                    "request exceeds this JSON parser's supported input",
                )
            }
            Err(_) => invalid(),
        },
        Err(_) => invalid(),
    };
    println!("{reply}");
    match reply["status"].as_str() {
        Some("ok" | "ok_with_warnings") => ExitCode::SUCCESS,
        Some("conflict") => ExitCode::from(3),
        Some("partial") => ExitCode::from(4),
        _ => ExitCode::from(2),
    }
}

//! Save the same structured handoff read by the existing site resume command.
use crate::{Context, Failure, event, invalid, scope_error, target, transaction};
use chrono::{DateTime, SecondsFormat, Utc};
use serde_json::{Map, Value, json};
use sha2::{Digest, Sha256};
use std::{env, path::Component, process::Command, time::SystemTime};

fn required<'a>(v: &'a Value, key: &str) -> Result<&'a str, Failure> {
    v[key]
        .as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| {
            Failure::new(
                "error",
                "INVALID_INPUT",
                format!("Missing nonempty field: {key}"),
            )
        })
}

fn identifier(s: &str) -> bool {
    !s.is_empty()
        && s.chars().count() <= 120
        && s != "."
        && s != ".."
        && s.chars()
            .all(|c| c.is_alphanumeric() || matches!(c, '.' | '_' | '-'))
}

pub(crate) fn verify_registered(ctx: &Context, member: &str) -> Result<(), Failure> {
    if !identifier(member) {
        return Err(invalid("Invalid member ID"));
    }
    let data = target::site_member(ctx, member)?;
    let site = &data["extensions"]["site_handoff"];
    let name = format!("handoff-{member}.json");
    if ctx.target.file_name().and_then(|s| s.to_str()) != Some(&name)
        || site["source_root"].as_str() != ctx.root.to_str()
    {
        return Err(scope_error(
            "The registered member, site root and handoff file must agree",
        ));
    }
    let orca = env::var_os("ORCA_CLI_COMMAND").unwrap_or_else(|| "orca-ide".into());
    let host = Command::new(orca)
        .args(["worktree", "current", "--environment", "local", "--json"])
        .output()
        .map_err(|e| Failure::new("error", "HOST_UNAVAILABLE", e.to_string()))?;
    let observed: Value = serde_json::from_slice(&host.stdout).map_err(|_| {
        Failure::new(
            "error",
            "HOST_UNAVAILABLE",
            "Orca returned no workspace identity",
        )
    })?;
    let row = &observed["result"]["worktree"];
    if !host.status.success()
        || observed["ok"] != true
        || row["address"]["environment"] != "local"
        || row["path"].as_str() != ctx.root.to_str()
        || row["projectId"] != required(site, "orca_project_id")?
        || row["address"]["worktree"] != required(site, "orca_selector")?
    {
        return Err(scope_error(
            "Orca workspace and site member do not match this copy",
        ));
    }
    Ok(())
}

fn fingerprints(ctx: &Context, evidence: &Value) -> Result<Map<String, Value>, Failure> {
    let values = evidence
        .as_array()
        .filter(|v| !v.is_empty())
        .ok_or_else(|| invalid("Provide at least one evidence file"))?;
    let mut hashes = Map::new();
    for value in values {
        let raw = value
            .as_str()
            .filter(|v| !v.is_empty())
            .ok_or_else(|| invalid("Invalid evidence path"))?;
        let path = ctx.root.join(raw);
        let rel = path
            .strip_prefix(&ctx.root)
            .map_err(|_| scope_error("Evidence must be in the isolated site copy"))?;
        for part in rel.components() {
            let Component::Normal(part) = part else {
                return Err(scope_error("Invalid evidence path"));
            };
            let name = part.to_string_lossy().to_lowercase();
            if name.starts_with('.')
                || name.ends_with(".key")
                || name.ends_with(".pem")
                || ["password", "credential", "secret", "私钥", "凭据", "密码"]
                    .iter()
                    .any(|s| name.contains(s))
            {
                return Err(scope_error("Evidence must be an ordinary site asset"));
            }
        }
        if path == ctx.target || path.starts_with(&ctx.control) {
            return Err(scope_error(
                "A management record cannot serve as site evidence",
            ));
        }
        let key = path
            .to_str()
            .ok_or_else(|| invalid("Non-UTF-8 evidence path"))?;
        let bytes = target::read_bytes(&ctx.root, &path)?;
        hashes.insert(
            key.to_owned(),
            json!(format!("{:x}", Sha256::digest(bytes))),
        );
    }
    Ok(hashes)
}

pub fn save(ctx: &Context, args: &Value) -> Result<Value, Failure> {
    let member = required(args, "member_id")?;
    let id = required(args, "id")?;
    if !identifier(id) {
        return Err(invalid("Invalid handoff ID"));
    }
    let key = format!("handoff:{id}");
    verify_registered(ctx, member)?;
    let done = required(args, "done")?;
    let next = required(args, "next")?;
    let hashes = fingerprints(ctx, &args["evidence"])?;
    let paths: Vec<_> = hashes.keys().cloned().collect();
    let mut facts =
        json!({"id":id,"done":done,"next":next,"evidence":paths,"evidence_sha256":hashes});
    if let Some(response) = transaction::pending(ctx, &key)? {
        return Ok(response);
    }
    let before = target::read_bytes(&ctx.root, &ctx.target)?;
    let mut record = event::decode_record(&before)?;
    if record["id"] != format!("handoff-{member}")
        || record["type"] != "work"
        || record["members"] != json!([member])
    {
        return Err(scope_error("Work record belongs to a different site"));
    }
    let events = record["handoffs"]
        .as_array_mut()
        .ok_or_else(|| invalid("Missing handoffs array"))?;
    if let Some(existing) = events.iter().find(|e| e["id"] == id) {
        if let Some(response) = transaction::pending(ctx, &key)? {
            return Ok(response);
        }
        if ["id", "done", "next", "evidence", "evidence_sha256"]
            .iter()
            .any(|k| existing[*k] != facts[*k])
        {
            return Err(Failure::new(
                "conflict",
                "WRITE_CONFLICT",
                "Handoff ID already has different facts",
            ));
        }
        return Ok(
            json!({"status":"ok","result":{"handoff_id":id,"already_recorded":true},"diagnostics":[],"changed":[]}),
        );
    }
    if let Some(expected) = args.get("expected_sha256").filter(|v| !v.is_null())
        && expected != &format!("{:x}", Sha256::digest(&before))
    {
        return Err(Failure::new(
            "conflict",
            "WRITE_CONFLICT",
            "Work record changed since it was read",
        ));
    }
    facts["at"] = DateTime::<Utc>::from(SystemTime::now())
        .to_rfc3339_opts(SecondsFormat::Secs, false)
        .into();
    events.push(facts);
    record["summary"] = done.into();
    record["next"] = next.into();
    let issues = event::credential_issues(&record);
    if !issues.is_empty() {
        return Ok(json!({"status":"conflict","result":null,"diagnostics":issues,"changed":[]}));
    }
    let after = event::encode_record(&record)?;
    let mut reply = transaction::commit(ctx, &before, &after, &key)?;
    if reply["status"] == "ok" {
        reply["result"]["handoff_id"] = id.into();
    }
    Ok(reply)
}

pub(crate) fn verify_candidate(ctx: &Context, bytes: &[u8], id: &str) -> Result<(), Failure> {
    let work = event::decode_record(bytes)?;
    let member = work["members"]
        .as_array()
        .filter(|ids| ids.len() == 1)
        .and_then(|ids| ids[0].as_str())
        .ok_or_else(|| scope_error("Missing handoff membership"))?;
    verify_registered(ctx, member)?;
    let handoff = work["handoffs"]
        .as_array()
        .and_then(|events| events.iter().find(|e| e["id"] == id))
        .ok_or_else(|| invalid("Missing handoff in the prepared record"))?;
    if handoff["evidence_sha256"] != Value::Object(fingerprints(ctx, &handoff["evidence"])?) {
        return Err(Failure::new(
            "conflict",
            "WRITE_CONFLICT",
            "Site evidence changed after preparation",
        ));
    }
    Ok(())
}

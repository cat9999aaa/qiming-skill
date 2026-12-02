use crate::{Context, Failure, manifest::Record, target, transaction};
use chrono::{NaiveDate, Weekday};
use percent_encoding::percent_decode_str;
use regex::Regex;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::sync::LazyLock;

fn invalid(message: impl Into<String>) -> Failure {
    Failure::new("error", "INVALID_INPUT", message)
}

fn conflict(code: &str, message: &str) -> Failure {
    Failure::new("conflict", code, message)
}

static DATE_PREFIX: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"^(?P<date>[0-9]{4}(?:-[0-9]{2}-[0-9]{2}|[0-9]{4}|-W[0-9]{2}(?:-[1-7])?|W[0-9]{2}[1-7]?))",
    )
    .expect("static date pattern")
});

fn valid_date(date: &str) -> bool {
    let compact = date.replace('-', "");
    if compact.starts_with("0000") {
        return false;
    }
    if let Some((year, week)) = compact.split_once('W') {
        let day = week.as_bytes().get(2).map_or(0, |n| n - b'1');
        let year = year.parse().expect("matched year");
        let number = week[..2].parse().expect("matched week");
        NaiveDate::from_isoywd_opt(
            year,
            number,
            Weekday::try_from(day).expect("matched weekday"),
        )
        .is_some()
    } else {
        NaiveDate::parse_from_str(&compact, "%Y%m%d").is_ok()
    }
}

fn valid_clock(clock: &str, offset: bool) -> bool {
    let (time, fraction) = clock
        .split_once(['.', ','])
        .map_or((clock, None), |(t, f)| (t, Some(f)));
    let numbers = time.replace(':', "");
    if !(matches!(numbers.len(), 2 | 4 | 6) && numbers.bytes().all(|c| c.is_ascii_digit()))
        || (time.contains(':')
            && !matches!(
                time.split(':').map(str::len).collect::<Vec<_>>().as_slice(),
                [2, 2] | [2, 2, 2]
            ))
        || fraction.is_some_and(|f| {
            numbers.len() != 6 || f.is_empty() || !f.bytes().all(|c| c.is_ascii_digit())
        })
    {
        return false;
    }
    let hh: u32 = numbers[..2].parse().expect("matched hour");
    let mm: u32 = numbers
        .get(2..4)
        .unwrap_or("0")
        .parse()
        .expect("matched minute");
    let ss: u32 = numbers
        .get(4..6)
        .unwrap_or("0")
        .parse()
        .expect("matched second");
    if offset {
        hh * 3600 + mm * 60 + ss < 86400
    } else {
        hh < 24 && mm < 60 && ss < 60
    }
}

// Return timezone presence separately to match Python's two observed_at diagnostics.
fn timestamp_timezone(input: &str) -> Option<bool> {
    let normalized = input.replace('Z', "+00:00");
    let date = DATE_PREFIX.find(&normalized)?;
    if !valid_date(date.as_str()) {
        return None;
    }
    let rest = &normalized[date.end()..];
    if rest.is_empty() {
        return Some(false);
    }
    let clock = &rest[rest.chars().next()?.len_utf8()..];
    if let Some(at) = clock.find(['+', '-']) {
        (valid_clock(&clock[..at], false) && valid_clock(&clock[at + 1..], true)).then_some(true)
    } else {
        valid_clock(clock, false).then_some(false)
    }
}

fn secret_key(name: &str) -> bool {
    matches!(
        name,
        "password"
            | "passwd"
            | "secret"
            | "token"
            | "api_key"
            | "access_key"
            | "private_key"
            | "client_secret"
            | "otp_seed"
            | "recovery_codes"
    )
}

static SECRET_VALUE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
    r"(?:sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16}|xox[baprs]-[A-Za-z0-9-]{15,}|-----BEGIN (?:[A-Z ]*PRIVATE KEY|OPENSSH PRIVATE KEY)-----)"
).expect("static credential pattern")
});

fn credential_url(value: &str) -> bool {
    let Some(rest) = value
        .strip_prefix("https://")
        .or_else(|| value.strip_prefix("http://"))
    else {
        return false;
    };
    let rest = rest.replace(['\t', '\n', '\r'], "");
    let authority = rest.split(['/', '?', '#']).next().unwrap_or("");
    if authority
        .rsplit_once('@')
        .is_some_and(|(auth, _)| !matches!(auth, "" | ":"))
    {
        return true;
    }
    let before_fragment = rest.split('#').next().unwrap_or("");
    before_fragment.split_once('?').is_some_and(|(_, query)| {
        query.split('&').any(|part| {
            let Some((key, val)) = part.split_once('=') else {
                return false;
            };
            let name = percent_decode_str(key)
                .decode_utf8_lossy()
                .to_lowercase()
                .replace('-', "_");
            !val.is_empty()
                && (secret_key(&name)
                    || matches!(
                        name.as_str(),
                        "key" | "sig" | "signature" | "access_token" | "auth" | "authorization"
                    ))
        })
    })
}

fn issue(code: &str, message: &str, locator: &str) -> Value {
    json!({"code":code,"message":message,"locator":locator,"retryable":false,"details":{}})
}

fn visit_credentials(value: &Value, path: &str, issues: &mut Vec<Value>) {
    match value {
        Value::Object(fields) => {
            for (key, v) in fields {
                let name = key.to_lowercase().replace('-', "_");
                let field = format!("{path}/{key}");
                if secret_key(&name)
                    || (path.ends_with("/credential_ref")
                        && !matches!(name.as_str(), "provider" | "id" | "object_id"))
                {
                    issues.push(issue(
                        "SECRET_VALUE_FORBIDDEN",
                        "Credential value must use a dedicated provider",
                        &field,
                    ));
                } else {
                    visit_credentials(v, &field, issues);
                }
            }
        }
        Value::Array(items) => {
            for (i, item) in items.iter().enumerate() {
                visit_credentials(item, &format!("{path}/{i}"), issues);
            }
        }
        Value::String(text) => {
            if SECRET_VALUE.is_match(text) {
                issues.push(issue(
                    "SECRET_VALUE_FORBIDDEN",
                    "Credential-like value must be replaced with a provider reference",
                    path,
                ));
            }
            if credential_url(text) {
                issues.push(issue(
                    "SECRET_VALUE_FORBIDDEN",
                    "Credential-bearing URL is not allowed in an ordinary record",
                    path,
                ));
            }
        }
        _ => (),
    }
}

pub(crate) fn credential_issues(record: &Value) -> Vec<Value> {
    let mut issues = Vec::new();
    visit_credentials(record, "", &mut issues);
    if let Some(cred) = record.get("credential_ref").filter(|v| !v.is_null())
        && (!cred["provider"].is_string()
            || !cred.get("id").unwrap_or(&cred["object_id"]).is_string())
    {
        issues.push(issue(
            "SCHEMA_INVALID",
            "credential_ref requires provider and opaque id",
            "/credential_ref",
        ));
    }
    issues
}

fn nonblank(value: &str) -> bool {
    value
        .chars()
        .any(|c| !c.is_whitespace() && !matches!(c, '\u{1c}'..='\u{1f}'))
}

pub fn validate_args(args: &Value) -> Result<(), Failure> {
    for key in ["work_ref", "event", "intent_ref"] {
        if args.get(key).is_none() {
            return Err(invalid(format!("'{key}'")));
        }
    }
    if !args["intent_ref"].is_null() && !args["intent_ref"].as_str().is_some_and(nonblank) {
        return Err(invalid("intent_ref is required"));
    }
    let event = args["event"]
        .as_object()
        .ok_or_else(|| invalid("event must be an object"))?;
    let id = event.get("id").and_then(Value::as_str).unwrap_or("");
    if id.is_empty()
        || id.len() > 128
        || !id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b))
    {
        return Err(invalid("event.id must be a stable simple identifier"));
    }
    let kind = event.get("kind");
    if kind.is_some_and(Value::is_object) {
        return Err(invalid(
            "cannot use 'dict' as a set element (unhashable type: 'dict')",
        ));
    }
    if kind.is_some_and(Value::is_array) {
        return Err(invalid(
            "cannot use 'list' as a set element (unhashable type: 'list')",
        ));
    }
    let summary = event.get("summary").and_then(Value::as_str).unwrap_or("");
    if !matches!(
        kind.and_then(Value::as_str),
        Some("observation" | "decision" | "action" | "handoff")
    ) || !nonblank(summary)
        || summary.chars().count() > 2000
        || summary.contains('\n')
    {
        return Err(invalid(
            "event needs a kind and one-line summary (1-2000 chars)",
        ));
    }
    let observed = event
        .get("observed_at")
        .and_then(Value::as_str)
        .ok_or_else(|| invalid("event.observed_at is required"))?;
    match timestamp_timezone(observed) {
        None => return Err(invalid("event.observed_at must be ISO-8601")),
        Some(false) => return Err(invalid("event.observed_at needs a timezone")),
        Some(true) => (),
    }
    if event.len() != 4 {
        return Err(invalid("event has unsupported fields"));
    }
    Ok(())
}

// The authority codec is strict about duplicate keys. Fail before writing when
// an arbitrary-size Python integer would otherwise be silently rounded to f64.
static JSON_TOKENS: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r#""(?:\\.|[^"\\])*"|(-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)"#)
        .expect("static JSON string and number pattern")
});

pub(crate) fn decode_record(bytes: &[u8]) -> Result<Value, Failure> {
    let original = std::str::from_utf8(bytes).map_err(|e| invalid(e.to_string()))?;
    let mut normalized = String::new();
    let mut start = 0;
    for token in JSON_TOKENS
        .captures_iter(original)
        .filter_map(|caps| caps.get(1))
    {
        let n = token.as_str();
        if n.contains(['e', 'E', '.']) {
            continue;
        }
        if n.parse::<u64>().is_err() && n.parse::<i64>().is_err() {
            return Err(invalid(
                "Work record integer exceeds the native writer's exact range",
            ));
        }
        // serde_json exposes the spelling -0 as a float. Python treats it as integer zero.
        if n == "-0" {
            normalized.push_str(&original[start..token.start()]);
            normalized.push('0');
            start = token.end();
        }
    }
    let input = if start == 0 {
        original
    } else {
        normalized.push_str(&original[start..]);
        &normalized
    };
    serde_json::from_str::<Record>(input)
        .map(|r| r.0)
        .map_err(|e| invalid(e.to_string()))
}

// Both encoders use the shortest round-tripping significand. Python switches
// to scientific notation below 1e-4 or from 1e16 and pads small exponents.
fn python_float(token: &str) -> String {
    let (sign, unsigned) = if let Some(value) = token.strip_prefix('-') {
        ("-", value)
    } else {
        ("", token)
    };
    let (mantissa, exponent) = unsigned.split_once('e').map_or((unsigned, 0), |(s, e)| {
        (s, e.parse::<i32>().expect("serialized finite exponent"))
    });
    let point = mantissa.find('.').unwrap_or(mantissa.len()) as i32;
    let digits = mantissa.replace('.', "");
    let significant = digits.trim_start_matches('0');
    if significant.is_empty() {
        return format!("{sign}0.0");
    }
    let power = exponent + point - (digits.len() - significant.len()) as i32 - 1;
    let significant = significant.trim_end_matches('0');
    if !(-4..16).contains(&power) {
        let (first, rest) = significant.split_at(1);
        let point = if rest.is_empty() { "" } else { "." };
        return format!("{sign}{first}{point}{rest}e{power:+03}");
    }
    let split = power + 1;
    if split <= 0 {
        return format!("{sign}0.{}{}", "0".repeat((-split) as usize), significant);
    }
    if split as usize >= significant.len() {
        return format!(
            "{sign}{significant}{}.0",
            "0".repeat(split as usize - significant.len())
        );
    }
    let (whole, fraction) = significant.split_at(split as usize);
    format!("{sign}{whole}.{fraction}")
}

pub(crate) fn encode_record(record: &Value) -> Result<Vec<u8>, Failure> {
    let pretty = serde_json::to_string_pretty(record).map_err(|e| invalid(e.to_string()))?;
    let mut result = String::with_capacity(pretty.len() + 1);
    let mut start = 0;
    for token in JSON_TOKENS
        .captures_iter(&pretty)
        .filter_map(|caps| caps.get(1))
    {
        if !token.as_str().contains(['.', 'e']) {
            continue;
        }
        result.push_str(&pretty[start..token.start()]);
        result.push_str(&python_float(token.as_str()));
        start = token.end();
    }
    result.push_str(&pretty[start..]);
    result.push('\n');
    Ok(result.into_bytes())
}

pub fn log(ctx: &Context, args: &Value) -> Result<Value, Failure> {
    let event = &args["event"];
    let event_id = event["id"]
        .as_str()
        .ok_or_else(|| invalid("event.id must be a stable simple identifier"))?;
    let rejected = |issues: Vec<Value>| json!({"status":"conflict","result":null,"diagnostics":issues,"changed":[]});
    let issues = credential_issues(event);
    if !issues.is_empty() {
        return Ok(rejected(issues));
    }
    if let Some(result) = transaction::pending(ctx, event_id)? {
        return Ok(result);
    }
    let original = target::read_bytes(&ctx.root, &ctx.target)?;
    let mut record = decode_record(&original)?;
    if record["type"] != "work" {
        return Err(conflict("SCHEMA_INVALID", "target is not a work record"));
    }
    if args["intent_ref"].is_null() && !record["id"].as_str().is_some_and(nonblank) {
        return Err(invalid(
            "Work record has no id; provide --intent-ref explicitly",
        ));
    }
    let events = record
        .as_object_mut()
        .expect("checked work object")
        .entry("events")
        .or_insert_with(|| json!([]))
        .as_array_mut()
        .ok_or_else(|| conflict("SCHEMA_INVALID", "work events must be a list"))?;
    if let Some(old) = events.iter().find(|v| v["id"] == event_id) {
        if let Some(result) = transaction::pending(ctx, event_id)? {
            return Ok(result);
        }
        if old["kind"] != event["kind"] || old["summary"] != event["summary"] {
            return Err(conflict(
                "WRITE_CONFLICT",
                "event id already has different content",
            ));
        }
        return Ok(
            json!({"status":"ok","result":{"event_id":event_id,"already_recorded":true},"diagnostics":[],"changed":[]}),
        );
    }
    if !args["expected_sha256"].is_null()
        && args["expected_sha256"] != format!("{:x}", Sha256::digest(&original))
    {
        return Err(conflict(
            "WRITE_CONFLICT",
            "work record changed since it was read",
        ));
    }
    events.push(event.clone());
    let issues = credential_issues(&record);
    if !issues.is_empty() {
        return Ok(rejected(issues));
    }
    let desired = encode_record(&record)?;
    transaction::commit(ctx, &original, &desired, event_id)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn retain_python_number_types_and_spelling() {
        let value = decode_record(br#"[1e-5,1e-4,1e15,1e16,1e-7,1.23e-60,-0.0,-0,"1e-5",18446744073709551615,-9223372036854775808]"#).unwrap();
        let bytes = encode_record(&value).unwrap();
        assert_eq!(
            std::str::from_utf8(&bytes).unwrap(),
            "[\n  1e-05,\n  0.0001,\n  1000000000000000.0,\n  1e+16,\n  1e-07,\n  1.23e-60,\n  -0.0,\n  0,\n  \"1e-5\",\n  18446744073709551615,\n  -9223372036854775808\n]\n"
        );
        for number in ["18446744073709551616", "-9223372036854775809"] {
            assert!(decode_record(number.as_bytes()).is_err());
        }
    }
}

// Wire-format details shared with the installed Python search implementation.
use base64::{Engine, alphabet, engine::general_purpose};
use chrono::{DateTime, NaiveDate, TimeDelta, Utc, Weekday};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::time::SystemTime;

pub fn sha256(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

pub fn signature(mut value: Value) -> String {
    value.sort_all_objects();
    sha256(value.to_string().as_bytes())
}

pub fn cursor(snapshot: &str, request: &str, offset: i128) -> String {
    // Python emits this insertion order, not sorted keys, in cursor payloads.
    let payload = format!(r#"{{"snapshot":"{snapshot}","request":"{request}","offset":{offset}}}"#);
    general_purpose::URL_SAFE_NO_PAD.encode(payload)
}

pub fn decode_cursor(value: &Value) -> Option<Value> {
    let text = py_str(value);
    if !text.is_ascii() {
        return None;
    }
    // Python's urlsafe_b64decode accepts both alphabets and optional padding.
    let normalized: String = text
        .chars()
        .filter_map(|c| match c {
            '+' | '-' => Some('-'),
            '/' | '_' => Some('_'),
            '=' => Some('='),
            c if c.is_ascii_alphanumeric() => Some(c),
            _ => None,
        })
        .collect();
    let config = general_purpose::NO_PAD
        .with_decode_allow_trailing_bits(true)
        .with_decode_padding_mode(base64::engine::DecodePaddingMode::Indifferent);
    let encoding = general_purpose::GeneralPurpose::new(&alphabet::URL_SAFE, config);
    let bytes = encoding.decode(normalized.trim_end_matches('=')).ok()?;
    let decoded: Value = serde_json::from_slice(&bytes).ok()?;
    decoded.is_object().then_some(decoded)
}

pub fn truth(value: &Value) -> bool {
    match value {
        Value::Null => false,
        Value::Bool(value) => *value,
        Value::Number(value) => value.as_f64() != Some(0.0),
        Value::String(value) => !value.is_empty(),
        Value::Array(value) => !value.is_empty(),
        Value::Object(value) => !value.is_empty(),
    }
}

pub(crate) fn py_type(value: &Value) -> &'static str {
    match value {
        Value::Null => "NoneType",
        Value::Bool(_) => "bool",
        Value::Number(n) if n.is_f64() => "float",
        Value::Number(_) => "int",
        Value::String(_) => "str",
        Value::Array(_) => "list",
        Value::Object(_) => "dict",
    }
}

fn py_repr(value: &Value) -> String {
    if let Some(s) = value.as_str() {
        let quote = if s.contains('\'') && !s.contains('"') {
            '"'
        } else {
            '\''
        };
        let mut out = String::from(quote);
        for c in s.chars() {
            match c {
                '\n' => out.push_str("\\n"),
                '\r' => out.push_str("\\r"),
                '\t' => out.push_str("\\t"),
                c if c == quote || c == '\\' => {
                    out.push('\\');
                    out.push(c);
                }
                c if c.is_control() => out.push_str(&format!("\\x{:02x}", c as u32)),
                c => out.push(c),
            }
        }
        out.push(quote);
        out
    } else {
        py_str(value)
    }
}

pub fn py_str(value: &Value) -> String {
    match value {
        Value::Null => "None".into(),
        Value::Bool(true) => "True".into(),
        Value::Bool(false) => "False".into(),
        Value::String(s) => s.clone(),
        Value::Array(rows) => format!(
            "[{}]",
            rows.iter().map(py_repr).collect::<Vec<_>>().join(", ")
        ),
        Value::Object(fields) => {
            let fields: Vec<_> = fields
                .iter()
                .map(|(k, v)| format!("{}: {}", py_repr(&json!(k)), py_repr(v)))
                .collect();
            format!("{{{}}}", fields.join(", "))
        }
        num => num.to_string(),
    }
}

// Decimal digit blocks in Unicode 16.0 (the Python reference uses str.isdecimal()).
// char::to_digit(10) on its own would reject full-width and Arabic-Indic limits.
const DECIMAL_ZEROS: &[u32] = &[
    0x30, 0x660, 0x6f0, 0x7c0, 0x966, 0x9e6, 0xa66, 0xae6, 0xb66, 0xbe6, 0xc66, 0xce6, 0xd66,
    0xde6, 0xe50, 0xed0, 0xf20, 0x1040, 0x1090, 0x17e0, 0x1810, 0x1946, 0x19d0, 0x1a80, 0x1a90,
    0x1b50, 0x1bb0, 0x1c40, 0x1c50, 0xa620, 0xa8d0, 0xa900, 0xa9d0, 0xa9f0, 0xaa50, 0xabf0, 0xff10,
    0x104a0, 0x10d30, 0x10d40, 0x11066, 0x110f0, 0x11136, 0x111d0, 0x112f0, 0x11450, 0x114d0,
    0x11650, 0x116c0, 0x116d0, 0x116da, 0x11730, 0x118e0, 0x11950, 0x11bf0, 0x11c50, 0x11d50,
    0x11da0, 0x11f50, 0x16130, 0x16a60, 0x16ac0, 0x16b50, 0x16d70, 0x1ccf0, 0x1d7ce, 0x1d7d8,
    0x1d7e2, 0x1d7ec, 0x1d7f6, 0x1e140, 0x1e2f0, 0x1e4f0, 0x1e5f1, 0x1e950, 0x1fbf0,
];
fn integer_text(text: &str) -> String {
    text.chars()
        .map(|c| {
            if c.is_ascii() {
                return c;
            }
            let scalar = c as u32;
            let after = DECIMAL_ZEROS.partition_point(|zero| *zero <= scalar);
            after
                .checked_sub(1)
                .and_then(|i| char::from_digit(scalar - DECIMAL_ZEROS[i], 10))
                .unwrap_or(c)
        })
        .collect()
}

pub fn integer(value: &Value) -> Result<i128, String> {
    match value {
        Value::Bool(b) => Ok(i128::from(*b)),
        Value::Number(n) => Ok(if let Some(n) = n.as_i64() {
            n.into()
        } else if let Some(n) = n.as_u64() {
            n.into()
        } else {
            n.as_f64().unwrap_or_default() as i128
        }),
        Value::String(s) => {
            let normalized = integer_text(s);
            let stripped = normalized.trim();
            let digits = stripped.trim_start_matches(['+', '-']);
            let bad = || format!("invalid literal for int() with base 10: {}", py_repr(value));
            if digits.is_empty()
                || digits.len() + 1 < stripped.len()
                || digits.starts_with('_')
                || digits.ends_with('_')
                || digits.contains("__")
                || !digits.chars().all(|c| c.is_ascii_digit() || c == '_')
            {
                return Err(bad());
            }
            let n = stripped.replace('_', "");
            Ok(n.parse::<i128>().unwrap_or(if n.starts_with('-') {
                i128::MIN
            } else {
                i128::MAX
            }))
        }
        other => Err(format!(
            "int() argument must be a string, a bytes-like object or a real number, not '{}'",
            py_type(other)
        )),
    }
}

pub fn require_string_list(value: &Value, key: &str) -> Result<(), String> {
    if value
        .as_array()
        .is_some_and(|rows| rows.iter().all(Value::is_string))
    {
        Ok(())
    } else {
        Err(format!("{key} must be a list of strings"))
    }
}

pub fn collection_names(value: &Value) -> Result<Vec<Value>, String> {
    if !truth(value) {
        return Ok(Vec::new());
    }
    match value {
        Value::Array(rows) => rows
            .iter()
            .map(|v| match v {
                Value::Array(_) | Value::Object(_) => Err(format!(
                    "cannot use '{}' as a dict key (unhashable type: '{}')",
                    py_type(v),
                    py_type(v)
                )),
                _ => Ok(v.clone()),
            })
            .collect(),
        Value::Object(o) => Ok(o.keys().map(|key| json!(key)).collect()),
        Value::String(s) => Ok(s.chars().map(|c| json!(c.to_string())).collect()),
        _ => Err(format!("'{}' object is not iterable", py_type(value))),
    }
}

pub fn contains(container: &Value, item: &Value) -> Result<bool, String> {
    match container {
        Value::Array(rows) => Ok(rows.contains(item)),
        Value::Object(fields) => Ok(item.as_str().is_some_and(|s| fields.contains_key(s))),
        Value::String(haystack) => item.as_str().map(|s| haystack.contains(s)).ok_or_else(|| {
            format!(
                "'in <string>' requires string as left operand, not {}",
                py_type(item)
            )
        }),
        other => Err(format!(
            "argument of type '{}' is not a container or iterable",
            py_type(other)
        )),
    }
}

fn digits(value: &str) -> Option<u32> {
    if value.is_empty() || !value.bytes().all(|c| c.is_ascii_digit()) {
        return None;
    }
    value.parse().ok()
}

// Python accepts calendar and ISO week dates, with or without separators.
fn iso_date(text: &str) -> Option<(NaiveDate, &str)> {
    let year = digits(text.get(..4)?)? as i32;
    if year == 0 {
        return None;
    }
    let tail = text.get(4..)?;
    let dashed = tail.starts_with('-');
    let rest = tail.strip_prefix('-').unwrap_or(tail);
    if let Some(week) = rest.strip_prefix('W') {
        let number = digits(week.get(..2)?)?;
        let rem = &week[2..];
        let day_prefix = if dashed {
            rem.strip_prefix('-')
        } else {
            Some(rem)
        };
        let (day, rem) = if let Some(day_text) =
            day_prefix.filter(|s| s.as_bytes().first().is_some_and(u8::is_ascii_digit))
        {
            let day = digits(day_text.get(..1)?)?.checked_sub(1)?;
            (
                Weekday::try_from(u8::try_from(day).ok()?).ok()?,
                &day_text[1..],
            )
        } else {
            (Weekday::Mon, rem)
        };
        return Some((NaiveDate::from_isoywd_opt(year, number, day)?, rem));
    }
    let month = digits(rest.get(..2)?)?;
    let tail = rest.get(2..)?;
    let tail = if dashed {
        tail.strip_prefix('-')?
    } else {
        tail
    };
    let day = digits(tail.get(..2)?)?;
    Some((NaiveDate::from_ymd_opt(year, month, day)?, &tail[2..]))
}

// Accept HH, HH:MM and HH:MM:SS, including their compact equivalents.
// Fractions apply to seconds; Python truncates them at microsecond precision.
fn iso_clock(value: &str, is_offset: bool) -> Option<i64> {
    let (clock, fraction) = match value.split_once(['.', ',']) {
        Some((clock, fraction))
            if !fraction.is_empty() && fraction.bytes().all(|b| b.is_ascii_digit()) =>
        {
            (clock, Some(fraction))
        }
        Some(_) => return None,
        None => (value, None),
    };
    let (hh, mm, ss) = match clock.len() {
        2 => (clock, None, None),
        4 => (clock.get(..2)?, clock.get(2..4), None),
        5 if clock.get(2..3) == Some(":") => (clock.get(..2)?, clock.get(3..5), None),
        6 => (clock.get(..2)?, clock.get(2..4), clock.get(4..6)),
        8 if clock.get(2..3) == Some(":") && clock.get(5..6) == Some(":") => {
            (clock.get(..2)?, clock.get(3..5), clock.get(6..8))
        }
        _ => return None,
    };
    let hour = digits(hh)?;
    let minute = digits(mm.unwrap_or("00"))?;
    let second = digits(ss.unwrap_or("00"))?;
    if !is_offset && (hour >= 24 || minute >= 60 || second >= 60) {
        return None;
    }
    let mut micros = i64::from(3600 * hour + 60 * minute + second) * 1_000_000;
    if let Some(fraction) = fraction {
        ss?;
        let n = fraction.len().min(6);
        micros += i64::from(digits(&fraction[..n])? * 10u32.pow(6 - n as u32));
    }
    (micros < 86_400_000_000).then_some(micros)
}

fn iso_timestamp(text: &str) -> Option<DateTime<Utc>> {
    let (date, tail) = iso_date(text)?;
    let midnight = date.and_hms_opt(0, 0, 0)?.and_utc();
    if tail.is_empty() {
        return Some(midnight);
    }
    let clock = &tail[tail.chars().next()?.len_utf8()..];
    let (local, shift) = if let Some(local) = clock.strip_suffix('Z') {
        (local, 0)
    } else if let Some(at) = clock.find(['-', '+']) {
        let offset = iso_clock(&clock[at + 1..], true)?;
        (
            &clock[..at],
            if clock.as_bytes()[at] == b'-' {
                -offset
            } else {
                offset
            },
        )
    } else {
        (clock, 0)
    };
    midnight.checked_add_signed(TimeDelta::microseconds(iso_clock(local, false)? - shift))
}

pub fn review_status(value: &Value, now: DateTime<Utc>) -> &'static str {
    if !truth(value) {
        return "not-scheduled";
    }
    match value
        .as_str()
        .and_then(|s| iso_timestamp(&s.replace('Z', "+00:00")))
    {
        Some(date) if date <= now => "due",
        Some(_) => "current",
        None => "invalid-date",
    }
}

pub fn now() -> DateTime<Utc> {
    DateTime::from(SystemTime::now())
}

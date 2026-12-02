use super::{Result, Store, StoreError, sha256};
use crate::manifest::{Record, parser_limit};
use serde_json::{Map, Value, json};
use yaml_rust2::{
    parser::{Event, Parser, Tag},
    scanner::TScalarStyle,
};

pub(super) fn json_object(raw: &[u8]) -> Result<Value> {
    let Record(value) = serde_json::from_slice::<Record>(raw).map_err(|e| {
        if parser_limit(&e) {
            StoreError::unsupported("record exceeds this JSON parser's supported input")
        } else {
            StoreError::invalid(json_error(raw, &e))
        }
    })?;
    if !value.is_object() {
        return Err(StoreError::invalid("record must be an object"));
    }
    Ok(value)
}

// Python reports decoded-character offsets. serde_json reports byte columns.
// Preserve common JSONDecodeError diagnostics for malformed control records;
// retain the parser's original detail for a syntax condition not mapped here.
fn json_error(raw: &[u8], err: &serde_json::Error) -> String {
    let why = err.to_string();
    let Ok(text) = std::str::from_utf8(raw) else {
        return format!("invalid JSON: {err}");
    };
    let line_start = text
        .split_inclusive('\n')
        .take(err.line().saturating_sub(1))
        .map(str::len)
        .sum::<usize>();
    let mut pos = if err.is_eof() {
        raw.len()
    } else {
        line_start + err.column().saturating_sub(1)
    };
    if !text.is_char_boundary(pos) {
        return format!("invalid JSON: {err}");
    }
    let prefix = text[..pos].trim_end_matches([' ', '\t', '\n', '\r']);
    let message = if text.starts_with('\u{feff}') {
        pos = 0;
        "Unexpected UTF-8 BOM (decode using utf-8-sig)"
    } else if why.starts_with("trailing characters") {
        "Extra data"
    } else if why.starts_with("key must be a string")
        || why.starts_with("EOF while parsing an object") && prefix.ends_with('{')
    {
        "Expecting property name enclosed in double quotes"
    } else if why.starts_with("expected `:`") {
        "Expecting ':' delimiter"
    } else if why.starts_with("expected `,`")
        || why.starts_with("EOF while parsing an object")
        || why.starts_with("EOF while parsing a list") && !prefix.ends_with('[')
    {
        "Expecting ',' delimiter"
    } else if why.starts_with("expected value")
        || why.starts_with("EOF while parsing a value")
        || why.starts_with("EOF while parsing a list") && prefix.ends_with('[')
    {
        if let Some(token) = ["NaN", "Infinity", "-Infinity"]
            .iter()
            .find(|t| text[pos..].starts_with(**t))
        {
            return format!("nonfinite JSON number: {token}");
        }
        if prefix.ends_with(',') && err.is_eof() {
            return format!("invalid JSON: {err}");
        }
        "Expecting value"
    } else if why.starts_with("expected ident") {
        while pos > 0 && raw[pos - 1].is_ascii_alphabetic() {
            pos -= 1;
        }
        "Expecting value"
    } else if why.starts_with("invalid escape") {
        pos = pos.saturating_sub(1);
        "Invalid \\escape"
    } else {
        return format!("invalid JSON: {err}");
    };
    if !text.is_char_boundary(pos) {
        return format!("invalid JSON: {err}");
    }
    let prefix = &text[..pos];
    let line = prefix.bytes().filter(|b| *b == b'\n').count() + 1;
    let column = prefix.rsplit('\n').next().unwrap().chars().count() + 1;
    format!(
        "invalid JSON: {message}: line {line} column {column} (char {})",
        prefix.chars().count()
    )
}

fn allowed_tag(tag: Option<Tag>) -> bool {
    tag.is_none_or(|tag| {
        let tag = format!("{}{}", tag.handle, tag.suffix);
        tag == "!"
            || tag
                .strip_prefix("tag:yaml.org,2002:")
                .is_some_and(|suffix| matches!(suffix, "str" | "int" | "float" | "bool" | "null"))
    })
}

fn yaml_scalar(text: String, style: TScalarStyle) -> Result<Value> {
    if style != TScalarStyle::Plain {
        return Ok(text.into());
    }
    let lower = text.to_ascii_lowercase();
    let bytes = text.as_bytes();
    let date = bytes.len() >= 10
        && bytes[4] == b'-'
        && bytes[7] == b'-'
        && [0, 1, 2, 3, 5, 6, 8, 9]
            .into_iter()
            .all(|i| bytes[i].is_ascii_digit())
        && (bytes.len() == 10 || matches!(bytes[10], b'T' | b't' | b' '));
    if date
        || matches!(
            lower.as_str(),
            "yes"
                | "no"
                | "on"
                | "off"
                | "y"
                | "n"
                | ".inf"
                | "+.inf"
                | "-.inf"
                | ".nan"
                | "nan"
                | "inf"
        )
    {
        return Err(StoreError::invalid("ambiguous YAML scalar"));
    }
    match text.as_str() {
        "true" => return Ok(true.into()),
        "false" => return Ok(false.into()),
        "null" => return Ok(Value::Null),
        _ => (),
    }
    if bytes
        .first()
        .is_some_and(|b| b.is_ascii_digit() || *b == b'-')
    {
        match serde_json::from_str::<serde_json::Number>(&text) {
            Ok(number) => return Ok(number.into()),
            Err(e) if e.to_string().contains("number out of range") => {
                return Err(StoreError::invalid("nonfinite number"));
            }
            _ => (),
        }
    }
    Ok(text.into())
}

type YamlParser<'a> = Parser<std::str::Chars<'a>>;
fn next(parser: &mut YamlParser<'_>) -> Result<Event> {
    parser
        .next_token()
        .map(|(e, _)| e)
        .map_err(|e| StoreError::invalid(format!("invalid YAML: {e}")))
}

fn yaml_node(parser: &mut YamlParser<'_>, start: Event, depth: usize) -> Result<Value> {
    if depth > 128 {
        return Err(StoreError::unsupported(
            "record exceeds this YAML parser's supported depth",
        ));
    }
    match start {
        Event::Scalar(value, style, 0, tag) if allowed_tag(tag.clone()) => {
            yaml_scalar(value, style)
        }
        Event::MappingStart(0, tag) if allowed_tag(tag.clone()) => {
            let mut fields = Map::new();
            loop {
                let key = match next(parser)? {
                    Event::MappingEnd => break,
                    Event::Scalar(key, _, 0, tag) if allowed_tag(tag.clone()) && key != "<<" => key,
                    _ => return Err(StoreError::invalid("unsupported YAML key")),
                };
                if fields.contains_key(&key) {
                    return Err(StoreError::invalid("duplicate YAML key"));
                }
                let start = next(parser)?;
                fields.insert(key, yaml_node(parser, start, depth + 1)?);
            }
            Ok(Value::Object(fields))
        }
        Event::SequenceStart(0, tag) if allowed_tag(tag.clone()) => {
            let mut values = Vec::new();
            loop {
                let child = next(parser)?;
                if child == Event::SequenceEnd {
                    break;
                }
                values.push(yaml_node(parser, child, depth + 1)?);
            }
            Ok(Value::Array(values))
        }
        _ => Err(StoreError::invalid(
            "unsupported YAML tag, anchor, alias or node",
        )),
    }
}

fn yaml_object(source: &str) -> Result<Value> {
    let mut parser = Parser::new_from_str(source);
    if next(&mut parser)? != Event::StreamStart || next(&mut parser)? != Event::DocumentStart {
        return Err(StoreError::invalid("one YAML document is required"));
    }
    let start = next(&mut parser)?;
    let value = yaml_node(&mut parser, start, 0)?;
    if !value.is_object()
        || next(&mut parser)? != Event::DocumentEnd
        || next(&mut parser)? != Event::StreamEnd
    {
        return Err(StoreError::invalid("one YAML object is required"));
    }
    Ok(value)
}

fn decode(codec: &str, raw: &[u8]) -> Result<Value> {
    if codec == "json" {
        return json_object(raw);
    }
    let header = if codec == "markdown-frontmatter" {
        let mut lines = raw.split_inclusive(|b| *b == b'\n');
        let line = lines
            .next()
            .ok_or_else(|| StoreError::invalid("frontmatter must begin at byte zero"))?;
        if line.trim_ascii() != b"---" {
            return Err(StoreError::invalid("frontmatter must begin at byte zero"));
        }
        let size = lines
            .take_while(|line| line.trim_ascii() != b"---")
            .map(<[u8]>::len)
            .sum::<usize>();
        if line.len() + size >= raw.len() {
            return Err(StoreError::invalid("frontmatter closing delimiter missing"));
        }
        &raw[line.len()..line.len() + size]
    } else if codec == "yaml" {
        raw
    } else {
        return Err(StoreError::invalid(format!("unsupported codec: {codec}")));
    };
    yaml_object(
        std::str::from_utf8(header).map_err(|_| StoreError::invalid("invalid YAML encoding"))?,
    )
}

fn normalize(source: &Value, mapping: &Map<String, Value>) -> Result<Value> {
    let mut out = Map::new();
    for (field, rule) in mapping {
        let pointer = rule["source"]
            .as_str()
            .ok_or_else(|| StoreError::invalid(format!("mapping for {field} requires source")))?;
        if !pointer.is_empty() && !pointer.starts_with('/') {
            return Err(StoreError::invalid("JSON Pointer must start with /"));
        }
        let mut chars = pointer.chars();
        while let Some(c) = chars.next() {
            if c == '~' && !matches!(chars.next(), Some('0' | '1')) {
                return Err(StoreError::invalid("invalid JSON Pointer escape"));
            }
        }
        let Some(value) = source.pointer(pointer).or_else(|| rule.get("default")) else {
            continue;
        };
        let converted = value
            .as_str()
            .and_then(|s| rule["values"].get(s))
            .unwrap_or(value);
        if rule
            .get("values")
            .is_some_and(|v| !v.is_object() && !superfluous(v))
        {
            return Err(StoreError::invalid("mapping values must be an object"));
        }
        out.insert(field.clone(), converted.clone());
    }
    Ok(Value::Object(out))
}

fn superfluous(value: &Value) -> bool {
    match value {
        Value::Null | Value::Bool(false) => true,
        Value::Number(v) => v.as_f64() == Some(0.0),
        Value::Array(v) => v.is_empty(),
        Value::String(v) => v.is_empty(),
        _ => false,
    }
}

pub(super) fn view(store: &Store, spec: &Value, locator: Value, raw: &[u8]) -> Result<Value> {
    let mapping = spec["mapping"]
        .as_str()
        .and_then(|name| store.profile["mappings"][name].as_object())
        .ok_or_else(|| StoreError::invalid("collection mapping is missing"))?;
    let source = decode(spec["codec"].as_str().unwrap_or("json"), raw)?;
    let fields = normalize(&source, mapping)?;
    let get = |name: &str| fields.get(name).or_else(|| source.get(name));
    let id = get("id")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| StoreError::invalid("member requires stable id in authority record"))?;
    let lifecycle = fields["lifecycle"].as_str().filter(|s| {
        matches!(
            *s,
            "candidate" | "maintained" | "paused" | "retired" | "archived"
        )
    });
    let workspace = store.manifest["workspace_id"]
        .as_str()
        .ok_or_else(|| StoreError::invalid("'workspace_id'"))?;
    Ok(
        json!({"ref":{"workspace_id":workspace,"id":id},"record_locator":locator,
        "record_fingerprint":sha256(raw),"name":get("name"),"summary":get("summary"),"category":get("category"),
        "type":get("type").cloned().unwrap_or_else(||json!("custom")),
        "scope":get("scope").cloned().unwrap_or_else(||json!("workspace")),"lifecycle":lifecycle,"review_after":get("review_after")}),
    )
}

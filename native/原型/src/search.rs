// Search source records from an explicitly named project; never open or update an index.
#[path = "search_compat.rs"]
mod compat;
pub(crate) use compat::{py_str, py_type};

use crate::{
    envelope,
    search_store::{Row, Store, StoreError},
};
use caseless::default_case_fold_str;
use serde_json::{Value, json};
use std::{borrow::Cow, path::Path};

struct Failure {
    code: &'static str,
    message: String,
}

impl From<String> for Failure {
    fn from(message: String) -> Self {
        Self {
            code: "INVALID_INPUT",
            message,
        }
    }
}

impl From<StoreError> for Failure {
    fn from(err: StoreError) -> Self {
        Self {
            code: err.code,
            message: err.message,
        }
    }
}

fn failure(id: &str, err: Failure) -> Value {
    let hint = match err.code {
        "INVALID_INPUT" => {
            "Check operation arguments against references/tools.md and references/quickstart.md."
        }
        "IO_ERROR" => "Check file permissions and paths; retry only after resolving the cause.",
        "UNSUPPORTED_INPUT" => "Use the authoritative project Python CLI for this input.",
        _ => "Inspect the named record and diagnostic details before retrying.",
    };
    envelope(
        id,
        "error",
        Value::Null,
        json!([{"code":err.code,"message":err.message,"locator":null,"retryable":false,"details":{},"hint":hint}]),
    )
}

fn stale(id: &str) -> Value {
    envelope(
        id,
        "conflict",
        Value::Null,
        json!([{
            "code":"STALE_CURSOR","message":"Search sources or request changed; restart at first page",
            "locator":null,"retryable":true,"details":{},"hint":"Inspect the named record and diagnostic details before retrying."
        }]),
    )
}

fn source_fingerprint(rows: &[Row]) -> String {
    let mut tokens: Vec<_> = rows
        .iter()
        .map(|row| {
            let view = &row.view;
            format!(
                "{}:{}:{}",
                compat::py_str(&view["ref"]["workspace_id"]),
                compat::py_str(&view["ref"]["id"]),
                compat::py_str(&view["record_fingerprint"])
            )
        })
        .collect();
    tokens.sort_unstable();
    compat::sha256(tokens.join("\n").as_bytes())
}

fn text_field(value: &Value) -> String {
    if compat::truth(value) {
        compat::py_str(value)
    } else {
        String::new()
    }
}

struct Filter<'a> {
    scopes: &'a Value,
    categories: &'a Value,
    types: &'a Value,
    identity: &'a Value,
    history: bool,
    query: &'a str,
    folded_query: String,
}

impl Filter<'_> {
    fn rank(&self, row: &Row) -> Result<Option<u8>, Failure> {
        let view = &row.view;
        if !compat::contains(self.scopes, &view["scope"])?
            || (!self.categories.is_null()
                && !compat::contains(self.categories, &view["category"])?)
            || (compat::truth(self.types) && !compat::contains(self.types, &view["type"])?)
            || (!self.history && matches!(view["lifecycle"].as_str(), Some("retired" | "archived")))
        {
            return Ok(None);
        }
        if compat::truth(self.identity) {
            return Ok((view["ref"] == *self.identity).then_some(0));
        }
        if !self.query.is_empty() && view["record_locator"]["path"].as_str() == Some(self.query) {
            return Ok(Some(0));
        }
        let metadata = format!(
            "{}\n{}\n{}",
            text_field(&view["name"]),
            text_field(&view["summary"]),
            compat::py_str(&view["ref"]["id"])
        );
        if self.query.is_empty() || default_case_fold_str(&metadata).contains(&self.folded_query) {
            return Ok(Some(1));
        }
        let raw = std::str::from_utf8(&row.raw).map_err(|_| Failure {
            code: "UNSUPPORTED_INPUT",
            message: "record text is not UTF-8; use the project Python CLI".to_owned(),
        })?;
        let body = if raw.contains('\r') {
            Cow::Owned(raw.replace("\r\n", "\n").replace('\r', "\n"))
        } else {
            Cow::Borrowed(raw)
        };
        Ok(default_case_fold_str(&body)
            .contains(&self.folded_query)
            .then_some(2))
    }
}

fn slice_index(offset: i128, len: usize) -> usize {
    let end = len as i128;
    if offset < 0 {
        (end.saturating_add(offset)).max(0) as usize
    } else {
        offset.min(end) as usize
    }
}

fn execute(manifest: &Path, args: &Value, id: &str) -> Result<Value, Failure> {
    let store = Store::open(manifest)?;
    let scopes = args
        .get("scope_ids")
        .cloned()
        .unwrap_or_else(|| json!(["workspace"]));
    compat::require_string_list(&scopes, "scope_ids")?;
    let limit = args.get("limit").map_or(Ok(20), compat::integer)?;
    if !(1..=100).contains(&limit) {
        return Err("search limit must be 1..100".to_owned().into());
    }
    let collections = args
        .get("collections")
        .cloned()
        .unwrap_or_else(|| json!(store.default_collections()));
    let selected = compat::collection_names(&collections)?;
    if let Some(diagnostics) = store.migration(&selected)? {
        return Ok(envelope(id, "conflict", Value::Null, diagnostics));
    }
    let (rows, mut coverage) = store.read(&selected)?;
    // authority_records reports the selector as supplied for non-empty inputs.
    if compat::truth(&collections) {
        coverage["collections"] = collections.clone();
    }
    let snapshot = source_fingerprint(&rows);
    let query = args.get("query").map(compat::py_str).unwrap_or_default();
    let history = compat::truth(&args["include_history"]);
    if !args["categories"].is_null() {
        compat::require_string_list(&args["categories"], "categories")?;
    }
    let signature = compat::signature(
        json!({"categories":args["categories"],"scopes":scopes,"query":query,"types":args["types"],"ref":args["ref"],"collections":collections,"include_history":history,"limit":limit as u8}),
    );
    let mut offset = 0;
    if compat::truth(&args["cursor"]) {
        let cursor = compat::decode_cursor(&args["cursor"])
            .ok_or_else(|| "invalid search cursor".to_owned())?;
        if cursor["snapshot"].as_str() != Some(&snapshot)
            || cursor["request"].as_str() != Some(&signature)
        {
            return Ok(stale(id));
        }
        offset = cursor.get("offset").map_or(Ok(0), compat::integer)?;
    }
    let filter = Filter {
        scopes: &scopes,
        categories: &args["categories"],
        types: &args["types"],
        identity: &args["ref"],
        history,
        query: &query,
        folded_query: default_case_fold_str(&query),
    };
    let mut matches = Vec::new();
    for row in &rows {
        if let Some(rank) = filter.rank(row)? {
            matches.push((rank, &row.view));
        }
    }
    matches.sort_by_key(|(rank, view)| {
        (
            *rank,
            view["ref"]["workspace_id"].as_str(),
            view["ref"]["id"].as_str(),
        )
    });
    let first = slice_index(offset, matches.len());
    let last = slice_index(offset.saturating_add(limit), matches.len());
    let now = compat::now();
    let items: Vec<_>=matches.get(first..last).unwrap_or_default().iter().map(|(rank,view)|{
        let match_kind=match rank { 0=>"exact",1=>"metadata",_=>"text" };
        json!({"workspace_id":view["ref"]["workspace_id"],"id":view["ref"]["id"],"category":view["category"],
            "name":view["name"],"summary":view["summary"],"type":view["type"],"scope":view["scope"],"record_locator":view["record_locator"],
            "record_fingerprint":view["record_fingerprint"],"match":match_kind,"freshness":"source-current","review_status":compat::review_status(&view["review_after"],now)})
    }).collect();
    let next = offset.saturating_add(items.len() as i128);
    let next_cursor =
        (next < (matches.len() as i128)).then(|| compat::cursor(&snapshot, &signature, next));
    coverage["source_set_fingerprint"] = Value::String(snapshot);
    coverage["searched_scopes"] = scopes;
    coverage["matched"] = json!(matches.len());
    let skipped = coverage["skipped"].as_array().map_or(0, Vec::len);
    let errors = coverage["errors"].as_array().map_or(0, Vec::len);
    let partial = coverage["truncated"] == true || skipped > 0 || errors > 0;
    let diagnostics = if partial {
        json!([{"code":"INCOMPLETE_COVERAGE","message":format!("Search coverage incomplete: {skipped} skipped files, {errors} errors."),
            "hint":"Inspect result.coverage.skipped_files and errors. Plain Markdown needs explicit adaptation; no member IDs were invented."}])
    } else {
        json!([])
    };
    let result = json!({"items":items,"next_cursor":next_cursor,"coverage":coverage,"warnings":["Index optional; searched source files"]});
    Ok(envelope(
        id,
        if partial { "partial" } else { "ok" },
        result,
        diagnostics,
    ))
}

pub fn run(manifest: &Path, args: &Value, id: &str) -> Value {
    execute(manifest, args, id).unwrap_or_else(|err| failure(id, err))
}

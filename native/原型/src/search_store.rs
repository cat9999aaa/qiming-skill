//! Read the same project-owned records as the Python search operation. Its SQLite
//! index is derived data and search does not open it, even when it exists.
mod collection;
mod records;

use collection::Collection;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    fs, io,
    path::{Component, Path, PathBuf},
};

#[derive(Debug)]
pub struct StoreError {
    pub code: &'static str,
    pub message: String,
}

impl StoreError {
    fn invalid(reason: impl Into<String>) -> Self {
        Self {
            code: "INVALID_INPUT",
            message: reason.into(),
        }
    }
    fn unsupported(reason: impl Into<String>) -> Self {
        Self {
            code: "UNSUPPORTED_INPUT",
            message: reason.into(),
        }
    }
    fn io(e: io::Error, path: &Path) -> Self {
        let errno = e.raw_os_error().unwrap_or(5);
        let why = match errno {
            2 => "No such file or directory".into(),
            13 => "Permission denied".into(),
            20 => "Not a directory".into(),
            21 => "Is a directory".into(),
            _ => e
                .to_string()
                .split(" (os error ")
                .next()
                .unwrap_or("")
                .to_owned(),
        };
        Self {
            code: "IO_ERROR",
            message: format!("[Errno {errno}] {why}: '{}'", path.display()),
        }
    }
}

type Result<T> = std::result::Result<T, StoreError>;

pub fn sha256(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

pub struct Store {
    control: PathBuf,
    manifest: Value,
    pub profile: Value,
}

pub struct Row {
    pub view: Value,
    pub raw: Vec<u8>,
}

fn object_file(path: &Path) -> Result<Value> {
    let raw = fs::read(path).map_err(|e| StoreError::io(e, path))?;
    records::json_object(&raw)
}

impl Store {
    pub fn open(manifest_path: &Path) -> Result<Self> {
        let manifest = object_file(manifest_path)?;
        if manifest["protocol"] != "qiming.workspace/1" {
            return Err(StoreError::invalid("unsupported workspace protocol"));
        }
        let relative = manifest["profile"]
            .as_str()
            .ok_or_else(|| StoreError::invalid("workspace profile path missing"))?;
        let path = Path::new(relative);
        if path.is_absolute() || path.components().any(|p| p == Component::ParentDir) {
            return Err(StoreError::invalid(
                "profile path must remain in the control directory",
            ));
        }
        let control = manifest_path.parent().unwrap_or(Path::new(".")).to_owned();
        let base = fs::canonicalize(control.join(".")).map_err(|e| StoreError::io(e, &control))?;
        let profile_path = collection::resolve(&base.join(path))?;
        if !profile_path.starts_with(&base) {
            return Err(StoreError::invalid(
                "profile path escapes control directory",
            ));
        }
        let profile = object_file(&profile_path)?;
        if profile["protocol"] != "qiming.profile/1" {
            return Err(StoreError::invalid("unsupported profile protocol"));
        }
        if !profile["collections"].is_object() || !profile["mappings"].is_object() {
            return Err(StoreError::invalid(
                "profile collections and mappings must be objects",
            ));
        }
        Ok(Self {
            control,
            manifest,
            profile,
        })
    }

    pub fn default_collections(&self) -> Vec<String> {
        self.profile["collections"]
            .as_object()
            .unwrap()
            .keys()
            .cloned()
            .collect()
    }

    pub fn migration(&self, selected: &[Value]) -> Result<Option<Value>> {
        let marker = self.control.join("migration.json");
        if !marker.exists() {
            return Ok(None);
        }
        let diag = |message: &str, locator: String| {
            json!([{
                "code":"RECOVERY_REQUIRED", "message":message, "locator":locator, "retryable":false,
                "details":{}, "hint":"Inspect the named record and diagnostic details before retrying."
            }])
        };
        let path = marker.to_string_lossy().into_owned();
        let Ok(record) = object_file(&marker) else {
            return Ok(Some(diag("Migration marker cannot be read", path)));
        };
        let affected = record
            .get("affected_collections")
            .map(|v| {
                v.as_array()
                    .ok_or_else(|| StoreError::invalid("affected_collections must be a list"))
            })
            .transpose()?;
        let intersects = affected.is_some_and(|v| v.iter().any(|s| selected.contains(s)));
        if selected.is_empty() || intersects {
            Ok(Some(diag(
                "A profile migration is incomplete; inspect its operation journal",
                record["journal_ref"]
                    .as_str()
                    .map(str::to_owned)
                    .unwrap_or(path),
            )))
        } else {
            Ok(None)
        }
    }

    pub fn raw_record(&self, locator: &Value) -> Result<Vec<u8>> {
        let id = locator["collection"]
            .as_str()
            .ok_or_else(|| StoreError::invalid("record collection missing"))?;
        let spec = &self.profile["collections"][id];
        if !spec.is_object() || locator["root"] != spec["root"] {
            return Err(StoreError::invalid("record root does not match collection"));
        }
        let collection = Collection::new(self, spec)?;
        let relative = locator["path"]
            .as_str()
            .ok_or_else(|| StoreError::invalid("record path missing"))?;
        let relative = collection.allowed_file(relative)?;
        collection.read_file(&relative)
    }

    pub fn read(&self, selected: &[Value]) -> Result<(Vec<Row>, Value)> {
        let ids = if selected.is_empty() {
            self.default_collections()
                .into_iter()
                .map(Value::String)
                .collect()
        } else {
            selected.to_vec()
        };
        let limit = match &self.profile["retrieval"]["max_candidates"] {
            Value::Null => None,
            Value::Number(n) => Some(n.as_i64().or_else(|| n.as_f64().map(|f| f as i64)).unwrap()),
            Value::String(n) => Some(n.trim().parse::<i64>().map_err(|_| {
                StoreError::invalid(format!("invalid literal for int() with base 10: '{n}'"))
            })?),
            Value::Bool(b) => Some(i64::from(*b)),
            _ => return Err(StoreError::unsupported("unsupported max_candidates type")),
        };
        let redirects_path = self.control.join("redirects.json");
        let redirects = if redirects_path.is_file() {
            object_file(&redirects_path)?
        } else {
            json!({})
        };
        let mut rows = Vec::new();
        let (mut errors, mut skipped, mut skipped_files) = (Vec::new(), Vec::new(), Vec::new());
        let mut visited = 0i64;
        let mut truncated = false;
        for selector in &ids {
            let Some((id, spec)) = selector.as_str().and_then(|id| {
                self.profile["collections"]
                    .get(id)
                    .filter(|s| s.is_object())
                    .map(|s| (id, s))
            }) else {
                errors.push(format!(
                    "unknown collection: {}",
                    crate::search::py_str(selector)
                ));
                continue;
            };
            let collection = Collection::new(self, spec)?;
            if !collection.directory.is_dir() {
                errors.push(format!("missing collection directory: {id}"));
                continue;
            }
            for relative in collection.files()? {
                if limit.is_some_and(|limit| visited >= limit) {
                    truncated = true;
                    break;
                }
                visited += 1;
                let name = relative
                    .to_str()
                    .ok_or_else(|| StoreError::unsupported("non-UTF-8 record path"))?;
                let raw = match collection.read_file(&relative) {
                    Ok(raw) => raw,
                    Err(e) if e.code == "UNSUPPORTED_INPUT" => return Err(e),
                    Err(_) => {
                        errors.push(name.into());
                        continue;
                    }
                };
                if spec["codec"] == "markdown-frontmatter" && !raw.starts_with(b"---") {
                    skipped.push(name.to_owned());
                    skipped_files.push(json!({"path":name,"root":spec["root"],"collection":id,"reason":"missing-frontmatter"}));
                    continue;
                }
                let locator =
                    json!({"kind":"file","root":spec["root"],"collection":id,"path":name});
                match records::view(self, spec, locator, &raw) {
                    Ok(view) => {
                        let key = format!(
                            "{}:{}",
                            view["ref"]["workspace_id"].as_str().unwrap_or(""),
                            view["ref"]["id"].as_str().unwrap()
                        );
                        if redirects.get(&key).is_none() {
                            rows.push(Row { view, raw });
                        }
                    }
                    Err(e) if e.code == "UNSUPPORTED_INPUT" => return Err(e),
                    Err(_) => errors.push(name.to_owned()),
                }
            }
            if truncated {
                break;
            }
        }
        Ok((
            rows,
            json!({"collections":ids,"visited":visited,"truncated":truncated,"errors":errors,
            "skipped":skipped,"skipped_count":skipped_files.len(),"skipped_files":skipped_files}),
        ))
    }
}

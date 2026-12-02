use super::{Result, Store, StoreError};
use glob::Pattern;
use serde_json::Value;
use std::{
    collections::BTreeSet,
    fs, io,
    path::{Component, Path, PathBuf},
};

/// Like pathlib.resolve(strict=False) for ordinary absent descendants. Never
/// replace an unresolved symbolic link with a lexical path.
pub(super) fn resolve(path: &Path) -> Result<PathBuf> {
    if let Ok(found) = path.canonicalize() {
        return Ok(found);
    }
    let absolute = std::path::absolute(path).map_err(|e| StoreError::io(e, path))?;
    let mut resolved = PathBuf::new();
    for part in absolute.components() {
        match part {
            Component::ParentDir => {
                resolved.pop();
            }
            Component::CurDir => (),
            part => {
                resolved.push(part.as_os_str());
                match resolved.symlink_metadata() {
                    Ok(m) if m.is_symlink() => {
                        resolved = resolved
                            .canonicalize()
                            .map_err(|_| StoreError::unsupported("cannot resolve symbolic link"))?;
                    }
                    Err(e) if e.kind() != io::ErrorKind::NotFound => {
                        return Err(StoreError::io(e, &resolved));
                    }
                    _ => (),
                }
            }
        }
    }
    Ok(resolved)
}

fn relative(path: &str) -> Result<PathBuf> {
    let p = Path::new(path);
    if p.is_absolute()
        || path.contains('\0')
        || p.components().any(|part| part == Component::ParentDir)
    {
        return Err(StoreError::invalid("relative path escapes registered root"));
    }
    Ok(p.components().filter(|c| *c != Component::CurDir).collect())
}

enum Segment {
    AnyDepth,
    Name(Pattern),
}
struct Rule {
    raw: String,
    parts: Vec<Segment>,
}

impl Rule {
    fn new(text: &str) -> Result<Self> {
        let parts = text
            .split('/')
            .filter(|s| !s.is_empty() && *s != ".")
            .map(|s| {
                if s == "**" {
                    Ok(Segment::AnyDepth)
                } else {
                    let mut fragment = s.to_owned();
                    while fragment.contains("**") {
                        fragment = fragment.replace("**", "*");
                    }
                    Pattern::new(&fragment).map(Segment::Name).map_err(|_| {
                        StoreError::unsupported(
                            "unsupported filename glob; consult the project Python CLI",
                        )
                    })
                }
            })
            .collect::<Result<Vec<_>>>()?;
        Ok(Self {
            raw: text.to_owned(),
            parts,
        })
    }

    // Dynamic programming over components gives ** its zero-or-more semantics,
    // including zero directories for the default **/*.json.
    fn matches(&self, path: &Path, prefix: bool) -> bool {
        let count = self.parts.len();
        let mut current = vec![false; count + 1];
        current[0] = true;
        let closure = |state: &mut [bool]| {
            for (i, part) in self.parts.iter().enumerate() {
                if state[i] && matches!(part, Segment::AnyDepth) {
                    state[i + 1] = true;
                }
            }
        };
        closure(&mut current);
        for component in path.components() {
            let Some(name) = component.as_os_str().to_str() else {
                return false;
            };
            let mut next = vec![false; count + 1];
            for (i, part) in self.parts.iter().enumerate() {
                if current[i] {
                    match part {
                        Segment::AnyDepth => next[i] = true,
                        Segment::Name(p) if p.matches(name) => next[i + 1] = true,
                        _ => (),
                    }
                }
            }
            closure(&mut next);
            current = next;
        }
        if prefix {
            current[..count].iter().any(|b| *b)
        } else {
            current[count]
        }
    }

    fn excludes(&self, path: &Path, descendants: bool) -> bool {
        let literal = Path::new(self.raw.trim_end_matches('/'));
        if !literal.as_os_str().is_empty() && path.starts_with(literal) {
            return true;
        }
        if !self.raw.contains('/')
            && path
                .components()
                .any(|p| self.matches(Path::new(p.as_os_str()), false))
        {
            return true;
        }
        !descendants && self.matches(path, false)
    }
}

fn exclude_rules(value: &Value) -> Result<Vec<Rule>> {
    if value.is_null() {
        return Ok(vec![]);
    }
    value
        .as_array()
        .ok_or_else(|| StoreError::unsupported("exclude rules must be a list"))?
        .iter()
        .map(|v| {
            Rule::new(
                v.as_str()
                    .ok_or_else(|| StoreError::unsupported("exclude rule must be a string"))?,
            )
        })
        .collect()
}

pub(super) struct Collection {
    root: PathBuf,
    pub(super) directory: PathBuf,
    pattern: Rule,
    global_excludes: Vec<Rule>,
    local_excludes: Vec<Rule>,
}

impl Collection {
    pub(super) fn new(store: &Store, spec: &Value) -> Result<Self> {
        let alias = spec["root"]
            .as_str()
            .ok_or_else(|| StoreError::invalid("'root'"))?;
        let conf = &store.manifest["roots"][alias];
        if !conf.is_object() {
            return Err(StoreError::invalid(format!("unknown root alias: {alias}")));
        }
        let location = conf["location"]
            .as_str()
            .ok_or_else(|| StoreError::invalid(format!("root alias lacks location: {alias}")))?;
        let root = resolve(&store.control.join(location))?;
        let rel = relative(spec.get("directory").and_then(Value::as_str).unwrap_or("."))?;
        let directory = root.join(&rel);
        if !rel.as_os_str().is_empty() && !resolve(directory.parent().unwrap())?.starts_with(&root)
        {
            return Err(StoreError::invalid(
                "relative path resolves outside registered root",
            ));
        }
        let p = spec
            .get("pattern")
            .and_then(Value::as_str)
            .unwrap_or("**/*.json");
        if Path::new(p).is_absolute() {
            return Err(StoreError::invalid("Non-relative patterns are unsupported"));
        }
        let pattern = Rule::new(p)?;
        Ok(Self {
            root,
            directory,
            pattern,
            global_excludes: exclude_rules(&store.profile["scope_rules"]["exclude"])?,
            local_excludes: exclude_rules(&spec["exclude"])?,
        })
    }

    fn excludes(&self, rel: &Path, local: &Path, descendants: bool) -> bool {
        self.global_excludes
            .iter()
            .any(|r| r.excludes(rel, descendants))
            || self
                .local_excludes
                .iter()
                .any(|r| r.excludes(local, descendants))
    }

    fn linked(&self, rel: &Path) -> bool {
        let mut p = self.root.clone();
        rel.components().any(|part| {
            p.push(part.as_os_str());
            p.is_symlink()
        })
    }

    pub(super) fn allowed_file(&self, name: &str) -> Result<PathBuf> {
        let rel = relative(name)?;
        let p = self.root.join(&rel);
        let local = p
            .strip_prefix(&self.directory)
            .map_err(|_| StoreError::invalid("file outside collection"))?;
        if self.linked(&rel)
            || !self.pattern.matches(local, false)
            || self.excludes(&rel, local, false)
        {
            return Err(StoreError::invalid("file outside collection"));
        }
        Ok(rel)
    }

    pub(super) fn read_file(&self, rel: &Path) -> Result<Vec<u8>> {
        let path = self.root.join(rel);
        if self.linked(rel) || !path.is_file() || !resolve(&path)?.starts_with(&self.root) {
            return Err(StoreError::invalid(
                "file outside collection or unavailable",
            ));
        }
        fs::read(&path).map_err(|e| StoreError::io(e, &path))
    }

    pub(super) fn files(&self) -> Result<BTreeSet<PathBuf>> {
        if self.directory.is_symlink() || !resolve(&self.directory)?.starts_with(&self.root) {
            return Err(StoreError::invalid(
                "Collection directory escapes its registered root",
            ));
        }
        let mut files = BTreeSet::new();
        let mut pending = vec![self.directory.clone()];
        if self.linked(self.directory.strip_prefix(&self.root).unwrap()) {
            return Ok(files);
        }
        while let Some(dir) = pending.pop() {
            // pathlib.glob suppresses directory enumeration errors.
            let Ok(entries) = fs::read_dir(&dir) else {
                continue;
            };
            for entry in entries.flatten() {
                let Ok(kind) = entry.file_type() else {
                    continue;
                };
                let path = entry.path();
                let local = path.strip_prefix(&self.directory).unwrap();
                let rel = path.strip_prefix(&self.root).unwrap();
                if path.to_str().is_none() {
                    return Err(StoreError::unsupported("non-UTF-8 record path"));
                }
                if kind.is_dir() {
                    if self.pattern.matches(local, true) && !self.excludes(rel, local, true) {
                        pending.push(path);
                    }
                } else if kind.is_file()
                    && self.pattern.matches(local, false)
                    && !self.excludes(rel, local, false)
                {
                    files.insert(rel.to_owned());
                }
            }
        }
        Ok(files)
    }
}

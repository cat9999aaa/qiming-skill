use super::{Outcome, conflict, files, io_error};
use serde_json::{Value, json};
use std::{
    ffi::CStr,
    fs::{self, File, OpenOptions},
    io,
    os::unix::fs::OpenOptionsExt,
    path::{Path, PathBuf},
    time::{SystemTime, UNIX_EPOCH},
};

fn hostname() -> Outcome<String> {
    let mut name = [0i8; 256];
    // Linux limits the hostname to 64 bytes; the spare terminator is never overwritten.
    if unsafe { libc::gethostname(name.as_mut_ptr(), name.len() - 1) } != 0 {
        return Err(io_error(io::Error::last_os_error()));
    }
    unsafe { CStr::from_ptr(name.as_ptr()) }
        .to_str()
        .map(str::to_owned)
        .map_err(io_error)
}

fn is_dead_here(owner: &Value, host: &str) -> bool {
    if owner["host"].as_str() != Some(host) {
        return false;
    }
    let Some(pid) = owner["pid"]
        .as_i64()
        .and_then(|p| i32::try_from(p).ok())
        .filter(|p| *p > 0)
    else {
        return false;
    };
    // EPERM, a recycled PID or an unknown owner are treated conservatively as held.
    unsafe {
        libc::kill(pid, 0) != 0 && io::Error::last_os_error().raw_os_error() == Some(libc::ESRCH)
    }
}

pub(super) fn held(dir: &Path) -> Outcome<bool> {
    let Some(raw) = files::read(&dir.join(".lock"))? else {
        return Ok(false);
    };
    let owner = serde_json::from_slice::<Value>(&raw).unwrap_or(Value::Null);
    Ok(!is_dead_here(&owner, &hostname()?))
}

fn break_guard(dir: &Path) -> Outcome<File> {
    let file = OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .mode(0o600)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(dir.join(".lock-break"))
        .map_err(io_error)?;
    if !file.metadata().map_err(io_error)?.is_file() {
        return Err(conflict("PATH_ESCAPE", "Invalid lock-break gate"));
    }
    // File::try_lock uses flock(LOCK_EX | LOCK_NB) on Linux, like Python lock_break.
    match file.try_lock() {
        Ok(()) => Ok(file),
        Err(fs::TryLockError::WouldBlock) => Err(conflict(
            "LOCKED",
            "Another process is checking the operation lock",
        )),
        Err(fs::TryLockError::Error(e)) => Err(io_error(e)),
    }
}

pub(super) struct Lock {
    directory: files::Directory,
    path: PathBuf,
    bytes: Vec<u8>,
}

impl Lock {
    pub(super) fn acquire(dir: &Path, run_id: &str, recover: bool) -> Outcome<Self> {
        let directory = files::Directory::open(dir)?;
        let dir = directory.anchor();
        let _guard = break_guard(&dir)?;
        let path = dir.join(".lock");
        let host = hostname()?;
        if let Some(raw) = files::read_at(&path)? {
            let owner = serde_json::from_slice::<Value>(&raw).unwrap_or(Value::Null);
            let stale = is_dead_here(&owner, &host);
            if !(recover && stale && owner["run_id"].as_str() == Some(run_id)) {
                return Err(conflict(
                    if stale { "STALE_LOCK" } else { "LOCKED" },
                    "Operation lock is held; inspect the owner and its journal",
                ));
            }
            // Only dead owners can reach this branch. Python/native lock breakers hold
            // the same gate, and no normal writer can acquire before this unlink.
            if files::read_at(&path)?.as_deref() != Some(raw.as_slice()) {
                return Err(conflict(
                    "LOCKED",
                    "Operation lock changed during inspection",
                ));
            }
            fs::remove_file(&path).map_err(io_error)?;
            directory.sync()?;
        }
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default();
        let bytes = serde_json::to_vec(&json!({"host":host,"pid":std::process::id(),"run_id":run_id,
            "created_at":chrono::DateTime::from_timestamp(now.as_secs() as i64,now.subsec_nanos()).map(|dt|dt.to_rfc3339())})).map_err(io_error)?;
        // Publish complete PID metadata in one non-replacing filesystem operation.
        let tmp = files::Temporary::create(&dir, &bytes, 0o600)?;
        match fs::hard_link(tmp.path(), &path) {
            Ok(()) => (),
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {
                return Err(conflict(
                    "LOCKED",
                    "Another process acquired the operation lock",
                ));
            }
            Err(e) => return Err(io_error(e)),
        }
        let lock = Self {
            directory,
            path,
            bytes,
        };
        drop(tmp);
        lock.directory.sync()?;
        Ok(lock)
    }
}

impl Drop for Lock {
    fn drop(&mut self) {
        if matches!(files::read_at(&self.path),Ok(Some(bytes)) if bytes == self.bytes) {
            let _ = fs::remove_file(&self.path);
            let _ = self.directory.sync();
        }
    }
}

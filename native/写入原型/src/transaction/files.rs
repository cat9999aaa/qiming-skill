use super::{Outcome, conflict, digest, io_error};
use std::{
    fs::{self, File, OpenOptions, Permissions},
    io::{self, Read, Write},
    os::fd::AsRawFd,
    os::unix::fs::{DirBuilderExt, OpenOptionsExt, PermissionsExt},
    path::{Component, Path, PathBuf},
    sync::atomic::{AtomicU64, Ordering},
    time::{SystemTime, UNIX_EPOCH},
};

// Hold a directory descriptor so replacing any parent path with a symlink cannot
// redirect a subsequent rename, link or unlink into another project.
pub(super) struct Directory(File);
impl Directory {
    pub(super) fn open(path: &Path) -> Outcome<Self> {
        let filepath = |p: &Path| {
            OpenOptions::new()
                .read(true)
                .custom_flags(libc::O_NOFOLLOW | libc::O_DIRECTORY)
                .open(p)
                .map_err(|e| {
                    if matches!(e.raw_os_error(), Some(libc::ELOOP | libc::ENOTDIR)) {
                        conflict("PATH_ESCAPE", "Invalid directory component")
                    } else {
                        io_error(e)
                    }
                })
        };
        if !path.is_absolute() {
            return Err(conflict("PATH_ESCAPE", "Directory must be absolute"));
        }
        let mut dir = Self(filepath(Path::new("/"))?);
        for component in path.components() {
            match component {
                Component::RootDir => (),
                Component::Normal(name) => dir = Self(filepath(&dir.anchor().join(name))?),
                _ => return Err(conflict("PATH_ESCAPE", "Directory must be normalized")),
            }
        }
        Ok(dir)
    }
    pub(super) fn anchor(&self) -> PathBuf {
        PathBuf::from(format!("/proc/self/fd/{}", self.0.as_raw_fd()))
    }
    pub(super) fn sync(&self) -> Outcome<()> {
        self.0.sync_all().map_err(io_error)
    }
}

pub(super) fn directory(path: &Path) -> Outcome<()> {
    Directory::open(path).map(drop)
}

pub(super) fn operations(control: &Path, create: bool) -> Outcome<PathBuf> {
    let parent = Directory::open(control)?;
    let path = control.join("operations");
    if create {
        match fs::DirBuilder::new()
            .mode(0o700)
            .create(parent.anchor().join("operations"))
        {
            Ok(()) => parent.sync()?,
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => (),
            Err(e) => return Err(io_error(e)),
        }
    }
    directory(&path)?;
    Ok(path)
}

pub(super) fn sync_dir(path: &Path) -> Outcome<()> {
    Directory::open(path)?.sync()
}

// O_NONBLOCK also prevents a FIFO substituted for an expected file from blocking.
pub(super) fn read(path: &Path) -> Outcome<Option<Vec<u8>>> {
    let (dir, name) = split(path)?;
    read_at(&dir.anchor().join(name))
}

fn split(path: &Path) -> Outcome<(Directory, &std::ffi::OsStr)> {
    let error = || conflict("PATH_ESCAPE", "Expected absolute file path");
    Ok((
        Directory::open(path.parent().ok_or_else(error)?)?,
        path.file_name().ok_or_else(error)?,
    ))
}

pub(super) fn read_at(path: &Path) -> Outcome<Option<Vec<u8>>> {
    let mut f = match OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(path)
    {
        Ok(f) => f,
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
        Err(e) if e.raw_os_error() == Some(libc::ELOOP) => {
            return Err(conflict("PATH_ESCAPE", "Refusing a symbolic link"));
        }
        Err(e) => return Err(io_error(e)),
    };
    if !f.metadata().map_err(io_error)?.is_file() {
        return Err(conflict("PATH_ESCAPE", "Refusing a non-regular file"));
    }
    let mut bytes = Vec::new();
    f.read_to_end(&mut bytes).map_err(io_error)?;
    Ok(Some(bytes))
}

static SEQUENCE: AtomicU64 = AtomicU64::new(0);

pub(super) struct Temporary(PathBuf);

impl Temporary {
    pub(super) fn create(dir: &Path, bytes: &[u8], mode: u32) -> Outcome<Self> {
        let clock = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos();
        loop {
            let index = SEQUENCE.fetch_add(1, Ordering::Relaxed);
            let name = dir.join(format!(
                ".qiming-write-{}-{clock}-{index}.tmp",
                std::process::id()
            ));
            let mut f = match OpenOptions::new()
                .write(true)
                .create_new(true)
                .mode(0o600)
                .open(&name)
            {
                Ok(f) => f,
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(io_error(e)),
            };
            let tmp = Self(name);
            f.write_all(bytes).map_err(io_error)?;
            f.set_permissions(Permissions::from_mode(mode))
                .map_err(io_error)?;
            f.sync_all().map_err(io_error)?;
            return Ok(tmp);
        }
    }

    pub(super) fn path(&self) -> &Path {
        &self.0
    }
}

impl Drop for Temporary {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}

pub(super) fn replace(path: &Path, bytes: &[u8], expected: Option<&str>) -> Outcome<()> {
    let (dir, name) = split(path)?;
    let parent = dir.anchor();
    let held = parent.join(name);
    let mode = if expected.is_some() {
        fs::symlink_metadata(&held)
            .map_err(io_error)?
            .permissions()
            .mode()
            & 0o7777
    } else {
        0o600
    };
    let tmp = Temporary::create(&parent, bytes, mode)?;
    if let Some(old) = expected
        && read_at(&held)?.as_deref().map(digest).as_deref() != Some(old)
    {
        return Err(conflict(
            "WRITE_CONFLICT",
            "Target fingerprint changed before replacement",
        ));
    }
    fs::rename(tmp.path(), held).map_err(io_error)?;
    dir.sync()
}

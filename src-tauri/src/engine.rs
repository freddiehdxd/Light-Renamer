use crate::rules::{join, split, transform, validate, Rule, Step};
use anyhow::{bail, Context, Result};
use serde::{Deserialize, Serialize};
use std::{
    collections::{HashMap, HashSet},
    io,
    path::{Path, PathBuf},
};
use walkdir::WalkDir;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Entry {
    pub path: PathBuf,
    pub folder: bool,
}
#[derive(Clone, Debug, Serialize)]
pub struct Row {
    #[serde(flatten)]
    pub entry: Entry,
    pub name: String,
    pub new_name: String,
    pub status: &'static str,
    pub error: Option<String>,
}
#[derive(Clone, Serialize, Deserialize, Debug)]
pub struct Operation {
    pub old: PathBuf,
    pub new: PathBuf,
    pub kind: String,
    #[serde(default)]
    pub requested_old: PathBuf,
    #[serde(default)]
    pub requested_new: PathBuf,
}
#[derive(Default, Serialize)]
pub struct Report {
    pub count: usize,
    pub errors: Vec<String>,
    pub skipped: usize,
}
pub fn key(path: &Path) -> String {
    path.to_string_lossy().replace('/', "\\").to_lowercase()
}

pub fn scan(roots: Vec<PathBuf>, recursive: bool, folders: bool) -> Result<Vec<Entry>> {
    let mut entries = Vec::new();
    let mut seen = HashSet::new();
    for root in roots {
        if !root.is_absolute() {
            bail!("Expected an absolute path")
        }
        let depth = if recursive { usize::MAX } else { 1 };
        for item in WalkDir::new(root)
            .max_depth(depth)
            .sort_by_key(|e| e.file_name().to_string_lossy().to_lowercase())
        {
            let item = item?;
            let path = item.into_path();
            if path.to_str().is_none() {
                bail!("Unsupported filename in {}", path.display())
            }
            let folder = path.is_dir();
            if path.file_name().is_some()
                && (if folder { folders } else { path.is_file() })
                && seen.insert(key(&path))
            {
                entries.push(Entry { path, folder })
            }
        }
    }
    Ok(entries)
}

fn taken(path: &Path, source: &str, seen: &HashSet<String>) -> Result<bool> {
    let k = key(path);
    if k == source {
        return Ok(false);
    }
    if seen.contains(&k) {
        return Ok(true);
    }
    Ok(path.try_exists()?)
}
pub fn preview(entries: &[Entry], rules: Vec<Rule>, collision: &str) -> Result<Vec<Row>> {
    let steps = rules
        .into_iter()
        .filter(|r| r.enabled)
        .map(Step::compile)
        .collect::<Result<Vec<_>>>()?;
    let mut seen = HashSet::new();
    let mut counters = HashMap::new();
    let mut rows = Vec::with_capacity(entries.len());
    for (index, entry) in entries.iter().enumerate() {
        let path = &entry.path;
        let name = path
            .file_name()
            .context("Missing filename")?
            .to_string_lossy()
            .into_owned();
        let mut new_name = name.clone();
        let check = (|| -> Result<()> {
            new_name = transform(path, &steps, index)?;
            validate(&new_name)?;
            let source = key(path);
            let mut target = path.with_file_name(&new_name);
            if taken(&target, &source, &seen)? {
                let k = key(&target);
                if collision != "Append counter" {
                    if seen.contains(&k) {
                        bail!("Duplicate preview target")
                    }
                    bail!("Target already exists")
                }
                let (stem, ext) = split(&new_name);
                let next = counters.entry(k).or_insert(2u32);
                loop {
                    if *next >= 100000 {
                        bail!("No free counter available")
                    }
                    let candidate = join(&format!("{stem} ({next})"), ext);
                    *next += 1;
                    validate(&candidate)?;
                    target = path.with_file_name(&candidate);
                    if !taken(&target, &source, &seen)? {
                        new_name = candidate;
                        break;
                    }
                }
            }
            seen.insert(key(&target));
            Ok(())
        })();
        let error = check.err().map(|e| e.to_string());
        let status = match error.as_deref() {
            Some(_) if collision == "Skip" => "Skipped",
            Some("Duplicate preview target" | "Target already exists") => "Conflict",
            Some(_) => "Invalid",
            None if name == new_name => "Unchanged",
            None => "Ready",
        };
        rows.push(Row {
            entry: entry.clone(),
            name,
            new_name,
            status,
            error,
        });
    }
    Ok(rows)
}

// Windows MoveFileExW without MOVEFILE_REPLACE_EXISTING provides a no-clobber
// guarantee even if a destination appears between the preview and the move.
#[cfg(windows)]
fn move_once(from: &Path, to: &Path) -> io::Result<()> {
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::Storage::FileSystem::MoveFileExW;
    fn wide(path: &Path) -> Vec<u16> {
        let path = path.to_string_lossy().replace('/', "\\");
        let full = if path.starts_with(r"\\?\") {
            path
        } else if let Some(unc) = path.strip_prefix(r"\\") {
            format!(r"\\?\UNC\{unc}")
        } else {
            format!(r"\\?\{path}")
        };
        std::ffi::OsStr::new(&full)
            .encode_wide()
            .chain([0])
            .collect()
    }
    let (from, to) = (wide(from), wide(to));
    // SAFETY: both buffers are NUL-terminated and live through this call.
    if unsafe { MoveFileExW(from.as_ptr(), to.as_ptr(), 0) } == 0 {
        Err(io::Error::last_os_error())
    } else {
        Ok(())
    }
}
#[cfg(not(windows))]
fn move_once(_: &Path, _: &Path) -> io::Result<()> {
    Err(io::Error::other("This build supports Windows only"))
}
fn rename(from: &Path, to: &Path) -> Result<()> {
    if from.parent() != to.parent() || !from.is_absolute() {
        bail!("A rename must stay in the same directory")
    }
    validate(
        to.file_name()
            .and_then(|n| n.to_str())
            .context("Invalid target")?,
    )?;
    if !from.try_exists()? {
        bail!("Source no longer exists")
    }
    if key(from) == key(to) && from != to {
        let temp = from.with_file_name(format!(".lr-{}", uuid::Uuid::new_v4()));
        move_once(from, &temp)?;
        if let Err(err) = move_once(&temp, to) {
            move_once(&temp, from).with_context(|| {
                format!(
                    "Could not roll back. Recover the original at {}",
                    temp.display()
                )
            })?;
            return Err(err.into());
        }
    } else {
        move_once(from, to)?
    }
    Ok(())
}

fn remap(path: &Path, moved: &HashMap<String, PathBuf>) -> PathBuf {
    if !moved.is_empty() {
        for base in path.ancestors() {
            if let Some(target) = moved.get(&key(base)) {
                return if path == base {
                    target.clone()
                } else {
                    target.join(path.strip_prefix(base).unwrap())
                };
            }
        }
    }
    path.to_owned()
}

pub fn execute(rows: &[Row], entries: &mut [Entry]) -> (Vec<Operation>, Report) {
    let mut pending: Vec<_> = rows.iter().filter(|r| r.status == "Ready").collect();
    pending.sort_by_key(|r| r.entry.path.components().count());
    let mut moved = HashMap::new();
    let mut ops = Vec::new();
    let mut report = Report {
        skipped: rows.iter().filter(|r| r.error.is_some()).count(),
        ..Default::default()
    };
    let mut changed = HashMap::new();
    for row in pending {
        let original = &row.entry.path;
        let old = remap(original, &moved);
        let new = old.with_file_name(&row.new_name);
        if let Err(e) = rename(&old, &new) {
            report.errors.push(format!("{} — {e}", old.display()));
            continue;
        }
        if row.entry.folder {
            moved.insert(key(original), new.clone());
        }
        changed.insert(key(original), new.clone());
        ops.push(Operation {
            old,
            new,
            kind: if row.entry.folder { "folder" } else { "file" }.into(),
            requested_old: original.clone(),
            requested_new: original.with_file_name(&row.new_name),
        });
    }
    for entry in entries {
        entry.path = changed
            .remove(&key(&entry.path))
            .unwrap_or_else(|| remap(&entry.path, &moved));
    }
    report.count = ops.len();
    (ops, report)
}

pub fn undo(ops: &[Operation], entries: &mut [Entry]) -> (Vec<Operation>, Report) {
    let mut report = Report::default();
    let mut failed: Vec<Operation> = vec![];
    let mut reverse = HashMap::new();
    for op in ops.iter().rev() {
        if let Err(e) = rename(&op.new, &op.old) {
            report.errors.push(format!("{} — {e}", op.new.display()));
            failed.push(op.clone());
            continue;
        }
        reverse.insert(key(&op.new), op.old.clone());
        if op.kind == "folder" {
            for f in &mut failed {
                for path in [&mut f.old, &mut f.new] {
                    if let Ok(rest) = path.strip_prefix(&op.new) {
                        *path = op.old.join(rest)
                    }
                }
            }
        }
        report.count += 1;
    }
    for entry in entries {
        // Walk up through restored parents, even for case-only changes.
        let mut path = entry.path.clone();
        for base in entry.path.ancestors() {
            if let Some(old) = reverse.get(&key(base)) {
                path = if path == base {
                    old.clone()
                } else if let Ok(tail) = path.strip_prefix(base) {
                    old.join(tail)
                } else {
                    path
                };
            }
        }
        entry.path = path;
    }
    failed.reverse();
    (failed, report)
}

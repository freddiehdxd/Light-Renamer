#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod engine;
mod rules;
mod storage;
#[cfg(test)]
mod tests;
mod thumbnails;

use anyhow::{ensure, Context, Result};
use engine::{key, Entry, Operation, Row};
use rules::Rule;
use serde_json::{json, Value};
use std::{
    collections::HashSet,
    path::PathBuf,
    sync::{Arc, Mutex},
};
use storage::{home, load, log, read, save_log, save_rules, write};
use tauri::{DragDropEvent, Manager, State, WindowEvent};

type Reply<T> = Result<T, String>;
#[derive(Default)]
struct Session {
    entries: Vec<Entry>,
    rows: Vec<Row>,
    revision: u64,
    undo: Vec<Operation>,
}
type Shared = Arc<Mutex<Session>>;
#[derive(Default)]
struct Drops(Mutex<Vec<PathBuf>>);
async fn work<T: Send + 'static>(task: impl FnOnce() -> Result<T> + Send + 'static) -> Reply<T> {
    tauri::async_runtime::spawn_blocking(task)
        .await
        .map_err(|e| e.to_string())?
        .map_err(|e| format!("{e:#}"))
}
#[tauri::command]
async fn startup(state: State<'_, Shared>) -> Reply<Value> {
    let state = state.inner().clone();
    work(move || {
        let dir = home()?;
        let saved = dir.join("methods.lrpreset");
        let prefs = dir.join("appearance.json");
        let mut issues = Vec::new();
        let mut methods = vec![Rule::new("replace")];
        // Make the other common tools discoverable without changing any filenames.
        for kind in ["case", "renumber", "add"] {
            let mut rule = Rule::new(kind);
            rule.enabled = false;
            if kind == "add" {rule.params["position"] = json!("Prefix");}
            methods.push(rule);
        }
        let mut settings = json!({});
        let mut s = state.lock().unwrap();
        if saved.exists() {
            match load(&saved) {
                Ok(m) => methods = m,
                Err(e) => issues.push(format!("Could not read your saved rules. {e}")),
            }
        } else if let Err(e) = save_rules(&saved, &methods) {
            issues.push(format!("Could not save initial rules. {e}"));
        }
        if prefs.exists() {
            match read(&prefs) {
                Ok(v) if v.is_object() => settings = v,
                _ => issues.push("Could not read view preferences.".into()),
            }
        }
        match log(&dir.join("last_undo.json")) {
            Ok(ops) => s.undo = ops,
            Err(e) => issues.push(format!("Could not read undo history. {e}")),
        }
        // Explorer can drop a selection directly on the executable.
        let roots:Vec<_>=std::env::args_os().skip(1).map(PathBuf::from)
            .filter(|p|p.is_absolute() && p.exists()).collect();
        if !roots.is_empty() {
            match engine::scan(roots,true,false) {
                Ok(entries)=>s.entries=entries,
                Err(e)=>issues.push(format!("Could not open selection. {e}"))
            }
        }
        Ok(json!({"methods":methods,"settings":settings,"undo":s.undo.len(),"issues":issues,"saved":saved.exists() && issues.is_empty()}))
    }).await
}
#[tauri::command]
async fn persist(methods: Option<Vec<Rule>>, settings: Option<Value>) -> Reply<()> {
    work(move || {
        let dir = home()?;
        if let Some(m) = methods {
            save_rules(&dir.join("methods.lrpreset"), &m)?
        }
        if let Some(p) = settings {
            write(&dir.join("appearance.json"), p)?
        }
        Ok(())
    })
    .await
}
#[tauri::command]
async fn preset(window: tauri::Window, methods: Option<Vec<Rule>>) -> Reply<Option<Vec<Rule>>> {
    work(move || {
        let dialog = rfd::FileDialog::new().set_parent(&window);
        if let Some(m) = methods {
            if let Some(path) = dialog
                .set_title("Save preset")
                .add_filter("Light Renamer preset", &["lrpreset"])
                .add_filter("JSON", &["json"])
                .set_file_name("My rules.lrpreset")
                .save_file()
            {
                save_rules(&path, &m)?;
                return Ok(Some(m));
            }
        } else if let Some(path) = dialog
            .set_title("Load preset")
            .add_filter("Supported presets", &["lrpreset", "aren", "json"])
            .add_filter("All files", &["*"])
            .pick_file()
        {
            return Ok(Some(load(&path)?));
        }
        Ok(None)
    })
    .await
}
#[tauri::command]
async fn import_items(
    window: tauri::Window,
    state: State<'_, Shared>,
    drops: State<'_, Drops>,
    source: String,
    recursive: bool,
    folders: bool,
) -> Reply<Option<usize>> {
    let state = state.inner().clone();
    let dropped = if source == "drop" {
        std::mem::take(&mut *drops.0.lock().unwrap())
    } else {
        vec![]
    };
    work(move || {
        let dialog = rfd::FileDialog::new().set_parent(&window);
        let roots = match source.as_str() {
            "files" => dialog
                .set_title("Add files")
                .pick_files()
                .unwrap_or_default(),
            "folder" => dialog
                .set_title("Add folder")
                .pick_folder()
                .into_iter()
                .collect(),
            _ => dropped,
        };
        if roots.is_empty() {
            return Ok(None);
        }
        let entries = engine::scan(roots, recursive, folders)?;
        let mut s = state.lock().unwrap();
        let mut known = s
            .entries
            .iter()
            .map(|e| key(&e.path))
            .collect::<HashSet<_>>();
        let before = s.entries.len();
        s.entries
            .extend(entries.into_iter().filter(|e| known.insert(key(&e.path))));
        s.revision += 1;
        s.rows.clear();
        Ok(Some(s.entries.len() - before))
    })
    .await
}
#[tauri::command]
async fn remove_items(state: State<'_, Shared>, indices: Option<HashSet<usize>>) -> Reply<()> {
    let state = state.inner().clone();
    work(move || {
        let mut s = state.lock().unwrap();
        let mut i = 0;
        s.entries.retain(|_| {
            let keep = indices.as_ref().is_some_and(|ids| !ids.contains(&i));
            i += 1;
            keep
        });
        s.revision += 1;
        s.rows.clear();
        Ok(())
    })
    .await
}
#[tauri::command]
async fn preview(state: State<'_, Shared>, methods: Vec<Rule>, collision: String) -> Reply<Value> {
    let state = state.inner().clone();
    work(move || {
        let mut s = state.lock().unwrap();
        s.revision += 1;
        s.rows = engine::preview(&s.entries, methods, &collision)?;
        Ok(json!({"revision":s.revision,"rows":s.rows}))
    })
    .await
}
#[tauri::command]
async fn batch(state: State<'_, Shared>, revision: u64, undo: bool) -> Reply<Value> {
    let state = state.inner().clone();
    work(move || {
        let file = home()?.join("last_undo.json");
        let mut s = state.lock().unwrap();
        ensure!(
            revision == s.revision,
            "Preview changed. Refresh and try again."
        );
        s.revision += 1;
        let rows = std::mem::take(&mut s.rows);
        let s = &mut *s;
        let (ops, mut report) = if undo {
            engine::undo(&s.undo, &mut s.entries)
        } else {
            ensure!(rows.len() == s.entries.len(), "Preview is out of date");
            engine::execute(&rows, &mut s.entries)
        };
        if report.count > 0 {
            s.undo = ops;
            if let Err(e) = save_log(&file, &s.undo) {
                report
                    .errors
                    .push(format!("Undo history was only updated in memory. {e}"))
            }
        }
        Ok(json!({"report":report,"undo":s.undo.len()}))
    })
    .await
}
#[tauri::command]
async fn thumbnail(
    state: State<'_, Shared>,
    index: usize,
    detail: bool,
) -> Reply<tauri::ipc::Response> {
    let state = state.inner().clone();
    work(move || {
        let path = state
            .lock()
            .unwrap()
            .entries
            .get(index)
            .context("Item removed")?
            .path
            .clone();
        Ok(tauri::ipc::Response::new(thumbnails::thumbnail(
            &path, detail,
        )?))
    })
    .await
}
fn main() {
    tauri::Builder::default()
        .manage(Shared::default())
        .manage(Drops::default())
        .on_window_event(|win, event| {
            if let WindowEvent::DragDrop(DragDropEvent::Drop { paths, .. }) = event {
                *win.state::<Drops>().0.lock().unwrap() = paths.clone();
            }
        })
        .invoke_handler(tauri::generate_handler![
            startup,
            persist,
            preset,
            import_items,
            remove_items,
            preview,
            batch,
            thumbnail
        ])
        .run(tauri::generate_context!())
        .expect("Could not start Light Renamer");
}

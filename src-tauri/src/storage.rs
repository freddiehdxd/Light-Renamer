use crate::{engine::Operation, rules::Rule};
use anyhow::{bail, Context, Result};
use regex::Regex;
use serde_json::{json, Value};
use std::{
    fs,
    path::{Path, PathBuf},
    sync::LazyLock,
};

pub fn home() -> Result<PathBuf> {
    let dir = PathBuf::from(std::env::var_os("LOCALAPPDATA").context("Missing local app data")?)
        .join("LightRenamer");
    fs::create_dir_all(&dir)?;
    Ok(dir)
}
pub fn read(path: &Path) -> Result<Value> {
    Ok(serde_json::from_slice(&fs::read(path)?)?)
}
pub fn write(path: &Path, data: Value) -> Result<()> {
    let mut temp = tempfile::NamedTempFile::new_in(path.parent().context("Missing directory")?)?;
    serde_json::to_writer_pretty(&mut temp, &data)?;
    temp.as_file().sync_all()?;
    temp.persist(path)?;
    Ok(())
}
pub fn save_rules(path: &Path, rules: &[Rule]) -> Result<()> {
    write(path, json!({"version":1,"methods":rules}))
}
pub fn save_log(path: &Path, ops: &[Operation]) -> Result<()> {
    write(
        path,
        json!({"version":1,"operations":ops,"created":chrono::Local::now().format("%Y-%m-%dT%H:%M:%S").to_string()}),
    )
}
pub fn log(path: &Path) -> Result<Vec<Operation>> {
    if !path.try_exists()? {
        return Ok(vec![]);
    }
    Ok(serde_json::from_value(read(path)?["operations"].take())?)
}
fn decode(bytes: &[u8]) -> String {
    if bytes.starts_with(&[255, 254]) || bytes.get(1) == Some(&0) {
        encoding_rs::UTF_16LE.decode(bytes).0.into_owned()
    } else if bytes.starts_with(&[254, 255]) || bytes.first() == Some(&0) {
        encoding_rs::UTF_16BE.decode(bytes).0.into_owned()
    } else if let Ok(s) = std::str::from_utf8(bytes) {
        s.trim_start_matches('\u{feff}').into()
    } else {
        encoding_rs::WINDOWS_1252.decode(bytes).0.into_owned()
    }
}
pub fn load(path: &Path) -> Result<Vec<Rule>> {
    let text = decode(&fs::read(path)?);
    let mut rules = vec![];
    if text.trim_start().starts_with('{') {
        let preset: Value = serde_json::from_str(&text)?;
        for data in preset["methods"]
            .as_array()
            .context("Preset needs a list of methods")?
        {
            if data.get("methodname").is_some() {
                if let Some(rule) = advanced(data) {
                    rules.push(rule)
                }
            } else {
                let mut rule: Rule = serde_json::from_value(data.clone())?;
                rule.normalize()?;
                rules.push(rule)
            }
        }
    } else {
        let fields = Regex::new(r#"([A-Za-z0-9_.-]+):"((?:\\.|[^"\\])*)""#)?;
        let mut in_methods = false;
        for line in text.lines().map(str::trim) {
            let lower = line.to_lowercase();
            if lower == "[methods]" {
                in_methods = true;
                continue;
            }
            if !in_methods {
                continue;
            }
            if line.starts_with('[') {
                break;
            }
            if !lower.starts_with("method") {
                continue;
            }
            let mut data = json!({});
            for c in fields.captures_iter(line) {
                data[c[1].to_lowercase()] = json!(c[2].replace("\\\"", "\"").replace("\\\\", "\\"));
            }
            if let Some(rule) = advanced(&data) {
                rules.push(rule)
            }
        }
        if !in_methods {
            bail!("Unrecognized preset format")
        }
    }
    // Hand-edited presets can contain duplicate IDs. Each instance needs its own editor.
    let mut ids = std::collections::HashSet::new();
    for rule in &mut rules {
        if rule.method_id.is_empty() || !ids.insert(rule.method_id.clone()) {
            rule.method_id = uuid::Uuid::new_v4().to_string();
            ids.insert(rule.method_id.clone());
        }
    }
    Ok(rules)
}
fn tags(text: &str) -> String {
    static INC: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"(?i)<\s*Inc\s*Nr(?:Dir)?(?::[^>]*)?\s*>").unwrap());
    INC.replace_all(text, "<num>")
        .replace("<Name>", "<name>")
        .replace("<Filename>", "<filename>")
        .replace("<Ext>", "<ext>")
        .replace("<Extension>", "<ext>")
}
fn advanced(data: &Value) -> Option<Rule> {
    let s = |k: &str| data[k].as_str().unwrap_or_default();
    let yes = |k: &str| {
        data[k] == true
            || data[k] == 1
            || matches!(
                s(k).trim().to_lowercase().as_str(),
                "true" | "1" | "yes" | "on"
            )
    };
    let n = |k: &str, d: i64| data[k].as_i64().or_else(|| s(k).parse().ok()).unwrap_or(d);
    let name = s("methodname").to_lowercase();
    let kind = match name.as_str() {
        "newname" => "new_name",
        "removepattern" | "replace" => "replace",
        "newcase" => "case",
        "trim" | "add" | "remove" => &name,
        _ => return None,
    };
    let mut rule = Rule::new(kind);
    rule.enabled = data.get("active").is_none() || yes("active");
    let p = &mut rule.params;
    p["apply_to"] = json!(match s("applyto").to_lowercase().as_str() {
        "nameandextension" | "filename" | "nameextension" => "Full filename",
        "extension" => "Extension",
        _ => "Name",
    });
    match kind {
        "new_name" => {
            p["pattern"] = json!(tags(s("mask")));
            p["keep_extension"] = json!(p["apply_to"] == "Name")
        }
        "replace" => {
            let remove = name == "removepattern";
            p["find"] = json!(tags(s(if remove { "pattern" } else { "replace" })));
            if !remove {
                p["replace"] = json!(tags(s("replacewith")));
                let nth = n("occurrence", 0);
                p["occurrence"] = json!(if nth <= 0 {
                    "All"
                } else if nth == 1 {
                    "First"
                } else {
                    "Nth"
                });
                if nth > 1 {
                    p["nth"] = json!(nth)
                }
            }
            p["regex"] = json!(yes("regularexpressions"));
            p["case_sensitive"] = json!(yes("casesensitive"))
        }
        "case" => {
            p["case"] = json!(match s("casetype").to_lowercase().as_str() {
                "lower" | "lowercase" => "Lower",
                "upper" | "uppercase" => "Upper",
                "sentence" | "sentencecase" => "Sentence",
                _ => "Title",
            })
        }
        "trim" => {
            p["characters"] = json!(s("characters"));
            p["mode"] = json!("Edges")
        }
        "add" => {
            p["text"] = json!(tags(data["text"].as_str().unwrap_or(s("add"))));
            p["position"] = json!(match s("position").to_lowercase().as_str() {
                "prefix" | "start" | "beginning" => "Prefix",
                "index" | "position" => "Index",
                _ => "Suffix",
            });
            p["index"] = json!(n("index", 0))
        }
        "remove" => {
            p["start"] = json!(n("start", 1));
            p["count"] = json!(n("count", 1));
            p["from_end"] = json!(yes("fromend"))
        }
        _ => return None,
    }
    Some(rule)
}

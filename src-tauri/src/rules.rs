use anyhow::{anyhow, bail, Result};
use chrono::{
    format::{Item, StrftimeItems},
    DateTime, Local,
};
use fancy_regex::{Captures, Regex as Pattern};
use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::{path::Path, sync::LazyLock};

static TAGS: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"<([^<>]+)>").unwrap());
static SPACES: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\s+").unwrap());
static DEFAULTS: LazyLock<Value> =
    LazyLock::new(|| serde_json::from_str(include_str!("../../src/defaults.json")).unwrap());

fn enabled() -> bool {
    true
}
fn id() -> String {
    uuid::Uuid::new_v4().simple().to_string()[..8].into()
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Rule {
    pub method_type: String,
    #[serde(default)]
    pub params: Value,
    #[serde(default = "enabled")]
    pub enabled: bool,
    #[serde(default = "id")]
    pub method_id: String,
}
impl Rule {
    pub fn new(kind: &str) -> Self {
        Self {
            method_type: kind.into(),
            enabled: true,
            method_id: id(),
            params: DEFAULTS[kind].clone(),
        }
    }
    pub fn normalize(&mut self) -> Result<()> {
        let mut merged = DEFAULTS[&self.method_type].clone();
        if merged.is_null() {
            bail!("Unsupported rule: {}", self.method_type)
        }
        if !self.params.is_null() {
            let fields = self
                .params
                .as_object()
                .ok_or_else(|| anyhow!("Missing rule fields"))?;
            merged.as_object_mut().unwrap().extend(fields.clone());
        }
        self.params = merged;
        Ok(())
    }
    fn s(&self, k: &str) -> &str {
        self.params[k].as_str().unwrap_or_default()
    }
    fn flag(&self, k: &str) -> bool {
        self.params[k].as_bool().unwrap_or(false)
    }
    fn num(&self, k: &str, fallback: i64) -> i64 {
        self.params[k]
            .as_i64()
            .or_else(|| self.s(k).trim().parse().ok())
            .unwrap_or(fallback)
    }
    fn counter(&self, index: usize) -> String {
        let n = self.num("start", 1) as i128 + index as i128 * self.num("step", 1) as i128;
        let pad = self.num("pad", 0).clamp(0, 256) as usize;
        format!("{n:0pad$}")
    }
    fn expand(&self, text: &str, name: &str, path: &Path, index: usize) -> Result<String> {
        let (stem, ext) = split(name);
        let mut out = String::new();
        let mut from = 0;
        for cap in TAGS.captures_iter(text) {
            let m = cap.get(0).unwrap();
            out.push_str(&text[from..m.start()]);
            match &cap[1] {
                "name" => out.push_str(stem),
                "ext" => out.push_str(ext),
                "filename" => out.push_str(name),
                "parent" => out.push_str(
                    path.parent()
                        .and_then(Path::file_name)
                        .and_then(|s| s.to_str())
                        .unwrap_or_default(),
                ),
                "num" => out.push_str(&self.counter(index)),
                tag if tag.starts_with("date") => {
                    let fmt = tag
                        .strip_prefix("date:")
                        .filter(|s| !s.is_empty())
                        .unwrap_or("%Y-%m-%d");
                    let fmt = fmt.replace("%f", "%6f");
                    if StrftimeItems::new(&fmt).any(|i| matches!(i, Item::Error)) {
                        bail!("Invalid date format")
                    }
                    let dt = path
                        .metadata()
                        .and_then(|m| m.modified())
                        .map(DateTime::<Local>::from)
                        .unwrap_or_else(|_| Local::now());
                    out.push_str(&dt.format(&fmt).to_string())
                }
                _ => out.push_str(m.as_str()),
            }
            if out.len() > 32768 {
                bail!("Pattern is too long")
            }
            from = m.end();
        }
        out.push_str(&text[from..]);
        Ok(out)
    }
}

pub fn split(name: &str) -> (&str, &str) {
    match name.rsplit_once('.') {
        Some((stem, ext)) if !stem.is_empty() && !ext.is_empty() => (stem, ext),
        _ => (name, ""),
    }
}
pub fn join(stem: &str, ext: &str) -> String {
    let ext = ext.trim_start_matches('.');
    if ext.is_empty() {
        stem.into()
    } else {
        format!("{stem}.{ext}")
    }
}
pub fn validate(name: &str) -> Result<()> {
    if name.trim().is_empty() {
        bail!("Filename is empty")
    }
    if name.chars().any(|c| c < ' ' || "<>:\"/\\|?*".contains(c)) {
        bail!("Filename contains a Windows-reserved character")
    }
    if name.ends_with([' ', '.']) {
        bail!("Filename cannot end with a space or dot")
    }
    let base = name
        .split('.')
        .next()
        .unwrap()
        .trim_end()
        .to_ascii_uppercase();
    if matches!(base.as_str(), "AUX" | "CON" | "NUL" | "PRN")
        || (base.starts_with("COM") || base.starts_with("LPT"))
            && matches!(
                &base[3..],
                "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" | "¹" | "²" | "³"
            )
    {
        bail!("{base} is a Windows-reserved device name")
    }
    if name.encode_utf16().count() > 255 {
        bail!("Filename exceeds 255 UTF-16 units")
    }
    Ok(())
}

pub struct Step {
    rule: Rule,
    pattern: Option<Pattern>,
}
impl Step {
    pub fn compile(mut rule: Rule) -> Result<Self> {
        rule.normalize()?;
        let pattern = if rule.method_type == "replace" && !rule.s("find").is_empty() {
            let find = rule.s("find");
            let expr = if rule.flag("regex") {
                find.to_owned()
            } else {
                regex::escape(find)
            };
            let flags = if rule.flag("case_sensitive") {
                ""
            } else {
                "(?i)"
            };
            // The legacy engine leaves a malformed search pattern unchanged.
            Pattern::new(&format!("{flags}{expr}")).ok()
        } else {
            None
        };
        Ok(Self { rule, pattern })
    }
    fn replace(&self, text: &str) -> Result<String> {
        let Some(pattern) = &self.pattern else {
            return Ok(text.into());
        };
        let p = &self.rule;
        let matches = pattern
            .captures_iter(text)
            .collect::<std::result::Result<Vec<_>, _>>()?;
        let mut result = String::new();
        let mut prev = 0;
        for (i, caps) in matches.iter().enumerate() {
            let use_match = match p.s("occurrence") {
                "First" => i == 0,
                "Last" => i + 1 == matches.len(),
                "Nth" => i + 1 == p.num("nth", 1).max(1) as usize,
                _ => true,
            };
            if !use_match {
                continue;
            }
            let m = caps.get(0).unwrap();
            result.push_str(&text[prev..m.start()]);
            if p.flag("regex") {
                result.push_str(
                    &replacement(p.s("replace"), caps)
                        .map_err(|e| anyhow!("Invalid replacement: {e}"))?,
                )
            } else {
                result.push_str(p.s("replace"))
            }
            prev = m.end();
            if result.len() > 32768 {
                bail!("Replacement is too long")
            }
        }
        result.push_str(&text[prev..]);
        Ok(result)
    }
    fn apply(&self, name: &str, path: &Path, index: usize) -> Result<String> {
        let p = &self.rule;
        let (stem, ext) = split(name);
        let scope = p.s("apply_to");
        let text = match scope {
            "Full filename" => name,
            "Extension" => ext,
            _ => stem,
        };
        let offset = |n: usize| {
            text.char_indices()
                .nth(n)
                .map(|(i, _)| i)
                .unwrap_or(text.len())
        };
        let part = match p.method_type.as_str() {
            "new_name" => {
                let result = p.expand(p.s("pattern"), name, path, index)?;
                if matches!(scope, "" | "Name") && !p.flag("keep_extension") {
                    return Ok(result);
                }
                result
            }
            "replace" => self.replace(text)?,
            "add" | "renumber" => {
                let insert = if p.method_type == "add" {
                    p.expand(p.s("text"), name, path, index)?
                } else {
                    format!("{}{}", p.s("separator"), p.counter(index))
                };
                let at = match p.s("position") {
                    "Prefix" => 0,
                    "Index" => offset(p.num("index", 0).max(0) as usize),
                    _ => text.len(),
                };
                format!("{}{}{}", &text[..at], insert, &text[at..])
            }
            "remove" => {
                let count = p.num("count", 0).max(0) as usize;
                let start = (p.num("start", 1).max(1) - 1) as usize;
                let at = if p.flag("from_end") {
                    text.chars().count().saturating_sub(start + count)
                } else {
                    start
                };
                format!("{}{}", &text[..offset(at)], &text[offset(at + count)..])
            }
            "case" => match p.s("case") {
                "Lower" => text.to_lowercase(),
                "Upper" => text.to_uppercase(),
                "Sentence" => {
                    let lower = text.to_lowercase();
                    let mut chars = lower.chars();
                    chars
                        .next()
                        .map(|c| format!("{}{}", c.to_uppercase(), chars.as_str()))
                        .unwrap_or_default()
                }
                _ => {
                    let mut start = true;
                    let mut result = String::new();
                    for c in text.chars() {
                        if start {
                            result.extend(c.to_uppercase())
                        } else {
                            result.extend(c.to_lowercase())
                        }
                        start = !(c.is_lowercase() || c.is_uppercase());
                    }
                    result
                }
            },
            "trim" => {
                let chars = p.s("characters");
                let trimmed = if p.s("mode") == "Collapse spaces" {
                    text
                } else if chars.is_empty() {
                    text.trim()
                } else {
                    text.trim_matches(|c: char| chars.contains(c))
                };
                if p.s("mode") == "Edges" {
                    trimmed.into()
                } else {
                    SPACES.replace_all(trimmed, " ").into_owned()
                }
            }
            _ => bail!("Unknown rule"),
        };
        Ok(match scope {
            "Full filename" => part,
            "Extension" => join(stem, &part),
            _ => join(&part, ext),
        })
    }
}

pub fn transform(path: &Path, steps: &[Step], index: usize) -> Result<String> {
    let mut name = path
        .file_name()
        .and_then(|s| s.to_str())
        .ok_or_else(|| anyhow!("Invalid source name"))?
        .to_owned();
    for step in steps {
        name = step.apply(&name, path, index)?;
        if name.len() > 32768 {
            bail!("Result is too long")
        }
    }
    Ok(name)
}

// Preserve Python's \1 and \g<name> syntax. A dollar sign is literal.
fn replacement(template: &str, caps: &Captures<'_>) -> Result<String> {
    let mut chars = template.chars().peekable();
    let mut out = String::new();
    while let Some(c) = chars.next() {
        if c != '\\' {
            out.push(c);
            continue;
        }
        let next = chars.next().ok_or_else(|| anyhow!("Incomplete escape"))?;
        match next {
            '1'..='9' | 'g' => {
                let group = if next == 'g' {
                    if chars.next() != Some('<') {
                        bail!("Expected <group>")
                    }
                    let mut group = String::new();
                    loop {
                        match chars.next() {
                            Some('>') => break,
                            Some(c) => group.push(c),
                            None => bail!("Unclosed group"),
                        }
                    }
                    group
                } else {
                    let mut n = next.to_string();
                    if chars.peek().is_some_and(char::is_ascii_digit) {
                        n.push(chars.next().unwrap())
                    }
                    n
                };
                let matched = if let Ok(n) = group.parse::<usize>() {
                    if n >= caps.len() {
                        bail!("Invalid group {n}")
                    }
                    caps.get(n)
                } else {
                    Some(
                        caps.name(&group)
                            .ok_or_else(|| anyhow!("Unknown group {group}"))?,
                    )
                };
                if let Some(m) = matched {
                    out.push_str(m.as_str())
                }
            }
            '\\' => out.push('\\'),
            't' => out.push('\t'),
            'r' => out.push('\r'),
            'n' => out.push('\n'),
            c if c.is_ascii_alphabetic() => bail!("Unknown escape \\{c}"),
            c => {
                out.push('\\');
                out.push(c)
            }
        }
    }
    Ok(out)
}

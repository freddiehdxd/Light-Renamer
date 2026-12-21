use super::*;
use engine::{execute, preview, scan, undo};
use std::{fs, path::Path};

#[test]
#[ignore = "Run tests/parity.py to generate cases from the original engine"]
fn python_parity() {
    let data = read(Path::new(&std::env::var("RENAMER_TEST_CASES").unwrap())).unwrap();
    let paths: Vec<PathBuf> = serde_json::from_value(data["paths"].clone()).unwrap();
    let entries = scan(paths, false, false).unwrap();
    for case in data["cases"].as_array().unwrap() {
        let rules = serde_json::from_value(case["methods"].clone()).unwrap();
        let rows = preview(&entries, rules, case["policy"].as_str().unwrap()).unwrap();
        for (i, row) in rows.iter().enumerate() {
            assert_eq!(
                json!([row.new_name, row.status]),
                case["expected"][i],
                "{} for {}",
                case["methods"],
                row.name
            );
        }
    }
}
fn file(dir: &Path, name: &str) -> Entry {
    let path = dir.join(name);
    fs::write(&path, name).unwrap();
    Entry {
        path,
        folder: false,
    }
}
fn rule(kind: &str, params: Value) -> Rule {
    let mut r = Rule::new(kind);
    r.params = params;
    r
}
fn names(entries: &[Entry], rules: Vec<Rule>) -> Vec<String> {
    preview(entries, rules, "Flag conflict")
        .unwrap()
        .into_iter()
        .map(|r| r.new_name)
        .collect()
}
#[test]
fn rule_chain_and_unicode() {
    let d = tempfile::tempdir().unwrap();
    let files = [file(d.path(), "神🌊A  b  c.JPG")];
    let mut off = Rule::new("new_name");
    off.enabled = false;
    assert_eq!(
        names(
            &files,
            vec![
                rule("remove", json!({"start":2,"count":1})),
                rule("trim", json!({})),
                off,
                rule("case", json!({"case":"Lower","apply_to":"Full filename"})),
                rule("add", json!({"text":"-","position":"Index","index":1})),
                rule("replace", json!({"find":"a","replace":"Q"})),
                rule("renumber", json!({"separator":"_","start":"-3","pad":"3"})),
            ]
        ),
        ["神-Q b c_-03.jpg"]
    );
    assert_eq!(
        names(
            &files,
            vec![rule(
                "new_name",
                json!({"pattern":"<name>-<num>.<ext>","keep_extension":false})
            )]
        ),
        ["神🌊A  b  c-01.JPG"]
    );
}
#[test]
fn occurrences_and_captures() {
    let d = tempfile::tempdir().unwrap();
    let files = [file(d.path(), "xAxaXA.txt")];
    for (mode, result) in [
        ("All", "$A$a$A.txt"),
        ("First", "$AxaXA.txt"),
        ("Nth", "xA$aXA.txt"),
        ("Last", "xAxa$A.txt"),
    ] {
        assert_eq!(
            names(
                &files,
                vec![rule(
                    "replace",
                    json!({"regex":true,"find":"x(a)","replace":r"$\1","nth":2,"occurrence":mode})
                )]
            ),
            [result]
        )
    }
    let r = rule("replace", json!({"regex":true,"find":"x","replace":r"\2"}));
    assert_eq!(
        preview(&files, vec![r], "Fail").unwrap()[0].status,
        "Invalid"
    );
}
#[test]
fn invalid_names() {
    for name in [
        "",
        " ",
        "nul.txt",
        "LPT1",
        "con.tar.gz",
        "a\\b",
        "foo.",
        "a:b",
        "x\n",
        "file?",
        "..",
        "a/",
        "end ",
        "😀".repeat(128).as_str(),
    ] {
        assert!(rules::validate(name).is_err(), "{name}")
    }
}
#[test]
fn collisions() {
    let d = tempfile::tempdir().unwrap();
    let files = [file(d.path(), "a.txt"), file(d.path(), "b.txt")];
    let r = rule("new_name", json!({"pattern":"same"}));
    for (policy, status) in [
        ("Flag conflict", "Conflict"),
        ("Skip", "Skipped"),
        ("Append counter", "Ready"),
    ] {
        assert_eq!(
            preview(&files, vec![r.clone()], policy).unwrap()[1].status,
            status
        )
    }
    file(d.path(), "same.txt");
    let rows = preview(&files, vec![r], "Append counter").unwrap();
    assert_eq!(rows[0].new_name, "same (2).txt");
    assert_eq!(rows[1].new_name, "same (3).txt");
}
#[test]
fn nested_and_case_only() {
    let d = tempfile::tempdir().unwrap();
    let root = d.path().join("Album");
    fs::create_dir_all(root.join("S1")).unwrap();
    file(&root.join("S1"), "照.jpg");
    assert!(scan(vec![root.clone()], false, false).unwrap().is_empty());
    let mut entries = scan(vec![root.clone(), root.clone()], true, true).unwrap();
    assert_eq!(entries.len(), 3);
    let before = entries.clone();
    let rows = preview(
        &entries,
        vec![
            rule("add", json!({"text":"-a"})),
            rule("case", json!({"case":"Lower"})),
        ],
        "Fail",
    )
    .unwrap();
    let (ops, report) = execute(&rows, &mut entries);
    assert_eq!(report.count, 3, "{:?}", report.errors);
    assert!(d.path().join("album-a/s1-a/照-a.jpg").exists());
    let log_path = d.path().join("log.json");
    save_log(&log_path, &ops).unwrap();
    assert_eq!(undo(&log(&log_path).unwrap(), &mut entries).1.count, 3);
    for (a, b) in entries.iter().zip(before) {
        assert_eq!(a.path, b.path);
        assert!(a.path.exists())
    }
    let rows = preview(
        &entries,
        vec![rule("case", json!({"case":"Lower"}))],
        "Fail",
    )
    .unwrap();
    let (ops, report) = execute(&rows, &mut entries);
    assert_eq!(report.count, 2);
    assert_eq!(undo(&ops, &mut entries).1.count, 2);
}
#[test]
fn never_overwrite_and_retry_undo() {
    let d = tempfile::tempdir().unwrap();
    let mut entries = [file(d.path(), "a.txt"), file(d.path(), "b.txt")];
    let rows = preview(&entries, vec![rule("add", json!({"text":"_"}))], "Fail").unwrap();
    let other = file(d.path(), "a_.txt");
    let (ops, report) = execute(&rows, &mut entries);
    assert_eq!(report.errors.len(), 1);
    assert_eq!(fs::read_to_string(other.path).unwrap(), "a_.txt");
    let conflict = file(d.path(), "b.txt");
    let (pending, report) = undo(&ops, &mut entries);
    assert_eq!(report.errors.len(), 1);
    fs::remove_file(conflict.path).unwrap();
    assert_eq!(undo(&pending, &mut entries).1.count, 1);
}
#[test]
fn preset_formats() {
    let d = tempfile::tempdir().unwrap();
    let files = [file(d.path(), "old_extra.jpg")];
    let p = d.path().join("test.aren");
    fs::write(
        &p,
        r#"{"methods":[{"methodname":"newname","mask":"item_<IncNr>"}]}"#,
    )
    .unwrap();
    assert_eq!(names(&files, load(&p).unwrap()), ["item_01.jpg"]);
    let text="[methods]\nmethod0000=methodname:\"removepattern\"; active:\"1\"; pattern:\"_.+\"; regularexpressions:\"1\";";
    for bytes in [
        text.as_bytes().to_vec(),
        format!("\u{feff}{text}")
            .encode_utf16()
            .flat_map(u16::to_le_bytes)
            .collect(),
    ] {
        fs::write(&p, bytes).unwrap();
        let methods = load(&p).unwrap();
        save_rules(&p, &methods).unwrap();
        assert_eq!(names(&files, load(&p).unwrap()), ["old.jpg"])
    }
}
#[test]
fn thumbnails_and_limits() {
    let d = tempfile::tempdir().unwrap();
    let path = d.path().join("旅行.png");
    image::RgbaImage::new(320, 160).save(&path).unwrap();
    let bytes = thumbnails::thumbnail(&path, false).unwrap();
    let result = image::load_from_memory(&bytes).unwrap();
    assert_eq!((result.width(), result.height()), (160, 80));
    fs::File::create(&path)
        .unwrap()
        .set_len(101 * 1024 * 1024)
        .unwrap();
    assert!(thumbnails::thumbnail(&path, false).is_err());
}
#[test]
fn ten_thousand_duplicates() {
    let d = tempfile::tempdir().unwrap();
    let entries: Vec<_> = (0..10000)
        .map(|i| Entry {
            path: d.path().join(format!("IMG_{i}.jpg")),
            folder: false,
        })
        .collect();
    let t = std::time::Instant::now();
    let rows = preview(
        &entries,
        vec![rule("new_name", json!({"pattern":"same"}))],
        "Append counter",
    )
    .unwrap();
    println!("10K duplicates: {:?}", t.elapsed());
    assert_eq!(rows.last().unwrap().new_name, "same (10000).jpg");
}

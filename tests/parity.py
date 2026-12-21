"""Compare native previews against the original application in an isolated directory."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from light_renamer.engine import FileEntry, RenameMethod, build_preview, load_methods
from light_renamer.ui import status_label

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp) / "Photos"
    folder.mkdir()
    entries = [FileEntry(folder / name) for name in (
        "IMG_0101.JPG", "IMG_0102.jpg", "旅行_🗻.jpg", "𝔄_École.PNG",
        "foo Foo foo.txt", ".hidden", "  sample    photo.jpg", "movie_extra.tar.gz",
        "a_b_c.md", "x" * 180 + ".txt", "Résumé.Txt", "A&B (copy).txt",
    )]
    for entry in entries:
        entry.path.touch()
    (folder / "same.jpg").touch()
    cases = []

    def check(*methods, policy="Flag conflict"):
        rows = build_preview(entries, methods, policy)
        cases.append(dict(methods=[m.to_dict() for m in methods], policy=policy,
                          expected=[[r.new_name, status_label(r)] for r in rows]))

    def rule(kind, **fields):
        return RenameMethod.from_dict(dict(method_type=kind, params=fields))

    check(*load_methods(ROOT / "examples/kyoto-photos.lrpreset"))
    for scope in ("Name", "Extension", "Full filename"):
        for mode in ("Title", "Lower", "Upper", "Sentence"):
            check(rule("case", case=mode, apply_to=scope))
        for mode in ("Edges", "Edges and collapse spaces", "Collapse spaces"):
            check(rule("trim", mode=mode, apply_to=scope))
        for reverse in (False, True):
            check(rule("remove", from_end=reverse, start=2, count=3, apply_to=scope))
        for position in ("Prefix", "Suffix", "Index"):
            check(rule("renumber", start=-4, step="2", pad=3, position=position,
                       separator="-", index=2, apply_to=scope))
            check(rule("add", text="<num>_<parent>", position=position, index=2, apply_to=scope))
    for mode in ("All", "First", "Last", "Nth"):
        for sensitive in (False, True):
            check(rule("replace", find="foo", replace="bar", occurrence=mode, nth=2,
                       case_sensitive=sensitive))
            check(rule("replace", regex=True, find=r"(fo+)", replace=r"[\1]",
                       occurrence=mode, nth="2", case_sensitive=sensitive))
    for policy in ("Flag conflict", "Skip", "Append counter"):
        for mask in ("same", "<parent>-<num>", "bad:name", "CON", "<date:%Y-%m-%d>_<name>_<ext>"):
            check(rule("new_name", pattern=mask), policy=policy)
    check(rule("replace", regex=True, find=r"(?<=IMG_)\d+", replace="2026"),
          rule("case", case="Lower"), rule("add", text="Trip-", position="Prefix"))
    fixture = Path(tmp) / "cases.json"
    fixture.write_text(json.dumps({"paths": [str(e.path) for e in entries], "cases": cases}), encoding="utf8")
    subprocess.run(["cargo", "test", "--manifest-path", "src-tauri/Cargo.toml",
                    "--release", "python_parity", "--", "--ignored"], check=True, cwd=ROOT,
                   env={**os.environ, "RENAMER_TEST_CASES": str(fixture)})
    print(f"Matched {len(cases) * len(entries)} names and statuses.")

"""Shared desktop styling and display labels."""
from collections import Counter
from difflib import SequenceMatcher

from light_renamer.engine import PreviewRow, RenameMethod

PANEL = ("#ffffff", "#1b202a")
WASH = ("#f5f7fb", "#141821")
BORDER = ("#dfe5ef", "#343d4c")
TEXT = ("#182337", "#eef3fc")
MUTED = ("#59687e", "#b0bdd1")
TINT = ("#eaf1ff", "#263956")
LINK = ("#235bd4", "#94baff")
ACCENT = "#285fe0"
HOVER = "#1c50c8"
READY = ("#08765c", "#62d7af")
WARNING = ("#ad4c18", "#ffb583")
ERROR = ("#b42337", "#ff96a2")
ALERT_BG = ("#fff6ef", "#362821")
REMOVED = ("#fce6e9", "#512b39")
FONT = ("Segoe UI", 14)
SMALL = ("Segoe UI", 13)
TITLE = ("Segoe UI Semibold", 17)
ICON = "Segoe MDL2 Assets"

RULES = {
    "new_name": ("New name", "\ue8ac"),
    "replace": ("Replace", "\ue8ab"),
    "add": ("Add text", "\ue710"),
    "remove": ("Remove text", "\ue738"),
    "renumber": ("Renumber", "\ue8fd"),
    "case": ("Change case", "\ue8d2"),
    "trim": ("Trim", "\ue8c6"),
}


def describe_rule(rule: RenameMethod) -> str:
    p = rule.params
    if rule.method_type == "replace":
        def show(value, fallback):
            if value and value.isspace():
                return "Space" if value == " " else repr(value)
            return value or fallback
        return f"{show(p.get('find'), 'Find text')}  →  {show(p.get('replace'), 'Remove')}"
    if rule.method_type == "new_name":
        return p.get("pattern") or "Empty pattern"
    if rule.method_type == "add":
        return f"{p['position']}  ·  {p['text'] or 'Empty'}"
    if rule.method_type == "remove":
        return f"{p['count']} at position {p['start']}" + (" from end" if p["from_end"] else "")
    if rule.method_type == "renumber":
        return f"{p['position']}  ·  Start {p['start']}  ·  Step {p['step']}"
    if rule.method_type == "case":
        return f"{p['apply_to']}  ·  {p['case']}"
    return p.get("mode", rule.label)


def status_label(row: PreviewRow) -> str:
    if row.error:
        if row.status.startswith("Skipped"):
            return "Skipped"
        if row.error in ("Duplicate preview target", "Target already exists"):
            return "Conflict"
        return "Invalid"
    return "Ready" if row.changed else "Unchanged"


def preview_counts(rows: list[PreviewRow]) -> tuple[str, str, str]:
    counts = Counter(status_label(row) for row in rows)
    ready = counts["Ready"]
    files = sum(1 for r in rows if r.changed and not r.error and r.entry.kind == "file")
    noun = "file" if files == ready else "item"
    if ready and not files:
        noun = "folder"
    if ready != 1:
        noun += "s"
    total = "item" if len(rows) == 1 else "items"
    summary = f"{len(rows)} {total}   ·   {ready} ready"
    if counts["Unchanged"]:
        summary += f"   ·   {counts['Unchanged']} unchanged"
    issues = []
    for label in ("Conflict", "Invalid", "Skipped"):
        n = counts[label]
        if n:
            issues.append(f"{n} {label.lower()}" + ("s" if label == "Conflict" and n != 1 else ""))
    return summary, "   ·   ".join(issues), f"Rename {ready} {noun}"


def changes(before: str, after: str):
    """Mark both sides so removals are as visible as insertions."""
    old, new = [], []
    for tag, i, j, k, end in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if i != j:
            old.append((before[i:j], tag != "equal"))
        if k != end:
            new.append((after[k:end], tag != "equal"))
    return old, new

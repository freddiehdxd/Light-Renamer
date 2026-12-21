from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable
import json
import os
import re
import uuid


INVALID_FILENAME_CHARS = set('<>:"/\\|?*')
RESERVED_BASENAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

METHOD_LABELS = {
    "new_name": "New Name",
    "replace": "Replace",
    "add": "Add Text",
    "remove": "Remove Text",
    "renumber": "Renumber",
    "case": "New Case",
    "trim": "Trim",
}


@dataclass
class FileEntry:
    path: Path
    kind: str = "file"

    @classmethod
    def from_path(cls, value: str | Path) -> "FileEntry":
        path = Path(value)
        kind = "folder" if path.is_dir() else "file"
        return cls(path=path, kind=kind)


@dataclass
class RenameMethod:
    method_type: str
    params: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    method_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    @property
    def label(self) -> str:
        return METHOD_LABELS.get(self.method_type, self.method_type.replace("_", " ").title())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RenameMethod":
        method_type = str(data.get("method_type", "replace"))
        return cls(
            method_type=method_type,
            params=dict(default_params(method_type) | dict(data.get("params", {}))),
            enabled=bool(data.get("enabled", True)),
            method_id=str(data.get("method_id") or uuid.uuid4().hex[:8]),
        )


@dataclass
class PreviewRow:
    entry: FileEntry
    original_path: Path
    new_path: Path
    original_name: str
    new_name: str
    status: str
    error: str | None = None
    changed: bool = False


@dataclass
class BatchResult:
    operations: list[dict[str, str]]
    errors: dict[str, str]

    @property
    def renamed_count(self) -> int:
        return len(self.operations)


def default_params(method_type: str) -> dict[str, Any]:
    defaults: dict[str, dict[str, Any]] = {
        "new_name": {
            "pattern": "<name>_<num>",
            "start": 1,
            "step": 1,
            "pad": 2,
            "keep_extension": True,
        },
        "replace": {
            "find": "",
            "replace": "",
            "occurrence": "All",
            "nth": 1,
            "case_sensitive": False,
            "regex": False,
            "apply_to": "Name",
        },
        "add": {
            "text": "",
            "position": "Suffix",
            "index": 0,
            "apply_to": "Name",
            "start": 1,
            "step": 1,
            "pad": 2,
        },
        "remove": {
            "start": 1,
            "count": 1,
            "from_end": False,
            "apply_to": "Name",
        },
        "renumber": {
            "position": "Suffix",
            "separator": " ",
            "start": 1,
            "step": 1,
            "pad": 2,
            "index": 0,
            "apply_to": "Name",
        },
        "case": {
            "case": "Title",
            "apply_to": "Name",
        },
        "trim": {
            "mode": "Edges and collapse spaces",
            "characters": "",
            "apply_to": "Name",
        },
    }
    return dict(defaults.get(method_type, {}))


def make_method(method_type: str) -> RenameMethod:
    return RenameMethod(method_type=method_type, params=default_params(method_type))


def split_filename(filename: str) -> tuple[str, str]:
    if not filename:
        return "", ""
    suffix = Path(filename).suffix
    if not suffix or filename == suffix:
        return filename, ""
    return filename[: -len(suffix)], suffix[1:]


def join_filename(name: str, extension: str) -> str:
    extension = extension.lstrip(".")
    return f"{name}.{extension}" if extension else name


def _path_key(path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def same_windows_path(left: Path, right: Path) -> bool:
    return _path_key(left) == _path_key(right)


def validate_filename(filename: str) -> str | None:
    if not filename or not filename.strip():
        return "Filename is empty"
    if any(char in INVALID_FILENAME_CHARS or ord(char) < 32 for char in filename):
        return "Filename contains a Windows-reserved character"
    if filename.endswith(" ") or filename.endswith("."):
        return "Filename cannot end with a space or dot"
    stem, _ = split_filename(filename)
    if stem.upper() in RESERVED_BASENAMES:
        return f"{stem} is a Windows-reserved device name"
    return None


def _selected_part(filename: str, apply_to: str) -> str:
    stem, extension = split_filename(filename)
    if apply_to == "Full filename":
        return filename
    if apply_to == "Extension":
        return extension
    return stem


def _replace_part(filename: str, apply_to: str, new_value: str) -> str:
    stem, extension = split_filename(filename)
    if apply_to == "Full filename":
        return new_value
    if apply_to == "Extension":
        return join_filename(stem, new_value)
    return join_filename(new_value, extension)


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _counter(params: dict[str, Any], index: int) -> str:
    start = _as_int(params.get("start"), 1)
    step = _as_int(params.get("step"), 1)
    pad = max(0, _as_int(params.get("pad"), 0))
    number = start + ((index - 1) * step)
    return str(number).zfill(pad)


def expand_tags(text: str, current_name: str, index: int, entry: FileEntry, params: dict[str, Any]) -> str:
    stem, extension = split_filename(current_name)

    def replace_tag(match: re.Match[str]) -> str:
        tag = match.group(1)
        if tag == "name":
            return stem
        if tag == "filename":
            return current_name
        if tag == "ext":
            return extension
        if tag == "num":
            return _counter(params, index)
        if tag == "parent":
            return entry.path.parent.name
        if tag.startswith("date"):
            fmt = "%Y-%m-%d"
            if tag.startswith("date:") and tag[5:]:
                fmt = tag[5:]
            try:
                dt = datetime.fromtimestamp(entry.path.stat().st_mtime)
            except OSError:
                dt = datetime.now()
            return dt.strftime(fmt)
        return match.group(0)

    return re.sub(r"<([^<>]+)>", replace_tag, text)


def apply_methods(filename: str, entry: FileEntry, methods: Iterable[RenameMethod], index: int) -> str:
    new_name = filename
    for method in methods:
        if not method.enabled:
            continue
        new_name = apply_method(new_name, entry, method, index)
    return new_name


def apply_method(filename: str, entry: FileEntry, method: RenameMethod, index: int) -> str:
    params = dict(default_params(method.method_type) | method.params)
    method_type = method.method_type

    if method_type == "new_name":
        pattern = str(params.get("pattern") or "")
        value = expand_tags(pattern, filename, index, entry, params)
        apply_to = str(params.get("apply_to") or "Name")
        if apply_to != "Name":
            return _replace_part(filename, apply_to, value)
        if bool(params.get("keep_extension", True)):
            _, extension = split_filename(filename)
            return join_filename(value, extension)
        return value

    if method_type == "replace":
        apply_to = str(params.get("apply_to") or "Name")
        part = _selected_part(filename, apply_to)
        replaced = _apply_replace(part, params)
        return _replace_part(filename, apply_to, replaced)

    if method_type == "add":
        apply_to = str(params.get("apply_to") or "Name")
        part = _selected_part(filename, apply_to)
        text = expand_tags(str(params.get("text") or ""), filename, index, entry, params)
        return _replace_part(filename, apply_to, _insert_text(part, text, params))

    if method_type == "remove":
        apply_to = str(params.get("apply_to") or "Name")
        part = _selected_part(filename, apply_to)
        return _replace_part(filename, apply_to, _remove_text(part, params))

    if method_type == "renumber":
        apply_to = str(params.get("apply_to") or "Name")
        part = _selected_part(filename, apply_to)
        separator = str(params.get("separator") or "")
        number = f"{separator}{_counter(params, index)}"
        return _replace_part(filename, apply_to, _insert_text(part, number, params))

    if method_type == "case":
        apply_to = str(params.get("apply_to") or "Name")
        part = _selected_part(filename, apply_to)
        return _replace_part(filename, apply_to, _apply_case(part, str(params.get("case") or "Title")))

    if method_type == "trim":
        apply_to = str(params.get("apply_to") or "Name")
        part = _selected_part(filename, apply_to)
        return _replace_part(filename, apply_to, _apply_trim(part, params))

    return filename


def _apply_replace(text: str, params: dict[str, Any]) -> str:
    find = str(params.get("find") or "")
    if not find:
        return text
    replacement = str(params.get("replace") or "")
    occurrence = str(params.get("occurrence") or "All")
    nth = max(1, _as_int(params.get("nth"), 1))

    if bool(params.get("regex", False)):
        flags = 0 if bool(params.get("case_sensitive", False)) else re.IGNORECASE
        try:
            pattern = re.compile(find, flags)
        except re.error:
            return text
        return _regex_replace(text, pattern, replacement, occurrence, nth)

    if bool(params.get("case_sensitive", False)):
        return _literal_replace(text, find, replacement, occurrence, nth)

    pattern = re.compile(re.escape(find), re.IGNORECASE)
    return _regex_replace(text, pattern, lambda _: replacement, occurrence, nth)


def _literal_replace(text: str, find: str, replacement: str, occurrence: str, nth: int) -> str:
    if occurrence == "All":
        return text.replace(find, replacement)
    if occurrence == "First":
        return text.replace(find, replacement, 1)
    positions = [match.start() for match in re.finditer(re.escape(find), text)]
    if not positions:
        return text
    pos = positions[-1] if occurrence == "Last" else positions[nth - 1] if nth <= len(positions) else None
    if pos is None:
        return text
    return text[:pos] + replacement + text[pos + len(find) :]


def _regex_replace(
    text: str,
    pattern: re.Pattern[str],
    replacement: str | Any,
    occurrence: str,
    nth: int,
) -> str:
    if occurrence == "All":
        return pattern.sub(replacement, text)
    if occurrence == "First":
        return pattern.sub(replacement, text, count=1)

    matches = list(pattern.finditer(text))
    if not matches:
        return text
    match = matches[-1] if occurrence == "Last" else matches[nth - 1] if nth <= len(matches) else None
    if match is None:
        return text
    if callable(replacement):
        value = replacement(match)
    else:
        value = match.expand(replacement)
    return text[: match.start()] + value + text[match.end() :]


def _insert_text(text: str, insert_value: str, params: dict[str, Any]) -> str:
    position = str(params.get("position") or "Suffix")
    if position == "Prefix":
        return insert_value + text
    if position == "Index":
        index = max(0, min(len(text), _as_int(params.get("index"), 0)))
        return text[:index] + insert_value + text[index:]
    return text + insert_value


def _remove_text(text: str, params: dict[str, Any]) -> str:
    count = max(0, _as_int(params.get("count"), 0))
    if count <= 0:
        return text
    start = max(1, _as_int(params.get("start"), 1))
    if bool(params.get("from_end", False)):
        start_index = max(0, len(text) - start - count + 1)
    else:
        start_index = min(len(text), start - 1)
    return text[:start_index] + text[start_index + count :]


def _apply_case(text: str, mode: str) -> str:
    if mode == "Lower":
        return text.lower()
    if mode == "Upper":
        return text.upper()
    if mode == "Sentence":
        lowered = text.lower()
        return lowered[:1].upper() + lowered[1:] if lowered else lowered
    return text.title()


def _apply_trim(text: str, params: dict[str, Any]) -> str:
    mode = str(params.get("mode") or "Edges")
    chars = str(params.get("characters") or "") or None
    value = text
    if mode in {"Edges", "Edges and collapse spaces"}:
        value = value.strip(chars)
    if mode in {"Collapse spaces", "Edges and collapse spaces"}:
        value = re.sub(r"\s+", " ", value)
    return value


def build_preview(
    entries: Iterable[FileEntry],
    methods: Iterable[RenameMethod],
    collision_rule: str = "Fail",
) -> list[PreviewRow]:
    rows: list[PreviewRow] = []
    seen_targets: set[str] = set()
    method_list = list(methods)

    for index, entry in enumerate(entries, start=1):
        original_path = entry.path
        original_name = original_path.name
        try:
            new_name = apply_methods(original_name, entry, method_list, index)
            error = validate_filename(new_name)
        except (re.error, IndexError) as exc:
            new_name = original_name
            error = f"Invalid replacement: {exc}"
        # Keep invalid input visible without passing it to Path.with_name.
        target = original_path if error else original_path.with_name(new_name)

        if not error:
            if collision_rule == "Append counter":
                target = _resolve_collision(target, original_path, seen_targets)
                new_name = target.name
            else:
                target_key = _path_key(target)
                source_key = _path_key(original_path)
                taken_by_preview = target_key in seen_targets and target_key != source_key
                taken_by_disk = target.exists() and target_key != source_key
                if taken_by_preview:
                    error = "Duplicate preview target"
                elif taken_by_disk:
                    error = "Target already exists"

        changed = not same_windows_path(original_path, target) or original_path.name != target.name
        if error:
            status = f"Error: {error}" if collision_rule != "Skip" else f"Skipped: {error}"
        elif changed:
            status = "Ready"
        else:
            status = "No change"

        rows.append(
            PreviewRow(
                entry=entry,
                original_path=original_path,
                new_path=target,
                original_name=original_name,
                new_name=new_name,
                status=status,
                error=error,
                changed=changed,
            )
        )
        if not error:
            seen_targets.add(_path_key(target))

    return rows


def _resolve_collision(target: Path, source: Path, seen_targets: set[str]) -> Path:
    source_key = _path_key(source)

    def is_taken(path: Path) -> bool:
        key = _path_key(path)
        return (key in seen_targets and key != source_key) or (path.exists() and key != source_key)

    if not is_taken(target):
        return target

    stem, extension = split_filename(target.name)
    counter = 2
    while counter < 100000:
        candidate = target.with_name(join_filename(f"{stem} ({counter})", extension))
        if not is_taken(candidate):
            return candidate
        counter += 1
    return target


def execute_rename(rows: Iterable[PreviewRow]) -> BatchResult:
    operations: list[dict[str, str]] = []
    errors: dict[str, str] = {}
    moved_folders: list[tuple[Path, Path]] = []

    pending_rows = sorted(
        [row for row in rows if not row.error and row.changed],
        key=lambda preview: len(preview.original_path.parts),
    )

    for row in pending_rows:
        if row.error or not row.changed:
            continue
        source = _remap_path(row.original_path, moved_folders)
        target = _remap_path(row.new_path, moved_folders)
        try:
            if not source.exists():
                raise FileNotFoundError("Source no longer exists")
            if target.exists() and not same_windows_path(source, target):
                raise FileExistsError("Target already exists")
            _rename_path(source, target)
            operations.append(
                {
                    "old": str(source),
                    "new": str(target),
                    "requested_old": str(row.original_path),
                    "requested_new": str(row.new_path),
                    "kind": row.entry.kind,
                }
            )
            if row.entry.kind == "folder":
                moved_folders.append((source, target))
        except OSError as exc:
            errors[str(source)] = str(exc)

    return BatchResult(operations=operations, errors=errors)


def undo_operations(operations: Iterable[dict[str, str]]) -> BatchResult:
    undone: list[dict[str, str]] = []
    errors: dict[str, str] = {}

    for operation in reversed(list(operations)):
        old = Path(operation["old"])
        new = Path(operation["new"])
        try:
            if not new.exists():
                raise FileNotFoundError("Renamed item no longer exists")
            if old.exists() and not same_windows_path(old, new):
                raise FileExistsError("Original path already exists")
            _rename_path(new, old)
            undone.append(operation)
        except OSError as exc:
            errors[str(new)] = str(exc)

    return BatchResult(operations=undone, errors=errors)


def _rename_path(source: Path, target: Path) -> None:
    if same_windows_path(source, target) and source.name != target.name:
        temp = _unique_temp_name(source)
        source.rename(temp)
        temp.rename(target)
        return
    source.rename(target)


def _remap_path(path: Path, moved_folders: Iterable[tuple[Path, Path]]) -> Path:
    result = path
    for old, new in moved_folders:
        relative = _relative_to_windows(result, old)
        if relative is not None:
            result = new if str(relative) == "." else new / relative
    return result


def _relative_to_windows(path: Path, parent: Path) -> Path | None:
    absolute_path = os.path.abspath(str(path))
    absolute_parent = os.path.abspath(str(parent))
    path_key = os.path.normcase(absolute_path)
    parent_key = os.path.normcase(absolute_parent)
    if path_key == parent_key:
        return Path(".")
    prefix = parent_key.rstrip("\\/") + os.sep
    if not path_key.startswith(prefix):
        return None
    return Path(os.path.relpath(absolute_path, absolute_parent))


def _unique_temp_name(source: Path) -> Path:
    for _ in range(100):
        candidate = source.with_name(f".light-renamer-{uuid.uuid4().hex}.tmp")
        if not candidate.exists():
            return candidate
    raise FileExistsError("Could not create temporary rename path")


def save_methods(path: str | Path, methods: Iterable[RenameMethod]) -> None:
    data = {
        "version": 1,
        "methods": [method.to_dict() for method in methods],
    }
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_methods(path: str | Path) -> list[RenameMethod]:
    text = _read_preset_text(path)
    stripped = text.lstrip()
    if stripped.startswith("{"):
        data = json.loads(text)
        raw_methods = list(data.get("methods", []))
        if raw_methods and "methodname" in raw_methods[0]:
            return _load_advanced_json_methods(raw_methods)
        return [RenameMethod.from_dict(item) for item in raw_methods]
    if "[methods]" in text.lower():
        return _load_advanced_legacy_methods(text)
    data = json.loads(text)
    return [RenameMethod.from_dict(item) for item in data.get("methods", [])]


def _read_preset_text(path: str | Path) -> str:
    data = Path(path).read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "utf-16-le", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def load_undo_log(path: str | Path) -> list[dict[str, str]]:
    undo_path = Path(path)
    if not undo_path.exists():
        return []
    data = json.loads(undo_path.read_text(encoding="utf-8"))
    return list(data.get("operations", []))


def save_undo_log(path: str | Path, operations: Iterable[dict[str, str]]) -> None:
    undo_path = Path(path)
    data = {
        "version": 1,
        "created": datetime.now().isoformat(timespec="seconds"),
        "operations": list(operations),
    }
    undo_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _load_advanced_json_methods(raw_methods: Iterable[dict[str, Any]]) -> list[RenameMethod]:
    methods: list[RenameMethod] = []
    for raw_method in raw_methods:
        method = _advanced_method_to_local(raw_method)
        if method is not None:
            methods.append(method)
    return methods


def _load_advanced_legacy_methods(text: str) -> list[RenameMethod]:
    methods: list[RenameMethod] = []
    in_methods = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        lowered = line.lower()
        if lowered == "[methods]":
            in_methods = True
            continue
        if lowered.startswith("[") and in_methods:
            break
        if not in_methods or not lowered.startswith("method") or "=" not in line:
            continue
        _, payload = line.split("=", 1)
        parsed = _parse_advanced_legacy_method(payload)
        method = _advanced_method_to_local(parsed)
        if method is not None:
            methods.append(method)
    return methods


def _parse_advanced_legacy_method(payload: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for match in re.finditer(r'([A-Za-z0-9_.-]+):"((?:\\.|[^"\\])*)"', payload):
        key = match.group(1).lower()
        value = match.group(2).replace('\\"', '"').replace("\\\\", "\\")
        values[key] = value
    return values


def _advanced_method_to_local(raw: dict[str, Any]) -> RenameMethod | None:
    method_name = str(raw.get("methodname", "")).lower()
    active = _truthy(raw.get("active", True))

    if method_name == "newname":
        method = make_method("new_name")
        method.enabled = active
        method.params["pattern"] = _convert_advanced_tags(str(raw.get("mask", "")))
        method.params["apply_to"] = _advanced_apply_to(raw.get("applyto", "name"))
        method.params["keep_extension"] = method.params["apply_to"] == "Name"
        return method

    if method_name == "replace":
        method = make_method("replace")
        method.enabled = active
        method.params["find"] = _convert_advanced_tags(str(raw.get("replace", "")))
        method.params["replace"] = _convert_advanced_tags(str(raw.get("replacewith", "")))
        method.params["case_sensitive"] = _truthy(raw.get("casesensitive", False))
        method.params["regex"] = _truthy(raw.get("regularexpressions", False))
        method.params["apply_to"] = _advanced_apply_to(raw.get("applyto", "name"))
        occurrence = _as_int(raw.get("occurrence"), 0)
        if occurrence <= 0:
            method.params["occurrence"] = "All"
        elif occurrence == 1:
            method.params["occurrence"] = "First"
        else:
            method.params["occurrence"] = "Nth"
            method.params["nth"] = occurrence
        return method

    if method_name == "removepattern":
        method = make_method("replace")
        method.enabled = active
        method.params["find"] = _convert_advanced_tags(str(raw.get("pattern", "")))
        method.params["replace"] = ""
        method.params["case_sensitive"] = _truthy(raw.get("casesensitive", False))
        method.params["regex"] = _truthy(raw.get("regularexpressions", False))
        method.params["apply_to"] = _advanced_apply_to(raw.get("applyto", "name"))
        method.params["occurrence"] = "All"
        return method

    if method_name == "newcase":
        method = make_method("case")
        method.enabled = active
        method.params["case"] = _advanced_case(raw.get("casetype", "titlecase"))
        method.params["apply_to"] = _advanced_apply_to(raw.get("applyto", "name"))
        return method

    if method_name == "trim":
        method = make_method("trim")
        method.enabled = active
        method.params["characters"] = str(raw.get("characters", ""))
        method.params["mode"] = "Edges"
        method.params["apply_to"] = _advanced_apply_to(raw.get("applyto", "name"))
        return method

    if method_name == "add":
        method = make_method("add")
        method.enabled = active
        method.params["text"] = _convert_advanced_tags(str(raw.get("text", raw.get("add", ""))))
        method.params["position"] = _advanced_position(raw.get("position", "suffix"))
        method.params["index"] = _as_int(raw.get("index"), 0)
        method.params["apply_to"] = _advanced_apply_to(raw.get("applyto", "name"))
        return method

    if method_name == "remove":
        method = make_method("remove")
        method.enabled = active
        method.params["start"] = _as_int(raw.get("start"), 1)
        method.params["count"] = _as_int(raw.get("count"), 1)
        method.params["from_end"] = _truthy(raw.get("fromend", False))
        method.params["apply_to"] = _advanced_apply_to(raw.get("applyto", "name"))
        return method

    return None


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _advanced_apply_to(value: Any) -> str:
    normalized = str(value).strip().lower()
    if normalized in {"nameandextension", "filename", "nameextension"}:
        return "Full filename"
    if normalized == "extension":
        return "Extension"
    return "Name"


def _advanced_case(value: Any) -> str:
    normalized = str(value).strip().lower()
    if normalized in {"lower", "lowercase"}:
        return "Lower"
    if normalized in {"upper", "uppercase"}:
        return "Upper"
    if normalized in {"sentence", "sentencecase"}:
        return "Sentence"
    return "Title"


def _advanced_position(value: Any) -> str:
    normalized = str(value).strip().lower()
    if normalized in {"prefix", "start", "beginning"}:
        return "Prefix"
    if normalized in {"index", "position"}:
        return "Index"
    return "Suffix"


def _convert_advanced_tags(value: str) -> str:
    converted = re.sub(r"<\s*Inc\s*Nr(?:Dir)?(?::[^>]*)?\s*>", "<num>", value, flags=re.IGNORECASE)
    replacements = {
        "<Name>": "<name>",
        "<Filename>": "<filename>",
        "<Ext>": "<ext>",
        "<Extension>": "<ext>",
    }
    for old, new in replacements.items():
        converted = converted.replace(old, new)
    return converted

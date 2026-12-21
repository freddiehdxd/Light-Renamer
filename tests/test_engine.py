from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from light_renamer.engine import (
    FileEntry,
    build_preview,
    execute_rename,
    load_methods,
    make_method,
    undo_operations,
)


class RenameEngineTests(unittest.TestCase):
    def entry(self, path: Path) -> FileEntry:
        return FileEntry.from_path(path)

    def test_replace_is_case_insensitive_by_default(self) -> None:
        with TemporaryDirectory() as temp:
            path = Path(temp) / "Summer PHOTO.txt"
            path.write_text("x", encoding="utf-8")
            method = make_method("replace")
            method.params["find"] = "photo"
            method.params["replace"] = "image"

            rows = build_preview([self.entry(path)], [method])

            self.assertEqual(rows[0].new_name, "Summer image.txt")
            self.assertEqual(rows[0].status, "Ready")

    def test_new_name_pattern_keeps_extension(self) -> None:
        with TemporaryDirectory() as temp:
            files = []
            for name in ["a.jpg", "b.jpg"]:
                path = Path(temp) / name
                path.write_text("x", encoding="utf-8")
                files.append(self.entry(path))
            method = make_method("new_name")
            method.params["pattern"] = "Photo_<num>"
            method.params["pad"] = 3

            rows = build_preview(files, [method])

            self.assertEqual([row.new_name for row in rows], ["Photo_001.jpg", "Photo_002.jpg"])

    def test_append_counter_resolves_preview_collision(self) -> None:
        with TemporaryDirectory() as temp:
            left = Path(temp) / "left.txt"
            right = Path(temp) / "right.txt"
            left.write_text("x", encoding="utf-8")
            right.write_text("x", encoding="utf-8")
            method = make_method("new_name")
            method.params["pattern"] = "same"

            rows = build_preview([self.entry(left), self.entry(right)], [method], "Append counter")

            self.assertEqual([row.new_name for row in rows], ["same.txt", "same (2).txt"])
            self.assertTrue(all(row.error is None for row in rows))

    def test_invalid_windows_name_reports_error(self) -> None:
        with TemporaryDirectory() as temp:
            path = Path(temp) / "file.txt"
            path.write_text("x", encoding="utf-8")
            method = make_method("new_name")
            method.params["pattern"] = "bad:name"

            rows = build_preview([self.entry(path)], [method])

            self.assertIn("reserved character", rows[0].error or "")

    def test_execute_and_undo_rename(self) -> None:
        with TemporaryDirectory() as temp:
            path = Path(temp) / "old.txt"
            path.write_text("x", encoding="utf-8")
            method = make_method("new_name")
            method.params["pattern"] = "new"
            rows = build_preview([self.entry(path)], [method])

            result = execute_rename(rows)

            self.assertFalse(result.errors)
            self.assertFalse(path.exists())
            self.assertTrue((Path(temp) / "new.txt").exists())

            undo = undo_operations(result.operations)

            self.assertFalse(undo.errors)
            self.assertTrue(path.exists())

    def test_folder_move_remaps_nested_file_rename(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp) / "album"
            root.mkdir()
            file_path = root / "cover.txt"
            file_path.write_text("x", encoding="utf-8")
            method = make_method("new_name")
            method.params["pattern"] = "<name>_clean"

            rows = build_preview([self.entry(root), self.entry(file_path)], [method])
            result = execute_rename(rows)

            self.assertFalse(result.errors)
            self.assertTrue((Path(temp) / "album_clean" / "cover_clean.txt").exists())

            undo = undo_operations(result.operations)

            self.assertFalse(undo.errors)
            self.assertTrue(file_path.exists())

    def test_loads_advanced_renamer_json_preset(self) -> None:
        with TemporaryDirectory() as temp:
            preset = Path(temp) / "sample.aren"
            preset.write_text(
                """
{
  "type": "preset",
  "program": "Advanced Renamer",
  "methods": [
    {
      "methodname": "newname",
      "active": true,
      "mask": "item_<IncNr>",
      "applyto": "name"
    }
  ]
}
""",
                encoding="utf-8",
            )
            path = Path(temp) / "old.txt"
            path.write_text("x", encoding="utf-8")

            methods = load_methods(preset)
            rows = build_preview([self.entry(path)], methods)

            self.assertEqual(rows[0].new_name, "item_01.txt")

    def test_loads_advanced_renamer_legacy_preset(self) -> None:
        with TemporaryDirectory() as temp:
            preset = Path(temp) / "legacy.aren"
            preset.write_text(
                """
[header]
type=preset
[methods]
method0000=methodname:"removepattern"; active:"1"; pattern:"_.+"; casesensitive:"0"; regularexpressions:"1"; applyto:"name";
""",
                encoding="utf-8",
            )
            path = Path(temp) / "movie_extra.txt"
            path.write_text("x", encoding="utf-8")

            methods = load_methods(preset)
            rows = build_preview([self.entry(path)], methods)

            self.assertEqual(rows[0].new_name, "movie.txt")

    def test_loads_utf16_advanced_renamer_preset(self) -> None:
        with TemporaryDirectory() as temp:
            preset = Path(temp) / "utf16.aren"
            preset.write_text(
                """
[methods]
method0000=methodname:"replace"; active:"1"; replace:"old"; replacewith:"new"; casesensitive:"0"; regularexpressions:"0"; applyto:"name"; occurrence:"0";
""",
                encoding="utf-16",
            )
            path = Path(temp) / "old title.txt"
            path.write_text("x", encoding="utf-8")

            methods = load_methods(preset)
            rows = build_preview([self.entry(path)], methods)

            self.assertEqual(rows[0].new_name, "new title.txt")


if __name__ == "__main__":
    unittest.main()

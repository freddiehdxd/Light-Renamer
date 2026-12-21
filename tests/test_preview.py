from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from light_renamer.engine import FileEntry, build_preview, execute_rename, make_method
from light_renamer.ui import changes, describe_rule, preview_counts, status_label


class PreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def file(self, name):
        path = self.folder / name
        path.touch()
        return FileEntry.from_path(path)

    def test_difference_keeps_unchanged_characters_and_marks_both_sides(self):
        old, new = changes("IMG_1042.JPG", "Kyoto-1042.jpg")
        self.assertEqual(old, [("IMG_", True), ("1042.", False), ("JPG", True)])
        self.assertEqual(new, [("Kyoto-", True), ("1042.", False), ("jpg", True)])
        self.assertEqual(changes("x.txt", ".txt")[0], [("x", True), (".txt", False)])

    def test_only_ready_files_count_towards_action(self):
        files = [self.file("IMG_1.jpg"), self.file("IMG_2.jpg"), self.file("keep.jpg")]
        self.file("Trip_2.jpg")
        rule = make_method("replace")
        rule.params.update(find="IMG", replace="Trip")
        rows = build_preview(files, [rule])
        self.assertEqual(list(map(status_label, rows)), ["Ready", "Conflict", "Unchanged"])
        self.assertEqual(preview_counts(rows)[1:], ("1 conflict", "Rename 1 file"))
        skipped = build_preview(files, [rule], "Skip")
        self.assertEqual(preview_counts(skipped)[1:], ("1 skipped", "Rename 1 file"))
        numbered = build_preview(files, [rule], "Append counter")
        self.assertEqual(preview_counts(numbered)[1:], ("", "Rename 2 files"))

    def test_folder_and_mixed_action(self):
        rule = make_method("add")
        rule.params["text"] = "-new"
        entries = [FileEntry.from_path(self.folder)]
        self.assertEqual(preview_counts(build_preview(entries, [rule]))[2], "Rename 1 folder")
        entries.append(self.file("photo.jpg"))
        self.assertEqual(preview_counts(build_preview(entries, [rule]))[2], "Rename 2 items")

    def test_bad_names_are_inspectable_and_excluded(self):
        file = self.file("photo.jpg")
        rule = make_method("new_name")
        for bad in ("", "../moved.jpg", "sub\\item", "folder/", "bad\nname", "nul"):
            with self.subTest(bad=bad):
                rule.params.update(pattern=bad, keep_extension=False)
                rows = build_preview([file], [rule])
                self.assertEqual(rows[0].new_name, bad)
                self.assertEqual(status_label(rows[0]), "Invalid")
                self.assertFalse(execute_rename(rows).operations)
                self.assertTrue(file.path.exists())

    def test_bad_regex_replacement_is_reported(self):
        rule = make_method("replace")
        rule.params.update(find="photo", replace=r"\2", regex=True)
        row = build_preview([self.file("photo.jpg")], [rule])[0]
        self.assertEqual(status_label(row), "Invalid")
        self.assertIn("Invalid replacement", row.error)

    def test_invisible_rule_text_has_visible_summary(self):
        rule = make_method("replace")
        rule.params.update(find=" ", replace="-")
        self.assertEqual(describe_rule(rule), "Space  →  -")

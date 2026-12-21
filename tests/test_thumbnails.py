from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from light_renamer.thumbnails import _open_shared, read_thumbnail


class ThumbnailTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_common_formats_fit_without_stretching_or_modifying_source(self):
        for ext in ("JPG", "png", "webp", "gif", "bmp", "tiff", "avif"):
            with self.subTest(ext=ext):
                path = self.folder / f"旅行 1.{ext}"
                Image.new("RGB", (320, 160), "red").save(path)
                before = path.read_bytes()
                image = read_thumbnail(path, 36)
                self.assertEqual(image.size, (36, 18))
                self.assertEqual(before, path.read_bytes())

    def test_exif_orientation(self):
        path = self.folder / "portrait.jpg"
        exif = Image.Exif()
        exif[274] = 6
        Image.new("RGB", (160, 80)).save(path, exif=exif)
        self.assertEqual(read_thumbnail(path, 40).size, (20, 40))

    def test_transparent_png_and_first_animation_frame(self):
        path = self.folder / "alpha.png"
        Image.new("RGBA", (32, 32), (64, 128, 192, 100)).save(path)
        self.assertEqual(read_thumbnail(path, 64).getpixel((0, 0))[3], 100)
        gif = self.folder / "animated.gif"
        Image.new("RGB", (40, 40), "red").save(
            gif, save_all=True, append_images=[Image.new("RGB", (40, 40), "blue")])
        self.assertEqual(read_thumbnail(gif, 32).getpixel((0, 0)), (255, 0, 0, 255))

    def test_invalid_inputs_fall_back_to_icons(self):
        for name in ("missing.jpg", "broken.png", "notes.txt", "folder.jpg"):
            path = self.folder / name
            if name.startswith("folder"):
                path.mkdir()
            elif not name.startswith("missing"):
                path.write_bytes(b"Not an image")
            self.assertIsNone(read_thumbnail(path, 32))

    def test_size_limits(self):
        path = self.folder / "large.png"
        Image.new("RGB", (32, 32)).save(path)
        for limit in ("MAX_BYTES", "MAX_PIXELS"):
            with patch("light_renamer.thumbnails." + limit, 10):
                self.assertIsNone(read_thumbnail(path, 16))

    def test_open_thumbnail_never_blocks_rename(self):
        path = self.folder / "original.png"
        Image.new("RGB", (32, 32)).save(path)
        with _open_shared(path) as stream:
            target = path.rename(self.folder / "renamed.png")
            self.assertEqual(stream.read(), target.read_bytes())

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image

from h3_prompt_optimizer.preview import HOVER_PREVIEW_SIZE, THUMBNAIL_SIZE, load_media_preview


class MediaPreviewTests(TestCase):
    def test_image_preview_has_requested_size(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.png"
            Image.new("RGB", (640, 360), "#2f8f72").save(path)
            self.assertEqual(load_media_preview(path).size, THUMBNAIL_SIZE)
            self.assertEqual(load_media_preview(path, HOVER_PREVIEW_SIZE).size, HOVER_PREVIEW_SIZE)

    def test_broken_video_uses_safe_placeholder(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "broken.mp4"
            path.write_bytes(b"not a real video")
            self.assertEqual(load_media_preview(path).size, THUMBNAIL_SIZE)

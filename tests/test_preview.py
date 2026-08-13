from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from h3_prompt_optimizer.preview import HOVER_PREVIEW_SIZE, THUMBNAIL_SIZE, load_media_preview, open_media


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

    def test_windows_cancel_open_is_not_an_error(self):
        cancelled = OSError("操作已被用户取消")
        cancelled.winerror = 1223
        with patch("h3_prompt_optimizer.preview.sys.platform", "win32"), patch(
            "h3_prompt_optimizer.preview.os.startfile", side_effect=cancelled, create=True
        ):
            self.assertFalse(open_media(Path("sample.png")))

    def test_other_windows_open_errors_are_raised(self):
        failure = OSError("无法打开")
        failure.winerror = 2
        with patch("h3_prompt_optimizer.preview.sys.platform", "win32"), patch(
            "h3_prompt_optimizer.preview.os.startfile", side_effect=failure, create=True
        ):
            with self.assertRaises(OSError):
                open_media(Path("missing.png"))

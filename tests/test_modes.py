from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from h3_prompt_optimizer.modes import MODE_LABELS, Mode, validate_inputs


class ModeValidationTests(TestCase):
    def test_i2va_uses_image_to_video_label(self):
        self.assertEqual(MODE_LABELS[Mode.I2VA], "图生视频")

    def test_t2va_accepts_no_assets(self):
        self.assertEqual(validate_inputs(Mode.T2VA, 6, []), [])

    def test_duration_range_is_enforced(self):
        self.assertIn("视频时长必须在 4–15 秒之间。", validate_inputs(Mode.T2VA, 3, []))

    def test_i2va_requires_one_image(self):
        errors = validate_inputs(Mode.I2VA, 6, [])
        self.assertTrue(any("需要1–1个图片" in error for error in errors))

    def test_fl2va_accepts_two_images(self):
        with TemporaryDirectory() as directory:
            paths = [Path(directory) / "first.png", Path(directory) / "last.jpg"]
            for path in paths:
                path.write_bytes(b"small fixture")
            self.assertEqual(validate_inputs(Mode.FL2VA, 8, paths), [])

    def test_ref2va_rejects_unsupported_audio_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "voice.wav"
            path.write_bytes(b"small fixture")
            errors = validate_inputs(Mode.REF2VA, 8, [path])
            self.assertTrue(any("不支持的素材格式" in error for error in errors))

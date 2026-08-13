from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from h3_prompt_optimizer.app import available_asset_purposes
from h3_prompt_optimizer.modes import MODE_LABELS, Mode, validate_inputs
from h3_prompt_optimizer.seedance import SeedanceMode


class ModeValidationTests(TestCase):
    def test_i2va_uses_image_to_video_label(self):
        self.assertEqual(MODE_LABELS[Mode.I2VA], "图生视频")

    def test_image_to_video_shows_only_relevant_structural_role(self):
        purposes = available_asset_purposes("MiniMax H3", Mode.I2VA, "image", 0)
        self.assertIn("作为起始画面", purposes)
        self.assertNotIn("作为结束画面", purposes)
        self.assertNotIn("作为待编辑视频", purposes)

    def test_seedance_track_fill_exposes_track_role_for_video(self):
        purposes = available_asset_purposes("Seedance 2.0", SeedanceMode.TRACK_FILL, "video", 1)
        self.assertIn("作为轨道片段", purposes)
        self.assertNotIn("作为起始画面", purposes)

    def test_t2va_accepts_no_assets(self):
        self.assertEqual(validate_inputs(Mode.T2VA, 6, []), [])

    def test_duration_range_is_enforced(self):
        self.assertIn("视频时长必须在 4–15 秒之间。", validate_inputs(Mode.T2VA, 3, []))

    def test_i2va_requires_one_image(self):
        errors = validate_inputs(Mode.I2VA, 6, [])
        self.assertTrue(any("只能使用 1 张起始图片" in error for error in errors))

    def test_i2va_explains_where_two_images_belong(self):
        with TemporaryDirectory() as directory:
            paths = [Path(directory) / "first.png", Path(directory) / "last.png"]
            for path in paths:
                path.write_bytes(b"fixture")
            errors = validate_inputs(Mode.I2VA, 6, paths)
            self.assertTrue(any("首尾帧生视频" in error and "全参考生视频" in error for error in errors))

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

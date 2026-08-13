from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from h3_prompt_optimizer.seedance import (
    SEEDANCE_LABELS,
    SeedanceMode,
    build_seedance_system_prompt,
    build_seedance_user_prompt,
    validate_seedance_inputs,
)


class SeedancePromptTests(TestCase):
    def test_i2v_uses_image_to_video_label(self):
        self.assertEqual(SEEDANCE_LABELS[SeedanceMode.I2V], "图生视频")

    def test_system_prompt_excludes_h3_protocol(self):
        prompt = build_seedance_system_prompt(
            SeedanceMode.FL_I2V, "balanced", 2, "中文", "复杂", "AUTO", "AUTO"
        )
        self.assertIn("Seedance 2.0", prompt)
        self.assertIn("Never use H3", prompt)
        self.assertNotIn("integrated_multimodal_description:", prompt)

    def test_user_prompt_uses_seedance_labels(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "first.png"
            path.write_bytes(b"fixture")
            prompt = build_seedance_user_prompt(
                SeedanceMode.I2V, "让人物挥手", 6, "9:16", [path], {}
            )
            self.assertIn("@图片1", prompt)
            self.assertNotIn("@Image 1", prompt)
            self.assertNotIn("<Picture 1>", prompt)

    def test_video_edit_requires_video(self):
        errors = validate_seedance_inputs(SeedanceMode.VIDEO_EDIT, 6, [])
        self.assertTrue(any("至少需要 1 个源视频" in error for error in errors))

    def test_i2v_error_is_seedance_specific(self):
        errors = validate_seedance_inputs(SeedanceMode.I2V, 6, [])
        self.assertTrue(any(error.startswith("Seedance 2.0 图生视频") for error in errors))

    def test_track_fill_requires_two_videos(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "one.mp4"
            path.write_bytes(b"fixture")
            errors = validate_seedance_inputs(SeedanceMode.TRACK_FILL, 6, [path])
            self.assertIn("轨道补齐至少需要 2 个源视频。", errors)

    def test_image_size_limit_is_enforced(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "large.png"
            path.write_bytes(b"x")
            with path.open("r+b") as handle:
                handle.truncate(30 * 1024 * 1024)
            errors = validate_seedance_inputs(SeedanceMode.MULTI_REF, 6, [path])
            self.assertTrue(any("必须小于 30 MB" in error for error in errors))

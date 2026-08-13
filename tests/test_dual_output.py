from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from h3_prompt_optimizer.app import CAPABILITY_TO_SEEDANCE, h3_mode_for_capability
from h3_prompt_optimizer.modes import Mode
from h3_prompt_optimizer.seedance import SeedanceMode


class DualOutputMappingTests(TestCase):
    def test_shared_capabilities_map_to_native_modes(self):
        self.assertEqual(h3_mode_for_capability("文生视频", [], {}), Mode.T2VA)
        self.assertEqual(h3_mode_for_capability("图生视频", [], {}), Mode.I2VA)
        self.assertEqual(CAPABILITY_TO_SEEDANCE["图生视频"], SeedanceMode.I2V)
        self.assertEqual(CAPABILITY_TO_SEEDANCE["首尾帧生视频"], SeedanceMode.FL_I2V)

    def test_seedance_editing_capabilities_use_h3_full_reference(self):
        self.assertEqual(h3_mode_for_capability("视频编辑（增删改）", [], {}), Mode.REF2VA)
        self.assertEqual(h3_mode_for_capability("视频延长", [], {}), Mode.REF2VA)
        self.assertEqual(h3_mode_for_capability("轨道补齐", [], {}), Mode.REF2VA)

    def test_auto_detects_text_image_and_end_frame(self):
        self.assertEqual(h3_mode_for_capability("自动判断", [], {}), Mode.T2VA)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "frame.png"
            path.write_bytes(b"fixture")
            self.assertEqual(h3_mode_for_capability("自动判断", [path], {}), Mode.I2VA)
            self.assertEqual(
                h3_mode_for_capability("自动判断", [path], {str(path): "作为结束画面"}),
                Mode.L2VA,
            )

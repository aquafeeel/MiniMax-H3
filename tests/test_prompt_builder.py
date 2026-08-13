from unittest import TestCase

from h3_prompt_optimizer.modes import Mode
from h3_prompt_optimizer.prompt_builder import build_system_prompt, build_user_prompt


class PromptBuilderTests(TestCase):
    def test_base_skill_is_embedded(self):
        prompt = build_system_prompt(Mode.T2VA)
        self.assertIn("integrated_multimodal_description", prompt)
        self.assertIn("overall_soundscape", prompt)

    def test_ref_skill_is_embedded(self):
        prompt = build_system_prompt(Mode.REF2VA)
        self.assertIn("subject_definitions", prompt)
        self.assertIn("retention_analysis", prompt)

    def test_fl2va_duration_and_shot_control(self):
        prompt = build_user_prompt(Mode.FL2VA, "女孩撑伞", 8, "16:9", [], {}, shot_count=1)
        self.assertIn("8.00 seconds", prompt)
        self.assertIn("Shot count: 1", prompt)


from unittest import TestCase

from h3_prompt_optimizer.modes import Mode
from h3_prompt_optimizer.validator import reorder_fields, validate_output


class OutputValidationTests(TestCase):
    def test_reorders_base_fields(self):
        value = """overall_soundscape: rain

integrated_multimodal_description: [Shot 1] a street

non_diegetic_music: N/A"""
        result = reorder_fields(Mode.T2VA, value)
        self.assertLess(result.index("integrated_multimodal_description:"), result.index("overall_soundscape:"))

    def test_invalid_cut_time_is_reported(self):
        value = """integrated_multimodal_description: [Shot 1] start [Shot 2] At 00:06.000, cut

overall_soundscape: room tone

non_diegetic_music: N/A"""
        warnings = validate_output(Mode.T2VA, value, 6)
        self.assertTrue(any("不在 6.00 秒时长内" in warning for warning in warnings))


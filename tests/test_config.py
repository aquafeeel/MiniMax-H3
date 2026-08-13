from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from h3_prompt_optimizer.config import load_settings, save_settings


class SettingsTests(TestCase):
    def test_remember_api_key_preference_survives_restart(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            with patch("h3_prompt_optimizer.config.config_path", return_value=path):
                save_settings("provider", "https://example.com", "model", True)
                settings = load_settings()

            self.assertTrue(settings["remember_api_key"])
            self.assertNotIn("api_key", settings)

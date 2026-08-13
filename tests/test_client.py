from unittest import TestCase

from h3_prompt_optimizer.client import (
    OPENAI_PROVIDER,
    SEEDANCE_PROVIDER,
    WORKSHOP_PROVIDER,
    ProviderConfig,
)


class ProviderConfigTests(TestCase):
    def test_seedance_provider_is_fixed(self):
        config = ProviderConfig(SEEDANCE_PROVIDER, "key")
        self.assertEqual(config.endpoint, "https://api.seedance.nz/v1/chat/completions")
        self.assertEqual(config.resolved_model, "bytedance/doubao-seed-evolving")

    def test_workshop_defaults_to_gemini(self):
        config = ProviderConfig(WORKSHOP_PROVIDER, "key")
        self.assertEqual(config.endpoint, "https://ai.t8star.org/v1/chat/completions")
        self.assertEqual(config.resolved_model, "gemini-3.5-flash")

    def test_openai_base_url_is_normalized(self):
        config = ProviderConfig(OPENAI_PROVIDER, "key", "https://example.com/v1", "vision-model")
        self.assertEqual(config.endpoint, "https://example.com/v1/chat/completions")

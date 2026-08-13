from unittest import TestCase

from h3_prompt_optimizer.client import (
    APIError,
    FASTAPI_PROVIDER,
    PROVIDERS,
    ProviderConfig,
)


class ProviderConfigTests(TestCase):
    def test_api_key_rejects_pasted_launch_commands(self):
        config = ProviderConfig(
            FASTAPI_PROVIDER,
            "cd D:\\Code\\Minimax-H3-prompt\\MiniMax-H3\r\npython -m h3_prompt_optimizer",
        )
        with self.assertRaisesRegex(APIError, "不要填写.*启动命令"):
            _ = config.resolved_key

    def test_api_key_rejects_bearer_prefix(self):
        config = ProviderConfig(FASTAPI_PROVIDER, "Bearer actual-key")
        with self.assertRaisesRegex(APIError, "Bearer"):
            _ = config.resolved_key

    def test_only_custom_fastapi_provider_is_available(self):
        self.assertEqual(PROVIDERS, (FASTAPI_PROVIDER,))

    def test_fastapi_base_url_is_normalized(self):
        config = ProviderConfig(FASTAPI_PROVIDER, "key", "https://example.com/v1", "vision-model")
        self.assertEqual(config.endpoint, "https://example.com/v1/chat/completions")

    def test_fastapi_requires_visual_model_id(self):
        config = ProviderConfig(FASTAPI_PROVIDER, "key", "https://example.com/v1", "")
        with self.assertRaisesRegex(APIError, "视觉模型 ID"):
            _ = config.resolved_model

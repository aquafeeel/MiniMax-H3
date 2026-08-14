from unittest import TestCase
from unittest.mock import patch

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

    @patch("h3_prompt_optimizer.client.PromptLLMClient._json_request")
    def test_connection_sends_image_multimodal_request(self, request):
        request.return_value = {"choices": [{"message": {"content": "OK"}}]}
        config = ProviderConfig(FASTAPI_PROVIDER, "key", "https://example.com/v1", "gemini-3.5-flash")
        from h3_prompt_optimizer.client import PromptLLMClient
        self.assertEqual(PromptLLMClient(config).test_connection(), "OK")
        payload = request.call_args.args[2]
        self.assertEqual(payload["model"], "gemini-3.5-flash")
        self.assertEqual(payload["messages"][0]["content"][1]["type"], "image_url")

    @patch("h3_prompt_optimizer.client.PromptLLMClient._json_request")
    def test_connection_surfaces_openai_business_error(self, request):
        request.return_value = {
            "error": {
                "message": "The supplied image is invalid.",
                "type": "invalid_request_error",
                "code": "invalid_image",
            }
        }
        config = ProviderConfig(FASTAPI_PROVIDER, "key", "https://llm.runninghub.ai/v1", "google/gemini-3.6-flash")
        from h3_prompt_optimizer.client import PromptLLMClient

        with self.assertRaisesRegex(APIError, "The supplied image is invalid"):
            PromptLLMClient(config).test_connection()

    @patch("h3_prompt_optimizer.client.PromptLLMClient._json_request")
    def test_connection_accepts_choice_text_compatibility_shape(self, request):
        request.return_value = {"choices": [{"text": "OK"}]}
        config = ProviderConfig(FASTAPI_PROVIDER, "key", "https://llm.runninghub.ai/v1", "google/gemini-3.6-flash")
        from h3_prompt_optimizer.client import PromptLLMClient

        self.assertEqual(PromptLLMClient(config).test_connection(), "OK")

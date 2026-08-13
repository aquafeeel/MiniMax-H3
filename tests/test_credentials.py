from unittest import TestCase
from unittest.mock import patch

from h3_prompt_optimizer.credentials import CredentialError, delete_api_key, load_api_key, save_api_key


class CredentialStoreTests(TestCase):
    @patch("h3_prompt_optimizer.credentials.keyring.set_password")
    def test_save_uses_operating_system_credential_store(self, set_password):
        save_api_key("MiniMax H3 provider", "secret-key")
        set_password.assert_called_once_with(
            "AI邪修视频提示词优化器",
            "MiniMax H3 provider",
            "secret-key",
        )

    @patch("h3_prompt_optimizer.credentials.keyring.get_password", return_value="secret-key")
    def test_load_returns_saved_key(self, _get_password):
        self.assertEqual(load_api_key("Seedance provider"), "secret-key")

    @patch("h3_prompt_optimizer.credentials.keyring.delete_password")
    def test_delete_ignores_missing_credential(self, delete_password):
        from keyring.errors import PasswordDeleteError

        delete_password.side_effect = PasswordDeleteError("missing")
        delete_api_key("missing provider")

    @patch("h3_prompt_optimizer.credentials.keyring.set_password", side_effect=RuntimeError("backend failed"))
    def test_backend_failure_becomes_user_facing_error(self, _set_password):
        with self.assertRaisesRegex(CredentialError, "系统凭据库"):
            save_api_key("provider", "secret-key")

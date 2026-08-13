from __future__ import annotations

import keyring
from keyring.errors import KeyringError, PasswordDeleteError


SERVICE_NAME = "AI邪修视频提示词优化器"


class CredentialError(RuntimeError):
    pass


def load_api_key(provider: str) -> str:
    try:
        return keyring.get_password(SERVICE_NAME, provider) or ""
    except (KeyringError, RuntimeError) as exc:
        raise CredentialError(f"无法从系统凭据库读取 API Key：{exc}") from exc


def save_api_key(provider: str, api_key: str) -> None:
    try:
        keyring.set_password(SERVICE_NAME, provider, api_key)
    except (KeyringError, RuntimeError) as exc:
        raise CredentialError(f"无法写入系统凭据库：{exc}") from exc


def delete_api_key(provider: str) -> None:
    try:
        keyring.delete_password(SERVICE_NAME, provider)
    except PasswordDeleteError:
        return
    except (KeyringError, RuntimeError) as exc:
        raise CredentialError(f"无法从系统凭据库删除 API Key：{exc}") from exc

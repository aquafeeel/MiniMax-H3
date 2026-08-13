from __future__ import annotations

import json
import os
from pathlib import Path


def config_path() -> Path:
    if os.name == "nt":
        root = Path(os.environ.get("APPDATA", Path.home()))
    else:
        root = Path.home() / "Library" / "Application Support"
    return root / "MiniMaxH3PromptStudio" / "config.json"


def load_settings() -> dict[str, object]:
    path = config_path()
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_settings(provider: str, base_url: str, model: str, remember_api_key: bool = False) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "provider": provider,
                "base_url": base_url,
                "model": model,
                "remember_api_key": remember_api_key,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

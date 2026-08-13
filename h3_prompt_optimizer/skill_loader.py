from __future__ import annotations

from importlib.resources import files


def load_guide(name: str) -> str:
    filename = "ref-en.txt" if name == "ref" else "base-en.txt"
    return files("h3_prompt_optimizer.resources").joinpath(filename).read_text(encoding="utf-8")


def resource_path(filename: str):
    return files("h3_prompt_optimizer.resources").joinpath(filename)

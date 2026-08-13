from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

from .modes import media_kind


def data_url(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def media_label(kind: str, number: int, style: str = "h3") -> str:
    names = {
        "h3": {"image": "Picture", "video": "Video"},
        "seedance_en": {"image": "Image", "video": "Video"},
        "seedance_cn": {"image": "图片", "video": "视频"},
    }
    if style == "seedance_en":
        return f"@{names[style][kind]} {number}"
    if style == "seedance_cn":
        return f"@{names[style][kind]}{number}"
    return f"<{names['h3'][kind]} {number}>"


def anthropic_content_block(path: Path) -> dict | None:
    """Build a MiniMax-M3 Anthropic-compatible image/video block.

    The desktop application accepts image and video references only.
    """
    kind = media_kind(path)
    mime = mimetypes.guess_type(path.name)[0]
    if not mime:
        mime = "image/jpeg" if kind == "image" else "video/mp4"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return {
        "type": kind,
        "source": {"type": "base64", "media_type": mime, "data": data},
    }


def build_asset_manifest(paths: list[Path], notes: dict[str, str]) -> str:
    counters = {"image": 0, "video": 0}
    label_names = {"image": "Picture", "video": "Video"}
    lines = ["REFERENCE ASSET MANIFEST (the blocks after this text follow this exact order):"]
    for path in paths:
        kind = media_kind(path)
        counters[kind] += 1
        label = f"<{label_names[kind]} {counters[kind]}>"
        note = notes.get(str(path), "").strip() or "No extra user note. Infer only visible/audible facts supported by the asset."
        lines.append(f"- {label}: {path.name} ({kind}, attached as a multimodal block). User note: {note}")
    return "\n".join(lines)


def build_seedance_manifest(paths: list[Path], notes: dict[str, str], syntax: str) -> str:
    counters = {"image": 0, "video": 0}
    lines = ["CONNECTED MEDIA MANIFEST:"]
    for path in paths:
        kind = media_kind(path)
        counters[kind] += 1
        label = media_label(kind, counters[kind], syntax)
        note = notes.get(str(path), "").strip() or "No explicit role; infer conservatively from observable content."
        lines.append(f"- {label}: {path.name}; attached to the multimodal request; role: {note}")
    return "\n".join(lines)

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
        "h3": {"image": "Picture", "video": "Video", "audio": "Audio"},
        "seedance_en": {"image": "Image", "video": "Video", "audio": "Audio"},
        "seedance_cn": {"image": "图片", "video": "视频", "audio": "音频"},
    }
    if style == "seedance_en":
        return f"@{names[style][kind]} {number}"
    if style == "seedance_cn":
        return f"@{names[style][kind]}{number}"
    return f"<{names['h3'][kind]} {number}>"


def anthropic_content_block(path: Path) -> dict | None:
    """Build a MiniMax-M3 Anthropic-compatible image/video block.

    The official API currently documents image and video blocks, but not a
    standalone audio block. Audio is therefore represented in the text manifest.
    """
    kind = media_kind(path)
    if kind == "audio":
        return None
    mime = mimetypes.guess_type(path.name)[0]
    if not mime:
        mime = "image/jpeg" if kind == "image" else "video/mp4"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return {
        "type": kind,
        "source": {"type": "base64", "media_type": mime, "data": data},
    }


def build_asset_manifest(paths: list[Path], notes: dict[str, str]) -> str:
    counters = {"image": 0, "video": 0, "audio": 0}
    label_names = {"image": "Picture", "video": "Video", "audio": "Audio"}
    lines = ["REFERENCE ASSET MANIFEST (the blocks after this text follow this exact order):"]
    for path in paths:
        kind = media_kind(path)
        counters[kind] += 1
        label = f"<{label_names[kind]} {counters[kind]}>"
        note = notes.get(str(path), "").strip() or "No extra user note. Infer only visible/audible facts supported by the asset."
        support = "attached as a multimodal block" if kind != "audio" else "not directly attached; use only the user's note and filename"
        lines.append(f"- {label}: {path.name} ({kind}, {support}). User note: {note}")
    return "\n".join(lines)


def build_seedance_manifest(paths: list[Path], notes: dict[str, str], syntax: str) -> str:
    counters = {"image": 0, "video": 0, "audio": 0}
    lines = ["CONNECTED MEDIA MANIFEST:"]
    for path in paths:
        kind = media_kind(path)
        counters[kind] += 1
        label = media_label(kind, counters[kind], syntax)
        note = notes.get(str(path), "").strip() or "No explicit role; infer conservatively from observable content."
        support = "attached to the multimodal request" if kind != "audio" else "text role only; no audio analysis is claimed"
        lines.append(f"- {label}: {path.name}; {support}; role: {note}")
    return "\n".join(lines)

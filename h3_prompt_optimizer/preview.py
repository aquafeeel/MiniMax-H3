from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .modes import media_kind


THUMBNAIL_SIZE = (132, 82)
HOVER_PREVIEW_SIZE = (520, 360)


def _placeholder(path: Path, size: tuple[int, int], kind: str) -> Image.Image:
    image = Image.new("RGB", size, "#27332d")
    draw = ImageDraw.Draw(image)
    label = "VIDEO" if kind == "video" else "IMAGE"
    draw.rounded_rectangle((4, 4, size[0] - 5, size[1] - 5), radius=8, outline="#7b9185", width=2)
    draw.text((10, 10), label, fill="#e5eee9", font=ImageFont.load_default())
    suffix = path.suffix.lower() or "file"
    draw.text((10, size[1] - 22), suffix, fill="#bdcbc3", font=ImageFont.load_default())
    if kind == "video":
        center_x, center_y = size[0] // 2, size[1] // 2
        draw.polygon(
            ((center_x - 9, center_y - 14), (center_x - 9, center_y + 14), (center_x + 15, center_y)),
            fill="#ffffff",
        )
    return image


def _video_frame(path: Path) -> Image.Image:
    import imageio_ffmpeg

    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-loglevel",
        "error",
        "-ss",
        "0.1",
        "-i",
        str(path),
        "-frames:v",
        "1",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "-",
    ]
    run_options: dict[str, object] = {}
    if sys.platform == "win32":
        run_options["creationflags"] = subprocess.CREATE_NO_WINDOW
    completed = subprocess.run(command, capture_output=True, check=True, timeout=15, **run_options)
    return Image.open(io.BytesIO(completed.stdout)).convert("RGB")


def load_media_preview(path: Path, size: tuple[int, int] = THUMBNAIL_SIZE) -> Image.Image:
    """Create a contained image or video-first-frame preview with a safe fallback."""
    try:
        kind = media_kind(path)
    except ValueError:
        kind = "image"
    try:
        source = Image.open(path).convert("RGB") if kind == "image" else _video_frame(path)
        source.thumbnail(size, Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", size, "#17211c")
        canvas.paste(source, ((size[0] - source.width) // 2, (size[1] - source.height) // 2))
        if kind == "video":
            draw = ImageDraw.Draw(canvas, "RGBA")
            center_x, center_y = size[0] // 2, size[1] // 2
            draw.ellipse((center_x - 20, center_y - 20, center_x + 20, center_y + 20), fill=(0, 0, 0, 150))
            draw.polygon(
                ((center_x - 6, center_y - 11), (center_x - 6, center_y + 11), (center_x + 12, center_y)),
                fill=(255, 255, 255, 235),
            )
        return canvas
    except (OSError, subprocess.SubprocessError, TimeoutError, ValueError):
        return _placeholder(path, size, kind)


def open_media(path: Path) -> bool:
    """Open media with the default app; return False when Windows opening is cancelled."""
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError as exc:
        if sys.platform == "win32" and getattr(exc, "winerror", None) == 1223:
            return False
        raise
    return True

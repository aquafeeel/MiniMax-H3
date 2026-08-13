from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class Mode(str, Enum):
    T2VA = "T2VA"
    I2VA = "I2VA"
    FL2VA = "FL2VA"
    L2VA = "L2VA"
    REF2VA = "Ref2VA"


@dataclass(frozen=True)
class ModeSpec:
    title: str
    summary: str
    image_range: tuple[int, int]
    video_range: tuple[int, int] = (0, 0)
    audio_range: tuple[int, int] = (0, 0)
    guide: str = "base"


MODE_SPECS: dict[Mode, ModeSpec] = {
    Mode.T2VA: ModeSpec("文生视频", "仅用口语描述构建完整视听时间线", (0, 0)),
    Mode.I2VA: ModeSpec("首帧生视频", "上传首帧，画面从该帧连续发展", (1, 1)),
    Mode.FL2VA: ModeSpec("首尾帧生视频", "上传首帧和尾帧，补全连续变化路径", (2, 2)),
    Mode.L2VA: ModeSpec("尾帧生视频", "上传尾帧，推导合理开场并收束到该帧", (1, 1)),
    Mode.REF2VA: ModeSpec(
        "全参考生视频",
        "综合图像、视频和音频定义人物、场景、动作、镜头与声音",
        (0, 9),
        (0, 3),
        (0, 3),
        "ref",
    ),
}


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff"}
VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv"}
AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}


def media_kind(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return "image"
    if suffix in VIDEO_SUFFIXES:
        return "video"
    if suffix in AUDIO_SUFFIXES:
        return "audio"
    raise ValueError(f"不支持的素材格式：{path.name}")


def validate_inputs(mode: Mode, duration: float, files: list[Path]) -> list[str]:
    errors: list[str] = []
    if not 4 <= duration <= 15:
        errors.append("视频时长必须在 4–15 秒之间。")

    counts = {"image": 0, "video": 0, "audio": 0}
    for path in files:
        if not path.is_file():
            errors.append(f"素材不存在：{path}")
            continue
        try:
            counts[media_kind(path)] += 1
        except ValueError as exc:
            errors.append(str(exc))

    total_size = sum(path.stat().st_size for path in files if path.is_file())
    if total_size > 60 * 1024 * 1024:
        errors.append("素材总大小超过 60 MB 安全上限（官方请求体上限为 64 MB）。")
    for path in files:
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES and path.stat().st_size > 10 * 1024 * 1024:
            errors.append(f"图片 {path.name} 超过官方直传上限 10 MB。")

    spec = MODE_SPECS[mode]
    for kind, limits, label in (
        ("image", spec.image_range, "图片"),
        ("video", spec.video_range, "视频"),
        ("audio", spec.audio_range, "音频"),
    ):
        low, high = limits
        if not low <= counts[kind] <= high:
            errors.append(f"{spec.title}需要{low}–{high}个{label}，当前为{counts[kind]}个。")

    if mode is Mode.REF2VA:
        if not files:
            errors.append("全参考模式至少需要一个参考素材。")
        if len(files) > 12:
            errors.append("全参考模式所有素材合计最多 12 个。")
        if counts["audio"] and not (counts["image"] or counts["video"]):
            errors.append("音频不能作为全参考模式的唯一输入。")
        for path in files:
            if path.is_file() and media_kind(path) == "video" and path.stat().st_size > 50 * 1024 * 1024:
                errors.append(f"视频 {path.name} 超过直传上限 50 MB。")
    elif counts["video"] or counts["audio"]:
        errors.append(f"{spec.title}只接受规定数量的关键帧图片，不接受视频或音频参考。")
    return errors

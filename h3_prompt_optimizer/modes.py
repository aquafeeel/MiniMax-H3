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


MODE_LABELS = {
    Mode.T2VA: "文生视频",
    Mode.I2VA: "图生视频",
    Mode.FL2VA: "首尾帧生视频",
    Mode.L2VA: "尾帧生视频",
    Mode.REF2VA: "全参考生视频",
}


@dataclass(frozen=True)
class ModeSpec:
    title: str
    summary: str
    image_range: tuple[int, int]
    video_range: tuple[int, int] = (0, 0)
    guide: str = "base"


MODE_SPECS: dict[Mode, ModeSpec] = {
    Mode.T2VA: ModeSpec("文生视频", "仅用口语描述构建完整视听时间线", (0, 0)),
    Mode.I2VA: ModeSpec("图生视频", "上传一张起始图片，画面从该图连续发展", (1, 1)),
    Mode.FL2VA: ModeSpec("首尾帧生视频", "上传首帧和尾帧，补全连续变化路径", (2, 2)),
    Mode.L2VA: ModeSpec("尾帧生视频", "上传尾帧，推导合理开场并收束到该帧", (1, 1)),
    Mode.REF2VA: ModeSpec(
        "全参考生视频",
        "综合图像和视频定义人物、场景、动作与镜头",
        (0, 9),
        (0, 3),
        "ref",
    ),
}


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff"}
VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv"}


def media_kind(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return "image"
    if suffix in VIDEO_SUFFIXES:
        return "video"
    raise ValueError(f"不支持的素材格式：{path.name}")


def validate_inputs(mode: Mode, duration: float, files: list[Path]) -> list[str]:
    errors: list[str] = []
    if not 4 <= duration <= 15:
        errors.append("视频时长必须在 4–15 秒之间。")

    counts = {"image": 0, "video": 0}
    valid_kinds: dict[Path, str] = {}
    for path in files:
        if not path.is_file():
            errors.append(f"素材不存在：{path}")
            continue
        try:
            kind = media_kind(path)
            counts[kind] += 1
            valid_kinds[path] = kind
        except ValueError as exc:
            errors.append(str(exc))

    total_size = sum(path.stat().st_size for path in files if path.is_file())
    if total_size > 60 * 1024 * 1024:
        errors.append("素材总大小超过 60 MB 安全上限（官方请求体上限为 64 MB）。")
    for path in files:
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES and path.stat().st_size > 10 * 1024 * 1024:
            errors.append(f"图片 {path.name} 超过官方直传上限 10 MB。")

    spec = MODE_SPECS[mode]
    for kind, limits, label in (("image", spec.image_range, "图片"), ("video", spec.video_range, "视频")):
        low, high = limits
        if not low <= counts[kind] <= high:
            if mode is Mode.I2VA and kind == "image":
                errors.append(
                    f"MiniMax H3 图生视频只能使用 1 张起始图片，当前为 {counts[kind]} 张；"
                    "如有首尾两张图片，请选择“首尾帧生视频”，多图参考请选择“全参考生视频”。"
                )
            elif mode is Mode.FL2VA and kind == "image":
                errors.append(f"MiniMax H3 首尾帧生视频必须使用 2 张图片，当前为 {counts[kind]} 张。")
            elif mode is Mode.L2VA and kind == "image":
                errors.append(f"MiniMax H3 尾帧生视频必须使用 1 张结束图片，当前为 {counts[kind]} 张。")
            elif high == 0 and counts[kind]:
                errors.append(f"MiniMax H3 {spec.title}不接受{label}素材，当前为 {counts[kind]} 个。")
            else:
                errors.append(f"MiniMax H3 {spec.title}需要 {low}–{high} 个{label}，当前为 {counts[kind]} 个。")

    if mode is Mode.REF2VA:
        if not files:
            errors.append("全参考模式至少需要一个参考素材。")
        if len(files) > 12:
            errors.append("全参考模式所有素材合计最多 12 个。")
        for path in files:
            if valid_kinds.get(path) == "video" and path.stat().st_size > 50 * 1024 * 1024:
                errors.append(f"视频 {path.name} 超过直传上限 50 MB。")
    elif counts["video"]:
        errors.append(f"{spec.title}只接受规定数量的关键帧图片，不接受视频参考。")
    return errors

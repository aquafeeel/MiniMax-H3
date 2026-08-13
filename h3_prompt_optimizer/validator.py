from __future__ import annotations

import re

from .modes import Mode


BASE_FIELDS = ("integrated_multimodal_description:", "overall_soundscape:", "non_diegetic_music:")
REF_FIELDS = (
    "subject_definitions:",
    "summary:",
    "retention_analysis:",
    "detailed_description:",
    "overall_soundscape:",
    "non_diegetic_music:",
)


def validate_output(mode: Mode, text: str, duration: float) -> list[str]:
    warnings: list[str] = []
    fields = REF_FIELDS if mode is Mode.REF2VA else BASE_FIELDS
    positions = [text.find(field) for field in fields]
    missing = [field for field, position in zip(fields, positions) if position < 0]
    if missing:
        warnings.append("缺少字段：" + "、".join(missing))
    elif positions != sorted(positions):
        warnings.append("字段顺序不符合官方 Skill。")
    if "[Shot 1]" not in text:
        warnings.append("缺少 [Shot 1]。")
    if mode is Mode.I2VA and not text.startswith("For the target video, at 0.00 seconds"):
        warnings.append("首帧对齐指令不正确。")
    if mode is Mode.FL2VA and f"{duration:.2f}-second mark" not in text:
        warnings.append("首尾帧模式未正确写入尾帧时间。")
    if mode is Mode.L2VA and f"{duration:.2f}-second mark" not in text:
        warnings.append("尾帧模式未正确写入尾帧时间。")
    for minutes, seconds, millis in re.findall(r"At (\d{2}):(\d{2})\.(\d{3})", text):
        timestamp = int(minutes) * 60 + int(seconds) + int(millis) / 1000
        if timestamp >= duration:
            warnings.append(f"切镜时间 {minutes}:{seconds}.{millis} 不在 {duration:.2f} 秒时长内。")
    if text.count("<d>") != text.count("</d>"):
        warnings.append("对白 <d> 标签未闭合。")
    return warnings


def reorder_fields(mode: Mode, text: str) -> str:
    fields = REF_FIELDS if mode is Mode.REF2VA else BASE_FIELDS
    matches = {field: list(re.finditer(rf"(?m)^{re.escape(field)}\s*", text)) for field in fields}
    if any(len(items) != 1 for items in matches.values()):
        return text
    source_order = sorted(fields, key=lambda field: matches[field][0].start())
    if tuple(source_order) == fields:
        return text
    sections: dict[str, str] = {}
    for index, field in enumerate(source_order):
        match = matches[field][0]
        end = matches[source_order[index + 1]][0].start() if index + 1 < len(source_order) else len(text)
        sections[field] = text[match.end():end].strip()
    prefix = text[:matches[source_order[0]][0].start()].strip()
    ordered = "\n\n".join(f"{field} {sections[field]}" for field in fields)
    return f"{prefix}\n\n{ordered}".strip() if prefix else ordered

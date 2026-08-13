from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4


MAX_HISTORY_RECORDS = 1000


def history_path() -> Path:
    if os.name == "nt":
        root = Path(os.environ.get("APPDATA", Path.home()))
    else:
        root = Path.home() / "Library" / "Application Support"
    return root / "MiniMaxH3PromptStudio" / "history.json"


@dataclass(frozen=True)
class HistoryRecord:
    record_id: str
    created_at: str
    target: str
    mode: str
    description: str
    prompt: str
    duration: str
    aspect_ratio: str

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> HistoryRecord:
        required = ("record_id", "created_at", "target", "mode", "description", "prompt")
        if not all(isinstance(value.get(key), str) for key in required):
            raise ValueError("历史记录字段不完整。")
        return cls(
            record_id=str(value["record_id"]),
            created_at=str(value["created_at"]),
            target=str(value["target"]),
            mode=str(value["mode"]),
            description=str(value["description"]),
            prompt=str(value["prompt"]),
            duration=str(value.get("duration", "")),
            aspect_ratio=str(value.get("aspect_ratio", "")),
        )

    @property
    def display_time(self) -> str:
        try:
            return datetime.fromisoformat(self.created_at).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return self.created_at


class HistoryStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or history_path()
        self._records = self._load()

    def _load(self) -> list[HistoryRecord]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(raw, list):
            return []
        records: list[HistoryRecord] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            try:
                records.append(HistoryRecord.from_dict(item))
            except ValueError:
                continue
        return records

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps([asdict(record) for record in self._records], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)

    def add(
        self,
        target: str,
        mode: str,
        description: str,
        prompt: str,
        duration: str,
        aspect_ratio: str,
    ) -> HistoryRecord:
        record = HistoryRecord(
            record_id=uuid4().hex,
            created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
            target=target,
            mode=mode,
            description=description.strip(),
            prompt=prompt.strip(),
            duration=duration,
            aspect_ratio=aspect_ratio,
        )
        self._records.append(record)
        self._records = self._records[-MAX_HISTORY_RECORDS:]
        self._save()
        return record

    def search(self, keyword: str = "", target: str = "全部模型", newest_first: bool = True) -> list[HistoryRecord]:
        normalized = keyword.strip().casefold()
        records = self._records
        if target != "全部模型":
            records = [record for record in records if record.target == target]
        if normalized:
            records = [
                record
                for record in records
                if normalized
                in "\n".join((record.target, record.mode, record.description, record.prompt)).casefold()
            ]
        return sorted(records, key=lambda record: record.created_at, reverse=newest_first)

    def get(self, record_id: str) -> HistoryRecord | None:
        return next((record for record in self._records if record.record_id == record_id), None)

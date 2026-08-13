import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from h3_prompt_optimizer.history import HistoryStore


class HistoryStoreTests(TestCase):
    def test_add_persists_and_reloads_record(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            store = HistoryStore(path)
            record = store.add("MiniMax H3", "图生视频", "让人物挥手", "规范提示词", "6", "9:16")

            reloaded = HistoryStore(path).get(record.record_id)
            self.assertIsNotNone(reloaded)
            self.assertEqual(reloaded.prompt, "规范提示词")
            self.assertEqual(reloaded.target, "MiniMax H3")

    def test_search_matches_description_and_prompt_case_insensitively(self):
        with TemporaryDirectory() as directory:
            store = HistoryStore(Path(directory) / "history.json")
            store.add("MiniMax H3", "文生视频", "雨夜便利店", "Camera pulls back", "6", "16:9")
            store.add("Seedance 2.0", "图生视频", "白天公园", "人物慢慢走近", "8", "9:16")

            self.assertEqual(len(store.search("便利店")), 1)
            self.assertEqual(len(store.search("camera")), 1)

    def test_model_filter_and_date_sort_are_independent(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            path.write_text(
                json.dumps(
                    [
                        {
                            "record_id": "old",
                            "created_at": "2026-08-12T10:00:00+08:00",
                            "target": "MiniMax H3",
                            "mode": "文生视频",
                            "description": "旧记录",
                            "prompt": "old prompt",
                            "duration": "6",
                            "aspect_ratio": "16:9",
                        },
                        {
                            "record_id": "new",
                            "created_at": "2026-08-13T10:00:00+08:00",
                            "target": "Seedance 2.0",
                            "mode": "图生视频",
                            "description": "新记录",
                            "prompt": "new prompt",
                            "duration": "8",
                            "aspect_ratio": "9:16",
                        },
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            store = HistoryStore(path)

            self.assertEqual([record.record_id for record in store.search(newest_first=True)], ["new", "old"])
            self.assertEqual([record.record_id for record in store.search(newest_first=False)], ["old", "new"])
            self.assertEqual([record.record_id for record in store.search(target="MiniMax H3")], ["old"])

    def test_broken_history_file_is_treated_as_empty(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            path.write_text("not-json", encoding="utf-8")
            self.assertEqual(HistoryStore(path).search(), [])

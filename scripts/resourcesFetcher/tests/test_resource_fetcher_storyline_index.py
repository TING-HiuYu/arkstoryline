from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.resourcesFetcher.storyline_index import (
    build_storyline_index,
    parse_storyline_entries_from_story_navigation,
)


class StorylineNavigationParserTest(unittest.TestCase):
    def test_story_navigation_parser_maps_all_categories(self) -> None:
        payload = {
            "version": 1,
            "resVersion": "26-12-23-test",
            "chapters": [
                {
                    "id": "main_0",
                    "category": "main",
                    "name": "黑暗时代·上",
                    "code": "EP00",
                    "items": [
                        {
                            "code": "0-1",
                            "name": "坍塌",
                            "parts": [{"label": "行动前", "page": "0-1 坍塌/BEG"}],
                        }
                    ],
                },
                {
                    "id": "main-sp",
                    "category": "special",
                    "name": "主线",
                    "code": "",
                    "items": [
                        {
                            "code": "EP09",
                            "name": "序曲",
                            "parts": [{"label": "剧情", "page": "EP09/ENTRY"}],
                        }
                    ],
                },
                {
                    "id": "1stact",
                    "category": "sidestory",
                    "name": "骑兵与猎人",
                    "code": "GT",
                    "items": [
                        {
                            "code": "GT-1",
                            "name": "日正当中",
                            "parts": [{"label": "行动前", "page": "GT-1 日正当中/BEG"}],
                        }
                    ],
                },
                {
                    "id": "act4d0",
                    "category": "vignette",
                    "name": "战地秘闻",
                    "code": "SW",
                    "items": [
                        {
                            "code": "",
                            "name": "无名氏的战争",
                            "parts": [{"label": "剧情", "page": "SW-ST1 无名氏的战争/NBT"}],
                        }
                    ],
                },
                {
                    "id": "act12d6",
                    "category": "roguelike",
                    "name": "刻俄柏的灰蕈迷境",
                    "code": "",
                    "items": [
                        {
                            "code": "",
                            "name": "序章",
                            "parts": [{"label": "剧情", "page": "RO-BEG/NBT"}],
                        }
                    ],
                },
                {
                    "id": "act1sandbox",
                    "category": "sandbox",
                    "name": "沙中之火",
                    "code": "",
                    "items": [
                        {
                            "code": "",
                            "name": "沙中之火",
                            "parts": [{"label": "剧情", "page": "RA/ENTRY"}],
                        }
                    ],
                },
                {
                    "id": "act8d2",
                    "category": "april",
                    "name": "断罪者的挑战状",
                    "code": "",
                    "items": [
                        {
                            "code": "",
                            "name": "艺术之神",
                            "parts": [{"label": "剧情", "page": "APF-2020/NBT"}],
                        }
                    ],
                },
                {
                    "id": "act-sp",
                    "category": "special",
                    "name": "活动",
                    "code": "",
                    "items": [
                        {
                            "code": "",
                            "name": "卫戍协议",
                            "parts": [{"label": "剧情", "page": "AC01/ENTRY"}],
                        }
                    ],
                },
                {
                    "id": "act1lock-sp",
                    "category": "special",
                    "name": "荷谟伊智境",
                    "code": "",
                    "items": [
                        {
                            "code": "",
                            "name": "固定开头AVG",
                            "parts": [{"label": "剧情", "page": "CR-BEG/NBT"}],
                        }
                    ],
                },
            ],
        }

        entries = parse_storyline_entries_from_story_navigation(payload)
        by_page = {entry.page: entry for entry in entries}

        self.assertEqual(by_page["0-1_坍塌/BEG"].section, "mainline")
        self.assertEqual(by_page["0-1_坍塌/BEG"].chapter_title, "0-1 坍塌 行动前")
        self.assertEqual(by_page["0-1_坍塌/BEG"].page_title, "0-1 坍塌/BEG")
        self.assertEqual(by_page["EP09/ENTRY"].section, "mainline")
        self.assertEqual(by_page["GT-1_日正当中/BEG"].section, "sidestory")
        self.assertEqual(by_page["SW-ST1_无名氏的战争/NBT"].section, "sideStory")
        self.assertEqual(by_page["SW-ST1_无名氏的战争/NBT"].album_title, "战地秘闻")
        self.assertEqual(by_page["RO-BEG/NBT"].group_title, "集成战略")
        self.assertEqual(by_page["RA/ENTRY"].group_title, "生息演算")
        self.assertEqual(by_page["APF-2020/NBT"].group_title, "四月辑录")
        self.assertEqual(by_page["AC01/ENTRY"].group_title, "特殊")
        self.assertEqual(by_page["AC01/ENTRY"].album_title, "卫戍协议")
        self.assertEqual(by_page["CR-BEG/NBT"].group_title, "特殊")
        self.assertEqual(by_page["CR-BEG/NBT"].album_title, "荷谟伊智境")

    def test_story_navigation_parser_rejects_unsupported_version(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unsupported story navigation schema version"):
            parse_storyline_entries_from_story_navigation({"version": 2, "chapters": []})


class StorylineBuildTest(unittest.TestCase):
    def test_storyline_builder_writes_index_from_story_navigation_fixture(self) -> None:
        fixture_payload = {
            "version": 1,
            "resVersion": "26-12-23-test",
            "chapters": [
                {
                    "id": "main_0",
                    "category": "main",
                    "name": "黑暗时代·上",
                    "code": "EP00",
                    "items": [
                        {
                            "code": "0-1",
                            "name": "坍塌",
                            "parts": [{"label": "行动前", "page": "0-1 坍塌/BEG"}],
                        }
                    ],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fixture_path = root / "story_navigation.json"
            fixture_path.write_text(json.dumps(fixture_payload, ensure_ascii=False), encoding="utf-8")
            result = build_storyline_index(
                storyline_page="剧情一览",
                output_dir=root / "public" / "data",
                cache_dir=root / ".cache" / "resources",
                story_navigation_fixture=fixture_path,
                dry_run=True,
            )
            payload = json.loads(Path(result["storylineIndexPath"]).read_text(encoding="utf-8"))

        self.assertEqual(payload["source"]["method"], "story-navigation")
        self.assertEqual(payload["source"]["oldid"], "26-12-23-test")
        self.assertEqual(payload["sections"]["mainline"][0]["page"], "0-1_坍塌/BEG")
        self.assertEqual(payload["sections"]["sidestory"], [])
        self.assertEqual(payload["sections"]["sideStory"], [])
        self.assertEqual(payload["sections"]["cc"], [])
        self.assertEqual(payload["sections"]["other"], [])

    def test_storyline_builder_preserves_existing_index_when_empty(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            index_path = root / "public" / "data" / "storyline" / "index.json"
            index_path.parent.mkdir(parents=True, exist_ok=True)
            sentinel = '{"keep": true}\n'
            index_path.write_text(sentinel, encoding="utf-8")

            with self.assertRaisesRegex(RuntimeError, "Failed to discover storyline entries"):
                build_storyline_index(
                    storyline_page="剧情一览",
                    output_dir=root / "public" / "data",
                    cache_dir=root / ".cache" / "resources",
                    dry_run=True,
                )

            self.assertEqual(index_path.read_text(encoding="utf-8"), sentinel)


if __name__ == "__main__":
    unittest.main()

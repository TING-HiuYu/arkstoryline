from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urljoin

from .client import WikiClient

StorylineSection = Literal["mainline", "sidestory", "sideStory", "cc", "other"]
SECTION_ORDER: tuple[StorylineSection, ...] = ("mainline", "sidestory", "sideStory", "cc", "other")
DEFAULT_STORY_NAVIGATION_URL = "https://torappu.prts.wiki/assets/story_navigation/index.json"
STORY_NAVIGATION_OTHER_GROUP_TITLES: dict[str, str] = {
    "roguelike": "集成战略",
    "sandbox": "生息演算",
    "april": "四月辑录",
    "special": "特殊",
}


@dataclass(frozen=True, slots=True)
class StorylineEntry:
    section: StorylineSection
    page: str
    title: str
    source_url: str
    group_title: str | None = None
    album_title: str | None = None
    chapter_title: str | None = None
    page_title: str | None = None

    def as_json(self) -> dict[str, str]:
        payload = {"title": self.title, "page": self.page, "sourceUrl": self.source_url}
        if self.group_title:
            payload["groupTitle"] = self.group_title
        if self.album_title:
            payload["albumTitle"] = self.album_title
        if self.chapter_title:
            payload["chapterTitle"] = self.chapter_title
        if self.page_title:
            payload["pageTitle"] = self.page_title
        return payload


def build_storyline_index(
    *,
    storyline_page: str,
    output_dir: Path,
    cache_dir: Path,
    story_navigation_url: str = DEFAULT_STORY_NAVIGATION_URL,
    story_navigation_fixture: Path | None = None,
    dry_run: bool = False,
    client: WikiClient | None = None,
) -> dict[str, object]:
    wiki_client = client or WikiClient(cache_dir)
    attempts = ["story-navigation"]
    failures: list[dict[str, str]] = []
    entries: list[StorylineEntry] = []
    source_method = "none"
    source_oldid: str | None = None

    try:
        story_nav_payload = load_story_navigation_payload(
            story_navigation_fixture,
            wiki_client,
            story_navigation_url,
            dry_run=dry_run,
        )
        res_version = story_nav_payload.get("resVersion")
        if isinstance(res_version, str) and res_version.strip():
            source_oldid = res_version.strip()
        entries = parse_storyline_entries_from_story_navigation(
            story_nav_payload,
            base_url=wiki_client.base_url,
        )
        if entries:
            source_method = "story-navigation"
    except Exception as error:
        failures.append({"source": "story-navigation", "message": str(error)})

    index_payload = build_storyline_index_payload(entries, storyline_page, source_method, oldid=source_oldid)
    section_counts = {
        section: len(index_payload["sections"][section])  # type: ignore[index]
        for section in SECTION_ORDER
    }
    report: dict[str, object] = {
        "storylinePage": storyline_page,
        "sourceMethod": source_method,
        "attempts": attempts,
        "entries": sum(section_counts.values()),
        "sectionCounts": section_counts,
        "oldid": source_oldid,
        "failures": failures,
    }
    diagnostics_path = cache_dir / "diagnostics" / "storyline-index-report.json"
    diagnostics_path.parent.mkdir(parents=True, exist_ok=True)
    diagnostics_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    if not entries:
        raise RuntimeError(
            f"Failed to discover storyline entries for {storyline_page}; "
            f"attempts={attempts}, failures={failures}, diagnostics={diagnostics_path}"
        )

    storyline_index_path = output_dir / "storyline" / "index.json"
    storyline_index_path.parent.mkdir(parents=True, exist_ok=True)
    storyline_index_path.write_text(json.dumps(index_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return {"storylineIndexPath": str(storyline_index_path), "diagnosticsPath": str(diagnostics_path), "report": report}


def build_storyline_index_payload(
    entries: list[StorylineEntry],
    storyline_page: str,
    source_method: str,
    *,
    oldid: str | None = None,
) -> dict[str, object]:
    grouped: dict[StorylineSection, list[StorylineEntry]] = {section: [] for section in SECTION_ORDER}
    for entry in dedupe_and_sort_entries(entries):
        grouped[entry.section].append(entry)

    source: dict[str, str] = {"page": storyline_page, "method": source_method}
    if oldid:
        source["oldid"] = oldid

    return {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "sections": {section: [item.as_json() for item in grouped[section]] for section in SECTION_ORDER},
    }


def dedupe_and_sort_entries(entries: list[StorylineEntry]) -> list[StorylineEntry]:
    unique: dict[tuple[StorylineSection, str], StorylineEntry] = {}
    for entry in entries:
        key = (entry.section, entry.page)
        existing = unique.get(key)
        if existing is None or storyline_entry_metadata_rank(entry) > storyline_entry_metadata_rank(existing):
            unique[key] = entry

    return sorted(
        unique.values(),
        key=lambda item: (SECTION_ORDER.index(item.section), normalize_text(item.title).lower(), normalize_text(item.page).lower()),
    )


def storyline_entry_metadata_rank(entry: StorylineEntry) -> int:
    values = [entry.group_title, entry.album_title, entry.chapter_title, entry.page_title]
    return sum(1 for value in values if value)


def parse_storyline_entries_from_story_navigation(
    payload: dict[str, object],
    *,
    base_url: str = "https://prts.wiki/",
) -> list[StorylineEntry]:
    version = payload.get("version")
    if version != 1:
        raise ValueError(f"Unsupported story navigation schema version: {version!r}")

    chapters = payload.get("chapters")
    if not isinstance(chapters, list):
        raise ValueError("Story navigation payload missing chapters list")

    entries: list[StorylineEntry] = []
    for chapter in chapters:
        if not isinstance(chapter, dict):
            continue

        chapter_id = normalize_text(str(chapter.get("id") or ""))
        category = normalize_text(str(chapter.get("category") or "")).lower()
        chapter_name = normalize_text(str(chapter.get("name") or "")) or None
        items = chapter.get("items")
        if not isinstance(items, list):
            continue

        section, group_title, base_album_title = classify_story_navigation_chapter(
            category=category,
            chapter_id=chapter_id,
            chapter_name=chapter_name,
        )
        if section is None:
            continue

        for item in items:
            if not isinstance(item, dict):
                continue

            item_code = normalize_text(str(item.get("code") or ""))
            item_name = normalize_text(str(item.get("name") or ""))
            parts = item.get("parts")
            if not isinstance(parts, list):
                continue

            album_title = base_album_title
            if section == "other" and category == "special" and (chapter_id == "act-sp" or chapter_name == "活动"):
                album_title = item_name or base_album_title

            for part in parts:
                if not isinstance(part, dict):
                    continue

                raw_page = normalize_text(str(part.get("page") or ""))
                if not raw_page:
                    continue

                page = raw_page.replace(" ", "_")
                part_label = normalize_text(str(part.get("label") or ""))
                chapter_title = format_story_navigation_chapter_title(
                    code=item_code,
                    name=item_name,
                    label=part_label,
                )
                entries.append(
                    StorylineEntry(
                        section=section,
                        page=page,
                        title=raw_page,
                        source_url=build_story_page_url(page, base_url=base_url),
                        group_title=group_title,
                        album_title=album_title,
                        chapter_title=chapter_title,
                        page_title=raw_page,
                    )
                )

    return dedupe_and_sort_entries(entries)


def classify_story_navigation_chapter(
    *,
    category: str,
    chapter_id: str,
    chapter_name: str | None,
) -> tuple[StorylineSection | None, str | None, str | None]:
    if category == "main":
        return "mainline", None, None
    if category == "sidestory":
        return "sidestory", None, None
    if category == "vignette":
        return "sideStory", None, chapter_name
    if category == "special":
        if chapter_id == "main-sp" or chapter_name == "主线":
            return "mainline", None, None
        return "other", STORY_NAVIGATION_OTHER_GROUP_TITLES["special"], chapter_name
    group_title = STORY_NAVIGATION_OTHER_GROUP_TITLES.get(category)
    if group_title is not None:
        return "other", group_title, chapter_name
    return None, None, None


def format_story_navigation_chapter_title(*, code: str, name: str, label: str) -> str | None:
    show_label = bool(label and label != "剧情")
    tokens = [token for token in (code, name, label if show_label else "") if token]
    return " ".join(tokens) if tokens else None


def load_story_navigation_payload(
    fixture: Path | None,
    client: WikiClient,
    url: str,
    *,
    dry_run: bool,
) -> dict[str, object]:
    if fixture is not None:
        payload = json.loads(fixture.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Story navigation fixture payload must be an object")
        return payload
    if dry_run:
        raise RuntimeError("No story navigation fixture provided in dry-run mode")
    return client.fetch_story_navigation(url)


def build_story_page_url(page: str, *, base_url: str) -> str:
    return urljoin(base_url, "w/" + quote(page, safe="/"))


def normalize_text(value: str) -> str:
    return " ".join(unescape(value).replace("\u00a0", " ").split())

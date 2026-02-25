#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path
from typing import Any
from datetime import datetime, timezone


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def week_id_from_num(n: int) -> str:
    return f"week-{n:02d}"


def classify_inline(section: str, text: str, href: str) -> dict:
    s = (section or "other").lower().strip()
    t = (text or "").strip()
    u = (href or "").strip()

    asset_type = "other"
    ingest_method = "url"
    requires_login = False
    download_url = ""

    if s == "slides" or t.lower() == "slides" or "slides" in t.lower():
        asset_type = "slides"
    elif s == "reading":
        asset_type = "reading"
    elif s == "assignment":
        asset_type = "assignment"

    if re.search(r"(youtube\.com/watch|youtu\.be/)", u, re.I):
        asset_type = "video"
        ingest_method = "youtube"
    elif "github.com/" in u.lower():
        asset_type = "repo"
    elif "docs.google.com/presentation" in u.lower():
        asset_type = "slides"
        m = re.search(r"docs\.google\.com/presentation/d/([^/]+)/", u)
        if m:
            download_url = f"https://docs.google.com/presentation/d/{m.group(1)}/export/pdf"
    elif "drive.google.com/file" in u.lower() or "figma.com/slides" in u.lower():
        requires_login = True

    return {
        "section": s,
        "type": asset_type,
        "url": u,
        "text": t,
        "provenance": "course-page",
        "ingest_method": ingest_method,
        "requires_login": requires_login,
        "download_url": download_url,
        "ingest_status": "pending",
        "ingest_attempts": 0,
    }


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


ASSET_CLASSIFICATION_KEYS = {
    "section",
    "type",
    "url",
    "text",
    "provenance",
    "ingest_method",
    "requires_login",
    "download_url",
}


def merge_asset(old: dict | None, new: dict) -> tuple[dict, bool]:
    """
    Merge a freshly classified asset (new) with a prior runtime asset (old).

    Goals:
    - Reclassify based on latest extraction (update section/type/text/etc)
    - Preserve ingest evidence (source_id/status/local_path/etc) when URL is unchanged
    - Mark 'changed' if classification changes in a way that may require re-ingest/regeneration
    """
    if not old:
        return new, True

    merged = dict(old)
    for k in ASSET_CLASSIFICATION_KEYS:
        if k in new:
            merged[k] = new[k]

    # Ensure required ingest keys exist (even if old was from earlier versions).
    merged.setdefault("ingest_status", new.get("ingest_status", "pending"))
    merged.setdefault("ingest_attempts", int(old.get("ingest_attempts") or 0))

    changed = False
    for k in ("section", "type", "ingest_method", "requires_login", "download_url"):
        if (old.get(k) or "") != (merged.get(k) or ""):
            changed = True

    # If URL is unchanged and already ready, do not force re-ingest on label-only changes.
    if merged.get("ingest_status") == "ready":
        return merged, False

    return merged, changed


def main() -> int:
    if len(sys.argv) != 4:
        print(
            "Usage: merge-weeks.py <weeks-extracted.json> <runtime-weeks.json> <weeks-diff.json>",
            file=sys.stderr,
        )
        return 2

    extracted_path = Path(sys.argv[1])
    runtime_path = Path(sys.argv[2])
    diff_path = Path(sys.argv[3])

    extracted = load_json(extracted_path)
    runtime = load_json(runtime_path)

    r_weeks = runtime.get("weeks", [])
    r_by_id = {w.get("week_id"): w for w in r_weeks if isinstance(w, dict) and w.get("week_id")}

    diff = {"course_id": runtime.get("course_id", "themodernsoftware"), "weeks": {}}

    for w in extracted:
        if not isinstance(w, dict):
            continue
        n = w.get("week_num")
        if not isinstance(n, int):
            continue
        week_id = week_id_from_num(n)
        title = (w.get("title") or "").strip() or week_id
        topics = w.get("topics") if isinstance(w.get("topics"), list) else []
        items = w.get("items") if isinstance(w.get("items"), list) else []

        existing = r_by_id.get(week_id)
        if not existing:
            existing = {
                "week_id": week_id,
                "title": title,
                "topics": topics,
                "source_urls": [],
                "assets": [],
                "status": "discovered",
            }
            r_weeks.append(existing)

        old_assets = [a for a in (existing.get("assets") or []) if isinstance(a, dict)]
        old_by_url = {a.get("url"): a for a in old_assets if a.get("url")}

        preserved_non_course = [
            a for a in old_assets if (a.get("provenance") in ("manual", "external-search"))
        ]

        new_assets_course = []
        new_course_urls = set()
        for it in items:
            if not isinstance(it, dict):
                continue
            href = (it.get("href") or "").strip()
            if not href:
                continue
            sec = it.get("section") or "other"
            text = it.get("text") or ""
            new_course_urls.add(href)
            asset_new = classify_inline(sec, text, href)
            merged, changed = merge_asset(old_by_url.get(href), asset_new)
            if changed:
                diff["weeks"].setdefault(week_id, {}).setdefault("changed", []).append(href)
            new_assets_course.append(merged)

        old_course_urls = {
            a.get("url")
            for a in old_assets
            if a.get("url") and (a.get("provenance") in (None, "", "course-page"))
        }
        old_course_urls.discard(None)

        added = sorted(new_course_urls - old_course_urls)
        removed = sorted(old_course_urls - new_course_urls)

        if added:
            diff["weeks"].setdefault(week_id, {})["added"] = added
        if removed:
            diff["weeks"].setdefault(week_id, {})["removed"] = removed

        week_touched = bool(diff["weeks"].get(week_id))
        if week_touched:
            existing["status"] = "discovered"
            existing["last_attempt_at"] = now_iso()

        existing["title"] = title
        existing["topics"] = topics
        existing["assets"] = new_assets_course + preserved_non_course
        existing["source_urls"] = sorted({a.get("url") for a in existing["assets"] if a.get("url")})

    runtime["weeks"] = sorted(r_weeks, key=lambda x: x.get("week_id", ""))
    runtime_path.write_text(json.dumps(runtime, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    diff_path.write_text(json.dumps(diff, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

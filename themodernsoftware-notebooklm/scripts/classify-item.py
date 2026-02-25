#!/usr/bin/env python3
import json
import re
import sys


def classify(section: str, text: str, href: str) -> dict:
    s = (section or "other").lower().strip()
    t = (text or "").strip()
    u = (href or "").strip()

    asset_type = "other"
    ingest_method = "url"
    requires_login = False
    download_url = ""

    if s == "slides":
        asset_type = "slides"
    elif s == "reading":
        asset_type = "reading"
    elif s == "assignment":
        asset_type = "assignment"

    if re.search(r"(youtube\.com/watch|youtu\.be/)", u, re.I):
        asset_type = "video"
        ingest_method = "youtube"
    elif "github.com" in u.lower():
        asset_type = "repo"
    elif re.search(r"\.pdf(\?|$)", u, re.I):
        if asset_type in ("reading", "other"):
            asset_type = "paper"
    elif "docs.google.com/presentation" in u.lower():
        asset_type = "slides"
        m = re.search(r"docs\.google\.com/presentation/d/([^/]+)/", u)
        if m:
            download_url = f"https://docs.google.com/presentation/d/{m.group(1)}/export/pdf"
    elif "drive.google.com/file" in u.lower():
        requires_login = True
        m = re.search(r"drive\.google\.com/file/d/([^/]+)/", u)
        if m:
            download_url = f"https://drive.google.com/uc?export=download&id={m.group(1)}"
    elif "figma.com/slides" in u.lower():
        requires_login = True

    return {
        "section": s,
        "type": asset_type,
        "url": u,
        "text": t,
        "ingest_method": ingest_method,
        "requires_login": requires_login,
        "download_url": download_url,
        "provenance": "course-page",
    }


def main() -> int:
    if len(sys.argv) != 4:
        print("Usage: classify-item.py <section> <text> <href>", file=sys.stderr)
        return 2
    section, text, href = sys.argv[1:]
    print(json.dumps(classify(section, text, href), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

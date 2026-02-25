#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "Usage: $0 <base-url> <output-json>" >&2
  exit 1
fi

BASE_URL="$1"
OUT="$2"

if ! command -v jq >/dev/null 2>&1; then
  echo "ERROR: jq is required" >&2
  exit 1
fi

agent-browser open "$BASE_URL"
agent-browser wait --load networkidle

# Prefer the Syllabus tab if present (contains week breakdown).
agent-browser find text Syllabus click >/dev/null 2>&1 || true
agent-browser wait 1000

agent-browser eval --json '
(() => {
  const weekItems = Array.from(document.querySelectorAll(".week-item"));

  function findSection(weekContent, a) {
    const t = ((a.textContent || "")).trim().toLowerCase();
    if (t === "slides" || t.includes("slides")) return "slides";

    let node = a;
    while (node && node !== weekContent) {
      if (node.tagName === "UL" || node.tagName === "OL") {
        const prev = node.previousElementSibling;
        if (prev && prev.innerText) {
          const pt = prev.innerText.trim().toLowerCase();
          if (pt.includes("reading")) return "reading";
          if (pt.includes("assignment")) return "assignment";
        }
      }
      node = node.parentElement;
    }
    return "other";
  }

  const weeks = weekItems.map((w) => {
    const h = (w.querySelector("h3") || {}).textContent || "";
    const m = h.match(/Week\s+(\d+)\s*:\s*(.*)/i) || [];
    const weekNum = m[1] ? parseInt(m[1], 10) : null;
    const title = (m[2] || h).trim();
    const weekContent = w.querySelector(".week-content") || w;

    const topics = Array.from(weekContent.querySelectorAll("ul li"))
      .map((li) => (li.textContent || "").trim())
      .filter(Boolean);

    const items = Array.from(weekContent.querySelectorAll("a"))
      .map((a) => ({
        section: findSection(weekContent, a),
        text: ((a.textContent || "")).trim(),
        href: a.href,
      }))
      .filter((x) => x.href);

    return { week_num: weekNum, title, topics, items };
  }).filter((x) => x.week_num !== null);

  return weeks;
})()
' | jq 'if type=="array" then . elif (.data? and .data.result?) then .data.result else . end' > "$OUT"

echo "Wrote: $OUT"

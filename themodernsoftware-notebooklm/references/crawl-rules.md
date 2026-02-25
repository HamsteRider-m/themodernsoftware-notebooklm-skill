# Crawl Rules

## Scope

Target domain: `https://themodernsoftware.dev/`

Only keep links likely related to weekly course content and supporting learning materials.

## Discovery strategy

1. Start from homepage and course navigation pages.
2. Collect candidate URLs from anchors and visible page text.
3. Normalize URLs:
   - Keep `https` absolute links.
   - Remove fragment-only duplicates.
   - Deduplicate by normalized URL string.

## Week identification

Classify page/link into a week candidate when any of these match:
- URL path includes `week`, `wk`, or a numeric week segment.
- Page heading includes `Week <N>`.
- Neighboring nav text indicates week progression.

Generate `week_id` as `week-XX` with zero padding.

## Asset classification

Classify assets by URL/text hints:
- `syllabus`: contains `syllabus`, `outline`, `schedule`
- `ppt`: contains `.ppt`, `.pptx`, `slides`, `deck`
- `reference`: all other supporting external links

If classification is ambiguous:
- Prefer `ppt` when slide/deck hints exist.
- Prefer `syllabus` for course-structure pages.
- Otherwise assign `reference`.

## Required minimum for processing

A week is eligible for NotebookLM ingest when:
- at least one `syllabus` or one `ppt` exists.

If neither exists, keep week in `discovered` with `error` note.

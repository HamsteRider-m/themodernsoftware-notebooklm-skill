# Principles

## Curriculum-Native, Week-Scoped, Evidence-Gated, Incremental Enrichment

**Curriculum-Native:** Treat the course website as the authoritative index. Extract sources from each week's *Slides / Reading / Assignment* sections first. Only use external search (GitHub/YouTube) as optional enrichment when the course is missing items or links are blocked.

**Week-Scoped:** Create one NotebookLM notebook per week. Never ingest all weeks into a single notebook by default. This prevents cross-week context pollution and makes failures localized.

**Evidence-Gated:** "Success" requires verifiable evidence:
- URL/file ingestion must produce a `source_id`.
- The source must appear in `notebooklm source list --json` for that week's notebook.
- The source must reach `status=ready` within a timeout, otherwise it is `failed` (or `blocked`).
- Any downloaded file used for fallback upload must be verified as a real document (not an HTML/login page).

**Incremental Enrichment:** Use week-level diffs. Only re-download, re-ingest, and re-generate weeks that changed (new/removed/modified sources), and keep completed weeks untouched unless explicitly requested.

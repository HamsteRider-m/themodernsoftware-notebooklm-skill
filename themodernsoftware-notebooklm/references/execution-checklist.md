# Execution Checklist

1. Run workspace init script.
2. Confirm `agent-browser` and `notebooklm` availability.
3. Confirm NotebookLM auth (`notebooklm status --json`).
4. Crawl and classify weekly assets.
5. Persist discovery state into `weeks.json`.
6. Ingest week assets into NotebookLM.
7. Generate lesson plan and lecture notes.
8. Generate and download video overview.
9. Validate state file with `scripts/verify-week-state.sh`.
10. Confirm completed weeks satisfy full quality gate.

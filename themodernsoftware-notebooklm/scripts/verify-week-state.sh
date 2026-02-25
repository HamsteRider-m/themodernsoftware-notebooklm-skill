#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <weeks.json>" >&2
  exit 1
fi

WEEKS_FILE="$1"

if ! command -v jq >/dev/null 2>&1; then
  echo "ERROR: jq is required" >&2
  exit 1
fi

jq -e '
  .course_id | type == "string"
' "${WEEKS_FILE}" >/dev/null

jq -e '
  .weeks | type == "array"
' "${WEEKS_FILE}" >/dev/null

jq -e '
  all(.weeks[]?; has("week_id") and has("title") and has("source_urls") and has("assets") and has("status"))
' "${WEEKS_FILE}" >/dev/null

jq -e '
  all(.weeks[]?; (.status | IN("discovered", "ingested", "drafted", "video_pending", "completed", "failed")))
' "${WEEKS_FILE}" >/dev/null

echo "State validation passed: ${WEEKS_FILE}"

#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "Usage: $0 <weeks.json> [week-notebooks.json]" >&2
  exit 1
fi

WEEKS_FILE="$1"
WEEK_NOTEBOOKS_FILE="${2:-}"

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
  all(.weeks[]?; has("week_id") and has("title") and has("assets") and has("status"))
' "${WEEKS_FILE}" >/dev/null

jq -e '
  all(.weeks[]?; (.status | IN("discovered", "ingested", "drafted", "video_pending", "completed", "failed")))
' "${WEEKS_FILE}" >/dev/null

ASSET_ENUM_SECTIONS='["slides","reading","assignment","other"]'
ASSET_ENUM_TYPES='["syllabus","slides","reading","assignment","repo","video","paper","blog","tool","other"]'
ASSET_ENUM_INGEST_METHODS='["url","file","youtube"]'
ASSET_ENUM_INGEST_STATUS='["pending","ready","failed","blocked"]'

jq -e \
  --argjson sections "${ASSET_ENUM_SECTIONS}" \
  --argjson types "${ASSET_ENUM_TYPES}" \
  --argjson methods "${ASSET_ENUM_INGEST_METHODS}" \
  --argjson statuses "${ASSET_ENUM_INGEST_STATUS}" \
  '
  all(.weeks[]?; (.assets | type=="array")) and
  all(.weeks[]?.assets[]?; (has("type") and has("url"))) and
  all(.weeks[]?.assets[]?; (.type | type=="string")) and
  all(.weeks[]?.assets[]?; (.url | type=="string")) and
  all(.weeks[]?.assets[]?; (if has("section") then (.section | IN($sections[])) else true end)) and
  all(.weeks[]?.assets[]?; (if has("type") then (.type | IN($types[])) else true end)) and
  all(.weeks[]?.assets[]?; (if has("ingest_method") then (.ingest_method | IN($methods[])) else true end)) and
  all(.weeks[]?.assets[]?; (if has("ingest_status") then (.ingest_status | IN($statuses[])) else true end)) and
  all(.weeks[]?.assets[]?; (if has("ingest_attempts") then (.ingest_attempts | type=="number" and .ingest_attempts>=0) else true end)) and
  all(.weeks[]?.assets[]?; (if has("requires_login") then (.requires_login | type=="boolean") else true end)) and
  all(.weeks[]?.assets[]?; (if (.ingest_status?=="ready") then (has("source_id") and (.source_id|type=="string") and (.source_id|length>0)) else true end)) and
  all(.weeks[]?.assets[]?; (if (.ingest_status?=="blocked") then (has("blocked_reason") and (.blocked_reason|type=="string") and (.blocked_reason|length>0)) else true end)) and
  all(.weeks[]?.assets[]?; (if has("local_path") then (has("verified") and (.verified|type=="boolean")) else true end))
  ' "${WEEKS_FILE}" >/dev/null

if [[ -n "${WEEK_NOTEBOOKS_FILE}" ]]; then
  jq -e '.course_id | type=="string"' "${WEEK_NOTEBOOKS_FILE}" >/dev/null
  jq -e '.weeks | type=="object"' "${WEEK_NOTEBOOKS_FILE}" >/dev/null
  jq -e '
    .weeks | to_entries | all(.[]; (.key|type=="string") and (.value|type=="string") and (.value|length>0))
  ' "${WEEK_NOTEBOOKS_FILE}" >/dev/null
fi

echo "State validation passed: ${WEEKS_FILE}"

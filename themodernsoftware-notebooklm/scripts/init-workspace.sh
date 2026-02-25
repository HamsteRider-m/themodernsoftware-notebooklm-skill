#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <runtime-dir>" >&2
  exit 1
fi

RUNTIME_DIR="$1"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
TEMPLATE_DIR="${SKILL_DIR}/templates"

mkdir -p "${RUNTIME_DIR}"
mkdir -p "${RUNTIME_DIR}/prompts"

cp "${TEMPLATE_DIR}/course.yaml" "${RUNTIME_DIR}/course.yaml"
cp "${TEMPLATE_DIR}/weeks.json" "${RUNTIME_DIR}/weeks.json"
cp "${TEMPLATE_DIR}/weeks.schema.json" "${RUNTIME_DIR}/weeks.schema.json"
cp "${TEMPLATE_DIR}/week-notebooks.json" "${RUNTIME_DIR}/week-notebooks.json"
cp "${TEMPLATE_DIR}/prompts/"*.prompt.md "${RUNTIME_DIR}/prompts/"

cat <<MSG
Initialized runtime workspace:
  ${RUNTIME_DIR}/course.yaml
  ${RUNTIME_DIR}/weeks.json
  ${RUNTIME_DIR}/weeks.schema.json
  ${RUNTIME_DIR}/week-notebooks.json
  ${RUNTIME_DIR}/prompts/*.prompt.md
MSG

#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="${ROOT_DIR}/themodernsoftware-notebooklm"
INSTALL_SKILL="0"
SKILL_SOURCE="${ROOT_DIR}"

usage() {
  cat <<USAGE
Usage: ./install.sh [options]

Options:
  --install-skill           Run 'npx skills add' for this skill source
  --skill-source <source>   Source passed to 'npx skills add' (default: repo root)
  -h, --help                Show this help
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --install-skill)
      INSTALL_SKILL="1"
      shift
      ;;
    --skill-source)
      SKILL_SOURCE="${2:-}"
      if [[ -z "${SKILL_SOURCE}" ]]; then
        echo "ERROR: --skill-source requires a value" >&2
        exit 1
      fi
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: Unknown option: $1" >&2
      usage
      exit 1
      ;;
  esac
 done

require_cmd() {
  local cmd="$1"
  local hint="$2"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: Missing command '$cmd'. ${hint}" >&2
    return 1
  fi
}

ok() { printf '[OK] %s\n' "$1"; }
warn() { printf '[WARN] %s\n' "$1"; }

require_cmd bash "Install bash and retry."
require_cmd curl "Install curl and retry."
require_cmd jq "Install jq and retry."
require_cmd python3 "Install Python 3 and retry."
require_cmd node "Install Node.js 18+ and retry."
require_cmd npx "Install npm/npx and retry."

if command -v notebooklm >/dev/null 2>&1; then
  ok "notebooklm command detected"
else
  warn "notebooklm not found. Recommended: pip install --user notebooklm-py && notebooklm skill install"
fi

if command -v agent-browser >/dev/null 2>&1; then
  ok "agent-browser command detected"
else
  warn "agent-browser command not found; checking npx package availability"
  if timeout 20s npx --yes agent-browser --help >/dev/null 2>&1; then
    ok "agent-browser is available via npx"
  else
    warn "agent-browser is not available via npx in current environment"
    warn "Recommended: npm install -g agent-browser"
  fi
fi

if command -v notebooklm >/dev/null 2>&1; then
  if timeout 20s notebooklm status --json >/dev/null 2>&1; then
    ok "NotebookLM auth/context check passed"
  else
    warn "NotebookLM is installed but status check failed. Run: notebooklm login"
  fi
fi

if [[ ! -f "${SKILL_DIR}/SKILL.md" ]]; then
  echo "ERROR: Skill folder not found at ${SKILL_DIR}" >&2
  exit 1
fi

ok "Skill folder detected: ${SKILL_DIR}"

if [[ "${INSTALL_SKILL}" == "1" ]]; then
  echo "Installing skill with npx..."
  timeout 60s npx --yes skills add "${SKILL_SOURCE}"
  ok "skills add completed"
else
  cat <<NEXT

Next steps:
1) Install skill (optional automated step):
   ./install.sh --install-skill --skill-source <github-repo-or-local-path>

2) Manual install command:
   npx skills add <github-repo-or-local-path>

3) Validate runtime tools:
   agent-browser --help
   notebooklm status --json
NEXT
fi

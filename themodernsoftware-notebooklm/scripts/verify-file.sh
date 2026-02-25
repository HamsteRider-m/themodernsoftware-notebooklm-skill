#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <path>" >&2
  exit 1
fi

P="$1"
if [[ ! -f "$P" ]]; then
  echo "ERROR: file not found: $P" >&2
  exit 2
fi

SIZE="$(wc -c <"$P" | tr -d ' ')"
MIME="$(file -b --mime-type "$P" || true)"

is_pdf() { head -c 5 "$P" | rg -q '^%PDF-'; }
is_zip() { head -c 4 "$P" | rg -q '^PK\x03\x04'; }

blocked_reason=""
verified="false"

# Hard reject tiny non-text files (often HTML error pages saved with .pdf extension)
if [[ "$SIZE" -lt 10240 ]]; then
  if [[ "$MIME" != "text/plain" && "$MIME" != "text/markdown" && "$MIME" != "text/html" ]]; then
    blocked_reason="too_small_unexpected"
  fi
fi

if [[ -z "$blocked_reason" ]]; then
  case "$MIME" in
    application/pdf)
      if is_pdf; then
        verified="true"
      else
        blocked_reason="pdf_magic_mismatch"
      fi
      ;;
    application/zip)
      if is_zip; then
        verified="true"
      else
        blocked_reason="zip_magic_mismatch"
      fi
      ;;
    text/html)
      blocked_reason="html_login_or_error_page"
      ;;
    text/plain|text/markdown)
      verified="true"
      ;;
    *)
      if is_pdf; then
        verified="true"
      elif is_zip; then
        verified="true"
      else
        blocked_reason="unknown_or_unverified_type"
      fi
      ;;
  esac
fi

jq -n \
  --arg path "$P" \
  --arg mime "$MIME" \
  --argjson size "$SIZE" \
  --arg verified "$verified" \
  --arg blocked_reason "$blocked_reason" \
  '{path:$path, mime:$mime, size:$size, verified:($verified=="true"), blocked_reason: (if $blocked_reason=="" then null else $blocked_reason end)}'

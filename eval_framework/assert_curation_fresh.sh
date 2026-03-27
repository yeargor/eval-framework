#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ARTIFACTS_DIR="${SCRIPT_DIR}/artifacts"
MANIFEST_JSON="${SCRIPT_DIR}/relevant/manifest.json"

if [[ ! -f "${MANIFEST_JSON}" ]]; then
  echo "Curation manifest is missing: ${MANIFEST_JSON}" >&2
  echo "Run: eval_framework/curate_relevant.sh" >&2
  exit 1
fi

latest_evidence="$(ls -1t "${ARTIFACTS_DIR}"/*.applied_patch_evidence.json 2>/dev/null | head -n 1 || true)"
if [[ -z "${latest_evidence}" ]]; then
  echo "No applied_patch_evidence artifacts found; freshness check skipped." >&2
  exit 0
fi

manifest_mtime="$(stat -c %Y "${MANIFEST_JSON}")"
evidence_mtime="$(stat -c %Y "${latest_evidence}")"

if (( manifest_mtime < evidence_mtime )); then
  echo "Curation is stale relative to latest evidence: ${latest_evidence}" >&2
  echo "Run: eval_framework/curate_relevant.sh [--cleanup]" >&2
  exit 1
fi

echo "Curation is fresh: ${MANIFEST_JSON}"

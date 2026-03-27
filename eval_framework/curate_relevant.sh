#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: curate_relevant.sh [--cleanup]

Curates eval outputs into eval_framework/relevant and refreshes docs/evals/leaderboard.md.

Options:
  --cleanup   Remove stale files under eval_framework/artifacts while keeping
              active-plan run ids, latest run artifacts, and Top-5 candidate data.
USAGE
}

cleanup=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --cleanup)
      cleanup=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if ! command -v jq >/dev/null 2>&1; then
  echo "jq is required" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AI_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ARTIFACTS_DIR="${SCRIPT_DIR}/artifacts"
RELEVANT_DIR="${SCRIPT_DIR}/relevant"
DOCS_DIR="${AI_DIR}/docs/evals"
LEADERBOARD_MD="${DOCS_DIR}/leaderboard.md"
MANIFEST_JSON="${RELEVANT_DIR}/manifest.json"

mkdir -p "${RELEVANT_DIR}/latest" "${RELEVANT_DIR}/top5/summaries" "${RELEVANT_DIR}/top5/patches"

mapfile -t evidence_files < <(find "${ARTIFACTS_DIR}" -maxdepth 1 -type f -name '*.applied_patch_evidence.json' | sort)
if [[ ${#evidence_files[@]} -eq 0 ]]; then
  echo "No applied_patch_evidence files found in ${ARTIFACTS_DIR}" >&2
  exit 1
fi

tmp_all="$(mktemp)"
tmp_best="$(mktemp)"
tmp_top5="$(mktemp)"
trap 'rm -f "${tmp_all}" "${tmp_best}" "${tmp_top5}"' EXIT

for f in "${evidence_files[@]}"; do
  jq -r '.run_id as $rid
    | (.applied // [])[]
    | .candidate_id as $cid
    | (.per_run_metric_scores[0] | to_entries | map(.value) | add / length) as $mean
    | [$cid, $rid, ($mean|tostring)] | @tsv' "$f"
done > "${tmp_all}"

if [[ ! -s "${tmp_all}" ]]; then
  echo "No candidate entries found in applied evidence files" >&2
  exit 1
fi

awk -F'\t' '{if (!($1 in best) || $3+0 > best[$1]+0){best[$1]=$3; run[$1]=$2}} END {for (c in best) print c"\t"run[c]"\t"best[c]}' "${tmp_all}" \
  | sort -k3,3gr > "${tmp_best}"
head -n 5 "${tmp_best}" > "${tmp_top5}"

latest_evidence="$(ls -1t "${ARTIFACTS_DIR}"/*.applied_patch_evidence.json | head -n 1)"
latest_run="$(basename "${latest_evidence}" .applied_patch_evidence.json)"
latest_baseline="$(ls -1t "${ARTIFACTS_DIR}"/*.baseline_live_report.json 2>/dev/null | head -n 1 || true)"

rm -rf "${RELEVANT_DIR}/latest"
mkdir -p "${RELEVANT_DIR}/latest"
cp "${latest_evidence}" "${RELEVANT_DIR}/latest/"

for suffix in full_log.json candidate_manifest.json operator_candidate_manifest.json; do
  src="${ARTIFACTS_DIR}/${latest_run}.${suffix}"
  if [[ -f "${src}" ]]; then
    cp "${src}" "${RELEVANT_DIR}/latest/"
  fi
done

if [[ -n "${latest_baseline}" && -f "${latest_baseline}" ]]; then
  cp "${latest_baseline}" "${RELEVANT_DIR}/latest/"
fi

for ext in runner.log runner.pid; do
  latest_runtime="$(ls -1t "${ARTIFACTS_DIR}"/*.${ext} 2>/dev/null | head -n 1 || true)"
  if [[ -n "${latest_runtime}" && -f "${latest_runtime}" ]]; then
    cp "${latest_runtime}" "${RELEVANT_DIR}/latest/"
  fi
done

rm -f "${RELEVANT_DIR}/top5/summaries/"*.json
rm -f "${RELEVANT_DIR}/top5/patches/"*.patch

declare -a top5_candidates=()
declare -a top5_runs=()

while IFS=$'\t' read -r cid rid score; do
  [[ -z "${cid}" ]] && continue
  top5_candidates+=("${cid}")
  top5_runs+=("${rid}")

  evidence="${ARTIFACTS_DIR}/${rid}.applied_patch_evidence.json"
  summary="${RELEVANT_DIR}/top5/summaries/${cid}.json"

  jq --arg cid "${cid}" --arg rid "${rid}" '
    .applied[]
    | select(.candidate_id == $cid)
    | {
        candidate_id: .candidate_id,
        run_id: $rid,
        score: (.per_run_metric_scores[0] | to_entries | map(.value) | add / length),
        aggregator: (.aggregator // "worst_run_per_metric"),
        key_gains: (.per_run_metric_scores[0]
          | to_entries
          | map(select(.value >= 0.95) | {metric: .key, score: .value})
          | sort_by(-.score)),
        key_regressions: (.per_run_metric_scores[0]
          | to_entries
          | map(select(.value < 0.8) | {metric: .key, score: .value})
          | sort_by(.score))
      }
  ' "${evidence}" > "${summary}"

  patch_name="candidate-${cid#cand-}.patch"
  patch_src="$(find "${ARTIFACTS_DIR}" -maxdepth 2 -type f -name "${patch_name}" | sort | tail -n 1 || true)"
  if [[ -n "${patch_src}" && -f "${patch_src}" ]]; then
    cp "${patch_src}" "${RELEVANT_DIR}/top5/patches/${cid}.patch"
  fi
done < "${tmp_top5}"

mapfile -t summary_files < <(find "${RELEVANT_DIR}/top5/summaries" -maxdepth 1 -type f -name '*.json' | sort)
if [[ ${#summary_files[@]} -eq 0 ]]; then
  echo "Top-5 summary generation failed" >&2
  exit 1
fi

top5_json="$(jq -s 'sort_by(-.score)' "${summary_files[@]}")"
latest_files_json="$(find "${RELEVANT_DIR}/latest" -maxdepth 1 -type f -printf '%f\n' | sort | jq -R . | jq -s .)"

generated_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

jq -n \
  --arg generated_at "${generated_at}" \
  --arg source_glob "eval_framework/artifacts/*.applied_patch_evidence.json" \
  --arg latest_run "${latest_run}" \
  --argjson top5 "${top5_json}" \
  --argjson latest_files "${latest_files_json}" \
  '{
    generated_at: $generated_at,
    source_glob: $source_glob,
    latest_run: $latest_run,
    latest_files: $latest_files,
    top5: $top5
  }' > "${MANIFEST_JSON}"

# Render docs/evals/leaderboard.md from manifest
{
  echo "# Eval Leaderboard (Top-5)"
  echo
  echo 'This board is auto-generated from `eval_framework/relevant/manifest.json`.'
  echo
  echo "## Ranking Basis"
  echo
  echo '- Source: `eval_framework/artifacts/*.applied_patch_evidence.json`'
  echo '- Score shown: mean of metric values from candidate `per_run_metric_scores[0]` in the referenced run.'
  echo "- Entry policy: one row per unique candidate (best observed score for that candidate)."
  printf -- '- Last refreshed: `%s`.\n' "${generated_at}"
  echo
  echo "## Top-5 Candidates"
  echo
  echo "| Rank | Candidate | Run ID | Score | Key Gains | Key Regressions | Status |"
  echo "|---|---|---|---:|---|---|---|"

  rank=1
  while IFS= read -r summary; do
    cid="$(jq -r '.candidate_id' "${summary}")"
    rid="$(jq -r '.run_id' "${summary}")"
    score="$(jq -r '.score' "${summary}")"
    gains="$(jq -r '[.key_gains[:4][] | "\(.metric)=\(.score)"] | join(", ")' "${summary}")"
    regs="$(jq -r '[.key_regressions[:4][] | "\(.metric)=\(.score)"] | join(", ")' "${summary}")"
    [[ -z "${gains}" ]] && gains="-"
    [[ -z "${regs}" ]] && regs="-"
    printf -- '| %d | `%s` | `%s` | `%.4f` | %s | %s | `top5` |\n' "${rank}" "${cid}" "${rid}" "${score}" "${gains}" "${regs}"
    rank=$((rank + 1))
  done < <(find "${RELEVANT_DIR}/top5/summaries" -maxdepth 1 -type f -name '*.json' -print0 | xargs -0 jq -r '.score as $s | [.candidate_id, $s] | @tsv' | sort -k2,2gr | cut -f1 | while read -r cid; do echo "${RELEVANT_DIR}/top5/summaries/${cid}.json"; done)

  echo
  echo "## Next-Line Candidates (Recent)"
  echo
  echo "| Candidate | Run ID | Score | Status | Note |"
  echo "|---|---|---:|---|---|"

  declare -A top5_set=()
  for c in "${top5_candidates[@]}"; do
    top5_set["${c}"]=1
  done

  next_count=0
  while IFS=$'\t' read -r cid rid score; do
    [[ -n "${top5_set[${cid}]:-}" ]] && continue
    printf -- '| `%s` | `%s` | `%.4f` | `archive` | auto-listed below current top5 cutoff |\n' "${cid}" "${rid}" "${score}"
    next_count=$((next_count + 1))
    [[ ${next_count} -ge 2 ]] && break
  done < "${tmp_best}"

  if [[ ${next_count} -eq 0 ]]; then
    echo "| - | - | - | - | no additional candidates |"
  fi
} > "${LEADERBOARD_MD}"

if [[ ${cleanup} -eq 1 ]]; then
  echo "Running artifact cleanup..."

  declare -A keep_runs=()
  keep_runs["${latest_run}"]=1

  for rid in "${top5_runs[@]}"; do
    keep_runs["${rid}"]=1
  done

  while IFS= read -r rid; do
    [[ -n "${rid}" ]] && keep_runs["${rid}"]=1
  done < <(rg -o --no-filename '[0-9]{8}-[0-9]{6}' "${AI_DIR}/docs/plans/active"/*.md 2>/dev/null | sort -u)

  while IFS= read -r rid; do
    [[ -n "${rid}" ]] && keep_runs["${rid}"]=1
  done < <(rg -o --no-filename '[0-9]{8}-[0-9]{6}' "${DOCS_DIR}/leaderboard.md" 2>/dev/null | sort -u)

  declare -A top5_candidate_set=()
  for c in "${top5_candidates[@]}"; do
    top5_candidate_set["${c}"]=1
  done

  shopt -s nullglob
  for item in "${ARTIFACTS_DIR}"/*; do
    base="$(basename "${item}")"

    if [[ "${base}" == "candidate_live_runs" ]]; then
      for cand_dir in "${item}"/*; do
        [[ -d "${cand_dir}" ]] || continue
        cand_base="$(basename "${cand_dir}")"
        cand_id="${cand_base#cand-}"
        cand_id="cand-${cand_id}"
        if [[ -z "${top5_candidate_set[${cand_id}]:-}" ]]; then
          rm -rf "${cand_dir}"
        fi
      done
      continue
    fi

    if [[ "${base}" =~ ^[0-9]{8}-[0-9]{6}\.runner\.(log|pid)$ ]]; then
      # Keep runner markers/logs for safety.
      continue
    fi

    if [[ "${base}" =~ ^([0-9]{8}-[0-9]{6})(\..*)?$ ]]; then
      run_id="${BASH_REMATCH[1]}"
      if [[ -z "${keep_runs[${run_id}]:-}" ]]; then
        rm -rf "${item}"
      fi
    fi
  done
  shopt -u nullglob
fi

: > "${RELEVANT_DIR}/latest/.gitkeep"

echo "Curated relevant artifacts at ${RELEVANT_DIR}"
echo "Updated leaderboard at ${LEADERBOARD_MD}"

#!/usr/bin/env bash
# Run every vision-language model whose API key is set, then rebuild the report.
# Usage: bash scripts/run_models.sh [data_dir] [per_cell]
#   GEMINI_MODEL / OPENAI_MODEL / ANTHROPIC_MODEL override the default model names.
set -euo pipefail
DATA="${1:-output}"
PER_CELL="${2:-5}"
WORKERS="${WORKERS:-2}"
ran=0
if [ -n "${GEMINI_API_KEY:-${GOOGLE_API_KEY:-}}" ]; then
  python -m shelfbench --data "$DATA" eval --model "gemini:${GEMINI_MODEL:-gemini-2.5-flash}" --per-cell "$PER_CELL" --workers "$WORKERS"; ran=1
fi
if [ -n "${OPENAI_API_KEY:-}" ]; then
  python -m shelfbench --data "$DATA" eval --model "openai:${OPENAI_MODEL:-gpt-4o-mini}" --per-cell "$PER_CELL" --workers "$WORKERS"; ran=1
fi
if [ -n "${ANTHROPIC_API_KEY:-}" ]; then
  python -m shelfbench --data "$DATA" eval --model "anthropic:${ANTHROPIC_MODEL:-claude-haiku-5-5}" --per-cell "$PER_CELL" --workers "$WORKERS"; ran=1
fi
if [ "$ran" = 0 ]; then
  echo "No API key set. export GEMINI_API_KEY=... (or OPENAI_API_KEY / ANTHROPIC_API_KEY) and re-run."; exit 1
fi
python -m shelfbench --data "$DATA" eval --model cv_baseline --per-cell "$PER_CELL" --workers 1
python -m shelfbench --data "$DATA" report

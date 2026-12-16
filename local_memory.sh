#!/usr/bin/env bash
# Launch a loopback-only, dedicated Hindsight development instance on Linux.
set -euo pipefail
cd "$(dirname "$0")"

export HINDSIGHT_API_HOST="${HINDSIGHT_API_HOST:-127.0.0.1}"
export HINDSIGHT_API_PORT="${HINDSIGHT_API_PORT:-8888}"
export HINDSIGHT_API_LLM_PROVIDER="${HINDSIGHT_API_LLM_PROVIDER:-none}"
export HINDSIGHT_API_RETAIN_EXTRACTION_MODE="${HINDSIGHT_API_RETAIN_EXTRACTION_MODE:-chunks}"
export HINDSIGHT_API_EMBEDDINGS_PROVIDER="${HINDSIGHT_API_EMBEDDINGS_PROVIDER:-onnx}"
export HINDSIGHT_API_EMBEDDINGS_ONNX_MODEL_ID="${HINDSIGHT_API_EMBEDDINGS_ONNX_MODEL_ID:-sentence-transformers/all-MiniLM-L6-v2}"
export HINDSIGHT_API_EMBEDDINGS_ONNX_FILE="${HINDSIGHT_API_EMBEDDINGS_ONNX_FILE:-onnx/model_quint8_avx2.onnx}"
export HINDSIGHT_API_RERANKER_PROVIDER="${HINDSIGHT_API_RERANKER_PROVIDER:-rrf}"
export HINDSIGHT_API_DATABASE_URL="${HINDSIGHT_API_DATABASE_URL:-pg0://pagermind}"
export HF_HOME="${HF_HOME:-$(pwd)/.local/hf}"
export HF_HUB_DISABLE_XET=1
export HF_HUB_DISABLE_TELEMETRY=1
export PYTHONUTF8=1

if [ ! -x ".hindsight-env/bin/hindsight-api" ]; then
  echo "Creating .hindsight-env with hindsight-api-slim==1.3.2..."
  uv venv --python 3.12 .hindsight-env
  uv pip install --python .hindsight-env/bin/python "hindsight-api-slim[local-onnx,embedded-db]==1.3.2" flashrank
fi

# Embedded Postgres (pg0) puts its own lib dir on LD_LIBRARY_PATH, and its
# bundled libreadline can be older than the distro's. /bin/sh then fails with
# "undefined symbol: rl_print_keybinding" and initdb cannot start. Preloading
# the system readline for this process tree only makes sh resolve correctly.
SYS_READLINE="$( (ldconfig -p 2>/dev/null || true) | awk '/libreadline\.so\.8 / && !p {p=$NF} END {print p}')"
if [ -n "$SYS_READLINE" ] && [ -z "${PAGERMIND_NO_READLINE_PRELOAD:-}" ]; then
  export LD_PRELOAD="${SYS_READLINE}${LD_PRELOAD:+:$LD_PRELOAD}"
fi

exec .hindsight-env/bin/hindsight-api --host "$HINDSIGHT_API_HOST" --port "$HINDSIGHT_API_PORT"

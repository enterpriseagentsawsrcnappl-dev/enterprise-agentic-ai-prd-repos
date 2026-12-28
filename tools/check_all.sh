#!/usr/bin/env bash
# Verify every repo on its own: each chapter repo is installed alone next to agentic-core,
# its modules are imported, and its unit tests run with the coverage gate. Then the frontend
# tests and build, the Terraform validation and the Bicep build.
# Usage: tools/check_all.sh [venv-dir]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${1:-$ROOT/.venv}"
PY="$VENV/bin/python"

if [ ! -x "$PY" ]; then
  python3 -m venv "$VENV"
fi
"$PY" -c 'import sys; assert sys.version_info >= (3, 12), "Python 3.12 or newer is required"'
"$PY" -m pip install -q --upgrade pip
"$PY" -m pip install -q pytest pytest-cov
"$PY" -m pip install -q -e "$ROOT/agentic-core"

REPOS="ch11-agent-runtime-sdk ch12-llm-gateway ch13-mcp-tool-registry ch17-agent-orchestration \
ch20-workflows ch21-connectors ch24-knowledge-rag ch26-platform-api ch32-identity ch33-policy \
ch37-agent-memory ch38-embeddings-vector ch42-evaluation ch43-observability ch53-governance ch57-reference-apps"
ALL_CHAPTERS=$REPOS

fail=0
for r in $REPOS; do
  echo "== $r"
  # Only one chapter repo is installed at a time: they share the agentic.* namespace.
  "$PY" -m pip uninstall -y -q $ALL_CHAPTERS >/dev/null 2>&1 || true
  "$PY" -m pip install -q -e "$ROOT/$r"
  "$PY" "$ROOT/tools/import_all.py" "$ROOT/$r" || fail=1
  if ! (cd "$ROOT/$r" && "$PY" -m pytest -q -p no:cacheprovider tests/unit \
        --cov=agentic --cov-report=term --cov-fail-under=85); then
    fail=1
  fi
  rm -f "$ROOT/$r/.coverage"
done

if command -v npm >/dev/null 2>&1; then
  echo "== ch30-agent-studio-ui"
  (cd "$ROOT/ch30-agent-studio-ui" && npm ci --no-audit --no-fund && npm test && npm run build) || fail=1
else
  echo "npm not found: skipping ch30-agent-studio-ui"
fi

if command -v terraform >/dev/null 2>&1; then
  echo "== ch29-infrastructure (terraform)"
  (cd "$ROOT/ch29-infrastructure/terraform/environments/dev" \
     && terraform init -backend=false -input=false -no-color >/dev/null \
     && terraform validate -no-color) || fail=1
else
  echo "terraform not found: skipping Terraform validation"
fi

if command -v bicep >/dev/null 2>&1; then
  echo "== ch29-infrastructure (bicep)"
  bicep build "$ROOT/ch29-infrastructure/azure/main.bicep" --stdout >/dev/null || fail=1
else
  echo "bicep not found: skipping Bicep build"
fi

exit $fail

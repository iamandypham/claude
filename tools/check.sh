#!/bin/sh
# One command for every enforced rule in this repo. CI runs it; run it before you commit.
# Needs: pip install -r tests/requirements.txt (Hypothesis) and npm install --prefix tests (luxon, for n8n Code nodes).
set -e
cd "$(dirname "$0")/.."
python3 -c "import hypothesis" 2>/dev/null || { echo "FAIL: pip install -r tests/requirements.txt"; exit 1; }
[ -d tests/node_modules/luxon ] || { echo "FAIL: npm install --prefix tests"; exit 1; }
python3 tools/lint_repo.py
# One process per test file, one file per core: hook C1 gives this script 280 s.
python3 tools/run_tests.py all

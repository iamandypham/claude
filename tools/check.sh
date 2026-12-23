#!/bin/sh
# One command for every enforced rule in this repo. CI runs it; run it before you commit.
# Needs: pip install -r tests/requirements.txt (Hypothesis) and npm install --prefix tests (luxon, for n8n Code nodes).
set -e
cd "$(dirname "$0")/.."
python3 -c "import hypothesis" 2>/dev/null || { echo "FAIL: pip install -r tests/requirements.txt"; exit 1; }
[ -d tests/node_modules/luxon ] || { echo "FAIL: npm install --prefix tests"; exit 1; }
python3 tools/lint_repo.py
HYPOTHESIS_PROFILE=ci python3 -m unittest discover -s tests -q
python3 .claude/hooks/test_weekday_check.py -q
python3 .claude/hooks/test_project_rules.py -q
python3 .claude/hooks/test_guard_rules.py -q
python3 .claude/hooks/test_plan_first.py -q
python3 .claude/hooks/test_read_first.py -q
python3 kit/project-rules/hooks/test_pm_rules.py -q

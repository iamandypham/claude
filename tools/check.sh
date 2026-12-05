#!/bin/sh
# One command for every enforced rule in this repo. CI runs it; run it before you commit.
set -e
cd "$(dirname "$0")/.."
python3 tools/lint_repo.py
python3 -m unittest discover -s tests -q
python3 .claude/hooks/test_weekday_check.py -q

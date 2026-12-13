#!/bin/sh
# One command for every enforced rule in this repo. Hook C1 runs it before each git commit; CI can too.
# Add a line here for each new test or lint.
set -e
cd "$(dirname "$0")/.."
python3 .claude/hooks/test_pm_rules.py -q
echo "check.sh ok"

#!/bin/sh
# One command for every enforced rule in this repo. CI runs it; run it before you commit.
# Needs: pip install -r tests/requirements.txt (Hypothesis) and npm install --prefix tests (luxon, for n8n Code nodes).
set -e
cd "$(dirname "$0")/.."
python3 -c "import hypothesis" 2>/dev/null || { echo "FAIL: pip install -r tests/requirements.txt"; exit 1; }
[ -d tests/node_modules/luxon ] || { echo "FAIL: npm install --prefix tests"; exit 1; }
key=$(python3 tools/check_stamp.py key 2>/dev/null) || key=""
python3 tools/lint_repo.py
# The suites don't depend on each other, so they run side by side: hook C1 gives this script 280 s.
logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT
start() { name=$1; shift; { "$@" > "$logs/$name.log" 2>&1 && echo ok > "$logs/$name.rc" || echo fail > "$logs/$name.rc"; } & }
start tests env HYPOTHESIS_PROFILE=ci python3 -m unittest discover -s tests -q
for t in weekday_check project_rules guard_rules plan_first read_first; do
  start "$t" python3 ".claude/hooks/test_$t.py" -q
done
start pm_rules python3 kit/project-rules/hooks/test_pm_rules.py -q
wait
bad=0
for t in tests weekday_check project_rules guard_rules plan_first read_first pm_rules; do
  echo "== $t"
  cat "$logs/$t.log"
  [ "$(cat "$logs/$t.rc" 2>/dev/null)" = ok ] || { echo "FAIL: $t"; bad=1; }
done
# These exact files passed: hook C1 won't run it all again on commit.
[ $bad = 0 ] && { python3 tools/check_stamp.py passed "$key" 2>/dev/null || true; }
exit $bad

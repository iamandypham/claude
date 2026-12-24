#!/bin/sh
# Install the project-rules kit into another repo.
#   sh kit/project-rules/install.sh /path/to/other-repo
# Copies hooks to .claude/hooks, skills to .claude/skills, tools/check.sh (if missing) and
# .claude/settings.json (if missing; otherwise prints the hook block to merge by hand).
# Never overwrites a file that already exists.
set -e
if [ -z "$1" ]; then sed -n 2,6p "$0" | sed 's/^# \{0,1\}//'; exit 1; fi
KIT="$(cd "$(dirname "$0")" && pwd)"
DEST="$1"
[ -d "$DEST" ] || { echo "no such folder: $DEST"; exit 1; }
put() { # src dest
  if [ -e "$2" ]; then echo "kept   $2 (exists)"; else mkdir -p "$(dirname "$2")"; cp "$1" "$2"; echo "added  $2"; fi
}
for f in pm_rules.py pm_rules.json test_pm_rules.py weekday_check.py; do put "$KIT/hooks/$f" "$DEST/.claude/hooks/$f"; done
put "$KIT/../../.claude/hooks/plan_first.py" "$DEST/.claude/hooks/plan_first.py"
for f in SKILL.md scripts/research.py; do put "$KIT/../../.claude/skills/research/$f" "$DEST/.claude/skills/research/$f"; done
for f in $(cd "$KIT/skills" && find . -type f); do put "$KIT/skills/$f" "$DEST/.claude/skills/${f#./}"; done
put "$KIT/tools/check.sh" "$DEST/tools/check.sh"
if [ -e "$DEST/.claude/settings.json" ]; then
  echo "merge the PreToolUse, UserPromptSubmit and Stop entries from $KIT/settings.json into $DEST/.claude/settings.json"
else
  put "$KIT/settings.json" "$DEST/.claude/settings.json"
fi
echo "next: edit .claude/hooks/pm_rules.json (owner, knowledge base tools, gates), then run sh tools/check.sh"

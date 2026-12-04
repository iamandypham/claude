#!/bin/sh
# run_one.sh RUNDIR PROMPTFILE TRANSCRIPT
cd "$1" || exit 1
timeout 1800 env -u CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD claude -p "$(cat "$2")" --model claude-sonnet-5-5 \
  --output-format stream-json --verbose --max-turns 80 --strict-mcp-config \
  --allowedTools "Bash Read Write Edit Glob Grep Skill TodoWrite" > "$3" 2> "$3.err"
echo "exit $?" >> "$3.err"

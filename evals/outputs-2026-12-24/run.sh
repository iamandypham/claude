#!/bin/bash
# run.sh ARM TASK REP GITREF
B=$(cd "$(dirname "$0")"; pwd); D=$B/runs/$1-$2-$3; [ -e $D/log.jsonl ] && { echo exists; exit 1; }
mkdir -p $D; git clone -q $4 $D/repo || exit 1
mkdir -p $D/repo/work; cd $D/repo; S=$(date +%s)
mkdir -p $D/tmp; CLAUDE_CODE_TMPDIR=$D/tmp CONSULTANT_DIR=$D/consultant TASTE_CRITIC_DIR=$D/critic timeout 3300 env -u CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD -u CLAUDE_PROJECT_DIR \
 claude -p "$(cat $B/prompts/$2.txt)" --model claude-opus-5-6 --effort medium --setting-sources project --settings $D/repo/.claude/settings.json --permission-mode acceptEdits \
 --allowedTools "Bash Read Write Edit Glob Grep Skill Agent WebSearch WebFetch ToolSearch SendMessage" --output-format stream-json --verbose --max-turns 250 < /dev/null > $D/log.jsonl 2> $D/err.txt
echo "exit $? secs $(( $(date +%s)-S ))" >> $D/err.txt

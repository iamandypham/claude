#!/usr/bin/env python3
"""Leak audit + what was opened. audit.py TRANSCRIPT RUNDIR -> JSON"""
import json, re, sys
T, RUN = sys.argv[1], sys.argv[2]
LEAK = re.compile(r"/home/user/repo|/mnt/project-files|/tmp/abl/(runs/(?!" + re.escape(RUN.rsplit('/', 1)[-1]) + r")|fixtures|key\.json|h/|pilot|judge)")
TEXT = re.compile(r"(\.claude/skills/[\w\-/.]+\.(?:md|csv)|CLAUDE\.md|README\.md|footage-index\.(?:md|csv)|styles/[\w\-]+\.md|SKILL\.md)")
opened, skills_called, leaks, tools, init_skills = set(), [], [], 0, None
cost = turns = None
for line in open(T):
    try: e = json.loads(line)
    except Exception: continue
    if e.get("type") == "system" and e.get("subtype") == "init":
        init_skills = [s for s in e.get("skills", []) if not ":" in s]
    if e.get("type") == "result":
        cost, turns = e.get("total_cost_usd"), e.get("num_turns")
    if e.get("type") != "assistant": continue
    for c in e["message"].get("content", []):
        if c.get("type") != "tool_use": continue
        tools += 1
        inp = json.dumps(c.get("input", {}))
        if c["name"] == "Skill": skills_called.append(c["input"].get("skill") or c["input"].get("command"))
        if LEAK.search(inp): leaks.append(inp[:200])
        if c["name"] in ("Read", "Bash", "Grep", "Glob"):
            for m in TEXT.findall(inp):
                opened.add(m)
import subprocess
present = set(subprocess.run(["git", "ls-files"], cwd=RUN, capture_output=True, text=True).stdout.split())
def exists(m): return any(f == m or f.endswith("/" + m) for f in present)
attempted = sorted(opened); opened = {m for m in opened if exists(m)}
print(json.dumps({"attempted_text": attempted, "cost_usd": cost, "turns": turns, "tool_calls": tools, "init_skills": init_skills,
                  "skills_called": skills_called, "text_opened": sorted(opened), "leaks": leaks}, indent=1))

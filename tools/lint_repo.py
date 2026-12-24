#!/usr/bin/env python3
"""Repo lint for agent-facing files. Run from the repo root: python3 tools/lint_repo.py

  - every skill has SKILL.md with name == folder and a description of 1-1024 chars
  - agent text stays inside its byte budget (text is loaded into context; code is not)
  - every repo-relative path a skill mentions (scripts/x.py, styles/y.md, examples/z.json) exists
  - no compiled files committed
  - the weekday hook's matcher covers every current thread-send tool and no retired names
  - every n8n fixture (tests/fixtures/n8n/<id>.json) names its workflow id and version, and holds Code-node source
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, ".claude", "skills")
# Budgets in bytes. Raise one only with ablation evidence that the extra text earns its place.
BUDGET_SKILL_MD = 4096
BUDGET_ROOT_MD = 2048
BUDGET_TOTAL_TEXT = 10240  # 24 Dec: 8192 to 10240 for skill research and taste-critic making steps; evidence evals/outputs-2026-12-24
SEND_TOOLS = ["post_message", "edit_message", "request_decision", "post_widget", "update_progress_checklist"]
RETIRED_TOOLS = ["reply", "update_message", "ask_decision", "update_status"]


def tracked():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    return out or [os.path.relpath(os.path.join(d, f), ROOT) for d, _, fs in os.walk(ROOT) if ".git" not in d for f in fs]


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return dict(re.findall(r"^(\w+):\s*(.*)$", m.group(1), re.M)) if m else {}


def problems():
    out = []
    files = tracked()
    for f in files:
        if f.endswith(".pyc") or "__pycache__" in f:
            out.append(f"compiled file committed: {f}")
    for f in files:  # merge left conflict markers in (10 Dec, PR 33 CLAUDE.md)
        p = os.path.join(ROOT, f)
        if f.endswith((".md", ".py", ".json", ".sh")) and os.path.isfile(p):
            if re.search(r"^(<<<<<<< |>>>>>>> )", open(p, encoding="utf-8", errors="replace").read(), re.M):
                out.append(f"conflict markers left in {f}")
    text_bytes = 0
    for f in files:
        if os.path.islink(os.path.join(ROOT, f)):  # AGENTS.md points at CLAUDE.md for agents other than Claude: same text, read once
            continue
        if f.endswith(".md") and (f.startswith(".claude/") or f in ("CLAUDE.md", "AGENTS.md")):
            text_bytes += os.path.getsize(os.path.join(ROOT, f))
    if text_bytes > BUDGET_TOTAL_TEXT:
        out.append(f"agent text {text_bytes} B > budget {BUDGET_TOTAL_TEXT} B")
    for f in ("CLAUDE.md", "AGENTS.md"):
        p = os.path.join(ROOT, f)
        if os.path.exists(p) and os.path.getsize(p) > BUDGET_ROOT_MD:
            out.append(f"{f} {os.path.getsize(p)} B > root budget {BUDGET_ROOT_MD} B")
    if os.path.isdir(SKILLS):
        for name in sorted(os.listdir(SKILLS)):
            d = os.path.join(SKILLS, name)
            p = os.path.join(d, "SKILL.md")
            if not os.path.isdir(d):
                continue
            if not os.path.exists(p):  # a scripts-only folder: no prose, nothing to check
                continue
            text = open(p, encoding="utf-8").read()
            fm = frontmatter(text)
            if fm.get("name") != name:
                out.append(f"skill {name}: frontmatter name {fm.get('name')!r} != folder")
            if not 1 <= len(fm.get("description", "")) <= 1024:
                out.append(f"skill {name}: description missing or over 1024 chars")
            if len(text.encode()) > BUDGET_SKILL_MD:
                out.append(f"skill {name}: SKILL.md {len(text.encode())} B > budget {BUDGET_SKILL_MD} B")
            for sub in [os.path.join(dp, fn) for dp, _, fns in os.walk(d) for fn in fns if fn.endswith(".md")]:
                body = open(sub, encoding="utf-8").read()
                for ref in set(re.findall(r"(?<![\w/.])((?:scripts|styles|examples)/[\w.\-]+\.(?:py|md|json))", body)):
                    if not os.path.exists(os.path.join(d, ref)):
                        out.append(f"{os.path.relpath(sub, ROOT)}: names {ref}, which does not exist")
    fix = os.path.join(ROOT, "tests", "fixtures", "n8n")
    if os.path.isdir(fix):
        for fn in sorted(os.listdir(fix)):
            try:
                d = json.load(open(os.path.join(fix, fn)))
            except ValueError:
                out.append(f"n8n fixture {fn}: not JSON")
                continue
            if fn != f"{d.get('id')}.json" or not d.get("versionId") or not any((d.get("codeNodes") or {}).values()):
                out.append(f"n8n fixture {fn}: needs id == file name, versionId and codeNodes")
    settings = os.path.join(ROOT, ".claude", "settings.json")
    if os.path.exists(settings):
        for h in json.load(open(settings)).get("hooks", {}).get("PreToolUse", []):
            if "weekday_check" not in json.dumps(h):
                continue
            rx = re.compile(h.get("matcher", ""))
            for t in SEND_TOOLS:
                if not rx.fullmatch(f"mcp__hearthbot__{t}"):
                    out.append(f"weekday hook matcher misses mcp__hearthbot__{t}")
            for t in RETIRED_TOOLS:
                if f"__{t}" in h.get("matcher", "") or f"|{t}" in h.get("matcher", ""):
                    out.append(f"weekday hook matcher still names retired tool {t}")
    return out


if __name__ == "__main__":
    p = problems()
    for x in p:
        print("FAIL", x)
    print("ok" if not p else f"{len(p)} problem(s)")
    sys.exit(1 if p else 0)

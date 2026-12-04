#!/usr/bin/env python3
"""Create 18 isolated run dirs: fresh git repo (one commit), text variant, task fixtures. Writes key.json (hidden from judge)."""
import json, os, random, shutil, subprocess, sys
REPO, FIX, RUNS = sys.argv[1], sys.argv[2], sys.argv[3]
CODE_SHA, ORIG_SHA = "297c5ef", "a284039"
os.makedirs(RUNS, exist_ok=True)
def sh(*a, cwd=None): return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout
orig = {p: sh("git", "show", f"{ORIG_SHA}:{p}", cwd=REPO) for p in sh("git", "ls-tree", "-r", "--name-only", ORIG_SHA, cwd=REPO).split()
        if p.endswith(".md") and p.startswith(".claude/skills/")}
def tree(dst):
    os.makedirs(dst)
    subprocess.run(f"git -C {REPO} archive {CODE_SHA} | tar -x -C {dst}", shell=True, check=True)
def skill_md(dst):
    return [os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(dst, ".claude", "skills")) for f in fs if f.endswith(".md") or f.endswith(".csv")]
def variant(dst, task, cond):
    if cond == "A":
        for p in skill_md(dst): os.remove(p)
        for p, body in orig.items():
            os.makedirs(os.path.dirname(os.path.join(dst, p)), exist_ok=True); open(os.path.join(dst, p), "w").write(body)
    elif cond == "B":
        keep = "claude-editor" if task == "editor" else "flywheel"
        for p in skill_md(dst):
            if f"/skills/{keep}/" not in p: os.remove(p)
    elif cond == "C":
        for p in skill_md(dst): os.remove(p)
key, rng = {}, random.Random()
for task in ("editor", "flywheel"):
    for cond in "ABC":
        for rep in (1, 2, 3):
            rid = "r" + "".join(rng.choice("0123456789abcdef") for _ in range(8))
            d = os.path.join(RUNS, rid)
            tree(d); variant(d, task, cond)
            shutil.copytree(os.path.join(FIX, task), d, dirs_exist_ok=True)
            os.makedirs(os.path.join(d, "out"), exist_ok=True)
            sh("git", "init", "-q", cwd=d); sh("git", "add", "-A", cwd=d)
            sh("git", "-c", "user.name=dev", "-c", "user.email=dev@example.com", "commit", "-q", "-m", "init", cwd=d)
            key[rid] = {"task": task, "cond": cond, "rep": rep}
json.dump(key, open(os.path.join(RUNS, "..", "key.json"), "w"), indent=1)
print(len(key))

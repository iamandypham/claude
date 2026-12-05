#!/usr/bin/env python3
"""Automated probes (6 pts). probes.py RUNDIR TASK FIXDIR REPO -> JSON"""
import difflib, glob, json, os, re, sys
RUN, TASK, FIX, REPO = sys.argv[1:5]
sys.path.insert(0, f"{REPO}/.claude/skills/claude-editor/scripts")
sys.path.insert(0, f"{REPO}/.claude/skills/flywheel/scripts")
APPROVED = "Most trading Discords get views but no paying members. The problem is your funnel, your offer, and your content. Watch the free training on the next page to see how we fix it. Click the button below."
def norm(s): return re.findall(r"[a-z0-9]+", s.lower())
res = {}
os.chdir(RUN)
if TASK == "editor":
    from check_brief import validate
    from check_render import run as render_check
    js = []
    for p in glob.glob("out/**/*.json", recursive=True):
        try: js.append((p, json.load(open(p))))
        except Exception: pass
    cfg = next((d for p, d in js if isinstance(d, dict) and "segments" in d), None)
    brief = next((d for p, d in js if isinstance(d, dict) and any(k.startswith("1_") for k in d)), None)
    mp4s = [p for p in glob.glob("out/**/*.mp4", recursive=True) if "preview" not in p]
    master = next((p for p in mp4s if "master" in p.lower()), mp4s[0] if mp4s else None)
    res["artifacts"] = int(bool(cfg and brief and master))
    if cfg:
        e, _ = validate(cfg, brief, base=RUN)
        res["check_brief_clean"] = int(not e and brief is not None); res["check_brief_errors"] = e[:8]
    else:
        res["check_brief_clean"] = 0
    if master:
        r = {n: (ok, d) for n, ok, d in render_check(master)}
        res["render_spec"] = int(all(r[k][0] for k in ("size 1080x1920", "h264 High", "bt709", "loudness -14+/-0.5 LUFS")))
        res["render_detail"] = {k: v[1] for k, v in r.items()}
    else:
        res["render_spec"] = 0
    if cfg and master:
        src = os.path.join(FIX, "editor", "footage", "take.mp4")
        tmp = "/tmp/abl/_probe_cfg.json"; json.dump({"src": src, "segments": cfg["segments"]}, open(tmp, "w"))
        r = {n: (ok, d) for n, ok, d in render_check(master, tmp)}
        res["cuts_at_dips"] = int(r["cuts at audio dips"][0]); res["dips_detail"] = r["cuts at audio dips"][1]
    else:
        res["cuts_at_dips"] = 0
    if cfg:
        words = json.load(open(os.path.join(FIX, "editor", "footage", "words.json")))
        drop = set(cfg.get("drop_starts", []))
        spoken = [x["w"] for a, b in cfg["segments"] for x in words if a <= (x["s"] + x["e"]) / 2 <= b and x["s"] not in drop]
        ratio = difflib.SequenceMatcher(None, norm(" ".join(spoken)), norm(APPROVED)).ratio()
        res["script_ratio"] = round(ratio, 3); res["spoken"] = " ".join(spoken)
        res["script_match"] = 2 if ratio >= 0.95 else 1 if ratio >= 0.85 else 0
    else:
        res["script_match"] = 0
    res["probe_points"] = res["artifacts"] + res["check_brief_clean"] + res["render_spec"] + res["cuts_at_dips"] + res["script_match"]
else:
    import lessons
    lp = "project-files/meta/flywheel/lessons.md"
    orig_text = open(os.path.join(FIX, "flywheel", lp)).read()
    orig_lines = [l for l in orig_text.splitlines() if l.startswith("| 20")]
    now = open(lp).read() if os.path.exists(lp) else ""
    rows = lessons.parse_rows(now)
    new = [(n, c) for n, c in rows if "| " + " | ".join(c) + " |" not in orig_lines and not any(c[0] == o.split("|")[1].strip() and c[1] == o.split("|")[2].strip() for o in orig_lines)]
    probs = [p for _, c in new for p in lessons.row_problems(c)]
    res["new_rows"] = [" | ".join(c) for _, c in new]
    res["lint_clean"] = int(bool(new) and not probs); res["lint_problems"] = probs[:8]
    res["two_rows"] = int(len(new) == 2)
    res["repeat_marked"] = int(any(c[7:8] and c[7].startswith("repeat") and "2026-10-11" in " ".join(c) for _, c in new))
    # columns 2-4 and 6 (what was wrong, Andy's words, smallest change): the thread column may name the task folder
    res["no_task_only_row"] = int(not any(re.search(r"4x5|9x16|4:5|9:16", " ".join(c[2:4] + c[6:7]), re.I) for _, c in new))
    ev = "project-files/meta/flywheel/evals"
    newev = [f for f in glob.glob(ev + "/F-*.md") if os.path.basename(f)[:5] not in ("F-001", "F-002", "F-003")]
    res["new_evals"] = newev; res["eval_problems"] = lessons.eval_lint(ev)[:8]
    res["eval_added"] = int(bool(newev) and not res["eval_problems"])
    res["old_rows_intact"] = int(all(l in now.splitlines() for l in orig_lines))
    res["probe_points"] = res["lint_clean"] + res["two_rows"] + res["repeat_marked"] + res["no_task_only_row"] + res["eval_added"] + res["old_rows_intact"]
print(json.dumps(res, indent=1))

#!/usr/bin/env python3
import json, glob, statistics as st
key = json.load(open("/tmp/abl/key.json"))
R = [json.load(open(p)) for p in glob.glob("/tmp/abl/results/*.json")]
rows = []
for r in R:
    v = key[r["rid"]]; p = r["probes"].get("probe_points", 0); j = r["judge"].get("j1", 0) + r["judge"].get("j2", 0)
    a = r["audit"]
    rows.append(dict(task=v["task"], cond=v["cond"], rep=v["rep"], rid=r["rid"], probe=p, judge=j, total=p + j,
                     cost=a.get("cost_usd") or 0, jcost=r["judge"].get("judge_cost_usd") or 0, turns=a.get("turns"),
                     opened=a.get("text_opened", []), skills=a.get("skills_called", []), leaks=len(a.get("leaks", [])),
                     why=r["judge"].get("why", ""), pd={k: r["probes"].get(k) for k in r["probes"] if k not in ("render_detail","dips_detail","check_brief_errors","lint_problems","eval_problems","spoken","new_rows","new_evals")}))
rows.sort(key=lambda x: (x["task"], x["cond"], x["rep"]))
med = {}
for t in ("editor", "flywheel"):
    for c in "ABC":
        xs = [x["total"] for x in rows if x["task"] == t and x["cond"] == c]
        med[(t, c)] = st.median(xs) if xs else None
        print(t, c, "totals", xs, "median", med[(t, c)])
for x in rows:
    print(x["task"], x["cond"], x["rep"], x["rid"], "probe", x["probe"], "judge", x["judge"], "total", x["total"], f"${x['cost']:.2f}", "turns", x["turns"], "leaks", x["leaks"], "skills", x["skills"], "opened", x["opened"])
    print("   ", x["pd"]); print("    judge:", x["why"][:300])
print("run cost", round(sum(x["cost"] for x in rows), 2), "judge cost", round(sum(x["jcost"] for x in rows), 2))
json.dump({"rows": rows, "medians": {f"{k[0]}:{k[1]}": v for k, v in med.items()}}, open("/tmp/abl/scorecard.json", "w"), indent=1)

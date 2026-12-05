#!/usr/bin/env python3
import json, os, random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
A = "/tmp/abl"; key = json.load(open(f"{A}/key.json"))
os.makedirs(f"{A}/results", exist_ok=True); os.makedirs(f"{A}/transcripts", exist_ok=True)
order = list(key); random.shuffle(order)  # interleave conditions over time
def one(rid):
    v = key[rid]; run = f"{A}/runs/{rid}"; tr = f"{A}/transcripts/{rid}.jsonl"; pf = f"{A}/prompt_{v['task']}.txt"
    out = f"{A}/results/{rid}.json"
    if os.path.exists(out): return
    subprocess.run(["sh", f"{A}/h/run_one.sh", run, pf, tr])
    probes = json.loads(subprocess.run(["python3", f"{A}/h/probes.py", run, v["task"], f"{A}/fixtures", "/home/user/repo"], capture_output=True, text=True).stdout or "{}")
    audit = json.loads(subprocess.run(["python3", f"{A}/h/audit.py", tr, run], capture_output=True, text=True).stdout or "{}")
    jr = subprocess.run(["python3", f"{A}/h/judge.py", run, v["task"], pf, f"{A}/judge"], capture_output=True, text=True, cwd="/tmp")
    try: judge = json.loads(jr.stdout.strip().splitlines()[-1])
    except Exception: judge = {"j1": 0, "j2": 0, "why": "judge failed: " + jr.stderr[-300:]}
    json.dump({"rid": rid, "probes": probes, "audit": audit, "judge": judge}, open(out, "w"), indent=1)
    print(rid, "done", flush=True)
with ThreadPoolExecutor(3) as ex: list(ex.map(one, order))
print("ALL DONE")

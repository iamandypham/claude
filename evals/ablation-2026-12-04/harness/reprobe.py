import json, glob, subprocess
key = json.load(open("/tmp/abl/key.json"))
for p in glob.glob("/tmp/abl/results/*.json"):
    r = json.load(open(p)); v = key[r["rid"]]
    r["probes"] = json.loads(subprocess.run(["python3", "/tmp/abl/h/probes.py", f"/tmp/abl/runs/{r['rid']}", v["task"], "/tmp/abl/fixtures", "/home/user/repo"], capture_output=True, text=True).stdout)
    json.dump(r, open(p, "w"), indent=1)

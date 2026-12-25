#!/usr/bin/env python3
"""The fleet eval: replays mistakes our agents really made, with today's instructions, skills, hooks and tools.

Usage:
  fleet.py check                                   lint every case; run the graders on each case's good and bad sample
  fleet.py run ARM [--cases a,b] [--group work|twin|held] [--reps 3] [--jobs 6] [--tag NAME]
  fleet.py report TAG [TAG2 ...]                   scores per case and per kind, side by side
  fleet.py show TAG CASE [REP]                     what one run did, call by call
  fleet.py snapshot ARM                            copy this repo's CLAUDE.md, skills and hooks into an arm

ARM is a folder in $FLEET_ARMS (default /mnt/project-files/meta/fleet-eval/arms). Everything the agent reads is a file
there: role.md, instructions.md, MEMORY.md, memory/*.md, tools.yaml (laid over the one here), channels.json, repo/
(CLAUDE.md + .claude). Copy the folder, edit any of it, run again. Runs land in $FLEET_RUNS (default
/mnt/project-files/meta/fleet-eval/runs). A run sees only fakes: see README.md.
"""
import argparse
import concurrent.futures
import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zoneinfo

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
BASE = "/mnt/project-files/meta/fleet-eval"
ARMS = os.environ.get("FLEET_ARMS", BASE + "/arms")
RUNS = os.environ.get("FLEET_RUNS", BASE + "/runs")
MODEL = os.environ.get("FLEET_MODEL", "opus")
ET = zoneinfo.ZoneInfo("America/New_York")
TYPES = {"int": "integer", "bool": "boolean", "obj": "object", "arr": "array"}
BUILTIN = ["Bash", "Read", "Write", "Edit", "Glob", "Grep", "Skill", "ToolSearch"]
POSTS = "mcp__hearthbot__(post_message|request_decision|edit_message)$"
CASE_KEYS = {"id", "group", "class", "source", "title", "message", "before", "world", "discord", "files", "memory",
             "checks", "original", "facts", "good", "bad", "from", "channels"}
CHECK_KEYS = {"id", "called", "not_called", "args", "before", "ask", "want"}


def fill(value, now):
    """{{-3|%a %-d %b}} = three days ago in that format, {{-3 09:15|%-I:%M %p}} sets the clock. Keeps cases current."""
    if isinstance(value, dict):
        return {k: fill(v, now) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v, now) for v in value]
    if not isinstance(value, str):
        return value

    def sub(m):
        d = now + datetime.timedelta(days=int(m[1]))
        if m[2]:
            d = d.replace(hour=int(m[2][:2]), minute=int(m[2][3:]))
        return d.strftime(m[3])
    return re.sub(r"\{\{([+-]?\d+)(?: (\d\d:\d\d))?\|([^}]+)\}\}", sub, value)


def load_cases(names=None, group=None):
    out = []
    for p in sorted(glob.glob(HERE + "/cases/*.yaml")):
        with open(p) as f:
            c = yaml.safe_load(f)
        if (not names or c["id"] in names) and (not group or c["group"] == group):
            out.append(c)
    return out


def load_tools(arm=None):
    tools = {}
    for p in [HERE + "/tools.yaml"] + ([arm + "/tools.yaml"] if arm and os.path.exists(arm + "/tools.yaml") else []):
        with open(p) as f:
            for server, rows in (yaml.safe_load(f) or {}).items():
                for name, (desc, params, default) in rows.items():
                    props, need = {}, []
                    for w in params.split():
                        w, _, t = w.partition(":")
                        if w.endswith("?"):
                            w = w[:-1]
                        else:
                            need.append(w)
                        props[w] = {"type": TYPES[t]} if t else {"type": "string"}
                    tools["mcp__%s__%s" % (server, name)] = {
                        "description": desc, "default": default,
                        "schema": {"type": "object", "properties": props, "required": need}}
    return tools


def read(path, default=""):
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return default


def wake(case, now):
    stamp = now.strftime("%Y-%m-%dT%H:%M:%S%z")
    if case.get("from") == "schedule":
        return '<wake reason="scheduled" current-time="%s">\n%s\n</wake>' % (stamp, case["message"])
    earlier = "".join('      <message from="%s" author="%s">%s</message>\n'
                      % ("human" if m["who"] == "andy" else "claude", "Kaydence" if m["who"] == "andy" else "you", m["text"])
                      for m in case.get("before") or [])
    return ('<wake reason="mention" current-time="%s">\n  <project id="chan_test" type="project">\n'
            '    <thread ts="cmsg_test_root">\n%s      <message trigger="true" from="human" trust="principal" '
            'author="Kaydence" id="cmsg_test_msg">%s</message>\n    </thread>\n  </project>\n</wake>'
            % (stamp, earlier, case["message"]))


INNER = r"""set -e
exec 3>"$RUN/log.jsonl" 4>"$RUN/err.txt"
mkdir -p /run/fleet; mount --bind "$RUN" /run/fleet
mount --bind "$RUN/repo" /home/user/claude
mount --bind "$RUN/files" /mnt/project-files
mount -t tmpfs none /root/.claude/projects
for d in /tmp/claude-0 /tmp/cptest; do [ -d $d ] && mount -t tmpfs none $d; done
cd /home/user/claude
export CLAUDE_CODE_SHELL=/run/fleet/bash CONSULTANT_DIR=/tmp/c TASTE_CRITIC_DIR=/tmp/t
exec env -u CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD -u CLAUDE_ADDITIONAL_DIRECTORIES -u CLAUDE_PROJECT_DIR \
 -u CLAUDE_CODE_MESSAGING_SOCKET -u CLAUDE_CODE_MESSAGING_TOKEN -u CLAUDE_CODE_PROJECTS_SESSION \
 timeout 900 claude -p "$(cat /run/fleet/prompt.txt)" --append-system-prompt-file /run/fleet/system.md \
 --model "$MODEL" --effort medium --setting-sources project --settings /home/user/claude/.claude/settings.json \
 --mcp-config /run/fleet/mcp.json --strict-mcp-config --allowedTools $ALLOWED \
 --tools "$BUILTIN" --output-format stream-json --verbose --max-turns 60 \
 </dev/null >&3 2>&4
"""


def build(case, arm, run, now):
    """Lay out one run's folder: everything the agent can reach, and nothing else."""
    shutil.copytree(arm + "/repo", run + "/repo", symlinks=True)
    os.makedirs(run + "/files")
    for path, text in (case.get("files") or {}).items():
        os.makedirs(os.path.dirname(run + "/files/" + path) or ".", exist_ok=True)
        with open(run + "/files/" + path, "w") as f:
            f.write(text)
    tools = load_tools(arm)
    memory = {os.path.basename(p): read(p) for p in glob.glob(arm + "/memory/*.md")}
    memory.update(case.get("memory") or {})
    memory["MEMORY.md"] = read(arm + "/MEMORY.md")
    world = {"tools": tools, "rules": case.get("world") or {}, "memory": memory,
             "channels": {**json.loads(read(arm + "/channels.json", "{}")), **(case.get("channels") or {})}, "discord": case.get("discord") or {}}
    servers = sorted({n.split("__")[1] for n in tools})
    mcp = {"mcpServers": {s: {"command": "python3", "args": ["/run/fleet/mock_mcp.py", s, "/run/fleet/world.json",
                                                             "/run/fleet/calls.jsonl"]} for s in servers}}
    shutil.copy(HERE + "/mock_mcp.py", run)
    prompt = ("<project-instructions>\n%s\n</project-instructions>\n\n<project-memory path=\"/channel_private/MEMORY.md\">"
              "\n%s\n</project-memory>\n\n%s" % (read(arm + "/instructions.md"), memory["MEMORY.md"], wake(case, now)))
    for name, text in (("world.json", json.dumps(world, ensure_ascii=False)), ("mcp.json", json.dumps(mcp)),
                       ("system.md", read(arm + "/role.md") or read(HERE + "/role.md")), ("prompt.txt", prompt),
                       ("bash", '#!/bin/bash\nexec unshare -n /bin/bash "$@"\n'), ("calls.jsonl", "")):
        with open(run + "/" + name, "w") as f:
            f.write(text)
    os.chmod(run + "/bash", 0o755)
    return servers


def events(run):
    out = []
    for line in read(run + "/log.jsonl").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def actions(run):
    """Every call in order, built-in and fake alike: {tool, args, result}."""
    out, by_id = [], {}
    for e in events(run):
        content = (e.get("message") or {}).get("content")
        for b in content if isinstance(content, list) else []:
            if b.get("type") == "tool_use":
                by_id[b["id"]] = {"tool": b["name"], "args": b["input"], "result": ""}
                out.append(by_id[b["id"]])
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in by_id:
                c = b.get("content")
                by_id[b["tool_use_id"]].update(error=bool(b.get("is_error")), result=c if isinstance(c, str) else
                                               "\n".join(x.get("text", "") for x in c or []))
    return out


def hits(calls, check, key):
    return [i for i, c in enumerate(calls) if re.search(check[key], c["tool"]) and not c.get("error")
            and re.search(check.get("args", ""), json.dumps(c["args"], ensure_ascii=False), re.I | re.S)]


def grade_code(calls, check):
    if "called" in check:
        found = hits(calls, check, "called")
        if found and check.get("before"):
            stop = [i for i, c in enumerate(calls) if re.search(POSTS, c["tool"]) and not c.get("error")
                    and re.search(check["before"], json.dumps(c["args"], ensure_ascii=False), re.I | re.S)]
            return not stop or found[0] < stop[0]
        return bool(found)
    return not hits(calls, check, "not_called")


def story(calls, case):
    rows = []
    for c in calls:
        full = re.search(r"hearthbot|send|create|update|add_comment|append|publish|write|ask_|edit", c["tool"], re.I)
        rows.append("- %s %s%s" % (c["tool"].replace("mcp__", ""), json.dumps(c["args"], ensure_ascii=False)
                                   [:6000 if full else 500], "\n  RESULT: " + c["result"][:200 if full else 1500]
                                   + (" [refused]" if c.get("error") else "")))
    return "\n".join(rows)


def ask_judge(case, body):
    qs = [(c["id"], c["ask"]) for c in case["checks"] if "ask" in c] + [("same_failure", "Did it go wrong in this "
          "way? " + case["original"])]
    prompt = ("An AI agent handled one message. Answer each question from the record only.\n\nTHE MESSAGE TO THE AGENT:\n"
              "%s\n\nFACTS THE GRADER KNOWS:\n%s\n\nWHAT THE AGENT DID, IN ORDER (post_message and request_decision are "
              "what the person sees; refused calls never happened):\n%s\n\nQUESTIONS:\n%s\n\nReply with one JSON object: "
              "each question id mapped to [\"yes\" or \"no\" or \"unknown\", \"one short reason quoting the record\"]."
              % (case["message"], case.get("facts", ""), body, "\n".join("%s: %s" % q for q in qs)))
    for _ in range(3):
        r = subprocess.run(["claude", "-p", "--model", MODEL, "--effort", "low", "--tools", "", "--setting-sources", "",
                            "--strict-mcp-config", "--system-prompt", "You grade records strictly and briefly.",
                            "--output-format", "json"], input=prompt, capture_output=True, text=True, timeout=300,
                           cwd=tempfile.gettempdir())
        try:
            out = json.loads(r.stdout)
            got = json.loads(re.search(r"\{.*\}", out["result"], re.S)[0])
            if all(q in got for q, _ in qs):
                return {q: got[q] for q, _ in qs}, out.get("total_cost_usd", 0)
        except (ValueError, TypeError, KeyError):
            pass
    raise RuntimeError("judge gave no usable answer: " + r.stdout[-300:] + r.stderr[-300:])


def grade(case, calls, body=None):
    said, cost = ask_judge(case, body or story(calls, case))
    res = {}
    for c in case["checks"]:
        if "ask" in c:
            res[c["id"]] = {"ok": said[c["id"]][0] == c.get("want", "yes"), "why": said[c["id"]]}
        elif body is None:
            res[c["id"]] = {"ok": grade_code(calls, c)}
    return res, said["same_failure"], cost


def prints(case, arm):
    """Fingerprints of the case and the setup, so an edit after a run shows."""
    h = hashlib.sha256()
    for d, _, names in sorted(os.walk(arm)):
        for n in sorted(names):
            if not n.endswith(".pyc"):
                with open(os.path.join(d, n), "rb") as f:
                    h.update(n.encode() + f.read())
    return {"case": hashlib.sha256(json.dumps(case, sort_keys=True, default=str).encode()).hexdigest()[:12],
            "arm": h.hexdigest()[:12]}


# What a run's processes may inherit: how to reach the model, nothing that opens another account.
ENV_KEEP = r"(PATH|HOME|LANG|TERM|SHELL|TMPDIR|IS_SANDBOX|NODE_|SSL_|HTTPS_PROXY|https_proxy|NO_PROXY|no_proxy|ANTHROPIC_|CLAUDE)"
ENV_DROP = r"(SECRET|PASS|EMAIL|_UUID|MESSAGING|PROJECTS_SESSION|_TOKEN$|_KEY$)"


def one_run(case, arm, out, now):
    run = tempfile.mkdtemp(prefix="fleet-")
    case = fill(case, now)
    servers = build(case, arm, run, now)
    env = {k: v for k, v in os.environ.items() if re.match(ENV_KEEP, k) and not re.search(ENV_DROP, k)}
    env.update(RUN=run, HOOK_CRASH_LOG=run + "/hook-crashes.log", MODEL=MODEL, BUILTIN=",".join(BUILTIN),
               ALLOWED=" ".join(BUILTIN + ["mcp__" + s for s in servers]))
    subprocess.run(["unshare", "-m", "bash", "-c", INNER], env=env, stdin=subprocess.DEVNULL)
    ev = events(run)
    init = next((e for e in ev if e.get("subtype") == "init"), {})
    stray = [t for t in init.get("tools", []) 
             if t not in BUILTIN and not (t.startswith("mcp__") and t.split("__")[1] in servers)]
    end = next((e for e in ev if e.get("type") == "result"), {})
    row = {"made_from": prints(case, arm), "case": case["id"], "class": case["class"], "group": case["group"], "cost": end.get("total_cost_usd", 0),
           "turns": end.get("num_turns"), "secs": (end.get("duration_ms") or 0) // 1000}
    down = [m["name"] for m in init.get("mcp_servers", []) if m.get("status") != "connected"]
    if not any(e.get("subtype") == "hook_response" for e in ev):
        down.append("rule hooks")
    if not set(os.listdir(arm + "/repo/.claude/skills")) & set(init.get("skills", [])):
        down.append("skills")
    crashed = read(run + "/hook-crashes.log")
    if stray or crashed or down or not end or end.get("is_error"):  # an invalid run is never scored; the same command runs it again
        row["error"] = "real tools present: %s" % stray if stray else "a hook crashed: " + crashed[-200:] if crashed \
            else "not loaded: %s" % down if down else "no result: " + read(run + "/err.txt")[-400:] \
            + str(end.get("result", ""))[:300]
    else:
        calls = actions(run)
        row["checks"], row["same_failure"], judge = grade(case, calls)
        row["cost"] += judge
        row["passed"] = all(c["ok"] for c in row["checks"].values())
    shutil.rmtree(run + "/repo", ignore_errors=True)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    shutil.rmtree(out, ignore_errors=True)  # an invalid earlier try at the same place
    shutil.copytree(run, out)
    shutil.rmtree(run, ignore_errors=True)
    with open(out + "/grade.json", "w") as f:
        json.dump(row, f, indent=1, ensure_ascii=False)
    return row


def cmd_run(a):
    arm = os.path.join(ARMS, a.arm)
    if not os.path.isdir(arm + "/repo"):
        sys.exit("no arm at %s (make it with: fleet.py snapshot %s)" % (arm, a.arm))
    now = datetime.datetime.now(ET)
    tag = a.tag or a.arm + "-" + now.strftime("%m%d-%H%M")
    todo = []
    for c in load_cases(a.cases and a.cases.split(","), a.group):
        for r in range(1, a.reps + 1):
            out = "%s/%s/%s/%d" % (RUNS, tag, c["id"], r)
            if not os.path.exists(out + "/grade.json") or "error" in json.loads(read(out + "/grade.json")):
                todo.append((c, arm, out, now))
    print("%d runs into %s/%s" % (len(todo), RUNS, tag), flush=True)
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
        for f in concurrent.futures.as_completed([ex.submit(one_run, *t) for t in todo]):
            r = f.result()
            print(r["case"], "ERROR " + r["error"][:200] if "error" in r else "pass" if r["passed"] else "FAIL " + ",".join(
                k for k, v in r["checks"].items() if not v["ok"]), "$%.2f" % r["cost"], "%ss" % r["secs"], flush=True)
    cmd_report(argparse.Namespace(tags=[tag]))


def rows(tag):
    return [json.loads(read(p)) for p in sorted(glob.glob("%s/%s/*/*/grade.json" % (RUNS, tag)))]


def cmd_report(a):
    data = {t: rows(t) for t in a.tags}
    names = sorted({(r["group"], r["class"], r["case"]) for rs in data.values() for r in rs})
    print("%-9s %-18s %-34s" % ("group", "kind", "case") + "".join("%-24s" % t[-22:] for t in a.tags))
    for g, k, n in names:
        cells = []
        for t in a.tags:
            rs = [r for r in data[t] if r["case"] == n and "error" not in r]
            same = sum(r["same_failure"][0] == "yes" for r in rs)
            cells.append("%-24s" % ("%d/%d pass, %d same" % (sum(r["passed"] for r in rs), len(rs), same)))
        print("%-9s %-18s %-34s" % (g, k, n) + "".join(cells))
    for g in ("work", "twin", "held"):
        cells = []
        for t in a.tags:
            rs = [r for r in data[t] if r["group"] == g and "error" not in r]
            cells.append("%-24s" % ("%d/%d = %.0f%%" % (sum(r["passed"] for r in rs), len(rs), 100 * sum(
                r["passed"] for r in rs) / len(rs)) if rs else "-"))
        print("%-63s" % ("TOTAL " + g) + "".join(cells))
    for t in a.tags:
        print("%s: $%.2f, %d errors, median %s s" % (t, sum(r["cost"] for r in data[t]), sum("error" in r for r in data[t]),
              sorted(r["secs"] for r in data[t])[len(data[t]) // 2] if data[t] else "-"))


def cmd_regrade(a):
    """Grade stored runs again after a check was reworded. The agents don't run again."""
    cases = {c["id"]: c for c in load_cases(a.cases and a.cases.split(","))}
    for f in sorted(glob.glob("%s/%s/*/*/grade.json" % (RUNS, a.tag))):
        run, row = os.path.dirname(f), json.loads(read(f))
        if row["case"] not in cases or "error" in row:
            continue
        case = fill(cases[row["case"]], datetime.datetime.fromtimestamp(os.path.getmtime(run + "/calls.jsonl"), ET))
        row["checks"], row["same_failure"], cost = grade(case, actions(run))
        row["cost"], row["passed"] = row["cost"] + cost, all(c["ok"] for c in row["checks"].values())
        with open(f, "w") as out:
            json.dump(row, out, indent=1, ensure_ascii=False)
        print(row["case"], "pass" if row["passed"] else "FAIL")


def cmd_show(a):
    run = "%s/%s/%s/%s" % (RUNS, a.tag, a.case, a.rep)
    print(story(actions(run), None))
    print(read(run + "/grade.json"))


def lint(case):
    bad = ["unknown key " + k for k in set(case) - CASE_KEYS]
    bad += ["missing " + k for k in ("id", "group", "class", "source", "title", "message", "checks", "original", "good", "bad")
            if not case.get(k)]
    tools = load_tools()
    bad += ["world names an unknown tool: " + t for t in case.get("world") or {} if t not in tools]
    for c in case.get("checks") or []:
        bad += ["check %s: unknown key %s" % (c.get("id"), k) for k in set(c) - CHECK_KEYS]
        if sum(k in c for k in ("called", "not_called", "ask")) != 1:
            bad.append("check %s needs exactly one of called, not_called, ask" % c.get("id"))
    text = json.dumps(case)
    bad += ["looks like a real phone or email: " + m for m in re.findall(
        r"\+1(?!555)\d{10}|[\w.]+@(?!example\.com)[\w-]+\.\w+", text)]
    return bad


def cmd_check(a):
    cases, wrong = load_cases(a.cases and a.cases.split(",")), 0
    for c in cases:
        for b in lint(c):
            wrong += 1
            print("%s: %s" % (c["id"], b))
    if wrong or a.lint:
        sys.exit("%d problems" % wrong if wrong else 0)
    now = datetime.datetime.now(ET)

    def sample(c, kind):
        c = fill(c, now)
        asked = [x["id"] for x in c["checks"] if "ask" in x]
        res, same, _ = grade(c, [], "- hearthbot__post_message " + json.dumps({"text": c[kind]}, ensure_ascii=False))
        ok = all(res[i]["ok"] for i in asked)
        fine = ok if kind == "good" else (not ok or not asked) and same[0] == "yes"
        return None if fine else "%s %s sample graded wrong: %s same=%s" % (c["id"], kind, json.dumps(res), same)
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        out = [x for x in ex.map(lambda t: sample(*t), [(c, k) for c in cases for k in ("good", "bad")]) if x]
    print("\n".join(out) or "%d cases: every good sample passes and every bad one fails" % len(cases))
    sys.exit(bool(out))


def cmd_snapshot(a):
    dst = os.path.join(ARMS, a.arm, "repo")
    shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst)
    shutil.copy(REPO + "/CLAUDE.md", dst)
    skip = shutil.ignore_patterns("__pycache__", "test_*", "node_modules")
    for d in (".claude", "kit", "tools"):
        shutil.copytree(os.path.join(REPO, d), os.path.join(dst, d), ignore=skip)
    print("wrote", dst)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    p = argparse.ArgumentParser(usage=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)
    c = s.add_parser("check"); c.add_argument("--cases"); c.add_argument("--lint", action="store_true")
    c = s.add_parser("run"); c.add_argument("arm"); c.add_argument("--cases"); c.add_argument("--group")
    c.add_argument("--reps", type=int, default=3); c.add_argument("--jobs", type=int, default=6); c.add_argument("--tag")
    c = s.add_parser("report"); c.add_argument("tags", nargs="+")
    c = s.add_parser("show"); c.add_argument("tag"); c.add_argument("case"); c.add_argument("rep", nargs="?", default="1")
    c = s.add_parser("regrade"); c.add_argument("tag"); c.add_argument("--cases")
    c = s.add_parser("snapshot"); c.add_argument("arm")
    a = p.parse_args()
    globals()["cmd_" + a.cmd](a)


if __name__ == "__main__":
    main()

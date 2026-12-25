#!/usr/bin/env python3
"""Data head + truth layer (Andy 14 Dec 2026: "n8n builds the numbers, the bot only judges" and "make sure there is a
data agent that makes sure all data is always up to date and correct and verified so that we can make sure all
decisions are being made on correct inputs").

The n8n inputs builder (workflow SZo0v2n9LVC5BxlH, hourly at :11) pulls the tracker, Callix, live Meta and Swarm HQ and
writes one record per head: {head, stamp, built_at, numbers_json}, stamp = sha256(numbers_json). A head never types
numbers: it fetches its record with this script, adds only judgment context, runs its rules script on the result,
and hook H4 refuses its cards, Meta writes and wrap-up when the verdict's inputs don't hash to a stamp the builder
issued.

  DH-STAMP    a record whose sha256(numbers_json) differs from its stamp is refused.
  DH-INPUTS   inputs.json = the record's numbers + "_stamp" + only that head's CONTEXT keys; a context key that would
              overwrite a builder number is refused, and any builder number that differs from the record fails.
  DH-LIVE     the verdict's inputs_stamp must be one of the builder's recent stamps for that head (last 30 runs) and,
              in hook H4, the record's date must be the run's ET date (DH-DATE).
  DH-FRESH    spend and cash older than 26h, bookings older than 6h, or a failed source = not verified (builder).
  DH-CASH / DH-SPEND / DH-BOOK / DH-UNLINK / DH-UNKNOWN / DH-HEALTH / DH-PENDING / DH-CLOSE / DH-BACKOUT   builder
              issues (see the n8n node; DH-BACKOUT = backed-out summary missing/stale, node "Add backed-out"). The close record (Close head, CR-* in the node) is the fourth head.
  DH-ROUTE    each issue is a FIX (the Data head fixes it under the standing approval: backup first, rollback named,
              test after) or a TASK to its owner in Swarm HQ (Jay, Nathan, Louis or Andy), never both; open tasks are
              not re-created.
  DH-SCORE    data-health score = 100 - 15 per high, 5 per medium, 2 per low issue (floor 0); verified only when
              spend, bookings, cash and Meta status are all "verified" and no high issue is open. The score goes on
              the Swarm (n8n) tracker tab, the scoreboard and the CEO letter.

Usage:
  data_head.py fetch <head> <run_dir>                    fetch the latest record (ads|show|data|close), verify, save record.json
  data_head.py inputs <run_dir> [context.json]          write inputs.json from record.json + allowed context
  data_head.py verify <run_dir>                          exit 0 only if record, inputs and stamp all agree
  data_head.py check <run_dir> [verdict.json]           Data head verdict from the data record (+ context in inputs)
  data_head.py stamp <file>                              sha256 of a file's bytes (numbers_json)
"""
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import swarm  # noqa: E402

ENDPOINT = "/mnt/project-files/swarm/data-head/endpoint.json"  # {"url": ...}: the builder's record endpoint, not in this public repo
HEADS = ("ads", "show", "data", "close")
CONTEXT = {
    "ads": {"exceptions", "pending_card", "alarm_pending", "inbound", "changes", "other_cash_mtd", "open_cards"},
    "show": {"open_cards", "pending_card", "inbound", "changes"},
    "data": {"open_cards", "inbound", "changes", "callix_health", "traced", "fixed"},
    # Close head judgment only (CH-TRUTH): ledger grades + rubric keyed by call_id; calls/cash/recorded come from n8n.
    # "rules" = the Sales rules in force list (CH-RULES, rules.json), never a builder number.
    "close": {"grades", "rubric_score", "open_decisions", "inbound", "open_cards", "pending_card", "kpi_history",
              "changes", "show_rate_30d", "cpbc_30d", "cash_per_deal_fallback", "rules"},
}
FRESH_KEYS = ("spend", "bookings", "cash", "meta_status")
PENALTY = {"high": 15, "medium": 5, "low": 2}
# DH-WAIVE: Callix health warnings an owner ruled are not data problems. (lowercase regex, decision). They go to
# verdict.waived, never cost health points and never make a card. Hide them in Callix Setup Health too when a Mac
# browser is free; until then the head still reads them by MCP.
WAIVED = [
    ("1on1 w/ louis band", "Andy 15 Dec 2026: 1on1 with Louis Band is a client-success (backend) call, not a sales "
                           "booking; nothing to map."),
    (r"^(?=.*notetaker)(?!.*\blouis\b).*\bjay\b", "Andy 15 Dec 2026: Jay's calls are recorded by Fathom and mapped from there; "
                                     "turn the Callix notetaker off for Jay."),
]
# DH-ROUTE: (rule, text regex) -> (route, owner, how). First match wins; owners are people in Swarm HQ.
ROUTES = [
    ("DH-HEALTH", r"(?=.*notetaker).*\blouis\b", "task", "louis", "Let the Callix notetaker into your calls (it was "
                                                                  "turned away in the waiting room) so calls are "
                                                                  "recorded and scored."),
    ("DH-HEALTH", "notetaker", "task", "andy", "The Callix notetaker can't get into the calls named here: say who lets "
                                               "it in, or that they are recorded elsewhere."),
    ("DH-HEALTH", "stopped", "fix", "data-head", "Restart the stopped webhook/automation (backup first, rollback "
                                                 "named, test one event)."),
    ("DH-HEALTH", "calendly", "task", "andy", "Map the unmapped Calendly event type in Callix (Settings > Calendly) "
                                              "so those bookings count."),
    ("DH-HEALTH", "", "task", "andy", "Callix health warning needs an owner decision."),
    ("DH-PENDING", "", "task", "jay", "Mark the outcome of past calls with no outcome in the tracker."),
    ("DH-UNLINK", "", "fix", "data-head", "Link the payment to its prospect (name match via GHL/Callix journey); if "
                                          "no single match, task Louis to name the buyer."),
    ("DH-CASH", "", "fix", "data-head", "Find why tracker cash lags Callix (payment not linked to a booking row, "
                                        "tracker sync col M); fix the sync or link, then re-run the builder."),
    ("DH-SPEND", "", "fix", "data-head", "Re-run the tracker spend pull (taBGmTFEracF7Svw) and compare the window; "
                                         "fix the pull if it still differs."),
    ("DH-BOOK", "", "fix", "data-head", "Compare Callix bookers with tracker rows; add missing rows via the tracker "
                                        "sync (GQvBxNetZZm9cLi0)."),
    ("DH-UNKNOWN", "", "fix", "data-head", "Trace each unknown-source booking by landing URL / Callix journey and set "
                                           "its source; note the ones that can't be traced."),
    ("DH-FRESH", "", "fix", "data-head", "Re-run the stale source's sync and confirm the builder reads it fresh."),
    ("DH-BACKOUT", "", "fix", "data-head", "Open n8n irU4rRi1CSwNNRJq executions: fix the failing read (Calendly PAT, "
                                           "Project Blue key, GHL token) or re-run it, then re-run the builder."),
    ("DH-CLOSE", "tracker cash", "fix", "data-head", "Find the Callix payment for each $2K+ tracker cash row (link it to "
                                                     "the prospect, UNLINK flow) or correct the tracker cash."),
    ("DH-CLOSE", "", "fix", "data-head", "Fix the close record source: Callix calls/payments read, or prospects whose "
                                         "email differs from the tracker (add the alias email in Callix)."),
]


def stamp_of(numbers_json):
    return hashlib.sha256(numbers_json.encode("utf-8")).hexdigest()


def verify_record(rec, head=None):
    """DH-STAMP: problems with a builder record (empty list = good)."""
    probs = []
    for k in ("head", "stamp", "numbers_json"):
        if not rec.get(k):
            probs.append(f"record has no {k}")
    if probs:
        return probs
    if head and rec["head"] != head:
        probs.append(f"record is for {rec['head']}, not {head}")
    if stamp_of(rec["numbers_json"]) != rec["stamp"]:
        probs.append("DH-STAMP: sha256(numbers_json) does not match the stamp; the numbers were changed")
    return probs


def make_inputs(rec, context=None):
    """DH-INPUTS: the head's inputs = builder numbers + allowed context + _stamp. Raises ValueError on a bad key."""
    probs = verify_record(rec)
    if probs:
        raise ValueError("; ".join(probs))
    numbers = json.loads(rec["numbers_json"])
    allowed = CONTEXT.get(rec["head"], set())
    out = dict(numbers)
    for k, v in (context or {}).items():
        if k not in allowed:
            raise ValueError(f"DH-INPUTS: {k!r} is not a {rec['head']} context key (allowed: {sorted(allowed)}); "
                             "numbers come from the builder only")
        if k in numbers:
            raise ValueError(f"DH-INPUTS: {k!r} would overwrite a builder number")
        out[k] = v
    out["_stamp"], out["_built_at"], out["_head"] = rec["stamp"], rec.get("built_at"), rec["head"]
    return out


def check_inputs(inputs, rec):
    """Problems if inputs.json is not exactly the record's numbers plus allowed context."""
    probs = verify_record(rec)
    if probs:
        return probs
    if inputs.get("_stamp") != rec["stamp"]:
        probs.append("DH-INPUTS: inputs._stamp is not the record's stamp")
    if inputs.get("_head") != rec["head"] or inputs.get("_built_at") != rec.get("built_at"):
        probs.append("DH-INPUTS: inputs._head or _built_at is not the record's")
    numbers = json.loads(rec["numbers_json"])
    allowed = CONTEXT.get(rec["head"], set())
    for k, v in numbers.items():
        if inputs.get(k, "\0missing") != v:
            probs.append(f"DH-INPUTS: {k} differs from the builder record")
    extra = [k for k in inputs if k not in numbers and k not in allowed and k not in ("_stamp", "_built_at", "_head")]
    if extra:
        probs.append(f"DH-INPUTS: keys not from the builder or allowed context: {sorted(extra)}")
    return probs


def config():
    url = os.environ.get("SWARM_INPUTS_URL")
    if not url:
        with open(ENDPOINT) as f:
            url = json.load(f)["url"]
    return url


def fetch(head, timeout=20, opener=None):
    """Latest record for head from the builder's webhook: {head, stamp, built_at, numbers_json, recent: [stamps]}."""
    url = config()
    q = urllib.parse.urlencode({"head": head})
    req = urllib.request.Request(url + ("&" if "?" in url else "?") + q, headers={"User-Agent": "bg-swarm"})
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        rec = json.loads(r.read().decode("utf-8"))
    if not rec.get("stamp"):  # the builder answers {"error": ...} when its store is empty: same as down
        raise ValueError(rec.get("error") or "the builder's answer has no stamp")
    return rec


def live_problems(verdict, head, fetcher=None):
    """DH-LIVE: the verdict's inputs_stamp must be a recent builder stamp. (problems, reachable)."""
    stamp = verdict.get("inputs_stamp")
    if not stamp:
        return ["DH-LIVE: the verdict has no inputs_stamp (run data_head.py fetch + inputs, then the head's check)"], True
    try:
        rec = (fetcher or fetch)(head)
    except Exception as e:  # network or config: the caller decides what still passes
        return [f"DH-LIVE: builder not reachable ({type(e).__name__})"], False
    recent = set(rec.get("recent") or []) | {rec.get("stamp")}
    if stamp not in recent:
        return [f"DH-LIVE: inputs_stamp {stamp[:12]} is not one of the builder's last stamps for {head}"], True
    return [], True


def waiver(text):
    """DH-WAIVE: the owner decision that waives this Callix health warning, or None."""
    low = str(text).lower().replace("\u2019", "'")
    for pat, why in WAIVED:
        if re.search(pat, low):
            return why
    return None


def route(issue):
    """DH-ROUTE: (route, owner, how) for one issue."""
    text = issue.get("text", "").lower()
    for rule, pat, rt, owner, how in ROUTES:
        if issue.get("rule") == rule and re.search(pat, text):
            return rt, owner, how
    return "fix", "data-head", "Investigate and fix at the source."


def score(issues):
    return max(0, 100 - sum(PENALTY.get(i.get("severity"), 0) for i in issues))


def decide(inp):
    """Data head verdict from the data record (inputs.json for head 'data')."""
    date = inp["date"]
    issues = list(inp.get("issues", []))
    waived = []
    for h in inp.get("callix_health") or []:  # the builder can't read Callix health; the head reads it by MCP
        why = waiver(str(h))
        if why:
            waived.append({"text": "Callix health: " + str(h)[:160], "why": why})
            continue
        issues.append({"rule": "DH-HEALTH", "severity": "medium", "text": "Callix health: " + str(h)[:160],
                       "owner": "data-head"})
    fixed = {str(x) for x in inp.get("fixed", [])}
    fixes, tasks, wanted = [], [], []
    for i in issues:
        rt, owner, how = route(i)
        item = {"rule": i["rule"], "severity": i.get("severity"), "text": i["text"], "owner": owner, "how": how}
        if rt == "fix":
            item["done"] = i["text"] in fixed
            fixes.append(item)
        else:
            # counts left out, so 2 pending calls and 3 are one task; numbers in a quoted name ("30 Min Call") stay
            same = re.sub(r'("[^"]*")|\b\d[\d,.]*(?!\w)', lambda m: m[1] or "#", i["text"])
            key = "data-" + i["rule"].lower() + "-" + hashlib.sha1(same.encode()).hexdigest()[:6]
            name = f"[Data→{owner.title()}] {key}: {how} ({i['text'][:120]})"
            tasks.append(dict(item, key=key, name=name))
            wanted.append({"key": key, "name": name, "owner": owner})
    new = swarm.new_cards(wanted, inp.get("open_cards", []))
    health = score(issues)
    fresh = inp.get("freshness") or {}
    verified = all(fresh.get(k) == "verified" for k in FRESH_KEYS) and not any(
        i.get("severity") == "high" for i in issues)
    return {
        "date": date, "head": "data-head", "run_card": f"[Data run {date}]", "inputs_stamp": inp.get("_stamp"),
        "health": health, "verified": verified, "freshness": fresh,
        "fixes": fixes, "tasks": tasks, "hq_cards": new, "waived": waived,
        "must_answer": [str(c["gid"]) for c in inp.get("inbound", [])],
        "memory_pages": [swarm.MEMORY.get("data-head", ""), swarm.MEMORY["shared"]],
        "research_required": [],
        "card_allowed": False,
        "status_line": f"Data health {health}/100, " + ("verified" if verified else "NOT verified") + ": "
                       + ", ".join(f"{k} {fresh.get(k, '?')}" for k in FRESH_KEYS),
        **swarm.onboarding("data-head"),
    }


def load(path):
    with open(path) as f:
        return json.load(f)


def save(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "fetch" and len(argv) == 4 and argv[2] in HEADS:
        rec = fetch(argv[2])
        probs = verify_record(rec, argv[2])
        if probs:
            print("\n".join(probs))
            return 1
        save(os.path.join(argv[3], "record.json"), rec)
        print(f"record {rec['head']} {rec['stamp'][:12]} built {rec.get('built_at')}")
        return 0
    if cmd == "inputs" and len(argv) in (3, 4):
        rec = load(os.path.join(argv[2], "record.json"))
        try:
            inputs = make_inputs(rec, load(argv[3]) if len(argv) == 4 else None)
        except ValueError as e:
            print(e)
            return 1
        save(os.path.join(argv[2], "inputs.json"), inputs)
        print(os.path.join(argv[2], "inputs.json"))
        return 0
    if cmd == "verify" and len(argv) == 3:
        probs = check_inputs(load(os.path.join(argv[2], "inputs.json")), load(os.path.join(argv[2], "record.json")))
        print("\n".join(probs) or "ok")
        return 1 if probs else 0
    if cmd == "check" and len(argv) in (3, 4):
        rec = load(os.path.join(argv[2], "record.json"))
        inputs_path = os.path.join(argv[2], "inputs.json")
        inputs = load(inputs_path) if os.path.exists(inputs_path) else make_inputs(rec)
        probs = check_inputs(inputs, rec)
        if probs:
            print("\n".join(probs))
            return 1
        v = decide(inputs)
        if len(argv) == 4:
            save(argv[3], v)
        print(json.dumps(v, indent=1))
        return 0
    if cmd == "stamp" and len(argv) == 3:
        with open(argv[2], encoding="utf-8") as f:
            print(stamp_of(f.read()))
        return 0
    print(__doc__.split("Usage:")[1].strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

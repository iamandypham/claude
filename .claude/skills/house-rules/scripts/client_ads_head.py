#!/usr/bin/env python3
"""Client ads head: one daily head for the ad accounts of our clients (Andy 24 Dec 2026: "Can we have an ads head for
two clients"). Our own ads stay with ads_head.py. The numbers a client is judged by (approved daily spend, stop
lines, winner line) live in rules.json next to the runs, each with Andy's words as its source, never in this public repo.

  CA-FRESH    a client gets a verdict only on fresh data: tracker updated within its max age, ad status read today, last
              read not failed. Otherwise the client is on hold: no ask, no winner, no watch, one line saying why.
  CA-CROSS    ad rows must add up to the tracker's own total (within 3% or $15), and so must the newest 14 days against its
              "14 Days" row (today included). If not: hold.
              A missing or negative number holds the client too.
  CA-STOP     a live ad at or over its stop line with 0 results = ask Andy to turn it off. The first stop entry that
              matches the ad (set ids, then platform, then any) decides. No matching entry = never an ask, only a
              watch line, because no rule was approved for it.
  CA-NEAR     80% of the stop line with 0 results = watch.
  CA-COST     a group of sets Andy gave a cost line, over it once its start date is reached = ask.
  CA-WIN      results at or over the winner minimum at or under the winner cost = winner. Reported, never a raise.
  CA-SPEND    last 3 complete days average over 110% of the approved daily spend, or live set budgets add up to more
              than it = ask, with the account total.
  CA-DARK     yesterday under 25% of the approved spend with live ads = urgent. CA-ACCOUNT: account not active = urgent.
  CA-STATUS   an ad newly rejected or with issues since the last run, or newly approved = told once.
  CA-DECIDED  a finding Andy already answered, or was already asked, is listed under "known" and never asked again
              until that entry's end date.
  CA-ASK      the head never changes an ad by itself: no auto-pause on client accounts. gate passes only an "off" on ids
              in today's asks, or asked earlier and still under "known"; budgets, launches and edits never pass. Hook H11
              holds cards and Meta writes to this.
  CA-VOLUME   the report leads with cash, then shows, then results over 7 complete days against the 7 before (volume
              first, Andy 19 Dec); cost per result is context.

Usage:
  client_ads_head.py meta-ads <n8n attrsplit run.json> <n8n adstate run.json>   Meta rows as inputs.json "ads" (JSON)
  client_ads_head.py check <inputs.json> <rules.json> <verdict.json> [previous verdict.json]
  client_ads_head.py gate <verdict.json> off <ad id> [...]                      exit 0 only if every id was asked about
"""
import datetime as dt
import json
import math
import sys

NEAR = 0.8
OVER = 1.10
DARK = 0.25
SUM_PCT, SUM_USD = 0.03, 15.0
BAD = {"DISAPPROVED", "WITH_ISSUES"}
REVIEW = {"IN_PROCESS", "PENDING_REVIEW"}
MATCH = ("set_ids", "platform")
ASK_RULES = ("CA-STOP", "CA-COST", "CA-SPEND")


def money(x):
    return f"${x:,.0f}" if abs(x) >= 100 or x == int(x) else f"${x:,.2f}"


def plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def when(s):
    t = dt.datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError(f"time without a zone: {s}")
    return t


def adds_up(parts, total):
    return abs(sum(parts) - total) <= max(SUM_PCT * abs(total), SUM_USD)


def bad_number(x):
    return isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0


def holds(c, r, now):
    """CA-FRESH and CA-CROSS: every reason this client can't be judged now."""
    out = []
    if c.get("read_failed"):
        out.append("the tracker's last Meta read failed")
    try:
        age = (now - when(c["data_updated_at"])).total_seconds() / 3600
        if age > r["max_age_h"]:
            out.append(f"tracker is {age:.0f} hours old")
        elif age < -0.25:
            out.append("tracker update time is in the future")
    except (KeyError, TypeError, ValueError):
        out.append("no tracker update time")
    try:
        if when(c["status_read_at"]).astimezone(now.tzinfo).date() != now.date():
            out.append("ad status not read today")
    except (KeyError, TypeError, ValueError):
        out.append("ad status not read today")
    ads, days = c.get("ads") or [], c.get("days") or []
    if not ads:
        out.append("no ads read")
    if len(days) < 4:
        out.append("fewer than 4 days read")
    if any(bad_number(a.get(k)) for a in ads for k in ("spend", "results")) or \
            any(bad_number(d.get("spend")) for d in days):
        return out + ["a spend or result number is missing"]
    full = sorted((d for d in days if d["date"] < now.date().isoformat()), key=lambda d: d["date"])[-14:]
    if any(bad_number(d.get(k)) for d in full for k in (("shows", "results") if r.get("has_shows") else ("results",))) or \
            any(not isinstance(d.get("cash"), (int, float)) for d in full):  # a refund day can be below zero
        out.append("a cash, show or result number is missing in the last 14 full days")
    totals = {**{a.get("platform", "meta"): None for a in ads}, **(c.get("ad_totals") or {})}
    for part, name in ((totals, "ads"), ({"days": c.get("days_total")}, "days")):
        for key, total in part.items():
            if total is None:
                if name == "ads":
                    out.append(f"no {key} total to check the ads against")
                continue
            rows = sorted(days, key=lambda d: d["date"])[-14:] if name == "days" else [a for a in ads if a.get("platform", "meta") == key]
            got = [x["spend"] for x in rows]
            if not adds_up(got, total):
                out.append(f"{key if name == 'ads' else 'daily'} rows add up to {money(sum(got))}, tracker says {money(total)}")
    if not c.get("ad_totals"):
        out.append("no total to check the ads against")
    return out


def cost(ads):
    """Cost per result; with no result yet, what was spent so far."""
    return sum(a["spend"] for a in ads) / max(sum(a["results"] for a in ads), 1)


def spent(ads, unit):
    res = sum(a["results"] for a in ads)
    return f"{money(sum(a['spend'] for a in ads))}, {plural(res, unit)}" + (f", {money(cost(ads))} each" if res else "")


def stop_line(ad, r):
    """The first approved stop entry that fits this ad, most specific kind first. None = no rule approved."""
    def fits(s):
        return all(k not in s or (ad.get("set_id") in s[k] if k == "set_ids" else ad.get("platform", "meta") == s[k])
                   for k in MATCH)
    for kind in ("set_ids", "platform", None):
        for s in r.get("stop", []):
            if fits(s) and (kind in s if kind else not any(k in s for k in MATCH)):
                return s["line"]
    return None


def decided(client, rule, ids, decisions, today):
    """CA-DECIDED: the entry that already covers this finding, or None. Every id must be covered."""
    left = set(ids)
    hit = None
    for d in decisions:
        if d["client"] != client or d["rule"] != rule or (d.get("until") and today > dt.date.fromisoformat(d["until"])):
            continue
        whole = d["ids"] == "*" or not (ids or d["ids"])
        cover = left if whole else left & set(d["ids"])
        if cover or whole:
            hit = hit or d
            left -= cover
            if not left:
                return hit
    return None


def week(days, today, back):
    """Totals for 7 complete days; back=0 is the week ending yesterday. None when a day is missing."""
    want = {(today - dt.timedelta(days=i + 1 + 7 * back)).isoformat() for i in range(7)}
    rows = [d for d in days if d["date"] in want]
    if len(rows) != 7:
        return None
    return {k: round(sum(d.get(k) or 0 for d in rows), 2) for k in ("spend", "cash", "shows", "results")}


def judge(name, c, r, decisions, now, prev):
    today = now.date()
    label, unit = r["label"], r["result"]
    v = {"state": "ok", "hold": holds(c, r, now), "asks": [], "watch": [], "winners": [], "known": [], "tell": [],
         "urgent": [], "statuses": {a["id"]: a["status"] for a in c.get("ads") or [] if a.get("id") and a.get("status")}}
    if v["hold"]:
        v["state"] = "hold"
        v["statuses"] = (prev or {}).get("statuses", {})
        v["report"] = f"{label}: no call today, {'; '.join(v['hold'])}."
        return v

    def known(rule, ids, line):
        d = decided(name, rule, ids, decisions, today)
        if d:
            v["known"].append({"rule": rule, "ids": ids, "line": line, "status": d["status"], "why": d["why"]})
        return d

    def finding(rule, ids, line, question):
        if not known(rule, ids, line):
            v["asks"].append({"client": name, "rule": rule, "ids": ids, "line": line, "question": question,
                              "notes": [r["notes"][i] for i in ids if i in r.get("notes", {})]})

    live = [a for a in c["ads"] if a.get("status") == "ACTIVE"]
    win = r.get("winner")
    stops = []
    for a in live:
        said = f"{a['name']}: {money(a['spend'])}, {plural(a['results'], unit)}"
        line = stop_line(a, r)
        if a["results"] == 0:
            if line is None:
                lowest = min((s["line"] for s in r.get("stop", [])), default=math.inf)
                if a["spend"] >= lowest:
                    v["watch"].append({"id": a["id"], "rule": "CA-STOP", "line": f"{said}. No stop rule covers it."})
            elif a["spend"] >= line:
                stops.append((a, f"{said}, stop line {money(line)}"))
            elif a["spend"] >= NEAR * line:
                v["watch"].append({"id": a["id"], "rule": "CA-NEAR", "line": f"{said}, {money(line - a['spend'])} from its {money(line)} stop line"})
        elif win and a["results"] >= win["min_results"] and a["spend"] / a["results"] <= win["max_cost"]:
            v["winners"].append({"id": a["id"], "name": a["name"], "results": a["results"],
                                 "cost": round(a["spend"] / a["results"], 2)})
    open_stops = [(a, line) for a, line in stops if not known("CA-STOP", [a["id"]], line)]
    if open_stops:
        n = len(open_stops)
        finding("CA-STOP", [a["id"] for a, _ in open_stops], "; ".join(x for _, x in open_stops),
                f"[Client ads] Turn off {n} {label} ad{'s' if n > 1 else ''} past the stop line?")
    for g in r.get("cost_limit", []):
        rows = [a for a in live if a.get("set_id") in g["set_ids"]]
        line = f"{g['name']}: {spent(rows, unit)}"
        if cost(rows) > g["max_cost"] and today >= dt.date.fromisoformat(g["from"]):
            still = [a for a in rows if not known("CA-COST", [a["id"]], f"{line}, limit {money(g['max_cost'])}")]
            if cost(still) > g["max_cost"]:
                rest = "the rest of " if len(still) < len(rows) else ""
                finding("CA-COST", [a["id"] for a in still], f"{rest}{g['name']}: {spent(still, unit)}, limit {money(g['max_cost'])}",
                        f"[Client ads] Turn off {rest}{label}'s {g['name']}?")
        elif cost(rows) > g["max_cost"]:
            v["watch"].append({"id": g["name"], "rule": "CA-COST", "line": f"{line}, limit {money(g['max_cost'])} from {g['from']}"})
    v["winners"].sort(key=lambda w: (-w["results"], w["cost"], w["id"]))

    days = sorted(c["days"], key=lambda d: d["date"])
    done = [d for d in days if d["date"] < today.isoformat()]
    cap = r["daily_approved"]
    last3 = done[-3:]
    avg = sum(d["spend"] for d in last3) / len(last3) if last3 else 0
    budget = c.get("live_budget")
    if last3 and avg > OVER * cap:
        finding("CA-SPEND", [], f"account spent {money(avg)} a day over the last {len(last3)} full days, approved {money(cap)}",
                f"[Client ads] Trim {label}'s budgets back to {money(cap)} a day?")
    elif budget is not None and budget > cap:
        finding("CA-SPEND", [], f"live budgets add up to {money(budget)} a day, approved {money(cap)}",
                f"[Client ads] Trim {label}'s budgets back to {money(cap)} a day?")
    yday = [d for d in done if d["date"] == (today - dt.timedelta(days=1)).isoformat()]
    if yday and live and yday[0]["spend"] < DARK * cap:
        v["urgent"].append({"rule": "CA-DARK", "line": f"{label}'s ads spent only {money(yday[0]['spend'])} yesterday, approved {money(cap)}"})
    if c.get("account_active") is False:
        v["urgent"].append({"rule": "CA-ACCOUNT", "line": f"{label}'s ad account is not active in Meta"})
    old = (prev or {}).get("statuses", {})
    for a in c["ads"]:
        was, st = old.get(a.get("id")), a.get("status")
        if old and was != st and st in BAD:
            v["tell"].append({"rule": "CA-STATUS", "id": a["id"], "line": f"Meta {'rejected' if st == 'DISAPPROVED' else 'flagged'} {a['name']}"})
        elif was in REVIEW | BAD and st == "ACTIVE":
            v["tell"].append({"rule": "CA-STATUS", "id": a["id"], "line": f"Meta approved {a['name']}"})

    now7, before7 = week(days, today, 0), week(days, today, 1)
    v["volume"] = {"last_7": now7, "before_7": before7, "avg_spend_3d": round(avg, 2), "approved": cap}
    v["report"] = report(label, unit, r, now7, before7, today, v)
    return v


def report(label, unit, r, now7, before7, today, v):
    if not now7:
        out = f"{label}: 7 full days not read yet."
    else:
        def was(k, f):
            return f" (was {f(before7[k])})" if before7 else ""
        a, b = today - dt.timedelta(days=7), today - dt.timedelta(days=1)
        bits = [f"{money(now7['cash'])} cash{was('cash', money)}"]
        if r.get("has_shows"):
            bits.append(f"{now7['shows']:.0f} calls showed{was('shows', lambda x: f'{x:.0f}')}")
        bits.append(f"{now7['results']:.0f} {unit}s{was('results', lambda x: f'{x:.0f}')}")
        bits.append(f"{money(now7['spend'])} spent{was('spend', money)}")
        out = f"{label}, {a.day} {a:%b} to {b.day} {b:%b}: " + ", ".join(bits) + "."
    if v["winners"]:
        w = v["winners"][0]
        out += f" Most {unit}s: {w['name']}, {w['results']} at {money(w['cost'])} each."
        low = min(v["winners"], key=lambda w: (w["cost"], w["id"]))
        if low is not w:
            out += f" Cheapest: {low['name']}, {low['results']} at {money(low['cost'])} each."
    for k in ("urgent", "asks", "tell", "watch"):
        for x in v[k]:
            out += f" {'Needs Andy: ' if k == 'asks' else ''}{x['line'][:1].upper() + x['line'][1:]}."
    return out.replace("..", ".")


def check(inputs, rules, prev=None):
    now = when(inputs["now"])
    for d in rules.get("decisions", []):
        if d["rule"] not in ASK_RULES:
            raise ValueError(f"rules.json: a decision for {d['client']} has rule {d['rule']!r}; write one entry per rule: {ASK_RULES}")
    out = {"date": now.date().isoformat(), "clients": {}}
    for name, r in rules["clients"].items():
        old = ((prev or {}).get("clients") or {}).get(name)
        out["clients"][name] = judge(name, inputs["clients"].get(name) or {}, r, rules.get("decisions", []), now, old)
    out["asks"] = [a for v in out["clients"].values() for a in v["asks"]]
    out["urgent"] = [u for v in out["clients"].values() for u in v["urgent"]]
    out["message_andy"] = bool(out["asks"] or out["urgent"])
    return out


def waiting(verdict):
    return [k for v in verdict.get("clients", {}).values() for k in v["known"] if k["status"] == "asked"]


def gate(verdict, action, ids):
    """CA-ASK: only turning off ads that today's asks name, or that wait on an earlier ask and still break the rule today.
    Everything else on a client account is refused."""
    allowed = {i for a in verdict.get("asks", []) + waiting(verdict) if a["rule"] in ("CA-STOP", "CA-COST") for i in a["ids"]}
    return action == "off" and bool(ids) and set(ids) <= allowed


def rows_of(blob):
    """Rows from an n8n run export (node Flatten), or a plain list."""
    if isinstance(blob, list):
        return blob
    main = blob["data"]["resultData"]["runData"]["Flatten"][0]["data"]["main"][0]
    return [i["json"] for i in main]


def meta_ads(split, state):
    """attrsplit rows (no ad id) joined to adstate by set and name. Purchases = 7-day click. Not in adstate = not live."""
    known = {(s["adset_id"], s["name"]): s for s in state}
    if len(known) != len(state):
        raise ValueError("two live ads share a name in one ad set: ids can't be matched")
    out, seen = [], set()
    for x in split:
        key = (x["sid"], x["ad"])
        s = known.get(key)
        if s and key in seen:
            raise ValueError("two ads share a live ad's name in its ad set: spend can't be matched")
        seen.add(key)
        buys = [p for p in x.get("purchases") or [] if p["action_type"] == "purchase"]
        out.append({"id": s["id"] if s else f"off:{x['sid']}:{x['ad']}", "name": x["ad"], "set_id": x["sid"], "platform": "meta",
                    "status": s["effective_status"] if s else "NOT_LIVE", "spend": round(float(x["sp"]), 2),
                    "results": sum(int(float(p.get("7d_click") or 0)) for p in buys)})
    for key, s in known.items():
        if key not in seen:
            out.append({"id": s["id"], "name": s["name"], "set_id": s["adset_id"], "platform": "meta",
                        "status": s["effective_status"], "spend": 0.0, "results": 0})
    return out


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv):
    if len(argv) == 4 and argv[1] == "meta-ads":
        print(json.dumps(meta_ads(rows_of(load(argv[2])), rows_of(load(argv[3]))), indent=1))
        return 0
    if len(argv) in (5, 6) and argv[1] == "check":
        v = check(load(argv[2]), load(argv[3]), load(argv[5]) if len(argv) == 6 else None)
        with open(argv[4], "w", encoding="utf-8") as f:
            json.dump(v, f, indent=1)
        print(json.dumps(v, indent=1))
        return 0
    if len(argv) >= 5 and argv[1] == "gate":
        ok = gate(load(argv[2]), argv[3], argv[4:])
        print("allowed" if ok else "CA-ASK: not in today's asks")
        return 0 if ok else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

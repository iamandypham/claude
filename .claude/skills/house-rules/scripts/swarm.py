#!/usr/bin/env python3
"""Agent swarm rules shared by every head (Andy 14 Dec 2026: heads "should be able to assign each other tasks";
"get cost per booked call under 250 while keeping show rate above 60%"; work visible live).

  SW-JOINT    joint goal: account CPBC at or under $250 AND show rate at or over 60%. If either misses (or show rate
              is unknown), Ads + Show get ONE joint audit card per ISO week in Swarm HQ "Joint audits": is it the ads,
              the messaging or the backend?
  SW-CARD     a hand-off card is named "[From→To] <key>: <ask>". One open card per key: never post a key that is
              already open.
  SW-ANSWER   a head run answers (comments on) every open HQ card in its own column before it finishes (hook H2).
  SW-RUNCARD  every head run posts one "[<Head> run YYYY-MM-DD]" card in its column (hook H2).
  SW-GATE     a card or comment is never Andy's approval. Work inside the standing approvals (analysis, drafts,
              HQ hand-offs, backed-up automation fixes) never waits for Andy; gated asks (spend/ad changes, lead or
              client messages, Discord, deletions) go into ONE morning card per head (Andy 14 Dec: "remove me from
              the loop as much as possible so that it doesn't just get stuck overnight").
  SW-KPI      each head's targets (KPIS below; Goals Board bOg43ADT60B8E6, Ad Rules v1). North star for marketing:
              cash ROAS (cash collected / total ad spend, month to date, Master Ads Tracker) of 3x or more (Andy 14 Dec).
  SW-ROAS     roas_status: behind when MTD cash ROAS is under 3.0; says how much cash 3x needs at today's spend.
  SW-STUCK    a head must research before proposing when its KPI missed target on the last 3 runs, or a change
              made 7+ days ago did not move its KPI the right way, or it has no move: identify the exact constraint,
              then ask Jeremy AI and study at least one outside source that fits our business type (DFY growth
              agency for trading educators, high-ticket calls): YouTube transcripts from Hormozi, Ravi Abuvala,
              Jeremy Haynes, Cole Gordon or anyone else on point (Andy 14 Dec), and log the sources (hook H2).
  SW-MEMORY   every head reads its Slite memory page and the shared tried-fixes page before deciding and appends
              one line after (MEMORY below; hook H2). A fix logged as failed is not proposed again without saying
              what is different.

Usage: swarm.py joint <cpbc> <show_rate|none> <YYYY-MM-DD>
"""
import datetime as dt
import math
import sys

HQ_PROJECT = "1221449606297430"
SECTIONS = {"ads-head": "1221449518265876", "show-head": "1221449350690402", "close-head": "1221449518256016",
            "cash-head": "1221449606328488", "joint": "1221449477814355", "done": "1221449405989684"}
LABEL = {"ads-head": "Ads", "show-head": "Show", "close-head": "Close", "cash-head": "Cash"}
CPBC_GOAL = 250.0
SHOW_GOAL = 0.60
ROAS_GOAL = 3.0
STUCK_RUNS = 3
CHANGE_DAYS = 7
MEMORY = {"shared": "hcWGSitznQNPoD", "ads-head": "2v3nJ6s1wr1y_U", "show-head": "2jcdqkQ8I8U4qm"}
# kpi: (target, higher_is_better); main KPI first. Goals Board values unless noted.
KPIS = {
    "ads-head": {"cpbc": (250.0, False), "booked_per_day": (12, True), "cost_per_lead": (100.0, False),
                 "leads_per_day": (30, True), "cash_roas_mtd": (ROAS_GOAL, True)},
    "show-head": {"show_rate": (SHOW_GOAL, True), "past_calls_pending": (0, False)},
    "close-head": {"close_rate_held": (0.20, True), "cash_per_deal": (9000.0, True), "qualified_share": (0.70, True)},
    "cash-head": {"cash_month": (250000.0, True), "cash_roas_mtd": (ROAS_GOAL, True)},
    "hr": {"run_card_days": (7, True), "unanswered_cards": (0, False)},
}


def joint_ok(cpbc, show):
    """True only when both numbers are known and both meet the goal."""
    if cpbc is None or show is None or (isinstance(cpbc, float) and math.isinf(cpbc)):
        return False
    return cpbc <= CPBC_GOAL and show >= SHOW_GOAL


def week_key(date):
    y, w, _ = dt.date.fromisoformat(date).isocalendar()
    return f"{y}-W{w:02d}"


def card_name(src, dst, key, ask):
    return f"[{LABEL.get(src, src)}→{LABEL.get(dst, dst)}] {key}: {ask}"


def open_keys(open_cards):
    """Keys of open HQ cards (the text between '] ' and the first ':')."""
    keys = set()
    for name in open_cards:
        if "] " in name and ":" in name.split("] ", 1)[1]:
            keys.add(name.split("] ", 1)[1].split(":", 1)[0].strip())
    return keys


def new_cards(wanted, open_cards):
    """Drop wanted cards whose key is already open, and duplicates within wanted."""
    seen, out = open_keys(open_cards), []
    for c in wanted:
        if c["key"] not in seen:
            seen.add(c["key"])
            out.append(c)
    return out


def joint_card(date, cpbc, show):
    if joint_ok(cpbc, show):
        return None
    c = "unknown" if cpbc is None or math.isinf(cpbc) else f"${cpbc:,.0f}"
    s = "unknown" if show is None else f"{show:.0%}"
    return {"key": f"joint-{week_key(date)}", "section": "joint", "from": "show-head", "to": "ads-head",
            "name": card_name("show-head", "ads-head", f"joint-{week_key(date)}",
                              f"CPBC {c} (goal ≤$250), show {s} (goal ≥60%): ads, messaging or backend?")}


def meets(value, target, higher_is_better):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return False
    return value >= target if higher_is_better else value <= target


def roas_status(cash_mtd, spend_mtd):
    roas = math.inf if spend_mtd <= 0 else cash_mtd / spend_mtd
    return {"roas_mtd": None if math.isinf(roas) else round(roas, 2), "behind": spend_mtd > 0 and roas < ROAS_GOAL,
            "cash_needed_for_3x": round(max(0.0, ROAS_GOAL * spend_mtd - cash_mtd), 2)}


def stuck(head, history, changes=(), today=None, has_move=True):
    """history: main-KPI values of earlier runs, oldest first. changes: [{date, before, after}] approved moves."""
    kpi, (target, up) = next(iter(KPIS[head].items()))
    reasons = []
    recent = list(history)[-STUCK_RUNS:]
    if len(recent) == STUCK_RUNS and not any(meets(v, target, up) for v in recent):
        reasons.append(f"{kpi} missed {target} on the last {STUCK_RUNS} runs")
    for c in changes:
        if today and (dt.date.fromisoformat(today) - dt.date.fromisoformat(c["date"])).days >= CHANGE_DAYS:
            before, after = c.get("before"), c.get("after")
            if before is not None and after is not None and not (after > before if up else after < before):
                reasons.append(f"change of {c['date']} did not move {kpi}")
    if not has_move:
        reasons.append("no move found")
    return reasons


def main(argv):
    if len(argv) != 5 or argv[1] != "joint":
        print(__doc__.split("Usage:")[1].strip())
        return 2
    show = None if argv[3] == "none" else float(argv[3])
    print(joint_card(argv[4], float(argv[2]), show) or "joint goal met")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))

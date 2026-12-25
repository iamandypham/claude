#!/usr/bin/env python3
"""Agent swarm rules shared by every head (Andy 14 Dec 2026: heads "should be able to assign each other tasks";
"get cost per booked call under 250 while keeping show rate above 60%"; work visible live).

  SW-JOINT    joint goal (SW-VOLKPI, 19 Dec; was CPBC <= $250 AND show >= 60%, superseded): showed calls in 7 days
              at or over SHOWED_GOAL_7D. If it misses (or is unknown), Ads + Show get ONE joint audit card per ISO week in Swarm HQ "Joint audits": is it the ads,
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
  SW-CASH     north-star cash is reconciled (review 14 Dec: tracker 7d cash $0 vs Callix $11.5K): cash_mtd() takes the
              tracker plus Callix (and Whop/Stripe when given); when another source is 10%+ higher it is used and the
              gap is flagged "reconcile" so a head or push fixes the tracker. Pace, mood and the letter use it.
              Month cash = DFY deals closed that month (Andy 14 Dec 03:57Z; "backend cash we shouldnt count as
              that month ROAS") + first purchases from ads (04:18Z): the builder's cash_mtd on both sides already
              means that (DH-MONTHCASH; tracker sync ADFIRST-1214).
  SW-PROJECT  every move carries a projection with reasoning (Andy 14 Dec: "i always want projections btw for every
              move the heads make, put it in EOD reports, the CEO letters" "with reasoning"): metric, from → to, by
              when, because <why>, confidence, on TWO horizons (Andy 14 Dec: "think long term and short term ... short
              term CPBC may rise ... but it also may lower long term"): short (7 days) and long (30 days). A head's
              Slite run line must hold "projection: short ... long ... because ..." or "no move" (hook H2). A move is
              judged on its own horizon: SW-STUCK only counts a change as failed after its horizon_days. Plans for raises/new ads are discounted by CALIBRATION (they ran ~25% worse CPBC
              than projected, ads/projection-accuracy-2026-12-10). The CEO letter grades projections vs actuals.
  SW-VOLUME   (Andy 19 Dec 2026: "always optimize for total output volume, not % vanity metrics" ... "less calls at
              higher close rate does not always equal higher cash") every head is judged and every move is projected
              on totals: cash collected first, then showed (held) calls, then bookings. A rate (show %, close %, cancel
              %, CPBC) is context, never the goal: a projection that moves a rate must also say what happens to
              showed calls and cash (volume_problem, hook H2/H6), and a move that cuts the count of calls (releasing,
              cancelling or filtering bookers) can't claim a rate lift as a win (cause: 18 Dec Show head projected
              confirm-or-release as 36% -> 45-55% show; released bookers are misses either way). volume_verdict()
              compares two periods on cash, then showed calls, and ignores rates.
  SW-VOLKPI   (scorecard follow-up to SW-VOLUME, 19 Dec) the Show and Close heads' main KPIs are totals, not rates:
              Show = showed calls in the last 7 days (showed_7d, goal SHOWED_GOAL_7D) then cash; Close = cash collected
              from held calls in its 30-day window (cash_30d, goal CASH_GOAL) then showed (held) calls. Each verdict
              carries showed_* and cash_*; show/close rates stay in the verdict as explanation only.
              Ads = cash collected in the last 7 days (volume.cash_7d: tracker H/M house rule = DFY deals closed + ad
              first purchases; goal CASH_GOAL x 7/30), then showed calls, then bookings (volume.*). Data head is
              unchanged (data health is its product). Cash lag: every cash total is cash that has LANDED in the
              window, so no head is graded on cash that could not have arrived yet; a 30-day window (Close) smooths
              the 1-3 week booking-to-pay lag. joint_ok / joint_card: the Ads+Show joint goal is showed calls on pace
              (SHOWED_GOAL_7D); CPBC and show rate are printed as context. head_review grades on these totals and
              sentinel's behind-goal reruns use them. Targets 50 showed calls and $58,333 cash a week: Andy yes 19 Dec.
  SW-SAMPLE   (Andy 19 Dec 2026, decision sheet item 19: "ask Jeremy what the minimum sample should be. And audit it
              yourself") minimum sample before a head may propose a move, MIN_SAMPLE. Audit 19 Dec on our own calls
              (show 71/180 = 39%, close 17/132 = 13%): a 10-call show rate swings 20%-60% by chance alone and a 10-call
              close rate 0%-30%; 30 calls narrows show to about +/-17 points, 20 closer calls narrows close to about
              +/-15. Ads keep the existing test rule ($1,500 or 5 bookings, $700/0 kill: a $250-CPBC set hits $700/0
              only 6% of the time). Report: /mnt/project-files/swarm/min-sample-2026-12-19/audit.md.
              Jeremy AI 19 Dec 5:33 PM ET (conv ea21ed18, checked against the audit and kept where it fits): two tiers,
              a READ (may propose) and a VERDICT (may call a change worked or failed). Show: read 30 decided calls,
              verdict 60 + 14-day floor. Close coaching per closer: read 30, verdict 60 (was 20); decider 30; fit 30.
              Ads: $700/0 stays the kill; $1,500 or 5 bookings is a read; a scale step needs 10 bookings in 14d (+7
              days live when the builder sends age_days). Change floors CHANGE_FLOOR_DAYS: ads 7, show 14, close 14.
              Cash (SW-CASH2): a change is never called better or worse on one cash window; cash decides only when
              two consecutive windows move the same way (cash and cash_2 in volume_before/after), else showed calls
              (the leading indicator) decide.
  SW-STUCK    a head must research before proposing when its KPI missed target on the last 3 runs, or a change
              made 7+ days ago did not move its KPI the right way: identify the exact constraint,
              then ask Jeremy AI, on top of the run's own research (SW-RESEARCH), and study at least one outside source that fits our business type (DFY growth
              agency for trading educators, high-ticket calls): YouTube transcripts from Hormozi, Ravi Abuvala,
              Jeremy Haynes, Cole Gordon or anyone else on point (Andy 14 Dec), and log the sources (hook H2).
  SW-ONBOARD  a head with no onboarding audit file acts like a new C-suite hire on its first run (Andy 14 Dec: "audit
              all past results, what led to them, what would fix current state and get us closer to north star, deep
              audit it and verify results"). It writes ONBOARD_PATH with ONBOARD_SECTIONS, numbers checked against
              2+ sources (tracker, Callix, Meta, GHL), before any proposal (hook H2).
  SW-LETTER   on the 1st of each month the swarm writes a CEO letter for last month (LETTER_PATH, LETTER_SECTIONS):
              deep audit, results vs goals, causes, what went wrong and right, next month's plan. Its mood comes
              from the numbers (mood()): distressed when results are bad, proud when good, never neutral PR
              (Andy 14 Dec: "genuinely distressed whenever shits going badly and genuinely happy and proud
              whenever things are going well"). Line "Mood: <mood>" must match (hook H3).
  SW-MEMORY   every head reads its Slite memory page and the shared tried-fixes page before deciding and appends
              one line after (MEMORY below; hook H2). A fix logged as failed is not proposed again without saying
              what is different.
  SW-READ     must-read Slite pages (audit 14 Dec, Andy picked "All fixes F1-F8"; report
              /mnt/project-files/meta/slite-usage-audit-2026-12-14/report.md): besides its memory pages, every run reads
              the AI card (get-note fullContent false, or the card's block range) of each MUST_READ page for its seat, the
              Slite page that owns its number. Hook K4 blocks resolving a head run until each was read. Every move cites
              the Slite page or log line it rests on (id), or says "new". slite_use_score() is the head review's 0-10
              "Slite use" line.
  SW-STATE    each head memory page opens with a "Current state" block (constraint, open tests, last decision,
              failed fixes) under STATE_MAX characters, rewritten every run; the log below it only grows. A run reads
              the preview (card + state block) and the full log only when it proposes a fix or is stuck. When a page
              passes PAGE_MAX characters the head review moves log lines older than 14 days to a dated child page.
  SW-HANDOFF  a fact another head needs (a definition, a data quirk, a cause) goes on the shared page in the same
              turn it is found; a run's first step reads shared lines newer than its own last run.
  SW-ACT      MASSIVE ACTION doctrine (Andy 14 Dec 03:47Z: "make the behavior of the bots aggressive ... massive action
              grant cardone hormozi style ... find what works and then double down and again and again and again"; doctrine
              /mnt/project-files/swarm/doctrine/massive-action.md, Hormozi notes videos-2026-12-14.md):
    SW-ACT-ONE   (Andy 24 Dec 2026, card "Make all five": replaces SW-ACT-MIN and SW-ACT-NONE, his own 14 Dec rule of 3
                 moves a run) a run names at most MAX_MOVES = 1 move under "Next move" on its HQ run card, aimed at the one
                 constraint, or "No move because <why>". Never padded. When the verdict carries data_first (truth gate) its
                 do_now steps are that one move. Standing duties (auto-pause, card answers, reminder rows, the data fix
                 queue, unpaid-lead tracking) are work, not moves: they go under their own heading. A rerun carries on the
                 day's move and names a new one only when that is done or blocked.
                 The Slite line needs a projection, a "data fix: <what>", "HOLD <id> (truth gate)" or "no move because
                 <why>" (MOVE_LINE), and at most one projection. Hook H2 / H6 read the newest card text and line.
    SW-RESEARCH  (Andy 24 Dec 2026: "use our research model in every single run") every daily, event and rerun session of a
                 head answers one question about its constraint with outside sources: `research.py start` before, `research.py
                 done` after (sizes in its RUN table), and "research: <question> -> <what it changed>" in the Slite line.
    SW-ACT-SCALE a proven set (5+ bookings 14d, 14d CPBC <= $250, a $5K+ show) gets a +30% step proposed every run while
                 its 3-day CPBC also holds <= $250 (scale_step; cap ads_math.RAISE_CAP); at most one step per 24h from
                 the last applied raise (row last_raise_date, builder DH-RAISE; last_raise_read false = hold); never 23 Dec-1 Jan (Andy's Christmas ~50% cut). Still a
                 tap-gated budget move, held by the truth gate (AH-TRUTH) like any cut. Needs a $5K+ show source: with
                 none (tracker col Q blank, DH-5K) the Ads verdict flags AH-SCALE-BLOCKED-5K so nobody thinks it runs.
    SW-ACT-KILL  a tripped kill rule is proposed the same run (no "watch one more day").
    SW-ACT-DRAFT anything for Andy/Louis to approve goes in a Google Doc or Claude artifact, an HQ card links it and a
                 status-route post of kind "draft" links both (Andy 14 Dec 03:49-03:51Z); draft_post_ok(). Posting a draft
                 is not sending it.

Usage: swarm.py mustread <seat>
       swarm.py joint <showed_7d|none> <YYYY-MM-DD>
       swarm.py mood <cash_roas> <kpis_hit> <kpis_total>
       swarm.py lint onboarding|letter <file.md> [mood]
"""
import datetime as dt
import math
import os
import re
import sys

HQ_PROJECT = "1221449606297430"
SECTIONS = {"ads-head": "1221449518265876", "show-head": "1221449350690402", "close-head": "1221449518256016",
            "cash-head": "1221449606328488", "joint": "1221449477814355", "done": "1221449405989684"}
LABEL = {"ads-head": "Ads", "show-head": "Show", "close-head": "Close", "cash-head": "Cash", "data-head": "Data"}
CPBC_GOAL = 250.0
SHOW_GOAL = 0.60
ROAS_GOAL = 3.0
CASH_GOAL = 250000.0  # Goals Board: $250K cash a month
BOOKED_GOAL_DAY = 12  # Ads head booked_per_day goal
# SW-VOLKPI: showed calls a 7-day window needs = booked goal x 7 x show goal (50; Andy confirmed 19 Dec, item 19)
SHOWED_GOAL_7D = round(BOOKED_GOAL_DAY * 7 * SHOW_GOAL)
CASH_GOAL_7D = round(CASH_GOAL * 7 / 30, 2)  # weekly pace of the $250K month
# SW-SAMPLE: minimum calls before a head may propose a move (audit 19 Dec; Jeremy AI asked, see audit.md)
MIN_SAMPLE = {"show_decided_7d": 30, "show_set_decided_14d": 30, "show_verdict_decided": 60,
              "close_closer_calls": 30, "close_verdict_held": 60, "close_fit_held": 30, "close_decider_lost": 30,
              "ads_test_spend": 1500.0, "ads_test_bookings": 5, "ads_scale_bookings": 10, "ads_scale_days": 7}
CHANGE_FLOOR_DAYS = {"ads-head": 7, "show-head": 14, "close-head": 14}  # Jeremy 19 Dec: time floors per head
VERDICT_MIN = {"show-head": "show_verdict_decided", "close-head": "close_verdict_held"}
# A change the builder logs with only before/after carries the old rate KPI (CPBC, show %, close %): judge it in that
# rate's direction and say so; volume_before/volume_after win when given (SW-VOLUME).
LEGACY_CHANGE_KPI = {"ads-head": ("cpbc", False), "show-head": ("show_rate", True), "close-head": ("close_rate_held", True)}
STUCK_RUNS = 3
CHANGE_DAYS = 7
MEMORY = {"shared": "hcWGSitznQNPoD", "ads-head": "2v3nJ6s1wr1y_U", "show-head": "2jcdqkQ8I8U4qm", "close-head": "ccZE_1IDPt1Z5B",
          "data-head": "aHOxPXiQVd4-xw"}
# SW-READ: the Slite page(s) that own each seat's number (canonical index gwzuXC0mBhvPGA). Read the AI card each run.
GOALS = "bOg43ADT60B8E6"
MUST_READ = {
    "ads-head": [GOALS, "yzoHgNeP4l76lI", "Qvvm12KpExdjGx", "mVXryoHe1Vq_YP"],  # Paid ads on Meta, change day SOP, ad lessons
    "show-head": [GOALS, "9sTsn2I5ZhWKio", "AeJLYZ40XEjNgw", "Ycr0D9b0vc_JvU"],  # Booking, show-rate deep dive, nurture
    "close-head": [GOALS, "9EuCY56pW0hdp-", "AhJI8mj9woIpjr", "yuPwVxNSGpM3Zj"],  # closer framework, Closers.io notes, briefs
    "data-head": [GOALS, "XUk6gNQ28sLfaP", "MNSNTB4WdcgysO"],  # Monitors and attribution, Reporting
    "creative": ["3mDlSZ-8EHchYx", "3gcOFoF_3tJpTC", "mVXryoHe1Vq_YP"],  # What we teach, static ad system, ad lessons
    "head-review": [GOALS, "PffmHXaX1wLJeE"],  # Goals Board, Rules for every AI
}
# routine_key a scheduled run claims -> MUST_READ seat
MUST_READ_KEYS = {"ads-head": "ads-head", "show-head": "show-head", "close-head": "close-head", "data-head": "data-head",
                  "creative-queue": "creative", "head-review": "head-review"}
STATE_MAX = 1500
PAGE_MAX = 20000


def must_read(seat):
    """Every Slite id a run of this seat reads before deciding: memory pages first, then MUST_READ."""
    mem = [MEMORY[seat], MEMORY["shared"]] if seat in MEMORY else []
    return mem + [p for p in MUST_READ.get(seat, []) if p not in mem]


def missing_reads(seat, read_ids):
    return [p for p in must_read(seat) if p not in set(read_ids)]


def slite_use_score(read_ids, seat, moves, cited, refailed, kb_logged):
    """SW-READ: 0-10 for the head review. 4 must-reads (share read), 3 moves citing a Slite id or "new",
    2 no fix logged as failed proposed again unchanged, 1 KB Change Log row written."""
    need = must_read(seat)
    reads = (len(need) - len(missing_reads(seat, read_ids))) / len(need) if need else 1.0
    cite = (cited / moves) if moves else 1.0  # "No move because" is a good run (SW-ACT-ONE)
    return round(4 * reads + 3 * min(cite, 1.0) + (2 if refailed == 0 else 0) + (1 if kb_logged else 0), 1)


# kpi: (target, higher_is_better); main KPI first. Goals Board values unless noted.
KPIS = {
    "ads-head": {"cash_7d": (CASH_GOAL_7D, True), "showed_7d": (SHOWED_GOAL_7D, True),
                 "bookings_7d": (BOOKED_GOAL_DAY * 7, True), "cpbc": (250.0, False), "booked_per_day": (BOOKED_GOAL_DAY, True), "cost_per_lead": (100.0, False),
                 "leads_per_day": (30, True), "cash_roas_mtd": (ROAS_GOAL, True)},
    # SW-VOLKPI: totals first; the rates after them are explanation, never the grade.
    "show-head": {"showed_7d": (SHOWED_GOAL_7D, True), "show_rate": (SHOW_GOAL, True), "cancel_rate": (0.15, False),
                  "past_calls_pending": (0, False)},
    "close-head": {"cash_30d": (CASH_GOAL, True), "showed_30d": (SHOWED_GOAL_7D * 30 / 7, True),
                   "close_rate_held": (0.20, True), "cash_per_deal": (9000.0, True), "qualified_share": (0.70, True)},
    "cash-head": {"cash_month": (CASH_GOAL, True), "cash_roas_mtd": (ROAS_GOAL, True)},
    "data-head": {"data_health": (90, True), "unlinked_payments": (0, False)},
    "hr": {"run_card_days": (7, True), "unanswered_cards": (0, False)},
}


def joint_ok(showed_7d):
    """SW-VOLKPI: the Ads+Show joint goal is met when showed calls in 7 days are known and on pace. CPBC and show rate
    are context only (Andy 19 Dec: total output volume, not % vanity metrics)."""
    return isinstance(showed_7d, (int, float)) and not isinstance(showed_7d, bool) and showed_7d >= SHOWED_GOAL_7D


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


def joint_card(date, showed_7d, cpbc=None, show=None):
    if joint_ok(showed_7d):
        return None
    n = "unknown" if showed_7d is None else f"{showed_7d:.0f}"
    c = "unknown" if cpbc is None or math.isinf(cpbc) else f"${cpbc:,.0f}"
    s = "unknown" if show is None else f"{show:.0%}"
    return {"key": f"joint-{week_key(date)}", "section": "joint", "from": "show-head", "to": "ads-head",
            "name": card_name("show-head", "ads-head", f"joint-{week_key(date)}",
                              f"{n} showed calls in 7d (goal ≥{SHOWED_GOAL_7D}); context CPBC {c}, show {s}: more "
                              "bookings, messaging or backend?")}


def volume_history(runs_dir, today, get, n=2):
    """SW-VOLKPI: the main total from this head's own earlier runs (newest n before today, oldest first). get(run_dir)
    returns the value or None. Used by SW-STUCK when the builder's kpi_history is still a rate."""
    try:
        names = sorted(x for x in os.listdir(runs_dir) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x) and x < today)
    except OSError:
        return []
    vals = [get(os.path.join(runs_dir, x)) for x in names]
    return [v for v in vals if v is not None][-n:]


def meets(value, target, higher_is_better):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return False
    return value >= target if higher_is_better else value <= target


def roas_status(cash_mtd, spend_mtd):
    roas = math.inf if spend_mtd <= 0 else cash_mtd / spend_mtd
    return {"roas_mtd": None if math.isinf(roas) else round(roas, 2), "behind": spend_mtd > 0 and roas < ROAS_GOAL,
            "cash_needed_for_3x": round(max(0.0, ROAS_GOAL * spend_mtd - cash_mtd), 2)}


def projection(kind, row=None, **kw):
    """Projection for a move on two horizons: {metric, short, long, horizon_days, because, confidence}."""
    row = row or {}
    daily = (row.get("spend_14d") or 0.0) / 14
    if kind == "auto_pause":
        daily = row.get("daily_budget") or daily  # a set under 14 days old spent less than 14 days of budget
        return {"metric": "wasted spend", "short": f"-${daily:,.0f}/day from tomorrow",
                "long": f"-${daily * 30:,.0f} over 30 days, moved to sets that book", "horizon_days": 1,
                "confidence": "high", "because": "0 bookings on $700+ in tracker and Callix"}
    if kind in ("raise_20", "raise_30"):
        pct = 0.3 if kind == "raise_30" else 0.2
        c = (row.get("spend_14d") or 0.0) / max(row.get("bookings_14d") or 1, 1) * CALIBRATION
        extra = pct * daily * 7 / c if c else 0.0
        return {"metric": "bookings/week", "short": f"+{extra:.1f}/week at ~${c:,.0f} CPBC (learning may lift CPBC first)",
                "long": f"+{extra * 4:.0f} bookings over 30 days if CPBC settles under $250", "horizon_days": 14,
                "confidence": "medium",
                "because": f"+{pct:.0%} budget on a set booking at ${c / CALIBRATION:,.0f}; raises have run ~25% worse than plan"}
    if kind in ("test_pack", "fatigue_swap"):
        return {"metric": "CPBC", "short": "may rise 10-30% while new ads learn (7 days)",
                "long": "lower over 30 days as fresh concepts replace tired ones", "horizon_days": 21,
                "confidence": "medium", "n": kw.get("n", 5),
                "because": "creative volume is the main lever for finding the next winner; judge at $1,500 or 5 bookings"}
    return {"metric": kw.get("metric", "?"), "short": kw.get("short", "?"), "long": kw.get("long", "?"),
            "horizon_days": kw.get("horizon_days", 7), "confidence": kw.get("confidence", "low"),
            "because": kw.get("because", "")}


RATE_TALK = re.compile(r"\b(show(?:[- ]?up)?|clos(?:e|ing)|cancel|no-?show|book(?:ing)?|apply|opt-?in|fit)(?:\s*|-)(?:rate\b|%)"
                       r"|\bcost per book(?:ed call|ing)\b|\d\s*%\s*(?:->|→|to)\s*\d|\bCPBC\b", re.I)
VOLUME_TALK = (re.compile(r"\d[\d,.]*\s*(?:/\s*(?:day|week|wk|month))?\s*(?:more\s+|fewer\s+|extra\s+)?(?:showed|held|shows\b|calls?\s+(?:held|showed))"
                          r"|(?:showed|held)\s+calls?\D{0,25}\d", re.I),
               re.compile(r"\bcash\b[^.\n]{0,40}\$\s?\d|\$\s?\d[\d,.]*\s*[kK]?\b[^.\n]{0,25}\bcash\b", re.I))
SHRINK_MOVE = re.compile(r"\brelease|\bconfirm[- ]or[- ]release|\bcancel (?:the |silent |unconfirmed )|\bfilter(?:ing)? out|"
                         r"\bdisqualif|\bfewer (?:calls|bookings)", re.I)
LIFT_CLAIM = re.compile(r"(?:show(?:[- ]?up)?|clos(?:e|ing))(?:\s*|-)(?:rate|%)[^.\n]{0,40}(?:\d+\s*%?\s*(?:->|→|to)\s*\d+|\b(?:up|lift|rise|raise))", re.I)
ABOVE_0 = r"(?!0+(?:\.0+)?(?!\.?\d))\d"
MORE_SHOWED = re.compile(rf"\+\s?{ABOVE_0}[\d.]*\s*(?:/\s*\w+\s*)?(?:showed|held|shows\b)|(?<![\d.]){ABOVE_0}[\d.]*\s*more\s+(?:showed|held)"
                         rf"|(?:showed|held)\s+calls?\s*\+\s?{ABOVE_0}", re.I)
SHOWED_MOVE = re.compile(r"\b(?:showed|held)\s+calls?[\s:]*(?:short\s+)?(\d+(?:\.\d+)?)\s*(?:/\s*\w+\s*)?(?:->|→|to)\s*(\d+(?:\.\d+)?)", re.I)
CASH_PLUS = re.compile(rf"\bcash(?:\s+collected)?[\s:]*\+\s?\$\s?{ABOVE_0}", re.I)
CASH_MOVE = re.compile(r"\bcash\b\D{0,15}\$\s?([\d,.]+)\s*([kK]?)\s*(?:/\s*\w+\s*)?(?:->|→|to)\s*\$\s?([\d,.]+)\s*([kK]?)", re.I)


def _totals_up(text):
    if MORE_SHOWED.search(text) or CASH_PLUS.search(text) or any(float(b) > float(a) for a, b in SHOWED_MOVE.findall(text)):
        return True
    for a, ka, b, kb in CASH_MOVE.findall(text):
        try:
            x = float(a.replace(",", "").rstrip(".")) * (1000 if ka else 1)
            y = float(b.replace(",", "").rstrip(".")) * (1000 if kb else 1)
        except ValueError:
            continue
        if y > x:
            return True
    return False


def volume_problem(text):
    """SW-VOLUME on a projection / move line: None when it is judged on totals, else what is missing."""
    text = re.sub(r"\bresearch:(?:.*?\bbuild [0-9a-f]{8}\b|.*?(?:\bbuild \w+|$))", "", text or "", flags=re.I | re.S)  # the question is not a move
    if not RATE_TALK.search(text) or not re.search(r"projection:", text, re.I):
        return None
    if not all(r.search(text) for r in VOLUME_TALK):
        return ("a rate move must also project the totals: showed calls (number) and cash ($) on the same line "
                "(SW-VOLUME, Andy 19 Dec: total output volume, not % vanity metrics)")
    if SHRINK_MOVE.search(text) and LIFT_CLAIM.search(text) and not _totals_up(text):
        return ("releasing, cancelling or filtering bookers is not a show/close-rate win: it only counts if showed calls "
                "go up (+N showed, or showed calls A -> B) or cash goes up (SW-VOLUME)")
    return None


def volume_verdict(before, after):
    """SW-VOLUME: 'better'/'worse'/'same' comparing two periods on cash, then showed calls, then bookings; 'unknown'
    when no total could be compared.
    Rates in the dicts (show_rate, close_rate, cpbc, ...) are ignored on purpose."""
    before, after = before or {}, after or {}
    verdict = "unknown"
    for key in ("cash", "showed", "bookings"):
        a, b = before.get(key), after.get(key)
        if a is None or b is None:
            continue
        if key == "cash":  # SW-CASH2: one window never decides; two consecutive windows must move the same way
            a2, b2 = before.get("cash_2"), after.get("cash_2")
            if a2 is None or b2 is None:
                continue
            if (b > a) != (b2 > a2) or b == a or b2 == a2:
                verdict = "same"
                continue
        if b > a:
            return "better"
        if b < a:
            return "worse"
        verdict = "same"
    return verdict


def move_line_ok(text):
    return bool(MOVE_LINE.search(text or ""))


def cash_mtd(tracker, callix=None, other=None, tol=0.10):
    """Reconciled month-to-date cash: {cash, source, gap, reconcile}."""
    srcs = {"tracker": tracker or 0.0}
    if callix is not None:
        srcs["callix"] = callix
    if other is not None:
        srcs["whop_stripe"] = other
    best = max(srcs, key=lambda k: srcs[k])
    base = srcs["tracker"]
    higher = best != "tracker" and srcs[best] > base * (1 + tol) + 1e-9
    # AH-TRUTH (14 Dec): a source LOWER than the tracker by 10%+ is a gap too (flagged, tracker kept as the number).
    lower = any(k != "tracker" and v < base * (1 - tol) - 1e-9 for k, v in srcs.items())
    use = best if higher else "tracker"
    return {"cash": round(srcs[use], 2), "source": use, "gap": round(srcs[best] - base, 2),
            "reconcile": higher or lower}


def stuck(head, history, changes=(), today=None, current=None):
    """history: main-KPI values of earlier runs, oldest first. changes: [{date, before, after}] approved moves.
    current: this run's own KPI value. SW-STUCK-NOW (17 Dec 2026): it counts as the newest of the last STUCK_RUNS
    runs, so a KPI that meets its goal today clears the flag (Ads 17 Dec: CPBC $234 vs history 292/272/274 kept
    research_required set and requeued a rerun every 2 h)."""
    kpi, (target, up) = next(iter(KPIS[head].items()))
    reasons = []
    recent = (list(history) + ([] if current is None else [current]))[-STUCK_RUNS:]
    if len(recent) == STUCK_RUNS and not any(meets(v, target, up) for v in recent):
        reasons.append(f"{kpi} missed {target} on the last {STUCK_RUNS} runs")
    for c in changes:
        wait = max(CHANGE_DAYS, CHANGE_FLOOR_DAYS.get(head, 0), int(c.get("horizon_days") or 0))  # SW-PROJECT
        need = MIN_SAMPLE.get(VERDICT_MIN.get(head, ""), 0)
        if need and c.get("n_after") is not None and c["n_after"] < need:  # SW-SAMPLE verdict tier
            continue
        unsized = f" (sample NOT checked: add n_after, {need}+ calls for a verdict)" if need and c.get("n_after") is None else ""
        if today and (dt.date.fromisoformat(today) - dt.date.fromisoformat(c["date"])).days >= wait:
            if c.get("volume_before") and c.get("volume_after"):  # SW-VOLUME: totals win over the rate
                if volume_verdict(c["volume_before"], c["volume_after"]) in ("same", "worse"):
                    reasons.append(f"change of {c['date']} did not raise cash or showed calls" + unsized)
                continue
            before, after = c.get("before"), c.get("after")
            ckpi, cup = LEGACY_CHANGE_KPI.get(head, (kpi, up))
            if before is not None and after is not None and not (after > before if cup else after < before):
                reasons.append(f"change of {c['date']} did not move {ckpi} (rate only: add volume_before/volume_after, "
                               "SW-VOLUME)" + unsized)
    return reasons


# SW-ACT: massive action
MAX_MOVES = 1  # SW-ACT-ONE
SCALE_STEP = 0.30  # = ads_math.RAISE_CAP (Andy 6 Dec: 30% per set per day)
NO_RAISE = ("12-23", "01-01")  # Christmas ~50% cut window (Andy's Christmas card), inclusive, wraps the new year
DOC_LINK = re.compile(r"https://(docs\.google\.com/\S+|claude\.ai/(code/)?(artifact|public)/\S+)")
ASANA_LINK = re.compile(r"https://app\.asana\.com/\S+")
PING = re.compile(r"@(everyone|here)|<@[!&]?\d+>|<#\d+>")
PII = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|(\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}")
PHONE = re.compile(r"(?<!\d)(\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")  # links out first: they hold long ids
NEXT_MOVE = re.compile(r"next moves?\b[^\S\n]*:?", re.I)
NO_MOVE = re.compile(r"\bno move because\b\s*\S.{11,}", re.I)
NUMBERED = re.compile(r"^\s*(?:[-*\u2022]\s*)?\d+[.)]\s+\S", re.M)
BULLET = re.compile(r"^\s*[-*\u2022]\s+\S", re.M)
# the next heading on a run card; a caps word that runs on into a sentence ("SCALE is over goal") is an ad set, not a
# heading, and neither is a note when the numbered list goes on (2., 3.) after it
NEW_PART = re.compile(r"^\s*(#+\s|[*_]*(?i:Duties|Data fixes|Unpaid leads|Research)\b|(?!(?:(?!\n\s*1[.)]\s)[\s\S])*\n\s*[2-9][.)]\s)(?:[A-Z][A-Z0-9 /&'-]{3,}(?![A-Z0-9-])(?=\s*(?:$|[:(\u2013\u2014-]))"
                      r"|(?!(?:Why|How|Because|Projection|Proof|Expected)\b)[A-Z][\w /&'-]{2,40}:\s|[A-Z][\w /&'-]{2,40}:\s*$))", re.M)
NO_TEXT = re.compile(r"#+\s|(?:Duties|Data fixes|Unpaid leads)\b|(?:Research|Morning ask|Drafts)[*_]*\s*:?[*_]*[^\S\n]*$|Research:", re.M | re.I)
NONE_TODAY = re.compile(r"^\W*(?:none|nothing|no (?:next )?moves?)\b", re.I)


def in_no_raise(today):
    md = (today if isinstance(today, str) else today.isoformat())[5:10]
    lo, hi = NO_RAISE
    return md >= lo or md <= hi if lo > hi else lo <= md <= hi


def scale_step(row, today, budget=None):
    """SW-ACT-SCALE: the +30% step for a proven set, or None. row: bookings_14d, spend_14d, five_k_shows_14d,
    optional cpbc_3d (None = not read yet, the 14d read decides)."""
    if in_no_raise(today):
        return None
    if row.get("last_raise_read") is False:  # builder could not read Meta budget changes: the 24h guard can't be checked
        return None
    last = row.get("last_raise_date")  # audit 14 Dec: one +30% step per 24h from the last APPLIED raise (no +69% stacks)
    day = today if isinstance(today, dt.date) else dt.date.fromisoformat(str(today)[:10])
    if last and (day - dt.date.fromisoformat(str(last)[:10])).days < 1:
        return None
    b14 = row.get("bookings_14d") or 0
    c14 = (row.get("spend_14d") or 0.0) / b14 if b14 else math.inf
    five_k = row.get("five_k_shows_14d", row.get("five_k_shows", 0)) or 0
    c3 = row.get("cpbc_3d")
    age = row.get("age_days")  # SW-SAMPLE (Jeremy 19 Dec): a scale verdict needs 10 bookings and 7+ days live
    if b14 < MIN_SAMPLE["ads_scale_bookings"] or (age is not None and age < MIN_SAMPLE["ads_scale_days"]) \
            or c14 > CPBC_GOAL or five_k < 1 or (c3 is not None and c3 > CPBC_GOAL):
        return None
    blind = [n for n, v in (("3-day CPBC", c3), ("days live", age)) if v is None]
    out = {"step": SCALE_STEP, "because": f"14d CPBC ${c14:,.0f} on {b14} bookings with a $5K+ show"
           + (f", 3-day CPBC ${c3:,.0f} still holds" if c3 is not None else "")
           + (f"; NOT checked, not in the record: {' and '.join(blind)}" if blind else "") + "; repeat daily while it holds"}
    if budget:
        out["new_budget"] = math.floor(budget * (1 + SCALE_STEP) * 100 + 1e-6) / 100  # down: never a cent over the cap
    return out


def moves_problem(text, verdict=None):
    """SW-ACT-ONE on a run card body: None when it names one move at most, or says why there is none."""
    text = text or ""
    fixes = ((verdict or {}).get("data_first") or {}).get("do_now") or []
    allowed = max(MAX_MOVES, len(fixes))  # truth gate first: its fix steps are the one move
    m = NEXT_MOVE.search(text)
    if not m:
        return None if NO_MOVE.search(text) else "say 'Next move:' with one move, or 'No move because <why>' (SW-ACT-ONE)"
    if len(re.findall(r"^\W*(?:next|second|third|2nd|3rd|other|another|extra) move\b", text, re.M | re.I)) > MAX_MOVES:
        return "name one move, under one 'Next move' heading (SW-ACT-ONE)"
    part = text[m.end():]
    first = re.match(r"([\s*_:]*)([^\n]*)", part)  # the line with the move on it, inline or below the heading
    stop = NO_TEXT.match(part, first.end(1)) if "\n" in first.group(1) else None
    stop = stop or NEW_PART.search(part, first.end())
    part = part[:stop.start()] if stop else part
    n = len(NUMBERED.findall(part)) or len(BULLET.findall(part))
    if m.group(0).lower().startswith("next moves") and not n and not NO_MOVE.search(part):
        n = len(re.split(r"[,;]\s+(?=\S)", first.group(2)))
    if n > allowed:
        return (f"name one move under 'Next move', not {n} (SW-ACT-ONE): keep the one aimed at the constraint, put duties "
                "under their own heading, and correct the card with update_tasks")
    none = NONE_TODAY.search(part) or re.search(r"\bno[^\S\n]+$", text[:m.start()], re.I)
    if (n == 0 and len(part.strip()) < 12 or none and not re.search(r"\bbecause\b\s*\S.{11,}", part, re.I)) and not NO_MOVE.search(text):
        return "say the one move, or 'No move because <why>' (SW-ACT-ONE)"
    return None


def line_problem(text):
    """SW-ACT-ONE on a Slite line: None when it carries at most one projection."""
    n = len(re.findall(r"\bprojection:", text or "", re.I))
    return f"one move means one projection, not {n} (SW-ACT-ONE); append a corrected line" if n > MAX_MOVES else None


def draft_post_ok(text):
    """SW-ACT-DRAFT: a #marketing-team draft post links the draft (Google Doc / Claude artifact) and its HQ card,
    with no pings, emails or phone numbers."""
    text = text or ""
    return bool(DOC_LINK.search(text) and ASANA_LINK.search(text)) and not PING.search(text) \
        and not PII.search(text) and not PHONE.search(ASANA_LINK.sub(" ", DOC_LINK.sub(" ", text)))


ONBOARD_PATH = "/mnt/project-files/swarm/{head}/onboarding-audit.md"
ONBOARD_SECTIONS = ["Results so far", "What led to them", "Verified against", "Constraint now", "Fixes ranked",
                    "30-day plan"]
LETTER_PATH = "/mnt/project-files/swarm/letters/{month}.md"
LETTER_SECTIONS = ["How I feel", "The numbers vs goals", "What happened and why", "What we got wrong", "What worked",
                   "Projections vs actuals", "Shots on goal", "Verified against", "Plan for next month", "What I need from Andy"]
CALIBRATION = 1.25  # raise/add plans ran ~25% worse CPBC than projected (10 Dec read)
MOVE_LINE = re.compile(r"projection:(?=.*\bshort\b)(?=.*\blong\b).*\d.*\bbecause\b.{8,}|\b(data fix|fix data):\s*\S.{8,}|\bhold\s+\S+.{0,40}\(truth gate\)|\bno move because\b\s*\S.{11,}", re.I | re.S)
SOURCES = re.compile(r"\b(tracker|callix|meta|ghl|gohighlevel|whop|stripe|calendly|closers\.io|fathom)\b", re.I)
MOODS = ("distressed", "concerned", "proud")


def onboarding(head, read=None):
    """Required until the audit file exists AND passes lint (a stub doesn't count)."""
    path = ONBOARD_PATH.format(head=head)
    try:
        text = read(path) if read else open(path).read()
    except OSError:
        text = None
    return {"onboarding_required": text is None or bool(lint("onboarding", text)), "onboarding_path": path}


def mood(cash_roas, hit, total):
    """distressed: ROAS under half of goal or under 40% of KPIs hit; proud: ROAS at goal and 70%+ hit; else concerned."""
    share = hit / total if total else 0.0
    if cash_roas is None or cash_roas < ROAS_GOAL / 2 or share < 0.4:
        return "distressed"
    return "proud" if cash_roas >= ROAS_GOAL and share >= 0.7 else "concerned"


def sections(text):
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            cur = m.group(1)
            out[cur] = ""
        elif cur:
            out[cur] += line + "\n"
    return out


def lint(kind, text, want_mood=None):
    """Problems with an onboarding audit or CEO letter; [] = passes."""
    need = ONBOARD_SECTIONS if kind == "onboarding" else LETTER_SECTIONS
    secs = sections(text)
    probs = [f"missing section '## {n}'" for n in need if not secs.get(n, "").strip()]
    if len(set(m.group(1).lower() for m in SOURCES.finditer(secs.get("Verified against", "")))) < 2:
        probs.append("'Verified against' must name 2+ sources (tracker, Callix, Meta, GHL...)")
    for n in ("Results so far", "The numbers vs goals", "Verified against"):
        if n in need and len(re.findall(r"\d", secs.get(n, ""))) < 4:
            probs.append(f"'## {n}' needs the actual numbers")
    short = [n for n in need if 0 < len(secs.get(n, "").split()) < 8]
    if short:
        probs.append("too thin to be an audit: " + ", ".join(short))
    if kind == "letter":
        m = re.search(r"^Mood:\s*(\w+)", text, re.M)
        if not m or m.group(1).lower() not in MOODS:
            probs.append("needs a line 'Mood: distressed|concerned|proud'")
        elif want_mood and m.group(1).lower() != want_mood:
            probs.append(f"mood is {m.group(1)} but the numbers say {want_mood} (swarm.py mood)")
    return probs


def main(argv):
    if len(argv) == 3 and argv[1] == "mustread":
        print(" ".join(must_read(argv[2])) or "unknown seat")
        return 0 if must_read(argv[2]) else 1
    if len(argv) == 4 and argv[1] == "joint":
        showed = None if argv[2] == "none" else float(argv[2])
        print(joint_card(argv[3], showed) or "joint goal met")
        return 0
    if len(argv) == 5 and argv[1] == "mood":
        print(mood(float(argv[2]), int(argv[3]), int(argv[4])))
        return 0
    if len(argv) in (4, 5) and argv[1] == "lint" and argv[2] in ("onboarding", "letter"):
        probs = lint(argv[2], open(argv[3]).read(), argv[4] if len(argv) == 5 else None)
        print("\n".join(probs) or "ok")
        return 1 if probs else 0
    print(__doc__.split("Usage:")[1].strip())
    return 2

if __name__ == "__main__":
    sys.exit(main(sys.argv))

#!/usr/bin/env python3
"""Swarm head performance review (HR), Mon/Wed/Fri (Andy 14 Dec 2026: who manages the heads and makes sure they keep
improving? -> the coordinator, through this review; "yes lets do every monday, wednesday, and friday").

  HR-WHEN    the review runs Mon, Wed and Fri at about 9:30 AM ET, after the last head (Close 7:57 AM ET).
  HR-GRADE   each head scores 0-100 = KPI 35 + moves 30 + reliability 20 + data 15 (WEIGHTS), from its own files:
             verdicts in its runs dir, the moves ledger and the hook refusal log. Code decides the scores; the review
             session only fills the ledger's acted/worked columns from evidence (HQ card answers, Slite logs).
  HR-KPI     KPI part = 0.7 x attainment (value vs target, capped at 1) + 0.3 x trend over the window (better 1,
             flat 0.5, worse 0). No KPI value in the window scores 0 and flags "no KPI read".
  HR-VOLUME  (SW-VOLKPI, Andy 19 Dec 2026: "always optimize for total output volume, not % vanity metrics") the Show head
             is graded on showed calls (showed_7d), the Close head on cash collected (cash_30d), never on show or
             close rate. A verdict from before 19 Dec without those fields is read by LEGACY (showed = round(show rate x
             decided calls); cash = grade.cash_window). The Ads head is graded on cash collected in 7 days
             (volume.cash_7d; old runs: tracker.cash_7d of the same run's stamped inputs), CPBC kept as context.
             The rate is kept per head as "context" (explanation only).
  HR-MOVES   moves part = 0.5 x acted share + 0.5 x worked share of the judged moves. With fewer than MIN_JUDGED
             rows a half counts 0.5 and is flagged "too early" (a new head is not punished for having no history).
             A move is judged worked/not only after its horizon_days (SW-PROJECT); before that it stays open.
  HR-RELY    reliability = verdicts found / runs expected (daily heads from their first run ever, creative weekly on
             Sunday), minus 0.1 per hook refusal per run in the window, floored at 0. A missing run is a failed run.
  HR-DATA    data part = 1 - 0.2 x data gaps on the latest verdict (truth-gate data_first steps, VERIFY / UNKNOWN /
             CONFLICT / UNVERIFIED flags, Data head verified false), floored at 0.
  HR-PICK    weakest = lowest score among heads with 2+ runs in the window, 1+ for a weekly head (else all scored, flagged
             "new"); a head with no run before its first scheduled run (FIRST_DUE) is "not due" and has no score; ties go to the
             lower KPI part, then name. A head whose last review change is still inside its horizon is skipped
             (give the change time) unless its KPI got worse since that review.
  HR-CHANGE  the playbook change for the weakest head is classified: "propose" when it touches money or ads
             (budget, spend, bids, pause/launch/raise, kill or scale rules, R5/R7/R10, AH-AUTO-700); else "pr" for
             anything in the repo (.py, tests, .md); else "apply" for a prompt or doctrine .md under the swarm/head
             folders, which needs a backup copy first. Money/ads always wins: Andy decides those. Only the lines the change puts in
             count (an "In:" block, up to "Out:"); old lines it removes don't.
  HR-CARD    the scorecard (REVIEW_PATH) has SECTIONS, names the code's weakest head, and a "Change: apply|pr|propose"
             line that matches classify(); "apply" needs "Backup: <path>" that exists (hook H7 blocks finishing).
  HR-LOG     the hook appends every refusal in a head run to REFUSALS (jsonl: date, head, rule, tool).
  HR-BRIEF   (Andy 16 Dec 2026: "whenever you do the review, open the heads and have them read the reviews, and also
             have them improve based on it") after grading, `brief` writes BRIEFS_PATH: for every scored head the items
             that cost it points, from its own files: each data gap on its latest verdict (truth-gate do_now steps and
             VERIFY/UNKNOWN/CONFLICT/TRUTH flags), its own moves nobody acted on yet (chase or drop), hand-off cards
             other heads sent it that are unanswered (answering them is the sender's "acted"), missed runs, the KPI gap,
             and the review's playbook change when it targets this head. It prints one SW-RERUN row per head so the
             review wakes each head next ET hour to work its brief (rows go to swarm_events like any rerun). The row's
             payload carries that head's own brief as "brief", in the briefs file's shape ({date, heads: {head: ..}}), so
             a head in the project that did not run the review can save it and pass it to follow-check (23 Dec 2026).
  HR-FREEZE  (Andy 24 Dec 2026, card "Make all five, pause building") until FREEZE_UNTIL (Mon 11 Jan 2027) the review
             only grades: its scorecard says "Change: none" and "Frozen until 2027-01-11". A change is allowed only for a
             breakage, with a "Breakage: <what broke, with the run or id>" line. `frozen` compares the head prompts with
             the fingerprints taken at the freeze and prints every file that changed (exit 1).
  HR-WORKED  (same card) a move counts as worked only when its evidence names the payment, showed call or booking that
             proves it, with a tracker row or payment id (proof_ok). Otherwise it is "shipped, not proven": it counts as
             acted, never as worked.
  HR-FOLLOW  every head run (daily, rerun or event) while a brief is at most FOLLOW_DAYS old ends with
             `follow-check <head> <verdict.json>`: the verdict carries hr_followup {review, items: {id: {status, note}}}
             with every brief item for that head, status done (note = evidence: id, row, card, version), held or cant
             (note = why and who it waits on). Hook H9 blocks resolving until it printed "HR-FOLLOW ok <head>".

Usage: head_review.py frozen [manifest.json]                       did a head prompt change during the freeze?
       head_review.py sync <YYYY-MM-DD> [ledger.jsonl]            add new moves from verdicts to the ledger
       head_review.py grade <YYYY-MM-DD> <out.json> [ledger] [refusals] [extra.json]
       head_review.py classify <target_path> <change_text_file>
       head_review.py lint <scorecard.md> <scores.json>
       head_review.py brief <YYYY-MM-DD> [scores.json] [ledger] [changes.jsonl]   per-head briefs + rerun rows
       head_review.py follow-check <head> <verdict.json> [briefs.json] [today]      did this run work its brief?
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import swarm  # noqa: E402

PF = "/mnt/project-files"
HEADS = {  # head: (runs dir, KPI path in verdict, target, higher_is_better, cadence)
    "data-head": (f"{PF}/swarm/data-head/runs", "health", 90.0, True, "daily"),
    "ads-head": (f"{PF}/ads/ads-head/runs", "volume.cash_7d", swarm.CASH_GOAL_7D, True, "daily"),
    "show-head": (f"{PF}/swarm/show-head/runs", "showed_7d", float(swarm.SHOWED_GOAL_7D), True, "daily"),
    "close-head": (f"{PF}/swarm/close-head/runs", "cash_30d", swarm.CASH_GOAL, True, "daily"),
    "creative": (f"{PF}/ads/creative-head/runs", "concepts_queued", 10.0, True, "weekly"),
}
CONTEXT = {"ads-head": "account.cpbc_7d", "show-head": "show_rate_7d", "close-head": "close_rate_30d"}  # HR-VOLUME: shown, never graded
LEGACY = {  # HR-VOLUME: verdicts written before the volume fields existed
    "showed_7d": lambda v: (round(v["show_rate_7d"] * v["decided_7d"])
                            if isinstance(v.get("show_rate_7d"), (int, float)) and isinstance(v.get("decided_7d"), int)
                            else None),
    "cash_30d": lambda v: kpi_value(v, "grade.cash_window"),
    "volume.cash_7d": lambda v: kpi_value(v, "_legacy_inputs.tracker.cash_7d"),
}
PROMPTS = {"data-head": f"{PF}/swarm/data-head/data-head-prompt.md", "ads-head": f"{PF}/ads/ads-head/ads-head-prompt.md",
           "show-head": f"{PF}/swarm/show-head/show-head-prompt.md",
           "close-head": f"{PF}/swarm/close-head/close-head-prompt.md",
           "creative": f"{PF}/ads/creative-head/creative-head-prompt.md", "doctrine": f"{PF}/swarm/doctrine/massive-action.md"}
FIRST_DUE = {"creative": "2026-12-20"}  # first scheduled run (Sun 5:13 PM ET task); before it the head is "not due"
HR_DIR = f"{PF}/swarm/hr"
LEDGER = f"{HR_DIR}/moves-ledger.jsonl"
REFUSALS = f"{PF}/swarm/hook-refusals.jsonl"
REVIEW_PATH = HR_DIR + "/reviews/{date}.md"
SCORES_PATH = HR_DIR + "/reviews/{date}.scores.json"
BRIEFS_PATH = HR_DIR + "/reviews/{date}.briefs.json"
CHANGES = f"{HR_DIR}/changes.jsonl"
FOLLOW_DAYS = 3  # Fri -> Mon is the longest gap between reviews
SHORT = {"data-head": "Data", "ads-head": "Ads", "show-head": "Show", "close-head": "Close", "creative": "Creative"}
FOLLOW_STATUS = ("done", "held", "cant")
FREEZE_UNTIL = "2027-01-11"  # HR-FREEZE: the first day changes are open again
FROZEN = f"{HR_DIR}/frozen.json"  # {path: sha256} taken when the freeze began
RESULT = re.compile(r"\b(payments?(?:_id)?|paid|showed|booking|booked)\b", re.I)
_ID = r"(?=\w*\d|\w{14})"  # an id has a digit or is long; "unknown" and "in_progress" are neither
PROOF_ID = re.compile(rf"\brow [A-Z]{{0,2}}\d+|\b(?=\w*\d)[a-z0-9]{{28,}}\b|\bpay_{_ID}\w+|\b(ch|py|pi|in)_{_ID}\w{{8,}}|"
                      rf"\bpayment[ _]id[:= ]*{_ID}\w{{6,}}", re.I)
NOT_PROOF = re.compile(r"(\b(no\b(?![- ]?shows?\b)|not\b|never\b|without\b|cannot\b)|n['\u2019]t\b)[^.;|]{0,20}\b(payment|paid|showed|booking|booked)\b"
                       r"|\byet\b|\b(declined|refunded|failed) (payment|booking)\b"
                       r"|\b(payments?|paid|booking|booked)( (was|is|got|then|has))? (declined|failed)\b"
                       r"|\b(payments?|paid)\b[^.;|]{0,40}(?<!not )\brefunded\b", re.I)
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
DAY_MONTH = r"\b(\d{1,2}) (" + "|".join(MONTHS) + r")\b"
RUN_REF = (r"\b20\d\d-\d\d-\d\d(?!\d)|" + DAY_MONTH + r"|\b(run|exec|execution|id|card) #?\d{4,}|\b(PR|row) #?\d+"
           r"|\b(?=\w*\d)\w{8,}\b")  # HR-FREEZE: a date, run or id
WEIGHTS = {"kpi": 35, "moves": 30, "reliability": 20, "data": 15}
WINDOW = 7
MIN_JUDGED = 3
REVIEW_DAYS = (0, 2, 4)  # Mon, Wed, Fri
SECTIONS = ["Scores", "Weakest head", "Change", "Projection", "Verified against", "Next review"]
MONEY = re.compile(r"\b(budget|spend|spending|bid|bids|cost cap|pause|unpause|launch|raise|scale[- ]?(step|up|rule)|kill rule|"
                   r"R5|R7|R10|AH-AUTO|ads_math|ad set|adset)|\$\s?\d", re.I)
GAP = re.compile(r"VERIFY|UNKNOWN|CONFLICT|UNVERIFIED|TRUTH|DATA-", re.I)
MOVE_KEYS = ("moves", "next_moves", "proposals", "handoff", "breaches", "auto_pause", "hq_cards", "fixes")


def review_day(day):
    return dt.date.fromisoformat(str(day)[:10]).weekday() in REVIEW_DAYS


def kpi_value(verdict, path):
    cur = verdict
    for part in path.split("."):
        cur = cur.get(part) if isinstance(cur, dict) else None
    if isinstance(cur, (int, float)) and not isinstance(cur, bool):
        return float(cur)
    if path in LEGACY and isinstance(verdict, dict) and path.split(".")[0] not in verdict:
        old = LEGACY[path](verdict)
        return None if old is None else float(old)
    return None


def load_runs(runs_dir, today, window=WINDOW):
    """{date: verdict} for run dates in (today - window, today]. A Data head 'after' re-run wins over the first pass."""
    out, end = {}, dt.date.fromisoformat(today)
    try:
        names = os.listdir(runs_dir)
    except OSError:
        return out
    for name in names:
        try:
            d = dt.date.fromisoformat(name)
        except ValueError:
            continue
        if not (end - dt.timedelta(days=window) < d <= end):
            continue
        for rel in ("after/verdict.json", "verdict.json"):
            try:
                with open(os.path.join(runs_dir, name, rel)) as f:
                    v = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(v, dict):
                if "volume" not in v and v.get("head") == "ads-head":  # HR-VOLUME LEGACY: cash from stamped inputs
                    try:
                        with open(os.path.join(runs_dir, name, "inputs.json")) as f:
                            v["_legacy_inputs"] = {"tracker": (json.load(f).get("tracker") or {})}
                    except (OSError, ValueError, AttributeError):
                        pass
                out[name] = v
                break
    return out


def kpi_part(values, target, up):
    """values: KPI readings oldest first (None skipped). 0.0 and a flag when there is none."""
    vals = [v for v in values if v is not None]
    if not vals:
        return 0.0, ["no KPI read"]
    last = vals[-1]
    if up:
        att = min(1.0, max(0.0, last / target)) if target else 1.0
    else:
        att = 1.0 if last <= target else max(0.0, target / last) if last > 0 else 1.0
    if len(vals) < 2 or abs(vals[-1] - vals[0]) <= 1e-9 * max(1.0, abs(vals[0])):
        trend = 0.5
    else:
        trend = 1.0 if (vals[-1] > vals[0]) == up else 0.0
    return round(0.7 * att + 0.3 * trend, 4), []


def move_id(head, date, text):
    return hashlib.sha1(f"{head}|{date}|{text}".encode()).hexdigest()[:12]


def move_text(m):
    """One move as text. Rule rows (breach / hand-off / auto-pause) read 'action name: why' (dry run 14 Dec: bare
    ad set names were useless in the ledger)."""
    if isinstance(m, str):
        return m.strip()
    if not isinstance(m, dict):
        return ""
    t = m.get("move") or m.get("ask") or m.get("text") or m.get("note") or ""
    if not t and (m.get("action") or m.get("why")):
        t = " ".join(str(x) for x in (m.get("action"), m.get("name") or m.get("id")) if x)
        t = f"{t}: {m['why']}" if m.get("why") else t
    return str(t or m.get("name") or "").strip()


def moves_in(verdict):
    """Move texts a verdict proposed (not padded with levers: only the head's own moves count). The Ads card's
    lines repeat its breaches, so they count only when the verdict has no breaches."""
    out = []
    for key in MOVE_KEYS:
        for m in verdict.get(key) or []:
            t = move_text(m)
            if t and t not in out:
                out.append(t)
    if not verdict.get("breaches"):
        for t in (verdict.get("card") or {}).get("lines") or []:
            if str(t).strip() and t not in out:
                out.append(str(t).strip())
    return out


def sync(ledger_rows, runs_by_head):
    """New ledger rows for moves not yet in the ledger (acted/worked unknown until the review fills them). The same text
    again while the first ask is unjudged and inside its horizon is logged as "repeat_of" and never scored."""
    have = {r["id"] for r in ledger_rows}
    last = {(r["head"], r.get("move")): r for r in ledger_rows if not r.get("repeat_of")}
    new = []
    for head, runs in runs_by_head.items():
        for date in sorted(runs):
            for text in moves_in(runs[date]):
                mid = move_id(head, date, text)
                if mid not in have:
                    have.add(mid)
                    row = {"id": mid, "head": head, "date": date, "move": text[:300], "horizon_days": 7,
                           "acted": None, "worked": None, "evidence": ""}
                    ask = last.get((head, row["move"]))
                    if (ask and ask.get("acted") is not False and ask.get("worked") is None and abs(
                            (dt.date.fromisoformat(date) - dt.date.fromisoformat(ask["date"])).days)
                            < int(ask.get("horizon_days") or 7)):
                        row["repeat_of"] = ask["id"]
                    else:
                        last[head, row["move"]] = row
                    new.append(row)
    return new


def word_dates(text, near):
    """'10 Dec' dates as ISO, in the year closest to <near>. The reviewer's own 'HR 23 Dec:' stamp is not one."""
    year, month = int(near[:4]), int(near[5:7])
    out = []
    for d, name in re.findall(r"(?<!HR )" + DAY_MONTH, text, re.I):
        m = MONTHS.index(name.lower()) + 1
        out.append(f"{year + (m < month - 6) - (m > month + 6)}-{m:02d}-{int(d):02d}")
    return out


def proof_ok(row):
    """HR-WORKED: the evidence names a payment, showed call or booking and its row or id."""
    e = str(row.get("evidence") or "")
    if NOT_PROOF.search(e):
        return False
    moved = str(row.get("date") or "")
    iso = re.findall(r"\b20\d\d-\d\d-\d\d(?!\d)", e)
    if any(x < moved for x in iso):
        return False  # it happened before the move
    if moved and max(iso + word_dates(e, moved), default=moved) < moved:
        return False
    return bool(RESULT.search(e) and PROOF_ID.search(e))


def moves_part(rows, today):
    """rows: this head's ledger rows. acted share + worked share (judged only after the horizon)."""
    flags = []
    rows = [r for r in rows if not r.get("repeat_of")]
    acted = [r for r in rows if r.get("acted") is not None]
    end = dt.date.fromisoformat(today)
    unproven = [r for r in rows if r.get("worked") and not proof_ok(r)]
    if unproven:
        flags.append(f"{len(unproven)} shipped, not proven")
    judged = [r for r in rows if r.get("acted") and r.get("worked") is not None and r not in unproven
              and (end - dt.date.fromisoformat(r["date"])).days >= int(r.get("horizon_days") or 7)]
    if len(acted) >= MIN_JUDGED:
        a = sum(1 for r in acted if r["acted"]) / len(acted)
    else:
        a = 0.5
        flags.append("too early: acted")
    if len(judged) >= MIN_JUDGED:
        w = sum(1 for r in judged if r["worked"]) / len(judged)
    else:
        w = 0.5
        flags.append("too early: worked")
    return round(0.5 * a + 0.5 * w, 4), flags


def first_run(runs_dir):
    """The head's first run date ever, or None."""
    try:
        return min((n for n in os.listdir(runs_dir) if re.fullmatch(r"\d{4}-\d\d-\d\d", n)), default=None)
    except OSError:
        return None


def expected_runs(cadence, first, today):
    d0, d1 = dt.date.fromisoformat(first), dt.date.fromisoformat(today)
    days = [d0 + dt.timedelta(days=i) for i in range((d1 - d0).days + 1)]
    return max(1, len(days) if cadence == "daily" else sum(1 for d in days if d.weekday() == 6))


def reliability_part(run_dates, cadence, today, refusals, window=WINDOW, first=None):
    if not run_dates:
        return 0.0, ["no run in window"]
    start = max(min([*run_dates, first or run_dates[0]]), (dt.date.fromisoformat(today) - dt.timedelta(days=window - 1)).isoformat())
    exp = expected_runs(cadence, start, today)
    found = len([d for d in run_dates if d >= start])
    score = min(1.0, found / exp) - 0.1 * len(refusals) / max(1, found)
    flags = [] if found >= exp else [f"{exp - found} missed run(s)"]
    if refusals:
        flags.append(f"{len(refusals)} hook refusal(s)")
    return round(max(0.0, score), 4), flags


def data_gaps(verdict):
    n = len(((verdict.get("data_first") or {}).get("do_now")) or [])
    n += sum(1 for f in verdict.get("flags") or [] if GAP.search(str(f)))
    if verdict.get("head") == "data-head" and verdict.get("verified") is False:
        n += 1
    return n


def grade(today, runs_by_head, ledger_rows, refusal_rows, extra=None, first_runs=None):
    extra = extra or {}
    heads = {}
    for head, (_, path, target, up, cadence) in HEADS.items():
        runs = runs_by_head.get(head, {})
        x = extra.get(head) or {}
        dates = sorted(set(runs) | set(x.get("runs") or []))
        due = x.get("first_due") or FIRST_DUE.get(head)
        if not dates and due and today < due:
            heads[head] = {"score": None, "status": "not due", "first_due": due, "runs": 0, "flags": ["not due yet"]}
            continue
        vals = [kpi_value(runs[d], path) if d in runs else None for d in dates]
        for d, v in x.get("kpi") or []:
            if d in dates:
                vals[dates.index(d)] = v
        k, kf = kpi_part(vals, target, up)
        m, mf = moves_part([r for r in ledger_rows if r.get("head") == head], today)
        refs = [r for r in refusal_rows if r.get("head") == head and r.get("date", "") in dates]
        r, rf = reliability_part(dates, cadence, today, refs, first=(first_runs or {}).get(head))
        latest = runs[dates[-1]] if dates and dates[-1] in runs else {}
        gaps = data_gaps(latest) + int(x.get("data_gaps") or 0)
        dpart = max(0.0, 1 - 0.2 * gaps) if dates else 0.0
        total = round(k * WEIGHTS["kpi"] + m * WEIGHTS["moves"] + r * WEIGHTS["reliability"] + dpart * WEIGHTS["data"], 1)
        heads[head] = {"score": total, "kpi": k, "moves": m, "reliability": r, "data": round(dpart, 4),
                       "kpi_latest": next((v for v in reversed(vals) if v is not None), None), "kpi_target": target,
                       "kpi_name": path,
                       "context": ({CONTEXT[head]: kpi_value(latest, CONTEXT[head])} if head in CONTEXT else None),
                       "runs": len(dates), "last_run": dates[-1] if dates else None, "data_gaps": gaps, "flags": kf + mf + rf}
    return heads


def pick(heads, last_change=None, today=None):
    """HR-PICK. last_change: {head, date, horizon_days, kpi_at_review} of the previous review's change."""
    scored = {h: v for h, v in heads.items() if v.get("score") is not None}
    pool = {h: v for h, v in scored.items() if v["runs"] >= (1 if HEADS[h][4] == "weekly" else 2)}
    new = not pool
    pool = pool or dict(scored)
    lc = last_change or {}
    if lc.get("head") in pool and today and len(pool) > 1:
        age = (dt.date.fromisoformat(today) - dt.date.fromisoformat(lc["date"])).days
        h = pool[lc["head"]]
        up = HEADS[lc["head"]][3]
        then, now = lc.get("kpi_at_review"), h["kpi_latest"]
        worse = then is not None and now is not None and (now < then if up else now > then)
        if age < int(lc.get("horizon_days") or 7) and not worse:
            pool = {k: v for k, v in pool.items() if k != lc["head"]}
    weakest = min(pool, key=lambda k: (pool[k]["score"], pool[k]["kpi"], k))
    return {"weakest": weakest, "new": new}


def lines_in(text):
    """The new text of a change: the parts after each line 'In:' (up to 'Out:'), else all of it. Only what the change
    PUTS IN decides money/ads (dry run 14 Dec: old lines naming a 'spend gap' made a data fix a proposal)."""
    text = text or ""
    blocks = re.findall(r"^In:\s*$(.*?)(?=^Out:\s*$|\Z)", text, re.M | re.S)
    return "\n".join(blocks) if blocks else text


def classify(target, text):
    if MONEY.search(lines_in(text)):
        return "propose"
    target = str(target)
    if target.endswith(".md"):
        return "apply" if target.startswith((f"{PF}/swarm/", f"{PF}/ads/", "swarm/", "ads/")) else "pr"
    if target.endswith(".py") or "/tests/" in target or target.startswith(("tests/", ".claude/")):
        return "pr"
    return "propose"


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


def changed_files(manifest, digest=None):
    """HR-FREEZE: the frozen files whose content is not what it was when the freeze began."""
    def sha(p):
        if p.startswith("repo:"):  # the rules page and the code travel with the repo, wherever it is cloned
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", p[5:])
        try:
            with open(p, "rb") as f:
                return hashlib.sha256(f.read()).hexdigest()
        except OSError:
            return None
    return [p for p, h in sorted(manifest.items()) if (digest or sha)(p) != h]


def lint(text, scores, exists=os.path.isfile):
    """HR-CARD problems; [] = passes. scores: the grade file ({heads, weakest, ...})."""
    secs = sections(text or "")
    probs = [f"missing section '## {n}'" for n in SECTIONS if not secs.get(n, "").strip()]
    weak = scores.get("weakest")
    if weak and weak not in secs.get("Weakest head", ""):
        probs.append(f"'## Weakest head' must name {weak} (code pick)")
    for h, v in (scores.get("heads") or {}).items():
        if v.get("score") is not None and h not in secs.get("Scores", ""):
            probs.append(f"'## Scores' must list {h}")
    ch = secs.get("Change", "")
    frozen = str(scores.get("date") or "") < FREEZE_UNTIL if scores.get("date") else False
    changes = re.search(r"^\W*(Target:|In:|Change:\s*(?!none)\S)", ch, re.M | re.I)
    none = re.search(r"^Change:\s*none\b", ch, re.M | re.I) and FREEZE_UNTIL in ch and not changes
    broke = re.search(rf"^Breakage:(?=.*({RUN_REF}))\s*\S.{{14,}}", ch, re.M | re.I)
    if frozen and (none or not broke):  # HR-FREEZE
        if not none:
            probs.append(f"HR-FREEZE: '## Change' must say 'Change: none' and 'Frozen until {FREEZE_UNTIL}', with no "
                         "Target: or In: lines; only a breakage may be fixed, with 'Breakage: <what broke, with the run or id>'")
        return probs + lint_rest(secs)
    m = re.search(r"^Change:\s*(apply|pr|propose)\b", ch, re.M | re.I)
    t = re.search(r"^Target:\s*(\S+)", ch, re.M)
    if not m or not t:
        probs.append("'## Change' needs 'Target: <path>' and 'Change: apply|pr|propose'")
    else:
        want = classify(t.group(1), ch)
        if m.group(1).lower() != want:
            probs.append(f"change is '{m.group(1).lower()}' but HR-CHANGE says '{want}'")
        if m.group(1).lower() == "apply":
            b = re.search(r"^Backup:\s*(\S+)", ch, re.M)
            if not b or not exists(b.group(1)) or b.group(1) == t.group(1):
                probs.append("an applied change needs 'Backup: <path>' to an existing copy")
        if m.group(1).lower() == "pr" and not re.search(r"github\.com/\S+/pull/\d+|PR \d+", ch):
            probs.append("a pr change needs the PR link")
    return probs + lint_rest(secs)


def lint_rest(secs):
    probs = []
    proj = secs.get("Projection", "").lower()
    if not all(re.search(rf"\b{w}\b.*\d", proj, re.S) for w in ("short", "long")) or "because" not in proj:
        probs.append("'## Projection' needs short/long numbers and a because (SW-PROJECT)")
    if len(set(re.findall(r"\b(tracker|callix|meta|ghl|asana|slite|verdict|ledger)\b",
                          secs.get("Verified against", "").lower()))) < 2:
        probs.append("'## Verified against' must name 2+ sources")
    return probs


def item_id(head, date, kind, text):
    return hashlib.sha1(f"{head}|{date}|{kind}|{text}".encode()).hexdigest()[:8]


def gap_texts(verdict):
    """The data gaps data_gaps() counts, as text (same sources, same order)."""
    out = [str(t) for t in ((verdict.get("data_first") or {}).get("do_now")) or []]
    out += [str(f) for f in verdict.get("flags") or [] if GAP.search(str(f))]
    if verdict.get("head") == "data-head" and verdict.get("verified") is False:
        out.append("Data head record not verified")
    return out


def brief(today, scores, runs_by_head, ledger_rows, changes=()):
    """HR-BRIEF: {head: {score, parts, lowest, items: [{id, kind, text}]}} for every scored head."""
    heads = (scores or {}).get("heads") or {}
    end = dt.date.fromisoformat(today)
    out = {}
    for head, v in heads.items():
        if v.get("score") is None:
            continue
        items = []

        def add(kind, text):
            text = str(text).strip()[:400]
            if text and not any(i["text"] == text for i in items):
                items.append({"id": item_id(head, today, kind, text), "kind": kind, "text": text})
        runs = runs_by_head.get(head) or {}
        latest = runs[max(runs)] if runs else {}
        stale = runs and max(runs) < (v.get("last_run") or "")  # a newer run elsewhere was graded; its gaps aren't here
        for t in [] if stale else gap_texts(latest):
            add("data", t)
        short = SHORT.get(head, head)
        for r in ledger_rows:
            age = (end - dt.date.fromisoformat(r["date"])).days
            if age > WINDOW or r.get("acted") is True or r.get("repeat_of"):
                continue
            mv = str(r.get("move") or "")
            if r.get("head") == head and r.get("acted") is None and age >= 1:
                add("chase", f"get an answer or drop it with a reason: {mv}")
            if r.get("head") != head and re.search(rf"\[[A-Za-z]+\s*(?:→|->)\s*{short}\]", mv):
                add("answer", f"answer this hand-off from the {SHORT.get(r['head'], r['head'])} head: {mv}")
        for f in v.get("flags") or []:
            if "missed run" in f or "hook refusal" in f:
                add("reliability", f)
        if v.get("kpi_latest") is not None and v.get("kpi", 1) < 1:
            add("kpi", f"KPI {v['kpi_latest']} vs target {v.get('kpi_target')}: run the one move that closes the most "
                       "of this gap today (doctrine: truth first, then the move)")
        for c in changes or ():
            if c.get("head") == head and c.get("date") == today:
                add("change", f"new playbook step from today's review in {c.get('target')}: run it this run")
        parts = {k: v.get(k) for k in WEIGHTS}
        lowest = min((k for k in WEIGHTS if parts.get(k) is not None), key=lambda k: parts[k], default=None)
        out[head] = {"score": v["score"], "parts": parts, "lowest": lowest, "items": items}
    return out


def brief_event(head, today, b, path, now=None):
    """HR-BRIEF: the swarm_events row that wakes <head> next ET hour with its own brief in the payload, or None."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sentinel
    row = sentinel.rerun_event(head, f"HR review {today}: work your brief first ({path}); score {b['score']}, "
                                     f"lowest part {b['lowest']}", now, blocked="hr-brief")
    if row:  # own key: the head may already have a rerun queued for that hour (dedupe would drop ours)
        row["event_key"] = row["event_key"].replace("rerun:", "hr-brief:", 1)
        row["payload"] = json.dumps({**json.loads(row["payload"]), "brief": {"date": today, "heads": {head: b}}})
    return row


def follow_check(head, verdict, briefs, today=None):
    """HR-FOLLOW problems ([] = ok). briefs: the newest briefs file ({date, heads}) or None."""
    if not briefs or head not in (briefs.get("heads") or {}):
        return []
    if today and (dt.date.fromisoformat(today) - dt.date.fromisoformat(briefs["date"])).days > FOLLOW_DAYS:
        return []
    want = briefs["heads"][head]["items"]
    if not want:
        return []
    fu = verdict.get("hr_followup") or {}
    if fu.get("review") != briefs["date"]:
        return [f"verdict needs hr_followup for review {briefs['date']} (swarm/hr/reviews/{briefs['date']}.briefs.json)"]
    got = fu.get("items") or {}
    probs = []
    for it in want:
        g = got.get(it["id"])
        if not isinstance(g, dict) or g.get("status") not in FOLLOW_STATUS:
            probs.append(f"item {it['id']} ({it['kind']}) needs status done|held|cant")
        elif len(str(g.get("note") or "").strip()) < 8:
            probs.append(f"item {it['id']} needs a note (evidence when done, why and who it waits on when not)")
    return probs


def newest_briefs(today, reviews_dir=None):
    d = reviews_dir or os.path.dirname(BRIEFS_PATH)
    try:
        names = sorted(n for n in os.listdir(d) if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.briefs\.json", n) and n[:10] <= today)
    except OSError:
        return None
    if not names:
        return None
    with open(os.path.join(d, names[-1])) as f:
        return json.load(f)


def read_jsonl(path):
    """Rows of a jsonl file; [] when it doesn't exist. A broken line stops the run: read as empty it would lose every row."""
    rows = []
    try:
        with open(path) as f:
            for n, line in enumerate(f, 1):
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        raise ValueError(f"{path} line {n} is not valid JSON; fix that line and run again") from None
    except FileNotFoundError:
        pass
    return rows


def all_runs(today, window=WINDOW):
    return {h: load_runs(spec[0], today, window) for h, spec in HEADS.items()}


def main(argv):
    if len(argv) in (2, 3) and argv[1] == "frozen":
        path = argv[2] if len(argv) == 3 else FROZEN
        try:
            with open(path) as f:
                manifest = json.load(f)
        except (OSError, ValueError) as e:
            print(f"HR-FREEZE: no fingerprints at {path} ({type(e).__name__})")
            return 1
        changed = changed_files(manifest)
        print("\n".join("CHANGED since the freeze: " + p for p in changed) or f"HR-FREEZE ok: {len(manifest)} files unchanged")
        return 1 if changed else 0
    if len(argv) in (3, 4) and argv[1] == "sync":
        path = argv[3] if len(argv) == 4 else LEDGER
        rows = read_jsonl(path)
        new = sync(rows, all_runs(argv[2], 30))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a+") as f:
            f.seek(0)
            if rows and not f.read().endswith("\n"):
                f.write("\n")
            for r in new:
                f.write(json.dumps(r) + "\n")
        print(f"{sum(not r.get('repeat_of') for r in new)} new move(s); ledger has {len(rows) + len(new)}")
        return 0
    if 4 <= len(argv) <= 7 and argv[1] == "grade":
        today = argv[2]
        ledger = read_jsonl(argv[4] if len(argv) > 4 else LEDGER)
        refusals = read_jsonl(argv[5] if len(argv) > 5 else REFUSALS)
        extra = json.load(open(argv[6])) if len(argv) > 6 else {}
        heads = grade(today, all_runs(today), ledger, refusals, extra, {h: first_run(spec[0]) for h, spec in HEADS.items()})
        p = pick(heads, extra.get("last_change"), today)
        out = {"date": today, "review_day": review_day(today), "heads": heads, **p}
        with open(argv[3], "w") as f:
            json.dump(out, f, indent=1)
        print(json.dumps({h: v.get("score") for h, v in heads.items()}), "weakest:", p["weakest"])
        return 0
    if 3 <= len(argv) <= 6 and argv[1] == "brief":
        today = argv[2]
        scores = json.load(open(argv[3] if len(argv) > 3 else SCORES_PATH.format(date=today)))
        ledger = read_jsonl(argv[4] if len(argv) > 4 else LEDGER)
        changes = read_jsonl(argv[5] if len(argv) > 5 else CHANGES)
        heads = brief(today, scores, all_runs(today), ledger, changes)
        path = BRIEFS_PATH.format(date=today)
        with open(path, "w") as f:
            json.dump({"date": today, "heads": heads}, f, indent=1)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import sentinel
        for head, b in heads.items():
            print(f"{head}: {b['score']} lowest {b['lowest']}, {len(b['items'])} item(s)")
            if head in sentinel.EVENT_KEYS.values() and b["items"]:
                row = brief_event(head, today, b, path)
                print(json.dumps(row) if row else f"  no rerun row (outside {sentinel.RERUN_FIRST_H}-{sentinel.RERUN_LAST_H} ET):"
                      " the head works the brief on its next daily run")
        print(f"briefs: {path}")
        return 0
    if 4 <= len(argv) <= 6 and argv[1] == "follow-check":
        head, verdict = argv[2], json.load(open(argv[3]))
        from zoneinfo import ZoneInfo
        today = argv[5] if len(argv) > 5 else dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
        briefs = json.load(open(argv[4])) if len(argv) > 4 and argv[4] != "-" else newest_briefs(today)
        probs = follow_check(head, verdict, briefs, today)
        if probs:
            print("HR-FOLLOW: " + "; ".join(probs))
            if briefs and head in briefs.get("heads", {}):
                for it in briefs["heads"][head]["items"]:
                    print(f"  {it['id']} [{it['kind']}] {it['text']}")
            return 1
        print(f"HR-FOLLOW ok {head}")
        return 0
    if len(argv) == 4 and argv[1] == "classify":
        print(classify(argv[2], open(argv[3]).read()))
        return 0
    if len(argv) == 4 and argv[1] == "lint":
        probs = lint(open(argv[2]).read(), json.load(open(argv[3])))
        print("\n".join(probs) or "ok")
        return 1 if probs else 0
    print(__doc__.split("Usage:")[1].strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

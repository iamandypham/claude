"""Ad and sales numbers, computed one way.

  CPBC-ALL (F-039, Andy 30 Nov "All in CPBC is literally all bookings / all spend"): account CPBC = all bookings / all
      Meta spend. Never split into all-in vs ad-only; per-ad credit is only a floor.
  BANDS (AD RULES): scale under $300 CPBC, break-even $454 per tracker booking (7 Oct, agreed with Jeremy).
  KILL (ad change day): a set or ad is off once spend reaches its kill line with 0 qualifying bookings ($1,500 sets,
      $700 single tests).
  RANK (lesson 11 Nov): rank by booked calls and CPBC, never by qualified % alone.
  SETS (lesson 20 Nov): the 5-set cap counts effective_status ACTIVE only, never "spent in the window".
  PLAN-MIN (F-027): a combined plan total uses every lever at its minimum at the same time.
  RAISE-CAP-30 (Andy 6 Dec): +30% per set per day at most, today's earlier raises included.
  CASH (lesson): total cash is gross from all processors and can never be below cash collected.
  SHOW (Andy 25 Nov, rule SR-1): closer miss = showed; reschedule / cancel = cancelled; unknown is never a no-show.
  SHOW-CANCEL (Andy 14 Dec 2026 03:53Z, rule SR-2; supersedes SR-1's "cancelled is left out"): "cancels count as no
      shows since we paid for the bookings but didnt take it". Show rate = showed / all decided bookings (showed +
      no-show + cancelled, reschedules included); unknown is still left out. cancel_rate = cancelled / the same.
"""
import re
import math

SCALE_UNDER = 300.0
BREAK_EVEN = 454.0
SET_CAP = 5


def account_cpbc(total_spend, total_bookings):
    return math.inf if total_bookings <= 0 else total_spend / total_bookings


def band(cpbc):
    return "scale" if cpbc < SCALE_UNDER else "hold" if cpbc <= BREAK_EVEN else "over"


def kill(spend, qualifying_bookings, kill_line):
    return qualifying_bookings == 0 and spend >= kill_line


def rank_sets(sets):
    """sets: dicts with name, spend, bookings (qualified_pct is ignored on purpose)."""
    return sorted(sets, key=lambda s: (-s["bookings"], account_cpbc(s["spend"], s["bookings"]), s["name"]))


def active_sets(adsets):
    return [a for a in adsets if a.get("effective_status") == "ACTIVE"]


def over_set_cap(adsets):
    return len(active_sets(adsets)) > SET_CAP


def plan_total_at_minimum(levers):
    """levers: dicts with min and max daily value; returns the total the plan can promise."""
    return sum(l["min"] for l in levers)


def cash_ok(total_cash, cash_collected):
    return total_cash >= cash_collected


SHOWED = {"showed", "closer_miss", "our_miss", "held"}
NOSHOW = {"noshow", "no_show", "no-show"}
CANCELLED = {"cancelled", "canceled", "rescheduled", "moved"}


def outcome_class(outcome):
    o = str(outcome or "").strip().lower()
    return "showed" if o in SHOWED else "noshow" if o in NOSHOW else "cancelled" if o in CANCELLED else "unknown"


def show_rate(outcomes):
    """SR-2: showed / (showed + no-show + cancelled). Unknown is left out (never a no-show)."""
    c = [outcome_class(o) for o in outcomes]
    s, n, x = c.count("showed"), c.count("noshow"), c.count("cancelled")
    return None if s + n + x == 0 else s / (s + n + x)


def cancel_rate(outcomes):
    """SR-2: cancelled / (showed + no-show + cancelled); None when nothing is decided."""
    c = [outcome_class(o) for o in outcomes]
    s, n, x = c.count("showed"), c.count("noshow"), c.count("cancelled")
    return None if s + n + x == 0 else x / (s + n + x)


# REALLOCATE (lesson 13 Nov): a CPBC plan holds today's total daily spend and moves money within it.
def reallocate_ok(before, after, tol=0.01):
    """before/after: {set name: daily budget}. True when the total is unchanged."""
    return abs(sum(before.values()) - sum(after.values())) <= tol


# TEST-BUDGET (lesson 20 Nov): a launch test is about 10% of daily spend and stays under the daily goal.
def test_budget_ok(test_daily, total_daily, daily_goal):
    return test_daily <= 0.10 * total_daily + 1e-9 and test_daily < daily_goal


# CEILING (lesson 7 Nov): a test-spend ceiling binds every scenario; spend after the review time does not count as room.
def within_ceiling(scenarios, ceiling):
    return all(s <= ceiling for s in scenarios)


# CALLIX-GAP (lesson 11 Nov; two-sided 14 Dec after the tracker credited CA10 with 1 booking vs Callix 9): flag when
# tracker and Callix per-ad bookings differ by 25%+ of the larger, in either direction, on 3+ bookings.
def callix_gap_flag(tracker_bookings, callix_bookings):
    hi = max(tracker_bookings, callix_bookings)
    return hi >= 3 and abs(tracker_bookings - callix_bookings) / hi > 0.25


# AD-DRIVEN (lesson): a lead is ad-driven only when its decoded fbclid carries "adid".
def ad_driven(decoded_fbclid):
    return "adid" in str(decoded_fbclid or "").lower()


# RAISE-CAP-30 (Andy 6 Dec 2026 "30% is ad raise cap save everywhere"; supersedes +20%): a set's budget may rise at
# most 30% in one day, measured from its budget at the start of that day, so earlier raises today count toward it.
RAISE_CAP = 0.30


def raise_ok(start_of_day_budget, new_budget):
    """The cap only; the booking conditions for a raise are checked separately (rulebook R4)."""
    return new_budget <= start_of_day_budget * (1 + RAISE_CAP) + 1e-9


# SPEND-TOTAL-B9 (dreaming 258, Andy 21 Dec "Wait, 500 a day?"; Slite B9; eval F-068): a reply that touches a
# budget states the account total per day before -> after, and "hold spend" means the last total Andy approved,
# never a total the thread itself raised since.
_PAIR = r"\$\s?[\d,]+(?:\.\d+)?k?\s*(?:/day|per day|a day)?\s*(?:->|\u2192|to)\s*\$\s?[\d,]+(?:\.\d+)?k?\s*(?:/day|per day|a day)?"
_BEFORE_AFTER = re.compile(rf"\btotal\b[^\n$.]{{0,40}}{_PAIR}|{_PAIR}[^\n$.]{{0,40}}\btotal\b", re.I)


def spend_reply_ok(text, budget_changed):
    """A reply about a budget change passes only if it shows a before -> after dollar total."""
    if not budget_changed:
        return True
    return bool(_BEFORE_AFTER.search(text or ""))


def hold_target(last_approved_total, current_total):
    """'Hold spend' holds at the last total Andy approved; a rise the thread made since does not count."""
    return float(last_approved_total)


if __name__ == "__main__":
    print(__doc__.strip())
    print("Library module: import it (see check_copy.py for the command-line copy check).")

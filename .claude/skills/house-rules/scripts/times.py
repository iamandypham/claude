"""Times and windows.

  ET-ONLY (F-002, Andy 2 Oct "can we always speak in ET"): times shown to Andy are America/New_York with "ET".
  REVIEW-WINDOW (lesson): a 7-day read starts on the first full day after launch (launch 9 Nov -> 10-16 Nov).
  FOLLOWUP-48H (Andy 25 Oct): a Fathom follow-up draft more than 48 h after the call is stale.
  REBOOK-7D (F-006, Andy 2 Oct): a booking within 7 days of the same lead's last booking is a rebooking, not a new one.
"""
import datetime as dt
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def et_label(ms):
    t = dt.datetime.fromtimestamp(ms / 1000, ET)
    return t.strftime("%a %-d %b, %-I:%M %p") + " ET"


def review_window(launch_day):
    return launch_day + dt.timedelta(days=1), launch_day + dt.timedelta(days=7)


def followup_stale(call_end_ms, now_ms):
    return now_ms - call_end_ms > 48 * 3600 * 1000


def is_rebooking(prev_booking_day, new_booking_day):
    return prev_booking_day is not None and 0 <= (new_booking_day - prev_booking_day).days <= 7


if __name__ == "__main__":
    print(__doc__.strip())
    print("Library module: import it (see check_copy.py for the command-line copy check).")

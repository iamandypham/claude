"""Property tests for the weekday hook (.claude/hooks/weekday_check.py): fixes F-001 and F-011
("October 10th is Saturday, bro"; 13/20/27 Oct labelled Mondays)."""
import datetime as dt
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "hooks"))
import weekday_check as wc  # noqa: E402

DAY_NAMES = [["Mon", "Monday"], ["Tue", "Tues", "Tuesday"], ["Wed", "Wednesday"], ["Thu", "Thurs", "Thursday"],
             ["Fri", "Friday"], ["Sat", "Saturday"], ["Sun", "Sunday"]]
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
dates = st.dates(dt.date(2025, 1, 1), dt.date(2028, 12, 31))


@st.composite
def written(draw, d, weekday):
    wd = draw(st.sampled_from(DAY_NAMES[weekday]))
    style = draw(st.integers(0, 3))
    if style == 0:
        return "%s %d %s %d" % (wd, d.day, MON[d.month - 1], d.year)
    if style == 1:
        return "%s, %s %d, %d" % (wd, MON[d.month - 1], d.day, d.year)
    if style == 2:
        return "%s %s" % (wd, d.isoformat())
    return "%s %d %s" % (wd, d.day, MON[d.month - 1])  # no year: nearest to today


class WeekdayHook(unittest.TestCase):
    @settings(max_examples=400)
    @given(st.data(), dates, st.sampled_from(["Next send is ", "Deadline: ", "We go live ", ""]))
    def test_right_weekday_passes_wrong_one_blocked(self, data, d, lead):
        ref = d + dt.timedelta(days=data.draw(st.integers(-150, 150)))  # a yearless date resolves near "today"
        right = data.draw(written(d, d.weekday()))
        self.assertEqual(wc.problems(lead + right, ref if right[-4:].isdigit() is False else d), [], right)
        wrong = data.draw(written(d, (d.weekday() + data.draw(st.integers(1, 6))) % 7))
        self.assertTrue(wc.problems(lead + wrong, ref if wrong[-4:].isdigit() is False else d), wrong)

    @settings(max_examples=200)
    @given(st.data(), dates)
    def test_quoted_code_and_struck_text_skipped(self, data, d):
        wrong = data.draw(written(d, (d.weekday() + 1) % 7))
        for wrapped in ('"%s"' % wrong, "`%s`" % wrong, "~~%s~~" % wrong, "> %s" % wrong):
            self.assertEqual(wc.problems(wrapped, d), [], wrapped)


if __name__ == "__main__":
    unittest.main()

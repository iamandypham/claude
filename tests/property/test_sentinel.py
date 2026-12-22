"""Property tests for the swarm sentinel, dispatcher and Meta executor (Andy 14 Dec 2026 01:50Z / 01:52Z).
Rule ids: SW-SENTINEL, SW-DISPATCH, SW-COST, SW-KILL, SW-EXEC, SW-EVENTRUN (house-rules/scripts/sentinel.py), plus the
n8n Code nodes copied to tests/fixtures/n8n/23Jw80ESPSQMr2mn.json (executor) and BeiqAgsXeOCRoDZN.json (sentinel).
"""
import datetime as dt
import json
import os
import sys
import unittest

from hypothesis import assume, given, settings, strategies as st

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
sys.path.insert(0, HERE)
import n8n_node  # noqa: E402
import sentinel  # noqa: E402
import swarm  # noqa: E402
import truth_gate  # noqa: E402

needs_luxon = unittest.skipUnless(n8n_node.node_available() and n8n_node.luxon_available(),
                                  "luxon missing: npm install --prefix tests")
NOW = dt.datetime(2026, 12, 15, 17, 20, tzinfo=dt.timezone.utc)  # 12:20 PM ET Tue
NOW_MS = int(NOW.timestamp() * 1000)
TODAY_ET = "2026-12-15"
CTL_ON = [{"key": "swarm", "mode": "on", "changed_at": "2026-12-14T02:22:30Z"}]
SIGNALS = ["kill_line", "leads_pace", "test_booking", "cpbc_band", "roas_band", "payment", "hq_card", "rerun"]
OWNERS = ["ads-head", "show-head", "close-head", "cash-head", "none", "data-head"]

event = st.fixed_dictionaries({
    "event_key": st.text("abcdef0123456789:", min_size=3, max_size=12),
    "signal": st.sampled_from(SIGNALS + ["cpbc_baseline"]),
    "owner": st.sampled_from(OWNERS),
    "created_at": st.integers(0, 40).map(lambda h: (NOW - dt.timedelta(hours=h)).isoformat()),
    "test": st.booleans(),
    "summary": st.just("s"), "payload": st.just("{}")}).map(
    lambda e: {**e, "event_key": ("test:" if e["test"] else "") + e["event_key"]})  # as the n8n sentinel writes them


class ProjectTriggers(unittest.TestCase):
    @settings(max_examples=100)
    @given(st.lists(event, unique_by=lambda e: e["event_key"], max_size=20))
    def test_project_picks_its_own_head_tasks(self, events):  # SW-PROJECT-TRIGGERS (bg-clone took the heads 14 Dec)
        for proj in sentinel.PROJECT_HEAD_TRIGGERS:
            out = sentinel.dispatch(events, [], CTL_ON, NOW, project=proj)
            for w in out["wakes"]:
                self.assertEqual(w["trigger_id"], sentinel.PROJECT_HEAD_TRIGGERS[proj][w["head"]])
        ids = [t for m in sentinel.PROJECT_HEAD_TRIGGERS.values() for t in m.values()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse(set(ids) & sentinel.COORDINATOR_TRIGGERS)

    def test_environment_never_switches_project(self):  # the clone dispatcher's frozen prompt maps bg-marketing ids
        import subprocess
        path = os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts")
        code = "import sentinel, json; print(json.dumps(sentinel.HEAD_TRIGGERS))"
        out = subprocess.run([sys.executable, "-c", code], cwd=path, env={**os.environ, "BG_PROJECT": "bg-clone"},
                             capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), sentinel.PROJECT_HEAD_TRIGGERS["bg-marketing"])

    def test_hook_knows_every_project_head_task(self):  # H5 must accept either project's event tasks
        sys.path.insert(0, os.path.join(ROOT, ".claude", "hooks"))
        import project_rules
        ids = {t for m in sentinel.PROJECT_HEAD_TRIGGERS.values() for t in m.values()}
        self.assertEqual(project_rules.HEAD_EVENT_TRIGGERS, ids)


class Dispatch(unittest.TestCase):
    @settings(max_examples=200)
    @given(st.lists(event, unique_by=lambda e: e["event_key"], max_size=25), st.lists(st.sampled_from(["on", "off"]), min_size=1, max_size=3))
    def test_never_coordinator_and_only_head_tasks(self, events, modes):
        ctl = [{"key": "swarm", "mode": m, "changed_at": f"2026-12-14T0{i}:00:00Z"} for i, m in enumerate(modes)]
        out = sentinel.dispatch(events, [], ctl, NOW)
        for w in out["wakes"]:
            self.assertNotIn(w["trigger_id"], sentinel.COORDINATOR_TRIGGERS)  # SW-DISPATCH
            self.assertEqual(sentinel.HEAD_TRIGGERS[w["head"]], w["trigger_id"])
        if modes[-1] != "on":  # SW-KILL: newest row wins
            self.assertEqual(out["wakes"], [])

    @settings(max_examples=200)
    @given(st.lists(event, unique_by=lambda e: e["event_key"], max_size=30), st.integers(0, 6), st.integers(0, 10))
    def test_caps_hold(self, events, cap_head, cap_total):
        ctl = [{**CTL_ON[0], "cap_ads_head": cap_head, "cap_show_head": cap_head, "cap_close_head": cap_head,
                "cap_data_head": cap_head, "cap_total": cap_total}]
        rows, total = [], 0
        for hour in range(12):  # SW-COST: replay a day, hour by hour
            now = NOW.replace(hour=5) + dt.timedelta(hours=hour)
            batch = [{**e, "event_key": f"{e['event_key']}-{hour}", "created_at": now.isoformat()} for e in events]
            out = sentinel.dispatch(batch, rows, ctl, now)
            rows += [{**r, "at": now.isoformat()} for r in out["records"]]
            total = out["wakes_today"]
        per = {}
        for r in rows:
            if r["outcome"] == "woke":
                per.setdefault(r["owner"], set()).add(r["run_ref"])
        self.assertTrue(all(len(v) <= cap_head for v in per.values()))
        self.assertLessEqual(sum(len(v) for v in per.values()), cap_total)
        self.assertLessEqual(total, cap_total)

    @given(st.lists(event, unique_by=lambda e: e["event_key"], min_size=1, max_size=20))
    def test_each_event_handled_once(self, events):
        out1 = sentinel.dispatch(events, [], CTL_ON, NOW)
        rows = [{**r, "at": NOW.isoformat()} for r in out1["records"]]
        out2 = sentinel.dispatch(events, rows, CTL_ON, NOW + dt.timedelta(hours=1))
        self.assertEqual(out2["wakes"], [])  # dedupe by event_key
        keys = [r["event_key"] for r in out1["records"]]
        self.assertEqual(len(keys), len(set(keys)))

    @given(st.lists(event, unique_by=lambda e: e["event_key"], max_size=20))
    def test_baselines_tests_and_expired_never_wake(self, events):
        out = sentinel.dispatch(events, [], CTL_ON, NOW)
        woke = {e["event_key"] for w in out["wakes"] for e in w["events"]}
        for e in events:
            if e["owner"] == "none" or e["test"] or NOW - dt.datetime.fromisoformat(e["created_at"]) > dt.timedelta(hours=24):
                self.assertNotIn(e["event_key"], woke)

    def test_payment_goes_to_close_head_and_unknown_owner_queues(self):
        evs = [{"event_key": "pay:1", "signal": "payment", "owner": "cash-head", "created_at": NOW.isoformat()},
               {"event_key": "x:1", "signal": "hq_card", "owner": "hr-head", "created_at": NOW.isoformat()}]
        out = sentinel.dispatch(evs, [], CTL_ON, NOW)
        self.assertEqual([w["head"] for w in out["wakes"]], ["close-head"])
        self.assertIn({"event_key": "x:1", "owner": "hr-head", "outcome": "queued_no_head"}, out["records"])

    def test_e2e_test_wakes_never_use_caps(self):
        ctl = [{**CTL_ON[0], "cap_show_head": 1}]
        t = [{"event_key": "test:e2e:1", "signal": "e2e_test", "owner": "show-head", "test": True, "created_at": NOW.isoformat()}]
        self.assertEqual(sentinel.dispatch(t, [], ctl, NOW)["wakes"], [])  # never by default
        out = sentinel.dispatch(t, [], ctl, NOW, include_test=True)
        self.assertTrue(out["wakes"][0]["run_ref"].startswith("test:"))
        rows = [{**r, "at": NOW.isoformat()} for r in out["records"]]
        real = [{"event_key": "kill:1", "signal": "kill_line", "owner": "show-head", "created_at": NOW.isoformat()}]
        self.assertEqual(len(sentinel.dispatch(real, rows, ctl, NOW)["wakes"]), 1)  # cap 1 still free

    def test_yesterdays_dispatch_rows_still_dedupe(self):  # review F2: the task passes 48h of rows
        ev = {"event_key": "kill:1:14d", "signal": "kill_line", "owner": "ads-head", "test": False,
              "created_at": (NOW - dt.timedelta(hours=20)).isoformat()}
        row = {"event_key": "kill:1:14d", "owner": "ads-head", "outcome": "woke", "run_ref": "ads-head:x",
               "at": (NOW - dt.timedelta(hours=19)).isoformat()}  # dispatched yesterday ET
        self.assertEqual(sentinel.dispatch([ev], [row], CTL_ON, NOW)["wakes"], [])

    def test_missing_control_is_off(self):
        evs = [{"event_key": "k", "signal": "kill_line", "owner": "ads-head", "created_at": NOW.isoformat()}]
        self.assertEqual(sentinel.dispatch(evs, [], [], NOW)["wakes"], [])

    def test_data_cards_reach_the_data_head(self):
        """14 Dec: [Ads→Data] card 1221451356746961 made no swarm_events row (Data missing from the owner map)."""
        row = sentinel.hq_event("1221451356746961", "[Ads→Data] reconcile-ads-2026-W50: reconcile bookings")
        self.assertEqual(row["owner"], "data-head")

    @given(st.text(max_size=30), st.sampled_from(["Ads", "Show", "Close", "Cash", "Data", "Coordinator", "HR"]))
    def test_hq_event_owner_is_card_target(self, rest, to):
        row = sentinel.hq_event("1221", f"[Coordinator→{to}] {rest}")
        if to in sentinel.HQ_LABEL_OWNER:
            self.assertEqual(row["owner"], sentinel.HQ_LABEL_OWNER[to])
            self.assertEqual(row["event_key"], "hq:1221")
        else:
            self.assertIsNone(row)


class Rerun(unittest.TestCase):
    """SW-RERUN (Andy 15 Dec 2026 11:14 PM ET: heads run "as many times as possible in a day as needed to improve" their
    scoreboard)."""
    HEADS = ["ads-head", "show-head", "close-head", "data-head"]
    AT = dt.datetime(2026, 12, 15, 15, 30, tzinfo=dt.timezone.utc)  # 10:30 AM ET

    def test_held_work_reruns_next_hour(self):
        row = sentinel.rerun_check("ads-head", {"held": [{"id": "1"}], "account": {"cpbc_7d": 200}}, self.AT)
        self.assertEqual(row["event_key"], "rerun:ads-head:2026-12-15T11")
        self.assertEqual(row["owner"], "ads-head")
        self.assertEqual(row["created_at"], "2026-12-15T16:01:00+00:00")  # 11:01 AM ET, after the asking run's hour

    def test_behind_goal_only_reruns_later(self):
        row = sentinel.rerun_check("show-head", {"showed_7d": 12, "show_rate_7d": 0.31}, self.AT)
        self.assertEqual(row["event_key"], "rerun:show-head:2026-12-15T12")

    def test_same_blocks_back_off(self):
        v = {"held": [1, 2], "close_rate_30d": 0.25}
        first = sentinel.rerun_check("close-head", v, self.AT)
        prev = json.loads(first["payload"])["blocked"]
        again = sentinel.rerun_check("close-head", v, self.AT, prev_blocked=prev)
        self.assertEqual(again["event_key"], "rerun:close-head:2026-12-15T12")

    @given(st.sampled_from(HEADS))
    def test_on_goal_and_nothing_blocked_never_reruns(self, head):
        good = {"account": {"cpbc_7d": 240}, "roas": {"behind": False}, "showed_7d": swarm.SHOWED_GOAL_7D,
                "cash_30d": swarm.CASH_GOAL, "health": 95, "held": [], "fixes": []}
        self.assertIsNone(sentinel.rerun_check(head, good, self.AT))

    @given(st.floats(0.61, 1.0), st.floats(0.21, 1.0))
    def test_volume_behind_reruns_whatever_the_rate(self, show, close):
        """SW-VOLKPI (Andy 19 Dec: total output volume, not % vanity metrics): a high rate on few calls / little cash
        is still behind goal."""
        self.assertIsNotNone(sentinel.rerun_check("show-head", {"showed_7d": 5, "show_rate_7d": show}, self.AT))
        self.assertIsNotNone(sentinel.rerun_check("close-head", {"cash_30d": 9000.0, "close_rate_30d": close}, self.AT))

    @given(st.sampled_from(HEADS), st.integers(0, 23), st.integers(0, 59))
    def test_never_outside_hours_or_tomorrow(self, head, h, m):
        now = dt.datetime(2026, 12, 15, h, m, tzinfo=sentinel.ET)
        row = sentinel.rerun_check(head, {"held": [1]}, now)
        if row:
            at = dt.datetime.fromisoformat(row["created_at"]).astimezone(sentinel.ET)
            self.assertTrue(sentinel.RERUN_FIRST_H <= at.hour <= sentinel.RERUN_LAST_H)
            self.assertEqual(at.date(), now.date())
            self.assertGreater(at.strftime("%Y-%m-%dT%H"), now.strftime("%Y-%m-%dT%H"))  # never the asking run's hour

    def test_data_head_own_open_fixes_rerun(self):
        v = {"health": 95, "fixes": [{"owner": "data-head"}, {"owner": "jay"}]}
        self.assertIn("1 data fix", sentinel.rerun_check("data-head", v, self.AT)["summary"])
        self.assertIsNone(sentinel.rerun_check("data-head", {"health": 95, "fixes": [{"owner": "jay"}]}, self.AT))

    def test_future_rerun_waits_then_wakes_once(self):
        row = sentinel.rerun_check("ads-head", {"held": [1]}, self.AT)
        early = sentinel.dispatch([row], [], CTL_ON, self.AT + dt.timedelta(minutes=10))
        self.assertEqual((early["wakes"], early["records"]), ([], []))  # stays pending, no record
        later = sentinel.dispatch([row], [], CTL_ON, self.AT + dt.timedelta(minutes=35))
        self.assertEqual([w["head"] for w in later["wakes"]], ["ads-head"])

    def test_default_caps_allow_a_wake_every_hour(self):
        for head in self.HEADS:
            self.assertGreaterEqual(sentinel.DEFAULT_CAPS[head], sentinel.RERUN_LAST_H - sentinel.RERUN_FIRST_H + 1)

    def test_cli_prev_flag_parses(self):
        """SW-RERUN CLI: `rerun-check <head> <verdict.json> --prev "<blocked>"` (the documented form) used to crash
        parsing "--prev" as the time (16 Dec 2026 Data head 8 AM rerun)."""
        import os
        import subprocess
        import sys
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"health": 90, "fixes": [{"owner": "data-head"}]}, f)
        try:
            for extra in (["--prev", "1 data fix(es) open"], ["2026-12-16T13:08:00Z", "--prev", "x"]):
                out = subprocess.run([sys.executable, sentinel.__file__, "rerun-check", "data-head", f.name, *extra],
                                     capture_output=True, text=True)
                self.assertNotIn("Traceback", out.stderr)
                self.assertIn(out.returncode, (0, 1))
        finally:
            os.unlink(f.name)

    def test_data_fix_wakes_the_blocked_head(self):
        row = sentinel.rerun_event("ads-head", "data fixed: S2 booking counts", self.AT)
        self.assertEqual(row["owner"], "ads-head")
        self.assertIsNone(sentinel.rerun_event("coordinator", "x", self.AT))  # only heads, never the coordinator


BG = {"account_id": sentinel.ACCOUNT, "status": "ACTIVE", "effective_status": "ACTIVE", "daily_budget": 30000}
BREACH = {"sync_h": 2, "unknown_matches": 0, "windows": [{"spend": 900, "bookings": 0, "callix_bookings": 0}]}


class ExecCheck(unittest.TestCase):
    @given(st.integers(500, 10_000_00), st.floats(0.5, 2.0))
    def test_raise_cap_30(self, old, mult):
        req = {"action": "budget", "head": "ads-head", "approval": "card:x", "daily_budget_usd": round(old * mult) / 100}
        ok, _ = sentinel.exec_check(req, {**BG, "daily_budget": old}, TODAY_ET)
        self.assertEqual(ok, round(old * mult) <= int(old * 1.30) and round(old * mult) >= 500)

    @given(st.sampled_from(["pause", "resume", "budget", "draft"]), st.text("0123456789", min_size=1, max_size=16))
    def test_other_accounts_always_refused(self, action, acct):
        assume(acct != sentinel.ACCOUNT)
        req = {"action": action, "head": "h", "approval": "andy:yes", "daily_budget_usd": 300, "adset_id": "1",
               "creative_id": "2"}
        self.assertFalse(sentinel.exec_check(req, {**BG, "account_id": acct}, TODAY_ET, reads=BREACH)[0])

    @given(st.sampled_from(["resume", "budget", "draft"]), st.text(max_size=8))
    def test_spend_actions_need_approval(self, action, junk):
        assume(not junk.startswith(sentinel.APPROVAL_PREFIX))
        req = {"action": action, "head": "h", "approval": junk, "daily_budget_usd": 300, "rule": "AH-AUTO-700",
               "verdict_date": TODAY_ET}
        self.assertFalse(sentinel.exec_check(req, BG, TODAY_ET, reads=BREACH)[0])

    @given(st.integers(0, 2000), st.integers(0, 3), st.floats(0, 60), st.sampled_from(["ACTIVE", "PAUSED"]),
           st.sampled_from([None, 0, 1, 9]), st.sampled_from([None, 0, 1]))
    def test_auto_pause_only_on_own_verified_breach(self, spend, bk, sync, status, cx, unk):
        """AH-TRUTH: tracker 0 is not proof; Callix must also read 0 and no unknown booking may trace to the id."""
        req = {"action": "pause", "head": "ads-head", "rule": "AH-AUTO-700", "verdict_date": TODAY_ET}
        w = {"spend": spend, "bookings": bk}
        if cx is not None:
            w["callix_bookings"] = cx
        reads = {"sync_h": sync, "windows": [w]}
        if unk is not None:
            reads["unknown_matches"] = unk
        ok, _ = sentinel.exec_check(req, {**BG, "status": status, "effective_status": status}, TODAY_ET, reads=reads)
        self.assertEqual(ok, spend >= 700 and bk == 0 and sync < 26 and status == "ACTIVE" and cx == 0 and unk == 0)

    def test_dec14_ca10_tracker_zero_callix_nine_refused(self):
        req = {"action": "pause", "head": "ads-head", "rule": "AH-AUTO-700", "verdict_date": TODAY_ET}
        reads = {"sync_h": 1, "unknown_matches": 0, "windows": [{"spend": 1562, "bookings": 0, "callix_bookings": 9}]}
        self.assertFalse(sentinel.exec_check(req, BG, TODAY_ET, reads=reads)[0])

    def test_auto_pause_needs_todays_verdict_and_kill_switch(self):
        req = {"action": "pause", "head": "ads-head", "rule": "AH-AUTO-700", "verdict_date": "2026-12-14"}
        self.assertFalse(sentinel.exec_check(req, BG, TODAY_ET, reads=BREACH)[0])
        req["verdict_date"] = TODAY_ET
        self.assertTrue(sentinel.exec_check(req, BG, TODAY_ET, reads=BREACH)[0])
        off = [{"key": "swarm", "mode": "off", "changed_at": "2026-12-15T00:00:00Z"}]
        self.assertFalse(sentinel.exec_check(req, BG, TODAY_ET, ctl_rows=off, reads=BREACH)[0])


# ---- n8n Code nodes (executor 23Jw80ESPSQMr2mn) ----
EXE = "23Jw80ESPSQMr2mn"
KEY = "KEY_PLACEHOLDER"


def validate(body, headers=None, ctl=CTL_ON):
    return n8n_node.run(n8n_node.code(EXE, "Validate"), {"Exec in": [{"body": body, "headers": headers or {}}],
                        "Control": ctl}, now_ms=NOW_MS, execution={"id": "1", "mode": "production"})


def tracker(sync="12/15/2026, 11:00:00 AM · 0 changes", rows=()):
    head = [[""] * 8 for _ in range(26)]
    head[1] = ["", "", "", "", "", "", sync, ""]
    return [{"values": head + [list(r) for r in rows]}]


def ads_record(row_id="111111111111111", callix=0, health=100, traced=True, sets=None, date=None, unknown=0):
    """Data head stamped ads record as the builder endpoint returns it (Auto record node)."""
    nums = {"date": date or TODAY_ET, "health": health, "unknown_traced": traced,
            "sets": sets if sets is not None else [{"id": "9", "bookings_14d": 10, "callix_bookings_14d": 10}],
            "ads": [{"id": row_id, "bookings_14d": 0, "callix_bookings_14d": callix, "callix_bookings_life": callix,
                     "unknown_matches": unknown}]}
    return [{"head": "ads", "stamp": "s", "numbers_json": json.dumps(nums)}]


def guard(v, before, spend=None, trk=None, rec=None):
    nodes = {"Validate": v, "Before": before, "Auto spend": spend or [{"data": []}] * len(before),
             "Auto tracker": trk or tracker(), "Auto record": rec if rec is not None else ads_record()}
    return n8n_node.run(n8n_node.code(EXE, "Guard"), nodes, now_ms=NOW_MS, execution={"id": "1", "mode": "production"})


@needs_luxon
class ExecutorNodes(unittest.TestCase):
    def test_validate_refusals(self):
        base = {"action": "pause", "head": "ads-head", "ids": ["120252596988510295"], "approval": "card:1"}
        self.assertEqual(validate(base)[0]["refusal"], "bad or missing key")
        self.assertEqual(validate({**base, "key": KEY})[0]["refusal"], "bad or missing key")  # header only (F8)
        off = [{"key": "swarm", "mode": "off", "changed_at": "2026-12-15T00:00:00Z"}]
        self.assertIn("kill switch", validate(base, {"x-swarm-key": KEY}, off)[0]["refusal"])
        self.assertIn("kill switch", validate(base, {"x-swarm-key": KEY}, [])[0]["refusal"])
        # F1: production takes no approval refs (unverifiable); only AH-AUTO-700 pauses write, the rest dry-run
        self.assertIn("approval refs are not accepted", validate(base, {"x-swarm-key": KEY})[0]["refusal"])
        self.assertFalse(validate({**base, "dry_run": True}, {"x-swarm-key": KEY})[0]["refused"])
        nobody = {**base, "approval": ""}
        self.assertIn("AH-AUTO-700", validate(nobody, {"x-swarm-key": KEY})[0]["refusal"])
        auto = {**nobody, "rule": "AH-AUTO-700", "verdict_date": TODAY_ET}
        self.assertFalse(validate(auto, {"x-swarm-key": KEY})[0]["refused"])
        for action in ("resume", "budget", "draft"):
            b = {**auto, "action": action, "approval": "andy:yes", "daily_budget_usd": 300,
                 "adset_id": "120252486473730295", "creative_id": "5071194169775098", "name": "n"}
            self.assertTrue(validate(b, {"x-swarm-key": KEY})[0]["refused"], action)
        sneak = {**base, "approval": "test:x"}  # a test: ref never pauses a live ad in production
        self.assertTrue(validate(sneak, {"x-swarm-key": KEY})[0]["refused"])
        self.assertFalse(validate({**sneak, "dry_run": True}, {"x-swarm-key": KEY})[0]["refused"])

    def test_validate_kill_switch_by_created_at(self):  # F6: newest by the table's createdAt, not typed changed_at
        auto = {"action": "pause", "head": "ads-head", "ids": ["1"], "approval": "", "rule": "AH-AUTO-700",
                "verdict_date": TODAY_ET}
        forged = [{"key": "swarm", "mode": "off", "changed_at": "2026-12-15T00:00:00Z", "createdAt": "2026-12-15T10:00:00Z"},
                  {"key": "swarm", "mode": "on", "changed_at": "2099-01-01T00:00:00Z", "createdAt": "2026-12-14T01:00:00Z"}]
        self.assertIn("kill switch", validate(auto, {"x-swarm-key": KEY}, forged)[0]["refusal"])
        self.assertEqual(sentinel.control(forged)["mode"], "off")

    @given(st.text("0123456789", min_size=1, max_size=16))
    @settings(max_examples=25, deadline=None)
    def test_guard_refuses_other_accounts(self, acct):
        assume(acct != sentinel.ACCOUNT)
        v = [{"action": "pause", "id": "1", "approval": "card:1", "dry_run": True}]
        out = guard(v, [{"id": "1", "account_id": acct, "status": "ACTIVE"}])
        self.assertTrue(out[0]["refused"])

    @given(st.integers(500, 100_000), st.integers(50, 200))
    @settings(max_examples=40, deadline=None)
    def test_guard_raise_cap(self, old, pct):
        new_usd = round(old * pct / 100) / 100
        v = [{"action": "budget", "id": "1", "approval": "card:1", "dry_run": True, "daily_budget_usd": new_usd}]
        out = guard(v, [{"id": "1", "account_id": sentinel.ACCOUNT, "status": "ACTIVE", "daily_budget": str(old)}])[0]
        self.assertEqual(not out.get("refused"), round(new_usd * 100) <= int(old * 1.30))

    OTHER_BOOKING = ["q", "", "Meta", "", "999999999999999", "", "2026-12-12"]  # another ad: tracker dates are ISO

    def _auto(self, status="ACTIVE", spend="900", tracker_rows=(OTHER_BOOKING,), sync=None, campaign="120200000000000001",
              rec=None):
        v = [{"action": "pause", "id": "111111111111111", "approval": "", "rule": "AH-AUTO-700", "dry_run": False}]
        before = [{"id": "111111111111111", "account_id": sentinel.ACCOUNT, "status": status, "effective_status": status,
                   "campaign_id": campaign}]
        spend_rows = [{"data": [{"ad_id": "111111111111111", "spend": spend, "date_start": "2026-12-02"},
                                {"ad_id": "111111111111111", "spend": spend, "date_start": "2026-10-15"}]}]
        trk = tracker(sync, tracker_rows) if sync else tracker(rows=tracker_rows)
        return guard(v, before, spend_rows, trk, rec)[0]

    def test_guard_auto_pause_truth_gate(self):
        """AH-TRUTH (14 Dec): tracker 0 is not proof. Record must be today's, health >= 70, coverage >= 80%,
        unknowns traced, Callix 0 for the id (13 Dec: CA10 tracker 1 vs Callix 9; sets 42 vs 102; health 25)."""
        self.assertEqual(self._auto()["post"], {"status": "PAUSED"})
        self.assertIn("Callix shows 9", self._auto(rec=ads_record(callix=9))["refusal"])
        self.assertIn("data health 25", self._auto(rec=ads_record(health=25))["refusal"])
        gap = [{"id": "9", "bookings_14d": 42, "callix_bookings_14d": 102}]
        self.assertIn("42 bookings vs Callix 102", self._auto(rec=ads_record(sets=gap))["refusal"])
        self.assertIn("not traced", self._auto(rec=ads_record(traced=False))["refusal"])
        self.assertIn("not today", self._auto(rec=ads_record(date="2026-12-01"))["refusal"])
        self.assertIn("no stamped", self._auto(rec=[{}])["refusal"])
        self.assertIn("traces to", self._auto(rec=ads_record(unknown=1))["refusal"])
        self.assertIn("not in the stamped", self._auto(rec=ads_record(row_id="222"))["refusal"])

    def test_guard_auto_pause_recheck(self):
        self.assertEqual(self._auto()["post"], {"status": "PAUSED"})  # $900, 0 bookings, synced 1h20 ago
        self.assertIn("not ACTIVE", self._auto(status="PAUSED")["refusal"])
        self.assertIn("no $700", self._auto(spend="650")["refusal"])
        booked = [["p", "", "Meta", "", "111111111111111", "", "2026-12-10"]]
        self.assertIn("no $700", self._auto(tracker_rows=booked)["refusal"])
        self.assertIn("tracker sync", self._auto(sync="12/13/2026, 9:00:04 PM · 0 changes")["refusal"])
        self.assertIn("not an ad or ad set", self._auto(campaign=None)["refusal"])  # review F9: no campaign pauses
        us_dates = [["q", "", "Meta", "", "999999999999999", "", "12/12/2026"]]
        self.assertIn("no ISO Booked Dates", self._auto(tracker_rows=us_dates)["refusal"])  # review F10


# ---- n8n Code node (sentinel BeiqAgsXeOCRoDZN Decide) ----
SEN = "BeiqAgsXeOCRoDZN"


def record(ads=(), fresh="verified", cpbc=291.47, cash=18000, spend=19921.72, age_min=6, tamper=False, leads=None,
           health=None, bookings_7d=None, unknown_7d=None, sets=()):
    import hashlib
    nums = {"ads": list(ads), "sets": list(sets), "account": {"cpbc_7d": cpbc}, "leads_today": leads,
            "tracker": {"synced_hours_ago": 1, "cash_mtd": cash, "spend_mtd": spend},
            "freshness": {"spend": fresh, "bookings": fresh, "meta_status": fresh}}
    if health is not None:
        nums["health"] = health
    if bookings_7d is not None:
        nums["tracker"].update({"bookings_7d": bookings_7d, "unknown_bookings_7d": unknown_7d or 0})
    nj = json.dumps(nums)
    stamp = hashlib.sha256(nj.encode()).hexdigest()
    return {"numbers_json": nj, "stamp": stamp, "record_hash": ("0" * 64 if tamper else stamp),
            "built_at": (NOW - dt.timedelta(minutes=age_min)).isoformat()}


def decide(rec, recent=(), tracker_rows=(), mode="production", leads_actions=None, now=None):
    nodes = {"Control": CTL_ON, "Recent events": list(recent), "Record hash": [rec],
             "Tracker rows": [{"values": [list(r) for r in tracker_rows]}],
             "Meta today": [{"data": leads_actions or []}]}
    now_ms = int(now.timestamp() * 1000) if now else NOW_MS
    out = n8n_node.run(n8n_node.code(SEN, "Decide"), nodes, now_ms=now_ms, execution={"id": "1", "mode": mode})
    return [o for o in out if not o.get("_none")], out[0]["_status"]


AD = {"id": "120252596988510295", "name": "NOFILM-T2 | K3b", "meta_status": "ACTIVE", "spend_14d": 820,
      "bookings_14d": 0, "spend_life": 820, "bookings_life": 0, "callix_bookings_14d": 0}


@needs_luxon
class SentinelDecide(unittest.TestCase):
    def test_kill_line_from_verified_record_once(self):
        evs, st_ = decide(record([AD], leads=5))
        kill = [e for e in evs if e["signal"] == "kill_line"]
        self.assertEqual(len(kill), 1)
        self.assertEqual(kill[0]["owner"], "ads-head")
        again, _ = decide(record([AD], leads=5), recent=[{**e, "test": False} for e in evs])
        self.assertEqual([e for e in again if e["owner"] != "none"], [])  # deduped, nothing new
        self.assertEqual(kill[0]["event_key"], "kill:" + AD["id"] + ":14d")  # F4: once per breach, not per day
        fresh_later = record([AD], leads=5, age_min=6 - 2 * 24 * 60)  # record fresh two days on
        later, st2 = decide(fresh_later, recent=[{**e, "test": False} for e in evs], now=NOW + dt.timedelta(days=2))
        self.assertIn("record", st2["note"])
        self.assertNotIn("stale", st2["note"])
        self.assertFalse([e for e in later if e["signal"] == "kill_line"])

    def test_no_events_from_bad_record(self):
        for rec in (record([AD], tamper=True), record([AD], age_min=120), record([AD], fresh="stale")):
            evs, _ = decide(rec)
            self.assertFalse([e for e in evs if e["signal"] == "kill_line"])

    @given(st.floats(100, 900), st.floats(0.2, 4))
    @settings(max_examples=30, deadline=None)
    def test_still_behind_never_wakes(self, cpbc, roas):
        """Same bands as the last baseline = no owner event (SW-SENTINEL: 'still behind' is never an event)."""
        first, _ = decide(record(cpbc=cpbc, cash=roas * 10000, spend=10000, leads=8))
        recent = [{**e, "test": False, "created_at": (NOW - dt.timedelta(hours=1)).isoformat()} for e in first]
        later, _ = decide(record(cpbc=cpbc, cash=roas * 10000, spend=10000, leads=8), recent=recent)
        self.assertTrue(all(e["owner"] == "none" for e in first))
        self.assertEqual(later, [])

    def test_roas_drop_wakes_rise_does_not(self):
        base = [{"event_key": "roasbase:2026-12:1x:x", "signal": "roas_baseline", "owner": "none", "test": False,
                 "payload": json.dumps({"band": "1x"}), "created_at": (NOW - dt.timedelta(hours=1)).isoformat()}]
        down, _ = decide(record(cash=9000, spend=10000, leads=8), recent=base)
        self.assertEqual([e["signal"] for e in down if e["owner"] != "none"], ["roas_band"])
        up, _ = decide(record(cash=25000, spend=10000, leads=8), recent=base)
        self.assertEqual([e for e in up if e["owner"] != "none"], [])

    def test_test_runs_never_touch_real_keys(self):
        evs, st_ = decide(record([AD], leads=5), mode="manual")
        self.assertTrue(st_["test"])
        self.assertTrue(all(e["event_key"].startswith("test:") and e["test"] for e in evs))

    def test_payment_event(self):
        row = ["P", "", "Meta", "", "1", "", "2026-12-01", "", "", "", "", "", "$5,000", "2026-12-15"]
        evs, _ = decide(record(leads=8), tracker_rows=[row])
        pay = [e for e in evs if e["signal"] == "payment"]
        self.assertEqual(len(pay), 1)
        self.assertEqual(pay[0]["owner"], "cash-head")

    @given(st.integers(0, 23), st.integers(0, 3))
    @settings(max_examples=24, deadline=None)
    def test_leads_pace_only_noon_to_5pm_et(self, hour_et, leads):
        """SW-SENTINEL leads_pace: under 4 leads wakes the Ads head only between 12:00 and 16:59 ET."""
        now = dt.datetime(2026, 12, 15, hour_et, 20, tzinfo=dt.timezone(dt.timedelta(hours=-5)))
        rec = record(leads=leads)
        rec["built_at"] = (now - dt.timedelta(minutes=6)).isoformat()
        evs, _ = decide(rec, now=now)
        fired = [e for e in evs if e["signal"] == "leads_pace"]
        self.assertEqual(len(fired), 1 if 12 <= hour_et < 17 else 0)

    def _leads_at(self, hour_et, leads, budgets):
        now = dt.datetime(2026, 12, 15, hour_et, 20, tzinfo=dt.timezone(dt.timedelta(hours=-5)))
        rec = record(leads=leads, sets=[{"id": str(i), "status": s, "daily_budget": b} for i, (s, b) in enumerate(budgets)])
        rec["built_at"] = (now - dt.timedelta(minutes=6)).isoformat()
        return [e for e in decide(rec, now=now)[0] if e["signal"] == "leads_pace"]

    @given(st.integers(0, 23), st.integers(0, 5), st.lists(st.integers(20, 900), min_size=1, max_size=4))
    @settings(max_examples=60, deadline=None)
    def test_leads_pace_low_budget_waits_for_9pm_zero(self, hour_et, leads, budgets):
        """SW-LEADS-LOW: active budgets under $1,000/day wake the Ads head only on 0 leads at 9-10 PM ET; else 4 by noon."""
        want = (21 <= hour_et < 23 and leads == 0) if sum(budgets) < 1000 else (12 <= hour_et < 17 and leads < 4)
        fired = self._leads_at(hour_et, leads, [("ACTIVE", b) for b in budgets] + [("PAUSED", 5000)])
        self.assertEqual(len(fired), int(want))

    def test_leads_pace_low_budget_replay(self):
        """17-22 Dec at noon ($460/day: 3, 1, 2, 3, 0, 1 leads) no longer wakes; an unreadable budget keeps the noon line."""
        live = [("ACTIVE", 40), ("ACTIVE", 300), ("ACTIVE", 120)]
        for leads in (3, 1, 2, 3, 0, 1):
            self.assertEqual(self._leads_at(12, leads, live), [])
        self.assertIn("$460/day", self._leads_at(21, 0, live)[0]["summary"])
        self.assertEqual(len(self._leads_at(12, 1, live + [("ACTIVE", None)])), 1)

    def test_data_block_wakes_data_head_once_a_day(self):
        """SW-DATABLOCK (Andy 21 Dec): 8 of 37 unsourced (21.6%) wakes the Data head; 2 of 37 does not."""
        evs, _ = decide(record(leads=8, health=80, bookings_7d=37, unknown_7d=8))
        blk = [e for e in evs if e["signal"] == "data_block"]
        self.assertEqual(len(blk), 1)
        self.assertEqual(blk[0]["owner"], "data-head")
        self.assertIn("TG-UNKNOWN 8/37", blk[0]["summary"])
        again, _ = decide(record(leads=8, health=80, bookings_7d=37, unknown_7d=8), recent=[{**e, "test": False} for e in evs])
        self.assertFalse([e for e in again if e["signal"] == "data_block"])  # same reasons, same day: no second wake
        worse, _ = decide(record(leads=8, health=60, bookings_7d=37, unknown_7d=8), recent=[{**e, "test": False} for e in evs])
        self.assertEqual(len([e for e in worse if e["signal"] == "data_block"]), 1)  # a new reason wakes it again
        ok, _ = decide(record(leads=8, health=80, bookings_7d=37, unknown_7d=2))
        self.assertFalse([e for e in ok if e["signal"] == "data_block"])
        self.assertEqual(sentinel.SIGNAL_OWNER["data_block"], "data-head")

    @given(st.integers(0, 100), st.integers(1, 60), st.integers(0, 60), st.integers(0, 40), st.integers(0, 40))
    @settings(max_examples=40, deadline=None)
    def test_data_block_matches_truth_gate(self, health, bk, unk, tr, cx):
        """Sentinel data_block fires exactly when truth_gate.py would block on health / unknown / coverage."""
        unk = min(unk, bk)
        sets = [{"id": "1", "bookings_14d": tr, "callix_bookings_14d": cx}]
        evs, _ = decide(record(leads=8, health=health, bookings_7d=bk, unknown_7d=unk, sets=sets))
        fired = bool([e for e in evs if e["signal"] == "data_block"])
        expect = health < truth_gate.HEALTH_MIN or unk / bk > truth_gate.UNKNOWN_MAX or (cx > 0 and tr / cx < truth_gate.COVER_MIN)
        self.assertEqual(fired, expect)

    def test_dispatcher_fires_only_on_real_head_events(self):  # sentinel -> dispatcher API fire (14 Dec 03:40Z)
        def fire(items, mode="production"):
            return n8n_node.run(n8n_node.code(SEN, "Real event?"), {"Decide": items}, now_ms=NOW_MS,
                                execution={"id": "1", "mode": mode})
        real = {"event_key": "kill:1:14d", "owner": "ads-head", "test": False}
        self.assertEqual(fire([real])[0]["events"], 1)
        self.assertEqual(fire([real], mode="manual"), [])
        self.assertEqual(fire([{"_none": True}]), [])
        self.assertEqual(fire([{**real, "owner": "none"}, {**real, "test": True}]), [])

    def test_real_event_marks_claim_hour(self):
        out = n8n_node.run(n8n_node.code(SEN, "Real event?"), {"Decide": [{"event_key": "kill:1:14d", "owner": "ads-head", "test": False}]},
                           now_ms=NOW_MS, execution={"id": "1", "mode": "production"}, full=True)
        self.assertTrue(out["staticData"].get("lastFireHourET"))

    @given(st.sampled_from(["data-head", "ads-head", "show-head", "close-head", "none"]), st.booleans(), st.booleans(),
           st.integers(0, 30 * 60))
    @settings(max_examples=60, deadline=None)
    def test_pending_hq_card_fires_dispatcher(self, owner, dispatched, test, age_min):
        """Andy 15 Dec ("the data head didn't immediately wake"): a head-pushed event with no swarm_dispatch row fires the
        dispatcher on the next 5-min poll once it is 2 min old and under 24h; never for owner none, test rows, done keys."""
        ev = {"event_key": "hq:1", "signal": "hq_card", "owner": owner, "test": test,
              "created_at": (NOW - dt.timedelta(minutes=age_min)).isoformat()}
        disp = [{"event_key": "hq:1", "outcome": "woke"}] if dispatched else [{"event_key": "other"}]
        out = n8n_node.run(n8n_node.code(SEN, "Undispatched?"), {"Pending events": [ev], "Dispatched rows": disp},
                           now_ms=NOW_MS, execution={"id": "1", "mode": "production"})
        want = owner != "none" and not test and not dispatched and 2 <= age_min < 24 * 60
        self.assertEqual(bool(out), want)

    def test_pending_fire_cooldown_and_never_manual(self):
        ev = {"event_key": "hq:1", "owner": "data-head", "test": False, "created_at": (NOW - dt.timedelta(minutes=5)).isoformat()}
        nodes = {"Pending events": [ev], "Dispatched rows": []}
        run = lambda static, mode="production": n8n_node.run(n8n_node.code(SEN, "Undispatched?"), nodes, now_ms=NOW_MS,
                                                            static=static, execution={"id": "1", "mode": mode}, full=True)
        self.assertEqual(run({}, "manual")["out"], [])
        first = run({})
        self.assertEqual(len(first["out"]), 1)
        self.assertEqual(run(first["staticData"])["out"], [])  # within the 20-min cooldown
        self.assertEqual(len(run({"lastFireAt": NOW_MS - 21 * 60000})["out"]), 1)  # cooldown over (minute claim key)

    def test_one_wake_with_many_cards_counts_once_without_run_ref(self):
        """15 Dec: the dispatcher wrote rows without run_ref; two cards in one Data head wake used up its cap of 2."""
        at = "2026-12-15T12:49:00Z"
        rows = [{"event_key": k, "owner": "data-head", "outcome": "woke", "at": at} for k in ("hq:1", "hq:2")]
        ev = [{"event_key": "hq:3", "owner": "data-head", "created_at": "2026-12-15T13:02:00Z", "test": False}]
        out = sentinel.dispatch(ev, rows, [{"key": "swarm", "mode": "on"}], now=dt.datetime(2026, 12, 15, 13, 5, tzinfo=dt.timezone.utc),
                                project="bg-clone")
        self.assertEqual([w["head"] for w in out["wakes"]], ["data-head"])

    def test_builder_stale_wakes_data_head(self):
        """Data head ask 14 Dec: record over 2h old, or 2 misses in a row, wakes data-head once per 6h."""
        old, _ = decide(record(leads=8, age_min=150))
        b = lambda evs: [(e["signal"], e["owner"]) for e in evs if e["signal"].startswith("builder")]
        self.assertEqual(b(old), [("builder_stale", "data-head")])
        again, _ = decide(record(leads=8, age_min=210), recent=[{**e, "test": False} for e in old])
        self.assertEqual(b(again), [])  # same 6h bucket
        missing = {"error": "timeout"}
        one, _ = decide(missing)
        self.assertEqual(b(one), [("builder_miss", "none")])  # one miss never wakes
        miss_row = [{**[e for e in one if e["signal"] == "builder_miss"][0], "test": False, "created_at": (NOW - dt.timedelta(hours=1)).isoformat()}]
        two, _ = decide(missing, recent=miss_row)
        self.assertEqual(b(two), [("builder_stale", "data-head")])
        fresh, _ = decide(record(leads=8))
        self.assertFalse([e for e in fresh if e["signal"].startswith("builder")])


if __name__ == "__main__":
    unittest.main()

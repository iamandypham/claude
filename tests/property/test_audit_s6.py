"""Audit fixes, batch S6 (Dec 2026): head review, sentinel and Show head. One short test per bug (B0xx)."""
import contextlib
import datetime as dt
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import head_review as hr  # noqa: E402
import sentinel  # noqa: E402
import show_head  # noqa: E402

PROMPT = "/mnt/project-files/swarm/data-head/data-head-prompt.md"
NOW = dt.datetime(2026, 12, 15, 17, 20, tzinfo=dt.timezone.utc)  # 12:20 PM ET
ON = [{"key": "swarm", "mode": "on"}]


def quiet(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*args)
    return code, out.getvalue()


def write(folder, name, text):
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    return path


class ChangeClass(unittest.TestCase):
    """HR-CHANGE"""
    def test_dollar_amount_or_scale_rule_alone_goes_to_andy(self):  # B095
        for text in ("set the daily cap to $700 per ad", "move $5,000 to the ICP campaign", "new scale rule: 3 bookings"):
            self.assertEqual(hr.classify(PROMPT, text), "propose", text)
        self.assertEqual(hr.classify(PROMPT, "read 700 rows of the tracker"), "apply")

    def test_money_in_a_second_in_block_goes_to_andy(self):  # B099
        pair = "In:\n- read GHL\nOut:\n- old\nIn:\n- {}\n"
        self.assertEqual(hr.classify(PROMPT, pair.format("raise the budget to 900")), "propose")
        self.assertEqual(hr.classify(PROMPT, pair.format("read Callix")), "apply")
        self.assertEqual(hr.classify(PROMPT, "Out:\n- old budget line\nIn:\n"), "apply")  # only removes a line

    def test_repo_rules_go_by_pull_request(self):  # B245
        for path in ("/home/user/claude/kit/swarm/head-rules.md", "CLAUDE.md", "/home/user/claude/.claude/skills/x/SKILL.md"):
            self.assertEqual(hr.classify(path, "read GHL"), "pr", path)
        for path in [*hr.PROMPTS.values(), "swarm/data-head/data-head-prompt.md"]:
            self.assertEqual(hr.classify(path, "read GHL"), "apply", path)


class Proof(unittest.TestCase):
    """HR-WORKED"""
    def ok(self, evidence):
        return hr.proof_ok({"date": "2026-12-20", "evidence": evidence})

    def test_no_show_is_not_a_negation(self):  # B096
        self.assertTrue(self.ok("no-show rebooked and showed 2026-12-23, tracker row 398"))
        self.assertTrue(self.ok("no-show paid $5,000, payment_id abc12345"))
        self.assertFalse(self.ok("no showed call, tracker row 398"))

    def test_words_are_not_ids(self):  # B243
        for e in ("payment id unknown", "booking in_progress", "payment pay_pending"):
            self.assertFalse(self.ok(e), e)
        for e in ("payment pay_AbCdEfGhIjKlMn", "paid ch_3Nabcdefgh"):
            self.assertTrue(self.ok(e), e)

    def test_failed_results_are_not_proof(self):  # B243
        for e in ("wasn't paid, row 12", "cannot be booked, row 12", "payment declined, row 12", "paid then refunded, row 12",
                  "failed payment, row 12"):
            self.assertFalse(self.ok(e), e)
        for e in ("card declined Monday, paid Tuesday, row 12", "paid after two failed tries, row 12",
                  "paid 23 Dec, not refunded, row 12"):
            self.assertTrue(self.ok(e), e)

    def test_word_dates_before_the_move_are_not_proof(self):  # B243
        self.assertFalse(self.ok("showed 10 Dec, tracker row 398"))
        self.assertFalse(self.ok("HR 23 Dec: showed 10 Dec, tracker row 398"))
        self.assertFalse(self.ok("showed 2026-12-10T15:00, tracker row 398"))
        self.assertTrue(self.ok("booked 10 Dec, showed 23 Dec, tracker row 398"))
        self.assertTrue(self.ok("booked 10 Dec, showed 2026-12-23, tracker row 398"))
        self.assertTrue(self.ok("showed 4 Jan, tracker row 398"))  # next year
        self.assertTrue(self.ok("showed after 10 decided calls, tracker row 398"))


class Score(unittest.TestCase):
    def test_old_head_silent_at_the_start_of_the_week_missed_runs(self):  # B097 HR-RELY
        with tempfile.TemporaryDirectory() as d:
            for day in ("2026-12-13", "2026-12-25"):
                write(d, f"{day}/verdict.json", "{}")
            first = hr.first_run(d)
        runs = {"ads-head": {"2026-12-25": {}}}
        old = hr.grade("2026-12-25", runs, [], [], first_runs={"ads-head": first})["ads-head"]
        new = hr.grade("2026-12-25", runs, [], [], first_runs={"ads-head": "2026-12-25"})["ads-head"]
        self.assertIn("6 missed run(s)", old["flags"])
        self.assertEqual(new["reliability"], 1.0)

    def test_weekly_head_can_be_the_weakest(self):  # B098 HR-PICK
        heads = {"ads-head": {"score": 79.8, "kpi": 1, "runs": 7}, "creative": {"score": 40.2, "kpi": 0, "runs": 1}}
        self.assertEqual(hr.pick(heads), {"weakest": "creative", "new": False})
        heads["show-head"] = {"score": 10, "kpi": 0, "runs": 1}  # a daily head with one run is still too new
        self.assertEqual(hr.pick(heads)["weakest"], "creative")


class Ledger(unittest.TestCase):
    def runs(self, *days):
        return {"close-head": {f"2026-12-{d}": {"moves": ["same ask"]} for d in days}}

    def test_repeated_ask_is_one_move(self):  # B244 HR-MOVES
        rows = hr.sync([], self.runs(14, 15, 16, 17, 18))
        self.assertEqual([bool(r.get("repeat_of")) for r in rows], [False, True, True, True, True])
        for r in rows:
            r["acted"] = True
        self.assertIn("too early: acted", hr.moves_part(rows, "2026-12-18")[1])
        self.assertEqual(hr.sync(rows, self.runs(14, 15, 16, 17, 18)), [])

    def test_ask_after_a_no_or_a_week_is_a_new_move(self):  # B244
        rows = hr.sync([], self.runs(14, 15))
        self.assertNotIn("repeat_of", hr.sync(rows, self.runs(14, 15, 21))[0])
        rows[0]["acted"] = False
        self.assertNotIn("repeat_of", hr.sync(rows, self.runs(14, 15, 16))[0])

    def test_repeat_is_not_chased_twice(self):  # B244 HR-BRIEF
        rows = hr.sync([], self.runs(14, 15))
        got = hr.brief("2026-12-18", {"heads": {"close-head": {"score": 1, "kpi": 1}}}, {}, rows)
        self.assertEqual([i["kind"] for i in got["close-head"]["items"]], ["chase"])

    def test_broken_line_stops_and_names_the_line(self):  # B101
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "ledger.jsonl", '{"id": 1}\n{"id": 2\n')
            with self.assertRaisesRegex(ValueError, "line 2"):
                hr.read_jsonl(path)
            self.assertEqual(hr.read_jsonl(path + ".gone"), [])

    def test_sync_after_a_missing_final_newline_keeps_every_row(self):  # B101
        with tempfile.TemporaryDirectory() as d:
            old = {"id": "a", "head": "ads-head", "date": "2026-12-14", "move": "x"}
            path = write(d, "ledger.jsonl", json.dumps(old))
            with mock.patch.object(hr, "all_runs", return_value=self.runs(14)):
                for _ in range(2):
                    quiet(hr.main, ["x", "sync", "2026-12-18", path])
            self.assertEqual(len(hr.read_jsonl(path)), 2)


CARD = """## Scores
data-head 59
## Weakest head
data-head
## Change
{change}
## Projection
{projection}
## Verified against
tracker, Callix
## Next review
Wed
"""
PROJECTION = "short 7 calls, long 30 calls because x"
NONE = "Change: none\nFrozen until 2027-01-11\n"
BROKE = "Breakage: Data run 2026-12-25 crashed on a missing file\n"


class Scorecard(unittest.TestCase):
    """HR-CARD, HR-FREEZE"""
    def lint(self, change, date="2027-01-13", projection=PROJECTION):
        return hr.lint(CARD.format(change=change, projection=projection), {"date": date, "weakest": "data-head", "heads": {}})

    def test_change_listed_under_none_is_still_checked(self):  # B100
        money = f"{NONE}{BROKE}Target: {PROMPT}\nChange: apply\nIn:\n- raise the budget\n"
        probs = " ".join(self.lint(money, "2026-12-28"))
        self.assertIn("HR-CHANGE says 'propose'", probs)
        self.assertIn("Backup", probs)
        self.assertIn("HR-FREEZE", " ".join(self.lint(f"{NONE}Target: {PROMPT}\nChange: apply\n", "2026-12-28")))
        self.assertIn("HR-FREEZE", " ".join(self.lint(f"{NONE}- Target: {PROMPT}\n- Change: apply\n", "2026-12-28")))
        self.assertEqual(self.lint(NONE, "2026-12-28"), [])
        self.assertEqual(self.lint(NONE + BROKE, "2026-12-28"), [])
        with tempfile.NamedTemporaryFile() as b:
            fix = f"{NONE}{BROKE}Target: {PROMPT}\nChange: apply\nBackup: {b.name}\nIn:\n- read GHL\n"
            self.assertEqual(self.lint(fix, "2026-12-28"), [])

    def test_breakage_names_a_date_run_or_id(self):  # B100
        def frozen(line):
            return any("HR-FREEZE" in p for p in self.lint(f"Breakage: {line}\n", "2026-12-28"))
        self.assertTrue(frozen("the head should aim for 1000 more clicks a week"))
        for line in ("the 25 Dec run crashed on a missing file", "exec 713889 failed on a missing file",
                     "run ads-head:2026-12-25T12 crashed on a missing file",
                     "workflow SZo0v2n9LVC5BxlH stopped"):
            self.assertFalse(frozen(line), line)

    def test_backup_must_be_a_file(self):  # B246
        with tempfile.TemporaryDirectory() as d:
            change = f"Target: {PROMPT}\nChange: apply\nBackup: {{}}\nIn:\n- read GHL\n"
            self.assertIn("Backup", " ".join(self.lint(change.format(d))))
            self.assertEqual(self.lint(change.format(write(d, "copy.md", "x"))), [])

    def test_projection_needs_the_long_number(self):  # B247
        self.assertIn("SW-PROJECT", " ".join(self.lint(NONE, "2026-12-28", "short 7 because x")))

    def test_brief_skips_gaps_a_newer_run_cleared(self):  # B248
        local = {"data-head": {"2026-12-20": {"head": "data-head", "verified": False, "health": 90}}}

        def kinds(extra):
            heads = hr.grade("2026-12-23", local, [], [], extra)
            return [i["kind"] for i in hr.brief("2026-12-23", {"heads": heads}, local, [])["data-head"]["items"]]
        self.assertNotIn("data", kinds({"data-head": {"runs": ["2026-12-23"]}}))
        self.assertIn("data", kinds({}))


def event(key, signal, owner="ads-head", at=NOW):
    return {"event_key": key, "signal": signal, "owner": owner, "created_at": at.isoformat()}


class Dispatch(unittest.TestCase):
    """SW-DISPATCH, SW-COST"""
    def test_empty_cap_columns_use_the_defaults(self):  # B105
        empty = dict.fromkeys(("cap_ads_head", "cap_show_head", "cap_close_head", "cap_data_head", "cap_total",
                               "est_tokens_per_run", "token_cap_day"))
        for mode, wakes in (("on", 1), ("off", 0)):
            out = sentinel.dispatch([event("k", "kill_line")], [], [{**ON[0], **empty, "mode": mode}], NOW)
            self.assertEqual(len(out["wakes"]), wakes)
        self.assertEqual(sentinel.dispatch([event("k", "kill_line")], [], [{**ON[0], "cap_ads_head": 0}], NOW)["wakes"], [])

    def test_second_event_in_the_hour_waits_for_the_next(self):  # B106
        rows = [{**r, "at": NOW.isoformat()} for r in sentinel.dispatch([event("a", "kill_line")], [], ON, NOW)["records"]]
        later = NOW + dt.timedelta(minutes=15)
        second = event("b", "leads_pace", at=later)
        out = sentinel.dispatch([second], rows, ON, later)
        self.assertEqual((out["wakes"], out["records"], out["wakes_today"]), ([], [], 1))
        out = sentinel.dispatch([second], rows, ON, NOW + dt.timedelta(hours=1))
        self.assertEqual((len(out["wakes"]), out["wakes_today"]), (1, 2))

    def test_broken_data_wakes_before_reruns(self):  # B254
        for signal in ("data_block", "builder_stale"):
            out = sentinel.dispatch([event("a", "rerun"), event("b", signal, "data-head")], [], [{**ON[0], "cap_total": 1}], NOW)
            self.assertEqual([w["head"] for w in out["wakes"]], ["data-head"], signal)

    def test_ads_head_reruns_when_cash_is_behind(self):  # B255 SW-VOLKPI
        v = {"account": {"cpbc_7d": 220}, "roas": {"behind": False}, "volume": {"cash_7d": 3000}}
        self.assertIn("7d cash", sentinel.rerun_check("ads-head", v, NOW)["summary"])
        v["volume"]["cash_7d"] = 60000
        self.assertIsNone(sentinel.rerun_check("ads-head", v, NOW))


class ExecDryCheck(unittest.TestCase):
    """SW-EXEC (B256): exec_check refuses what the live Validate and Guard nodes refuse."""
    BEFORE = {"account_id": sentinel.ACCOUNT, "status": "ACTIVE", "daily_budget": 30000}
    REQ = {"head": "ads-head", "ids": ["120252596988510295"], "approval": "andy:yes", "daily_budget_usd": 300,
           "adset_id": "120252486473730295", "creative_id": "5071194169775098", "name": "n"}
    AUTO = {"action": "pause", "head": "ads-head", "ids": REQ["ids"], "rule": "AH-AUTO-700", "verdict_date": "2026-12-15"}
    RECORD = {"date": "2026-12-15", "health": 90, "unknown_traced": True,
              "sets": [{"bookings_14d": 9, "callix_bookings_14d": 10}]}

    def check(self, req, record=None):
        reads = {"sync_h": 1, "unknown_matches": 0, "record": record or self.RECORD,
                 "windows": [{"spend": 900, "bookings": 0, "callix_bookings": 0}]}
        return sentinel.exec_check(req, self.BEFORE, "2026-12-15", reads=reads)[0]

    def test_only_the_auto_pause_is_a_real_write(self):
        for action in ("pause", "resume", "budget", "draft"):
            self.assertFalse(self.check({**self.REQ, "action": action}), action)
            self.assertTrue(self.check({**self.REQ, "action": action, "dry_run": True}), action)
        self.assertTrue(self.check(self.AUTO))

    def test_ids_are_required(self):
        self.assertFalse(self.check({**self.AUTO, "ids": []}))
        self.assertFalse(self.check({**self.REQ, "action": "draft", "dry_run": True, "creative_id": None}))

    def test_auto_pause_needs_a_healthy_record_of_today(self):
        for bad in ({"date": "2026-12-14"}, {"health": 69}, {"health": None}, {"unknown_traced": False},
                    {"sets": [{"bookings_14d": 7, "callix_bookings_14d": 10}]}):
            self.assertFalse(self.check(self.AUTO, {**self.RECORD, **bad}), bad)

    def test_command_reads_the_kill_switch(self):
        with tempfile.TemporaryDirectory() as d:
            req = write(d, "req.json", json.dumps({**self.REQ, "action": "resume", "dry_run": True}))
            for mode, code in (("on", 0), ("off", 1)):
                before = write(d, "before.json", json.dumps({**self.BEFORE, "control": [{"key": "swarm", "mode": mode}]}))
                self.assertEqual(quiet(sentinel.main, ["x", "exec-check", req, before])[0], code)


def call(outcome, **kw):
    return {"lead": "A", "outcome": outcome, "set": "S", "booked_hours_ahead": 5, "replied_after_booking": True, **kw}


class ShowHead(unittest.TestCase):
    def joint(self, runs, day="2026-12-23"):
        with mock.patch.object(show_head, "RUNS_DIR", runs):
            v = show_head.decide({"date": day, "calls": [], "_head": "show"})
        return [k for k in [c["key"] for c in v["hq_cards"]] + [h.get("key") for h in v["held"]] if k and k.startswith("joint")]

    def test_joint_card_is_asked_once_a_week(self):  # B107 SW-JOINT
        gate = {"blocked": False, "reasons": []}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(show_head.truth_gate, "gate", return_value=gate):
            self.assertEqual(self.joint(d), ["joint-2026-W52"])
            write(d, "2026-12-21/verdict.json", json.dumps({"hq_cards": [{"key": "joint-2026-W52"}]}))
            write(d, "2026-12-22/verdict.json", json.dumps({"hq_cards": []}))
            self.assertEqual(self.joint(d), [])
            self.assertEqual(self.joint(d, "2026-12-21"), ["joint-2026-W52"])  # the asking run itself, run again
            self.assertEqual(self.joint(d, "2026-12-28"), ["joint-2026-W53"])

    def test_moved_call_counts_as_cancelled(self):  # B108 SR-2
        s = show_head.pm_summary({"calls": [call("showed")] * 3 + [call("moved")] * 3})
        self.assertEqual((s["show_rate"], s["by_set"]["S"]["show_rate"], s["held_show_rate"]), (0.5, 0.5, 1.0))
        self.assertEqual(s["by_cause"]["moved"]["cancelled"], 3)
        self.assertEqual((s["counts"]["moved"], s["counts"]["cancelled"]), (3, 0))

    def test_postmortem_command_explains_a_bad_file(self):  # B257
        with tempfile.TemporaryDirectory() as d:
            for bad in ("[]", '{"calls": null}'):
                code, out = quiet(show_head.main, ["x", "postmortem", write(d, "pm.json", bad)])
                self.assertEqual(code, 1)
                self.assertIn("postmortem must be", out)
            row = call("no-show", lead=None, replied_after_booking=False, booked_hours_ahead=90, cause_code="not_fit")
            code, out = quiet(show_head.main, ["x", "postmortem", write(d, "pm.json", json.dumps({"calls": [row]}))])
            self.assertIn("SH-PM-SILENT", out)

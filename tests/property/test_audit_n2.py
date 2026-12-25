"""Audit 25 Dec 2026, batch N2: the hourly numbers builder, the Meta executor's last check and the hourly watcher."""
import json
import unittest

import ads_head  # noqa: E402
import close_head  # noqa: E402
import n8n_node  # noqa: E402
import truth_gate  # noqa: E402
from property import test_close_record as C  # noqa: E402
from property import test_data_head as D  # noqa: E402
from property import test_sentinel as S  # noqa: E402

WF = "SZo0v2n9LVC5BxlH"
ERR = [{"error": {"message": "rate limited", "code": 17}}]


def run(node, nodes, items=None, static=None, mode="production"):
    return n8n_node.run(n8n_node.code(WF, node), nodes, input_items=items, now_ms=D.NOW, static=static or {},
                        execution={"id": "1", "mode": mode})


def build(failed=(), static=None, **kw):
    nodes = D.nodes(**kw)
    for name in failed:
        nodes[name] = ERR
    out = run("Build inputs", nodes, static=static)
    return {o["head"]: json.loads(o["numbers_json"]) for o in out}, out


@n8n_node.needs_node
class FailedReads(unittest.TestCase):  # B021
    def test_any_failed_or_empty_meta_read_is_missing(self):
        self.assertEqual(build()[0]["ads"]["freshness"]["meta_status"], "verified")
        for name in ("Meta ads", "Meta ad sets", "Meta insights 7d", "Meta insights 14d", "Meta insights 30d", "Meta insights life"):
            with self.subTest(name):
                ads = build([name])[0]["ads"]
                self.assertEqual(ads["freshness"]["meta_status"], "missing")
                self.assertFalse(ads["sources"]["meta"]["ok"])
        nodes = D.nodes()
        nodes["Meta insights life"] = [{"data": []}]
        ads = json.loads(run("Build inputs", nodes)[0]["numbers_json"])
        self.assertEqual(ads["freshness"]["meta_status"], "missing")

    def test_failed_callix_read_blocks_moves_and_is_reported(self):
        for name in ("Callix payments", "Callix 7d spend", "Callix 7d metrics"):
            with self.subTest(name):
                recs, _ = build([name])
                self.assertIsNone(recs["ads"]["callix"])
                self.assertIn("TG-ACCOUNT: no Callix read", truth_gate.account_reasons(recs["ads"]))
                self.assertTrue([i for i in recs["data"]["issues"] if "Callix read failed" in i["text"]])
                verdict = ads_head.decide(dict(recs["ads"], _stamp="x" * 64))  # the Ads head runs and is blocked
                self.assertIn("TG-ACCOUNT: no Callix read", verdict["truth_gate"]["reasons"])

    def test_failed_payments_read_is_missing_cash_not_zero(self):
        recs, out = build(["Callix payments"])
        self.assertEqual(recs["ads"]["freshness"]["cash"], "missing")
        self.assertIsNone(recs["data"]["unlinked"])
        sheet = {r[0]: r for r in out[0]["sheet"]}
        self.assertEqual(sheet["Unlinked Callix payments"][1], "")
        self.assertEqual(build(pays=[])[0]["ads"]["callix"]["cash_7d"], 0)  # a read that answered "none" is a real zero

    def test_zero_dollar_snapshots_are_not_over_cap_reads(self):
        def reads(*spend):  # Mon 7, Thu 10 Dec
            days = {d: {"account": {}, "sets": [] if s is None else [{"id": "9", "spend_14d": s, "bookings_14d": 1}]}
                    for d, s in zip(("2026-12-07", "2026-12-10"), spend)}
            return build(static={"daily": days})[0]["ads"]["sets"][0]["reads_over"]
        self.assertEqual(reads(0, 0), 0)
        self.assertEqual(reads(900, 900), 2)
        self.assertEqual(reads(900, 0), 1)
        self.assertEqual(reads(900, None), 1)  # no ad sets came back that day
        self.assertEqual(reads(900, 100), 0)  # a real read under the cap still ends the run


@n8n_node.needs_node
class Archive(unittest.TestCase):  # B139
    def test_scheduled_run_archives_only_at_7_am(self):
        def archived(mode, now):
            item = {"head": "ads", "stamp": "s", "built_at": "", "et_date": "", "numbers_json": "{}"}
            return n8n_node.run(n8n_node.code(WF, "Keep latest"), input_items=[item], now_ms=now, static={},
                                execution={"id": "1", "mode": mode} if mode else None)[0]["archive"]
        seven = D.NOW - 5 * 3600000  # 7:11 AM ET
        self.assertFalse(archived("production", D.NOW))
        self.assertTrue(archived("production", seven))
        self.assertTrue(archived("test", D.NOW))
        self.assertFalse(archived(None, D.NOW))  # the harness runs as production unless told otherwise


@n8n_node.needs_node
class Payers(unittest.TestCase):  # B140
    def queue(self, rows, **kw):
        nodes = C.close_nodes(rows, prospects=[("pA", "a@zz.test")], **kw)
        out = run("Add close record", nodes, items=run("Build inputs", nodes))
        rec = {o["head"]: json.loads(o["numbers_json"]) for o in out}["close"]
        rec.update(_stamp="x" * 64, health=100, freshness=dict.fromkeys(("spend", "bookings", "cash", "meta_status"), "verified"))
        for c in rec["calls"]:
            c.update(fit=True, money_stated=True)
        return [x["call_date"] for x in close_head.decide(rec)["reminder_queue"]]

    def test_paid_on_a_later_fathom_only_call(self):
        rows = [C.trow("a@zz.test", "2026-12-05"), C.trow("a@zz.test", "2026-12-10")]
        kw = {"jay": [C.call("c1", "pA", "2026-12-05")], "fathom": [C.fmeet(1, "2026-12-10", ["a@zz.test"])]}
        self.assertEqual(self.queue(rows, pays=[C.pay("pA", 12000, "2026-12-10")], **kw), [])
        self.assertEqual(self.queue(rows, **kw), ["2026-12-10", "2026-12-05"])
        # a $1K deposit is not paid ($2K line): the balance is still chased
        self.assertIn("2026-12-10", self.queue(rows, pays=[C.pay("pA", 1000, "2026-12-10")], **kw))

    def test_old_first_call_of_a_payer(self):
        rows = [C.trow("a@zz.test", "2026-10-28"), C.trow("a@zz.test", "2026-12-10")]
        kw = {"jay": [C.call("c1", "pA", "2026-10-28"), C.call("c2", "pA", "2026-12-10")]}
        self.assertEqual(self.queue(rows, pays=[C.pay("pA", 12000, "2026-12-10")], **kw), [])
        self.assertIn("2026-10-28", self.queue(rows, **kw))

    def test_paid_on_an_earlier_deal(self):
        kw = {"jay": [C.call("c1", "pA", "2026-12-05")]}
        pays = [C.pay("pA", 5000, "2026-10-20"), C.pay("pA", 3000, "2026-12-06")]
        self.assertEqual(self.queue([C.trow("a@zz.test", "2026-12-05")], pays=pays, **kw), [])
        refunded = [C.pay("pA", 5000, "2026-10-20", refunded=5000)]
        self.assertEqual(self.queue([C.trow("a@zz.test", "2026-12-05")], pays=refunded, **kw), ["2026-12-05"])

    def test_sheet_and_status_line_count_every_issue(self):
        nodes = C.close_nodes([C.trow("a@zz.test", "2026-12-05")], prospects=[("pA", "a@zz.test")])
        nodes["Close Fathom meetings"] = ERR
        nodes["Add close record"] = run("Add close record", nodes, items=run("Build inputs", nodes))
        nodes["Backed-out summary"] = []
        out = {o["head"]: o for o in run("Add backed-out", nodes)}
        rec = json.loads(out["data"]["numbers_json"])
        rows = {r[0]: r for r in out["ads"]["sheet"]}  # the Swarm tab is written from the first item
        self.assertEqual(rows["Data health score"], ["Data health score", rec["health"], "data_head rules", f"{len(rec['issues'])} issue(s)"])
        self.assertTrue(out["data"]["status_line"].startswith(f"health {rec['health']}/100 "))
        self.assertEqual(rows["Last updated (UTC)"][3], out["data"]["status_line"])
        self.assertIn("DH-CLOSE", rows["Issues"][1])
        self.assertIn("DH-BACKOUT", rows["Issues"][1])


@n8n_node.needs_luxon
class ExecutorAndWatcher(unittest.TestCase):
    ZERO = [{"id": "9", "bookings_14d": 40, "callix_bookings_14d": 0}]

    def auto(self, sets):
        return S.ExecutorNodes()._auto(rec=S.ads_record(sets=sets))

    def test_auto_pause_refused_when_callix_credits_no_booking(self):  # B318
        self.assertIn("40 bookings vs Callix 0", self.auto(self.ZERO).get("refusal", ""))
        none = [{"id": "9", "bookings_14d": 0, "callix_bookings_14d": 0}]
        self.assertEqual(self.auto(none)["post"], {"status": "PAUSED"})

    def blocks(self, **kw):
        return [e["summary"] for e in S.decide(S.record(leads=8, **kw))[0] if e["signal"] == "data_block"]

    def test_data_block_on_zero_callix_or_no_health_score(self):  # B322
        self.assertIn("TG-COVER 40/0", self.blocks(sets=self.ZERO)[0])
        self.assertIn("TG-HEALTH missing", self.blocks(health=None)[0])
        self.assertEqual(self.blocks(sets=[{"id": "9", "bookings_14d": 0, "callix_bookings_14d": 0}]), [])

    def test_week_without_bookings_has_no_cost(self):  # B322
        base = [{"event_key": "cpbcbase:target:x", "signal": "cpbc_baseline", "owner": "none", "test": False,
                 "payload": json.dumps({"band": "target"}), "created_at": (S.NOW - S.dt.timedelta(hours=8)).isoformat()}]
        text = lambda cpbc: [e["summary"] for e in S.decide(S.record(leads=8, cpbc=cpbc), recent=base)[0] if e["signal"] == "cpbc_band"]
        self.assertEqual(text(None), ["7-day CPBC moved worse: no bookings (target -> no-bookings)"])
        self.assertEqual(text(480), ["7-day CPBC moved worse: $480 (target -> under-cap)"])

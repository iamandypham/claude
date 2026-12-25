"""CLAIM-TIE-1222: one scheduled run, one owner (n8n tFRSj4ZSRRhghTyt, behind the claim_routine_run tool).

22 Dec 2026: bg-marketing and bg-clone claimed swarm-eod 3 ms apart. Both read an empty table, both wrote a row and both
were told to go, so the Ads end-of-day note was posted twice. Every claim now re-reads the table after writing and only the
lowest row id wins. The model below runs the live Code nodes under any order of the read, write and re-read steps.
"""
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import n8n_node  # noqa: E402

WF = "tFRSj4ZSRRhghTyt"
KEY = {"routine_key": "swarm-eod", "run_key": "2026-12-22"}
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")


class Claim:
    """One call of the workflow, moved on one node group at a time."""

    def __init__(self, table, project, action="claim"):
        self.table, self.req = table, dict(KEY, project=project, action=action, note="")
        self.step, self.result, self.decided, self.row = 0, None, None, None

    def advance(self, now):
        if self.result is not None:
            return
        if self.step == 0:  # Find existing claim + Decide
            self.decided = n8n_node.run(n8n_node.code(WF, "Decide"), nodes={"Claim request": [self.req]},
                                        input_items=[dict(r) for r in self.table] or [{}], now_ms=now)[0]
            if not self.decided["insert"]:
                self.result = self.decided["result"]
        elif self.step == 1:  # Write claim
            self.row = {k: self.decided[k] for k in ("routine_key", "run_key", "project", "note", "claimed_at")}
            self.row["id"] = len(self.table) + 1
            self.table.append(self.row)
        else:  # Re-read claims + Claimed
            self.result = n8n_node.run(n8n_node.code(WF, "Claimed"), input_items=[dict(r) for r in self.table], now_ms=now,
                                       nodes={"Decide": [self.decided], "Write claim": [self.row]})[0]
        self.step += 1


def play(order, count):
    """Run `count` claims; `order` picks who moves next, then everyone finishes."""
    table = [dict(KEY, run_key="2026-12-21", project="bg-clone", note="", claimed_at="2026-12-21T23:23:45.698Z", id=1)]
    claims = [Claim(table, "bg-clone" if i % 2 else "bg-marketing") for i in range(count)]
    now = 1_798_000_000_000
    for i in order + [i for i in range(count) for _ in range(3)]:
        claims[i % count].advance(now)
        now += 1
    return table, [c.result for c in claims]


@needs_node
class OneOwnerPerRun(unittest.TestCase):
    @settings(max_examples=120, deadline=None)
    @given(st.integers(1, 4), st.lists(st.integers(0, 3), max_size=14))
    def test_exactly_one_claim_wins_in_any_order(self, count, order):
        table, results = play(order, count)
        won = [r for r in results if r["claimed"]]
        self.assertEqual(len(won), 1)
        owner = min((r for r in table if r["run_key"] == KEY["run_key"]), key=lambda r: r["id"])["project"]
        self.assertEqual(won[0]["project"], owner)
        self.assertEqual({r["already_claimed_by"] for r in results if not r["claimed"]} - {owner}, set())

    def test_the_22_dec_double_claim(self):
        _, results = play([0, 1, 0, 1, 0, 1], 2)
        self.assertEqual([r["claimed"] for r in results], [True, False])

    def test_check_writes_nothing(self):
        table = []
        c = Claim(table, "bg-clone", action="check")
        c.advance(1_798_000_000_000)
        self.assertEqual((c.result["claimed"], table), (False, []))

    def test_a_claim_missing_from_the_reread_is_an_error_not_a_go(self):
        c = Claim([], "bg-clone")
        c.advance(1_798_000_000_000)
        c.advance(1_798_000_000_001)
        c.table.clear()
        with self.assertRaisesRegex(RuntimeError, "not found on re-read"):
            c.advance(1_798_000_000_002)


if __name__ == "__main__":
    unittest.main()

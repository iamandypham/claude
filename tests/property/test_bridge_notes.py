"""BRIDGE-QUIET + BRIDGE-ONE-NOTE: one bridge answer, at most one project chat note (n8n BTl9hMfie6XhNBjm).

24 Dec 2026: bg-clone answered 11 requests in 40 seconds. Each answer woke a session, each session listed every recent
answer, and about ten of them posted the same note. Plain "saved, no reply needed" answers now wake nobody and are not listed;
for the rest a session claims the answer first (one winner per claim: test_routine_claim).
"""
import datetime
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import n8n_node  # noqa: E402

WF = "BTl9hMfie6XhNBjm"
NOW = 1_798_128_000_000
THREAD = "cmsg_ZZTEST"
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")
# The 24 Dec burst, word for word. Only the second had an asking thread, and its request ended "No answer needed."
BURST = [
    "Saved to memory as clone-dmytrii-warm-deals-dec24 plus an index line. The 4:30 PM ET check stays yours. No reply needed.",
    "Noted in memory: you run E4, E5 and E6; our copies are unedited backups. No reply needed.",
    "Memory text saved in clone-dmytrii-tracker-sales-dec22. Repo not pulled by hand (tests only). The 25 Dec post check stays yours. No reply needed.",
    "Memory text saved in clone-client-ads-head-dec23. No daily task or backup created. H11 loading in our sessions was not checked. No reply needed.",
    "Memory text saved in clone-discord-permissions-dec23. Discord not touched. No reply needed.",
    "KY1/T1 memory text saved in clone-dreaming-apply-dec23. The merge was not checked from here. No reply needed.",
    "Measured run counts saved in clone-n8n-shared-clock-dec21. No reply needed.",
    "Saved in clone-bridge-updates-dec22. No reply needed.",
    "Noted in memory: the 22 Dec Mgd email was sent, we won't resend it. No reply needed.",
    "Superseded by CB-20261222163551-kfney; closed. No reply needed.",
    "PF1 change saved in clone-bridge-updates-dec22. No reply needed.",
]


def row(answer, status="done", task="Save this.", thread="", n=0):
    return {"req_id": f"CB-20261224000000-t{n}", "from_project": "bg-marketing", "to_project": "bg-clone", "task": task,
            "reply_thread": thread, "status": status, "answer": answer, "answered_by": "bg-clone", "slack_ts": "1.2",
            "answered_at": "2026-12-24T15:58:53.174Z"}


def prep(r):
    checked = {k: r[k] for k in ("req_id", "answer", "status", "answered_by")}
    return n8n_node.run(n8n_node.code(WF, "Prep Answer Out"), nodes={"Check Row": [dict(checked, row=r)]}, now_ms=NOW)[0]


def listed(rows, open_rows=()):
    base = {"for_project": "bg-marketing", "projects": ["bg-marketing", "bg-clone"]}
    return n8n_node.run(n8n_node.code(WF, "Format List"), input_items=rows or [{}], now_ms=NOW,
                        nodes={"Normalize": [base], "Get Open Requests": list(open_rows) or [{}]})[0]


@needs_node
class BridgeNotes(unittest.TestCase):
    def test_the_24_dec_burst_wakes_nobody_and_lists_nothing(self):
        rows = [row(a, n=i, thread=THREAD if i == 1 else "", task="Backups stay on. No answer needed." if i == 1 else "Save.")
                for i, a in enumerate(BURST)]
        self.assertEqual([prep(r)["target"] for r in rows], [""] * 11)
        self.assertEqual(listed(rows)["recent_answers"], [])

    def test_real_answers_still_wake_and_are_listed(self):
        for r in (row("PR 151 is merged: squash commit 668e67e.", thread=THREAD),
                  row("Saved. No reply needed.", thread=THREAD, task="Please reply with whether it is installed."),
                  row("Saved. No reply needed.", thread=THREAD, task="Copy it. No answer needed unless it fails."),
                  row("The install failed on the second file. No reply needed."),
                  row("Not saved yet, the page is locked. No reply needed."),
                  row("Andy has to pick one. No reply needed."),
                  # the reviewer's cases, 24 Dec: each of these was silenced by the first version (4c59c2c2)
                  row("It is tag 48213. No reply needed.", task="Which tag does the list use? Reply with the id."),
                  row("Saved. Please restart the listener on your side before 5 PM ET. No reply needed."),
                  row("Saved, but the hook didn't load. No reply needed."),
                  row("Saved, but the daily check timed out and was skipped. No reply needed."),
                  row("Installed on 3 of 5 sessions. No reply needed."),
                  row("You still have to add the credential. No reply needed.", thread=THREAD, task="Copy. No answer needed."),
                  row("Saved in memory. No reply needed.", task="Save this and confirm whether it loaded."),
                  row("Saved. No reply needed.", status="needs_andy"), row("Saved. No reply needed.", status="declined"),
                  row("x" * 300 + " No reply needed.")):
            with self.subTest(r["answer"][:40]):
                out = prep(r)
                self.assertEqual(out["target"], "bg-marketing")
                self.assertIn(f'run_key "{r["req_id"]}"', out["wake_text"])
                self.assertEqual(len(listed([r])["recent_answers"]), 1)

    @settings(max_examples=80, deadline=None)
    @given(st.text(max_size=320), st.sampled_from(["done", "needs_andy", "declined"]), st.sampled_from(["", THREAD]),
           st.sampled_from(["Save.", "Save. No answer needed."]), st.booleans())
    def test_wake_and_list_always_agree_and_only_a_no_reply_answer_is_quiet(self, text, status, thread, task, tail):
        r = row("Saved. " + text + (" No reply needed." if tail else " Merged."), status, task, thread)
        out = prep(r)
        self.assertEqual(out["quiet"], not listed([r])["recent_answers"])
        if out["quiet"]:
            self.assertTrue(tail and status == "done" and (not thread or task.endswith("No answer needed.")))

    def test_open_requests_are_untouched_by_the_filter(self):
        ask = dict(row("", status="new", task="Do it. No answer needed."), asked_at="2026-12-24T15:00:00Z", answered_at=None)
        out = listed([row(BURST[0])], [ask])
        self.assertEqual((out["count"], out["requests"][0]["req_id"]), (1, ask["req_id"]))

    def test_the_saved_status_says_why_nobody_was_woken(self):
        for r, want in ((row(BURST[0]), "quiet"), (row("Merged."), "woken cse_1")):
            res = n8n_node.run(n8n_node.code(WF, "Result"), nodes={"Wake Target": [prep(r)]},
                               input_items=[{"claude_code_session_id": "cse_1"} if want != "quiet" else {"id": 1}], now_ms=NOW)[0]
            self.assertTrue(res["wake"].startswith(want), res["wake"])


HOUR = 3_600_000


def stamp(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def opened(ages_h, project="bg-marketing"):
    """The list a session reads, with open requests of these ages in hours: Format List, then Once Per Request."""
    rows = [dict(row("", status="new", n=i), asked_at=stamp(NOW - int(a * HOUR)), answered_at=None) for i, a in enumerate(ages_h)]
    base = {"for_project": project, "projects": ["bg-marketing", "bg-clone"]}
    got = n8n_node.run(n8n_node.code(WF, "Format List"), input_items=[{}], now_ms=NOW,
                       nodes={"Normalize": [base], "Get Open Requests": rows or [{}]})
    return got[0], n8n_node.run(n8n_node.code(WF, "Once Per Request"), input_items=got, now_ms=NOW)[0]


def sent(to):
    r = {"req_id": "CB-20261224000000-t0", "from_project": "x", "to_project": to, "task": "Do it.", "context": "", "reply_thread": ""}
    return n8n_node.run(n8n_node.code(WF, "Prep Send Out"), nodes={"Check Send": [r]}, now_ms=NOW)[0]["wake_text"]


@needs_node
class OneRelay(unittest.TestCase):
    """BRIDGE-ONE-RELAY (dreaming 271): CB-20261223153624-8e7mn was passed to the coordinator about 11 times in 21 hours."""

    def test_the_8e7mn_wakes_share_one_claim_key_for_a_day(self):
        keys = [opened([a])[1]["requests"][0]["claim_run_key"] for a in (0, .4, .5, 2, 9, 11.5, 20.8, 23.99, 24, 25, 72)]
        self.assertEqual(keys, ["CB-20261224000000-t0"] * 8 + ["CB-20261224000000-t0-24h"] * 3)

    @settings(max_examples=40, deadline=None)
    @given(st.lists(st.floats(0, 200), min_size=1, max_size=6))
    def test_nothing_is_hidden_or_changed_and_each_request_has_its_own_key(self, ages):
        before, after = opened(ages)
        keys = [r.pop("claim_run_key") for r in after["requests"]]
        self.assertEqual(len(set(keys)), len(ages))
        self.assertIn('routine_key "bridge-request"', after.pop("requests_note"))
        self.assertEqual(after, before)

    def test_empty_and_clone_lists_are_untouched(self):
        for args in (([],), ([1], "bg-clone"), ([], "bg-clone")):
            before, after = opened(*args)
            self.assertEqual(after, before)

    def test_the_wake_text_uses_the_same_first_key(self):
        self.assertIn('run_key "CB-20261224000000-t0"', sent("bg-marketing"))
        self.assertNotIn("claim_routine_run", sent("bg-clone"))


if __name__ == "__main__":
    unittest.main()

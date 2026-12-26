"""Audit batch N1: bulk message check (outreach.py), reactivation text filter (F + D), reply opt-out."""
import datetime as dt
import json
import tempfile
import unittest

import n8n_node  # noqa: E402
import outreach  # noqa: E402
import project_rules  # noqa: E402

NOW = dt.datetime(2026, 12, 25, 15, 0, tzinfo=dt.timezone.utc)
LEAD = {"id": "a" * 20, "email": "lead@example.com", "phone": "+15550100001", "name": "New Lead", "tags": ["lead"],
        "dnd": False, "dndSettings": {}, "stage": "", "appointments": []}
BUYERS = [{"source": s, "email": f"{s}{i}@example.com"} for s in outreach.BUYER_SOURCES for i in range(10)]
needs_node = n8n_node.needs_node


def check(buyers=(), **change):
    return outreach.check([dict(LEAD, **change)], BUYERS + list(buyers), NOW)


class StopTags(unittest.TestCase):
    def test_every_live_stop_and_client_tag_is_held_for_texts(self):
        for tag in ["dnc", "do-not-sms", "spam-complaint", "andy-no-outbound", "smsvid-optout", "crm-react-blast-negative",
                    "sms-stop", "dialer-off", "software-client", "customer dfy", "client", "customer"]:
            with self.subTest(tag=tag):
                r = check(tags=[tag])
                self.assertEqual([h["id"] for h in r["held"]], [LEAD["id"]])
                self.assertFalse([s for s in r["send"] if s["id"] or s["phone"]])

    def test_texts_off_setting_is_held(self):
        for key, status in [("SMS", "active"), ("SMS", "permanent"), ("iMessage", "active"), ("All", "active")]:
            with self.subTest(key=key, status=status):
                self.assertEqual(len(check(dndSettings={key: {"status": status}})["held"]), 1)
        self.assertEqual(check(dndSettings={"SMS": {"status": "inactive"}})["held"], [])

    def test_stop_from_a_booked_lead_blocks_texts_but_not_email(self):
        r = check(tags=["sms-stop", "dialer-off"], dndSettings={"SMS": {"status": "active"}}, appointments=["2026-12-10"])
        r["checked_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(r, f)
            f.flush()
            uses = [("Bash", {"command": f"python3 /x/outreach.py check /a/c.json /a/b.json {f.name}"})]
            uses += [("mcp__Project_Blue__send_message", {"to": f"+1555020000{i}"}) for i in range(5)]
            self.assertIn("held", project_rules.ob1("mcp__Project_Blue__send_message", {"to": LEAD["phone"]}, uses))
            self.assertIsNone(project_rules.ob1("mcp__Gmail__send_message", {"to": [LEAD["email"]]}, uses))

    def test_email_opt_out_never_gets_the_email_only_row(self):
        for change in ({"dnd": True}, {"dndSettings": {"Email": {"status": "active"}}}, {"tags": ["sms-stop", "do-not-contact"]}):
            with self.subTest(change=change):
                self.assertEqual(check(**dict({"tags": ["sms-stop"]}, **change))["send"], [])


class UnreadFields(unittest.TestCase):
    def test_a_field_nobody_read_holds_the_row(self):
        for field in ("dndSettings", "appointments", "stage", "name"):
            with self.subTest(field=field):
                row = {k: v for k, v in LEAD.items() if k != field}
                self.assertEqual(outreach.check([row], BUYERS, NOW)["send"], [])

    def test_read_and_empty_passes(self):
        self.assertEqual(len(check(name="", stage=None)["send"]), 1)


class BuyerMatching(unittest.TestCase):
    def test_accents_do_not_hide_a_buyer(self):
        for a, b in [("Jos\u00e9 Garc\u00eda", "Jose Garcia"), ("Jose Garcia", "JOSE\u0301 GARCI\u0301A")]:
            with self.subTest(a=a):
                self.assertEqual(len(check([{"source": "payments", "name": a}], name=b)["held"]), 1)

    def test_phone_extension_does_not_hide_a_buyer(self):
        for p in ("555-010-0001 ext 12", "(555) 010-0001 x12", "555.010.0001, Ext. 12", "555-010-0001 - ext 12", "+1 555 010 0001 #12"):
            with self.subTest(p=p):
                self.assertEqual(len(check([{"source": "payments", "phone": "+15550100001"}], phone=p)["held"]), 1)

    def test_phone_stored_as_a_number_matches(self):
        for p in (15550100001, 15550100001.0, "15550100001.0"):
            with self.subTest(p=p):
                self.assertEqual(len(check([{"source": "payments", "phone": p}])["held"]), 1)
                self.assertEqual(len(check([{"source": "payments", "phone": "+15550100001"}], phone=p)["held"]), 1)


F, D, OPTOUT = "JNnXlDJ8oq3WakYM", "cLiwJdaPut8ciBqO", "v8NF6W3cxRZjKeHN"
RULE = "Suppress: canonical SMS rule v1"


def rule_copies():
    """(name, source up to the end of the shared rule) for the four live copies."""
    for wf in (F, D):
        for node, js in n8n_node.fixture(wf)["codeNodes"].items():
            yield f"{wf} {node}", js[:js.index("  return reasons;\n}\n") + len("  return reasons;\n}\n")]


@needs_node
class ReactivationFilter(unittest.TestCase):
    def reasons(self, js, contacts):
        return [o["r"] for o in n8n_node.run(js + "return $input.all().map(i => ({ json: { r: suppressionReasons(i.json) } }));",
                                             input_items=contacts)]

    def test_every_tag_the_bulk_check_holds_is_held_in_all_four_copies(self):
        tags = sorted(outreach.SUPPRESS_TAGS | outreach.TEXT_STOP_TAGS | outreach.CUSTOMER_TAGS)
        copies = list(rule_copies())
        self.assertEqual(len(copies), 4)
        for name, js in copies:
            got = self.reasons(js, [{"tags": ["dormant", t]} for t in tags])
            self.assertEqual([t for t, r in zip(tags, got) if not r], [], name)

    def test_texts_off_under_any_key_spelling(self):
        on = [{"tags": [], "dndSettings": {k: {"status": "active"}}} for k in ("SMS", "sms", "All", "iMessage")]
        off = [{"tags": ["dormant"], "dndSettings": d} for d in ({}, None, {"SMS": {"status": "inactive"}}, {"SMS": None})]
        for name, js in rule_copies():
            got = self.reasons(js, on + off)
            self.assertEqual([bool(r) for r in got], [True] * 4 + [False] * 4, name)

    def test_release_node_drops_held_and_keeps_clean_leads(self):
        out = n8n_node.run(n8n_node.code(F, RULE), input_items=[{"id": "dq", "tags": ["dormant", "setter-dq"]},
                                                              {"id": "ok", "tags": ["dormant", "kit-optin"]}])
        self.assertEqual([c["id"] for c in out], ["ok"])


@needs_node
class ReplyOptOut(unittest.TestCase):
    def reply(self, text, tags=("manual reactivation",), **body):
        body = dict({"contact_id": "c1", "message_body": text, "direction": "inbound", "tags": ",".join(tags)}, **body)
        o = n8n_node.run(n8n_node.code(OPTOUT, "Normalize + classify"), input_items=[{"body": body}])
        return n8n_node.run(n8n_node.code(OPTOUT, "STOP from anyone"), input_items=o)[0]

    def test_clear_stop_requests_opt_out(self):
        for t in ["stop emailing me", "Stop the emails", "ok do not email me again", "Don\u2019t email me", "stop the texts",
                  "stop texts", "stop all texts", "stop the text messages", "stop email", "stop all the emails",
                  "not now, leave me alone", "I'm busy, do not email me", "too busy, no thanks"]:
            with self.subTest(t=t):
                self.assertTrue(self.reply(t)["pass"])

    def test_soft_replies_do_not_opt_out(self):
        for t in ["not now", "too busy", "I'm busy, call me later", "email me later", "maybe later", "yes email me", "no",
                  "can you stop by the call at 5", "not interested right now, maybe later",
                  "no thanks, call me later"]:
            with self.subTest(t=t):
                self.assertFalse(self.reply(t)["pass"])

    def test_every_client_tag_gets_texts_off_only(self):
        for tag in sorted(outreach.CUSTOMER_TAGS):
            with self.subTest(tag=tag):
                o = self.reply("STOP", [tag])
                self.assertEqual((o["pass"], o["isBookedOrClient"]), (True, True))

    def test_email_stop_from_a_booked_lead_does_not_turn_off_call_texts(self):
        o = self.reply("stop emailing me", ["booked"])
        self.assertEqual((o["email_stop"], o["text_stop"]), (True, False))

    def test_object_shaped_message_is_read(self):
        self.assertTrue(self.reply("", message={"type": 2, "body": "STOP"})["pass"])
        echo = self.reply("", message={"type": 2, "body": "here's the link to book a call, or reply STOP"})
        self.assertEqual(echo["reason"], "OUTBOUND_OR_ECHO")

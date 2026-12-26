"""BOOKED-REOPTIN-1 (Andy 26 Dec 2026): a DFY booking clears older opt-outs; a newer STOP, a spam complaint or Andy's block stays."""
import unittest

from hypothesis import given, settings, strategies as st

import n8n_node

PV2 = "GzG0PLDi52ILc2r1"
CLEAR = ["unsubscribed", "reactivation-do-not-send", "suppress-optout-dnd", "suppress-negative-reply", "do-not-contact",
         "do-not-sms", "dnc", "smsvid-optout", "crm-react-blast-negative", "sms-stop", "email-stop"]
OTHER = ["booked", "blast-suppress", "dialer-off", "jay-remove-from-blasts", "lt5k"]
# GHL Version 2021-07-28 answers 422 to lowercase channel names, so the exact spelling is the test (run 762949).
CH = {"sms": "SMS", "email": "Email", "call": "Call", "whatsapp": "WhatsApp", "fb": "FB"}
old_tags = st.lists(st.sampled_from(CLEAR), unique=True)
chans = st.dictionaries(st.sampled_from(["SMS", "Email", "Call", "WhatsApp", "FB"]), st.sampled_from(["active", "Active", "inactive"]))


def contact(tags=(), dnd=None, flag=False, email="sam@example.org"):
    return {"id": "c1", "email": email, "tags": list(tags), "dnd": flag, "dndSettings": {k: {"status": v} for k, v in (dnd or {}).items()}}


def decide(now, before=None, status="active", inv=None, test=False, mode="webhook", found=None):
    return n8n_node.run(n8n_node.code(PV2, "Re-opt-in Decide"), input_items=[{"contact": now}], execution={"mode": mode}, nodes={
        "Verify": [{"test": test}], "Booking Still On? (Calendly)": [{"resource": {"status": status}}],
        "Get Invitee (Calendly)": [{"resource": inv or {}}], "Contact At Booking": [{"contact": before} if before else {}],
        "Find Contact At Booking": [found if found is not None else {"contact": {"id": before["id"]} if before else None}]})[0]


@n8n_node.needs_node
class BookingReoptin(unittest.TestCase):
    @settings(max_examples=100, deadline=None)
    @given(old_tags, chans, st.booleans(), st.lists(st.sampled_from(OTHER), unique=True), st.booleans(), st.booleans())
    def test_clears_exactly_the_old_opt_outs(self, tags, dnd, flag, other, seen, low):
        dnd = {k.lower() if low else k: v for k, v in dnd.items()}  # GHL reads back either case
        c = contact(tags + other, dnd, flag)
        out = decide(c, c if seen else None)
        active = {CH[k.lower()] for k, v in dnd.items() if v.lower() == "active"}
        self.assertEqual(out["clear"], bool(tags or active or flag), out)
        self.assertEqual(sorted(out["removeTags"]), sorted(tags))
        self.assertEqual(set(out["body"].get("dndSettings", {})), active)
        self.assertEqual(out["body"].get("dnd"), False if flag else None)

    @settings(max_examples=60, deadline=None)
    @given(old_tags, st.sampled_from(CLEAR), st.sampled_from(["SMS", "Email"]), st.booleans())
    def test_opt_out_after_the_booking_stays(self, tags, new, ch, by_tag):
        before = contact([t for t in tags if t != new])
        now = contact(before["tags"] + ([new] if by_tag else []), {} if by_tag else {ch: "active"})
        self.assertFalse(decide(now, before)["clear"])

    @settings(max_examples=40, deadline=None)
    @given(old_tags, st.sampled_from(["andy-no-outbound", "spam-complaint", "Spam-Complaint"]))
    def test_andys_block_and_spam_complaints_stay(self, tags, never):
        self.assertFalse(decide(contact(tags + [never], {"SMS": "active"}))["clear"])

    def test_a_failed_lookup_at_booking_clears_nothing(self):
        c = contact(["unsubscribed"], {"SMS": "active"})
        for found in ({"error": "timeout"}, {"contact": {"id": "c1"}}):  # search failed; found, but the read failed
            self.assertFalse(decide(c, found=found)["clear"])
        self.assertTrue(decide(c, found={"contact": None})["clear"])  # really no contact then

    @settings(max_examples=60, deadline=None)
    @given(old_tags, chans, st.booleans())
    def test_blocked_leads_ghl_cleared_first_still_stay_off_blasts(self, tags, dnd, flag):
        blocked = bool(tags or flag or any(v.lower() == "active" for v in dnd.values()))
        out = decide(contact(["booked"]), contact(tags, dnd, flag))
        self.assertEqual((out["clear"], out["tagOnly"]), (False, blocked), out)
        self.assertIn("blast-suppress", out["keepOffTags"])

    def test_call_emails_only_needs_an_email_opt_out(self):  # qjUo7nbZ0ougKRuc turns email off after the call for this tag
        self.assertEqual(decide(contact(["sms-stop"], {"SMS": "active"}))["keepOffTags"], ["blast-suppress"])
        self.assertIn("call-emails-only", decide(contact([], {"Email": "active"}))["keepOffTags"])

    def test_untagged_complaint_and_new_inbound_block_stay(self):
        c = contact([], {"Email": "active"})
        c["dndSettings"]["Email"]["message"] = "Marked as spam complaint"
        self.assertFalse(decide(c, c)["clear"])
        old = contact(["unsubscribed"])
        self.assertFalse(decide({**old, "inboundDndSettings": {"all": {"status": "active"}}}, old)["clear"])

    def test_permanent_sms_is_left_out_so_email_still_clears(self):
        out = decide(contact(["unsubscribed"], {"SMS": "permanent", "Email": "permanent"}))
        self.assertEqual(out["body"], {"dndSettings": {"Email": {"status": "inactive"}}})
        self.assertEqual(out["stuck"], ["SMS"])

    def test_not_a_booking_by_the_lead(self):
        c = contact(["unsubscribed"])
        self.assertFalse(decide(c, status="canceled")["clear"])  # banned people are cancelled by the bridge
        self.assertFalse(decide(c, inv={"old_invitee": "x", "invitee_scheduled_by": "user"})["clear"])  # our team moved it
        self.assertTrue(decide(c, inv={"old_invitee": "x", "invitee_scheduled_by": None})["clear"])  # the lead moved it
        self.assertFalse(decide(c, mode="test")["clear"])
        self.assertFalse(decide(c, test=True)["clear"])  # test run on a real lead
        self.assertTrue(decide(contact(["unsubscribed"], email="zztest@example.com"), test=True)["clear"])
        self.assertFalse(decide(contact(["booked"]))["clear"])


if __name__ == "__main__":
    unittest.main()

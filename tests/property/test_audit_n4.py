"""December 2026 audit, live n8n Code nodes: one short test per bug (B134-B136, B319-B329)."""
import datetime as dt
import json
import unittest
from zoneinfo import ZoneInfo

import n8n_node  # noqa: E402
from property import test_bridge_notes as bridge, test_client_held_calls as held, test_n8n_fixes as fixes  # noqa: E402
from property import test_noshow_recovery as noshow, test_sales_followup_reminder as remind  # noqa: E402

ready = n8n_node.needs_luxon
MIN = 60_000
H = 60 * MIN


@ready
class BookingCard(unittest.TestCase):
    CARD = "5UPzP8bovSe1DceO"

    def _card(self, by="", **tracking):
        inv = {"resource": {"tracking": tracking, "invitee_scheduled_by": by}}
        return fixes.run_card_node("Add Meta Ad Set", {"Calendly GET Invitee": [inv], "GHL GET Contact": [{"contact": {}}]},
                                   fixes.flagged())

    def test_closer_booking_is_not_blamed_on_a_setter(self):
        for by, setter in ((fixes.JAY_USER, False), (fixes.NATHAN_USER, True)):
            out = self._card(by)
            self.assertEqual("This was manually setter booked." in out["content"], setter, by)
            self.assertEqual(bool(out["setter_booked"]), setter, by)

    def test_ad_name_with_a_dollar_amount_stays_whole(self):
        out = self._card(salesforce_uuid="bg1.123456789012.123456789013", utm_content="$10K month hook")
        self.assertIn("**Meta ad:** $10K month hook (123456789012)", out["content"])
        self.assertEqual(out["content"].count("**Booked By:**"), 1)

    def _fill(self, reply):
        flag = "🔴 **DISQUALIFIED ON THE FORM**"
        first = n8n_node.run(n8n_node.code(self.CARD, "Fill Answers From Call"), input_items=[reply], nodes={
            "Setter + STL Check": [{"askDq": True, "content": flag + "\n\n**What they do**\n—\n\n**Liquid to invest**\n—"}]})[0]
        late = n8n_node.run(n8n_node.code(self.CARD, "DQ Reasons Fill"), input_items=[reply], nodes={"DQ Reasons Later": [
            {"content": flag + "\n**Why booked anyway:** waiting for the setter call transcript"}]})[0]
        return first["content"], late["content"]

    def test_failed_ai_read_says_so(self):
        for reply in ({"error": {"message": "429"}}, {"choices": [{"message": {"content": '{"what_they_do": "tra'}}]}):
            for content in self._fill(reply):
                self.assertNotIn("not covered", content)
                self.assertIn("the call could not be read", content)
            self.assertIn("**What they do**\n— _(Nathan's call could not be read)_", self._fill(reply)[0])

    def test_good_ai_read_without_an_answer_still_says_not_covered(self):
        reply = {"choices": [{"message": {"content": json.dumps({"what_they_do": "trades futures"})}}]}
        first, late = self._fill(reply)
        self.assertIn("trades futures _(from Nathan's call)_", first)
        self.assertIn("**Liquid to invest**\n— _(not covered on Nathan's call)_", first)
        for content in (first, late):
            self.assertIn("(from the setter call):** not covered on the call", content)


@ready
class LostFormBackstop(unittest.TestCase):
    WF = "7HUTA1vCzqGAuoZz"
    NOW = 1_797_460_000_000
    VISIT = {"data": [{"kind": "page_visit", "at": NOW - 11 * MIN, "url": fixes.cal_url("ann@lead.test")}]}
    BAD = {"statusCode": 429, "message": "Too Many Requests"}

    def _run(self, static, journey=VISIT, form={"items": []}, ghl={"contact": None}, age=10 * MIN):
        rows = [{"_id": "p1", "email": "ann@lead.test", "name": "Ann Lee", "createdAt": self.NOW - age}]
        pick = n8n_node.run(n8n_node.code(self.WF, "Pick New"), input_items=[{"data": rows}], now_ms=self.NOW, static=static, full=True)
        if not pick["out"]:
            return [], pick["staticData"]
        r = n8n_node.run(n8n_node.code(self.WF, "Decide"), input_items=[ghl], now_ms=self.NOW, static=pick["staticData"], full=True,
                         nodes={"Pick New": pick["out"], "Callix Journey": [journey], "Typeform By Email": [form]})
        return r["out"], r["staticData"]

    def test_every_client_tag_is_skipped(self):
        for tag in ("customer-lt", "closed-dfy", "customer dfy", "customer-vip", "software-client", "blast-exclude-customer", " Client "):
            self.assertEqual(self._run({}, ghl={"contact": {"id": "c1", "tags": [tag]}})[0], [], tag)
        self.assertEqual(len(self._run({}, ghl={"contact": {"id": "c1", "tags": ["customers-question"]}})[0]), 1)

    def test_failed_read_waits_and_the_next_run_makes_one_lead(self):
        for bad in ({"journey": self.BAD}, {"form": self.BAD}, {"ghl": self.BAD}):
            out, static = self._run({}, **bad)
            self.assertEqual(out, [], bad)
            out, static = self._run(static)
            self.assertEqual(len(out), 1, bad)
            self.assertEqual(self._run(static)[0], [], bad)

    def test_a_good_read_is_the_only_look(self):
        for seen in ({"journey": {"data": []}}, {"form": {"items": [{"answers": [1]}]}}, {"ghl": {"contact": {"id": "c", "tags": ["client"]}}}):
            out, static = self._run({}, **seen)
            self.assertEqual((out, list(static["seen"])), ([], ["p1"]))
            self.assertEqual(self._run(static)[0], [])

    def test_typeform_down_for_two_hours_still_cards_the_lead_and_says_so(self):
        out, _ = self._run({}, form=self.BAD, age=2 * H + MIN)
        card = n8n_node.run("return [(() => {" + n8n_node.code(self.WF, "Card").replace("$json", "$input.item.json") + "})()];",
                            input_items=out, now_ms=self.NOW)[0]["content"]
        self.assertIn("Typeform could not be read, but they reached", card)
        self.assertNotIn("saved none", card)


@ready
class SmallNodes(unittest.TestCase):
    def test_manual_run_uses_the_test_date(self):
        js = n8n_node.code("4sFV0isV8GHMypzI", "Report window").replace("const TEST_DATE = ''", "const TEST_DATE = '2026-12-01'")
        now = int(dt.datetime(2026, 12, 15, 12, tzinfo=dt.timezone.utc).timestamp() * 1000)
        for mode, want in (("test", "2026-12-01"), ("production", "2026-12-14")):
            out = n8n_node.run(js, now_ms=now, execution={"id": "1", "mode": mode})[0]
            self.assertEqual((out["fromDate"], out["manual"]), (want, mode == "test"))

    def test_bridge_problem_or_question_wakes(self):
        for answer, task in (("Nothing saved. No reply needed.", "Save this."), ("Noted: it never ran. No reply needed.", "Save this."),
                             ("Saved in memory. The hook crashed on load. No reply needed.", "Save this."),
                             ("Saved. The list tool is down. No reply needed.", "Save this."),
                             ("Noted: the list uses tag 48213. No reply needed.", "Which tag does the list use?")):
            r = bridge.row(answer, task=task)
            self.assertEqual(bridge.prep(r)["target"], "bg-marketing", answer)
            self.assertEqual(len(bridge.listed([r])["recent_answers"]), 1, answer)

    def test_closer_text_names_the_right_day(self):
        for hour, want in ((19, "today"), (17, "tomorrow")):  # Pacific; the 7 PM call's note lands at 8 AM ET on the call day
            start = dt.datetime(2026, 12, 18, hour, tzinfo=ZoneInfo("America/Los_Angeles"))
            verify = {"tz": "America/Los_Angeles", "start": start.isoformat(), "startRaw": start.isoformat(), "opts": {}, "first": "Zztest",
                      "hostFirst": "Jay", "email": "a@lead.test", "inviteeUri": "x/i1", "bookedAt": "2026-12-14T18:00:00Z"}
            steps = n8n_node.run(n8n_node.code("GzG0PLDi52ILc2r1", "Plan Texts"), now_ms=1_797_271_200_000, nodes={
                "Verify": [verify], "Get Contact": [{"contact": {"id": "c1", "phone": "+15550100000"}}]})
            note = next(s for s in steps if s["kind"] == "SILENT")
            self.assertIn(f"See you {want} at {hour - 12}:00 PM PT", note["message"], note["plannedAtET"])

    def test_bad_time_zone_never_sends_missed_you_today_next_morning(self):
        now = noshow.START + 17 * H + 30 * MIN  # 8:30 AM ET the day after a 3 PM no-show
        a = noshow.appt(startTime="2026-12-23T14:00:00-06:00", dateUpdated=noshow.iso(now - 5 * MIN))
        js = "return [(() => {" + n8n_node.code(noshow.WF, "Gate & Compose") + "})()];"
        plan = {"appt_id": "appt1", "contact_id": "c1", "step": "L1", "start_iso": a["startTime"], "marked_iso": a["dateUpdated"],
                "name": "Zztest", "closer": "Jay", "tz": "Bad/Zone"}
        for at, want in ((now, "SKIP"), (noshow.START + 2 * H, "SEND")):
            nodes = {"Plan": [dict(plan, marked_iso=noshow.iso(at - 5 * MIN))], "Read Switch": [{"id": 1, "key": "main", "mode": "live"}],
                     "Contact Appts": [{"events": [a]}], "Messages": [{"messages": {"messages": []}}],
                     "Get Contact": [{"contact": {"id": "c1", "firstName": "Zztest", "phone": "+15550100000", "tags": []}}],
                     "Calendly Times": [{"collection": [{"status": "available", "start_time": noshow.iso(at + h * H)} for h in (2, 20, 26)]}]}
            self.assertEqual(n8n_node.run(js, nodes=nodes, now_ms=at)[0]["decision"], want)

    def test_invalid_future_booking_is_not_an_upcoming_call(self):
        now = 1_798_000_000_000
        for status, clears in (("invalid", True), ("cancelled", True), ("confirmed", False), ("", False)):
            events = [{"id": "a", "contactId": "c1", "startTime": noshow.iso(now - 48 * H), "appointmentStatus": "showed"},
                      {"id": "b", "contactId": "c1", "startTime": noshow.iso(now + 48 * H), "appointmentStatus": status}]
            out = n8n_node.run(n8n_node.code("qjUo7nbZ0ougKRuc", "Find Candidates"), input_items=[{"events": events}], now_ms=now)[0]
            self.assertEqual((out["candidate"], out["has_future"]), (clears, not clears), status)

    def test_only_claim_takes_a_run(self):
        def ask(action):
            req = {"routine_key": "swarm-eod", "run_key": "2026-12-22", "project": "bg-clone", "action": action}
            return n8n_node.run(n8n_node.code("tFRSj4ZSRRhghTyt", "Decide"), nodes={"Claim request": [req]}, input_items=[{}])[0]
        for action in ("claim", " Claim ", "", None):
            self.assertTrue(ask(action)["insert"], action)
        for action in ("check", "check ", "CHECK"):
            self.assertEqual((ask(action)["insert"], ask(action)["result"]["ok"]), (False, True), action)
        for action in ("status", "chek"):
            self.assertEqual((ask(action)["insert"], ask(action)["result"]["ok"]), (False, False), action)


@ready
class SalesReminder(unittest.TestCase):
    def test_any_phone_format_is_blocked(self):
        for phone in ("+44 7911 123456", "+61 412 345 678", "(704) 555 - 0100", "704-555-0100", "+1 (704) 555-0100", "7045550100"):
            self.assertEqual([o["kind"] for o in remind.pick([remind.row(1, draft_text="call " + phone)])], ["mark"], phone)

    def test_money_and_dates_are_not_phones(self):
        text = "from the 2026-12-24 10:30 call: $14,000, or $12,000 today, or $7,000 + $7,000. 10 or 11:30 on 28 Dec 2026?"
        self.assertEqual(remind.post(remind.pick([remind.row(1, draft_text=text)]))["ids"], [1])

    def test_oversized_link_or_closer_never_empties_the_reminder(self):
        for bad in ({"call_url": "https://example.com/" + "a" * 1900}, {"closer": "J" * 1900}):
            out = remind.pick([remind.row(1, **bad), remind.row(2)])
            self.assertEqual((remind.post(out)["ids"], [o["row_id"] for o in out if o["kind"] == "mark"]), ([2], [1]))

    def test_cancel_row_without_the_link_cancels(self):
        for status in ("cancelled", "stopped"):
            self.assertEqual(remind.pick([remind.row(1, lead_key="ab"), remind.row(2, lead_key="ab", call_url="", status=status)]), [])

    def test_a_chain_of_keys_and_links_is_one_lead(self):
        rows = [remind.row(1, lead_key="ab", call_url="https://fathom.video/calls/7"), remind.row(2, lead_key="cd", call_url=""),
                remind.row(3, lead_key="cd", call_url="https://fathom.video/calls/7"), remind.row(4, lead_key="Fathom-7", call_url="", status="stopped"),
                remind.row(5, lead_key="other", call_url="")]
        self.assertEqual(remind.post(remind.pick(rows))["ids"], [5])


@ready
class ClientTracker(unittest.TestCase):
    def test_calls_older_than_the_sheet_window_are_not_looked_up(self):
        cut = int(dt.datetime(2026, 12, 25, tzinfo=ZoneInfo("America/Chicago")).timestamp() * 1000)
        ghl = [{"statusCode": 200, "body": {"events": [held.event("old", start=cut - 14 * 24 * H - MIN), held.event("in", start=cut - 14 * 24 * H)]}}]
        out = n8n_node.run(n8n_node.code(held.WF, "Held call lookups"), {"GHL get": ghl}, now_ms=cut + 6 * H)
        self.assertEqual({k["eventId"] for k in out}, {"", "in"})

    def test_a_busy_half_hour_of_dials_still_writes_and_finds_the_call(self):
        dials = [held.recording("d%d" % i, source="dial", start=held.SLOT - 14 * MIN + i * MIN) for i in range(28)]
        calls = dials + [held.recording(start=held.SLOT)]
        ghl = [{"statusCode": 200, "body": {"events": [held.event()]}}]
        looks = n8n_node.run(n8n_node.code(held.WF, "Held call lookups"), {"GHL get": ghl}, now_ms=held.NOW)
        answers = []
        for k in looks:
            since, until = (int(k["url"].split(p + "=")[1].split("&")[0]) for p in ("since", "until"))
            answers.append({"statusCode": 200, "body": {"data": [c for c in calls if since <= c["occurredAt"] <= until][:25]}})
        out = n8n_node.run(n8n_node.code(held.WF, "Count held calls"), {"GHL get": ghl, "Held call lookups": looks}, answers, now_ms=held.NOW)
        self.assertEqual(out[0]["body"]["events"][0]["appointmentStatus"], "showed")

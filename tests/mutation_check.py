#!/usr/bin/env python3
"""Mutation check for the n8n property tests: undo each recorded fix in a copy of the repo's tests and confirm a test fails.

usage: python3 tests/mutation_check.py [--list]
Each MUTATION is (workflow id, node, text of the fix, text it is replaced with, test to run). A MISSED line means the
tests no longer hold that fix in place. Not part of tools/check.sh (slow); run it after editing a fixture or test.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B1, STL, CMT, WIN, CIO = "ekl0X6e0Y67H7bFn", "BbUcL7H2AYZJ4x4W", "Z5NleLuQPXqP7jm7", "3a440u77x6M5moZd", "4sFV0isV8GHMypzI"
PV2 = "GzG0PLDi52ILc2r1"
CARD = "5UPzP8bovSe1DceO"
NEG = "v8NF6W3cxRZjKeHN"
REACT_F = "JNnXlDJ8oq3WakYM"
WHOP_E = "x0eTxFkbegpRTcKU"
T = "tests.property."
MUTATIONS = [
    ("NOrvG59OWR2mbZQ6", "Gate & Compose", "if (cur.deleted === true || !['noshow', 'no_show', 'no-show'].includes(curStatus))", "if (false)", T + "test_noshow_recovery"),
    ("NOrvG59OWR2mbZQ6", "Gate & Compose", "if (!curStatus) return", "if (false) return", T + "test_noshow_recovery"),
    ("DbWsLlIWeT1sdSzj", "Settle", "&& today.length) reason", "&& false) reason", T + "test_n8n_fixes.SwarmStatusRace"),
    ("DbWsLlIWeT1sdSzj", "Settle", "Number(r.id) < Number(me.id)", "Number(r.id) !== Number(me.id)", T + "test_n8n_fixes.SwarmStatusRace"),
    (NEG, "Normalize + classify", "const quietWhole = ['stop','unsubscribe','dnc'];\nconst quietHas", "const quietWhole = ['stop','unsubscribe','cancel','dnc','no','nah','nope'];\nconst quietHas", T + "test_n8n_fixes.NoReplyNotOptout"),
    (NEG, "Normalize + classify", "if (isBookedOrClient) isHardNeg = false;", "", T + "test_n8n_fixes.NoReplyNotOptout"),
    (NEG, "STOP from anyone", "if (!ALL_OF_IT.test(tail)) return false;", "", T + "test_n8n_fixes.EmailStopBooked"),
    (NEG, "STOP from anyone", "out[byEmail ? 'email' : 'text'] = true;", "out.text = true;", T + "test_n8n_fixes.EmailStopBooked"),
    (WHOP_E, "Phone match check (DFY)", "p.slice(-10) === want", "p.includes(want.slice(-7))", T + "test_n8n_fixes.WhopPhoneMatch"),
    (WHOP_E, "Whop phone (DFY)", "const cands = [d.customer_phone, ", "const cands = [", T + "test_n8n_fixes.WhopPhoneMatch"),
    (REACT_F, "Suppress: canonical SMS rule v1", "'closed-dfy', 'software-client']", "'closed-dfy']", T + "test_n8n_fixes.ReactivationClientSuppress"),
    (REACT_F, "Suppress: canonical SMS rule v1", "c.tags.map(t => String(t).toLowerCase().trim())", "c.tags.map(t => String(t))", T + "test_n8n_fixes.ReactivationClientSuppress"),
    (CARD, "Add Meta Ad Set", "const formDqSetter = !!card.formDq && !!setterKey;", "const formDqSetter = !!card.formDq && !!(scheduledBy || setterKey);", T + "test_n8n_fixes.NewCallsDqSetter"),
    (CARD, "Setter + STL Check", "const askTranscript = (blanks.length > 0 || askDq) && transcript.length > 200;", "const askTranscript = blanks.length > 0 && transcript.length > 200;", T + "test_n8n_fixes.SetterScheduledByCredit"),
    (CARD, "Fill Answers From Call", "(why.slice(0, cap) || (unread ? 'the call could not be read' : 'not covered on the call'))", "why.slice(0, cap)", T + "test_n8n_fixes.SetterScheduledByCredit"),
    (CARD, "DQ Reasons Later", "if (!content.includes(WAIT) || !s.messageId) return [];", "if (!s.messageId) return [];", T + "test_n8n_fixes.SetterScheduledByCredit"),
    (CARD, "Setter + STL Check", "const dqLater = formDq && !askDq", "const dqLater = false && !askDq", T + "test_n8n_fixes.SetterScheduledByCredit"),
    (CARD, "Add Business To Card", "'prop firm or trading platform',", "", T + "test_n8n_fixes.NewCallsDqFlag"),
    (CARD, "Add Business To Card", "else if (DQ_SITUATION.includes(norm(situation))) dqAnswer = situation;", "", T + "test_n8n_fixes.NewCallsDqFlag"),
    (CARD, "Add Business To Card", "const norm = (s) => String(s || '').trim().toLowerCase()", "const norm = (s) => String(s || '')", T + "test_n8n_fixes.NewCallsDqFlag"),
    (B1, "Decide Outcome", "|| (t >= st - 10 * MIN && t <= en + 15 * MIN && JOIN_SLOT.test(b))", "", T + "test_b1_outcome.DecideOutcome"),
    (B1, "Decide Outcome", "else if (upcoming !== 0) { decision = 'UNSURE'; flags.push(upcoming < 0 ? 'could not read the contact\\'s appointments' : 'lead has another upcoming booking, no no-show write'); }\n    else { decision = 'NOSHOW'; ev.push('FINAL",
     "else { decision = 'NOSHOW'; ev.push('FINAL", T + "test_b1_outcome.DecideOutcome"),
    (B1, "Decide Outcome", "if (dt >= -24 && dt <= 3 && CANCEL.test(b.replace(NOT_CANCEL, ' '))) nCancel++;", "", T + "test_b1_outcome.DecideOutcome"),
    (B1, "Decide Outcome", "if (!fathomOk) flags.push('Fathom could not be read (fail safe)');", "", T + "test_b1_outcome.DecideOutcome"),
    (B1, "Decide Outcome", "if (own) { otherFathom.push", "if (false) { otherFathom.push", T + "test_b1_outcome.DecideOutcome"),
    (B1, "Collect Appointments", "if (!bw.replay && ago > 180 && ago < 360) continue;", "", T + "test_b1_outcome.CollectAppointments"),
    (STL, "Build Text", "if (digits.length === 10) digits = '1' + digits;", "", T + "test_n8n_fixes.NathanTexts"),
    (STL, "Build Text", "(b.isReschedule === true || b.isReschedule === 'true')", "b.isReschedule === true", T + "test_n8n_fixes.NathanTexts"),
    (STL, "Build Text", "hourET >= END_HOUR_ET", "hourET > END_HOUR_ET", T + "test_n8n_fixes.NathanTexts"),
    (STL, "Build Text", "now - sd.sent[k] < DEDUPE_MS)) return", "now - sd.sent[k] < 60000)) return", T + "test_n8n_fixes.NathanTexts"),
    (CMT, "Collect", "m.trim().split(/\\s+/).length <= 8", "true", T + "test_n8n_fixes.CommentDeleter"),
    (CMT, "Collect", "const MANYCHAT = ['leaks', 'leak', 'checklist', 'checklists'];", "const MANYCHAT = ['leaks', 'leak'];", T + "test_n8n_fixes.CommentDeleter"),
    (CMT, "Decide", "if (label === 'hide' && !c.can_hide) label = 'borderline';", "", T + "test_n8n_fixes.CommentDeleter"),
    (WIN, "Pick window", "const MIN = 8;", "const MIN = 6;", T + "test_n8n_fixes.BookingWindow"),
    (WIN, "Pick window", "|| keepDates.has(ds)", "", T + "test_n8n_fixes.BookingWindow"),
    (CIO, "Report window", "if (end.weekday === 1) start = end.minus({ days: 2 });", "", T + "test_n8n_fixes.CloserReview"),
    (CIO, "Pick held sales calls", "if (seen.has(c._id)) continue; ", "", T + "test_n8n_fixes.CloserReview"),
    (PV2, "Plan Texts", "if (c.dnd === true && on.length)", "if (c.dnd === true && false)", T + "test_n8n_fixes.PrecallDndBookers"),
    (PV2, "Plan Texts", "if (c.dnd === true && DND_BLOCK_TAGS.some(t => tg.includes(t)))", "if (false)", T + "test_n8n_fixes.PrecallDndBookers"),
    (PV2, "Gate (cancel, moved, window, DND, replies)", "if (hist.some(m => String(m.direction).toLowerCase() === 'inbound')) return res('SKIP', 'DND booker: has replied before (DND reason unclear)');", "", T + "test_n8n_fixes.PrecallDndBookers"),
    (PV2, "Gate (cancel, moved, window, DND, replies)", "if (hist.some(m => !ownSend(m) &&", "if (hist.some(m => false &&", T + "test_n8n_fixes.PrecallDndBookers"),
    (PV2, "Plan Texts", "if (STOP_TAGS.some(t => tg.includes(t))) return { block: 'opt-out tag', override: false };", "", T + "test_n8n_fixes.PrecallDndBookers"),
    (PV2, "Gate (cancel, moved, window, DND, replies)", "pages[pages.length - 1].messages.nextPage === true", "false", T + "test_n8n_fixes.PrecallDndBookers"),
    ("tFRSj4ZSRRhghTyt", "Claimed", "if (Number(first.id) !== Number(mine.id)) {", "if (false) {", T + "test_routine_claim.OneOwnerPerRun"),
]


def passes(test, root):
    return subprocess.run([sys.executable, "-m", "unittest", test], cwd=root, capture_output=True, text=True).returncode == 0


def main(argv):
    if "--list" in argv:
        for m in MUTATIONS:
            print(m[0], m[1], "|", m[2][:60])
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "repo")
        shutil.copytree(ROOT, root, symlinks=True, ignore=shutil.ignore_patterns(".git"))
        return mutate(root)


def mutate(root):
    missed, green = 0, {}
    for wf, node, fix, broken, test in MUTATIONS:
        if test not in green:
            green[test] = passes(test, root)
        if not green[test]:
            print("BROKEN", test, "fails or is missing without any change")
            missed += 1
            continue
        path = os.path.join(root, "tests", "fixtures", "n8n", wf + ".json")
        orig = open(path).read()
        data = json.loads(orig)
        if fix not in data["codeNodes"][node]:
            print("STALE", wf, node, "| fix text not found:", fix[:60])
            missed += 1
            continue
        data["codeNodes"][node] = data["codeNodes"][node].replace(fix, broken, 1)
        open(path, "w").write(json.dumps(data))
        ok = not passes(test, root)
        open(path, "w").write(orig)
        missed += not ok
        print("CAUGHT" if ok else "MISSED", wf, node, "|", fix[:60])
    print("ok" if not missed else f"{missed} mutation(s) not caught")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

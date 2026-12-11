#!/usr/bin/env python3
"""PreToolUse hook: project rules that code can enforce, so a thread can't skip them.

Andy, 9 Dec 2026 (dreaming 184): "can you set up every rule like 184 so it has to be followed?
and cannot be skipped?" Each rule below blocks the tool call (exit 2 + reason on stderr) and says
what to do instead. Rule ids match the project instructions / Slite rulebook PffmHXaX1wLJeE.

  P2  send_later from a thread: later checks go to the coordinator (project rule 2). A person's
      own ask ("remind me at 3") still works: initiation human_request / human_schedule.
  P3  create_trigger: fresh session per fire + backup-guard STEP 0 (claim_routine_run) in the
      prompt (spend rules 30 Nov; Slite tEdcH7OLnHU_29). Never bound to a session.
  P5  set_thread_resolved(true): the archive report went to the coordinator first, with
      "Lessons:" and "Board:" lines (project rule 5, archiving rule). Scheduled routine runs skip
      the report but not K1.
  K1  set_thread_resolved(true): every Slite write this session has a KB Change Log row
      (append-blocks paragraph "YYYY-MM-DD · ...").
  A1  Texts and emails out (Project Blue / Gmail / GHL conversations send): only in a session
      where Andy or Louis wrote (a principal message). Routine runs and thread-to-thread asks
      never message people on their own.
  C1  git commit: sh tools/check.sh must pass first (CLAUDE.md).
  K2  post_message / edit_message saying something is missing, not created, never ran or at zero
      must name the check it rests on ("checked ...", a read-back, an execution id) or say
      "unchecked" (dreaming 190, Andy 10 Dec; Checked-claims rule; eval F-050).
  K3  Slite create-note: look first (rulebook F7, Andy 11 Dec: audits "should have just built onto
      that page instead of making its own ... It is the whole point of the database"). The session
      must have read the Canonical page index or run search-notes before it creates a page. The
      monthly "KB Change Log" page is exempt.
  M1  Mac and browsers are parallel (Andy 11 Dec 11:39 AM ET: "Stop saying \"shared browser.\" We can
      use all the browsers at once. Every thread can use Mac at once. ... Make that a rule in code.").
      Messages out of a thread or the coordinator (post_message, edit_message, message_coordinator,
      message_thread, request_decision, progress checklist) may not say "shared browser", that a
      browser is busy/free/in use, that work waits or queues on a browser, or ask for a browser
      slot/turn. Open your own window and work. Supersedes the 25 Sep one-thread rule and the
      7 Dec Browser 1/2 slots (rulebook G52).
  T1  Callix tracking before any build (Andy 11 Dec 4:48 PM ET: "no funnel or site or automations can
      ever be built without checking attribution and tracking via Calyx. Make that into code as well.";
      widens rulebook G27). (a) A build/publish call (n8n workflow create/update/publish, GHL
      funnel/page/form/workflow writes, Netlify/Higgsfield site deploys, Typeform publish, Kajabi
      pages/automations, Bash deploys) needs a Callix tracking read earlier in the session (BG
      Callix, Callix_io or Dmytrii_Khoma_Callix: tracking setup, URL rules, tracked links, funnels,
      journeys, conversion-event logs). (b) An archive report (message_coordinator with "Lessons:")
      from a session that built something, or whose text says it built/published/launched a
      funnel, page, site, form or automation, needs a "Callix:" line: account, the URL rule /
      tracked link / event it relies on, and the test event or read-back (or "n/a: <why no lead
      or ad touchpoint>" for a purely internal automation, which still needs the read).
  D1  Cards don't linger (Andy 11 Dec 4:51 PM ET: decision and widget cards "show on mobile and they
      don't auto resolve. Can we fix that? So my view is clean"). A thread's cards also appear in
      the project chat as their own items, and only the coordinator can resolve those
      (set_thread_resolved with thread_id). (a) A thread can't resolve itself until every card it
      posted (request_decision, post_widget) is named in a message to the coordinator on a
      "Cards:" line. (b) The coordinator can't end a turn (no_reply_needed, post_message with
      last_message) while a "Cards: cmsg_..." id it was sent has not been resolved with
      set_thread_resolved thread_id=<that id>.

Fails open on its own errors (a bug here must not freeze every thread); a rule that fires
always explains itself. Tests: .claude/hooks/test_project_rules.py.
"""
import json
import os
import re
import subprocess
import sys

ROUTINE_MARK = "one scheduled run of the routine"
PRINCIPAL_MARK = 'from="human" ' + 'trust="principal"'
SLITE_WRITES = {
    "mcp__Slite__append-blocks", "mcp__Slite__update-note", "mcp__Slite__edit-document",
    "mcp__Slite__modify-block", "mcp__Slite__modify-range", "mcp__Slite__remove-blocks",
    "mcp__Slite__create-note", "mcp__Slite__update-table",
}
LOG_ROW = re.compile(r"^\s*20\d\d-\d\d-\d\d\s*·")
SEND_TOOLS = re.compile(
    r"^mcp__(Project_Blue__(send_message|send_group_message|start_facetime_call)"
    r"|Gmail__(send_message|reply|forward))$")
NEG_CLAIM = re.compile(
    r"\b(not (yet )?(created|recorded|scored|connected|live|sent|running)|never (recorded|scored|ran|sent|created|fired)"
    r"|(0|zero|no) bookings?\b|(doesn'?t|does not|isn'?t|is not|wasn'?t|was not) (send|sending|sent|live|connected|running|created))",
    re.I)
CHECK_NAMED = re.compile(r"checked|read-?back|verified|exec(ution)?\s*(id\s*)?#?\d|\bper (the )?(live|api)", re.I)
CANON_INDEX = "gwzuXC0mBhvPGA"
BROWSER_WAIT = re.compile(
    r"shared[- ](chrome|browser|mac)"
    r"|\bbrowser\s*(slot|lane|turn|queue|lock)s?\b"
    r"|\b(chrome|browser)( \d)?\s+(is|was|are|'s)\s+(now\s+)?(busy|free|taken|in use|occupied|available|locked|tied up)"
    r"|\b(wait|waiting|waits|queued?|queuing|blocked|held)\s+(on|for|behind)\s+(the\s+|a\s+|another\s+|a\s+free\s+)?(chrome|browser|mac)"
    r"|\b(free|open|available)\s+(chrome\s+)?browser\b"
    r"|\bwhich\s+browser\s+(is\s+)?(free|open|available)"
    r"|\b(hand|pass|give|release|return)(ing|ed|s)?\s+(back\s+)?(the\s+)?(chrome|browser|mac)(\s+\d)?\s*(back|to|over)?\b(?=.{0,40}(thread|coordinator|back|over))"
    r"|\bbrowser\s+\d\s+(back|free|is\s+free)"
    r"|one\s+(thread|session)\s+(drives|uses|on)\s+(chrome|the\s+browser|the\s+mac)",
    re.I)
MSG_TOOLS = {"mcp__hearthbot__post_message", "mcp__hearthbot__edit_message",
             "mcp__hearthbot__message_coordinator", "mcp__hearthbot__message_thread",
             "mcp__hearthbot__request_decision", "mcp__hearthbot__update_progress_checklist"}
CALLIX_READ = re.compile(
    r"^mcp__(Callix|Callix_io|Dmytrii_Khoma_Callix)__(get_tracking_setup|list_url_rules|get_funnel|list_funnels"
    r"|funnel_overview|list_tracked_links|get_tracked_link|get_prospect_journey|list_conversion_event_logs"
    r"|list_contact_conversion_events|list_conversion_events|find_sessions_by_ip|get_account_health"
    r"|create_url_rule|update_url_rule|create_tracked_link|update_tracked_link|list_integrations)$")
BUILD_TOOLS = re.compile(
    r"^mcp__(n8n-[0-9a-f]+__(create_workflow_from_code|update_workflow|publish_workflow|restore_workflow_version)"
    r"|Netlify__netlify-deploy-services-updater"
    r"|Higgsfield__(create_website|deploy_website|publish_website)"
    r"|Typeform__(forms-public_create_form|forms-public_publish_form|pages-public_create_page|pages-public_publish_variant)"
    r"|Tony_Kajabi__(create_landing_page|update_landing_page|publish_theme_changes|create_automation"
    r"|update_automation|create_form|update_form))$")
GHL_BUILD = re.compile(
    r"(funnel|page|website|workflow|form|survey|trigger-?link|calendar)s?\b.{0,40}\b(create|update|publish|add|post|put)"
    r"|\b(create|update|publish|add)\w*[-_. ]{0,3}\w*(funnel|page|website|workflow|form|survey|trigger-?link|calendar)", re.I)
BASH_DEPLOY = re.compile(r"(^|[;&|(]\s*|\n\s*)(npx\s+)?(netlify\s+deploy|vercel(\s+deploy)?\s+--prod|wrangler\s+(deploy|publish)|firebase\s+deploy)\b")
BUILT_SAID = re.compile(
    r"\b(built|build|published|publish|launched|launch|deployed|activated|went live|is live|LIVE)\b"
    r".{0,60}\b(funnel|landing|opt-?in|page|site|form|calendar|checkout|workflow|automation|n8n)", re.I)
CALLIX_LINE = re.compile(r"Callix\s*:", re.I)
GHL_SEND = re.compile(r"conversations?.*(send|message)|send.*(sms|email|message)", re.I)


CARD_TOOLS = {"mcp__hearthbot__request_decision", "mcp__hearthbot__post_widget"}
CARDS_LINE = re.compile(r"Cards?:\s*((?:cmsg_[A-Za-z0-9]+[\s,;/]*(?:and\s+)?)+)")
CMSG = re.compile(r"cmsg_[A-Za-z0-9]+")
THREAD_MARK = "You are a Thread Session"
TURN_END = {"mcp__hearthbot__no_reply_needed"}


def card_ids(path):
    """cmsg ids of the cards this session posted (from the tool results of card tools)."""
    ids, names = [], {}
    if not path or not os.path.exists(path):
        return ids
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            stack = [obj]
            while stack:
                x = stack.pop()
                if isinstance(x, dict):
                    if x.get("type") == "tool_use" and x.get("name") in CARD_TOOLS:
                        names[x.get("id")] = x["name"]
                    elif x.get("type") == "tool_result" and x.get("tool_use_id") in names:
                        for m in CMSG.findall(json.dumps(x.get("content"))):
                            if m not in ids:
                                ids.append(m)
                    stack.extend(x.values())
                elif isinstance(x, list):
                    stack.extend(x)
    return ids


def d1(tool, inp, uses, text, cards):
    """D1: every card gets resolved: the thread hands its card ids over, the coordinator resolves them."""
    thread = THREAD_MARK in text
    if thread and tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True \
            and not inp.get("thread_id"):
        sent = " ".join(json.dumps(i) for n, i in uses if n == "mcp__hearthbot__message_coordinator")
        handed = set()
        for m in CARDS_LINE.finditer(sent):
            handed.update(CMSG.findall(m.group(1)))
        missing = [c for c in cards if c not in handed]
        if missing:
            return ("D1: your decision/widget cards also sit in Andy's project chat as their own items and "
                    "only the coordinator can resolve them. Put them on a \"Cards:\" line in your "
                    "message to the coordinator (the archive report is fine): Cards: " + ", ".join(missing)
                    + ". Then resolve.")
        return None
    if not thread and (tool in TURN_END or (tool == "mcp__hearthbot__post_message" and inp.get("last_message"))):
        own = " ".join(json.dumps(i) for n, i in uses if n in ("mcp__hearthbot__message_coordinator",
                                                               "mcp__hearthbot__message_thread"))
        asked = []
        for m in CARDS_LINE.finditer(text):
            for c in CMSG.findall(m.group(1)):
                if c not in asked and c not in own:
                    asked.append(c)
        done = {i.get("thread_id") for n, i in uses
                if n == "mcp__hearthbot__set_thread_resolved" and i.get("resolved") is True}
        left = [c for c in asked if c not in done]
        if left:
            return ("D1: a thread handed over cards to resolve so Andy's view stays clean. Call "
                    "set_thread_resolved resolved=true thread_id=<id> for each: " + ", ".join(left)
                    + ". Then end the turn.")
    return None


def transcript(path):
    """(tool_uses, raw_text) for this session so far."""
    uses, raw = [], []
    if not path or not os.path.exists(path):
        return uses, ""
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            raw.append(line)
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            stack = [obj]
            while stack:
                x = stack.pop()
                if isinstance(x, dict):
                    if x.get("type") == "tool_use" and "name" in x:
                        uses.append((x["name"], x.get("input") or {}))
                    stack.extend(x.values())
                elif isinstance(x, list):
                    stack.extend(x)
    text = "".join(raw).replace('\\"', '"')
    return uses, text


def is_build(tool, inp):
    if BUILD_TOOLS.match(tool):
        return True
    if tool == "mcp__GoHighLevel__execute_operation":
        op = str(inp.get("operation") or inp.get("operationId") or inp.get("name") or json.dumps(inp)[:200])
        return bool(GHL_BUILD.search(op))
    if tool == "Bash":
        cmd = inp.get("command") or ""
        # a deploy run, not a deploy written into a file or test (heredoc / python -c)
        return "<<" not in cmd and "python" not in cmd and bool(BASH_DEPLOY.search(cmd))
    return False


def t1(tool, inp, uses):
    """T1: Callix tracking checked before a build; named in the archive report."""
    checked = any(CALLIX_READ.match(n) for n, _ in uses)
    if is_build(tool, inp) and not checked:
        return ("T1: no funnel, site, form or automation gets built or published until its Callix "
                "attribution is checked (Andy 11 Dec). First read Callix for the account it feeds "
                "(BG Callix, or Dmytrii_Khoma_Callix for Dmytrii): get_tracking_setup, then the URL rule "
                "(list_url_rules) or tracked link that will tag this traffic, and the conversion event "
                "it should fire. Fix gaps first (create_url_rule / tracked link). Then build, test one "
                "event and read it back (get_prospect_journey or list_conversion_event_logs).")
    if tool == "mcp__hearthbot__message_coordinator":
        msg = json.dumps(inp, ensure_ascii=False)
        if "Lessons:" not in msg:
            return None
        by_tool = any(is_build(n, i) for n, i in uses)
        said = BUILT_SAID.search(msg)
        line = CALLIX_LINE.search(msg)
        # a build by tool needs the line and a real Callix read; a build only named in the text (hand
        # build in a browser, or a report that just mentions funnels) needs the line
        if (by_tool and not (checked and line)) or (said and not line):
            return ("T1: this session built or published a funnel, site, form or automation, so the "
                    "archive report needs a \"Callix:\" line (and a Callix read in this session): which "
                    "account, the URL rule / tracked link / conversion event it relies on, and the test "
                    "event or read-back that shows it attributed. For a purely internal automation write "
                    "\"Callix: n/a, <why no lead or ad touchpoint>\" after checking.")
    return None


def check(tool, inp, uses, text, run=subprocess.run, cwd=".", cards=()):
    """Return a block reason, or None to allow."""
    routine = ROUTINE_MARK in text
    reason = t1(tool, inp, uses) or d1(tool, inp, uses, text, list(cards))
    if reason:
        return reason
    if tool == "mcp__claude-code-remote__send_later":
        if inp.get("initiation") in ("human_request", "human_schedule"):
            return None
        return ("P2: a thread doesn't schedule its own later check. Hand it to the coordinator with "
                "message_coordinator (what, when, how), then resolve. Use send_later only when a "
                "person asked for that reminder (initiation human_request).")
    if tool == "mcp__claude-code-remote__create_trigger":
        if not inp.get("create_new_session_on_fire"):
            return ("P3: scheduled tasks start a fresh session each fire (create_new_session_on_fire "
                    "true); never bind one to a session.")
        if "claim_routine_run" not in (inp.get("prompt") or ""):
            return ("P3: the prompt needs the backup-guard STEP 0 (Slite tEdcH7OLnHU_29): first call "
                    "claim_routine_run action claim with a routine_key and run_key.")
        return None
    if tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True:
        wrote = [i for n, i in uses if n in SLITE_WRITES]
        logged = any(n == "mcp__Slite__append-blocks" and LOG_ROW.match(i.get("sliteml") or "")
                     for n, i in uses)
        if any(not LOG_ROW.match(i.get("sliteml") or "") for i in wrote) and not logged:
            return ("K1: this session changed Slite but wrote no KB Change Log row. append-blocks on "
                    "this month's KB Change Log: one paragraph 'YYYY-MM-DD · what changed (ids) · why "
                    "· source/approval'. Then resolve.")
        if routine:
            return None
        reports = [json.dumps(i) for n, i in uses if n == "mcp__hearthbot__message_coordinator"]
        if not any("Lessons:" in r and "Board:" in r for r in reports):
            return ("P5: before resolving, send the coordinator the archive report (message_coordinator): "
                    "what was asked; what changed (ids, rollback); what was tested + evidence or 'not yet "
                    "tested'; what's open/handed over; where it's recorded; plus 'Lessons: <n>|none' and "
                    "'Board: closed/updated|none'.")
        return None
    if tool == "mcp__Slite__create-note":
        if (inp.get("title") or "").startswith("KB Change Log"):
            return None
        looked = any(n == "mcp__Slite__search-notes"
                     or (n == "mcp__Slite__get-note" and i.get("noteId") == CANON_INDEX)
                     for n, i in uses)
        if not looked:
            return ("K3: find before you write (rulebook F7). Read Canonical page index "
                    f"{CANON_INDEX} or search-notes for this topic first, and build on the page it names: check "
                    "it against the live system, rewrite what is wrong or outdated (strike the old value), "
                    "add what is new. Audits and copies never get their own page. Create a new "
                    "page only when none exists; start it with the AI card (Page template v2) and add its "
                    "line to the index in the same turn.")
        return None
    if SEND_TOOLS.match(tool) or (tool == "mcp__GoHighLevel__execute_operation"
                                  and GHL_SEND.search(json.dumps(inp))):
        if PRINCIPAL_MARK in text:
            return None
        return ("A1: no message from Andy or Louis in this session, so nothing goes out to a lead or "
                "client from here. Draft it and ask for the go in the project chat.")
    if tool in MSG_TOOLS:
        m = BROWSER_WAIT.search(json.dumps(inp, ensure_ascii=False))
        if m:
            return (f"M1: \"{m.group(0)}\": every thread can use the Mac and all its browsers at once "
                    "(Andy 11 Dec). Nothing waits on, queues for or asks for a browser, and there is no "
                    "\"shared browser\". Open your own new window, do the work, close it. Rewrite the "
                    "message without it.")
    if tool in ("mcp__hearthbot__post_message", "mcp__hearthbot__edit_message"):
        msg = inp.get("text") or ""
        m = NEG_CLAIM.search(msg)
        if m and not CHECK_NAMED.search(msg):
            return (f"K2: the message says \"{m.group(0)}\" without naming the check behind it. Read the end "
                    "state first (live list, recent records, journey/landing URL, portal) and name it "
                    "(\"checked ...\", read-back, execution id), or write \"unchecked\" in that sentence.")
        return None
    if tool == "Bash" and re.search(r"(^|[;&|]\s*|\s)git\s+(-C\s+\S+\s+)?commit\b", inp.get("command") or ""):
        m = re.search(r"git\s+-C\s+(\S+)", inp["command"])
        repo = m.group(1) if m else cwd
        script = os.path.join(repo, "tools", "check.sh")
        if not os.path.exists(script):
            return None
        r = run(["sh", script], cwd=repo, capture_output=True, text=True, timeout=280)
        if r.returncode != 0:
            tail = (r.stdout + r.stderr).strip().splitlines()[-15:]
            return "C1: sh tools/check.sh failed; fix it before committing.\n" + "\n".join(tail)
    return None


def main():
    try:
        data = json.load(sys.stdin)
        uses, text = transcript(data.get("transcript_path"))
        tool = data.get("tool_name", "")
        cards = card_ids(data.get("transcript_path")) if tool == "mcp__hearthbot__set_thread_resolved" else ()
        reason = check(tool, data.get("tool_input") or {}, uses, text,
                       cwd=data.get("cwd") or ".", cards=cards)
    except Exception:  # fail open on our own bugs
        return 0
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

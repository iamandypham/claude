#!/usr/bin/env python3
"""PreToolUse hook: project rules that code can enforce, so a thread can't skip them.

Andy, 9 Dec 2026 (dreaming 184): "can you set up every rule like 184 so it has to be followed?
and cannot be skipped?" Each rule below blocks the tool call (exit 2 + reason on stderr) and says
what to do instead. Rule ids match the project instructions / Slite rulebook PffmHXaX1wLJeE.

  P2  send_later from a thread: later checks go to the coordinator (project rule 2). A person's
      own ask ("remind me at 3") still works: initiation human_request / human_schedule.
  P2b send_later even on a person's ask: this session's own context must be under 150k tokens,
      read with get_session (no session_id) earlier in the session; over 150k (or unread) the
      reminder goes to a fresh-session create_trigger with a self-contained prompt (spend rule:
      never bind a task to a session over 150k; dreaming 225, client ads thread at 281k).
  P3  create_trigger: fresh session per fire + backup-guard STEP 0 (claim_routine_run) in the
      prompt (spend rules 30 Nov; Slite tEdcH7OLnHU_29). Never bound to a session.
  P4  create_trigger: a schedule that starts Claude more than 4 times a day is blocked unless the
      prompt names the n8n workflow that does the check, or quotes Andy asking for Claude itself
      (spend rules: fixed checks live in n8n; dreaming 272, the January reply scan, ~34 a day).
  P5  set_thread_resolved(true): the archive report went to the coordinator first, with
      "Lessons:" and "Board:" lines (project rule 5, archiving rule). Scheduled routine runs skip
      the report but not K1.
  K1  set_thread_resolved(true): every Slite write this session has a KB Change Log row
      (append-blocks paragraph "YYYY-MM-DD · ...").
  A1  (needs a real wake from Andy/Louis, read by principal_info; dreaming 236) Texts and emails out (Project Blue / Gmail / GHL conversations send): only in a session
      where Andy or Louis wrote (a principal message). Routine runs and thread-to-thread asks
      never message people on their own.
  OB1 Bulk lead sends (dreaming 259, Andy "all" 22 Dec; F-041 repeated 4 + 21 Dec): from the 6th different person
      messaged in a session (Project Blue, Gmail send/forward, GHL conversation sends and workflow enrolments), each one
      must be on the "send" list of an outreach.py check from the last 24 h; a "held" person is always blocked; a GHL
      campaign schedule/send or a group enrolment needs a check that passed 50+ people first. Doesn't replace A1 or anyone's go. Not covered: sends made inside n8n.
  C1  git commit: sh tools/check.sh must pass first (CLAUDE.md), once per exact set of files (check_stamp.py).
  K2  post_message / edit_message saying something is missing, not created, never ran or at zero
      must name the check it rests on ("checked ...", a read-back, an execution id) or say
      "unchecked" (dreaming 190, Andy 10 Dec; Checked-claims rule; eval F-050).
  SOR-CHECK-G92  post_message / edit_message can't end by offering a read ("Want me to pull each call?"): do it, then
      post the result (dreaming 257, Andy 21 Dec; copy_rules.offers_own_check).
  K3  Slite create-note: look first (rulebook F7, Andy 11 Dec: audits "should have just built onto
      that page instead of making its own ... It is the whole point of the database"). The session
      must have read the Canonical page index or run search-notes before it creates a page. The
      monthly "KB Change Log" page is exempt.
  K4  Must-read Slite pages (Slite usage audit 14 Dec, Andy picked "All fixes F1-F8"; swarm.py SW-READ). A
      scheduled seat run (claims ads-head, show-head, close-head, data-head, creative-queue or head-review) can't
      resolve until it called get-note on each of its pages (swarm.must_read: memory pages + MUST_READ). The AI
      card is enough (fullContent false or a block range).
  K5  Slite read line (same audit, F6). A thread's archive report (message_coordinator with "Lessons:") needs a
      "Slite read:" line naming the page ids the work rested on, or "Slite read: none, <why>". Lessons rows
      26 Nov-14 Dec: about 1 in 10 of Andy's corrections were facts already written in Slite or memory.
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
      (set_thread_resolved with thread_id). Only "Cards:" lines that reached this session as a relay
      (<relay ...>...</relay>) count for (b); lines seen in read_thread / tool output never do, and a
      scheduled routine run is a thread (dreaming 225, 13 Dec: D1 blocked a dreaming run that had
      only read other threads' archive reports). (a) A thread can't resolve itself until every card it
      posted (request_decision, post_widget) is named in a message to the coordinator on a
      "Cards:" line. (b) The coordinator can't end a turn (no_reply_needed, post_message with
      last_message) while a "Cards: cmsg_..." id it was sent has not been resolved with
      set_thread_resolved thread_id=<that id>.

  S1  Conversion signal before any ad loads (Andy 12 Dec, dreaming 211: "turn 211 into unfailable
      code"; lessons 26 Nov kit page + 11 Dec client ads "otherwise, we won't be getting signal").
      Creating, loading, launching, swapping or turning on ads (Higgsfield meta_ads_write; n8n code or
      Bash calling the Graph API ads/adsets/adcreatives edges, and running such a workflow; a Grokbot
      operate/ask job to launch/load/swap ads) needs a signal check earlier in the session: a Callix
      tracking read, a Whop pixel/events read (validate_pixel, /events journey), or a Meta pixel
      read (adspixels, test events, events received). Pausing ads or budget-only edits pass.
  W1  Wrap-up line (project rule 4, Andy: "Is this good to resolve?"; dreaming 212). A thread can't
      resolve itself while its last post to Andy neither says "resolving" nor names the open item.
  W1b Wrap-up after a go (dreaming 226, Andy 14 Dec "Apply it all"; lessons 13 Dec 10:31 PM + 11:28 PM, eval F-061:
      "Why is this not resolved?" / "Good to resolve?"). When the latest message from Andy or Louis is a go
      ("yes", "apply", "approved", "send it" ...), a post that ends the turn (post_message last_message) must say
      "resolving" or name the one open item.
  W1c No staying open to watch (dreaming 226). A post that ends the turn and promises a later read ("after the
      first run", "once it runs", "I'll report tomorrow") needs the same turn to hand it over: message_coordinator,
      or a person-asked send_later / fresh create_trigger.
  W2  A named check time always posts its result (dreaming 213; lesson 11 Dec, Andy "You forgot to
      check"). When this session's last post promised a check at a time ("I check again at 6:05 PM
      ET"), a later turn can't end with no_reply_needed without posting the result, even "no change".
  W3  "Do not say" only when Andy banned it (dreaming 214; lesson 11 Dec, Andy "It is technically
      allowed, but we don't push it."). Memory, Slite and rule-file writes may not mark wording
      "do not say / never say / banned" unless a message from Andy or Louis in this session uses ban
      words; otherwise write "not in our standard line".
  H1  Ads head acts only on its code verdict (Andy 14 Dec: "Write all of it into code so that it actually
      has to follow it."). In a session that claimed routine_key "ads-head", a card (request_decision /
      post_widget) or a Meta write (n8n run, Grokbot job, Higgsfield meta_ads_write, Bash Graph API) needs
      today's ET verdict from house-rules/scripts/ads_head.py at ads/ads-head/runs/<date>/verdict.json;
      the card must be allowed (not Mon/Thu, a pause breach, none pending) and carry the verdict's
      question; a write may name only the verdict's pause targets, after the card was posted. The lead alarm
      card (verdict.alarm_card, AH-ALARM-LEADS; Andy 15 Dec "why is the ads head not doing anything about the no
      leads") passes whatever holds the pause card, with its exact question; it never enables a Meta write.
  H2  (also SW-ACT-ONE and SW-RESEARCH, Andy 24 Dec "make all five" + "use our research model in every single run": the run
      card names one move at most or says why there is none; `research.py done` passed in this run, H6 too; a Close run
      card carries the CH-TRACK "Unpaid leads:" line; a DRAFT card needs a #marketing-team draft post linking the doc and the card)
  H2  Swarm head runs finish their duties (Andy 14 Dec: heads assign each other tasks, research when stuck,
      "everything will be stored in Slite, so we never have to remake mistakes"). In a session that claimed
      routine_key ads-head, show-head or close-head, set_thread_resolved needs that day's verdict and: its run card
      posted to Swarm HQ (create_tasks naming verdict.run_card); a comment on every verdict.must_answer card;
      when verdict.research_required is non-empty, a Jeremy AI message plus an outside source on our business
      type (YouTube transcripts: Hormozi, Ravi Abuvala, Jeremy Haynes, Cole Gordon, anyone on point); every verdict.memory_pages page read and a line appended to the head's own.
      A Show or Close head card must be allowed by its verdict and carry verdict.card_question. A Close
      head run can't call a send tool (texts, email, Slack, Whop/Kajabi DMs, GHL message ops): CH-SEND. When
      verdict.onboarding_required, the head's onboarding audit file must pass swarm.py lint onboarding
      (SW-ONBOARD, Andy 14 Dec: a new head audits like a new C-suite hire). When verdict.postmortem_required
      (Show head), yesterday's post-mortem at verdict.postmortem_path must pass show_head.pm_problems (SH-PM,
      Andy 15 Dec: "analyze the calls that showed and didn't show, and why, and ... break it down by ad set").
  H3  Monthly CEO letter (SW-LETTER, Andy 14 Dec). In a session that claimed routine_key ceo-letter,
      set_thread_resolved needs swarm/letters/<last month>.facts.json and <last month>.md passing
      swarm.py lint letter with the mood the numbers give (swarm.mood: distressed / concerned / proud).
  H4  Stamped inputs (Andy 14 Dec: "The hook blocks any verdict whose inputs don't match the builder's stamp, so the bot
      can't change the numbers"). In a session that claimed ads-head, show-head, data-head or close-head, a card, a Meta write or
      set_thread_resolved needs, next to that day's verdict.json: record.json (the n8n builder's record, sha256 of its
      numbers_json = its stamp), inputs.json equal to the record's numbers plus only that head's context keys
      (data_head.py check_inputs), verdict.inputs_stamp = the record's stamp, the verdict's decisions equal to the
      head's script re-run on inputs.json (every key but onboarding_*), the record dated today (ET), and the stamp
      among the builder's last 30 for that head (live GET of the builder endpoint). A crash in the head script blocks
      (never fails open). A card needs the verdict's card_allowed. Meta-write gating applies to the Ads head only.
      If the builder can't be reached now, the run may still resolve (DH-DOWN, even with no record), but no card or
      Meta write passes.
      AH-TRUTH (Andy 14 Dec 03:43Z): an Ads/Show/Close head card or Meta write is refused when truth_gate.py,
      run on inputs.json itself, says the sources disagree (data health under 70, unverified freshness, tracker vs
      Callix bookings/spend/cash gap, unknown-source share, per-set coverage under 80%). TG-HANDOFF: a head's
      create_tasks "[X→Y] key: ..." card must have its key in the verdict's hq_cards.
  H1c Change-day task (routine_key ad-change-day) follows today's Ads verdict truth gate (audit 14 Dec): no Meta
      write on an id in verdict.held; a card naming a held id must show the tracker vs Callix conflict (contain
      "Callix"); no Ads verdict for today = no card or Meta write naming an ad id.
  H5  Sentinel dispatch (SW-DISPATCH, Andy 14 Dec 01:50Z: "It never wakes the 332k coordinator session"). In a session
      that claimed routine_key sentinel-dispatch, fire_trigger may target only a head event task, after
      `sentinel.py dispatch` ran and its records were written to swarm_dispatch, with no text; never the coordinator. Head event runs wake nobody.
  H6  Head event runs keep memory (SW-EVENTRUN; Andy: "as long as this can keep memory via slite"). In a session
      that claimed ads-head-event, show-head-event, close-head-event or data-head-event, set_thread_resolved needs the shared and
      own Slite memory pages read and a line appended to the own page with a projection or "no move". Only the
      Ads head calls the executor, and only to pause (H1 also covers ads-head-event); CH-SEND holds for Close.
  H7  Head performance review (HR-CARD; Andy 14 Dec: who keeps the heads improving -> review Mon/Wed/Fri). In a session
      that claimed head-review, set_thread_resolved needs swarm/hr/reviews/<date>.scores.json (head_review.py grade)
      and a scorecard <date>.md that passes head_review.lint (code's weakest head, change class, backup, projection).
      HR-LOG: every refusal in a head run (any key in HEAD_DIRS, event runs, creative-queue) appends a row to
      swarm/hook-refusals.jsonl so the review can grade reliability.
  H8  Heads run as often as needed (SW-RERUN; Andy 15 Dec 2026 11:14 PM ET: "Ads head needs to run as many times as
      possible in a day as needed to improve its scoreb[oard]" ... "And all heads for that matter"). In a session that
      claimed a head's daily or event routine (ads-head, show-head, close-head, data-head and their -event keys),
      set_thread_resolved needs `sentinel.py rerun-check <head> <verdict.json>` run first; when it printed a row, the
      row goes to swarm_events (kopo81BC6NG7pG17) before resolving, so the head is woken again for what it left.
  H9  Heads improve from each review (HR-FOLLOW; Andy 16 Dec 2026: "whenever you do the review, open the heads and have
      them read the reviews, and also have them improve based on it"). In a session that claimed a head's daily or
      event routine, set_thread_resolved needs `head_review.py follow-check <head> <verdict.json>` to have printed
      "HR-FOLLOW ok <head>": the verdict says done/held/cant, with a note, for every item of the newest review brief.
  H10 Stuck on data = the Data head fixes it before the report (DF-*, datafix.py; Andy 23 Dec 2026: "make it so that the
      heads that get stuck on data wake the data head and have it fix it before continuing so the morning reports have
      finals instead of just holds"). In an Ads, Show or Close head run whose newest verdict today has data_first, the
      run card, a plan/update/eod status and set_thread_resolved are blocked until datafix.py check says "post"; a
      report with a gap still open needs a "Still open: ... owner: ... next check: ..." line per gap. The head may set
      its own recheck (send_later, up to 20 min, "datafix recheck") once its wake row is in swarm_events. The Data head
      closes a datafix: event only with a "fixed:" or "unresolved:" row from datafix.py answer.
  H11 Client ads head acts only on its verdict (CA-ASK, client_ads_head.py; Andy 24 Dec 2026: "Can we have an ads head for
      two clients"). In a session that claimed routine_key "client-ads-head", a card must carry the exact question
      of one of today's asks, and a Meta write may only turn off ids in today's asks, after that ask's card was posted.
      Budgets, launches and edits never pass: client accounts have no auto-pause.
  AK1 Confirm before acting on a statement (dreaming 231; lesson 13 Dec booking window: Andy described how the
      window already works and a thread published a 24/48h cap). An n8n workflow update/publish/restore or a GHL
      workflow write is blocked while the latest message from Andy or Louis has no ask in it (no question mark, no
      ask verb like "can you", "make", "fix", "change", "yes", "go"). Confirm the ask in one line first; his reply
      unblocks it. "All", "both" or numbers count as a yes when Claude's last message asked which numbered items to
      apply (picked_numbers, dreaming 273). Sessions with no message from Andy or Louis (routines, briefs) are not affected.
  SC1 SCALE takes proven ads only (dreaming 228; lesson 13 Dec 10:42 PM: 4 untested statics launched into SCALE).
      An ad create/load/swap that names a SCALE set must carry "test pass: <ad id>" (the passing test record of
      that creative); new creative goes to a TEST set.
  DC1 One Discord message per post (dreaming 229; Andy 13 Dec 11:11 PM ET deleted a 6-message list: "Please send it
      as one message with a Google Doc link."). An n8n workflow build/update or a Bash call that posts to Discord
      (/channels/<id>/messages) can't chunk text into several messages (chunk/slice/splitInBatches, more than one
      /messages call) or carry a content string over 1,900 chars. Long posts = one short note + a Google Doc link.
  TC1 Taste critic before any design goes out (Andy 14 Dec, after a lead-magnet page skipped it: "why did you not use
      taste critic" / "make it in code that we have to use that and its required for design stuff"). Attaching a
      design file (image, svg, html, or a video named as a graphic/motion/ad) to a post, publishing an artifact
      (publish_files / publish_version / edit_version, or a frame attachment), deploying a site or page (Higgsfield,
      Netlify, Typeform publish, Kajabi landing/theme, GHL funnel/page writes, Bash deploys) or loading ad media via
      Higgsfield meta_ads_write needs a passing record from taste-critic/scripts/taste_critic.py in
      /mnt/project-files/design/critic: winner scored first, ours >= winner total and 4+ on real and legible, no hard
      fails, side-by-side sheet built, and the exact bytes (sha256) or the published id/url covered. Charts and
      evidence screenshots pass with an explicit `exempt` record. A file attached to a message (shown, not published)
      may total up to 2 under the winner if the judge said ship and the message gives both totals (dreaming 274).
  R1  Meta writes never go through Grokbot (dreaming 215, tightened by 237; lessons 11 Dec client swap
      sat 85 min on a Grokbot job, 15 Dec Grokbot held approved changes for its own card). A Grokbot
      operate/ask job that changes Meta ads, ad sets, creatives or budgets is always blocked: use a guarded
      one-shot n8n workflow (allow-listed ids/values, credential + log table), then read the change back.

  CL1 (Andy 16 Dec 2026, dreaming thread: "Share all memory and code with clone project too to install" /
      "Always do that after updating" / "Add that to the code too") in the BG Marketing project,
      set_thread_resolved after an update (repo push or merge, a write to Rules for every AI
      PffmHXaX1wLJeE, a Mac Remote Control change, or a memory write outside a scheduled routine) needs a
      send_to_claude_project to bg-clone in the same session: what changed, the memory text, the code to
      pull and what to install.

  MR1 EX1 KY1 KY2 (dreaming 265-268, 23 Dec 2026): in guard_rules.py, with their own docstring and tests. The same day
      H4's hand-off check started running on mcp__Asana__create_tasks (269).

Its own errors are reported and kept (crash.py): a bug here doesn't freeze every thread, but it does hold sends, spend and
deletions. A rule that fires always explains itself. Tests: .claude/hooks/test_project_rules.py.
"""
import datetime
import glob
import json
import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crash
try:
    import guard_rules
except Exception as e:  # a broken guard file must not switch off the rules below
    crash.keep("guard_rules.py", e)
    guard_rules = None

ROUTINE_MARK = "one scheduled run of the routine"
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
    r"|(0|zero|no) (bookings?|leads?(?! (names?|details?|magnets?|forms?))|sales(?! pitch)|events?|results?)\b|at (zero|0)\b(?![:.]\d| sec)|(is|are|was|were|still) missing\b"
    r"|(?<!\bI )(?<!\bwe )(hasn'?t|haven'?t|has not|have not) (yet )?(been )?(created|recorded|scored|connected|sent|run|fired|published|posted|synced)"
    r"|(?<!\bI )(?<!\bwe )(didn'?t|did not) (run|fire|send|sync|record|create|connect|post|publish)\b"
    r"|(doesn'?t|does not|isn'?t|is not|wasn'?t|was not) (send|sending|sent|live|connected|running|created))", re.I)
CHECK_NAMED = re.compile(r"checked|read-?back|verified|exec(ution)?\s*(id\s*)?#?\d|\bper (the )?(live|api)", re.I)
CANON_INDEX = "gwzuXC0mBhvPGA"
BROWSER_WAIT = re.compile(
    r"shared[- ](chrome|browser|mac)"
    r"|\bbrowser\s*(slot|lane|turn|queue|lock)s?\b"
    r"|\b(chrome|browser)( \d)?\s+(is|was|are|'s)\s+(now\s+)?(busy|free|taken|in use|occupied|available|locked|tied up)"
    r"|\b(wait|waiting|waits|queued?|queuing|blocked|held)\s+(on|for|behind)\s+(the\s+|a\s+|another\s+|a\s+free\s+)?(chrome|browser|mac)"
    r"(?!\s+to\s+(?!free|be\b|become\b|open\b|clear\b)\w)"
    r"|\b(free|available)\s+(chrome\s+)?browser\b"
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
    r"^mcp__(n8n(-[0-9a-f]+)?__(create_workflow_from_code|update_workflow|publish_workflow|restore_workflow_version)"
    r"|Netlify__netlify-deploy-services-updater"
    r"|Higgsfield__(create_website|deploy_website|publish_website)"
    r"|Typeform__(forms-public_create_form|forms-public_publish_form|pages-public_create_page|pages-public_publish_variant)"
    r"|Tony_Kajabi__(create_landing_page|update_landing_page|publish_theme_changes|create_automation"
    r"|update_automation|create_form|update_form))$")
GHL_BUILD = re.compile(
    r"(funnel|page|website|workflow|form|survey|trigger-?link|calendar)s?\b.{0,40}\b(create|update|publish|add|post|put)"
    r"|\b(create|update|publish|add)\w*[-_. ]{0,3}\w*(funnel|page|website|workflow|form|survey|trigger-?link|calendar)", re.I)
BASH_DEPLOY = re.compile(r"(^\s*|[;&|(]\s*|\n\s*)(\w+=(\"[^\"]*\"|'[^']*'|[^\s\"']\S*)?\s+)*(npx\s+(-\S+\s+)*)?(netlify(-cli)?(@\S+)?\s+deploy|vercel\b[^\n;&|]*\s--prod"
                         r"|wrangler(@\S+)?\s+(pages\s+)?(deploy|publish)|firebase\s+deploy)\b")
BUILT_SAID = re.compile(
    r"\b(built|build|published|publish|launched|launch|deployed|activated|went live|is live|LIVE)\b"
    r".{0,60}\b(funnel|landing|opt-?in|page|site|form|calendar|checkout|workflow|automation|n8n)", re.I)
CALLIX_LINE = re.compile(r"Callix\s*:", re.I)
GHL_SEND = re.compile(r"(?<![a-z])send", re.I)  # on the operation id only: reason and params also name messages in reads


CLAIM = re.compile(r"^mcp__(n8n|BG_bridge)__claim_routine_run$")  # BRIDGE-NAMES: both projects run heads
CLAIMED = re.compile(r'"claimed"\s*:\s*(true|false)')
CARD_TOOLS = {"mcp__hearthbot__request_decision", "mcp__hearthbot__post_widget"}
# n8n "BG — Swarm status post (#marketing-team)": posts status text only (Andy 14 Dec card), never touches Meta.
STATUS_WF = "DbWsLlIWeT1sdSzj"
CARDS_LINE = re.compile(r"Cards?:\s*((?:cmsg_[A-Za-z0-9]+[\s,;/]*(?:and\s+)?)+)")
CMSG = re.compile(r"cmsg_[A-Za-z0-9]+")
THREAD_MARK = "You are a Thread Session"
RELAY = re.compile(r"<relay\b.*?</relay>", re.S)
USED = re.compile(r'"used_tokens"\s*:\s*(\d+)')
BIND_LIMIT = 150000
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


def d1(tool, inp, uses, text, cards, marks):
    """D1: every card gets resolved: the thread hands its card ids over, the coordinator resolves them."""
    thread = THREAD_MARK in marks or ROUTINE_MARK in marks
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
        relayed = " ".join(RELAY.findall(text))
        for m in CARDS_LINE.finditer(relayed):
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


def own_usage(path):
    """used_tokens from this session's latest get_session call on itself (no session_id), or None."""
    if not path or not os.path.exists(path):
        return None
    mine, last = set(), None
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
                    if x.get("type") == "tool_use" and x.get("name") == "mcp__claude-code-remote__get_session" \
                            and not (x.get("input") or {}).get("session_id"):
                        mine.add(x.get("id"))
                    elif x.get("type") == "tool_result" and x.get("tool_use_id") in mine:
                        m = USED.search(json.dumps(x.get("content")).replace('\\"', '"'))
                        if m:
                            last = int(m.group(1))
                    stack.extend(x.values())
                elif isinstance(x, list):
                    stack.extend(x)
    return last


def went_through(name, inp, result):
    """False when a call was refused or failed, so nothing counts as done. Bash that exited non-zero still ran, a head runs
    on after a failed claim, and a failed send may have reached the person (OB1 counts it)."""
    if not (result or {}).get("is_error"):
        return True
    said = json.dumps(result.get("content"))
    return (name == "Bash" and "Exit code" in said[:45]) or bool(CLAIM.match(name or "")) or (
        is_lead_send(name or "", inp) and "hook error" not in said)


def turn_uses(path):
    """Tool uses since the latest wake (a new user turn), or None if unknown."""
    if not path or not os.path.exists(path):
        return None
    turn, results = [], {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            msg = obj.get("message") if isinstance(obj, dict) else None
            if obj.get("type") == "user" and isinstance(msg, dict):
                c = msg.get("content")
                blocks = c if isinstance(c, list) else [{"type": "text", "text": c}]
                results.update((b.get("tool_use_id"), b) for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result")
                if not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in blocks) \
                        and "<wake " in json.dumps(c):
                    turn = []
                continue
            if obj.get("type") == "assistant" and isinstance(msg, dict):
                for b in msg.get("content") or []:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        turn.append((b.get("name"), b.get("input") or {}, b.get("id")))
    return [(n, i) for n, i, t in turn if went_through(n, i, results.get(t))]


def transcript(path):
    """(tool_uses, raw_text) for this session so far. A claim's input also carries its answer ("claimed")."""
    uses, raw, results = [], [], {}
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
                        uses.append((x["name"], x.get("input") or {}, x.get("id")))
                    elif x.get("type") == "tool_result":
                        results[x.get("tool_use_id")] = x
                    stack.extend(x.values())
                elif isinstance(x, list):
                    stack.extend(x)
    text = "".join(raw).replace('\\"', '"')
    done = []
    for n, i, t in uses:
        if not went_through(n, i, results.get(t)):
            continue
        answer = CLAIMED.search(json.dumps(results[t].get("content")).replace("\\", "")) \
            if CLAIM.match(n) and i.get("action") != "check" and t in results else None
        done.append((n, dict(i, claimed=answer.group(1) == "true") if answer else i))
    return done, text


def is_build(tool, inp):
    if BUILD_TOOLS.match(tool):
        return True
    if tool == "mcp__GoHighLevel__execute_operation":
        op = str(inp.get("operation") or inp.get("operationId") or inp.get("name") or json.dumps(inp)[:200])
        return bool(GHL_BUILD.search(op))
    if tool == "Bash":
        cmd = inp.get("command") or ""
        # a deploy run, not a deploy written into a file or test (heredoc / python -c)
        return "<<" not in cmd and not re.search(r"\bpython3?\s+(-\w+\s+)*-c\b", cmd) and bool(BASH_DEPLOY.search(cmd))
    return False


def t1(tool, inp, uses):
    """T1: Callix tracking checked before a build; named in the archive report."""
    checked = any(CALLIX_READ.match(n) for n, _ in uses)
    if is_build(tool, inp) and not checked:
        return ("T1: no funnel, site, form or automation gets built or published until its Callix "
                "attribution is checked (Andy 11 Dec). First read Callix for the account it feeds "
                "(BG Callix, or Dmytrii_Khoma_Callix for that client): get_tracking_setup, then the URL rule "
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


# S1 / R1: ads and Meta writes
AD_EDGE = re.compile(r"(graph\.facebook\.com|act_\w+/)[^\s\"']{0,80}/(ads|adsets|adcreatives|copies)\b"
                     r"|act_\w+/(ads|adsets|adcreatives)\b", re.I)
AD_ASK = re.compile(r"\b(launch|load|create|duplicate|swap|publish|turn on|activate|upload|add|go live with)\w*\b"
                    r".{0,60}\b(ads?|ad ?sets?|creatives?|campaigns?)\b", re.I)
AD_PAUSE_ONLY = re.compile(r"\b(pause|turn off|switch off|stop|budget|bid|cap)\b", re.I)
META_WORD = re.compile(r"\b(meta|facebook|fb|instagram|ig|act_\d+|ad ?account|ads manager)\b", re.I)
META_CHANGE = re.compile(r"\b(launch|load|create|duplicate|swap|publish|turn on|turn off|activate|pause|upload"
                         r"|change|edit|update|raise|cut|lower|increase|set)\w*\b.{0,60}\b(ads?|ad ?sets?|creatives?"
                         r"|campaigns?|budgets?|destination|url)\b", re.I)
META_ADD = re.compile(r"\b(add(ing)?|go(ing)? live with)\b.{0,60}\b(ads?|ad ?sets?|creatives?|campaigns?)\b"
                      r"(?!\W+(spend|costs?|numbers?|results?|data|stats?|reports?|performance|names?|ids?|comments?)\b)", re.I)
META_API = re.compile(r"graph\.facebook\.com|facebookGraphApi")
API_SEND = re.compile(r"-\w*X\s*[\"']?(POST|DELETE)|(?-i:\bcurl\b[^\n;|]*(?<!date)\s-\w*[dF](?=[\s\"'@$]|\w+=))"
                      r"|--data|--json|--form|[(,]\s*(\\n\s*)?data\s*=|\.(post|delete)\(|[\"'](POST|DELETE)[\"']", re.I)
SET_ON = re.compile(r"(?:\b|-d)status[\"']?\s*(?:[:=](?!=)|,\s*[\"']?value[\"']?\s*:)\s*[\"']?ACTIVE\b")
SPEND_FIELD = re.compile(r"\b((daily|lifetime)_(budget|spend_cap|min_spend_target)|spend_cap|bid_\w+)(?=[\"']?\s*[:=](?!=))")
SIGNAL_TEXT = re.compile(r"validate_pixel|adspixels|test_event|events_received|/events\b|pixel[_ ]?(check|events|read)"
                         r"|conversion[_ ]?events?|capi[_ ]log", re.I)
# The bridge connector is "n8n" in BG Marketing and "BG bridge" in bg-clone (BRIDGE-NAMES).
# The n8n connector itself is "n8n-<hex>" in BG Marketing and plain "n8n" in bg-clone (N8N-NAMES), so the rules accept both.
# N8N_ANY takes a plain "n8n" tool only when it works on workflows or data tables: BG Marketing's bridge tools share that name.
N8N_ANY = re.compile(r"^mcp__n8n(-[0-9a-f]+__|__\w*(workflow|data_table))")
GROKBOT_JOB = {"mcp__n8n__operate", "mcp__n8n__ask_grokbot", "mcp__BG_bridge__operate", "mcp__BG_bridge__ask_grokbot"}
N8N_RUN = re.compile(r"^mcp__n8n(-[0-9a-f]+)?__(test_workflow|execute_workflow|publish_workflow|create_workflow_from_code|update_workflow)$")


def signal_checked(uses):
    for n, i in uses:
        if CALLIX_READ.match(n):
            return True
        blob = json.dumps(i)
        if (n.startswith("mcp__Whop__") or n.startswith("mcp__Higgsfield__meta_ads_read")
                or N8N_ANY.match(n) or n == "Bash") and SIGNAL_TEXT.search(blob):
            if n.startswith("mcp__Whop__") or n.endswith("meta_ads_read") or not AD_EDGE.search(blob):
                return True
    return False


def unescaped(blob):
    return re.sub(r'\\+"', '"', blob)


def meta_send(blob):
    """A call to Meta's API that changes something (curl -G, plain reads and another node's POST don't)."""
    return any(META_API.search(p) and API_SEND.search(p) and not re.search(r"\s(-G|--get)\s", p)
               for p in re.split(r"node\(\{|\"parameters\"\s*:", blob))


def ad_code(blob):
    """Code that makes an ad or switches one on."""
    blob = unescaped(blob)
    return bool(AD_EDGE.search(blob) or (meta_send(blob) and SET_ON.search(blob)))


def higgsfield_change(inp):
    """'pause', 'delete', 'spend' (budget and bid fields only) or 'other', from the action and fields, never the name or copy."""
    action = re.match(r"pause|delete|update|", str(inp.get("action") or "").lower()).group(0)
    if action != "update":
        return action or "other"
    args = {k: v for k, v in (inp.get("args") or {}).items() if k != "id"}
    if args and args.pop("status", "PAUSED") == "PAUSED" and all(SPEND_FIELD.match(k + "=") for k in args):
        return "spend" if args else "pause"
    return "other"


def ad_write(tool, inp, uses):
    blob = json.dumps(inp)
    if tool == "mcp__Higgsfield__meta_ads_write":
        return higgsfield_change(inp) == "other"
    if tool in GROKBOT_JOB:
        return bool(AD_ASK.search(blob) and META_WORD.search(blob)) and not (
            AD_PAUSE_ONLY.search(blob) and not re.search(r"\b(launch|load|create|duplicate|swap|publish|activate)", blob, re.I))
    if tool == "Bash":
        cmd = inp.get("command") or ""
        return "<<" not in cmd and ad_code(cmd) and bool(re.search(r"-X\s*POST|-F\s|--data|-d\s", cmd) or meta_send(cmd))
    if N8N_RUN.match(tool):
        if ad_code(blob):
            return True
        wid = inp.get("workflowId") or inp.get("id")
        if wid and tool.endswith(("test_workflow", "execute_workflow", "publish_workflow")):
            return any(N8N_RUN.match(n) and ad_code(json.dumps(i)) and str(wid) in json.dumps(i)
                       for n, i in uses)
    return False


def s1(tool, inp, uses):
    """S1: no ad loads before the page's conversion signal is checked."""
    if ad_write(tool, inp, uses) and not signal_checked(uses):
        return ("S1: no ad gets created, loaded, swapped or turned on until the destination page's conversion "
                "signal is checked (Andy 12 Dec, dreaming 211). First read the signal for that account: BG -> "
                "Callix get_tracking_setup / list_url_rules + a journey read; client on Whop -> Whop validate_pixel "
                "on the destination URL and its /events for a site -> checkout -> purchase journey; Meta pixel -> "
                "adspixels stats or test events. Put the result as a row in checks.md, fix a missing signal or "
                "tell Andy, then load the ads.")
    return None


def r1(tool, inp, uses):
    """R1: Meta changes go through an n8n workflow first; Grokbot is the fallback."""
    if tool not in GROKBOT_JOB:
        return None
    blob = json.dumps(inp)
    if not (META_WORD.search(blob) and (META_CHANGE.search(blob) or META_ADD.search(blob))):
        return None
    return ("R1: Meta ad changes never go through Grokbot (dreaming 237; Andy 15 Dec: \"Do the changes yourself. "
            "Don't do it through Grokbot.\"). Make them in a guarded one-shot n8n workflow that allow-lists the "
            "ids and values, with the account's Meta credential and a log table; read the change back before "
            "you say it is live.")


# W1-W3: wrap-up, promised checks, ban wording
WRAP = re.compile(r"\bresolving\b|\bopen item\b|\bstill open\b|\bopen:\s|\bone open\b|\bwaiting on you\b|\bneeds you\b", re.I)
CLOCK = r"\s*~?\s*\d{1,2}(:\d\d)?\s*([ap]\.?m|et)\b"
PROMISE = re.compile(
    r"\b(i|we)(\s+will|'ll|\s+am going to)?\s+(re-?)?(check|look|read)"
    r"(\s+(?!(was|were|is|are|had|has|did|said|says|forward|good|like)\b)[\w'-]+){0,5}?\s*(\b(at|around|about|by)|~)(\s+(about|around|roughly))?" + CLOCK
    + r"|\bnext check\b.{0,20}\b\d{1,2}(:\d\d)?\s*([ap]\.?m|et)\b"
    r"|\bcheck(ing)?[- ]in (at|around|about|~)" + CLOCK, re.I)
BAN_WRITE = re.compile(r"\b(do not|don'?t|never)\s+(say|write|mention|use (the|that|this) (line|phrase|word|wording))\b"
                       r"|\bbanned\b|superseded,?\s*do not", re.I)
BAN_SAID = re.compile(r"\b(ban|banned|never say|don'?t say|do not say|stop saying|never mention|don'?t mention"
                      r"|do not mention|can'?t say|cannot say|never use (that|this|the) (line|word|phrase))\b", re.I)
# AK1-SPAWN (Andy 19 Dec card "Apply it and fix the check"): only a real <message ...> tag counts, never one from="system"
# (the thread-spawn note "You are a Thread Session created by ..." is trust="principal" but is not Andy's words) and never
# escaped relay text (&lt;message ...). Andy's relayed words count through <cited ... author="user" ...> (real cited tags
# carry id/name attributes, which the old literal '<cited author="user">' never matched).
PRINCIPAL_MSG = re.compile(r'<message(?![^>]*\bfrom="system")[^>]*\btrust="principal"[^>]*>(.*?)</message>'
                           r'|<cited\b[^>]*\bauthor="user"[^>]*>(.*?)</cited>', re.S)
CITED_BAN = re.compile(r"(Andy|Louis)[^.\n]{0,40}\b(\d{1,2} \w{3}|said|typed|banned)\b[^.\n]{0,40}[\"\u201c']", re.I)
W3_RULES = re.compile(r"/\.claude/|/kit/|CLAUDE\.md$")  # the files that hold rules
W3_EXEMPT = ("/.claude/hooks/", "/tests/", "lessons.md", "/evals/", "lessons-archive")


def posts(uses):
    return [i.get("text") or "" for n, i in uses if n == "mcp__hearthbot__post_message"]


def w1(tool, inp, uses, text):
    if tool != "mcp__hearthbot__set_thread_resolved" or inp.get("resolved") is not True or inp.get("thread_id"):
        return None
    p = posts(uses)
    if p and not WRAP.search(p[-1]):
        return ("W1: Andy shouldn't have to ask \"good to resolve?\" (project rule 4). Post a wrap-up that ends "
                "with \"Nothing needed, resolving.\" or names the one open item, then resolve.")
    return None


GO_WORD = re.compile(r"^\W*(yes|yep|yeah|go|go ahead|approved?|apply( it| them)?( all)?|do it|do all|send( it| all)?|ship it"
                     r"|looks good|lgtm|perfect|good(?! (morning|afternoon|evening))|great|ok(ay)?|confirmed?|all good|both|build it)\b", re.I)
LATER_READ = re.compile(
    r"\b(after|once|when)\s+(((the|its|tomorrow'?s)(\s+first)?|first)\s+(live\s+)?run|it runs|it fires|it sends|it lands)\b"
    r"|\bi'?ll\s+(read|check|report|post|look)\b[^.\n]{0,60}\b(tomorrow|later|tonight|after|once|when)\b"
    r"|\b(read|check|watch)\s+(the\s+)?first\s+(live\s+)?run\b", re.I)
W1C_HANDOFF = {"mcp__hearthbot__message_coordinator", "mcp__claude-code-remote__create_trigger",
           "mcp__claude-code-remote__send_later"}


THREAD_PROMPT = "working in a thread of a project"


def principal_info(path):
    """(latest message from Andy/Louis or None, is_thread) read only from wakes (user turns that are not tool
    results). The system prompt snapshot and tool output never count: both quote example or source text."""
    said, thread = None, False
    if not path or not os.path.exists(path):
        return said, thread
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue
            att = obj.get("attachment")
            if isinstance(att, dict) and att.get("type") == "prompt_snapshot":
                thread = thread or THREAD_PROMPT in json.dumps(att.get("systemPrompt"))
                continue
            msg = obj.get("message")
            if obj.get("type") != "user" or not isinstance(msg, dict):
                continue
            c = msg.get("content")
            blocks = c if isinstance(c, list) else [{"type": "text", "text": c}]
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "text" and "<wake " in (b.get("text") or ""):
                    for a, bb in PRINCIPAL_MSG.findall(b["text"]):
                        said = (a or bb or "").strip()
    return said, thread


def session_marks(path):
    """The text where ROUTINE_MARK and THREAD_MARK are real: user turns and the prompt snapshot, never tool calls, tool
    output, a compaction summary or a background task's result."""
    found = []
    if not path or not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if ROUTINE_MARK not in line and THREAD_MARK not in line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            att, msg = obj.get("attachment"), obj.get("message")
            if isinstance(att, dict) and att.get("type") == "prompt_snapshot":
                found.append(json.dumps(att.get("systemPrompt")))
            elif obj.get("type") == "user" and isinstance(msg, dict) and not obj.get("isCompactSummary"):
                c = msg.get("content")
                for b in c if isinstance(c, list) else [{"type": "text", "text": c}]:
                    if isinstance(b, dict) and b.get("type") == "text" and not (b.get("text") or "").startswith("<task-notification"):
                        found.append(b.get("text") or "")
    return "\n".join(found)


PICK_ASK = re.compile(r"\bwhich(?: \w{1,20}){1,5} should (?:i|we) apply\b([^\n?]{0,80})\?", re.I)
PICK_REST = {"both", "all", "none", "neither", "or", "and", "of", "them"}  # "apply last?" or "apply to ads?" is another question
PICK_ITEM = re.compile(r"(?m)^[*\s-]{0,4}(\d{1,4})[.)]\**(?=\s)")
PICK_ALL = {"all", "both", "all of them", "both of them", "all of these", "both of these"}
SHOWN_TOOLS = {"mcp__hearthbot__post_widget", "mcp__hearthbot__request_decision", "mcp__hearthbot__edit_message"}


def offered_numbers(ask):
    """The item numbers in a message that asks "Which of these should I apply: 271, 272, both or neither?", else empty."""
    m = PICK_ASK.search(ask)
    if not m or ask.count("?") != 1 or set(re.findall(r"[a-z]+", m.group(1).lower())) - PICK_REST:
        return set()
    return set(PICK_ITEM.findall(ask))


def only_picks(said, offered):
    """True when the message is nothing but "all"/"both" or offered numbers. Any other word or symbol is a remark."""
    if not offered or len(said) > 60 or re.search(r"[^\w\s,.&+#]|\d\.\d", said):
        return False
    words = re.findall(r"[^\W\d_]+", said.lower())
    nums = set(re.findall(r"\d+", said))
    if not nums:
        return " ".join(words) in PICK_ALL
    return nums <= offered and set(words) <= {"just", "only", "and"}


def picked_numbers(path):
    """AK1 (dreaming 273): True when the latest message from Andy or Louis only picks from a numbered list and the last thing
    Claude showed him before it was a message asking which of those numbers to apply. A blocked post never reached him, a
    card or an edit after the ask makes it unclear what he answered, and relayed words don't count."""
    picked, asked, sent = False, "", {}
    if not path or not os.path.exists(path):
        return picked
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if "mcp__hearthbot__" not in line and "tool_result" not in line and "<wake " not in line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            msg = obj.get("message") if isinstance(obj, dict) else None
            if not isinstance(msg, dict) or obj.get("type") not in ("user", "assistant"):
                continue
            c = msg.get("content")
            for b in c if isinstance(c, list) else [{"type": "text", "text": c}]:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use" and b.get("name") in SHOWN_TOOLS:
                    asked, sent = "", {k: "" for k in sent}  # also an ask sent in the same step
                elif b.get("type") == "tool_use" and b.get("name") == "mcp__hearthbot__post_message":
                    sent[str(b.get("id"))] = str((b.get("input") or {}).get("text") or "")
                elif b.get("type") == "tool_result" and str(b.get("tool_use_id")) in sent:
                    text = sent.pop(str(b["tool_use_id"]))
                    if not b.get("is_error") and "message_id" in json.dumps(b.get("content")):
                        asked = text
                elif obj["type"] == "user" and b.get("type") == "text" and "<wake " in str(b.get("text") or ""):
                    for m in PRINCIPAL_MSG.finditer(b["text"]):
                        human = re.match(r'<message[^>]*\bfrom="human"', m.group(0))
                        picked = bool(human) and only_picks((m.group(1) or "").strip(), offered_numbers(asked))
    return picked


def w1b(tool, inp, turn, said, thread):
    if tool != "mcp__hearthbot__post_message" or not inp.get("last_message") or not thread:
        return None
    msg = inp.get("text") or ""
    if said is not None and "?" not in said and GO_WORD.match(said) and len(said) < 200 and not WRAP.search(msg):
        return ("W1b: Andy's last message was a go (\"" + said[:60] + "\"). End this reply with the wrap-up: "
                "\"Nothing needed, resolving.\" (then resolve) or name the one open item. Don't make him ask "
                "\"good to resolve?\".")
    m = LATER_READ.search(msg)
    if m and not any(n in W1C_HANDOFF for n, _ in (turn or [])):
        return ("W1c: \"" + m.group(0) + "\" keeps this thread open to watch. Hand the later read to the coordinator "
                "(message_coordinator: what, when, which files) in this turn, say so, and resolve.")
    return None


ASK = re.compile(r"\?|\b(please|pls|can (you|we|u)|could (you|we)|would you|let'?s|go|yes|yep|yeah|ok(ay)?|do( it)?|apply"
                 r"|make|build|fix|change|set|add|remove|delete|publish|update|turn|switch|move|send|launch|pause|raise"
                 r"|cut|create|put|use|try|run|start|stop|ship|approved?|revert|roll ?back|undo|restore|enable|disable"
                 r"|need (you|it|this|that) to|want (you|it) to|go ahead|proceed|confirm(ed)?|lower|increase|decrease|edit)\b",
                 re.I)
# a plain no isn't an ask: "don't publish that", "do not change it yet", "stop, leave it as is"
REFUSED = re.compile(r"(\bstop\W+)?((?<!why )\b(don'?t|do not|never)\s+((actually|ever|even|just|please|yet)\s+)?(want|touch|publish|change|make|build|fix|set|add|remove|delete|update|turn|switch|move|send"
                     r"|launch|pause|raise|cut|create|put|use|run|start|ship|do|go|apply|enable|edit)\b|\bleave (it|this|that|them)\b|\bnot yet\b)"
                     r"((?!\b(but|just|only|instead|and|then)\b)[^.,;!?\n])*", re.I)
LIVE_WRITE = re.compile(r"^mcp__n8n(-[0-9a-f]+)?__(update_workflow|publish_workflow|restore_workflow_version)$")


def ak1(tool, inp, said, picked=False):
    live = LIVE_WRITE.match(tool) or (tool == "mcp__GoHighLevel__execute_operation"
                                      and re.search(r"workflow", _op(inp), re.I)
                                      and re.search(r"\b(create|update|publish|put|post|patch)", _op(inp), re.I))
    if not live:
        return None
    if said is None or picked or ASK.search(REFUSED.sub(" ", said.replace("\u2019", "'"))):
        return None
    return ("AK1: Andy's last message (\"" + said[:80] + "\") reads as a statement or a no, not an ask. Confirm in one line "
            "what you'd change and wait for his yes before changing a live system (read-ask-literally).")


SCALE_SET = re.compile(r"\bSCALE\b")
TEST_PASS = re.compile(r"test[- ]pass(ed)?\s*:?\s*\d{15,}", re.I)


def sc1(tool, inp, uses):
    blob = json.dumps(inp)
    if not SCALE_SET.search(blob) or not ad_write(tool, inp, uses):
        return None
    if not re.search(r"\b(create|creat\w+|load|launch|duplicate|swap|copy|add|/ads\b|adcreatives)", blob, re.I):
        return None
    if TEST_PASS.search(blob):
        return None
    return ("SC1: SCALE takes only ads that passed a test. Put new creative in a TEST set, or name the passing "
            "test record in this call as \"test pass: <ad id>\".")


DISCORD_POST = re.compile(r"discord(?:app)?\.com/api(?:/v\d+)?/channels/[^\s\"']*/messages", re.I)
CHUNKING = re.compile(r"\bchunks?\b|\bsplitInBatches\b|\bsplitOut\b|\.match\(\s*/[^/]{0,12}\{1,\s*\d{3,4}\}"
                      r"|\.slice\(\s*\w+\s*,\s*\w+\s*\+\s*(1[5-9]\d\d|2000|\w+)\s*\)|\bfor\s*\(.{0,60}(1900|2000)\b", re.I)
LONG_CONTENT = re.compile(r"\bcontent[\"']?\s*:\s*([\"'`])((?:(?!\1)[^\\]|\\.){1900,})", re.S)
HEREDOC = re.compile(r"(?m)^([^\n]*<<-?\s*[\"']?(\w+)[\"']?[^\n]*)\n(.*?\n)[ \t]*\2[ \t]*$", re.S)
DC1_TOOLS = re.compile(r"^mcp__n8n(-[0-9a-f]+)?__(create_workflow_from_code|update_workflow)$")


def run_text(cmd):
    """The command without text it only writes to a file."""
    for m in reversed(list(HEREDOC.finditer(cmd))):
        name = re.search(r"(?<![<>&\d])>>?\s*([^\s<>&|;]+)", m.group(1))
        if name and not re.search(r"(?<![./\w])(curl|python3?|node|bash|sh)\s", m.group(1)) and os.path.basename(name.group(1).strip("\"'")) not in cmd[m.end():]:
            cmd = cmd[:m.start(3)] + cmd[m.end():]
    return cmd


def long_content(text):
    return any("role" not in text[max(0, m.start() - 60):m.start()] for m in LONG_CONTENT.finditer(text))  # not a prompt


def dc1(tool, inp):
    if not (DC1_TOOLS.match(tool) or tool == "Bash"):
        return None
    blob = run_text(inp.get("command") or "") if tool == "Bash" else json.dumps(inp)
    raw = blob if tool == "Bash" else blob.replace('\\"', '"').replace("\\n", "\n")
    if not DISCORD_POST.search(raw) or (tool == "Bash" and not API_SEND.search(raw)):
        return None
    many = len(DISCORD_POST.findall(raw)) > 1 or CHUNKING.search(raw)
    if many or any(long_content(t) for t in (blob, raw, re.sub(r"\\+([\"'`])", r"\1", raw))):
        return ("DC1: one Discord message per post (Andy 13 Dec: \"Please send it as one message with a Google Doc "
                "link.\"). Put the long text in a Google Doc and post ONE short note with the link; no chunking.")
    return None


def w2(tool, inp, prior, turn):
    if tool not in TURN_END or turn is None:
        return None
    last = (posts(prior) or [""])[-1].replace("\u2019", "'")
    worked = any(not n.startswith("mcp__hearthbot__") for n, _ in turn)  # the check ran this turn
    if PROMISE.search(last) and worked and not posts(turn):
        return ("W2: your last post promised a check at a set time (\"" + PROMISE.search(last).group(0) + "\"). "
                "Post the result now in one line, even if nothing changed, then end the turn.")
    return None


def w3(tool, inp, text):
    if tool in ("Edit", "Write"):
        path = inp.get("file_path") or ""
        if any(x in path for x in W3_EXEMPT) or not W3_RULES.search(path):
            return None
        new = (inp.get("new_string") or "") + (inp.get("content") or "")
    elif tool.startswith("mcp__memory__memory_"):
        new = (inp.get("new_str") or "") + (inp.get("content") or "")
    elif tool in SLITE_WRITES:
        cells = [c.get("value") for c in inp.get("setCells") or []] + [v for r in inp.get("addRows") or [] for v in (r.get("fields") or {}).values()]
        new = "\n".join(str(t or "") for t in [inp.get("sliteml")] + [e.get("sliteml") for e in inp.get("edits") or []] + cells)
    else:
        return None
    m = BAN_WRITE.search(new)
    if not m:
        return None
    said = " ".join((a or "") + (b or "") for a, b in PRINCIPAL_MSG.findall(text))
    if BAN_SAID.search(said) or CITED_BAN.search(new):
        return None
    return ("W3: \"" + m.group(0) + "\" marks wording as banned, but no message from Andy or Louis in this session "
            "bans it (dreaming 214). Write \"not in our standard line\" instead; use \"do not say\" only when "
            "Andy says it is banned.")


# H1: Ads head follows ads_head.py
VERDICT_DIR = "/mnt/project-files/ads/ads-head/runs"
AD_ID = re.compile(r"\b\d{15,}\b")
CARD_TOOLS = {"mcp__hearthbot__request_decision", "mcp__hearthbot__post_widget"}


def ads_head_session(uses):
    return any(CLAIM.match(n) and i.get("routine_key") in ("ads-head", "ads-head-event")
               for n, i in uses)


def only_pauses(tool, inp, blob):
    """The call says it pauses, and sets no budget, bid or ACTIVE."""
    if tool == "mcp__Higgsfield__meta_ads_write":
        return higgsfield_change(inp) == "pause"
    raw = unescaped(blob)
    says = r"\bPAUSED\b" if meta_send(raw) else r"(?i)\b(paused?|turn off|switch off)\b"
    return bool(re.search(says, raw)) and not (SPEND_FIELD.search(raw) or SET_ON.search(raw))


def h1(tool, inp, uses, verdict_dir=VERDICT_DIR, today=None):
    """H1: in an Ads head run, cards and Meta writes must match today's ads_head.py verdict."""
    if not ads_head_session(uses):
        return None
    blob = json.dumps(inp)
    if tool.endswith(("__execute_workflow", "__test_workflow")) and inp.get("workflowId") == STATUS_WF:
        return None
    if (EXEC_HOOK in blob or (N8N_RUN.match(tool) and inp.get("workflowId") == EXEC_WF)) and not EXEC_PAUSE.search(blob):
        return ("H1 (SW-EXEC): the Ads head calls the swarm executor only to pause. Budgets, resumes and new ads "
                "need Andy's tap and go to the change day.")
    meta = (N8N_RUN.match(tool) or tool in GROKBOT_JOB or tool == "mcp__Higgsfield__meta_ads_write"
            or (tool == "Bash" and "graph.facebook.com" in blob) or EXEC_HOOK in blob)
    direct = tool == "mcp__Higgsfield__meta_ads_write" or ((N8N_RUN.match(tool) or tool == "Bash") and meta_send(unescaped(blob)))
    if direct and not AD_ID.search(blob):
        return "H1: the Ads head only pauses ads its verdict names. This Meta change names no ad id."
    if tool not in CARD_TOOLS and not (meta and (AD_ID.search(blob) or AD_PAUSE_ONLY.search(blob))):
        return None
    if today is None:
        from zoneinfo import ZoneInfo
        today = datetime.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    path = os.path.join(verdict_dir, today, "verdict.json")
    try:
        with open(path) as f:
            verdict = json.load(f)
    except (OSError, ValueError):
        return (f"H1: no verdict for {today}. Run ads_head.py check <inputs.json> {path} first and act only on "
                "its output.")
    card = verdict.get("card") or {}
    alarm = verdict.get("alarm_card") or {}
    if tool in CARD_TOOLS and alarm.get("question") and alarm["question"] in blob:
        return None  # AH-ALARM-LEADS: a question for Andy, allowed on any day and under any hold
    auto_ids = {str(a["id"]) for a in verdict.get("auto_pause", [])}
    read = not direct and (tool == "Bash" or META_API.search(blob)) and EXEC_HOOK not in blob
    pauses = read or only_pauses(tool, inp, blob)
    if tool not in CARD_TOOLS and auto_ids and AD_ID.search(blob):
        extra = sorted(set(AD_ID.findall(blob)) - auto_ids - set(map(str, card.get("targets", []))))
        if not extra and not (AD_EDGE.search(blob) and not AD_PAUSE_ONLY.search(blob)):
            if pauses and set(AD_ID.findall(blob)) <= auto_ids:
                return None  # AH-AUTO-700 standing rule (Andy 14 Dec): verified $700/0 pauses need no card
    if verdict.get("change_day"):
        return "H1 (AH-MONTHU): change day. Write the hand-off to watchlist.md instead of a card or a change."
    if not verdict.get("card_allowed"):
        return "H1 (AH-ONECARD): today's verdict allows no card or pause (no pause breach, or a card is pending)."
    if tool in CARD_TOOLS:
        if card.get("question", "\0") not in blob:
            return f"H1: the card must use the verdict's question exactly: {card.get('question')!r}."
        return None
    if not any(n in CARD_TOOLS and card.get("question", "\0") in json.dumps(i) for n, i in uses):
        return "H1 (R0): no card posted this run. A Meta change waits for Andy's tap on the verdict's card."
    extra = sorted(set(AD_ID.findall(blob)) - set(map(str, card.get("targets", []))))
    if extra:
        return f"H1: pause only the verdict's targets {card.get('targets')}; not in the verdict: {extra}."
    if not pauses or (AD_EDGE.search(blob) and not AD_PAUSE_ONLY.search(blob)):
        return "H1: the Ads head only pauses; budget, launch and creative changes are change-day hand-offs."
    return None


# H11: client ads head follows client_ads_head.py
CLIENT_VERDICT_DIR = "/mnt/project-files/clients/ads-head/runs"
CLIENT_META_READ = "8AS04pw3cihag9Rb"  # GET-only workflow; its account id looks like an ad id
CLIENT_AD_ID = re.compile(r"\b\d{13,}\b")  # client accounts still have 13 and 14 digit ids; AD_ID needs 15
OTHER_AD_CHANGE = re.compile(r"\b(daily_budget|lifetime_budget|budget|bid|launch|create|duplicate|activate|swap)\b"
                             r"|\bACTIVE\b", re.I)


def h11(tool, inp, uses, verdict_dir=CLIENT_VERDICT_DIR, today=None):
    """H11 (CA-ASK): in a client ads head run, cards and Meta writes must match today's client_ads_head.py asks."""
    if not any(CLAIM.match(n) and i.get("routine_key") == "client-ads-head" for n, i in uses):
        return None
    blob = json.dumps(inp)
    if tool.endswith("__execute_workflow") and inp.get("workflowId") in (STATUS_WF, CLIENT_META_READ):
        return None
    meta = (N8N_RUN.match(tool) or tool in GROKBOT_JOB or tool == "mcp__Higgsfield__meta_ads_write"
            or (tool == "Bash" and "graph.facebook.com" in blob) or EXEC_HOOK in blob)
    if tool not in CARD_TOOLS and not meta:
        return None
    if EXEC_HOOK in blob:
        return "H11 (CA-ASK): the swarm executor is for our own ads, never a client account."
    if today is None:
        from zoneinfo import ZoneInfo
        today = datetime.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    path = os.path.join(verdict_dir, today, "verdict.json")
    try:
        with open(path) as f:
            verdict = json.load(f)
        asks = verdict["asks"]
    except (OSError, ValueError, KeyError):
        return f"H11: no verdict for {today}. Run client_ads_head.py check into {path} first and act only on its output."
    if tool in CARD_TOOLS:
        if any(inp.get("question") == a["question"] for a in asks):
            return None
        return f"H11: a card must use one of today's asks word for word: {[a['question'] for a in asks]}."
    posted = {i.get("question") for n, i in uses if n in CARD_TOOLS}
    ids = {i for a in asks if a["rule"] in ("CA-STOP", "CA-COST") and a["question"] in posted for i in a["ids"]}
    waiting = {i for c in verdict.get("clients", {}).values() for k in c["known"]
               if k["status"] == "asked" and k["rule"] in ("CA-STOP", "CA-COST") for i in k["ids"]}
    for old in glob.glob(os.path.join(verdict_dir, "*", "verdict.json")) if waiting else ():  # an earlier day's card still waits
        try:
            with open(old) as f:
                ids |= {i for a in json.load(f)["asks"] if a["question"] in posted for i in a["ids"]} & waiting
        except (OSError, ValueError, KeyError):
            continue
    named = set(CLIENT_AD_ID.findall(blob))
    if not named or not named <= ids:
        return ("H11 (CA-ASK): on a client account only ads in today's asks can be turned off, after Andy's tap on their card. "
                f"Not covered: {sorted(named - ids) or 'no ad id named'}.")
    if OTHER_AD_CHANGE.search(blob) or not AD_PAUSE_ONLY.search(blob) and "PAUSED" not in blob:
        return "H11 (CA-ASK): the client ads head only turns ads off. Budgets, launches and edits go to the thread that owns them."
    return None


# H1c: change-day task follows the Ads verdict's truth gate (audit 14 Dec)
def change_day_session(uses):
    return any(CLAIM.match(n) and i.get("routine_key") == "ad-change-day" for n, i in uses)


def h1c(tool, inp, uses, verdict_dir=VERDICT_DIR, today=None):
    """H1c (AH-TRUTH on change days): no Meta write on an id today's Ads verdict holds, and a card that names a held id
    must show the tracker vs Callix conflict, not a move."""
    if not change_day_session(uses):
        return None
    blob = json.dumps(inp, ensure_ascii=False)
    meta = (N8N_RUN.match(tool) or tool in GROKBOT_JOB or tool == "mcp__Higgsfield__meta_ads_write"
            or (tool == "Bash" and "graph.facebook.com" in blob) or EXEC_HOOK in blob)
    ids = set(AD_ID.findall(blob))
    if not ids or not (meta or tool in CARD_TOOLS):
        return None
    if today is None:
        from zoneinfo import ZoneInfo
        today = datetime.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    path = os.path.join(verdict_dir, today, "verdict.json")
    try:
        with open(path) as f:
            verdict = json.load(f)
        if "held" not in verdict or "truth_gate" not in verdict:
            raise ValueError("verdict predates AH-TRUTH")
        held = {str(h.get("id")) for h in verdict.get("held") or [] if h.get("id")}
        if held:  # an ad whose ad set is held is held too (review 14 Dec)
            with open(os.path.join(verdict_dir, today, "inputs.json")) as f:
                held |= {str(a.get("id")) for a in json.load(f).get("ads") or [] if str(a.get("set_id")) in held}
    except (OSError, ValueError, AttributeError, TypeError):
        return (f"H1c: no Ads verdict with readable inputs.json for {today} at {path}. Run data_head.py fetch ads + inputs + ads_head.py check "
                "first; moves on ids it holds wait for the Data head.")
    if meta and (verdict.get("truth_gate") or {}).get("blocked"):
        return ("H1c (AH-TRUTH): today's Ads verdict has the truth gate blocked ("
                + "; ".join((verdict["truth_gate"].get("reasons") or [])[:3]) + "). No Meta change on any id today.")
    hit = sorted(ids & held)
    if not hit:
        return None
    if meta:
        return (f"H1c (AH-TRUTH): {hit} are held by today's Ads verdict (tracker and Callix disagree). No Meta change "
                "on them; the conflict goes on Andy's card and the Data head reconciles first.")
    if "Callix" not in blob:
        return (f"H1c (AH-TRUTH): the card names held ids {hit}. Show each as 'tracker X vs Callix Y bookings, not "
                "judged until reconciled', not as a move.")
    return None


# H2: swarm head duties
HEAD_DIRS = {"ads-head": VERDICT_DIR, "show-head": "/mnt/project-files/swarm/show-head/runs",
             "close-head": "/mnt/project-files/swarm/close-head/runs", "data-head": "/mnt/project-files/swarm/data-head/runs"}
# CH-SEND: tools that message a lead, client or closer; never callable in a Close head run (drafts only).
SEND_TOOLS = re.compile(r"^mcp__(Project_Blue__(send_message|send_group_message|enroll_contact_in_flow|start_facetime_call)"
                        r"|Gmail__(send_message|reply|forward)|Slack__slack_(send_message|schedule_message)"
                        r"|Whop__(create_message|send_notification)|Tony_Kajabi__send_dm)$")
GHL_READ = re.compile(r"^(\w+\.)?(get|list|search|lookup|export|download|estimate|validate)", re.I)  # operation ids
REA_CMD = re.compile(r"setup_rea\.sh|\brea-video\b|\bvideomd\b|\bcapsule-cinema\b|\brea-agents\b")
MOVE_LINE = re.compile(r"projection:(?=.*\bshort\b)(?=.*\blong\b).*\d.*\bbecause\b.{8,}|\b(data fix|fix data):\s*\S.{8,}"
                       r"|\bhold\s+\S+.{0,40}\(truth gate\)|\bno move because\b\s*\S.{11,}", re.I | re.S)  # = swarm.MOVE_LINE
RESEARCH_LINE = re.compile(r"\bresearch:\s*\S.{14,}", re.I | re.S)
RESEARCH_HOURS = 12  # a head session's research counts for this long
NOT_CLAIMED = re.compile(r'"claimed"\s*:\s*false')
RESEARCH_TOOLS = re.compile(r"^(WebSearch|WebFetch|mcp__(Virlo_AI__(raw_transcript|analyze_video|raw_creator_videos"
                            r"|find_videos|raw_search)|(n8n|BG_bridge)__(research|scout_hooks)))$")


def head_of(uses):
    return claim_of(uses, HEAD_DIRS)[0]


def lost_claim(uses, key, text):
    """True when the other project owns this run: this session's own claims decide, not the same words read elsewhere."""
    answers = [i["claimed"] for n, i in uses if CLAIM.match(n) and i.get("routine_key") == key and "claimed" in i]
    return not any(answers) if answers else bool(NOT_CLAIMED.search(text or ""))


def claim_of(uses, keys):
    """(routine_key, run_key) of this session's claim, if it claimed one of keys."""
    for n, i in uses:
        if CLAIM.match(n) and i.get("routine_key") in keys:
            return i["routine_key"], str(i.get("run_key") or "")
    return None, ""


def load_verdict(head, today, dirs=None):
    path = os.path.join((dirs or HEAD_DIRS)[head], today, "verdict.json")
    try:
        with open(path) as f:
            v = json.load(f)
        return (v if isinstance(v, dict) else None), path  # a list-shaped verdict is no verdict (never fail open)
    except (OSError, ValueError):
        return None, path


def _swarm():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "house-rules", "scripts"))
    import swarm
    return swarm


OPENS_PAGE = re.compile(r"^(WebFetch|Agent|Task)$|chrome__|browser|Virlo_AI__(raw_|analyze_|lookup_)|Jeremy_AI|n8n__research$", re.I)


def seen_source(k, uses, text):
    """A page noted with --via was opened: a tool that opens pages got its link or id. A link in a search result was only listed."""
    parts = [p for p in re.split(r"[/?&=]", k.split("/", 1)[-1]) if len(p) > 4] or [k]
    seen = "\n".join(json.dumps(i) for n, i in uses if OPENS_PAGE.search(n))
    return max(parts, key=len) in seen


def research_problem(head, kind, line, now=None, uses=(), text=""):
    """SW-RESEARCH: None when this machine's newest `research.py done` for the head covers this run, else what to do."""
    how = (f"do this run's research (SW-RESEARCH): research.py start {head} {kind} \"<question?>\" --first \"<move you'd make now>\", "
           f"then search/read/note, then research.py done {head} \"<what it changed>\" --changed yes|no "
           "(.claude/skills/research/scripts)")
    now = now or datetime.datetime.now(datetime.timezone.utc)
    where = os.path.join(os.path.dirname(os.environ["RESEARCH_PASSES"]) if os.environ.get("RESEARCH_PASSES")
                         else os.path.join(os.path.expanduser("~"), ".claude"), "research-runs.jsonl")  # = research.run_passes()
    last = None
    try:
        with open(where, encoding="utf-8") as f:
            for x in f:
                r = json.loads(x) if x.strip() else {}
                if r.get("head") == head and r.get("run") == kind:
                    last = r
        if not last or now - datetime.datetime.fromisoformat(last["at"]) > datetime.timedelta(hours=RESEARCH_HOURS):
            return how
    except (OSError, ValueError, KeyError, TypeError):
        return how
    fake = [k for k in last.get("via") or [] if not seen_source(k, uses, text)]
    if fake:
        return (f"these noted pages were only listed or never opened in this run: {fake[:5]}. Open each by its link (research.py read, WebFetch, browser), or note others, and run research.py done again "
                "(SW-RESEARCH)")
    want = f"changed: {'yes' if last.get('changed') else 'no'}", f"build {last.get('build')}"
    if RESEARCH_LINE.search(line) and not all(w in line for w in want):
        return f"copy the whole research line that research.py done printed, with '{want[0]} \u00b7 {want[1]}' (SW-BUILD)"
    if not RESEARCH_LINE.search(line):
        return "put 'research: <question> -> <what it changed>' in the Slite line (SW-RESEARCH)"
    if last.get("down") and re.search(r"\bprojection:", line, re.I):
        return "research was down or fell short, so this run makes no new move: append a line with 'no move because research is down'"
    return None


def builder_down(head):
    """DH-DOWN: the n8n builder can't be reached now, so a run may end without a verdict (same check as H4)."""
    _swarm()
    import data_head
    try:
        data_head.fetch(STAMP_HEADS[head][0])
        return False
    except Exception:
        return True


def card_text(tool_input, run_card):
    """Notes of a run card created or corrected in this call, tags turned into lines."""
    out = []
    for t in tool_input.get("tasks") or [tool_input]:
        if isinstance(t, dict):
            notes = re.sub(r"<[^>]+>", "\n", re.sub(r"<li>", "\n- ", str(t.get("html_notes") or t.get("notes") or "")))
            if run_card in json.dumps(t) or re.search(r"\bnext moves?\b|\bno move because\b", notes, re.I):
                out.append(notes)
    return "\n".join(out)


def h2(tool, inp, uses, dirs=None, today=None, text=""):
    """H2: a swarm head run can't finish without its duties; Show head cards follow its verdict."""
    head, run_key = claim_of(uses, HEAD_DIRS)
    if not head or lost_claim(uses, head, text):
        return None
    if today is None and re.fullmatch(r"\d{4}-\d{2}-\d{2}", run_key):
        today = run_key
    if head == "close-head" and (SEND_TOOLS.match(tool) or (tool == "mcp__GoHighLevel__execute_operation" and not GHL_READ.match(str(inp.get("operationId") or ""))
                                                          and re.search(r"message|email|sms", json.dumps(inp), re.I))):
        return ("H2 (CH-SEND): the Close head never messages leads, clients or closers. Write the draft into the run "
                "card's MORNING ASK; Andy or Louis sends it.")
    is_card = tool in CARD_TOOLS and head in ("show-head", "close-head")
    if not is_card and not (tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True):
        return None
    if today is None:
        from zoneinfo import ZoneInfo
        today = datetime.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    v, path = load_verdict(head, today, dirs)
    if v is None and not is_card and dirs is None and builder_down(head):
        return None  # DH-DOWN: no record all run, so no verdict; the run card says so
    if v is None:
        return f"H2: no verdict for {today} at {path}. Run the head's script (check) first and act on its output."
    if is_card:
        if not v.get("card_allowed") or (v.get("card_question") or "\0") not in json.dumps(inp):
            return f"H2: today's {head} verdict allows no card, or the card must use {v.get('card_question')!r}."
        return None
    blobs = [(n, json.dumps(i)) for n, i in uses]
    missing = []
    run_cards = [i for n, i in uses if n in ("mcp__Asana__create_tasks", "mcp__Asana__create_project")
                 and v.get("run_card", "\0") in json.dumps(i)]
    if not run_cards:
        missing.append(f"post the run card {v.get('run_card')!r} in Swarm HQ")
    else:  # SW-ACT-ONE: the newest text of the card counts, so a wrong one can be corrected
        name = v.get("run_card", "\0")
        texts = [card_text(i, name) for i in run_cards]
        def own(t):  # an update counts when it is to the run card: the create result shows its id beside its name
            i = str(t.get("task") or t.get("task_id") or t.get("gid") or "")
            return name in json.dumps(t, ensure_ascii=False) or not text or any(i and i in x and name in x for x in text.splitlines())
        texts += [t for t in (card_text({"tasks": [x for x in i.get("tasks") or [i] if isinstance(x, dict) and own(x)] or [{}]}, name)
                              for n, i in uses if n == "mcp__Asana__update_tasks") if t.strip()]
        problem = _swarm().moves_problem(texts[-1], v)
        if problem:
            missing.append("on the run card, " + problem + f" (when you update the card, send its name too: '{name}')")
        if head == "close-head" and not re.search(r"Unpaid leads:\s*\d+ tracked", texts[-1]):
            missing.append("on the run card, the 'Unpaid leads: N tracked, ...' line that `close_head.py track` prints (CH-TRACK)")
    # the card's NAME, not its notes: a run card saying "DRAFTS: no new ones" is not a draft (dreaming 260, 22 Dec)
    drafts = [t for n, i in uses if n == "mcp__Asana__create_tasks" for t in (i.get("tasks") or [i])
              if isinstance(t, dict) and re.search(r"\bDRAFT\b", str(t.get("name") or ""))]
    if drafts and not any(n.endswith("__execute_workflow") and i.get("workflowId") == STATUS_WF
                          and ((i.get("inputs") or {}).get("webhookData") or {}).get("body", {}).get("kind") == "draft"
                          and _swarm().draft_post_ok(((i.get("inputs") or {}).get("webhookData") or {})
                                                     .get("body", {}).get("text", ""))
                          for n, i in uses):
        missing.append("post each DRAFT card to #marketing-team: status route kind 'draft' with the doc link (Google Doc or "
                       "Claude artifact) and the HQ card link, no pings or lead details (SW-ACT-DRAFT)")
    commented = {i.get("task_id") for n, i in uses if n == "mcp__Asana__add_comment"}
    unanswered = [g for g in v.get("must_answer", []) if g not in commented]
    if unanswered:
        missing.append(f"comment an answer on HQ cards {unanswered}")
    if v.get("research_required"):
        if not any(re.match(r"mcp__Jeremy_AI(-[0-9a-f]+)?__send_message", n) for n, _ in uses) or \
                not any(RESEARCH_TOOLS.match(n) or (n == "Bash" and (REA_CMD.search(b) or re.search(r"research\.py\W+(read|reviews)\b", b))) for n, b in blobs):
            missing.append("research (stuck: " + "; ".join(v["research_required"]) + "): ask Jeremy AI and study an outside "
                           "source on our business type (Hormozi, Ravi Abuvala, Jeremy Haynes, Cole Gordon or similar)")
    read = {i.get("noteId") for n, i in uses if n == "mcp__Slite__get-note"}
    pages = v.get("memory_pages", [])
    if any(p not in read for p in pages):
        missing.append(f"read the Slite memory pages {pages}")
    lines = [i.get("sliteml") or "" for n, i in uses if n == "mcp__Slite__append-blocks" and i.get("noteId") == pages[0]] \
        if pages else []
    if pages and not lines:
        missing.append(f"append this run's line to Slite {pages[0]}")
    elif pages and not any(MOVE_LINE.search(t) for t in lines):
        missing.append("give every move a projection with reasoning in the Slite line (SW-PROJECT: 'projection: <metric> short "
                       "<7-day number> long <30-day number> because <why>', 'data fix: <what>' or 'no move because <why>')")
    elif pages and _swarm().line_problem(lines[-1]):
        missing.append("in the Slite line, " + _swarm().line_problem(lines[-1]))
    elif pages:
        vol = _swarm().volume_problem(lines[-1])  # the newest line counts, so a wrong one can be corrected
        if vol:
            missing.append("in the Slite line, " + vol)
    problem = research_problem(head, "daily", lines[-1] if lines else "", uses=uses, text=text)
    if problem:
        missing.append(problem)
    if v.get("postmortem_required"):  # SH-PM (Andy 15 Dec: showed vs no-show, why, by ad set, every day)
        problem = postmortem_problems(v.get("postmortem_path", ""), v.get("postmortem_day"))
        if problem:
            missing.append("write yesterday's showed/no-show post-mortem (SH-PM, `show_head.py postmortem`) at "
                           + str(v.get("postmortem_path")) + ": " + problem)
    if v.get("onboarding_required"):
        problem = doc_problems("onboarding", v.get("onboarding_path", ""))
        if problem:
            missing.append("do the new-exec onboarding audit (SW-ONBOARD) in " + v.get("onboarding_path", "?")
                           + ": " + problem)
    if missing:
        return "H2: before this head run finishes: " + "; ".join(missing) + "."
    return None


# H4: stamped inputs (truth layer)
STAMP_HEADS = {"ads-head": ("ads", "ads_head"), "show-head": ("show", "show_head"), "data-head": ("data", "data_head"),
               "close-head": ("close", "close_head")}
VOLATILE_KEYS = ("onboarding_required", "onboarding_path")
HANDOFF = re.compile(r"\[(\w+)\u2192(\w+)\] ([^:\"\]\[]+):")  # "[Ads→Data] key: ask" in a create_tasks call
HANDOFF_TAG = re.compile(r"\[\s*\w+\s*(?:\u2192|->)\s*\w+\s*\]")  # any "[X→Y]" / "[X->Y]", spaced or not (review 14 Dec)
HQ_TOOLS = ("mcp__Asana__create_tasks", "mcp__Asana__update_tasks", "mcp__Asana__create_task_from_template")


def tagged_names(inp):
    """(names, loose): every "name" string carrying a hand-off tag, and whether a tag appears outside any name."""
    names, loose = [], False

    def walk(x, k=None):
        nonlocal loose
        if isinstance(x, dict):
            for kk, vv in x.items():
                walk(vv, kk)
        elif isinstance(x, list):
            for vv in x:
                walk(vv, k)
        elif isinstance(x, str) and HANDOFF_TAG.search(x):
            if k == "name":
                names.append(x.strip())
            else:
                loose = True
    walk(inp)
    return names, loose
TRUTH_HEADS = ("ads", "show", "close")  # truth_gate.HEAD_CHECKS (Data head is the one fixing, so never blocked)  # depend on files the run writes after deciding


def h4(tool, inp, uses, dirs=None, today=None, text="", fetcher=None):
    """H4: a head's card, Meta write or wrap-up needs its verdict built from the builder's stamped record."""
    key, run_key = claim_of(uses, STAMP_HEADS)
    if not key or lost_claim(uses, key, text):
        return None
    blob = json.dumps(inp)
    if tool.endswith(("__execute_workflow", "__test_workflow")) and inp.get("workflowId") == STATUS_WF:
        return None
    meta = key == "ads-head" and (N8N_RUN.match(tool) or tool in GROKBOT_JOB or tool == "mcp__Higgsfield__meta_ads_write"
                                  or (tool == "Bash" and "graph.facebook.com" in blob) or EXEC_HOOK in blob)
    resolve = tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True
    hq = tool in HQ_TOOLS and bool(HANDOFF_TAG.search(json.dumps(inp, ensure_ascii=False)))
    if not (meta or resolve or hq or tool in CARD_TOOLS):
        return None
    if today is None and re.fullmatch(r"\d{4}-\d{2}-\d{2}", run_key):
        today = run_key
    if today is None:
        from zoneinfo import ZoneInfo
        today = datetime.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    v, path = load_verdict(key, today, dirs)
    if v is None:
        if os.path.exists(path):
            return f"H4: {path} is not a verdict object; re-run the head's check on inputs.json."
        return None  # H1/H2 already require the verdict
    run_dir = os.path.dirname(path)
    head, module = STAMP_HEADS[key]
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "house-rules",
                                    "scripts"))
    import importlib
    import data_head
    def down_now():
        try:
            (fetcher or data_head.fetch)(head)
            return False
        except Exception:
            return True
    try:
        with open(os.path.join(run_dir, "record.json")) as f:
            rec = json.load(f)
        with open(os.path.join(run_dir, "inputs.json")) as f:
            inputs = json.load(f)
        if not isinstance(rec, dict) or not isinstance(inputs, dict):
            raise ValueError("record.json and inputs.json must be JSON objects")
    except (OSError, ValueError):
        if resolve and down_now():
            return None  # DH-DOWN: builder unreachable all run; the run card must say so; no card or Meta write
        return (f"H4 (DH-INPUTS): no record.json + inputs.json in {run_dir}. Run data_head.py fetch {head} {run_dir}, "
                f"data_head.py inputs {run_dir} [context.json], then the head's check on {run_dir}/inputs.json.")
    try:
        probs = data_head.verify_record(rec, head) or data_head.check_inputs(inputs, rec)
        rec_date = json.loads(rec.get("numbers_json") or "{}").get("date")
        if not probs and rec_date != today:
            probs.append(f"DH-DATE: the record is for {rec_date}, not today {today}; fetch a fresh record")
        if not probs and v.get("inputs_stamp") != rec.get("stamp"):
            probs.append("verdict.inputs_stamp is not the record's stamp; re-run the head's check on inputs.json")
        if not probs:
            again = importlib.import_module(module).decide(inputs)
            diff = sorted(k for k in again if k not in VOLATILE_KEYS
                          and json.dumps(again[k], sort_keys=True) != json.dumps(v.get(k), sort_keys=True))
            if diff:
                probs.append(f"the verdict's {diff} differ from {module}.py re-run on inputs.json")
    except Exception as e:  # never fail open: a crash in the head script blocks with the reason
        probs = [f"{module}.py re-run failed on inputs.json ({type(e).__name__}: {str(e)[:120]})"]
    if probs:
        if resolve and rec.get("stamp") and down_now() and not any("differ" in p or "re-run failed" in p for p in probs):
            return None  # DH-DOWN: can't refresh; resolve only
        return "H4: inputs don't match the builder's stamp: " + "; ".join(probs) + "."
    alarm = (v.get("alarm_card") or {}).get("question")
    card = tool in CARD_TOOLS and not (alarm and alarm in blob)  # AH-ALARM-LEADS: allowed under any hold, as in H1
    if card and v.get("card_allowed") is False:
        return f"H4: {key}'s verdict says card_allowed false; no card this run."
    if hq:  # TG-HANDOFF: a head's [X→Y] HQ card must be one its verdict asked for (no hand-off on unverified numbers)
        want = {str(c.get("name")).strip() for c in v.get("hq_cards") or [] if isinstance(c, dict)}
        names, loose = tagged_names(inp)
        if loose and not names:
            return ("H4 (TG-HANDOFF): a [X→Y] hand-off tag outside a card name; post the verdict's hq_cards by their "
                    "exact name.")
        extra = sorted(set(names) - want)
        if extra:
            return (f"H4 (TG-HANDOFF): HQ hand-off card(s) {[n[:80] for n in extra]} are not, word for word, in "
                    f"{key}'s verdict hq_cards; post only the verdict's cards by their exact name.")
    if (meta or card) and head in TRUTH_HEADS:  # AH-TRUTH, checked from inputs.json, not the verdict
        import truth_gate
        tg = truth_gate.gate(inputs, truth_gate.HEAD_CHECKS[head])
        if tg["blocked"]:
            return ("H4 (AH-TRUTH): sources disagree, so no card or Meta write: " + "; ".join(tg["reasons"])
                    + ". Hand the gap to the Data head (the verdict's [→Data] card) and fix the data first.")
    live, reachable = data_head.live_problems(v, head, fetcher)
    if live and not (resolve and not reachable):
        return "H4: " + "; ".join(live) + ". Fetch a fresh record and re-run the check." + (
            "" if reachable else " (No card or Meta write until the builder answers.)")
    return None


HANDOFF_FREE = re.compile(r"^\[\s*\w+\s*(?:\u2192|->)\s*(Andy|Louis|Data)\s*\]", re.I)


def h4_new_cards(tool, inp, uses, text="", **kw):
    """H4 on newly created HQ cards (dreaming 269, live 23 Dec 2026). Only cards that hand work to another deciding head
    (Ads, Show, Close) must come from the verdict. The head prompts tell a run to write "[Head\u2192Andy] DRAFT" cards and to
    tell the Data head about a wrong or missing number, and run-card notes quote tags: those pass."""
    if tool not in HQ_TOOLS:
        return None
    names = [n for n in tagged_names(inp)[0] if not HANDOFF_FREE.match(n)]
    return h4(tool, {"tasks": [{"name": n} for n in names]}, uses, text=text, **kw) if names else None


def postmortem_problems(path, want_day=None):
    """SH-PM: the Show head's daily post-mortem file exists and passes show_head.pm_problems."""
    try:
        with open(path) as f:
            pm = json.load(f)
    except OSError:
        return "file not written"
    except ValueError:
        return "not valid JSON"
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "house-rules",
                                    "scripts"))
    import show_head
    return "; ".join(show_head.pm_problems(pm, want_day)[:5])


def doc_problems(kind, path, want_mood=None):
    try:
        with open(path) as f:
            text = f.read()
    except OSError:
        return "file not written"
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "house-rules",
                                    "scripts"))
    import swarm
    return "; ".join(swarm.lint(kind, text, want_mood))


# H3: monthly CEO letter (SW-LETTER)
LETTER_DIR = "/mnt/project-files/swarm/letters"


def h3(tool, inp, uses, letter_dir=LETTER_DIR, month=None, text=""):
    """H3: the CEO letter run can't finish until last month's letter passes swarm.py lint with the numbers' mood."""
    key, run_key = claim_of(uses, {"ceo-letter"})
    if not key or lost_claim(uses, key, text):
        return None
    if month is None and re.fullmatch(r"\d{4}-\d{2}", run_key):
        month = run_key
    if not (tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True):
        return None
    if month is None:
        from zoneinfo import ZoneInfo
        first = datetime.datetime.now(ZoneInfo("America/New_York")).date().replace(day=1)
        month = (first - datetime.timedelta(days=1)).strftime("%Y-%m")
    facts_path = os.path.join(letter_dir, month + ".facts.json")
    try:
        with open(facts_path) as f:
            facts = json.load(f)
    except (OSError, ValueError):
        return f"H3: write {facts_path} first: {{cash_roas, kpis_hit, kpis_total}} from the tracker."
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "house-rules",
                                    "scripts"))
    import swarm
    want = swarm.mood(facts.get("cash_roas"), int(facts.get("kpis_hit", 0)), int(facts.get("kpis_total", 0)))
    problem = doc_problems("letter", os.path.join(letter_dir, month + ".md"), want)
    if problem:
        return f"H3: the {month} CEO letter isn't done: {problem}."
    return None


# H7: Mon/Wed/Fri head performance review (head_review.py HR-CARD) + HR-LOG refusal log
HR_KEY = "head-review"
HR_DIR = "/mnt/project-files/swarm/hr/reviews"
REFUSALS = "/mnt/project-files/swarm/hook-refusals.jsonl"


def h7(tool, inp, uses, review_dir=HR_DIR, today=None, text=""):
    """H7: the head review run can't finish until its scores file exists and its scorecard passes head_review lint."""
    key, run_key = claim_of(uses, {HR_KEY})
    if not key or lost_claim(uses, key, text):
        return None
    if not (tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True):
        return None
    if run_key.endswith("-dry"):  # dry runs write to swarm/hr/dry/ (no post, card or change)
        review_dir = os.path.join(os.path.dirname(review_dir), "dry")
        run_key = run_key[:-4]
    if today is None:
        today = run_key if re.fullmatch(r"\d{4}-\d{2}-\d{2}", run_key) else _et_today()
    scores_path = os.path.join(review_dir, today + ".scores.json")
    try:
        with open(scores_path) as f:
            scores = json.load(f)
    except (OSError, ValueError):
        return f"H7: run head_review.py grade first; {scores_path} is missing."
    try:
        with open(os.path.join(review_dir, today + ".md")) as f:
            card = f.read()
    except OSError:
        return f"H7: write the scorecard {os.path.join(review_dir, today + '.md')} first."
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "house-rules", "scripts"))
    import head_review
    probs = head_review.lint(card, scores)
    return ("H7: the head review scorecard isn't done: " + "; ".join(probs) + ".") if probs else None


def _et_today():
    from zoneinfo import ZoneInfo
    return datetime.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def log_refusal(uses, tool, reason, path=REFUSALS):
    """HR-LOG: one jsonl row per hook refusal inside a head run (head_review.py grades reliability on it)."""
    head, _ = claim_of(uses, set(HEAD_DIRS) | set(EVENT_HEADS) | {"creative-queue"})
    if not head:
        return False
    head = EVENT_HEADS.get(head, head)
    head = "creative" if head == "creative-queue" else head
    rule = (re.match(r"^\s*([A-Z][A-Z0-9a-z-]{0,10})", reason or "") or [None, "?"])[1]
    try:
        with open(path, "a") as f:
            f.write(json.dumps({"date": _et_today(), "head": head, "rule": rule, "tool": tool}) + "\n")
        return True
    except OSError:
        return False


# H5 / H6: swarm sentinel dispatcher and head event runs (house-rules/scripts/sentinel.py SW-DISPATCH, SW-EVENTRUN)
EXEC_HOOK = "swarm-meta-exec"
EXEC_WF = "23Jw80ESPSQMr2mn"  # the n8n workflow behind that address
EXEC_PAUSE = re.compile(r"action\W{1,8}pause\b")
HTTP_CALL = re.compile(r"\b(curl|urlopen|requests)\b")
DISPATCH_KEY = "sentinel-dispatch"
DISPATCH_TABLE = "6GPk1KYojJStCTsx"  # swarm_dispatch
EVENT_HEADS = {"ads-head-event": "ads-head", "show-head-event": "show-head", "close-head-event": "close-head",
               "data-head-event": "data-head"}
HEAD_EVENT_TRIGGERS = {"trig_015ikMHBhRhJNX94zdYZ4xz7", "trig_017z8RoWPp8kFqmWsE4A39fj", "trig_01CXiEiiahdfUReaRy1NJjQh",
                       "trig_01SJLfGC1ktDuhRFFoSmseNi",  # bg-marketing
                       "trig_018MvcWG5WPLD29X5mrpHckv", "trig_017M8Q6SCFzBmkkqKkYa3DHc", "trig_01Gs5GQuKxFUjT7CxSmfSgCg",
                       "trig_01XTx8veuyYSQ4Y3uFRSmTFd"}  # bg-clone; = every sentinel.PROJECT_HEAD_TRIGGERS value
COORDINATOR_TRIGGERS = {"trig_01QpmmZp14q8e8k5UNfN16QM"}  # = sentinel.COORDINATOR_TRIGGERS
SHARED_MEMORY = "hcWGSitznQNPoD"
HEAD_MEMORY = {"ads-head": "2v3nJ6s1wr1y_U", "show-head": "2jcdqkQ8I8U4qm", "close-head": "ccZE_1IDPt1Z5B",
               "data-head": "aHOxPXiQVd4-xw"}


def h5(tool, inp, uses):
    """H5: the dispatcher (and any head event run) wakes only head event tasks, after sentinel.py dispatch ran."""
    if tool != "mcp__claude-code-remote__fire_trigger":
        return None
    dispatch = claim_of(uses, {DISPATCH_KEY})[0]
    event = claim_of(uses, EVENT_HEADS)[0]
    if not dispatch and not event:
        return None
    tid = inp.get("trigger_id")
    if tid in COORDINATOR_TRIGGERS:
        return "H5 (SW-DISPATCH): the sentinel never wakes the coordinator. Events go to the owning head's event task."
    if event:
        return "H5: a head event run doesn't wake other tasks. Put an [X\u2192Y] card on Swarm HQ instead (sentinel.py hq-event)."
    if tid not in HEAD_EVENT_TRIGGERS:
        return f"H5 (SW-DISPATCH): {tid} is not a head event task {sorted(HEAD_EVENT_TRIGGERS)}."
    if not any(n == "Bash" and "sentinel.py dispatch" in (i.get("command") or "") for n, i in uses):
        return "H5 (SW-DISPATCH/SW-COST): run sentinel.py dispatch first and fire only the wakes it returns."
    if (inp.get("text") or "").strip():
        return "H5: fire head event tasks with no text (new-thread tasks refuse it); the head reads its 'woke' rows."
    if not any(n.endswith("add_data_table_rows") and i.get("dataTableId") == DISPATCH_TABLE for n, i in uses):
        return f"H5: write the dispatch records to swarm_dispatch ({DISPATCH_TABLE}) before firing; the head reads them."
    return None


def h6(tool, inp, uses, text=""):
    """H6 (SW-EVENTRUN): a head event run reads its Slite memory first and leaves a projection line before it ends."""
    key, _ = claim_of(uses, EVENT_HEADS)
    if not key or lost_claim(uses, key, text):
        return None
    head = EVENT_HEADS[key]
    blob = json.dumps(inp)
    if head != "ads-head" and EXEC_HOOK in blob:
        return "H6: only the Ads head calls the Meta executor. Put the ask on a card for Andy."
    if head == "close-head" and (SEND_TOOLS.match(tool) or (tool == "mcp__GoHighLevel__execute_operation" and not GHL_READ.match(str(inp.get("operationId") or ""))
                                                          and re.search(r"message|email|sms", blob, re.I))):
        return "H6 (CH-SEND): the Close head never messages leads, clients or closers. Draft it on a card for Andy."
    if not (tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True):
        return None
    if any(n.endswith("add_data_table_rows") and re.search(r'"outcome": "stopped_kill_switch"', json.dumps(i)) for n, i in uses):
        return None  # the swarm is switched off: log it and stop
    own = HEAD_MEMORY[head]
    read = {i.get("noteId") for n, i in uses if n == "mcp__Slite__get-note"}
    missing = [p for p in (SHARED_MEMORY, own) if p not in read]
    if missing:
        return f"H6: read the Slite memory pages {missing} before acting on the event (memory carries over through Slite)."
    lines = [i.get("sliteml") or "" for n, i in uses if n == "mcp__Slite__append-blocks" and i.get("noteId") == own]
    if not any(MOVE_LINE.search(t) for t in lines):
        return (f"H6: append this event run's line to Slite {own} with 'projection: <metric> short <7-day number> long "
                "<30-day number> because <why>', 'data fix: <what>' or 'no move because <why>' (SW-PROJECT, SW-ACT-ONE).")
    if "e2e_test" in lines[-1] or "e2e test of the event wake" in lines[-1]:
        return None  # a build check of the wake path makes no move and needs no research
    cards = [t for t in (card_text(i, " run 20") for n, i in uses if n in ("mcp__Asana__create_tasks", "mcp__Asana__update_tasks")
                         and re.search(r"\[\w+ run 20", json.dumps(i))) if re.search(r"\bnext moves?\b", t, re.I)]
    if cards and _swarm().moves_problem(cards[-1]):
        return "H6: on the rerun card, " + _swarm().moves_problem(cards[-1])
    problem = _swarm().line_problem(lines[-1]) or research_problem(head, "rerun", lines[-1], uses=uses, text=text)
    if problem:
        return "H6: " + problem
    vol = _swarm().volume_problem(lines[-1])
    if vol:
        return "H6: in the Slite line, " + vol
    return None


EVENTS_TABLE = "kopo81BC6NG7pG17"  # swarm_events


def h8(tool, inp, uses, text=""):
    """H8 (SW-RERUN): a head run asks the code whether to run again, and queues that run, before it ends."""
    if not (tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True):
        return None
    key, _ = claim_of(uses, set(HEAD_DIRS) | set(EVENT_HEADS))
    if not key or lost_claim(uses, key, text):
        return None
    head = EVENT_HEADS.get(key, key)
    ran = [i.get("command") or "" for n, i in uses if n == "Bash" and "sentinel.py rerun-check" in (i.get("command") or "")]
    if not any(head in c for c in ran):
        return (f"H8 (SW-RERUN): run `python3 <repo>/.claude/skills/house-rules/scripts/sentinel.py rerun-check {head} "
                "<this run's verdict.json>` (add --prev \"<blocked>\" if a rerun event woke you). If it prints a row, add it to "
                f"swarm_events ({EVENTS_TABLE}) with add_data_table_rows, then resolve.")
    if '"signal": "rerun"' in (text or "") and not any(n.endswith("add_data_table_rows") and i.get("dataTableId") == EVENTS_TABLE
                                                     and "rerun" in json.dumps(i) for n, i in uses):
        return f"H8 (SW-RERUN): rerun-check printed a row; add it to swarm_events ({EVENTS_TABLE}) before resolving."
    return None


STUCK_HEADS = {"ads-head": "ads-head", "show-head": "show-head", "close-head": "close-head",
               "ads-head-event": "ads-head", "show-head-event": "show-head", "close-head-event": "close-head"}


# These reach the hook for H10 alone (settings.json matcher, 23 Dec 2026), except the HQ_TOOLS, which also run H4's
# hand-off check since 23 Dec 2026 (dreaming 269, Andy "do all").
H10_ONLY = re.compile(r"^mcp__Asana__(create_tasks|create_project|update_tasks|create_task_from_template)$|^mcp__n8n(-[0-9a-f]+)?__add_data_table_rows$")


def _datafix():
    _swarm()
    import datafix
    return datafix


def newest_verdict(head, today, dirs=None):
    """(verdict, path) last written today: a rerun may use its own runs/<date>... folder."""
    paths = glob.glob(os.path.join((dirs or HEAD_DIRS)[head], today + "*", "verdict.json"))
    for path in sorted(paths, key=os.path.getmtime, reverse=True):
        try:
            with open(path) as f:
                v = json.load(f)
            return (v if isinstance(v, dict) else None), path
        except (OSError, ValueError):
            return None, path
    return None, ""


def datafix_asked(uses):
    return any(n.endswith("add_data_table_rows") and i.get("dataTableId") == EVENTS_TABLE
               and "datafix:" in json.dumps(i) for n, i in uses)


def datafix_live(head, dirs=None, now=None):
    """True while an ask of this head, made by any of its runs today, still holds the report."""
    v, path = newest_verdict(head, _et_today(), dirs)
    if not v:
        return False
    df = _datafix()
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return any(a.get("held", True) and now < df._ts(a["deadline"])
               for a in df.load_state(df.state_path(path, v.get("date")))["asks"])


def datafix_recheck(inp, uses, dirs=None, now=None):
    """H10: a stuck head may set its own short recheck (the one own_followup P2 allows) while its ask is running, whether
    this session or another run of the same head made the ask."""
    head = STUCK_HEADS.get(claim_of(uses, STUCK_HEADS)[0])
    return bool(head and "datafix recheck" in (inp.get("message") or "")
                and isinstance(inp.get("delay_minutes"), int) and inp["delay_minutes"] <= 20
                and (datafix_asked(uses) or datafix_live(head, dirs, now)))


def h10(tool, inp, uses, dirs=None, today=None, text="", now=None):
    """H10 (DF-*): a head stuck on data reports after the Data head's fix, once, with finals; the Data head answers."""
    if tool.endswith("add_data_table_rows") and inp.get("dataTableId") == DISPATCH_TABLE \
            and claim_of(uses, {"data-head", "data-head-event"})[0]:
        df = _datafix()
        for r in inp.get("rows") or []:
            if str(r.get("event_key", "")).startswith("datafix:") and r.get("outcome") == "handled":
                note = str(r.get("note") or "")
                if not df.ANSWER.match(note) or df.answer_mark(r["event_key"], note) not in (text or ""):
                    return ("H10 (DF-ANSWER): a head is holding its report for this fix. Make the row with `python3 <repo>/.claude/"
                            "skills/house-rules/scripts/datafix.py answer <event.json> fixed \"<what>\"` (it re-reads the live "
                            "record) or `... unresolved \"<why>\" --owner \"<who>\" --next \"<when, ET>\"`, and add that row word for word.")
        return None
    key = claim_of(uses, STUCK_HEADS)[0]
    head = STUCK_HEADS.get(key)
    if not head or lost_claim(uses, key, text):
        return None
    if key in EVENT_HEADS and not any(n == "Bash" and ("datafix.py check" in (i.get("command") or "")
                                                       or head.replace("-", "_") + ".py" in (i.get("command") or "")) for n, i in uses):
        return None  # an event run that never judged the numbers (a test booking, one paused ad) isn't stuck on them
    body = ((inp.get("inputs") or {}).get("webhookData") or {}).get("body") or {}
    status = (tool.endswith("__execute_workflow") and inp.get("workflowId") == STATUS_WF
              and body.get("kind") in ("plan", "update", "eod") and not body.get("test"))
    if status and body.get("kind") == "update" and any(
            EXEC_HOOK in json.dumps(i) and EXEC_PAUSE.search(json.dumps(i))
            and (n.endswith(("__execute_workflow", "__test_workflow")) or n == "Bash" and HTTP_CALL.search(i.get("command") or "")) for n, i in uses):
        return None  # reporting an ad change that already ran
    closing = tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True
    if not (status or closing or tool in ("mcp__Asana__create_tasks", "mcp__Asana__create_project")):
        return None
    v, path = newest_verdict(head, today or _et_today(), dirs)
    if not v:
        return None  # H2/H4 ask for the verdict
    cards = [t for t in (inp.get("tasks") or [inp]) if isinstance(t, dict)
             and str(v.get("run_card") or "\0") in str(t.get("name") or "")] if tool.startswith("mcp__Asana__") else []
    if not (status or closing or cards):
        return None
    df = _datafix()
    action, _ = df.step(head, v, df.load_state(df.state_path(path, v.get("date"))), now=now)
    if closing:
        problem = df.report_problem(action, "") if action["do"] != "post" else None
    elif status:
        problem = df.report_problem(action, str(body.get("text") or ""), need_lines=False)
    else:
        note = "\n".join(str(t.get("notes") or "") + "\n" + str(t.get("html_notes") or "") for t in cards)
        problem = df.report_problem(action, note)
    if not problem:
        return None
    return (f"H10 (DF-WAIT, Andy 23 Dec: \"wake the data head and have it fix it before continuing so the morning reports have "
            f"finals\"): {problem}. Run `python3 <repo>/.claude/skills/house-rules/scripts/datafix.py check {head} {path} "
            "[dispatch_rows.json]` and do its \"next\".")


def h9(tool, inp, uses, text=""):
    """H9 (HR-FOLLOW): a head run says what it did on every item of the newest review brief before it ends."""
    if not (tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True):
        return None
    key, _ = claim_of(uses, set(HEAD_DIRS) | set(EVENT_HEADS))
    if not key or lost_claim(uses, key, text):
        return None
    head = EVENT_HEADS.get(key, key)
    if re.search(r"HR-FOLLOW ok " + re.escape(head) + r"\b", text or ""):
        return None
    return (f"H9 (HR-FOLLOW): add hr_followup to this run's verdict.json (status done|held|cant + note for every item of "
            f"{head} in the newest swarm/hr/reviews/<date>.briefs.json), then run `python3 <repo>/.claude/skills/"
            f"house-rules/scripts/head_review.py follow-check {head} <verdict.json>` until it passes.")


def k4(tool, inp, uses, text=""):
    """K4: a seat run reads its must-read Slite pages before it resolves."""
    if not (tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True):
        return None
    sw = _swarm()
    key, _ = claim_of(uses, set(sw.MUST_READ_KEYS))
    if not key or lost_claim(uses, key, text):
        return None
    seat = sw.MUST_READ_KEYS[key]
    missing = sw.missing_reads(seat, [i.get("noteId") for n, i in uses if n == "mcp__Slite__get-note"])
    if missing:
        return ("K4: before this " + seat + " run finishes, read the AI card of its must-read Slite pages (get-note, "
                "fullContent false is enough): " + ", ".join(missing) + ". Then cite the page each move rests on, or 'new'.")
    return None


def k5(tool, inp):
    """K5: archive reports name the Slite pages the work rested on."""
    if tool != "mcp__hearthbot__message_coordinator":
        return None
    msg = (inp.get("text") or "")
    if "Lessons:" not in msg or re.search(r"Slite read:[ \t]*(?!Lessons:|Board:)\S", msg):
        return None
    return ("K5: the archive report needs a \"Slite read:\" line with the page ids this work rested on (canonical index "
            "gwzuXC0mBhvPGA first), or \"Slite read: none, <why>\".")


# TC1: taste critic before any design is shown or published (Andy 14 Dec)
DESIGN_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".html", ".htm")
VIDEO_EXT = (".mp4", ".mov", ".webm")
VIDEO_GRAPHIC = re.compile(r"graphic|motion|animat|overlay|lower.?third|title.?card|logo|intro|outro|kinetic|static"
                           r"|(^|[^a-z])ads?([^a-z]|$)", re.I)
ART_TOOLS = ("mcp__claude-artifacts__publish_version", "mcp__claude-artifacts__publish_files",
             "mcp__claude-artifacts__edit_version")
SITE_PUBLISH = re.compile(r"^mcp__(Higgsfield__(deploy_website|publish_website)|Netlify__netlify-deploy-services-updater"
                          r"|Typeform__(forms-public_publish_form|pages-public_publish_variant)"
                          r"|Tony_Kajabi__(create_landing_page|update_landing_page|publish_theme_changes))$")
GHL_PAGE = re.compile(r"(funnel|page|website)s?\b.{0,40}\b(create|update|publish|put)"
                      r"|\b(create|update|publish)\w*[-_. ]{0,3}\w*(funnel|page|website)", re.I)
AD_MEDIA = re.compile(r"image_(url|hash|file)|video_(url|file)|thumbnail_url|upload", re.I)  # new media, not a proven ad
SLUG = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def _critic():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "taste-critic", "scripts"))
    import taste_critic
    return taste_critic


def _design_file(path):
    low = (path or "").lower()
    if low.endswith(DESIGN_EXT):
        return True
    return low.endswith(VIDEO_EXT) and bool(VIDEO_GRAPHIC.search(os.path.basename(low)))


def tc1(tool, inp, critic_dir=None):
    """TC1: a design file, page or creative is shown or published only with a passing taste-critic record."""
    files, inline, named, edits = [], [], [], None
    if tool in ("mcp__hearthbot__post_message", "mcp__hearthbot__edit_message"):
        for o in inp.get("attached_outputs") or []:
            if o.get("kind") == "file" and _design_file(o.get("ref")):
                files.append(o["ref"])
            elif o.get("kind") == "frame":
                named.append(o.get("ref") or "")
    elif tool == "mcp__claude-artifacts__publish_files":
        files = [f.get("path") for f in inp.get("files") or [] if _design_file(f.get("path")) or _design_file(f.get("as"))]
    elif tool == "mcp__claude-artifacts__publish_version":
        inline.append(inp.get("content") or "")
    elif tool == "mcp__claude-artifacts__edit_version":
        edits = [e.get("new_text") or "" for e in inp.get("edits") or []]
    elif SITE_PUBLISH.match(tool) or (tool == "mcp__Higgsfield__meta_ads_write" and AD_MEDIA.search(json.dumps(inp))):
        named.append(json.dumps(inp))
    elif tool == "mcp__GoHighLevel__execute_operation" and GHL_PAGE.search(
            str(inp.get("operation") or inp.get("operationId") or inp.get("name") or json.dumps(inp)[:200])):
        named.append(json.dumps(inp))
    elif tool == "Bash" and is_build(tool, inp):
        named.append(inp.get("command") or "")
    files = [f for f in files if f and os.path.exists(f)]
    if not (files or inline or named or edits is not None):
        return None
    tc = _critic()
    print_of = {f: tc.fingerprint(f) for f in files}
    ours = set(print_of.values()) | {tc.text_sha(c) for c in inline}
    slugs = [(SLUG.search(b) or [None])[0] for b in named] + [inp.get("slug") if edits is not None else None]

    def could_matter(r):  # everything below asks a record only about these files, ids and addresses
        return bool(ours & set(tc.covered(r).values())) or any(
            any(t in b for b in named) or any(s and s in t for s in slugs)
            for t in r.get("target") or [] if isinstance(t, str))

    good = tc.passing(critic_dir, could_matter)
    shas = {s for _, r in good for s in tc.covered(r).values()}
    missing = [f for f in files if print_of[f] not in shas]
    if missing and tool in ("mcp__hearthbot__post_message", "mcp__hearthbot__edit_message"):  # looking, not publishing (274)
        for _, r in tc.showable({print_of[f] for f in missing}, critic_dir):
            w, o = tc.totals(r)
            if re.search(rf"(?<![$\d.]){o}( (out )?of \d\d)? against {w}\b(?![%.]\d|%)", str(inp.get("text") or "")):
                shas |= set(tc.covered(r).values())
        missing = [f for f in files if print_of[f] not in shas]
    missing += ["the inline page content" for c in inline if tc.text_sha(c) not in shas]
    targets = [t for _, r in good for t in r.get("target") or [] if isinstance(t, str) and len(t) >= 6]
    for blob in named:
        slug = (SLUG.search(blob) or [None])[0]
        if not any(t in blob or (slug and slug in t) for t in targets):
            missing.append("this publish (no passing record names its id or url in target)")
    if edits is not None:
        slug = inp.get("slug") or ""
        ok = False
        for _, r in good:
            if any(slug and slug in t for t in r.get("target") or []):
                for path in tc.covered(r):
                    try:
                        body = open(path, encoding="utf-8", errors="replace").read()
                    except OSError:
                        continue
                    if all(e in body for e in edits):
                        ok = True
        if not ok:
            missing.append("artifact " + slug + " (no passing record targets it and covers a file holding these edits)")
    if not missing:
        return None
    return ("TC1: design output goes out only after the taste critic (Andy 14 Dec: \"make it in code that we have to "
            "use that and its required for design stuff\"). No passing critic record covers: " + "; ".join(missing[:4])
            + ". Score a real winning reference first, then ours, on kit/design/taste-critic.md: python3 "
            ".claude/skills/taste-critic/scripts/taste_critic.py init OURS --kind ad-static|page|graphic|video-graphic "
            "--reference WINNER --source WHERE --winner BIG_NAME_OR_RESULT --graphics HIGGSFIELD_JOB_IDS [--mobile 360PX_SHOT] [--covers FILES] [--target ID]. The scores come from "
            "the independent consultant, never from you (Andy 24 Dec): .claude/skills/consultant/scripts/consultant.py new "
            "--topic design, reveal with --winner, then taste_critic.py judge RECORD JOB, check and sheet. It must say ship, "
            "and ours must total >= the winner and score 4+ on real and legible, 3+ on original. To only show Andy the file in a "
            "message, up to 2 under is fine when the message gives both totals, ours first (\"25 of 30 against 26\"). Edited after "
            "scoring = stale, re-score. A chart, data table or evidence screenshot is not design: taste_critic.py "
            "exempt FILE --why \"...\".")


BG_PROJECT = 'Project: "BG Marketing"'
RULEBOOK = "PffmHXaX1wLJeE"
MEMORY_WRITES = {"mcp__memory__memory_write", "mcp__memory__memory_str_replace", "mcp__memory__memory_append"}
REPO_UPDATE = re.compile(r"\bgit\s+(-C\s+\S+\s+)?push\b|\bgh\s+pr\s+merge\b|\bgh\s+api\b[^\n]*/pulls/\d+/merge\b|/pulls/\d+/merge\b[^\n]*\bgh\s+api\b")


def cl1(tool, inp, uses, text, marks=None):
    """CL1: every update made in BG Marketing is shared with the clone (bg-clone) before the thread resolves."""
    if tool != "mcp__hearthbot__set_thread_resolved" or inp.get("resolved") is not True or BG_PROJECT not in text:
        return None
    routine = ROUTINE_MARK in (text if marks is None else marks)
    updated = []
    for n, i in uses:
        if n == "Bash" and REPO_UPDATE.search(i.get("command") or ""):
            updated.append("repo push/merge")
        elif n in SLITE_WRITES and i.get("noteId") == RULEBOOK:
            updated.append("Rules for every AI")
        elif n == "mcp__hearthbot__start_remote_control":
            updated.append("Mac change")
        elif n in MEMORY_WRITES and not routine:
            updated.append("memory")
        elif n in ("mcp__n8n__send_to_claude_project", "mcp__BG_bridge__send_to_claude_project") and i.get("to_project") == "bg-clone":
            updated = []
    if not updated:
        return None
    return ("CL1: this session updated " + ", ".join(sorted(set(updated))) + " and has not told the clone since. Andy (16 Dec): share every "
            "update with the clone to install. Call send_to_claude_project (from bg-marketing, to bg-clone) with "
            "what changed, the memory text itself (the clone can't read our memory or /mnt/project-files), the "
            "commit or PR to pull and the install steps, then resolve.")


MAX_STARTS = 4
N8N_CHECK = re.compile(r"\bN8N-CHECK:\s*[A-Za-z0-9]{16}\b")
ASKED_CLAUDE = re.compile(r"ANDY ASKED FOR CLAUDE:\s*[\"\u201c]([^\"\u201d]{12,})[\"\u201d]")


def _field(spec, low, high):
    """How many values one cron field (minute or hour) matches."""
    hits = set()
    for part in spec.split(","):
        rng, _, step = part.partition("/")
        if rng == "*":
            a, b = low, high
        else:
            a, dash, b = rng.partition("-")
            a = int(a)
            b = int(b) if dash else (high if step else a)
        hits.update(v for v in range(a, b + 1, int(step or 1)) if low <= v <= high)
    return len(hits)


def starts_per_day(cron):
    """Starts on a day the schedule runs, or 0 when there is no schedule we can read (one-shot, fired by n8n)."""
    fields = re.sub(r"^\s*(CRON_)?TZ=\S+\s+", "", cron or "").split()
    if fields[:1] == ["@hourly"]:
        return 24
    if len(fields) != 5:
        return 0
    try:
        return _field(fields[0], 0, 59) * _field(fields[1], 0, 23)
    except ValueError:
        return 0


def p4(inp, text):
    """P4: a fixed check that runs often lives in n8n; Claude is started only when there is something new."""
    n = starts_per_day(inp.get("cron_expression"))
    prompt = inp.get("prompt") or ""
    if n <= MAX_STARTS or N8N_CHECK.search(prompt):
        return None
    flat = lambda t: re.sub(r"\s+", " ", t).strip().lower()
    said = flat(" ".join((a or "") + " " + (b or "") for a, b in PRINCIPAL_MSG.findall(text)))
    quote = ASKED_CLAUDE.search(prompt)
    if quote and flat(quote.group(1)) in said:
        return None
    return (f"P4: this schedule starts Claude {n} times a day (limit {MAX_STARTS}). Put the check in an n8n workflow and "
            "let n8n start Claude only when it finds something: make this task without a schedule and have n8n fire it. "
            "If it must stay on a schedule, the prompt needs a line \"N8N-CHECK: <workflow id>\" naming the workflow that "
            "does the check, or, only if Andy asked for Claude itself to run this often (not just for the check), "
            "\"ANDY ASKED FOR CLAUDE: \\\"<his exact words, from this session>\\\"\".")


def guarded(fn):
    """Run one guard_rules call; any error in that file means no guard, never no rules."""
    try:
        return fn()
    except Exception as e:
        if guard_rules:
            crash.keep("guard_rules.py", e)
        return None


GIT_WORD = r"""(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^\s"'\\;&|()])+"""
GIT_COMMIT = re.compile(r"(?:^|[;&|]\s*|\s)git((?:\s+(?:-[cC]\s+" + GIT_WORD + r"|-(?![cC]\s)" + GIT_WORD + r"))*)\s+commit\b")


def commit_repo(cmd, at, cwd):
    """The repo root the `git commit` matched by `at` runs in: cwd, moved by each earlier cd and by its own -C."""
    # a cd in a closed ( ) or in a heredoc body does not move the commit
    before = re.sub(r"<<-?\s*['\"]?(\w+).*?\n\s*\1\b|\([^()]*\)", " ", cmd[:at.start()], flags=re.S)
    repo, seen = os.path.abspath(cwd), dict(os.environ)

    def path(word):
        return os.path.expanduser(re.sub(r"\$\{?(\w+)\}?", lambda m: seen.get(m[1], m[0]), shlex.split(word)[0]))

    for name, word in re.findall(r"(?:^|[;&|(\n]|\bexport\s)\s*(\w+)=(" + GIT_WORD + ")", before):
        seen[name] = path(word)
    for word in re.findall(r"(?:^|[;&|(\n])\s*cd\s+(" + GIT_WORD + ")", before):
        there = os.path.join(repo, path(word))
        repo = there if os.path.isdir(there) else repo  # cd "$(git rev-parse ...)" can't be read: stay
    for word in re.findall(r"\s-C\s+(" + GIT_WORD + ")", at.group(1)):
        repo = os.path.join(repo, path(word))
    top = subprocess.run(["git", "-C", repo, "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
    return top or repo


def check(tool, inp, uses, text, run=subprocess.run, cwd=".", cards=(), turn=None, usage=None, said=None, thread=False, made=None, picked=False, marks=None):
    """Return a block reason, or None to allow."""
    if H10_ONLY.match(tool):
        return h4_new_cards(tool, inp, uses, text) or h10(tool, inp, uses, text=text)
    if tool in ("Edit", "Write") or tool in MEMORY_WRITES:  # W3 alone: text in a file is no ad change or message
        return w3(tool, inp, text)
    marks = text if marks is None else marks
    routine = ROUTINE_MARK in marks
    reason = (s1(tool, inp, uses) or t1(tool, inp, uses) or d1(tool, inp, uses, text, list(cards), marks)
              or r1(tool, inp, uses) or h1(tool, inp, uses) or h2(tool, inp, uses, text=text) or k4(tool, inp, uses, text=text) or k5(tool, inp)
              or h3(tool, inp, uses, text=text) or h7(tool, inp, uses, text=text) or h4(tool, inp, uses, text=text) or h1c(tool, inp, uses) or h11(tool, inp, uses) or h5(tool, inp, uses)
              or h6(tool, inp, uses, text=text) or h8(tool, inp, uses, text=text) or h9(tool, inp, uses, text=text)
              or h10(tool, inp, uses, text=text) or w1(tool, inp, uses, text) or w1b(tool, inp, turn, said, thread)
              or ob1(tool, inp, uses) or ak1(tool, inp, said, picked) or sc1(tool, inp, uses) or cl1(tool, inp, uses, text, marks) or dc1(tool, inp) or tc1(tool, inp)
              or w2(tool, inp, uses[:len(uses) - len(turn)] if turn else uses, turn) or w3(tool, inp, text))
    reason = reason or guarded(lambda: guard_rules.check_guards(tool, inp, uses, text, made))
    if reason:
        return reason
    if tool == "mcp__claude-code-remote__send_later":
        if datafix_recheck(inp, uses):
            return None
        if inp.get("initiation") in ("human_request", "human_schedule"):
            if usage is not None and usage < BIND_LIMIT:
                return None
            return ("P2b: a reminder bound to this session needs it under 150k tokens. Call get_session "
                    "(no session_id) first" + ("" if usage is None else f"; it is at {usage:,}") + ". Over 150k, "
                    "use create_trigger with create_new_session_on_fire true, run_once_at, a self-contained "
                    "prompt and the claim_routine_run STEP 0, and say where the check went.")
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
        return p4(inp, text)
    if tool == "mcp__hearthbot__set_thread_resolved" and inp.get("resolved") is True:
        wrote = [i for n, i in uses if n in SLITE_WRITES]
        logged = any(n == "mcp__Slite__append-blocks" and LOG_ROW.match(i.get("sliteml") or "")
                     and i.get("noteId") not in (SHARED_MEMORY, *HEAD_MEMORY.values()) for n, i in uses)
        if any(not LOG_ROW.match(i.get("sliteml") or "") for i in wrote) and not logged:
            return ("K1: this session changed Slite but wrote no KB Change Log row. append-blocks on "
                    "this month's KB Change Log: one paragraph 'YYYY-MM-DD · what changed (ids) · why "
                    "· source/approval'. Then resolve.")
        if routine or inp.get("thread_id"):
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
    if (SEND_TOOLS.match(tool) and "__Slack__" not in tool) or (tool == "mcp__GoHighLevel__execute_operation"
                                  and GHL_SEND.search(_op(inp))):
        if said:  # A1 (dreaming 236): a real wake from Andy/Louis, never the prompt snapshot's example text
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
        msg = (inp.get("text") or "").replace("\u2019", "'")
        m = NEG_CLAIM.search(msg)
        if m and not CHECK_NAMED.search(msg):
            return (f"K2: the message says \"{m.group(0)}\" without naming the check behind it. Read the end "
                    "state first (live list, recent records, journey/landing URL, portal) and name it "
                    "(\"checked ...\", read-back, execution id), or write \"unchecked\" in that sentence.")
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "house-rules", "scripts"))
        import copy_rules
        if copy_rules.offers_own_check(msg):
            return ("SOR-CHECK-G92: the message ends by offering to look something up. Look it up now with the connected tool "
                    "and post the result; if no tool here can read it, say which access is missing. If it is "
                    "not a read (it messages someone or changes something), name that action in the question instead.")
        return None
    commit = GIT_COMMIT.search(inp.get("command") or "") if tool == "Bash" else None
    if commit:
        repo = commit_repo(inp["command"], commit, cwd)
        script = os.path.join(repo, "tools", "check.sh")
        if not os.path.exists(script):
            return None
        stamp = os.path.join(repo, "tools", "check_stamp.py")  # the same files just passed: same answer, no second wait
        if os.path.exists(stamp) and subprocess.run([sys.executable, os.path.abspath(stamp), "fresh"], cwd=repo, capture_output=True).returncode == 0:
            return None
        try:
            r = run(["sh", script], cwd=repo, capture_output=True, text=True, timeout=280)
        except subprocess.TimeoutExpired:  # used to crash the hook, which let the commit through unchecked
            return ("C1: sh tools/check.sh took over 280 s, so nothing was checked. Run it in the background, wait for it to pass, "
                    "then commit: files that just passed are not checked again.")
        if r.returncode != 0:
            tail = (r.stdout + r.stderr).strip().splitlines()[-15:]
            return "C1: sh tools/check.sh failed; fix it before committing.\n" + "\n".join(tail)
    return None


# OB1: bulk lead sends need today's exclusion check
OB1_FREE = 5  # one-to-one follow-ups; the 6th different person in a session makes it a bulk send
OB1_HOURS = 24
OB1_LIST = 50  # a campaign goes to a whole list, so checking a handful of people doesn't cover it
OB1_SEND = re.compile(r"^mcp__(Project_Blue__(send_message|send_group_message|enroll_contact_in_flow)"
                      r"|Gmail__(send_message|forward))$")  # Gmail reply = answering someone who wrote
GHL_MSG = re.compile(r"\bsend[-_ a-z]*(message|sms|email)", re.I)
GHL_ENROLL = re.compile(r"add[-_ ]?contact[-_ ]?to[-_ ]?(workflow|campaign)", re.I)
GHL_CAMPAIGN = re.compile(r"(schedule|send|resume)[-_ ]?(email[-_ ]?)?campaign", re.I)
RECIPIENT_KEY = re.compile(r"^(contact_?ids?|to|to_?numbers?|phone(_?number)?|emails?|email_?(to|cc|bcc)|recipients?|numbers?|cc|bcc)$", re.I)


def _op(inp):
    return " ".join(str(inp.get(k) or "") for k in ("operation", "operationId", "operation_id", "name"))


def recipients(inp):
    """Normalised people a send call names: GHL contact id, email or last 10 phone digits. Our own addresses are left out."""
    found, stack = set(), [(None, inp)]
    while stack:
        key, x = stack.pop()
        if isinstance(x, str) and x.lstrip()[:1] in "{[":
            try:
                x = json.loads(x)
            except ValueError:
                pass
        if isinstance(x, dict):
            stack.extend(x.items())
        elif isinstance(x, list):
            stack.extend((key, y) for y in x)
        elif isinstance(x, (str, int)) and key and RECIPIENT_KEY.match(key):
            for part in re.split(r"[,;]", str(x)):
                mail = re.search(r"[\w.+-]+@[\w.-]+", part)
                digits = re.sub(r"\D", "", part)
                if mail:
                    if not mail.group(0).lower().endswith("@businessgrowr.com"):
                        found.add(mail.group(0).lower())
                elif re.fullmatch(r"[A-Za-z0-9]{20}", part.strip()):
                    found.add(part.strip())
                elif len(digits) >= 10:
                    found.add(digits[-10:])
    return found


def is_lead_send(tool, inp):
    if tool == "mcp__GoHighLevel__execute_operation":
        return inp.get("dryRun") is not True and bool(GHL_ENROLL.search(_op(inp)) or GHL_MSG.search(_op(inp)))
    return bool(OB1_SEND.match(tool))


def person_groups(calls):
    """Different people across send calls. One contact id, email and phone in the same call are one person; a send that
    names nobody (a saved Gmail draft) counts as one more."""
    groups = []
    for inp in calls:
        keys = {"draft:" + str(inp["draftId"])} if inp.get("draftId") else recipients(inp)
        if not keys:
            continue
        kinds = [sum("@" in k for k in keys), sum(k.isdigit() and len(k) == 10 for k in keys)]
        kinds.append(len(keys) - sum(kinds))
        for new in ([keys] if max(kinds) == 1 else [{k} for k in keys]):
            hit = [g for g in groups if g & new]
            groups = [g for g in groups if not g & new] + [set(new).union(*hit)]
    return groups


def ob1_results(uses, now=None):
    """Today's outreach.py check results this session wrote."""
    now, out = now or datetime.datetime.now(datetime.timezone.utc), []
    for n, i in uses:
        cmd = (i.get("command") or "") if n == "Bash" else ""
        for m in re.finditer(r"outreach\.py[\"']?\s+check\s+\S+\s+\S+\s+[\"']?([^\s\"';|&]+)", cmd):
            try:
                with open(m.group(1), encoding="utf-8") as f:
                    r = json.load(f)
                age = now - datetime.datetime.fromisoformat(r["checked_at"])
                if r.get("rule") == "OB1" and datetime.timedelta(0) <= age <= datetime.timedelta(hours=OB1_HOURS):
                    out.append(r)
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return out


def ob1(tool, inp, uses, now=None):
    """OB1: no bulk text or email before its list passed the exclusion check (dreaming 259, Andy "all" 22 Dec)."""
    group = bool(OB1_SEND.match(tool)) and any(inp.get(k) for k in ("groupId", "group_id"))
    campaign = group or (tool == "mcp__GoHighLevel__execute_operation" and inp.get("dryRun") is not True
                         and bool(GHL_CAMPAIGN.search(_op(inp))))
    if not campaign and not is_lead_send(tool, inp):
        return None
    how = ("Pull the people live from GHL and the buyers from both the CS Dashboard Clients tab and Callix payments, run "
           "`python3 .claude/skills/house-rules/scripts/outreach.py check CONTACTS.json BUYERS.json RESULT.json` with full "
           "literal paths, and send only to its \"send\" list. This is a check, not a go: the send still needs Andy's or Louis's.")
    results = sorted(ob1_results(uses, now), key=lambda r: r["checked_at"])
    status = {}  # the newest check of a person wins; inside one check "held" wins
    for r in results:
        for part in ("send", "held"):
            status.update({v: part for p in r.get(part, []) for v in (p.get("id"), p.get("email"), p.get("phone")) if v})
    if campaign:
        best = max((len(r.get("send", [])) for r in results), default=0)
        if best >= OB1_LIST:
            return None
        return (f"OB1: this goes to a whole list or group, and the biggest exclusion check from the last 24 hours in this "
                f"session passed {best} people (under {OB1_LIST}). Check the campaign's full audience. " + how +
                " Give everyone on \"held\" the campaign's exclude tag before scheduling.")
    people = set() if inp.get("draftId") else recipients(inp)  # Gmail ignores the addresses when it sends a draft
    if any(status.get(k) == "held" for k in people):
        return "OB1: this person is on the \"held\" list of the exclusion check (client, buyer, applicant, opted out or booked). Don't send."
    total = len(person_groups([i for n, i in uses if is_lead_send(n, i)] + [inp]))
    if total <= OB1_FREE:
        return None
    if people and all(status.get(k) == "send" for k in people):
        return None
    draft = "" if people else " A saved draft doesn't show who gets it: send with the address in the call."
    return (f"OB1: this makes {total} different people messaged in this session, so it is a bulk send, and this "
            "person has not passed the exclusion check in the last 24 hours (the 4 Dec and 21 Dec texts reached clients and "
            "job applicants). " + how + draft)


def has_messages(path):
    """True when the transcript holds conversation rows (not only metadata such as pr-link)."""
    if not path or not os.path.exists(path):
        return False
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"message"' in line or '"tool_use"' in line:
                return True
    return False


def history_path(data):
    """LOG-FALLBACK: the transcript if it has messages, else session_log.py's log for this session (project cloud
    sessions write no messages to transcript_path; found 14 Dec 2026 in bg-clone)."""
    path = data.get("transcript_path")
    if has_messages(path):
        return path
    from session_log import session_log_path
    log = session_log_path(data.get("session_id"))
    return log if os.path.exists(log) else path


def main():
    tool = ""
    try:
        data = json.load(sys.stdin)
        tool = data.get("tool_name", "")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        data["transcript_path"] = history_path(data)
        uses, text = transcript(data.get("transcript_path"))
        cards = card_ids(data.get("transcript_path")) if tool == "mcp__hearthbot__set_thread_resolved" else ()
        turn = turn_uses(data.get("transcript_path")) if tool in TURN_END or (
            tool == "mcp__hearthbot__post_message" and (data.get("tool_input") or {}).get("last_message")) else None
        usage = own_usage(data.get("transcript_path")) if tool == "mcp__claude-code-remote__send_later" else None
        said, thread = principal_info(data.get("transcript_path"))
        made = guarded(lambda: guard_rules.known_flows(data.get("transcript_path"), tool))
        try:  # only the tools AK1 covers; if it can't be read, his message is judged as before
            picked = bool(LIVE_WRITE.match(tool) or "GoHighLevel" in tool) and picked_numbers(data.get("transcript_path"))
        except Exception:
            picked = False
        reason = check(tool, data.get("tool_input") or {}, uses, text,
                       cwd=data.get("cwd") or ".", cards=cards, turn=turn, usage=usage, said=said, thread=thread, made=made,
                       picked=picked, marks=session_marks(data.get("transcript_path")))
        if guard_rules is None and not reason and crash.NO_UNDO.search(tool):
            raise RuntimeError("guard_rules.py did not load")
    except Exception as e:
        return crash.report("project_rules.py", e, tool)
    if reason:
        try:
            log_refusal(uses, tool, reason)
        except Exception:
            pass
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

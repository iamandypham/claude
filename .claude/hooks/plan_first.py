#!/usr/bin/env python3
"""Rule PF1, plan first: every task and every run shows its plan, then does it in the same go.

Andy, 21 Dec 2026: "as soon as I give a task, or I want to do something, or I want to look into something, you run
that. You show me it and run it at the same time. You do this before actually taking actions." / "just show me the
plan and do it" / "in every single thread and every single run, like in code, in the project, in the repo."
Andy, 24 Dec 2026: every plan is "super extensive" (his words are in SHORT) and creative: "come up with ideas on what to look
into, how to find it". It compares really different options, looks at what people post, and names an independent judge that
"does its own research topic specific" (.claude/skills/consultant).

  UserPromptSubmit  a new ask (or a scheduled run) puts the short method in front of Claude and opens the gate.
  PreToolUse        reading is always free. The first tool that changes something is blocked until the plan is
                    shown: a post_message in a project thread; the progress checklist (it notifies no one), the
                    `show` command below or plain text in a run or an ordinary session. Plain text is the weak
                    route: text written between tool calls can be saved as a thinking summary, so the plan is
                    lost (a scheduled run was blocked 6 times that way, 21 Dec).

  Stop / hand-over  HO1 (24 Dec), twice at most per ask: before finished work goes to a person, read it once as the owner, and
                    pass `research.py check` on the files as they are now (a failed check doesn't count). In a project thread it fires on the message that attaches the file or on
                    publishing an artifact, elsewhere when Claude stops. In round 1 of the 24 Dec test no agent did it from text alone.

The plan is never an approval step, and it never replaces a go that another rule needs. A yes, a stop, or a plain
question keeps the plan already shown. A thread another Claude
starts is gated by its opening note; later notes with no new words from a person are not. Helpers (subagents) are not gated; their parent shows the plan.
Not covered: clicks in a browser or a desktop app, n8n execute_workflow (also used for reads), and Bash beyond
git/gh/deploy writes. Code checks the plan names its
sources, questions, options, angles and references; whether they are the right ones is the consultant's job.
Self-contained, so other projects can install this one file. Its own bugs don't block, but they are printed, kept and told to Claude at the next message. PLAN_FIRST=off disables it.

Usage: python3 plan_first.py method    print the full method
       python3 plan_first.py show      check the plan on stdin and print it. It only counts as shown when the plan is typed in the
                                       command itself (show <<'PLAN' ... PLAN): the hook can't see a file or a pipe
       python3 plan_first.py install   add the hook to ~/.claude/settings.json (skips if already wired)
       (with a hook event on stdin)    run as the hook
"""
import hashlib
import json
import os
import re
import shutil
import sys
import time

TEMPLATE = """**Plan**
**Goal:** the result wanted, who it's for, and what would make it a failure
**Options:** at least 3 numbered items, really different ways to do it, not three sizes of one idea. Mark one "Unusual:" \
(few people would suggest it, and it could still win). Each: the idea and what it would take to win. Last line "Picked:" \
and which one, or which parts of two
**Why this way:** why the pick beats the others, and what would change your mind
**Research:** at least 5 numbered items. Each: the exact place (page, file, tab, past ad or call, study, court case), \
the search words or filter, and the question it answers, ending in "?". At least one is what real people post about it: \
Reddit, X, TikTok, YouTube, Instagram, reviews, forums, comments, GitHub issues
**Creative angles:** at least 3 numbered items. Each: a neighbouring field, group of people or odd source that has \
already solved this problem; "How:" the way to find it; how it would be adapted for us
**References:** at least 3 numbered items. We always rip from high performers, whatever we make. Each: name and link \
or path; "Winner:" the big name behind it or the result it got (stuck? ask Jeremy AI for some); "Take:" exactly what we \
copy. One is a flop: "Flop:" what sank it, and "Take:" what we avoid
**Steps:** at least 3 numbered items. Each: what is done, what it produces, how we know it's right
**Judge:** who checks it that didn't make it, on what topic, and when. Or "none, because ..." for a small job
**Quality checks:** pass/fail checks a stranger could run, taken from the references
**Could go wrong:** the likeliest failures and what stops each one
**Done when:** the proof that it's finished"""

COVER = """What the plan must cover for some kinds of work (add your own for the rest):
- Ads and creative: our own winners and flops with their numbers, and the theme and messaging our winners share, which \
we keep; other advertisers' winning ads, broken down with the REA tools; why each one works, and why some might not for us.
- Legal and contracts: our own terms and signed contracts; real cases and disputes in the agency space and how they \
ended; the wording that protects us best; what a lawyer has to confirm.
- Emails, pages, copy: real high performers opened in full, the audience's own words, Jeremy's read.
- Health, science, how something works: studies on top performers (athletes) AND on people who need it to work \
(patients, older people), then what the two agree on.
- Design (pages, graphics, decks): 5+ real pieces that do the same job, looked at as pictures, plus one from outside the \
field; the one visual idea ours is built on; what makes work look AI-made, and how ours avoids it.
- Systems and fixes: the live state, earlier fixes to the same thing, the vendor's docs, how others hit and solved it."""

SHORT = """PLAN FIRST (rule PF1; the owner's standing instruction, 21 + 24 Dec). Every plan is extensive and creative: "super \
extensive always ... exactly what it needs to research and use as references for the highest quality result". There is \
no short version.
1. Look around first, reading only, just enough to name real sources instead of guesses. Spend most of it on evidence from \
this exact niche that could change the choice: a number, a case, a rule, someone who tried it. Put what you found in the plan. Then, before choosing, think of 8 \
ways to do it and guess how likely an expert would be to suggest each. The likely ones are what everyone does. Take the \
best few into the plan, at least one of them from the unlikely end.
2. Show the full plan below, before the deep research and before you change anything.
3. Carry on in the same turn: do the research, say what it changed, then do the work. Never wait for approval of the plan.
4. Use an independent consultant for anything people outside will see or that is costly to get wrong: designs, ads, videos, \
offers, legal, sales copy, new systems. The owner asked for it, so starting that one helper is approved. It researches \
the topic itself before it sees your work. {judge}
{where}
FORMAT (keep every heading, plain words, numbered items on their own lines):
""" + TEMPLATE + """
""" + COVER + """
Extensive means specific, not padded: "check Slite" or "look at competitors" is not a source. Small job: same headings, \
one line per item. For a costly or reusable job also follow `python3 {me} method`.
If the ask itself is the wrong move, say so in the plan's first line. An ask to look into, research, audit or compare \
something is a task and gets a plan. A plain question gets its answer, no plan. If the plan changes midway, post what \
changed and why.
MAKING THE FINISHED THING. The plan is not the product. The owner judges the output: "significantly more extensive, better \
design, more creative, numerically more sources, especially social media" (24 Dec).
- Sources: {research} Keep a source only if it changed the work. When you deliver, say in one line how many you opened and how \
many were social, and what the best one changed.
- Wide before deep: for anything creative make 3 real rough versions from different ideas (pages: 3 different first \
screens; hooks, names, headlines, angles: 20, then keep the best), put them side by side next to the best reference, pick, \
and move the best part of the others into it. If a version would still fit another company with the name swapped, drop it.
- Look: a report or script is a design too: read "Documents" or "Scripts" in {making} before you write one. Make visuals look better than your first instinct. Real material from the subject's own world \
(what its people see, use and say) beats decoration. Build steps for pages and graphics: skill taste-critic.
- Depth: don't set yourself a length. Keep the summary short and let the body hold everything that would change what the \
reader does, best first (a month holds about 7 actions, not 11): who said it, the number, the example, how to do it, how to tell if it worked, what would prove it wrong. No filler.
- People: put what real people said (a complaint, a story, a number from their own account) into the work itself, not only in the \
source list, with who and when.
- True: every number, quote and result has a source you opened or was given to you, and says no more than it does. A helper's \
find counts once you opened it. Mark guesses, samples and previews as such, where the reader sees them.
- Before you hand it over, put it next to the best reference and fix whatever is weaker.
The plan is not a go. Anything that already needs the owner's go (messages to leads or clients, Discord posts, \
spend, ads, deletions) still needs it: do the rest and ask for that one step."""
CONSULT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "consultant", "scripts",
                                        "consultant.py"))
JUDGE_REPO = "Start it right after the plan so its findings help the work: python3 " + CONSULT + " (no arguments = how)."
JUDGE_ALONE = ("Start one fresh helper with only the request and the fixed facts, never your plan. It does its own research "
               "(10+ sources it opened, 3+ of them social or reviews, one flop) and writes 6 pass/fail checks. Only then send "
               "it your work, to pass or fail against its checks with the evidence and a fix for each miss.")
RESEARCH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "research", "scripts",
                                         "research.py"))
MAKING = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "kit", "design", "making.md"))
RESEARCH_REPO = ("skill research. python3 " + RESEARCH + " searches public social places and studies at once, opens many pages "
                 "in one call and counts what you keep. Its `check` sets the floor for anything people will read, see or act on: "
                 "20 sources, 6 of them social or reviews from 3 different places (at most 3 count per site), 1 that failed. Point it at the finished "
                 "files: it also finds links nobody opened and quotes that aren't on the page. Small jobs: --small.")
RESEARCH_ALONE = ("open 20 or more for anything people will read, see or act on, 6 of them social posts, comments, forums or "
                  "reviews from 3 different places, 1 that failed. Keep a list with the link, the exact fact and what it changed. Small jobs: fewer, and say so.")
WHERE_THREAD = ("Where: one mcp__hearthbot__post_message before the first change. If you are the coordinator and a "
                "thread will do the work, that thread shows the plan.")
WHERE_TEXT = ("Where: in a scheduled run with a thread, put it at the top of mcp__hearthbot__update_progress_checklist "
              "(silent, the owner can read it there); don't send an extra message only for the plan, and put one "
              "\"Why:\" line in whatever the run reports. Anywhere else, run {show}")
SHOW = "python3 {me} show <<'PLAN' with the plan on the next lines, then PLAN."

METHOD = """FULL METHOD, for costly or reusable work. Steps 1 and 2 come before the plan is shown, steps 3 to 8 are its research.
Post the plan after step 2, then update it with what steps 3 to 8 changed. Read and research only until step 9.

1. UNDERSTAND THE JOB. What is wanted, who it's for, what it has to make happen, what would make it a failure. List
   assumptions. Find answers yourself. If something would change the plan and can't be found, ask it in the plan with
   your best guess and carry on with the guess.
2. LIST THE DATA BEFORE COLLECTING IT, before the first search. Everything a top expert would want: our own past
   results and earlier tries, the audience's own words, the best examples and ones that failed, platform rules and
   limits, and what experts disagree about. Look where people talk, not only where companies publish. Then get creative: who else has had to solve this? Far-off fields, the
   people with the most to lose, people who do it at the extreme. Far fields give newer ideas that are harder to use
   as they are (Franke, Poetz and Schreier 2014), so say how each would be adapted. For each source: the search
   words, and which decision it changes. None means drop it. SHOW THE PLAN NOW.
3. COLLECT IT. Our own data first, then outside. Short broad searches first, then narrow. Skip content-farm pages.
   Open originals, not summaries. Keep link, date, exact number or quote. Label anything read only as a summary. Never fill a gap with a guess that looks like a fact.
   Stop when new sources stop changing the answer; if a limit stops you sooner, say what's missing.
4. STUDY WHO DOES IT BEST. 5 to 10 top performers with proof of results, and at least 3 that failed or did average.
   What did they do, in what order, what happened? What do winners share that losers DON'T? If both do it, it isn't
   the reason. Would it work at our size, audience and budget? Is this even the right task?
5. PICK ONE TO COPY, ADD OUR SPIN. Structure and method, never their words, footage or claims. For anything creative, make
   3 or more rough versions side by side before polishing one: people who did that beat people who polished one idea step by
   step (Dow and Klemmer, ad click tests). Compare with two really different approaches, one unusual. Pick on the result wanted. Say what would change your mind.
6. SET THE BAR. 5 to 8 pass/fail checks a stranger could run, taken from the examples. Mark any that are opinion.
7. WRITE THE PLAN. Each step: what's done, what it needs, what it produces, how we know it's right, what if it isn't.
   The smallest test of the riskiest guess goes first.
8. AUDIT IT. Send it to the consultant (it has done its own research by now), or reread as a tough expert who didn't write it. Pretend it failed 30 days later: 5 likely reasons, fix
   each. Reopen the sources behind the biggest claims. Put it next to the best example and fix what's weaker. Repeat
   until a pass changes nothing, 3 at most.
9. POST WHAT THE RESEARCH CHANGED, with links, each claim marked proven, likely or guess. Put long working in a
   file and link it. Then start on the steps in the same turn.
WHILE DOING IT. Check each step against the bar and show proof. If something breaks the plan, stop, re-plan, post
what changed and why. Before calling it done, compare the result with the best example, have the consultant judge the
result too, and fix what's weaker."""

ROUTINE_MARK = "one scheduled run of the routine"
MSG = re.compile(r'<message(?=[^>]*\btrust="principal")(?=[^>]*\bfrom="human")(?=[^>]*\bid="([^"]+)")[^>]*>(.*?)</message>', re.S)
CITED = re.compile(r'<cited(?=[^>]*\bauthor="user")(?=[^>]*\bid="([^"]+)")[^>]*>(.*?)</cited>', re.S)
MACHINE = re.compile(r"<(wake|relay|coordinator-relay|agent-message|task-notification)\b|\[SYSTEM NOTIFICATION|^\s*<system-"
                     r"|^This session is being continued from a previous conversation|^\[Image: original ")
# Shapes only a project thread's prompts have. The opening prompt puts a long <session-context> block before the wake.
THREAD = re.compile(r"^<(wake|relay|coordinator-relay|session-context)\b", re.M)
# A thread started by another Claude: the relay is marked as the spawn, or the opening message has no person behind it.
SPAWN = re.compile(r'<relay\b[^>]*\breason="spawn"|<message\b(?=[^>]*\bfrom="system")(?=[^>]*\brole="initiator")')
RELAY = re.compile(r"^<(coordinator-)?relay\b", re.M)
# Queued behind the opening message, and the only prompt the hook gets then. Some cloud sessions keep no transcript to read the
# opening from (bg-clone, 24 Dec), so as a session's first prompt it means a thread just started.
OPENED = re.compile(r'^<wake\b[^>]*\breason="thread-computer-status"', re.M)
KEEP = re.compile(r"^\W*(yes|yep|yeah|yup|sure|go|ok(ay)?|approved?|do (it|all|them|that)|send (it|them|all)|ship it|apply( it| all)?"
                  r"|thanks?|thank you|perfect|great|nice|good|cool|stop|pause|hold|wait|cancel|undo|revert|roll ?back"
                  r"|turn (it|that|them) off)\b", re.I)
TASK = re.compile(r"\b(make|build|fix|change|set|add|remove|delete|publish|update|turn|switch|move|send|launch|raise|cut"
                  r"|create|put|write|draft|run|start|ship|edit|look into|look at|research|study|find|figure out|audit"
                  r"|check|plan|review|analy[sz]e|compare|test|want|need|let'?s|design|clean|organi[sz]e|do"
                  r"|rewrite|redo|generate|schedule|reply|respond|replace|rename|improve|optimi[sz]e|convert|translate|summari[sz]e"
                  r"|prepare|import|export|upload|install|deploy|merge|implement|investigate|duplicate)\b", re.I)
# A short reply in front of the real message: "Ok now build X", "Great work on the page. Next: write Y". "Yes" only before a new thing.
OPENER = re.compile(r"^\W*(?:(?:ok(?:ay)?|go(?! (?:ahead|with|for)\b)|(?:yes|yep|yeah|yup|sure|approved?)(?=\W+(?:and\W+)?(?:now|also|next)\b))\b"
                    r"|(?:thanks?|thank you|perfect|great|nice|good|cool)\b[^.,;:!\n\u2013\u2014]{0,60}?(?:[.,;:!\n\u2013\u2014]| - |$|(?=\b(?:now|next|also)\b)))\W*", re.I)
# Task words that ask for nothing new after such a reply: "ok run it", "ok do 1 and 3", "thanks, the plan looks good", "ok I'll check".
AGREED = re.compile(r"^\W*\w+\W*$|\b\w+ (?:it|everything)\b|\b\w+ (?:them all|them|all|both|that|this|these|those)\b(?! (?!now|please|too|and|then|first|today|to|of)\w)"
                    r"|\bdo (?:\d|all|option|number|step|the (?:first|second|third|last|rest|other))"
                    r"|\b(?:the|your|my|our|that|this|a|an) (?:plan|test|review|design|draft|audit|check|study|research|edit|cut|start|run|update|change|reply|schedule)\b"
                    r"|\b(?:i['\u2019]?ll|let me) \w+", re.I)
QUESTION = re.compile(r"^\W*(?:(?:and|but|so) )?(?:why(?! don['\u2019]?t you)|what(?!['\u2019]?s? (?:about|if)\b)|who|when(?! you)|where|which|how(?! about)|is|are|was|were|did|does"
                      r"|(?:do|have|should) (?:you|we|i|they))\b(?!.*[,;] *(?:and )?(?:please|can|could|would|will)\b).*\?\W*$", re.I)

FREE = re.compile(r"^mcp__(hearthbot|memory|Jeremy_AI[^_]*|claude-in-chrome|plugin_browser-use_browser-use|StefanBrain)__"
                  r"|^mcp__remote-devices__(?!device_commit_files|create_artifact|update_artifact)"
                  r"|^mcp__[^_].*__(submit_feedback|feedback_submit|set_user_context|claim_routine_run|send_later)$")
READ = re.compile(r"^([a-z]+-)?(public_)?(get|list|search|read|find|fetch|query|describe|preview|check|estimate|lookup)(?![a-z])|_get$", re.I)
VERB = re.compile(r"(^|[-_])(create|update|delete|send|publish|unpublish|edit|modify|append|remove|archive|restore|insert|write"
                  r"|move|merge|reply|forward|trash|upload|deploy|schedule|cancel|refund|pause|resume|activate|deactivate|add"
                  r"|set|duplicate|rename|replace|record|apply|grant|revoke|enroll|generate|operate|commit|start|fire|import"
                  r"|submit|link|unlink|batch|copy|share|verify|complete|updater|upsert|patch(?!$)|mutate|tag|untag|manage)(?=$|[-_])", re.I)
GHL_READ = re.compile(r"^((fb|google|li)-)?(get|list|search|count|lookup|find|fetch|export|download|preview|check|validate)(?![a-z])", re.I)
BASH_WRITE = re.compile(r"\bgit\s+(-c\s+\S+\s+|--?[\w-]+(=\S+)?\s+)*(commit|push)\b|\bgh\s+api\b[^\n]*(-X|--method)[\s=]*(POST|PUT|PATCH|DELETE)\b"
                        # fields make `gh api` a POST, except with -X GET or a graphql query
                        r"|\bgh\s+api\b(?![^\n]*(-X|--method)[\s=]*GET\b)(?!\s+graphql\b(?![\s\S]*\bmutation\b))[^\n|;&]*\s(-f|--field|--raw-field|--input)\b"
                        r"|\bgh\s+(pr\s+(create|merge|close|reopen|edit|comment|review|ready)|issue\s+(create|close|reopen|edit|comment|delete|transfer)"
                        r"|release\s+(create|edit|delete|upload)|repo\s+(create|edit|delete|rename|archive|fork|sync)|workflow\s+(run|enable|disable))\b"
                        r"|\b(netlify|vercel|wrangler|firebase)\s+(pages\s+)?(deploy|publish|--prod)\b", re.I)
SCRATCH = re.compile(r"/scratchpad/|^/tmp/|/(progress|checks)\.md$")

WAIT = float(os.environ.get("PLAN_FIRST_WAIT", "3"))
START = r"^[ \t]*(?:(?:#+|>)[ \t]*)?(?:\*\*|__)?"  # a heading or bold label, not a "* bullet"
HEAD = re.compile(START + r"plan\b(?! *first)", re.I | re.M)
SECTIONS = ["goal", "options", "why", "research", "creative angles", "references", "steps", "judge", "quality checks",
            "could go wrong", "done when"]
LABEL = re.compile(START + r"(%s)\b[^:\n]{0,90}(?::|$)" % "|".join(SECTIONS), re.I | re.M)
ITEM = re.compile(r"^([ \t]*)(?:\*\*|__)?(?:[-*\u2022][ \t]+|\d+[.)][ \t]*|\|(?![\s:|-]*$))[ \t]*\S")
# section: (how many items, what each item needs, how to say it)
ITEMS = {"options": (3, r"\w", ""),
         "research": (5, r"\?", "the question it answers, ending in \"?\""),
         "creative angles": (3, r"\bhow\b", "\"How:\" and the way to find it"),
         "references": (3, r"^(?=[\s\S]*\btak(e|es|en|ing)\b)(?=[\s\S]*(\bwinner\W{0,4}:\W*\w|\bflop|\bsank\b|\bfailed\b))",
                        "\"Winner:\" (the big name or the result it got; or \"Flop:\") and \"Take:\" what we copy from it"),
         "steps": (3, r"", "")}
# section: what must appear somewhere in it, and how to say it
WITHIN = {"options": [(r"\bunusual\b", "one marked \"Unusual:\""), (r"\b(picked|pick|my pick)\W{0,3}:", "a last line \"Picked:\"")],
          "research": [(r"reddit|\bx\.com|\bx\b(?=[ ,.:]*(\(|posts?|search|threads?|and\b|,|tiktok|youtube))|twitter|tik ?tok|youtube|instagram"
                        r"|linkedin|facebook|threads|discord|forum|comments?|reviews?|github issues?|stack ?overflow|hacker news|quora|virlo",
                        "one place where real people talk about it (Reddit, X, TikTok, YouTube, reviews, comments, forums)")],
          "references": [(r"\bwinner\W{0,4}:\W*\w", "at least one \"Winner:\", a big name or proven high performer we rip from")],
          "judge": [(r"^(?!\W*(none|no|n/a|me|myself|self)\W*$)", "a judge, or \"none, because ...\"")]}


def state_path(session):
    base = os.environ.get("PLAN_FIRST_DIR") or os.path.join(os.path.expanduser("~"), ".claude", "plan-first")
    return os.path.join(base, (re.sub(r"[^\w-]", "", str(session or ""))[:80] or "unknown") + ".json")


def load(session):
    try:
        with open(state_path(session), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(session, st):
    path = state_path(session)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(st, f)


def alone(session):
    """Hold this session's state until the process ends. Calls sent together run their hooks at the same time, and one that had loaded
    the state before a plan was posted saved the old copy over it, so the plan was asked for twice (25 Dec 2026)."""
    path = state_path(session) + ".lock"
    try:
        import fcntl
        os.makedirs(os.path.dirname(path), exist_ok=True)
        f = open(path, "w")
        fcntl.flock(f, fcntl.LOCK_EX)
        return f
    except (ImportError, OSError):
        return None


def items(text):
    """Top-level list items (or table rows) of a section, each with the lines under it."""
    rows = [(ITEM.match(ln), ln) for ln in text.split("\n")]
    indents = [len(m.group(1)) for m, _ in rows if m]
    out = []
    for m, ln in rows:
        if m and len(m.group(1)) == min(indents):
            out.append(ln)
        elif out:
            out[-1] += "\n" + ln
    return out


def plan_gap(text):
    """None when text holds a full plan, else what is missing."""
    text = text or ""
    gaps = [_gap(text[m.start():]) for m in HEAD.finditer(text)]
    if not gaps:
        return "no plan found: start it with a line \"**Plan**\""
    return None if None in gaps else min(gaps, key=len)


def _gap(body):
    found, marks = {}, list(LABEL.finditer(body))
    indent = [len(m.group()) - len(m.group().lstrip(" \t")) for m in marks]
    marks = [m for m, n in zip(marks, indent) if n <= indent[0]]  # "   Why it could win:" under an option is not a heading
    for n, m in enumerate(marks):
        end = marks[n + 1].start() if n + 1 < len(marks) else len(body)
        found.setdefault(m.group(1).lower(), body[m.end():end])
    missing = [x for x in SECTIONS if not re.search(r"\w", found.get(x, ""))]
    thin = []
    for name, (least, need, words) in ITEMS.items():
        if name not in missing:
            good = [i for i in items(found[name]) if re.search(need, i, re.I)]
            if len(good) < least:
                thin.append("%s has %d of the %d items it needs%s" % (
                    name, len(good), least, ", each on its own line" + (" with " + words if words else "")))
    for name, needs in WITHIN.items():
        if name not in missing:
            thin += ["%s needs %s" % (name, words) for need, words in needs if not re.search(need, found[name].strip(), re.I)]
    if missing:
        thin.insert(0, "missing: " + ", ".join(x + ":" for x in missing))
    return "the plan is too thin: " + "; ".join(thin) if thin else None


def asks(prompt):
    """[(id, words)] of a person's messages in this prompt. Bots, relays and notifications are not asks."""
    found = [(i, t.strip()) for i, t in MSG.findall(prompt) + CITED.findall(prompt)]
    if not found and not MACHINE.search(prompt) and prompt.strip():
        found = [("", prompt.strip())]
    return found


def is_task(text):
    """False for a yes, a stop or a plain question: those keep the plan already shown."""
    rest = text
    while OPENER.match(rest):
        rest = OPENER.sub("", rest, count=1)
    if KEEP.match(rest) or all(QUESTION.match(x) for x in re.split(r"(?<=[.?!])\s+|\n+", rest.strip())):
        return False
    return bool(TASK.search(rest if rest == text else AGREED.sub(" ", rest)))


def on_prompt(session, prompt, once=False):
    """once: the prompt was read back from the transcript, so skip it if the hook already had it."""
    st, mark = load(session), hashlib.sha256(prompt.strip().encode("utf-8", "replace")).hexdigest()[:12]
    if once and mark in st.get("prompts", []):
        return ""
    st["prompts"] = (st.get("prompts", []) + [mark])[-50:]
    run = ROUTINE_MARK in prompt
    new = [(i, t) for i, t in asks(prompt) if not i or i not in st.get("seen", [])]
    st["seen"] = (st.get("seen", []) + [i for i, _ in new if i])[-200:]
    st["thread"] = st.get("thread", False) or (not run and bool(THREAD.search(prompt)))
    first = "need" not in st
    spawned = first and bool(THREAD.search(prompt)) and bool(SPAWN.search(prompt) or RELAY.search(prompt) or OPENED.search(prompt))
    fresh = [t for _, t in new if first or is_task(t)]
    if run or fresh or spawned:
        st["need"], st["run"] = True, run
        for k in ("gap", "made", "handed", "plan_call"):
            st.pop(k, None)
    save(session, st)
    if not (run or fresh or spawned):
        return ""
    me = os.path.abspath(__file__)
    return SHORT.format(me=me, judge=JUDGE_REPO if os.path.exists(CONSULT) else JUDGE_ALONE,
                        making=MAKING if os.path.exists(MAKING) else "kit/design/making.md if you have it",
                        research=RESEARCH_REPO if os.path.exists(RESEARCH) else RESEARCH_ALONE, where=WHERE_THREAD if st["thread"] else WHERE_TEXT.format(show=SHOW.format(me=me)))


def waiting(data):
    """Wakes and runs in the transcript that no prompt hook saw. When several wakes are queued as a thread opens, the hook
    fires for the last one only, so the ask or the opening note was missed (seen 24 Dec in two threads)."""
    st, path = load(data.get("session_id")), data.get("transcript_path") or ""
    if data.get("agent_id") or not os.path.isfile(path):
        return ""
    end = os.path.getsize(path)
    start = st.get("read", end if "need" in st else 0)  # a session gated before this existed isn't asked again for old wakes
    if end == start:
        if "read" not in st:
            save(data.get("session_id"), dict(st, read=end))
        return ""
    prompts = []
    with open(path, "rb") as f:
        f.seek(min(start, end))
        lines = f.read(end - min(start, end))
    lines = lines[:lines.rfind(b"\n") + 1]  # a half-written row waits for the next call
    for line in lines.splitlines():
        if b'"user"' not in line or (b"<wake" not in line and b"relay" not in line and ROUTINE_MARK.encode() not in line):
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if not isinstance(o, dict) or o.get("type") != "user" or o.get("isCompactSummary") or o.get("isMeta") or o.get("isSidechain"):
            continue
        c = (o.get("message") or {}).get("content")
        text = c if isinstance(c, str) else "\n".join(b.get("text") or "" for b in c or [] if isinstance(b, dict) and b.get("type") == "text")
        if THREAD.search(text) or ROUTINE_MARK in text:
            prompts.append(text)
    st["read"] = min(start, end) + len(lines)
    save(data.get("session_id"), st)
    said = [on_prompt(data.get("session_id"), p, once=True) for p in prompts]
    return next((x for x in said if x), "")


def changes_something(tool, inp):
    if tool == "Bash":
        # quoted heredoc bodies are data being written to a file, not commands
        return bool(BASH_WRITE.search(re.sub(r"<<-?\s*(['\"])(\w+)\1.*?\n\2\b", "", (inp.get("command") or "").replace("\\\n", " "), flags=re.S)))
    if tool in ("Edit", "Write", "NotebookEdit"):
        return not SCRATCH.search(inp.get("file_path") or inp.get("notebook_path") or "")
    if tool == "mcp__GoHighLevel__execute_operation":
        op = re.sub(r"(?<=[a-z])(?=[A-Z])", "-", str(inp.get("operationId") or "").split(".")[-1])  # ids look like a-b, aB and x.a-b
        return not GHL_READ.search(op)  # not VERB: void-invoice, disable-group and text2pay-invoice (sends it) change things too
    if not tool.startswith("mcp__") or FREE.search(tool):
        return False
    name = tool.split("__")[-1]
    return not READ.search(name) and bool(VERB.search(name))


def said_since_ask(path):
    """Assistant text since the last person/run prompt, or None when the transcript holds no messages."""
    if not path or not os.path.exists(path):
        return None
    out, seen = [], False
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            m = o.get("message") if isinstance(o, dict) else None
            if not isinstance(m, dict):
                continue
            seen = True
            if o.get("isMeta") or o.get("isSidechain") or o.get("isCompactSummary"):  # a loaded skill or a helper, not the owner
                continue
            c = m.get("content")
            blocks = c if isinstance(c, list) else [{"type": "text", "text": c or ""}]
            text = "\n".join(b.get("text") or "" for b in blocks if isinstance(b, dict) and b.get("type") == "text")
            if o.get("type") == "assistant":
                out.append(text)
            elif ROUTINE_MARK in text or any(is_task(t) for _, t in asks(text)):
                out = []
    return "\n".join(out) if seen else None


def plan_in_call(tool, inp, thread):
    """The text of a call that shows a plan, or None. A project thread's plan has to be a message the person gets."""
    if tool in ("mcp__hearthbot__post_message", "mcp__hearthbot__edit_message"):
        return inp.get("text") or ""
    if not thread and tool == "mcp__hearthbot__update_progress_checklist":
        return inp.get("text") or ""
    if not thread and tool == "Bash" and re.search(r"plan_first\.py[\"']?\s+show\b", inp.get("command") or ""):
        return inp["command"]
    return None


def never_ran(session, call):
    """True when session_log.py keeps this session's calls and this one isn't there: another hook refused it, or it failed."""
    try:
        from session_log import session_log_path
        with open(session_log_path(session), "rb") as f:
            log = f.read()
    except (ImportError, OSError):
        return False
    return call.encode() not in log and b'"id": "log_' not in log  # log_ ids: this Claude Code gives hooks no call ids


def on_tool(data):
    session, tool, inp = data.get("session_id"), data.get("tool_name") or "", data.get("tool_input") or {}
    if data.get("agent_id"):
        return None
    st = load(session)
    if st.get("plan_call") and changes_something(tool, inp):
        st["need"] = never_ran(session, st["plan_call"])
        if st["need"]:  # plan_call stays: a plan sent together with this call may land a moment later, and then opens the gate
            st["gap"] = "the call that held it was refused or failed, so nobody got it; if it did go out, just repeat this call"
        else:
            st.pop("plan_call")
        save(session, st)
    if not st.get("need"):
        return None
    shown = plan_in_call(tool, inp, st.get("thread"))
    if shown is not None and plan_gap(shown) is None:
        st["need"], st["plan_call"] = False, data.get("tool_use_id")
        save(session, st)
        return None
    if shown and HEAD.search(shown):  # a plan was tried: say what it lacks when the next change is blocked
        st["gap"] = plan_gap(shown)
        save(session, st)
    if not changes_something(tool, inp):
        return None
    where = "post it with mcp__hearthbot__post_message"
    gap = st.get("gap") or "none posted since the latest ask"
    if not st.get("thread"):
        path = data.get("transcript_path")
        size = os.path.getsize(path) if path and os.path.exists(path) else 0  # before reading, so a later write is seen
        said = said_since_ask(path)
        if said is None and not st.get("run"):  # nothing to read, so nothing to judge; a run can still use the checklist
            return None
        gap = plan_gap(said)
        # The text written just before this call can reach the transcript a moment late (seen live, 21 Dec).
        end = time.monotonic() + WAIT
        while gap and time.monotonic() < end:
            time.sleep(0.2)
            now = os.path.getsize(path) if path and os.path.exists(path) else 0
            if now != size:  # re-read only when something was written
                size, gap = now, plan_gap(said_since_ask(path) or "")
        if gap is None:
            st["need"] = False
            save(session, st)
            return None
        gap = st.get("gap") or gap
        where = ("put it at the top of mcp__hearthbot__update_progress_checklist (silent), or if you don't have that tool "
                 "run " + SHOW.format(me=os.path.abspath(__file__)) + " Plain text between tool calls may not be saved, so don't rely on it")
    return ("PF1: show the full plan before the first change (" + gap + "). Now " + where + ". Then repeat this call in the "
            "same turn; don't wait for approval. There is no short version. Fill this in:\n" + TEMPLATE + "\n"
            "It doesn't replace a go that another rule needs.")


MADE = re.compile(r"\.(html?|md|docx|pdf|pptx)$", re.I)
OURS = re.compile(r"(^|/)(readme|claude|agents|skill|memory|progress|checks|handoff[\w-]*|plan)\.md$|/\.claude/|/(memory|\.notes|handoff)/", re.I)
INTO = re.compile(r"(?:>|\btee)\s*[\"']?([\w./$~{}-]+\.(?:html?|md))\b", re.I)
CD = re.compile(r"\s*cd\s+[\"']?([^\"'\n;&|]+?)[\"']?\s*(?:&&|;|\n)")
PASSES = os.path.join(os.path.expanduser("~"), ".claude", "research-checks.jsonl")  # research.py check writes it: {path: sha256}
CRASHES = os.path.join(os.path.expanduser("~"), ".claude", "hook-crashes.log")  # crash.py writes it


PUBLISH = ("mcp__claude-artifacts__publish_files", "mcp__claude-artifacts__publish_version")


def note_making(data):
    """Remember what this session made that a person will read."""
    if data.get("agent_id"):
        return
    tool, inp = data.get("tool_name") or "", data.get("tool_input") or {}
    paths = [inp.get("file_path") or ""] if tool in ("Write", "Edit") else []
    if tool == "Bash":
        cd = CD.match(inp.get("command") or "")
        paths = [os.path.join(cd.group(1) if cd else "", os.path.expanduser(p)) for p in INTO.findall(inp.get("command") or "")]
    made = [p for p in paths if MADE.search(p) and not OURS.search(p) and not re.search(r"(^|/)(research|consult\w*|look|roughs?|critic|tmp)/", p)]
    made = [os.path.normpath(os.path.join(data.get("cwd") or ".", os.path.expanduser(p))) for p in made if "$" not in p]
    if made:
        st = load(data.get("session_id"))
        st["made"] = (st.get("made", []) + [p for p in made if p not in st.get("made", [])])[-5:]
        save(data.get("session_id"), st)


def unchecked(paths, inline=""):
    """The files whose words, as they are now, have no passed `research.py check`. Running the check and failing it doesn't count."""
    passed = set()
    try:
        with open(os.environ.get("RESEARCH_PASSES") or PASSES, encoding="utf-8") as f:
            for ln in f:
                passed.update(json.loads(ln).values())
    except (OSError, ValueError):
        pass
    out = []
    for p in paths:
        if os.path.isfile(p):
            with open(p, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() not in passed:
                    out.append(p)
    if inline and hashlib.sha256(inline.encode("utf-8", "replace")).hexdigest() not in passed:
        out.append("PAGE.html (this page, saved as a file)")
    return out


def hand_over(data):
    """HO1, before finished work goes to a person: read it as the owner (once), and pass the source check on the file as it is now.
    Blocks twice at most per ask, so it can't loop."""
    tool, inp = data.get("tool_name") or "", data.get("tool_input") or {}
    st = load(data.get("session_id"))
    refs = [str(a.get("ref", "")) for a in inp.get("attached_outputs") or [] if isinstance(a, dict)] if tool == "mcp__hearthbot__post_message" else []
    inline = ""
    if tool in PUBLISH:
        refs, inline = [str(x.get("path") or "") for x in inp.get("files") or [] if isinstance(x, dict)], inp.get("content") or ""
    refs = [r for r in refs if MADE.search(r) and not OURS.search(r)]
    st["made"] = st.get("made", []) + [r for r in refs if r not in st.get("made", [])]  # a Word or PDF file built by a script is only seen here
    handing = tool in PUBLISH or (data.get("hook_event_name") == "Stop" and not st.get("thread")) or bool(refs)
    if data.get("agent_id") or not handing or not (st["made"] or inline) or not os.path.exists(RESEARCH):
        return None
    times, left = int(st.get("handed") or 0), unchecked(refs if refs or inline else st["made"], inline)  # only what this call hands over
    if times > 1 or (times and not left):
        return None
    st["handed"] = times + 1
    save(data.get("session_id"), st)
    run = "python3 %s check %s" % (RESEARCH, " ".join(left))
    if times:
        return ("HO1, last time: this hasn't passed the source check as it is now: " + run + " (small jobs: add --small). Fix what it lists, or "
                "tell the owner in one line what it still misses.")
    todo = "Run " + run + " and fix what it lists until it passes (small jobs: add --small). " if left else ""
    return ("HO1: before you hand this over. " + todo + "Then read the finished work once as the owner: take out words about how it "
            "was made (judge, reviewer, draft), anything you didn't see yourself, and any note that says more than its source. Name its "
            "weakest part next to the best reference and fix it. If this wasn't work for a person to read, or it's a small job, carry on.")


def crash_note(session):
    """Rules that crashed since this session last heard about it, so a guard can't be off without anyone knowing."""
    try:
        with open(os.environ.get("HOOK_CRASH_LOG") or CRASHES, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:  # no crash yet on this machine: remember that, so the first one is news
        lines = []
    st = load(session)
    new = lines[st["crashes"]:] if "crashes" in st else []
    if st.get("crashes") != len(lines):
        st["crashes"] = len(lines)
        save(session, st)
    if not new:
        return ""
    return ("A rule hook crashed since the last message, so it did not check your calls: " + " | ".join(dict.fromkeys(x[26:] for x in new[-5:]))
            + ". Follow that rule by hand, fix the hook, and tell the owner in one line.")


def install(home=None):
    home = home or os.path.expanduser("~")
    d = os.path.join(home, ".claude")
    os.makedirs(d, exist_ok=True)
    settings, me = os.path.join(d, "settings.json"), os.path.join(d, "plan_first.py")
    cfg = {}
    if os.path.exists(settings):
        with open(settings, encoding="utf-8") as f:
            cfg = json.load(f)
    if "plan_first.py" in json.dumps(cfg):
        return "already wired in " + settings
    if os.path.abspath(__file__) != os.path.abspath(me):
        shutil.copy(os.path.abspath(__file__), me)
    entry = {"type": "command", "command": "python3 \"%s\"" % me, "timeout": 10}
    hooks = cfg.setdefault("hooks", {})
    hooks.setdefault("PreToolUse", []).append({"matcher": ".*", "hooks": [entry]})
    hooks.setdefault("UserPromptSubmit", []).append({"hooks": [entry]})
    if os.path.islink(settings):
        os.unlink(settings)
    with open(settings, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return "installed in " + settings


def show():
    text = "" if sys.stdin.isatty() else sys.stdin.read()
    return plan_gap(text) or text.strip()


def main():
    if len(sys.argv) > 1:
        print({"method": lambda: METHOD, "install": install, "show": show}.get(sys.argv[1], lambda: __doc__.split("Usage:")[1])())
        return 0
    raw = "" if sys.stdin.isatty() else sys.stdin.read()
    if not raw.strip():
        print("Usage:" + __doc__.split("Usage:")[1].rstrip())
        return 0
    if os.environ.get("PLAN_FIRST") == "off":
        return 0
    try:
        data = json.loads(raw)
        held = alone(data.get("session_id"))  # noqa: F841 (kept until exit)
        if data.get("hook_event_name") == "UserPromptSubmit":
            crashed, early = crash_note(data.get("session_id")), waiting(data)
            now = on_prompt(data.get("session_id"), data.get("prompt") or "")
            text = "\n".join(x for x in (crashed, early or now) if x)
            if text:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))
            return 0
        if data.get("hook_event_name") == "Stop":
            reason = hand_over(data)
        else:
            waiting(data)
            note_making(data)
            reason = on_tool(data) or hand_over(data)
    except Exception as e:  # never silent: shown now, and told to Claude at the next message
        line = "plan_first.py crashed, rule not running: %s: %s" % (type(e).__name__, str(e)[:200])
        print(line, file=sys.stderr)
        try:
            with open(os.environ.get("HOOK_CRASH_LOG") or CRASHES, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%dT%H:%M:%S+00:00 ", time.gmtime()) + line + "\n")
        except OSError:
            pass
        return 1
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

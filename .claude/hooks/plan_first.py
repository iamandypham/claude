#!/usr/bin/env python3
"""Rule PF1, plan first: every task and every run shows its plan, then does it in the same go.

Andy, 21 Dec 2026: "as soon as I give a task, or I want to do something, or I want to look into something, you run
that. You show me it and run it at the same time. You do this before actually taking actions." / "just show me the
plan and do it" / "in every single thread and every single run, like in code, in the project, in the repo."
Andy, 24 Dec 2026: "for the plans, I want it to be super extensive always and go into detail about exactly what it needs
to research and use as references for the highest quality result" / "come up with ideas on what to look into, how to
find it ... extensive and creative". So one full format replaced the quick, normal and big sizes. Same day: "improve the
plan creation to be more extensive, creative, and get higher quality outputs and be able to get an independent judge that
is a consultant that does its own research topic specific". So a plan compares really different options, looks at what
people post, and names its judge (.claude/skills/consultant).

  UserPromptSubmit  a new ask (or a scheduled run) puts the short method in front of Claude and opens the gate.
  PreToolUse        reading is always free. The first tool that changes something is blocked until the plan is
                    shown: a post_message in a project thread; the progress checklist (it notifies no one), the
                    `show` command below or plain text in a run or an ordinary session. Plain text is the weak
                    route: text written between tool calls can be saved as a thinking summary, so the plan is
                    lost (a scheduled run was blocked 6 times that way, 21 Dec).

The plan is never an approval step, and it never replaces a go that another rule needs. A yes, a stop, or a plain
question keeps the plan already shown. A thread another Claude
starts is gated by its opening note; later notes with no new words from a person are not. Helpers (subagents) are not gated; their parent shows the plan.
Not covered: clicks in a browser or a desktop app, n8n execute_workflow (also used for reads), and Bash beyond
git/gh/deploy writes. Code checks the plan names its
sources, questions, options, angles and references; whether they are the right ones is the consultant's job.
Self-contained, so other projects can install this one file. Fails open on its own bugs. PLAN_FIRST=off disables it.

Usage: python3 plan_first.py method    print the full method
       python3 plan_first.py show      check the plan on stdin and print it (the hook sees it)
       python3 plan_first.py install   add the hook to ~/.claude/settings.json (skips if already wired)
       (with a hook event on stdin)    run as the hook
"""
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
**References:** at least 3 numbered items. Each: name and link or path, why that one (its proof), and "Take:" exactly what \
we copy. One is a flop: say what sank it, and "Take:" what we avoid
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
The plan is not a go. Anything that already needs the owner's go (messages to leads or clients, Discord posts, \
spend, ads, deletions) still needs it: do the rest and ask for that one step."""
CONSULT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "consultant", "scripts",
                                        "consultant.py"))
JUDGE_REPO = "Start it right after the plan so its findings help the work: python3 " + CONSULT + " (no arguments = how)."
JUDGE_ALONE = ("Start one fresh helper with only the request and the fixed facts, never your plan. It does its own research "
               "(10+ sources it opened, 3+ of them social or reviews, one flop) and writes 6 pass/fail checks. Only then send "
               "it your work, to pass or fail against its checks with the evidence and a fix for each miss.")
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
MACHINE = re.compile(r"<(wake|relay|coordinator-relay|agent-message|task-notification)\b|\[SYSTEM NOTIFICATION|^\s*<system-")
# Shapes only a project thread's prompts have. The opening prompt puts a long <session-context> block before the wake.
THREAD = re.compile(r"^<(wake|relay|coordinator-relay|session-context)\b", re.M)
# A thread started by another Claude: the relay is marked as the spawn, or the opening message has no person behind it.
SPAWN = re.compile(r'<relay\b[^>]*\breason="spawn"|<message\b(?=[^>]*\bfrom="system")(?=[^>]*\brole="initiator")')
RELAY = re.compile(r"^<(coordinator-)?relay\b", re.M)
KEEP = re.compile(r"^\W*(yes|yep|yeah|yup|sure|go|ok(ay)?|approved?|do (it|all|them|that)|send (it|them|all)|ship it|apply( it| all)?"
                  r"|thanks?|thank you|perfect|great|nice|good|cool|stop|pause|hold|wait|cancel|undo|revert|roll ?back"
                  r"|turn (it|that|them) off)\b", re.I)
TASK = re.compile(r"\b(make|build|fix|change|set|add|remove|delete|publish|update|turn|switch|move|send|launch|raise|cut"
                  r"|create|put|write|draft|run|start|ship|edit|look into|look at|research|study|find|figure out|audit"
                  r"|check|plan|review|analy[sz]e|compare|test|want|need|let'?s|design|clean|organi[sz]e|do)\b", re.I)

FREE = re.compile(r"^mcp__(hearthbot|memory|Jeremy_AI[^_]*|claude-in-chrome|plugin_browser-use_browser-use|StefanBrain)__"
                  r"|^mcp__remote-devices__(?!device_commit_files|create_artifact|update_artifact)"
                  r"|^mcp__[^_].*__(submit_feedback|feedback_submit|set_user_context|claim_routine_run|send_later)$")
READ = re.compile(r"^([a-z]+-)?(public_)?(get|list|search|read|find|fetch|query|describe|preview|check|estimate|lookup)(?![a-z])", re.I)
VERB = re.compile(r"(^|[-_])(create|update|delete|send|publish|unpublish|edit|modify|append|remove|archive|restore|insert|write"
                  r"|move|merge|reply|forward|trash|upload|deploy|schedule|cancel|refund|pause|resume|activate|deactivate|add"
                  r"|set|duplicate|rename|replace|record|apply|grant|revoke|enroll|generate|operate|commit|start|fire|import"
                  r"|submit|link|unlink|batch|copy|share|verify|complete)(?=$|[-_])", re.I)
BASH_WRITE = re.compile(r"\bgit\s+(-C\s+\S+\s+)?(commit|push)\b|\bgh\s+api\b[^\n]*(-X|--method)\s*(POST|PUT|PATCH|DELETE)\b"
                        r"|\b(netlify|vercel|wrangler|firebase)\s+(deploy|publish|--prod)\b", re.I)
SCRATCH = re.compile(r"/scratchpad/|^/tmp/|/(progress|checks)\.md$")

WAIT = float(os.environ.get("PLAN_FIRST_WAIT", "3"))
START = r"^[ \t]*(?:(?:#+|>)[ \t]*)?(?:\*\*|__)?"  # a heading or bold label, not a "* bullet"
HEAD = re.compile(START + r"plan\b(?! *first)", re.I | re.M)
SECTIONS = ["goal", "options", "why", "research", "creative angles", "references", "steps", "judge", "quality checks",
            "could go wrong", "done when"]
LABEL = re.compile(START + r"(%s)\b[^:\n]{0,90}(?::|$)" % "|".join(SECTIONS), re.I | re.M)
ITEM = re.compile(r"^([ \t]*)(?:[-*\u2022][ \t]+|\d+[.)][ \t]*|\|(?![\s:|-]*$))[ \t]*\S")
# section: (how many items, what each item needs, how to say it)
ITEMS = {"options": (3, r"\w", ""),
         "research": (5, r"\?", "the question it answers, ending in \"?\""),
         "creative angles": (3, r"\bhow\b", "\"How:\" and the way to find it"),
         "references": (3, r"\btak(e|es|en|ing)\b", "\"Take:\" and what we copy from it"),
         "steps": (3, r"", "")}
# section: what must appear somewhere in it, and how to say it
WITHIN = {"options": [(r"\bunusual\b", "one marked \"Unusual:\""), (r"\b(picked|pick|my pick)\W{0,3}:", "a last line \"Picked:\"")],
          "research": [(r"reddit|\bx\.com|\bx\b(?=[ ,.:]*(\(|posts?|search|threads?|and\b|,|tiktok|youtube))|twitter|tik ?tok|youtube|instagram"
                        r"|linkedin|facebook|threads|discord|forum|comments?|reviews?|github issues?|stack ?overflow|hacker news|quora|virlo",
                        "one place where real people talk about it (Reddit, X, TikTok, YouTube, reviews, comments, forums)")],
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


def on_prompt(session, prompt):
    st = load(session)
    run = ROUTINE_MARK in prompt
    new = [(i, t) for i, t in asks(prompt) if not i or i not in st.get("seen", [])]
    st["seen"] = (st.get("seen", []) + [i for i, _ in new if i])[-200:]
    st["thread"] = st.get("thread", False) or (not run and bool(THREAD.search(prompt)))
    first = "need" not in st
    spawned = first and bool(THREAD.search(prompt)) and bool(SPAWN.search(prompt) or RELAY.search(prompt))
    fresh = [t for _, t in new if first or (TASK.search(t) and not KEEP.match(t))]
    if run or fresh or spawned:
        st["need"] = True
        st.pop("gap", None)
    save(session, st)
    if not (run or fresh or spawned):
        return ""
    me = os.path.abspath(__file__)
    return SHORT.format(me=me, judge=JUDGE_REPO if os.path.exists(CONSULT) else JUDGE_ALONE, where=WHERE_THREAD if st["thread"] else WHERE_TEXT.format(show=SHOW.format(me=me)))


def changes_something(tool, inp):
    if tool == "Bash":
        # quoted heredoc bodies are data being written to a file, not commands
        return bool(BASH_WRITE.search(re.sub(r"<<-?\s*'(\w+)'.*?\n\1\b", "", inp.get("command") or "", flags=re.S)))
    if tool in ("Edit", "Write", "NotebookEdit"):
        return not SCRATCH.search(inp.get("file_path") or inp.get("notebook_path") or "")
    if tool == "mcp__GoHighLevel__execute_operation":
        return bool(re.search(r"create|update|delete|send|publish|upsert|add|remove|\b(post|put|patch)\b", json.dumps(inp), re.I))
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
            c = m.get("content")
            blocks = c if isinstance(c, list) else [{"type": "text", "text": c or ""}]
            text = "\n".join(b.get("text") or "" for b in blocks if isinstance(b, dict) and b.get("type") == "text")
            if o.get("type") == "assistant":
                out.append(text)
            elif ROUTINE_MARK in text or any(TASK.search(t) and not KEEP.match(t) for _, t in asks(text)):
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


def on_tool(data):
    session, tool, inp = data.get("session_id"), data.get("tool_name") or "", data.get("tool_input") or {}
    if data.get("agent_id"):
        return None
    st = load(session)
    if not st.get("need"):
        return None
    shown = plan_in_call(tool, inp, st.get("thread"))
    if shown is not None and plan_gap(shown) is None:
        st["need"] = False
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
        said = said_since_ask(data.get("transcript_path"))
        if said is None:  # nothing to read, so nothing to judge
            return None
        gap = plan_gap(said)
        # The text written just before this call can reach the transcript a moment late (seen live, 21 Dec).
        end = time.monotonic() + WAIT
        while gap and time.monotonic() < end:
            time.sleep(0.2)
            gap = plan_gap(said_since_ask(data.get("transcript_path")) or "")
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
        if data.get("hook_event_name") == "UserPromptSubmit":
            text = on_prompt(data.get("session_id"), data.get("prompt") or "")
            if text:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))
            return 0
        reason = on_tool(data)
    except Exception:
        return 0
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

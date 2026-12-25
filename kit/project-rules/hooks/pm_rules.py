#!/usr/bin/env python3
"""PreToolUse hook: project-management rules a Claude project thread can't skip.

Generic version of the rules hook built for one project (Dec 2026). Every rule blocks the tool
call (exit 2, reason on stderr) and says what to do instead. Project-specific names, ids and
tools live in pm_rules.json next to this file (or the path in PM_RULES_CONFIG); see README.md.

  P2  A thread doesn't schedule its own later check (send_later): hand it to the coordinator.
      A person's own ask ("remind me at 3") still works: initiation human_request/human_schedule.
  P2b Even then, the session must be under bind_limit tokens (read with get_session first);
      over it, use a fresh-session scheduled task.
  P3  Scheduled tasks (create_trigger) start a fresh session per fire, and the prompt carries
      the routine guard step (routine_guard) when one is configured.
  P5  A thread resolves only after its archive report went to the coordinator, with
      "Lessons:" and "Board:" lines. Scheduled routine runs skip the report.
  K1  A session that wrote to the knowledge base logs it: a change-log row
      ("YYYY-MM-DD · what · why · source") before it resolves.
  K2  A message saying something is missing / not live / never ran / at zero names the check
      behind it ("checked ...", read-back, execution id) or says "unchecked".
  K3  Find before you write: no new KB page before a KB search this session.
  A1  Outbound texts/emails (send_tools) only in a session where a person wrote (the system note that starts a
      thread and text quoted in tool output don't count).
  C1  git commit runs check_script first; a failing check blocks the commit.
  D1  Cards (decision/widget) get handed to the coordinator on a "Cards:" line before the thread
      resolves; the coordinator can't end its turn with a handed-over card unresolved.
  W1  The last post before resolving says "resolving" or names the open item.
  W2  A post that promised "I check again at 6:05 PM" gets its result posted, even "no change".
  G*  Gates from config: a write tool matching `write` is blocked until a tool matching `read`
      ran this session (e.g. "check tracking before publishing a funnel", "read the pixel before
      loading ads").
  B*  Banned phrases from config: outgoing messages (thread posts, cards, send_tools) may not match `regex`.

Fails open on its own errors: a bug here must never freeze every thread.
"""
import json
import os
import re
import shlex
import subprocess
import sys

DEFAULTS = {
    "owner": "the owner",
    "routine_mark": "one scheduled run of the routine",
    "thread_mark": "You are a Thread Session",
    "bind_limit": 150000,
    "routine_guard": "",
    "check_script": "tools/check.sh",
    "kb": {
        "write_tools": [],
        "log_tool": "",
        "log_field": "sliteml",
        "log_row": r"^\s*20\d\d-\d\d-\d\d\s*·",
        "create_tool": "",
        "create_exempt_title": "",
        "search_tools": [],
    },
    "send_tools": r"^mcp__(Gmail__(send_message|reply|forward))$",
    "gates": [],
    "banned_phrases": [],
}

H = "mcp__hearthbot__"
MSG_TOOLS = {H + "post_message", H + "edit_message", H + "message_coordinator", H + "message_thread",
             H + "request_decision", H + "update_progress_checklist"}
CARD_TOOLS = {H + "request_decision", H + "post_widget"}
TURN_END = {H + "no_reply_needed"}
RESOLVE = H + "set_thread_resolved"
NEG_CLAIM = re.compile(
    r"\b(not (yet )?(created|recorded|connected|live|sent|running)|never (recorded|ran|sent|created|fired)"
    r"|(0|zero|no) (bookings?|leads?(?! (names?|details?|magnets?|forms?))|sales(?! pitch)|events?|results?)\b|at (zero|0)\b(?![:.]\d| sec)|(is|are|was|were|still) missing\b"
    r"|(?<!\bI )(?<!\bwe )(hasn'?t|haven'?t|has not|have not) (yet )?(been )?(created|recorded|connected|sent|run|fired|published|posted|synced)"
    r"|(?<!\bI )(?<!\bwe )(didn'?t|did not) (run|fire|send|sync|record|create|connect|post|publish)\b"
    r"|(doesn'?t|does not|isn'?t|is not|wasn'?t|was not) (send|sending|sent|live|connected|running|created))", re.I)
CHECK_NAMED = re.compile(r"checked|unchecked|read-?back|verified|exec(ution)?\s*(id\s*)?#?\d|\bper (the )?(live|api)", re.I)
CARDS_LINE = re.compile(r"Cards?:[\s*`-]*((?:cmsg_[A-Za-z0-9]+[\s,;/*`\u2013\u2014-]*(?:and[\s*`]+)?)+)")
CMSG = re.compile(r"cmsg_[A-Za-z0-9]+")
PRINCIPAL_MSG = re.compile(r'<message(?![^>]*\bfrom="system")[^>]*\btrust="principal"[^>]*>|<cited\b[^>]*\bauthor="user"[^>]*>')
RELAY = re.compile(r"<relay\b.*?</relay>", re.S)
USED = re.compile(r'"used_tokens"\s*:\s*(\d+)')
WRAP = re.compile(r"\bresolving\b|\bopen item\b|\bstill open\b|\bopen:\s|\bone open\b|\bwaiting on you\b|\bneeds you\b", re.I)
CLOCK = r"\s*~?\s*\d{1,2}(:\d\d)?\s*([ap]\.?m|et)\b"
PROMISE = re.compile(
    r"\b(i|we)(\s+will|'ll|\s+am going to)?\s+(re-?)?(check|look|read)"
    r"(\s+(?!(was|were|is|are|had|has|did|said|says|forward|good|like)\b)[\w'-]+){0,5}?\s*(\b(at|around|about|by)|~)(\s+(about|around|roughly))?" + CLOCK
    + r"|\bnext check\b.{0,20}\b\d{1,2}(:\d\d)?\s*([ap]\.?m|et)\b"
    r"|\bcheck(ing)?[- ]in (at|around|about|~)" + CLOCK, re.I)


def load_config(path=None):
    cfg = json.loads(json.dumps(DEFAULTS))
    path = path or os.environ.get("PM_RULES_CONFIG") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "pm_rules.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            user = json.load(f)
        kb = dict(cfg["kb"], **user.get("kb", {}))
        cfg.update(user)
        cfg["kb"] = kb
    return cfg


def read(path):
    if not path or not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def rows(path):
    for line in read(path).split("\n"):
        try:
            yield json.loads(line)
        except ValueError:
            continue


def walk(path, fn):
    for obj in rows(path):
        stack = [obj]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                fn(x)
                stack.extend(x.values())
            elif isinstance(x, list):
                stack.extend(x)


def transcript(path):
    """(tool_uses, raw_text) for this session so far."""
    uses, results = [], {}

    def fn(x):
        if x.get("type") == "tool_use" and "name" in x:
            uses.append((x["name"], x.get("input") or {}, x.get("id")))
        elif x.get("type") == "tool_result":
            results[x.get("tool_use_id")] = x
    walk(path, fn)
    return [(n, i) for n, i, t in uses if went_through(n, results.get(t))], read(path).replace('\\"', '"')


def results_of(path, match):
    """Tool-result text for tool uses where match(name, input) is true, in order."""
    ids, out = set(), []

    def fn(x):
        if x.get("type") == "tool_use" and match(x.get("name"), x.get("input") or {}):
            ids.add(x.get("id"))
        elif x.get("type") == "tool_result" and x.get("tool_use_id") in ids:
            out.append(json.dumps(x.get("content")))
    walk(path, fn)
    return out


def card_ids(path):
    ids = []
    for r in results_of(path, lambda n, i: n in CARD_TOOLS):
        ids += [m for m in CMSG.findall(r) if m not in ids]
    return ids


def own_usage(path):
    last = None
    for r in results_of(path, lambda n, i: n == "mcp__claude-code-remote__get_session" and not i.get("session_id")):
        m = USED.search(r.replace('\\"', '"'))
        if m:
            last = int(m.group(1))
    return last


def went_through(name, result):
    """False when a call was refused or failed, so nothing counts as done. Bash that exited non-zero still ran."""
    if not (result or {}).get("is_error"):
        return True
    return name == "Bash" and "Exit code" in json.dumps(result.get("content"))[:45]


def turn_uses(path):
    """Tool uses since the latest wake (a new user turn), or None if unknown."""
    if not path or not os.path.exists(path):
        return None
    turn, results = [], {}
    for obj in rows(path):
        msg = obj.get("message") if isinstance(obj, dict) else None
        if obj.get("type") == "user" and isinstance(msg, dict):
            c = msg.get("content")
            answers = [b for b in c if isinstance(b, dict) and b.get("type") == "tool_result"] if isinstance(c, list) else []
            results.update((b.get("tool_use_id"), b) for b in answers)
            if not answers and "<wake " in json.dumps(c):
                turn = []
        elif obj.get("type") == "assistant" and isinstance(msg, dict):
            turn += [(b.get("name"), b.get("input") or {}, b.get("id")) for b in msg.get("content") or []
                     if isinstance(b, dict) and b.get("type") == "tool_use"]
    return [(n, i) for n, i, t in turn if went_through(n, results.get(t))]


def person_wrote(path):
    """True when a wake (a user turn, not a tool result) holds a person's message."""
    for obj in rows(path):
        msg = obj.get("message") if isinstance(obj, dict) and obj.get("type") == "user" else None
        c = msg.get("content") if isinstance(msg, dict) else None
        for b in c if isinstance(c, list) else [{"type": "text", "text": c}]:
            if isinstance(b, dict) and b.get("type") == "text" and "<wake " in (b.get("text") or "") and PRINCIPAL_MSG.search(b["text"]):
                return True
    return False


def history_path(data):
    """The transcript if it has messages, else session_log.py's log: some cloud sessions write no messages to transcript_path."""
    path = data.get("transcript_path")
    if re.search('"message"|"tool_use"', read(path)):
        return path
    try:
        from session_log import session_log_path
    except ImportError:  # installed before the kit shipped session_log.py
        return path
    log = session_log_path(data.get("session_id"))
    return log if os.path.exists(log) else path


def posts(uses):
    return [i.get("text") or "" for n, i in uses if n == H + "post_message"]


def self_resolve(tool, inp):
    return tool == RESOLVE and inp.get("resolved") is True and not inp.get("thread_id")


def d1(tool, inp, uses, text, cards, cfg):
    thread = cfg["thread_mark"] in text or cfg["routine_mark"] in text
    if thread and self_resolve(tool, inp):
        sent = " ".join(i.get("text") or "" for n, i in uses if n == H + "message_coordinator")
        handed = {c for m in CARDS_LINE.finditer(sent) for c in CMSG.findall(m.group(1))}
        missing = [c for c in cards if c not in handed]
        if missing:
            return ("D1: your cards also sit in the project chat and only the coordinator can resolve them. "
                    "Put them on a \"Cards:\" line in your message to the coordinator: Cards: "
                    + ", ".join(missing) + ". Then resolve.")
    if not thread and (tool in TURN_END or (tool == H + "post_message" and inp.get("last_message"))):
        own = " ".join(json.dumps(i) for n, i in uses if n in (H + "message_coordinator", H + "message_thread"))
        relayed = re.sub(r"\\+n", "\n", " ".join(RELAY.findall(text)))  # text is raw JSON: line breaks are still escaped
        asked = []
        for m in CARDS_LINE.finditer(relayed):
            asked += [c for c in CMSG.findall(m.group(1)) if c not in asked and c not in own]
        done = {i.get("thread_id") for n, i in uses if n == RESOLVE and i.get("resolved") is True}
        left = [c for c in asked if c not in done]
        if left:
            return ("D1: a thread handed over cards to resolve. Call set_thread_resolved resolved=true "
                    "thread_id=<id> for each: " + ", ".join(left) + ". Then end the turn.")
    return None


def gates(tool, inp, uses, cfg):
    for g in cfg.get("gates") or []:
        if not re.search(g["write"], tool):
            continue
        if g.get("input") and not re.search(g["input"], json.dumps(inp), re.I):
            continue
        if not any(re.search(g["read"], n) for n, _ in uses):
            return f"{g.get('id', 'G')}: {g['message']}"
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


def check(tool, inp, uses, text, cfg=None, run=subprocess.run, cwd=".", cards=(), turn=None, usage=None, person=False):
    """Return a block reason, or None to allow."""
    cfg = cfg or load_config()
    kb = cfg["kb"]
    routine = cfg["routine_mark"] in text
    owner = cfg["owner"]

    r = gates(tool, inp, uses, cfg) or d1(tool, inp, uses, text, list(cards), cfg)
    if r:
        return r

    if self_resolve(tool, inp):
        p = posts(uses)
        if p and not WRAP.search(p[-1]):
            return (f"W1: {owner} shouldn't have to ask \"good to resolve?\". Post a wrap-up that ends with "
                    "\"Nothing needed, resolving.\" or names the one open item, then resolve.")

    if tool in TURN_END and turn is not None:
        prior = uses[:len(uses) - len(turn)] if turn else uses
        p = posts(prior)
        last = p[-1].replace("\u2019", "'") if p else ""
        worked = any(not (n or "").startswith(H) for n, _ in turn)
        if PROMISE.search(last) and worked and not posts(turn):
            return ("W2: your last post promised a check at a set time (\"" + PROMISE.search(last).group(0)
                    + "\"). Post the result now in one line, even if nothing changed, then end the turn.")

    if tool == "mcp__claude-code-remote__send_later":
        if inp.get("initiation") in ("human_request", "human_schedule"):
            if usage is not None and usage < cfg["bind_limit"]:
                return None
            return (f"P2b: a reminder bound to this session needs it under {cfg['bind_limit']:,} tokens. Call "
                    "get_session (no session_id) first" + ("" if usage is None else f"; it is at {usage:,}")
                    + ". Over the limit, use create_trigger with create_new_session_on_fire true and a "
                    "self-contained prompt, and say where the check went.")
        return ("P2: a thread doesn't schedule its own later check. Hand it to the coordinator with "
                "message_coordinator (what, when, how), then resolve. Use send_later only when a person "
                "asked for that reminder (initiation human_request).")

    if tool == "mcp__claude-code-remote__create_trigger":
        if not inp.get("create_new_session_on_fire"):
            return "P3: scheduled tasks start a fresh session each fire (create_new_session_on_fire true)."
        guard = cfg.get("routine_guard")
        if guard and guard not in (inp.get("prompt") or ""):
            return f"P3: the prompt needs the routine guard step first (\"{guard}\")."
        return None

    if tool == RESOLVE and inp.get("resolved") is True:
        row = re.compile(kb["log_row"])
        wrote = [i for n, i in uses if n in kb["write_tools"]]
        logged = any(n == kb["log_tool"] and row.match(i.get(kb["log_field"]) or "") for n, i in uses)
        if wrote and any(not row.match(i.get(kb["log_field"]) or "") for i in wrote) and not logged:
            return ("K1: this session changed the knowledge base but wrote no change-log row. Add one: "
                    "'YYYY-MM-DD · what changed (ids) · why · source/approval'. Then resolve.")
        if routine or inp.get("thread_id"):
            return None
        reports = [json.dumps(i) for n, i in uses if n == H + "message_coordinator"]
        if not any("Lessons:" in x and "Board:" in x for x in reports):
            return ("P5: before resolving, send the coordinator the archive report (message_coordinator): what "
                    "was asked; what changed (ids, rollback); what was tested + evidence or 'not yet tested'; "
                    "what's open/handed over; where it's recorded; plus 'Lessons: <n>|none' and "
                    "'Board: closed/updated|none'.")
        return None

    if kb["create_tool"] and kb["search_tools"] and tool == kb["create_tool"]:
        if kb["create_exempt_title"] and (inp.get("title") or "").startswith(kb["create_exempt_title"]):
            return None
        if not any(n in kb["search_tools"] for n, _ in uses):
            return ("K3: find before you write. Search the knowledge base for this topic first and build on "
                    "the page it finds; create a new page only when none exists.")
        return None

    send = cfg["send_tools"] and re.search(cfg["send_tools"], tool)
    if send and not person:
        return ("A1: no person wrote in this session, so nothing goes out to a lead, client or customer from "
                "here. Draft it and ask for the go in the project chat.")

    if send or tool in MSG_TOOLS | CARD_TOOLS:
        blob = json.dumps(inp, ensure_ascii=False)
        for b in cfg.get("banned_phrases") or []:
            m = re.search(b["regex"], blob, re.I)
            if m:
                return f"{b.get('id', 'B')}: \"{m.group(0)}\": {b['message']}"

    if tool in (H + "post_message", H + "edit_message"):
        msg = (inp.get("text") or "").replace("\u2019", "'")
        m = NEG_CLAIM.search(msg)
        if m and not CHECK_NAMED.search(msg):
            return (f"K2: the message says \"{m.group(0)}\" without naming the check behind it. Read the live "
                    "state first and name it (\"checked ...\", read-back, execution id), or write "
                    "\"unchecked\" in that sentence.")
        return None

    commit = GIT_COMMIT.search(inp.get("command") or "") if tool == "Bash" else None
    if commit:
        repo = commit_repo(inp["command"], commit, cwd)
        script = os.path.join(repo, cfg["check_script"])
        if not os.path.exists(script):
            return None
        r = run(["sh", script], cwd=repo, capture_output=True, text=True, timeout=280)
        if r.returncode != 0:
            tail = (r.stdout + r.stderr).strip().splitlines()[-15:]
            return f"C1: {cfg['check_script']} failed; fix it before committing.\n" + "\n".join(tail)
    return None


def main():
    if sys.stdin.isatty():
        print(__doc__)
        print("usage: Claude Code runs this as a PreToolUse hook (JSON on stdin). See README.md.")
        return 0
    try:
        data = json.load(sys.stdin)
        path = history_path(data)
        tool = data.get("tool_name", "")
        uses, text = transcript(path)
        reason = check(tool, data.get("tool_input") or {}, uses, text, cwd=data.get("cwd") or ".",
                       person=person_wrote(path),
                       cards=card_ids(path) if tool == RESOLVE else (),
                       turn=turn_uses(path) if tool in TURN_END else None,
                       usage=own_usage(path) if tool == "mcp__claude-code-remote__send_later" else None)
    except Exception as e:  # our own bugs don't block, but they are said
        print("pm_rules.py crashed, rules not checked: %s: %s" % (type(e).__name__, str(e)[:200]), file=sys.stderr)
        return 1
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

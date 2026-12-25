#!/usr/bin/env python3
"""Rules MR1, EX1, KY1, KY2 for project_rules.py (dreaming 265-268; Andy 23 Dec 2026, 10:11 AM ET: "do all").

  MR1 Meta rejection (265). Creating a Meta ad, creative or copy (n8n code, Bash, Higgsfield) is blocked while the ad account's
      newest rejection in meta_reject.py's log has no line-by-line policy check dated after it. A session that read
      DISAPPROVED must log it, or run `meta_reject.py status`, before it makes an ad. Limits: a permanent builder made
      in another session is only recognised once this session has read it, and switching an existing ad back on isn't covered.
  EX1 Real examples first (266). A request_decision card asking to approve, send or switch on emails or ad copy names
      3+ real examples and Jeremy's verdict; an email card also has the inbox test with at least 80% in Primary.
      Wording: "Examples: a, b, c. Jeremy: approved. Inbox: Primary 5 of 5."
  KY1 Keys stay out of logs (267). Reads of the key columns of the client registry tab (sheet known here only by its
      hash: this repo is public and the sheet opens by link), and full run output of n8n flows that carry client keys,
      are blocked. key_peek.py shows one cell's length and first 4 characters.
  KY2 Who handles a key or sign-in (268). A card option to create a key, paste a token or sign in names OpenClaw
      (default) or the person ("you") as the one doing it, never Claude.
Tests: test_guard_rules.py.
"""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crash  # noqa: E402

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "house-rules", "scripts")
N8N = r"^mcp__n8n(-[0-9a-f]+)?__"

# --- MR1
NODE_SPLIT = re.compile(r"node\(\{|\"parameters\"\s*:")
AD_CREATE_EDGE = re.compile(r"(?:/|\bedge[\"']?\s*:\s*[\"'])(?:ads|adcreatives|copies)/?(?=[\"'`\s\\]|$|\?(?!fields|limit|effective_status|filtering))")
AD_EDGE_QUERY = re.compile(r"/(?:ads|adcreatives|copies)/?\?")  # any query: only for a part that is one POST call
META_CTX = re.compile(r"graph\.facebook|facebookGraphApi|httpRequestMethod|\bact_")
POST = re.compile(r"method[\"']?\s*:\s*[\"']POST", re.I)
DYNAMIC = re.compile(r"\b(?:url|edge|node)[\"']?\s*:\s*[\"'`]?=?[^\n,]{0,120}?(?:\{\{|\$\{|[\"'`]\s*\+)")
AD_BODY = re.compile(r"\badcreatives\b|/copies\b|\bcreative_id\b|\bobject_story_spec\b")
CURL_POST = re.compile(r"\s-\w*X\s*[\"']?POST|--(?:request|method)[=\s]+[\"']?POST|\s-[dF](?:\s|[\"']?(?:[\w\[\]]+=|[@{]))|--(?:data|json|form\b|post-)|\.post\(|request\(\s*[\"']POST"
                       r"|\bmethod[\"']?\s*[:=]\s*[\"'`]POST|Request\([^)]{0,300}\bdata=")
CURL_GET = re.compile(r"\s(?:-\w*G|--get)\b")
HEREDOC = re.compile(r"^(?P<line>[^\n]*?(?<!<)<<-?\s*[\"']?(?P<tag>\w+)[\"']?(?P<rest>[^\n]*))\n.*?^\s*(?P=tag)\s*$", re.M | re.S)
INTERPRETER = r"(?:^|[\s;|&(])(?:\S*/)?(?:python[\d.]*|node|bash|sh|zsh|deno|bun|ruby|perl|php|source|uv run)(?=\s|$)"
N8N_WRITE = re.compile(N8N + r"(create_workflow_from_code|update_workflow)$")
N8N_START = re.compile(N8N + r"(test_workflow|execute_workflow|publish_workflow)$")
N8N_READ = re.compile(N8N + r"(get_workflow_details|get_workflow_version)$")
HIGGS_AD = re.compile(r"\b(create|launch|upload|duplicate|publish)", re.I)
STATUS_ONLY = re.compile(r"PAUSED|daily_budget|lifetime_budget")
TIDY_OPS = {"removenode", "removeconnection", "renamenode", "setnodeposition", "setworkflowmetadata", "updatenotes"}
PARTIAL = re.compile(r"\.\.\.\[cut\]|persisted-output|saved to|exceeds maximum", re.I)  # a flow too long to be shown whole
REJECT_CMD = re.compile(r"meta_reject\.py[\"']?\s+(log|status)\b")


def runnable(cmd):
    """The command without heredoc text that nothing runs: a file it only writes, a commit message."""
    def keep(m):
        fed = re.split(r"&&|\|\||;", m.group("line")[:m.start("rest") - m.start()])[-1] + re.split(r"&&|\|\||;", m.group("rest"))[0]
        files = re.findall(r">\s*[\"']?([^\s\"'<>|;&]+)|\btee\s+(?:-a\s+)?[\"']?([^\s\"'<>|;&]+)", fed)
        names = "|".join(re.escape(os.path.basename(a or b)) for a, b in files)
        later = m.group("rest") + cmd[m.end():]
        ran = names and re.search(INTERPRETER + r"\s+(?:-\w+\s+)*[\"']?(?:\S*/)?(?:%s)\b|(?:^|[;&|])\s*\S*/(?:%s)\b" % (names, names), later, re.M)
        return m.group(0) if ran or re.search(INTERPRETER, fed) else m.group("line")
    return HEREDOC.sub(keep, cmd)


def shell_ad(cmd):
    """The shell command POSTs to an ads / adcreatives / copies edge. curl -G sends its -d fields as a read."""
    if "graph.facebook" not in cmd:
        return False
    parts = [re.sub(r"\s(?:-d|--data[\w-]*)(?=[\s=\"'])", " ", p) if p.startswith("curl") and CURL_GET.search(p) else p
             for p in re.split(r"(?=\bcurl\s)", runnable(cmd))]
    whole = "".join(parts)
    return bool(AD_CREATE_EDGE.search(whole) and CURL_POST.search(whole)) or any(
        p.startswith("curl") and AD_EDGE_QUERY.search(p) and CURL_POST.search(p) for p in parts)


def ad_code(blob):
    """The code makes a Meta ad: one node POSTs to an ads / adcreatives / copies edge, or a POST node takes its address from
    another node while the flow carries an ad's content. GET readers and pauses don't count."""
    parts = NODE_SPLIT.split(blob)
    return any((AD_CREATE_EDGE.search(c) or ("jsCode" not in c and AD_EDGE_QUERY.search(c))) and POST.search(c) and META_CTX.search(c) for c in parts) or (
        bool(AD_BODY.search(blob)) and any(
            POST.search(c) and META_CTX.search(c) and DYNAMIC.search(c)
            and not (STATUS_ONLY.search(c) and not re.search(r"creative|adset_id|object_story", c)) for c in parts))


def unquote(blob):
    return blob.replace('\\\\"', '"').replace('\\"', '"')


def tidy_only(inp):
    """Every edit removes, renames, moves or disables something, so the change can't start an ad."""
    ops = inp.get("operations")
    return isinstance(ops, list) and bool(ops) and all(isinstance(o, dict) and (
        str(o.get("type")).lower() in TIDY_OPS or (str(o.get("type")).lower() == "setnodedisabled" and o.get("disabled") is not False)) for o in ops)


def ad_create_blob(tool, inp, known=None):
    """The text of the ad this call would create or start, or None. known: {workflow id: its code seen in this session}."""
    blob = unquote(json.dumps(inp, ensure_ascii=False))
    if tool == "Bash":
        cmd = inp.get("command") or ""
        return cmd if shell_ad(cmd) else None
    if tool == "mcp__Higgsfield__meta_ads_write":
        card, action = str(inp.get("card") or ""), str(inp.get("action") or "")
        return blob if re.search(r"(^|_)(ads?|(ad)?creatives?)$", card, re.I) and HIGGS_AD.search(action) else None
    if N8N_WRITE.match(tool) or N8N_START.match(tool):
        if N8N_WRITE.match(tool) and tidy_only(inp):
            return None
        code = (known or {}).get(str(inp.get("workflowId") or ""), "")
        both = blob + "\n" + code
        return both if ad_code(blob) or (code and ad_code(code)) else None
    return None


def unlogged(uses, text):
    """The session read a DISAPPROVED ad after its last meta_reject.py log or status."""
    if "DISAPPROVED" not in text:
        return False
    if not any(n == "Bash" and REJECT_CMD.search(i.get("command") or "") for n, i in uses):
        return True
    read = done = -1
    for n, row in enumerate(text.split("\n")):
        if '"tool_use"' in row:
            done = n if REJECT_CMD.search(row) else done
        elif '"tool_result"' in row and "DISAPPROVED" in row and "MR1:" not in row:
            read = n
    return -1 < done < read


def mr1(tool, inp, uses, text="", known=None, store=None):
    blob = ad_create_blob(tool, inp, known)
    if blob is None:
        return None
    if unlogged(uses, text or ""):
        return ("MR1: this session read a DISAPPROVED ad. Before making another ad, record each new rejection with "
                "`python3 .claude/skills/house-rules/scripts/meta_reject.py log act_<id> <ad id> <policy or unknown>`, or run "
                "`meta_reject.py status` if it is already recorded.")
    sys.path.insert(0, SCRIPTS)
    import meta_reject
    try:
        open_ = meta_reject.open_rejections(store)
    except OSError as e:
        return f"MR1: the Meta rejection log can't be read ({e}), so nobody knows if this account has an unchecked rejection. Get it readable, then repeat the call."
    hit = [a for a in open_ if a in blob]
    if not hit and open_ and not re.search(r"act_\d{6,}", blob):
        return ("MR1: this makes a Meta ad but doesn't name the ad account, and these accounts have a rejection with no policy "
                f"check: {', '.join('act_' + a for a in open_)}. Put the account id (act_...) in the code or a note (Higgsfield: in \"context\") and try again.")
    if not hit:
        return None
    r = open_[hit[0]]
    return (f"MR1: Meta rejected ad {r['ad_id']} on act_{hit[0]} at {r['at']} (policy: {r.get('policy')}) and the next version has "
            "not been checked since. Read the policy page Meta named, list every spoken line, on-screen line and post text line "
            f"with pass or cut and why, then run `meta_reject.py check act_{hit[0]} CHECK.json` (usage: run it with no arguments). "
            "This is a check, not a go: loading a client ad still needs Andy's.")


# --- EX1 / KY2: decision cards
CARD = "mcp__hearthbot__request_decision"
AD_COPY = r"(\bheadlines?\b[^?]{0,20}\bads?\b|\bads?\b[^.?]{0,20}\b(copy|texts?|scripts?|headlines?)\b|\bad ?copy\b|\b(these|two|three|four|five|\d+)\b[^.?]{0,15}\bheadlines\b)"
MAIL_SET = (r"(\be-?mails\b(?! (address|account|provider|setting)s?\b)|\bnewsletters?\b|\b(e-?mail|welcome|nurture|follow-?up|onboarding"
            r"|checkout|abandoned[- ]c\w+) (sequence|series|campaign|broadcast|blast)s?\b)")
MAIL_ONE = (r"\be-?mail\b(?! (address|account|provider|setting|notification|alert|tool|app|software|domain|inbox|list|test|login|when|if|once|tracking|capture|opt-?in|popup|form|field|signature"
            r"|every|sender|service|plan)s?\b)")
TURN_ON = (r"\b(approve|turn(ing)? on|switch(ing)? on|activate|launch|publish|schedule|enable|release|go live with|put live)\b")
EX1_COPY = re.compile(TURN_ON[:-3] + r"|send|use|load)\b[^?]{0,80}?" + AD_COPY, re.I)
EX1_MAIL = re.compile(TURN_ON + r"[^?]{0,80}?(" + MAIL_SET + "|" + MAIL_ONE + r")|\bsend\b[^?]{0,60}?(" + MAIL_SET + "|" + MAIL_ONE
                      + r"[^?]{0,40}\bto (all|the \d|\d|our (list|leads)|the (list|leads)|leads))|\bturn\b[^?]{0,60}?" + MAIL_SET
                      + r"[^?]{0,20}\bon\b|" + MAIL_SET + r"[^?]{0,40}\b(go live|go out|be sent)\b", re.I)
EX1_NOT = re.compile(r"\bcopy of\b|\brepl(y|ies)\b|\b(by|via|per) e-?mail\b|\binbox test\b"
                     r"|\bsend (me|us|you)\b|\btool for\b|\band e-?mail\b", re.I)
EX1_OFF = re.compile(r"\bturn(ing)? off\b|\bpause\b|\bstop\b", re.I)
EXAMPLES = re.compile(r"\bexamples?\b[^:\n]{0,30}:\s*", re.I)
NOT_DONE = re.compile(r"\b(none|not done|skipped|n/?a|tbd|pending|not yet|to do)\b", re.I)
JEREMY = re.compile(r"\bJeremy\b[^.\n?]{0,60}?(approv|reject|pass|fail|scored?|said|says|verdict:|\bno\b|\byes\b|\d+ ?(/|of|out of) ?10)"
                    r"|\bapproved by Jeremy\b", re.I)
JEREMY_NOT = re.compile(r"\bJeremy\b[^.\n?]{0,30}\b(not(?! approv)|has not|hasn't|hasn\u2019t|not approved yet|pending|waiting|no answer|no reply|unasked|skipped|tbd)\b", re.I)
JEREMY_DID = re.compile(r"Jeremy\b[^.\n]{0,20}((?<!not )(?<!not yet )(?<!n't )(?<!n\u2019t )(approved|rejected)|\d(\.\d+)? ?(/|of|out of) ?10)", re.I)
PRIMARY = re.compile(r"(?<!not )(?<!not in )\bPrimary\b[^.,;\n\d]{0,25}(\d+)\s*(?:of|/|out of)\s*(\d+)"
                     r"|(\d+)\s*(?:of|/|out of)\s*(\d+)\s+(?:landed |went |are |were )?(?:in|into|to) (?:the )?Primary\b", re.I)
OLD_TEST = re.compile(r"\b(before|old(er)?|first (version|test)|earlier|previous(ly)?)\b", re.I)


def card_text(inp):
    parts = [inp.get("question"), inp.get("context"), inp.get("see_more"), inp.get("reason"), inp.get("widget_code")]
    for o in options(inp):
        parts += option_parts(o)
    return "\n".join(str(p) for p in parts if p)


def options(inp):
    o = inp.get("options")
    if isinstance(o, str):
        try:
            o = json.loads(o)
        except ValueError:
            o = []
    return [x for x in o if isinstance(x, dict)] if isinstance(o, list) else []


def option_parts(o):
    return [o.get("label"), o.get("consequence")] + [n.get("text") for n in (o["notes"] if isinstance(o.get("notes"), list) else []) if isinstance(n, dict)]


def turned_on(q):
    """The question without its turn-off, pause or stop part; "the new ones" there means what that part named."""
    parts = re.split(r"\band\b|\bthen\b|[,;.]", q)
    off = " ".join(p for p in parts if EX1_OFF.search(p))
    if not off:
        return q
    noun = re.search(MAIL_SET + "|" + AD_COPY, off, re.I)
    rest = " , ".join(p for p in parts if not EX1_OFF.search(p))
    return re.sub(r"\bones?\b", noun.group(0), rest) if noun else rest


def ex1(tool, inp):
    q = turned_on(str(inp.get("question") or ""))
    if tool != CARD or EX1_NOT.search(q):
        return None
    mail = EX1_MAIL.search(q)
    if not mail and not EX1_COPY.search(q):
        return None
    text = card_text(inp)
    plain, most = re.sub(r"\]\([^)]*\)", "]", text), 0  # a link's address holds dots and commas
    for m in EXAMPLES.finditer(plain):
        listed = re.split(r"\bJeremy\b|\bInbox\b|\n\s*\n", plain[m.end():])[0]
        if "\n" in listed and not re.match(r"\s*[-*\u2022\d]", listed):  # one line, or a bulleted list
            listed = listed.split("\n")[0]
        most = max(most, sum(bool(re.search(r"\w{2}", x)) and not NOT_DONE.search(x) for x in re.split(r",|;|\n|\band\b", listed)))
    missing = []
    if most < 3:
        missing.append("\"Examples: a, b, c\" (3 or more real ones that you read and compared, by name)")
    if not JEREMY.search(text) or (JEREMY_NOT.search(text) and not JEREMY_DID.search(text)):
        missing.append("\"Jeremy: <his verdict>\"")
    if mail:
        now = []
        for m in PRIMARY.finditer(text):
            near = re.split(r"[.,;\n]", text[max(0, m.start() - 60):m.start()])[-1] + " " + re.split(r"[.,;\n]", text[m.end():m.end() + 40])[0]
            if not OLD_TEST.search(near):
                now.append((int(m.group(1) or m.group(3)), int(m.group(2) or m.group(4))))
        if not now:
            missing.append("\"Inbox: Primary N of M\" from a real inbox test")
        elif any(not b or a / b < 0.8 for a, b in now):
            return ("EX1: the inbox test puts under 80% in Primary. Promotions or spam is a fail: fix the email and test again "
                    "before the card.")
    if missing:
        return ("EX1: a card to approve or switch on email or ad copy comes after the work is compared to real ones (dreaming "
                "266). Add to the card: " + "; ".join(missing) + ". If one wasn't done, do it first.")
    return None


KEY_END = r"(?=\s*(?:$|[,.;:?!)\"\n]|(?:for|in|to|so|on|and|or|with|from|at|that|which|now|by|here|there|yourself|myself)\b))"
KEY_ACT = re.compile(r"\b(create|make|generate|add|paste|enter|type|save|rotate|replace|copy|get|set up|issue)\b[^.?\n]{0,50}?"
                     r"\b(keys?|tokens?|passwords?|app secret|login code|2FA code)\b" + KEY_END
                     + r"|\b(sign|log)(ing|ging|s)?( back)?[ -](in|into)\b(?!\s*(page|button|form|flow|screen|link|option|code)s?\b)", re.I)
KEY_DOER = re.compile(r"\bOpenClaw\b|\bAndy\b|\bLouis\b|\byourself\b|\b(by|it's|it is) you\b|:\s*you\b"
                      r"|\byou(['\u2019]ll|['\u2019]d)?( (will|can|just|then|only|need|have|must|should|to|would|first|do|also))* (re)?"
                      r"(make|create|generate|paste|enter|type|save|add|rotate|replace|copy|get|set|issue|sign|log|handle|connect|do (it|this|that))\b"
                      r"|\byou\b[^.?!\n]{0,40}\b(paste|make|create|generate|enter|sign in|log in)\b", re.I)
KEY_CLAUDE = re.compile(r"\b(I'd|I'll|I will|I would|I can|I(?= (make|create|log|sign|paste|enter|type|copy))|Claude|let me)\b[^.\n]{0,40}"
                        r"\b(make|create|paste|enter|type|save|generate|sign|log|rotate|copy|copie)(s|d)?\b", re.I)
KEY_OBJECT = re.compile(r"\b(keys?|tokens?|passwords?)\b|\b(sign|log)(s|ging|ing)?( back)?[ -](in|into)\b", re.I)
KEY_NAMED = re.compile(r"\b(?!(?:Claude|This|That|It|Which)\b)[A-Z][a-z]+ (signs|logs|makes|pastes|creates|enters|gets)\b")
KEY_CANT = re.compile(r"\b(can't|can\u2019t|cannot|not allowed|won't|never|isn't able|unable)\b", re.I)
NO_OPTION = re.compile(r"^\s*(no\b|not now|skip|leave|keep|don'?t|wait|later)", re.I)


def ky2(tool, inp):
    if tool != CARD:
        return None
    ask = str(inp.get("question") or "")
    for o in options(inp):
        label = str(o.get("label") or "")
        own = "\n".join(str(p) for p in option_parts(o) if p)
        body = "\n".join(str(inp.get(k) or "") for k in ("context", "see_more", "reason"))
        claude = any(KEY_CLAUDE.search(s) and not KEY_CANT.search(s) and KEY_OBJECT.search(s)
                     for s in re.split(r"(?<=[.?!])\s|\n", own + "\n" + body))
        if NO_OPTION.search(label) or not (claude or KEY_ACT.search(label) or KEY_ACT.search(str(o.get("consequence") or ""))
                                           or (KEY_ACT.search(ask) and re.search(r"^\s*(yes|yep|sure|approve|please|do it|go|create|make|ok|okay)\b", label, re.I))):
            continue
        if claude or not (KEY_DOER.search(own) or KEY_NAMED.search(own)):
            return (f"KY2: the option \"{label}\" needs a key, a token or a sign-in, and Claude can't enter those. Say in the option "
                    "who does it: \"OpenClaw makes the key\" (the default) or \"You paste the key\". If OpenClaw refuses or a login "
                    "code comes up, it stops and asks Andy (dreaming 268).")
    return None


# --- KY1: keys stay out of logs
REGISTRY_SHA = "a43674f7b766b256792afaaed9f9ac308227170ebea808fc48b1ec60687d1ca1"  # sha256 of the KPI master sheet id
# key columns per tab, from the header rows read 23 Dec 2026 (Whop key, HighLevel token, ManyChat key)
KEY_COLS = {"_registry": (3, 5, 21), "_registry_ht": (3,), "form responses 1": (4,)}
KEY_FLOWS_ALWAYS = {"OqFDH4dfzWiYn8fz"}  # its nodes return the key even with nodeNames
KEY_FLOWS = {"OfmOrzZ8kxZzew9d", "Jn1tWHGsSKm5EDYZ", "ITAWsJY5v9GnmNdL", "mPdVNeyXafXRHw5w", "tegY3DVb3cD93h08", "6HliOHhtci1hCpsT",
             "t6jJZx1f1ySsFwVf", "hAfrJLbtO2CAsAdd", "Q4vhkEd7db6du79l", "NHvZ9X1dpAZGe3M5"}  # descriptions say they read registry keys
KEY_NODE = re.compile(r"registry|key|token|secret|cred|config", re.I)
PEEK = ("`python3 .claude/skills/house-rules/scripts/key_peek.py <cell>` shows a cell's length and first 4 characters. "
        "To use a key, let an n8n flow read it at run time.")


def is_registry(sheet_id):
    return hashlib.sha256(str(sheet_id or "").encode()).hexdigest() == REGISTRY_SHA


def col(s):
    n = 0
    for ch in s.upper():
        n = n * 26 + ord(ch) - 64
    return n


def touches_keys(rng):
    """True when an A1 range on a tab with keys can return a key cell. Row 1 (headers) is safe; what can't be read is not."""
    tab, bang, cells = str(rng).rpartition("!")
    if not bang:  # a bare tab name, or cells on the first tab
        return str(rng).strip("' ").lower() in KEY_COLS
    keys = KEY_COLS.get(tab.strip("' ").lower())
    if not keys:
        return False
    m = re.fullmatch(r"\$?([A-Za-z]{0,3})\$?(\d*)(?::\$?([A-Za-z]{0,3})\$?(\d*))?", cells.strip())
    if not m or re.fullmatch(r"[Rr]\d+[Cc]\d+.*", cells.strip()):
        return True
    c1, r1, c2, r2 = m.groups()
    if ":" not in cells:
        c2, r2 = c1, r1
    if r1 == "1" and r2 == "1":
        return False
    lo, hi = sorted((col(c1) if c1 else 1, col(c2) if c2 else 10 ** 6))
    return any(lo <= k <= hi for k in keys)


def ky1(tool, inp):
    if re.match(N8N + r"get_workflow_execution$", tool):
        wid = inp.get("workflowId")
        if inp.get("includeData") in (True, "true") and (wid in KEY_FLOWS_ALWAYS or (
                wid in KEY_FLOWS and (not inp.get("nodeNames") or KEY_NODE.search(json.dumps(inp["nodeNames"]))))):
            return ("KY1: this flow's run output carries client keys. Read the status without includeData, or the flow's log table"
                    + (" (zZNtwpXcAoOL7Ug3)." if wid in KEY_FLOWS_ALWAYS else ", or name only nodes that don't read the registry."))
        return None
    if tool == "Bash":
        cmd = inp.get("command") or ""
        named = "key-guard/sheet-id" in cmd or any(is_registry(t) for t in re.findall(r"[\w-]{44}", cmd))
        fetched = re.search(r"\b(curl|wget|fetch|requests|httpx|urllib|urlopen)\b", cmd) and re.search(r"\bgoogle(apis)?\.com", cmd)
        if named and (fetched or re.search(r"/export\b|\bexport(\?|Format)|gviz|/values|/pub\b|output=|/htmlview", cmd)):  # not a shell export
            return "KY1: this would print the client registry, keys included. " + PEEK
        return None
    if tool.startswith("mcp__Google_Drive__") and is_registry(inp.get("fileId")):
        return "KY1: reading this whole file prints every client's keys. Read one range with Google Sheets, without the key columns."
    if tool.startswith("mcp__Google_Sheets__get_") and is_registry(inp.get("spreadsheetId")):
        if tool.endswith("get_values"):
            bad = touches_keys(inp.get("range"))
        else:
            fields = " ".join(map(str, inp.get("fields") or []))
            data = inp.get("includeGridData") in (True, "true") or re.search(r"\bdata\b|\*|(^|[\s,])sheets($|[\s,])", fields)
            bad = data and (not inp.get("ranges") or any(touches_keys(r) for r in inp["ranges"]))
        if bad:
            return ("KY1: this range prints client keys into the log. They sit in _Registry columns C, E and U, _Registry_HT column C "
                    "and Form Responses 1 column D. Read the other columns by range; header rows are fine. " + PEEK)
    return None


def known_flows(path, tool):
    """{workflow id: its code} for the n8n flows this session created, changed or read, newest last. Only for n8n run/write calls."""
    out, asked, full = {}, {}, set()
    if not (N8N_START.match(tool) or N8N_WRITE.match(tool)) or not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if "tool_use" not in line and "tool_result" not in line:
                continue
            try:
                stack = [json.loads(line)]
            except ValueError:
                continue
            while stack:
                x = stack.pop()
                if isinstance(x, dict):
                    if x.get("type") == "tool_use" and (N8N_WRITE.match(str(x.get("name"))) or N8N_READ.match(str(x.get("name")))):
                        inp = x.get("input") or {}
                        wid = str(inp.get("workflowId") or "")
                        write = N8N_WRITE.match(x["name"])
                        asked[x.get("id")] = (wid, inp if write else None)
                        if x["name"].endswith("get_workflow_details") and inp.get("detailLevel", "full") == "full":
                            full.add(x.get("id"))
                        if write:
                            full.clear()  # a read asked for before this change comes back without it
                        if wid and write:
                            out[wid] = out.get(wid, "") + "\n" + unquote(json.dumps(inp, ensure_ascii=False))
                    elif x.get("type") == "tool_result" and x.get("tool_use_id") in asked:
                        wid, inp = asked[x["tool_use_id"]]
                        body = unquote(json.dumps(x.get("content"), ensure_ascii=False))
                        if inp is None:  # a whole, current flow replaces what was known; an old version or a cut or failed read adds
                            whole = x["tool_use_id"] in full and not x.get("is_error") and not PARTIAL.search(body)
                            out[wid] = body if whole else out.get(wid, "") + "\n" + body
                        elif not wid:
                            m = re.search(r'"(?:workflowId|id)"\s*:\s*"(\w{10,24})"', body)
                            if m:
                                out[m.group(1)] = unquote(json.dumps(inp, ensure_ascii=False))
                    stack.extend(x.values())
                elif isinstance(x, list):
                    stack.extend(x)
    return out


def check_guards(tool, inp, uses, text="", known=None):
    """The first guard that fires. A bug in one never switches off another; it is kept in crash.py's log."""
    for rule in (lambda: ky1(tool, inp), lambda: mr1(tool, inp, uses, text, known), lambda: ex1(tool, inp), lambda: ky2(tool, inp)):
        try:
            reason = rule()
        except Exception as e:
            line = crash.keep("guard_rules.py", e)
            if crash.NO_UNDO.search(tool or ""):
                return line + ". This call can't be taken back, so it waits: fix the rule, then repeat the call."
            continue
        if reason:
            return reason
    return None

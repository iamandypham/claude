"""Copy rules a regex can hold. Each rule id points at the fix it came from.

  OFFER-FACT (rule 165, F-040): organic DFY. We don't write ads and we don't script recordings;
      never "you film", "we script", "write your ads" (negated forms like "we don't write your ads" are fine).
  OFFER-ADS (Andy 19 Dec 2026 decision item 10: "yes, we do run ads"; supersedes his 3 Dec "we don't run ads"):
      never deny running ads ("we don't run ads", "we don't write or run ads", "no ad budget"). "We run ads" is allowed.
  GUARANTEE-IMAGE-ONLY (27 Nov): Meta rejects guarantee lines in ad TEXT; the guarantee goes on images only.
  NO-3M (27 Nov): 3M Trading never in ads.   NO-GURUS: say community owners / trading influencers.
  LEAD-VOICE (rule 166): lead follow-ups all lowercase, no apology / owning lines, no payment-promise talk,
      no "per month", no unnamed "one guy", no guarantee terms, no "we don't run ads" (OFFER-ADS).
  NO-CHECK (F-020): no [CHECK] placeholders in anything sent.
  REPORT (F-002, 4 Dec jargon): times to Andy in ET never UTC/Z; no score codes like 0/5/3;
      Fathom links for anyone else are /share/, never /calls/.
  COPY-SOURCE / ANALOGY / SEQ-* / CONTRACT-TERM (dreaming 227 + 230, 14 Dec): see the sections below.
"""
import re

# "not just" / "not only" claims the thing, and a "we" after the negation starts a new clause ("if you don't reply we script")
NEG = re.compile(r"(don'?t|do not|never|won'?t|not|no longer|doesn'?t|can'?t)\s+((?!(?:just|only|we)\b)\w+\s+){0,2}$", re.I)


def _hits(rx, text, negatable=False):
    out, text = [], text.replace("\u2019", "'")
    for m in rx.finditer(text):
        if negatable and not m.group(0).lower().startswith("we") and NEG.search(text[max(0, m.start() - 40):m.start()]):
            continue
        out.append(m.group(0))
    return out


OFFER_FACT = re.compile(r"\byou(?:'ll)?\s+(?:trade\s+and\s+)?film\b|\bwe(?:'ll)?\s+script\b|\bwrite\s+(?:your|the)\s+ads\b"
                        r"|\bwe(?:'ll)?\s+write\s+(?:your\s+|the\s+)?ads\b", re.I)
ADS_DENIAL = re.compile(r"\b(?:we|bg|businessgrowr)\s+(?:don'?t|do\s+not|doesn'?t|does\s+not|never|won'?t)\s+(?:write\s+(?:ads\s*,?\s*)?(?:or|and)\s+(?:we\s+(?:don'?t|do\s+not)\s+)?)?"
                        r"run\s+(?:(?:your|the|any|paid|meta|facebook|fb|instagram|ig|google|or|and)\s+)*ads\b|\bno\s+ad\s+(?:budget|spend)\b", re.I)
GUARANTEE = re.compile(r"\bguarantee\w*\b|\bor you don'?t pay\b|\bmoney[- ]back\b", re.I)
THREE_M = re.compile(r"\b3\s*m\s+trading\b", re.I)
GURUS = re.compile(r"\bgurus?\b", re.I)
# not a "check mark" cue, a "[check-in]", or a link such as [Check the doc](https://...); a link in capitals, [CHECK this](https://...), still counts
CHECK = re.compile(r"\[\s*(?!(?-i:[Cc]heck)\b[^\]]*\]\(https?:)check\b(?!-ins?\b|[ -]?marks?\b)[^\]]*\]", re.I)


def ad_problems(text, field="text"):
    """field: 'text' (primary text, headline, description) or 'image' (on-image lines)."""
    p = ["OFFER-FACT: " + h for h in _hits(OFFER_FACT, text, negatable=True)]
    p += ["OFFER-ADS: " + h for h in _hits(ADS_DENIAL, text)]
    if field != "image":
        p += ["GUARANTEE-IMAGE-ONLY: " + h for h in _hits(GUARANTEE, text)]
    p += ["NO-3M: " + h for h in _hits(THREE_M, text)]
    p += ["NO-GURUS: " + h for h in _hits(GURUS, text)]
    p += ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    return p


APOLOGY = re.compile(r"\b(sorry|apolog\w*|my bad|that'?s on us|should(?: have|'ve) gone better)\b", re.I)
PAY_PROMISE = re.compile(r"\b(going to pay|were gonna pay|wire(?!less)\w*|contract(?!or)\w*|attorney\w*|lawyer\w*)\b", re.I)
PER_MONTH = re.compile(r"\bper\s+month\b|\ba\s+month\b(?!\s+ago\b)|/\s*mo(?:nth)?\b", re.I)
LINK = re.compile(r"https?://\S+|\b[a-z0-9.-]+\.[a-z]{2,}/\S+")
ONE_GUY = re.compile(r"\bone guy\b", re.I)
NAMED = re.compile(r"\bhis name is\s+\w+|\bher name is\s+\w+", re.I)


def lead_followup_problems(text):
    p = []
    if LINK.sub("", text) != LINK.sub("", text).lower():
        p.append("LEAD-VOICE: not all lowercase")
    p += ["LEAD-VOICE apology: " + h for h in _hits(APOLOGY, text)]
    p += ["LEAD-VOICE payment talk: " + h for h in _hits(PAY_PROMISE, text)]
    p += ["LEAD-VOICE per month: " + h for h in _hits(PER_MONTH, text)]
    if ONE_GUY.search(text) and not NAMED.search(text):
        p.append("LEAD-VOICE: unnamed 'one guy'")
    p += ["LEAD-VOICE guarantee: " + h for h in _hits(GUARANTEE, text)]
    p += ["OFFER-ADS: " + h for h in _hits(ADS_DENIAL, text)]
    p += ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    return p + financing_problems(text)


UTC_TIME = re.compile(r"\b\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m\.?)?\s*(?:UTC|GMT)\b|\b20\d\d-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]00:?00)\b"
                      r"|\b\d{1,2}:\d{2}Z\b", re.I)
SCORE_CODE = re.compile(r"(?<![\d/])\d/\d/\d(?![\d/])")
FATHOM_PRIVATE = re.compile(r"fathom\.video/calls/\d+", re.I)


def report_problems(text, outsider=False):
    """Text going to Andy (outsider=False) or to anyone outside the team (outsider=True)."""
    p = ["REPORT UTC time: " + h for h in _hits(UTC_TIME, text)]
    p += ["REPORT score code: " + h for h in _hits(SCORE_CODE, text)]
    p += ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    if outsider:
        p += ["REPORT private Fathom link: " + h for h in _hits(FATHOM_PRIVATE, text)]
    return p


# EMAIL-DISCORD (lesson 18 Oct): "discord" is lowercase in BG email copy.
DISCORD_CAP = re.compile(r"\bDiscord\b|\bDISCORD\b")


# COPY-SOURCE / ANALOGY (dreaming 227, Andy 14 Dec "Apply it all"; lessons 14 Dec Ready for January E2/E3/E5,
# eval F-janready-e3): every tactic in lead/client copy traces to Slite "What we teach" 3mDlSZ-8EHchYx or an
# Andy/Louis transcript, on a "Sources:" line; a trading term used as a metaphor ("your funnel has no stop loss")
# needs an "Analogy check:" line saying it means the same thing, or it gets cut.
FILLED = r"[ \t]*(?:\S|\n[ \t]*[-*\u2022][ \t]+\S"  # on the label's line, or a list that starts on the next one
SOURCES_LINE = re.compile(r"^\s*sources?\s*:" + FILLED + r"|\n[ \t]*\d+[.)][ \t]+\S)", re.I | re.M)
TRADING_TERM = re.compile(r"\b(stop[- ]loss|take[- ]profit|drawdown|margin call|position[- ]siz\w*|leverage[ds]?"
                          r"|risk[- ]to[- ]reward|risk[- ]reward|R:R|liquidat\w+|stopped out|blow(?:n|ing)? up (?:the|your) account)\b",
                          re.I)
ANALOGY_LINE = re.compile(r"^\s*analogy check\s*:" + FILLED + ")", re.I | re.M)


def sourcing_problems(text):
    p = [] if SOURCES_LINE.search(text) else [
        "COPY-SOURCE: add a 'Sources:' line tying each tactic to What we teach 3mDlSZ-8EHchYx or a transcript"]
    if not ANALOGY_LINE.search(text):
        p += ["ANALOGY: '" + h + "' used in copy; cut it or add 'Analogy check: <same mechanism, same consequence>'"
              for h in _hits(TRADING_TERM, text)]
    return p


def email_problems(text):
    p = ["EMAIL-DISCORD: " + h for h in _hits(DISCORD_CAP, text)]
    p += ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    p += ["NO-GURUS: " + h for h in _hits(GURUS, text)]
    p += sourcing_problems(text)
    return p


# SEQUENCE (dreaming 227; lesson 14 Dec 11:12 PM E4-E6 repeated advice): a multi-email file split on "## E<n>"
# headings. Each email names the one What-we-teach section it owns on a "Teaches:" line; no two share one.
SECTIONS = ("reach", "capture", "nurture", "discord", "sales", "offer", "proof", "systems")
EMAIL_HEAD = re.compile(r"^##\s*(E\d+)\b.*$", re.M | re.I)
TEACHES = re.compile(r"^\s*teaches\s*:\s*([A-Za-z]+)", re.I | re.M)


def sequence_problems(text):
    heads = list(EMAIL_HEAD.finditer(text))
    if len(heads) < 2:
        return ["SEQ-FORMAT: split the sequence with '## E1', '## E2' ... headings"]
    p, seen = [], {}
    for i, h in enumerate(heads):
        body = text[h.end(1):heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        name = h.group(1)
        p += [name + " " + x for x in email_problems(body)]
        t = TEACHES.search(body)
        sec = t.group(1).lower() if t else None
        if sec not in SECTIONS:
            p.append(name + " SEQ-TEACHES: add 'Teaches: <" + "|".join(SECTIONS) + ">' (one section per email)")
        elif sec in seen:
            p.append(name + f" SEQ-REPEAT: '{sec}' is already {seen[sec]}'s section; give this email its own")
        else:
            seen[sec] = name
    return p


# CONTRACT (dreaming 230; lesson 13 Dec 6:40 PM HBTA pro-rated refund nobody asked for): a money term in a
# contract or offer draft needs a "Term source:" line (the call timestamp, or Andy/Louis naming it); a new one
# goes on a decision card first.
MONEY_TERM = re.compile(r"\b(refund\w*|pro[- ]?rat\w+|credit(?:ed|s)?\b(?! card)|payout\w*|rebate\w*|discount\w*"
                        r"|money[- ]back|reimburs\w+|chargeback\w*)", re.I)
TERM_SOURCE = re.compile(r"^\s*term sources?\s*:" + FILLED + ")", re.I | re.M)


def contract_problems(text):
    p = ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    if TERM_SOURCE.search(text):
        return p
    return p + ["CONTRACT-TERM: '" + h + "' needs a 'Term source:' line (said on the call / named by Andy or Louis);"
            " a new money term goes on a decision card first" for h in _hits(MONEY_TERM, text)]



# SCRIPT (dreaming 185, Andy 9 Dec; lessons 8 Dec TikScale V5, eval F-049): spoken copy Andy reads on camera.
# One idea per sentence (flag over 25 words); no ranking a client ("best example", "did it best") on camera:
# a client line opens "Here's an example".
SCRIPT_MAX_WORDS = 25
RANKING = re.compile(r"\b(?:the\s+)?best\s+example\b|\bdid\s+(?:it|that(?:\s+part)?|this(?:\s+part)?)\s+best\b"
                     r"|\bthe\s+client\s+who\s+did\b|\bbest\s+client\b", re.I)
_SENT = re.compile(r"(?:[^.!?\n]|(?<=\d)\.(?=\d))+[.!?]?")


def script_problems(text):
    p = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith(("#", "[", ">", "(")):  # headings, screen cues, notes
            continue
        for sent in _SENT.findall(s):
            n = len(sent.split())
            if n > SCRIPT_MAX_WORDS:
                p.append(f"SCRIPT-LONG ({n} words): " + sent.strip()[:80])
    p += ["SCRIPT-RANKING: " + h for h in _hits(RANKING, text)]
    p += ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    return p + financing_problems(text)

# MESSAGE (dreaming 192, Andy 10 Dec "apply all"; lessons 9 Dec candidate replies + sales-team post, eval F-052):
# notes to the team or to candidates state findings plainly; no assignments, prep asks or hype framing.
TEACHER = re.compile(r"\bhomework\b|\bthe\s+catch\b|\bcome\s+ready\s+to\b|\bbefore\s+your\s+next\s+call\b"
                     r"|\bstart\s+to\s+finish\b", re.I)


# FINANCE (dreaming 241; Andy 15 Dec: financing only after the lead raises a money objection, never in the same
# sentence as the price): any team script, message or follow-up that puts financing next to a price is flagged.
FINANCING = re.compile(r"\b(financ(?!ial)\w*|payment\s+plans?|installments?|split\s+(?:it|the\s+payment)|klarna|affirm)\b", re.I)
PRICE = re.compile(r"\$\s?\d|\b\d+\s?k\b|\b(price|pricing|investment|costs?|fee)\b", re.I)


def financing_problems(text):
    return ["FINANCE-WITH-PRICE: " + s.strip()[:80] for s in _SENT.findall(text)
            if FINANCING.search(s) and PRICE.search(s)]


def message_problems(text):
    p = ["MSG-VOICE: " + h for h in _hits(TEACHER, text)]
    p += ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    return p + financing_problems(text)

# CLIENT-SCRIPT (dreaming 191, rule G20a; lessons 9 Dec client ads, eval F-051): every client ad script
# starts from a category winner ad and names it on its first line.
SOURCE_LINE = re.compile(r"^\s*source\s+ad\s*:\s*\S", re.I)


def client_script_problems(text):
    first = next((l for l in text.splitlines() if l.strip()), "")
    p = [] if SOURCE_LINE.match(first) else ["CLIENT-SOURCE: line 1 must be 'Source ad: <winner ad>'"]
    return p + ["NO-CHECK: " + h for h in _hits(CHECK, text)]

# SOR-CHECK-G92 (dreaming 257, Andy 21 Dec "Can't you just see whether Nathan dialed them within 5 minutes on
# Project Blue?"; Slite G92; eval F-067): a reply to Andy never ends by offering a read a connected tool can do.
# Asking a person ("check with Nathan") or taking something down ("pull the ad?") is an action, not a read.
_OFFER_CHECK = re.compile(r"\b(?:(?:want|would you like)\s+me\s+to|(?:shall|should)\s+I)\s+(?!(?:check|verify)\s+(?:(?:it|this|that|in)\s+)?with\b"
                          r"|confirm\b[^?]*(?:\bwith\b|\b(?:booking|appointment|call|meeting)\s*\?)|pull\s+(?:the\s+(?:trigger|plug)\b|(?:[\w']+\s+){0,4}"
                          r"(?:(?:down|off|out)\s*\?|(?:ads?|ad\s*sets?|campaigns?|posts?|pages?|offers?|videos?)\s*(?:\?|(?:until|till|now|today|tonight|tomorrow|before|while)\b))))"
                          r"(check|pull|look|verify|confirm|read|search|see)\b(?:[^?.!]|[.!](?=\S))*\?\s*$", re.I)


def offers_own_check(reply):
    """True when the reply's last sentence offers a check instead of running it."""
    return bool(_OFFER_CHECK.search((reply or "").strip()))


if __name__ == "__main__":
    print(__doc__.strip())
    print("Library module: import it (see check_copy.py for the command-line copy check).")

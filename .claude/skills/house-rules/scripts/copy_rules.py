"""Copy rules a regex can hold. Each rule id points at the fix it came from.

  OFFER-FACT (rule 165, F-040): organic DFY. We don't write or run ads and we don't script recordings;
      never "you film", "we script", "write/run your ads" (negated forms like "we don't run ads" are fine).
  GUARANTEE-IMAGE-ONLY (27 Nov): Meta rejects guarantee lines in ad TEXT; the guarantee goes on images only.
  NO-3M (27 Nov): 3M Trading never in ads.   NO-GURUS: say community owners / trading influencers.
  LEAD-VOICE (rule 166): lead follow-ups all lowercase, no apology / owning lines, no payment-promise talk,
      no "per month", no unnamed "one guy", no guarantee terms, no "we run ads".
  NO-CHECK (F-020): no [CHECK] placeholders in anything sent.
  REPORT (F-002, 4 Dec jargon): times to Andy in ET never UTC/Z; no score codes like 0/5/3;
      Fathom links for anyone else are /share/, never /calls/.
  G45 CLIENT-PROOF (rulebook G45, eval F-046, Andy 7 Dec "what results did he get?"): a sentence that names
      "our client/student/member X" must also say the result (a result verb with a number, or doubled/tripled).
      A price the client charges is not a result.
"""
import re

NEG = re.compile(r"(don'?t|do not|never|won'?t|not|no longer|doesn'?t)\s+(\w+\s+){0,2}$", re.I)


def _hits(rx, text, negatable=False):
    out = []
    for m in rx.finditer(text):
        if negatable and NEG.search(text[max(0, m.start() - 40):m.start()]):
            continue
        out.append(m.group(0))
    return out


OFFER_FACT = re.compile(r"\byou(?:'ll)?\s+(?:trade\s+and\s+)?film\b|\bwe(?:'ll)?\s+script\b|\b(?:write|run)\s+(?:your|the)\s+ads\b"
                        r"|\bwe(?:'ll)?\s+(?:write|run)\s+(?:your\s+|the\s+)?ads\b", re.I)
GUARANTEE = re.compile(r"\bguarantee\w*\b|\bor you don'?t pay\b|\bmoney[- ]back\b", re.I)
THREE_M = re.compile(r"\b3\s*m\s+trading\b", re.I)
GURUS = re.compile(r"\bgurus?\b", re.I)
CHECK = re.compile(r"\[\s*check\b[^\]]*\]", re.I)


CLIENT_MENTION = re.compile(r"\bour\s+(?:client|student|member)s?\b", re.I)
RESULT = re.compile(r"\b(?:made|makes|making|hit|hits|went\s+from|grew|scaled|added|did|doing|collected|generated"
                    r"|earned|crossed|reached|now\s+at)\b[^.!?\n]*\d|\b(?:doubled|tripled|10x(?:ed)?)\b", re.I)


def client_proof_problems(text):
    """G45: each sentence that names one of our clients carries the result they got."""
    out = []
    for sent in re.split(r"(?<=[.!?])\s+|\n+", text):
        if CLIENT_MENTION.search(sent) and not RESULT.search(sent):
            out.append("G45 CLIENT-PROOF: " + sent.strip()[:80])
    return out


def script_problems(text):
    """Video/VSL/course scripts: offer facts, client proof, no [CHECK]."""
    p = ["OFFER-FACT: " + h for h in _hits(OFFER_FACT, text, negatable=True)]
    p += client_proof_problems(text)
    p += ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    return p


def ad_problems(text, field="text"):
    """field: 'text' (primary text, headline, description) or 'image' (on-image lines)."""
    p = ["OFFER-FACT: " + h for h in _hits(OFFER_FACT, text, negatable=True)]
    if field != "image":
        p += ["GUARANTEE-IMAGE-ONLY: " + h for h in _hits(GUARANTEE, text)]
    p += ["NO-3M: " + h for h in _hits(THREE_M, text)]
    p += ["NO-GURUS: " + h for h in _hits(GURUS, text)]
    p += ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    p += client_proof_problems(text)
    return p


APOLOGY = re.compile(r"\b(sorry|apolog\w*|my bad|that'?s on us|should(?: have|'ve) gone better)\b", re.I)
PAY_PROMISE = re.compile(r"\b(going to pay|were gonna pay|wire\w*|contract\w*|attorney\w*|lawyer\w*)\b", re.I)
PER_MONTH = re.compile(r"\bper\s+month\b|\ba\s+month\b|/\s*mo(?:nth)?\b", re.I)
ONE_GUY = re.compile(r"\bone guy\b", re.I)
NAMED = re.compile(r"\bhis name is\s+\w+|\bher name is\s+\w+", re.I)
WE_RUN_ADS = re.compile(r"\bwe\s+(?:do\s+)?run\s+(?:your\s+)?ads\b", re.I)


def lead_followup_problems(text):
    p = []
    if text != text.lower():
        p.append("LEAD-VOICE: not all lowercase")
    p += ["LEAD-VOICE apology: " + h for h in _hits(APOLOGY, text)]
    p += ["LEAD-VOICE payment talk: " + h for h in _hits(PAY_PROMISE, text)]
    p += ["LEAD-VOICE per month: " + h for h in _hits(PER_MONTH, text)]
    if ONE_GUY.search(text) and not NAMED.search(text):
        p.append("LEAD-VOICE: unnamed 'one guy'")
    p += ["LEAD-VOICE guarantee: " + h for h in _hits(GUARANTEE, text)]
    p += ["LEAD-VOICE: " + h for h in _hits(WE_RUN_ADS, text, negatable=True)]
    p += ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    return p


UTC_TIME = re.compile(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s*(?:UTC|GMT)\b|\b20\d\d-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?Z\b"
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


def email_problems(text):
    p = ["EMAIL-DISCORD: " + h for h in _hits(DISCORD_CAP, text)]
    p += ["NO-CHECK: " + h for h in _hits(CHECK, text)]
    p += ["NO-GURUS: " + h for h in _hits(GURUS, text)]
    p += client_proof_problems(text)
    return p


# TRANSCRIPT-FIX (andy-term-corrections, 10 Nov): dictation mishearings of our terms.
TERMS = [(re.compile(r"\b(?:VSO|BSL)\b"), "VSL"), (re.compile(r"\b(?:HVPO|HPCO|HBCO)\b"), "HVCO")]


def fix_terms(text):
    for rx, good in TERMS:
        text = rx.sub(good, text)
    return text


if __name__ == "__main__":
    print(__doc__.strip())
    print("Library module: import it (see check_copy.py for the command-line copy check).")

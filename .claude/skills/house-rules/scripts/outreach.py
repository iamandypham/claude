"""Who never gets an outreach message (blast, re-engage, reactivation, nurture).

Rule 167 (dreaming, Andy 4 Dec) + eval F-041: the fit re-engage blast reached 15 contacts carrying GHL suppression
tags because the list builder checked buyers only. Every outreach list goes through exclusion_reasons().
Buyers are matched by email, phone AND name (Callix payments miss some buyers; CS Dashboard Clients tab adds them).

OB1 (dreaming 259, Andy "all" 22 Dec): hook OB1 blocks a bulk lead send unless this check passed for the people in it.
usage: outreach.py check CONTACTS.json BUYERS.json RESULT.json
  CONTACTS  list, or {"contacts": [...]}: id (or contactId), email, phone, name, tags, dnd, dndSettings, stage, appointments (ISO dates).
            Read them live from GHL the same day. A row missing name, tags, dnd, dndSettings, stage or appointments is held:
            it was never checked. Read and empty is fine ("", [] or {}).
  BUYERS    list of {source, email, phone, name}. source is "cs_dashboard" (CS Dashboard Clients tab) or "payments"
            (Callix linked + unlinked). Both sources are required, at least 10 rows each.
  RESULT    where to write who may be sent to and who is held, with reasons. Lead data: never inside this repo.
            Texts off only: held by id and phone, on "send" with the email alone (Andy 16 Dec: a STOP never stops email).
Use full literal paths, so the hook can find RESULT.
"""
import datetime as dt
import json
import os
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo

SUPPRESS_TAGS = {"unsubscribed", "reactivation-do-not-send", "blast-suppress", "suppress-optout-dnd",
                 "suppress-negative-reply", "do-not-contact", "bf-gmail-stop", "jay-remove-from-blasts",
                 "blast-exclude-hiring", "setter-dq",
                 "do-not-sms", "dnc", "spam-complaint", "andy-no-outbound", "smsvid-optout",
                 "crm-react-blast-negative"}  # hiring + setter-dq: 3 job applicants got the 21 Dec Christmas text
TEXT_STOP_TAGS = {"sms-stop", "dialer-off"}  # what the reply opt-out writes for a booked lead's STOP
CUSTOMER_TAGS = {"customer-dfy", "customer dfy", "closed-dfy", "customer-lt", "blast-exclude-customer", "software-client",
                 "client", "customer"}
WON_STAGES = {"won"}
TEXTS_OFF = "texts off"


def norm_email(e):
    return (e or "").strip().lower()


def norm_phone(p):
    s = re.sub(r"\.0$", "", str(p or ""))  # a sheet export can give 15551234567.0
    d = re.sub(r"\D", "", re.sub(r"(?i)(?<=\d)[\s,;.(/-]*(ext|x|#).*", "", s))
    return d[-10:] if len(d) >= 10 else ""


def norm_name(n):
    n = "".join(c for c in unicodedata.normalize("NFKD", n or "") if not unicodedata.combining(c))
    w = re.sub(r"[^a-z0-9 ]", " ", n.casefold()).split()
    return " ".join(w) if len(w) >= 2 else ""  # a first name alone is too weak to match a buyer


def buyer_index(buyers):
    """buyers: iterable of dicts with any of email / phone / name (payments linked+unlinked, CS Clients tab, tick list)."""
    idx = {"email": set(), "phone": set(), "name": set()}
    for b in buyers:
        for k, f in (("email", norm_email), ("phone", norm_phone), ("name", norm_name)):
            v = f(b.get(k))
            if v:
                idx[k].add(v)
    return idx


def exclusion_reasons(contact, buyers_idx, today):
    """Every reason this contact must not be messaged; empty list = OK to send.
    contact: email, phone, name, tags (list), dnd (bool), dndSettings (GHL, per channel), stage (GHL opportunity stage),
    appointments (ISO dates)."""
    why = []
    tags = {str(t).strip().lower() for t in contact.get("tags") or []}
    if tags & SUPPRESS_TAGS:
        why.append("suppression tag: " + ", ".join(sorted(tags & SUPPRESS_TAGS)))
    off = {k.lower() for k, v in (contact.get("dndSettings") or {}).items()
           if str((v or {}).get("status")).lower() in ("active", "permanent")}
    if contact.get("dnd") is True or off & {"all", "email"}:
        why.append("dnd")
    if tags & TEXT_STOP_TAGS or off & {"sms", "imessage"}:
        why.append(TEXTS_OFF)
    if tags & CUSTOMER_TAGS:
        why.append("customer tag: " + ", ".join(sorted(tags & CUSTOMER_TAGS)))
    if str(contact.get("stage") or "").strip().lower() in WON_STAGES:
        why.append("GHL Won stage")
    e, p, n = norm_email(contact.get("email")), norm_phone(contact.get("phone")), norm_name(contact.get("name"))
    if (e and e in buyers_idx["email"]) or (p and p in buyers_idx["phone"]) or (n and n in buyers_idx["name"]):
        why.append("buyer")
    for a in contact.get("appointments") or []:
        if dt.date.fromisoformat(str(a)[:10]) >= today:
            why.append("has a booked call")  # never message anyone with a booked call
            break
    return why


BUYER_SOURCES = ("cs_dashboard", "payments")
MIN_BUYERS = 10  # a real pull has far more; fewer means the read failed


def check(contacts, buyers, now):
    """OB1 result for one list. Raises ValueError when the buyers list can't be trusted."""
    counts = {s: sum(1 for b in buyers if b.get("source") == s and any(buyer_index([b]).values())) for s in BUYER_SOURCES}
    short = [s for s, n in counts.items() if n < MIN_BUYERS]
    if short:
        raise ValueError(f"buyers from {', '.join(short)}: under {MIN_BUYERS} usable rows (got {counts}); pull both sources first")
    idx, today = buyer_index(buyers), now.astimezone(ZoneInfo("America/New_York")).date()
    send, held = [], []
    for c in contacts:
        row = {"id": str(c.get("id") or c.get("contactId") or ""), "email": norm_email(c.get("email")), "phone": norm_phone(c.get("phone"))}
        why = exclusion_reasons(c, idx, today)
        if not isinstance(c.get("tags"), list) or not isinstance(c.get("dnd"), bool):
            why.append("tags or dnd not read")
        if not isinstance(c.get("dndSettings"), dict) or not isinstance(c.get("appointments"), list) or not {"stage", "name"} <= c.keys():
            why.append("dndSettings, appointments, stage or name not read")
        if not any(row.values()):
            why.append("no id, email or phone")
        if why == [TEXTS_OFF] and row["email"]:
            send.append({"id": "", "email": row["email"], "phone": ""})
            row["email"] = ""
        (held if why else send).append(dict(row, reasons=why) if why else row)
    return {"rule": "OB1", "checked_at": now.isoformat(), "buyers": counts, "send": send, "held": held}


def main(argv):
    if len(argv) != 5 or argv[1] != "check":
        print(__doc__.strip())
        return 2
    contacts, buyers = (json.load(open(p, encoding="utf-8")) for p in argv[2:4])
    contacts = contacts["contacts"] if isinstance(contacts, dict) else contacts
    out = os.path.abspath(argv[4])
    repo = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[os.pardir] * 4))
    if out.startswith(repo + os.sep):
        print("not written: RESULT holds lead data and this repo is not the place for it")
        return 1
    try:
        res = check(contacts, buyers, dt.datetime.now(dt.timezone.utc))
    except ValueError as e:
        print(f"not written: {e}")
        return 1
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    print(f"OK to send: {len(res['send'])}. Held: {len(res['held'])}. Buyers checked: {res['buyers']}. {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

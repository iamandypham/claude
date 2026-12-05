"""Who never gets an outreach message (blast, re-engage, reactivation, nurture).

Rule 167 (dreaming, Andy 4 Dec) + eval F-041: the fit re-engage blast reached 15 contacts carrying GHL suppression
tags because the list builder checked buyers only. Every outreach list goes through exclusion_reasons().
Buyers are matched by email, phone AND name (Callix payments miss some buyers; CS Dashboard Clients tab adds them).
"""
import datetime as dt
import re

SUPPRESS_TAGS = {"unsubscribed", "reactivation-do-not-send", "blast-suppress", "suppress-optout-dnd",
                 "suppress-negative-reply", "do-not-contact", "bf-gmail-stop", "jay-remove-from-blasts"}
CUSTOMER_TAGS = {"customer-dfy", "closed-dfy", "customer-lt", "blast-exclude-customer"}
WON_STAGES = {"won"}


def norm_email(e):
    return (e or "").strip().lower()


def norm_phone(p):
    d = re.sub(r"\D", "", p or "")
    return d[-10:] if len(d) >= 10 else ""


def norm_name(n):
    w = re.sub(r"[^a-z0-9 ]", " ", (n or "").casefold()).split()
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
    contact: email, phone, name, tags (list), dnd (bool), stage (GHL opportunity stage), appointments (ISO dates)."""
    why = []
    tags = {str(t).strip().lower() for t in contact.get("tags") or []}
    if tags & SUPPRESS_TAGS:
        why.append("suppression tag: " + ", ".join(sorted(tags & SUPPRESS_TAGS)))
    if contact.get("dnd") is True:
        why.append("dnd")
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


def split(contacts, buyers, today):
    idx = buyer_index(buyers)
    send, held = [], []
    for c in contacts:
        r = exclusion_reasons(c, idx, today)
        (held if r else send).append((c, r))
    return [c for c, _ in send], held


if __name__ == "__main__":
    print(__doc__.strip())
    print("Library module: import it (see check_copy.py for the command-line copy check).")

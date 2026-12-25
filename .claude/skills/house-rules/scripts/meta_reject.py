"""Meta ad rejections and the policy check each one needs before the next ad (rule MR1, dreaming 265, Andy 23 Dec 2026).

usage: meta_reject.py log ACT AD_ID POLICY|unknown [--at ISO_TIME] [--again]
       meta_reject.py check ACT CHECK.json
       meta_reject.py status
  log     record a rejection when you read one. The same ad is recorded once; --again = Meta rejected it a second time.
  check   record the check of the NEXT version. It clears the rejections so far; a later rejection needs a new one.
  CHECK   {"policy_url": the Meta policy page you read, "policy_says": what it bans, in your words,
           "ad": which version, "lines": [{"kind": "spoken"|"screen"|"text", "line": "...", "verdict": "pass"|"cut",
           "why": "..."}]}. Every line of the ad, all three kinds; for a kind the ad doesn't have, add it to "none".
A line Andy chose to keep can be "pass" with that as the why. A check is not a go to load the ad.
"""
import datetime as dt
import json
import os
import re
import sys

STORE = "/mnt/project-files/ads/meta-rejections/log.jsonl"
KINDS = ("spoken", "screen", "text")


def acct(a):
    m = re.fullmatch(r"(?:act_)?(\d{6,})", str(a))
    if not m:
        raise ValueError(f"{a!r} is not an ad account id (act_123...)")
    return m.group(1)


def when(s):
    t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError(f"{s!r} needs a time zone, e.g. 2026-12-23T10:05:00-05:00")
    return t


def seen(r):
    """When we knew of it: a rejection logged after a check was not covered by it, whenever Meta made it."""
    return when(r.get("logged_at") or r["at"])


def store_path(store=None):
    return store or os.environ.get("META_REJECT_STORE") or STORE


def rows(store=None):
    """Every readable row; a torn or hand-edited bad line is skipped, never fatal."""
    out = []
    try:
        with open(store_path(store), encoding="utf-8", errors="replace") as f:
            for x in f:
                try:
                    r = json.loads(x)
                    when(r["at"]), seen(r), acct(r["account"]), r["type"], r["type"] == "check" or r["ad_id"], r.get("policy")
                    out.append(r)
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
    except FileNotFoundError:
        pass
    return out


def open_rejections(store=None):
    """{account digits: newest rejection} for accounts whose newest rejection has no check after it."""
    last, checked = {}, {}
    for r in rows(store):
        a = r["account"]
        side = last if r["type"] == "rejection" else checked
        if a not in side or seen(r) > seen(side[a]):
            side[a] = r
    return {a: r for a, r in last.items() if a not in checked or seen(checked[a]) <= seen(r)}


def problems(c):
    if not isinstance(c, dict):
        return ["the check must be a JSON object"]
    out = []
    if not re.match(r"https://(transparency\.meta\.com|([\w-]+\.)*facebook\.com)/[^\s?#]*(polic|standard|legal)", str(c.get("policy_url") or "")):
        out.append("policy_url must be the Meta policy page you read")
    if len(str(c.get("policy_says") or "")) < 20:
        out.append("policy_says: what the policy bans, in your words")
    if not c.get("ad"):
        out.append("ad: which version was checked")
    lines = c.get("lines") if isinstance(c.get("lines"), list) else []
    none = c.get("none") or []
    for k in KINDS:
        if k not in none and not any(isinstance(x, dict) and x.get("kind") == k for x in lines):
            out.append(f"no {k} lines (list them, or put {k!r} in \"none\")")
    if not lines:
        out.append("no lines checked")
    for i, x in enumerate(lines, 1):
        if not isinstance(x, dict) or x.get("kind") not in KINDS or not str(x.get("line") or "").strip() \
                or x.get("verdict") not in ("pass", "cut") or len(str(x.get("why") or "")) < 8:
            out.append(f"line {i} needs kind, line, verdict pass or cut, and why")
    return out


def add(row, store=None):
    p = store_path(store)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a+b") as f:
        torn = f.tell() and f.seek(-1, os.SEEK_END) and f.read(1) != b"\n"  # a half-written last line must not swallow this row
        f.write((b"\n" if torn else b"") + json.dumps(row, ensure_ascii=False).encode() + b"\n")


def main(argv, store=None):
    now = dt.datetime.now(dt.timezone.utc)
    cmd = argv[1] if len(argv) > 1 else ""
    try:
        if cmd == "log" and len(argv) >= 5:
            a, ad, pol, rest = acct(argv[2]), argv[3], argv[4], argv[5:]
            at = when(rest[rest.index("--at") + 1]) if "--at" in rest else now
            if at > now:
                raise ValueError("--at is in the future")
            if "--again" not in rest and any(r["type"] == "rejection" and r["ad_id"] == ad for r in rows(store)):
                print(f"already recorded: {ad}")
                return 0
            add({"type": "rejection", "account": a, "ad_id": ad, "policy": pol, "at": at.isoformat(),
                 "logged_at": now.isoformat()}, store)
            print(f"recorded: act_{a} ad {ad}. The next ad on this account needs a policy check first.")
            return 0
        if cmd == "check" and len(argv) == 4:
            a = acct(argv[2])
            c = json.load(open(argv[3], encoding="utf-8"))
            bad = problems(c)
            if bad:
                print("not recorded: " + "; ".join(bad))
                return 1
            add({"type": "check", "account": a, "at": now.isoformat(), "file": os.path.abspath(argv[3]), "check": c}, store)
            cut = [x["line"] for x in c["lines"] if x["verdict"] == "cut"]
            print(f"recorded: act_{a}, {len(c['lines'])} lines checked, {len(cut)} to cut" + (": " + " | ".join(cut) if cut else ""))
            return 0
        if cmd == "status" and len(argv) == 2:
            o = open_rejections(store)
            for a, r in o.items():
                print(f"act_{a}: ad {r['ad_id']} rejected {r['at']} ({r['policy']}), no policy check since")
            print(f"{len(o)} account(s) need a check before the next ad")
            return 0
    except (ValueError, IndexError, OSError) as e:
        print(f"{'log not read' if cmd == 'status' else 'not recorded'}: {e}")
        return 1
    print(__doc__.strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

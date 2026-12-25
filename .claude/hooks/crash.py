#!/usr/bin/env python3
"""A rule that crashes says so instead of switching itself off (judge's finding, 24 Dec 2026: a missing module let a refused
action through with exit 0 and no words). Exit 1 only shows in the terminal, so the crash is also kept in ~/.claude/hook-crashes.log
and plan_first.py tells Claude at the next message. A crash blocks what can't be taken back: sending, spending, deleting.

Usage: import crash; return crash.report("project_rules.py", error, tool)
"""
import datetime
import os
import re
import sys

NO_UNDO = re.compile(
    r"^mcp__Project_Blue__(send_|start_|enroll_)|^mcp__Gmail__(send_|reply|forward|trash_|delete_)|^mcp__Higgsfield__meta_ads_write$"
    r"|^mcp__GoHighLevel__execute_operation$|^mcp__(n8n|BG_bridge)[^_]*__(operate|ask_grokbot|execute_workflow|publish_workflow)$"
    r"|^mcp__Whop__(refund_payment|call_write_operation|send_notification|cancel_membership)$|__delete_\w+$", re.I)


def log_path():
    return os.environ.get("HOOK_CRASH_LOG") or os.path.join(os.path.expanduser("~"), ".claude", "hook-crashes.log")


def keep(hook, error):
    line = "%s crashed, rule not running: %s: %s" % (hook, type(error).__name__, " ".join(str(error).split())[:200])
    try:
        os.makedirs(os.path.dirname(log_path()), exist_ok=True)
        with open(log_path(), "a", encoding="utf-8") as f:
            f.write(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds") + " " + line + "\n")
    except OSError:
        pass
    return line


def report(hook, error, tool=""):
    """Exit code for the hook: 2 (blocked) for a call that can't be taken back, else 1 (shown, not blocked)."""
    line = keep(hook, error)
    if NO_UNDO.search(tool or ""):
        print(line + ". This call can't be taken back, so it waits: fix the hook, then repeat the call.", file=sys.stderr)
        return 2
    print(line, file=sys.stderr)
    return 1


if __name__ == "__main__":
    print(__doc__.split("Usage:")[1].strip())

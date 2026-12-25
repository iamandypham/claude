#!/usr/bin/env python3
"""UserPromptSubmit / PostToolUse hook: keep a transcript-shaped log of this session for project_rules.py.

Why (14 Dec 2026, bg-clone hook wiring test): in project cloud sessions (Claude Code 2.1.42, remote_projects) the
file at transcript_path holds only metadata rows (pr-link), no messages or tool calls. project_rules.py reads its
history from the transcript, so it was blind: P5 blocked every resolve even after the archive report was sent, and
every history-based rule (K1, T1, S1, D1, W1-W3, A1 ...) saw nothing. This hook writes what the rules need, in the
transcript's own shapes, to session_log_path(session_id); project_rules.py reads it when the transcript has no
messages (LOG-FALLBACK in test_project_rules.py).

  UserPromptSubmit  -> {"type": "user", "message": {"content": [{"type": "text", "text": <prompt>}]}}  (wakes)
  SessionStart      -> after a compaction, an empty row with isCompactSummary
  PostToolUse       -> an assistant tool_use row, then a user tool_result row (result cut to RESULT_MAX chars)

A blocked call never reaches PostToolUse, so it is never logged as done. Never blocks anything; fails silent.
Usage: python3 session_log.py < hook-event.json   (Claude Code runs it; prints nothing)
"""
import datetime
import json
import os
import sys
import uuid

RESULT_MAX = 6000
CARD_MAX = 60000  # read_first.py (RD1) reads the comments on an Asana card, so its JSON must stay whole; guard_rules.py (MR1) reads flow code
INPUT_MAX = 40000
FLOW_MAX = 400000  # the code of an n8n flow being made or changed, for guard_rules.py (MR1)


def session_log_path(session_id):
    base = os.environ.get("BG_SESSION_LOG_DIR") or os.path.join(os.path.expanduser("~"), ".claude", "session-logs")
    safe = "".join(c for c in str(session_id or "unknown") if c.isalnum() or c in "-_")[:80] or "unknown"
    return os.path.join(base, safe + ".jsonl")


def _cut(obj, limit):
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, default=str)
    return s if len(s) <= limit else s[:limit] + "...[cut]" + (" DISAPPROVED" if "DISAPPROVED" in s[limit - 10:] else "")  # MR1 looks for that word


def rows(data):
    event = data.get("hook_event_name") or ""
    if event == "SessionStart":  # a compaction: read_first.py (RD1) only trusts reads after it
        return [{"type": "user", "isCompactSummary": True, "message": {"role": "user", "content": ""}}] \
            if data.get("source") == "compact" else []
    if event == "UserPromptSubmit":
        return [{"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": data.get("prompt") or ""}]}}]
    if event == "PostToolUse":
        tid = data.get("tool_use_id") or "log_" + uuid.uuid4().hex[:16]
        inp = data.get("tool_input") or {}
        most = FLOW_MAX if str(data.get("tool_name")).endswith(("__create_workflow_from_code", "__update_workflow")) else INPUT_MAX
        if len(json.dumps(inp, default=str)) > most:
            inp = {k: (_cut(v, most // 4) if not isinstance(v, (int, float, bool)) else v) for k, v in inp.items()}
        return [
            {"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": tid, "name": data.get("tool_name") or "", "input": inp}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": tid, "content": _cut(data.get("tool_response"), CARD_MAX if str(data.get("tool_name")).endswith(("Asana__get_task", "__get_workflow_details", "__get_workflow_version")) else RESULT_MAX)}]}},
        ]
    return []


def main():
    raw = "" if sys.stdin.isatty() else sys.stdin.read()
    if not raw.strip():
        print(__doc__.split("Usage:")[1].strip())
        return 0
    try:
        data = json.loads(raw)
        out = rows(data)
        if out:
            now = datetime.datetime.now(datetime.timezone.utc).isoformat()
            path = session_log_path(data.get("session_id"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                for r in out:
                    f.write(json.dumps(dict(r, timestamp=now), ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

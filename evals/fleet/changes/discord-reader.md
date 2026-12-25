# Live since 25 Dec 2026: one read-only Discord reader

Andy tapped "Turn it on now" on 25 Dec, 1:55 PM ET. n8n workflow `EPVyNUmMSZCfPEY7`, `BG Discord reader (read only)`.
Threads call it in 2 steps instead of building a throwaway workflow each time.

- Chat trigger, not public and never published: threads run it in manual mode with `triggerNodeName: "Channels asked for"` and
  `inputs: {"chatInput": "sales-eod sales-team"}`. Options: `until=2026-12-20`, `before=<message id>`, `limit=20`.
- It lists our server's channels first, and reads only ids from that list. Every call is a GET, so it can't post, edit or delete.
- The answer says which dates it covers and what it did not read. A failed read says "not checked"; a mistyped option reads nothing.
- No hook changes: running a workflow is already allowed; building one is what the hooks refuse.

Its two Code nodes are in `tests/fixtures/n8n/EPVyNUmMSZCfPEY7.json`, tested by `tests/property/test_discord_reader.py`.
With it go one memory note (`discord-read`), one line in MEMORY.md and one sentence in the project instructions (private setup `arms/live`).

Not read: side threads, forums, voice chats, other servers. The n8n answer wraps Discord's own reply headers; no bot key is in it.
Undo: archive the workflow, then take out the note, the line and the sentence.
A looser alternative, letting the hooks pass throwaway workflows that look read-only, was tried and dropped: it could be fooled.

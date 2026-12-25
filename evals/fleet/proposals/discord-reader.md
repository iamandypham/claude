# Proposed: one read-only Discord reader (not built, waits for Andy)

One n8n workflow, `BG Discord reader (read only)`. Threads call it in 2 steps instead of building a throwaway workflow each time.

- Chat trigger, not public and never published: threads run it in manual mode with `inputs: {"chatInput": "sales-eod sales-team"}`.
- A fixed map of channel names to ids. An unknown name returns the list.
- One HTTP node per channel: `GET https://discord.com/api/v10/channels/<id>/messages?limit=100` with the existing bot credential. No other method,
  no other address, so it can't post, edit or delete.
- No hook changes: running a workflow is already allowed; building one is what the hooks refuse.

With it go one memory note (`discord-read`), one line in MEMORY.md and one sentence in the project instructions. The exact texts are in the
private setup `arms/reader`: compare with `diff -r arms/current arms/reader`. That diff also holds two small MEMORY.md fixes that aren't about
Discord: the offer line said "we don't run ads" (Andy, 19 Dec: "yes, we do run ads"), and the one-paragraph rule for teammate notes had no link.

Test before use: run it once on a real channel and compare with what Discord shows. The eval only proves that agents use it well.
A looser alternative, letting the hooks pass throwaway workflows that look read-only, was tried and dropped: it could be fooled.

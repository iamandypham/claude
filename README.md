# claude

Claude Code project config for BusinessGrowR.

## MCP servers (`.mcp.json`)

- **apify** — Apify's hosted MCP (`mcp.apify.com`), scoped to the `apify/instagram-scraper` actor.
  It reads the token from the `APIFY_TOKEN` environment variable. Set it as an API credential /
  environment variable in the Claude Code cloud environment settings (never commit the token).
  A new session picks up both the variable and the server.

## Checks

`sh tools/check.sh` runs every enforced rule (lints + tests); CI runs it on each push. `evals/ablation-2026-12-04/` holds the run that decided which agent text stays.

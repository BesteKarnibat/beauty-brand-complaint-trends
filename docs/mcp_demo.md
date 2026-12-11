# Demo: Claude over the MongoDB MCP server

Claude Desktop talks to the `beauty` database on MongoDB Atlas through the official
[MongoDB MCP server](https://github.com/mongodb-js/mongodb-mcp-server) (`mongodb-mcp-server` 3.5.0).
You ask a question in plain English; Claude writes the MQL (find, aggregate, Atlas Search), runs it
through the server, and answers. Every answer below was checked against the Spark mart or query 04.

## Safety: why it can't change anything

| Lock | How |
|---|---|
| Read-only server | started with `--readOnly`: insert, update and delete tools are not offered at all (tested: `insert-many` → "Tool not found") |
| Read-only Atlas user | connects as the same read-only user as the dashboard (`MONGODB_URI_RO`) |
| No secret in any config | [`mongo/mcp_server.sh`](../mongo/mcp_server.sh) reads the URI from `.env` at start-up; the Claude config only names the script |
| Nothing extra leaves the machine | MongoDB telemetry off; the Atlas admin tools disabled |
| Privacy | ask for counts, rates and review text, not user IDs (the reviews carry the dataset's anonymised `user_id`) |

## Setup (once)

1. `.env` has `MONGODB_URI_RO` (the read-only user). Node.js is installed (`npx`).
2. Claude Desktop config (`~/Library/Application Support/Claude/claude_desktop_config.json`) has:
   ```json
   "mongodb-beauty": {
     "command": "/bin/bash",
     "args": ["/absolute/path/to/beauty-brand-complaint-trends/mongo/mcp_server.sh"]
   }
   ```
3. Quit and reopen Claude Desktop. In a new chat, the tools menu lists **mongodb-beauty**.
4. Test without Claude: `bash mongo/mcp_server.sh --dryRun` prints the settings (it shows the URI, so
   don't run it on camera).

## Demo script (~75 seconds)

Ask these in order in a new Claude Desktop chat. Approve each tool call when asked.

| # | Ask Claude | Expected answer | Checked against |
|---|---|---|---|
| 1 | *"Using the mongodb-beauty tools, what collections are in the beauty database and how many documents does each have?"* | reviews 190,711 · famous_reviews 379,300 · complaint_label 1,100 · famous_complaint_label 1,000 · live_reviews 7,584 | Atlas counts in the README |
| 2 | *"In beauty.reviews, what share of TecUnite's reviews were 1–2 stars in 2019 and in 2022?"* | 2019: 1,012 reviews, 17.5% · 2022: 998 reviews, **63.4%** (633) | Spark mart `brand_year_metrics` (998, 0.6343) |
| 3 | *"Using complaint_label, how did Irish Spring's complaint mix change from 2019 to 2022? Which label grew most?"* | `formula_change` 2 → 17 of 50 (**4% → 34%**) | Query 04 |
| 4 | *"Use Atlas Search on the review_text index: how many 2022 low-star Alba Botanica reviews mention 'spray'? Quote two short ones, no user IDs."* | **236** reviews; quotes about sprayers that won't spray | Query 05 |

What to say: *"This is the AI step working over the database directly: Claude writes the aggregation,
the MCP server runs it read-only, and the answer matches the number Spark computed: 63.4%."*

## If something goes wrong

- **No mongodb-beauty tools in Claude:** fully quit Claude Desktop (⌘Q) and reopen; check
  `~/Library/Logs/Claude/mcp-server-mongodb-beauty.log`.
- **Slow first answer:** the first start downloads the server with `npx` (~20 s); later starts are quick.
- **Connection refused:** Atlas Network Access must allow your current IP.

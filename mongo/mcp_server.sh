#!/usr/bin/env bash
# Starts the official MongoDB MCP server (mongodb-mcp-server) for the Claude demo:
# Claude asks questions in plain English and queries the `beauty` database on Atlas.
#
# Two locks keep it read-only: the server runs with --readOnly (write tools are not
# offered), and it connects as the read-only Atlas user (MONGODB_URI_RO, the same
# user the dashboard uses). The connection string is read from .env at start-up, so
# it never appears in the Claude config file, the process list or on screen.
#
# Used by Claude Desktop (see docs/mcp_demo.md). Test by hand: bash mongo/mcp_server.sh --dryRun
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"   # Claude Desktop starts with a minimal PATH

URI=$(grep '^MONGODB_URI_RO=' .env | cut -d= -f2- | sed -e "s/^['\"]//" -e "s/['\"]$//")
if [ -z "$URI" ]; then echo "MONGODB_URI_RO is missing from .env" >&2; exit 1; fi
export MDB_MCP_CONNECTION_STRING="$URI"
export MDB_MCP_TELEMETRY=disabled          # send no usage data to MongoDB
export MDB_MCP_DISABLED_TOOLS=atlas        # Atlas admin tools are not needed (and have no API key)

exec npx -y mongodb-mcp-server@3.5.0 --readOnly "$@"

"""Run FixFair as an MCP server over stdio, so a homeowner's own assistant can book through FixFair.

    python scripts/fixfair_mcp.py                 # acts for the demo homeowner HO1
    FIXFAIR_HOMEOWNER=HO2 python scripts/fixfair_mcp.py

Connect from Claude Code:
    claude mcp add fixfair -- python /path/to/repo/scripts/fixfair_mcp.py
Or add it to Claude Desktop's claude_desktop_config.json (see the Outside agents page for the snippet).
Hold requests show up on the Outside agents page of the FixFair app for the homeowner to approve.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from app.features.mcp_server import build_server    # noqa: E402

if __name__ == "__main__":
    build_server(os.environ.get("FIXFAIR_HOMEOWNER", "HO1"), client_name="MCP client (stdio)").run("stdio")

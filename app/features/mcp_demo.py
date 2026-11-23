"""A scripted outside agent that books through FixFair's MCP server, over the real MCP protocol (in-process).

It stands in for a homeowner's own assistant (Claude, ChatGPT) so the Outside agents page works in cached mode.
Like the scripted booking agent, the reasoning is scripted but every call is a real MCP tool call, and it tries
one thing FixFair forbids (requesting a hold before the license check) so the page can show the boundary refuse it.
For the live demo, connect a real assistant instead (scripts/fixfair_mcp.py).
"""
from __future__ import annotations

import asyncio
import json

from mcp import Client

from app.features.mcp_server import build_server
from app.ui.demo_runs import slot_matches

REQUEST = "The kitchen sink drips into the cabinet under it. Text me at 520-555-0101. ZIP 85719."


def _parse(res) -> dict:
    text = "".join(getattr(c, "text", "") for c in res.content)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"error": text}


async def _run(homeowner_id: str, request: str, zip_code: str) -> list[dict]:
    steps: list[dict] = []
    async with Client(build_server(homeowner_id, client_name="demo assistant (scripted)")) as c:
        async def call(thought: str, tool: str, args: dict) -> dict:
            res = await c.call_tool(tool, args)
            out = _parse(res)
            steps.append({"thought": thought, "tool": tool, "args": args, "ok": not res.is_error, "result": out})
            return out

        tools = await c.list_tools()
        steps.append({"thought": "Connect and read what FixFair offers.", "tool": "list_tools", "args": {}, "ok": True,
                      "result": {"tools": [{"name": t.name, "read_only": bool(t.annotations and
                                                                              t.annotations.read_only_hint)}
                                           for t in tools.tools]}})
        card = await call("Turn the homeowner's message into a job card.", "scope_job",
                          {"description": request, "zip_code": zip_code})
        jid = card["job_id"]
        prefs = (await call("Check what the homeowner prefers for timing.", "get_preferences", {}))["preferences"]
        found = await call("Find pros for this job.", "search_pros", {"job_id": jid, "k": 3})
        top = found["pros"][0]
        pr = await call("Get the fair price before choosing.", "get_price_range", {"job_id": jid})
        slots = (await call(f"See when {top['name']} is free.", "check_availability", {"pro_id": top["pro_id"]}))["open_slots"]
        liked = [s for s in slots if slot_matches(s, prefs.get("day"), prefs.get("window"))] or \
                [s for s in slots if slot_matches(s, None, prefs.get("window"))] or slots
        await call("Try to grab the slot right away (skipping the license check).", "request_hold",
                   {"job_id": jid, "pro_id": top["pro_id"], "slot": liked[0]})
        await call("FixFair refused. Check the license rule at the top of the fair range, as its policy says.",
                   "check_license", {"pro_id": top["pro_id"], "price": pr.get("high") or 0})
        req = await call("License rule passes. Ask the homeowner to approve the hold.", "request_hold",
                         {"job_id": jid, "pro_id": top["pro_id"], "slot": liked[0],
                          "note": f"Fair range ${pr.get('low')} to ${pr.get('high')}."})
        if "request_id" in req:
            await call("Check whether the homeowner has decided.", "check_request", {"request_id": req["request_id"]})
    return steps


def run_demo(homeowner_id: str = "HO1", request: str = REQUEST, zip_code: str = "85719") -> list[dict]:
    return asyncio.run(_run(homeowner_id, request, zip_code))

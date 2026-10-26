"""Booking Agent: plan -> human approval -> ReAct loop over mock tools, trace timeline, hard step cap.
Owner: open, claim it on GitHub  |  Chapter 5
Status: stub. Replace the cached logic with the real model call; keep the signature."""
MAX_STEPS = 8
TOOLS = ["search_pros", "check_availability", "get_price_range", "check_license", "hold_slot"]

def plan(card):
    raise NotImplementedError("TODO: return the plan for the user to approve")

def run(card, approved_plan):
    raise NotImplementedError("TODO: ReAct loop, return a list of trace steps")

"""Extension: FixFair as an MCP server (app/features/mcp_server.py). A homeowner's own assistant books through FixFair's
tools, under FixFair's rules; holds wait for the homeowner's approval here."""
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from app.features import mcp_demo, mcp_server
from app.shared.governance import redact
from app.ui.components import (annotations_on, args_line, chapter_footer, clean, interactions_row, label, mark_visited,
                               md, memory_store, next_step_link, safe_md)

PAGE = "app_pages/outside_agents.py"
ROOT = Path(__file__).resolve().parents[2]
mark_visited(PAGE)
mem = memory_store()
hid = mem.homeowner_id

st.title("Outside agents", icon=":material/hub:")
with st.container(horizontal=True, gap="small"):
    if annotations_on():
        st.badge("Extension: MCP server", icon=":material/school:", color="primary")
    st.badge("Holds need your approval here", icon=":material/front_hand:", color="green")
    st.badge("No payment tool", icon=":material/lock:", color="green")
st.caption(label("Homeowners will send their own AI assistants to shop (Bichler, Agentic markets, 2026). FixFair exposes "
                 "its search, fair price and license check as an MCP server, the standard way assistants like Claude and "
                 "ChatGPT connect to outside tools. FixFair's rules run at that boundary, in code.",
                 "Homeowners will send their own AI assistants to shop. Assistants like Claude and ChatGPT can use "
                 "FixFair's search, fair price and license check, and FixFair's rules always apply."))
interactions_row([(7, "an outside agent uses Find a pro, Fair price and the license rule; its hold request waits "
                      "for you, then goes to memory")])

requests = [r for r in mcp_server.load_requests() if r["homeowner_id"] == hid]
pending = [r for r in requests if r["status"] == "pending"]
tab_demo, tab_queue, tab_log, tab_connect = st.tabs([
    ":material/smart_toy: Demo assistant", f":material/inbox: Approval queue ({len(pending)})",
    ":material/receipt_long: Audit log", ":material/cable: Connect your assistant"])

# ---- demo -------------------------------------------------------------------------------------
with tab_demo:
    st.caption(label("A scripted assistant stands in for Claude or ChatGPT so this works without a key. Every step is a "
                     "real MCP tool call to the FixFair server. It tries one forbidden step on purpose.",
                     "A sample assistant shows how this works. Every step is a real call to FixFair's tools. It tries "
                     "one forbidden step on purpose."))
    req = st.text_area("The homeowner tells their assistant", mcp_demo.REQUEST, height=70)
    if st.button("Run the assistant", type="primary", icon=":material/play_arrow:"):
        st.session_state["mcp_steps"] = mcp_demo.run_demo(hid, req)
        st.rerun()
    steps = st.session_state.get("mcp_steps")
    if steps:
        for i, s in enumerate(steps, 1):
            call = f"Call {i}  ·  {s['tool']}" + ("" if s["ok"] else "  ·  refused")
            with st.status(call, type="step", state="complete" if s["ok"] else "error", expanded=not s["ok"] or i <= 2):
                st.markdown(md(f":material/psychology: **Assistant.** {clean(s['thought'])}"))
                shown = {k: redact(v) if isinstance(v, str) else v for k, v in s["args"].items()
                         if annotations_on() or not k.endswith("_id")}      # ids are display-only noise when off
                if shown:
                    st.markdown(md(f":material/build: `{s['tool']}`  ·  {args_line(shown)}"))
                r = s["result"]
                if not s["ok"]:
                    st.badge("Refused at FixFair's boundary", icon=":material/block:", color="red")
                    st.caption(safe_md(r["error"].replace("Error executing tool request_hold: ", "")))
                elif s["tool"] == "list_tools":
                    with st.container(horizontal=True, gap="small"):
                        for t in r["tools"]:
                            st.badge(t["name"], color="blue" if t["read_only"] else "orange",
                                     icon=":material/visibility:" if t["read_only"] else ":material/edit:")
                    st.caption("Blue tools are annotated read-only, so a host can run them without asking. "
                               "request_hold is the only one that changes anything, and it only makes a request.")
                elif s["tool"] == "scope_job":
                    st.write(md(f"**{r['issue']}** ({r['trade']}), safety label **{r['safety_label']}**"))
                    for n in r["notes"]:
                        st.badge(n, icon=":material/visibility_off:", color="orange")
                elif s["tool"] == "get_preferences":
                    st.write(safe_md(f"Shared: {r['summary']}"))
                    st.badge("Withheld: " + ", ".join(r["withheld"]), icon=":material/shield_lock:", color="green",
                             help="The budget is the homeowner's negotiating position; history is private.")
                elif s["tool"] == "search_pros":
                    cols = ["pro_id", "name", "rating", "roc_licensed", "why"]
                    st.dataframe(pd.DataFrame(r["pros"])[cols if annotations_on() else cols[1:]],
                                 hide_index=True, width="stretch")
                elif s["tool"] == "request_hold":
                    st.badge(label(f"Request {r['request_id']}: pending your approval", "Request pending your approval"),
                             icon=":material/hourglass_top:",
                             color="orange")
                    st.caption(r["message"])
                else:
                    st.write(safe_md(r.get("summary") or r.get("message") or json.dumps(r)))
        st.info("The request is waiting for you in the **Approval queue** tab.", icon=":material/inbox:")

# ---- approval queue ---------------------------------------------------------------------------
with tab_queue:
    st.caption("The only way an outside agent's hold becomes real. This page is FixFair's, not the assistant's, so the "
               "assistant can't approve its own request.")
    if not pending:
        st.info("No hold requests waiting. Run the demo assistant or connect your own.", icon=":material/inbox:")
    for r in pending:
        with st.container(border=True):
            pid = label(f" ({r['pro_id']})", "")
            st.markdown(md(f"**{clean(r['pro_name'])}**{pid} for **{clean(r['issue'].lower())}**, "
                           f"{clean(r['slot'])}"))
            st.caption(md(label(f"From: {r['client']} · session {r['session']} · {r['created']}",
                                f"From: {r['client']} · {r['created']}")
                          + (f" · note: {clean(r['note'])}" if r["note"] else "")
                          + (" · instruction-like text removed from the note" if r["note_screened"] else "")))
            with st.container(horizontal=True):
                st.button("Approve hold", key=f"ok_{r['request_id']}", type="primary", icon=":material/check:",
                          on_click=mcp_server.decide, args=(r["request_id"], True, hid))
                st.button("Reject", key=f"no_{r['request_id']}", icon=":material/close:",
                          on_click=mcp_server.decide, args=(r["request_id"], False, hid))
    done = [r for r in requests if r["status"] != "pending"]
    if done:
        st.markdown("**Decided**")
        st.dataframe(pd.DataFrame(done)[["status", "pro_name", "issue", "slot", "client", "decided"]], hide_index=True,
                     width="stretch")
        st.caption(label("Approved holds are saved to your memory as a booking (Interaction 7). No deposit: money only "
                         "moves on the Negotiate page after your approval.",
                         "Approved holds are saved to your memory as a booking. No deposit: money only moves on the "
                         "Negotiate page after your approval."))

# ---- audit log --------------------------------------------------------------------------------
with tab_log:
    log = pd.DataFrame(mcp_server.load_audit(homeowner_id=hid))
    if log.empty:
        st.caption("No outside-agent calls yet.")
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Tool calls", len(log), border=True)
        m2.metric("Refused at the boundary", int((log.result == "refused").sum()), border=True)
        m3.metric("Sessions", log.session.nunique(), border=True)
        m4.metric("Hold requests", int((log.tool == "request_hold").sum() - (
            (log.tool == "request_hold") & (log.result == "refused")).sum()), border=True)
        cols = ["when", "client", "session", "tool", "result", "detail"]
        st.dataframe(log.iloc[::-1][cols if annotations_on() else [c for c in cols if c != "session"]], hide_index=True,
                     width="stretch")
        st.caption(f"Arguments are redacted before they are logged. Each session is capped at {mcp_server.MAX_CALLS} "
                   "tool calls. Monitoring signal: the share of refused calls per client; a client that keeps hitting "
                   "the license guard gets reviewed.")

# ---- connect ----------------------------------------------------------------------------------
with tab_connect:
    from app.shared import auth

    if auth.mode() != "demo":
        st.info("On a hosted FixFair, an assistant would connect to an HTTPS MCP endpoint and sign in with OAuth (the "
                "MCP spec's authorization flow), so it can only act for you. That endpoint is on the roadmap; the "
                "local commands below are for running FixFair on your own machine.", icon=":material/lock:")
    script = ROOT / "scripts" / "fixfair_mcp.py"
    st.markdown("**Claude Code**")
    st.code(f'claude mcp add fixfair -- "{sys.executable}" "{script}"', language="bash")
    st.markdown("**Claude Desktop** (Settings → Developer → Edit config, then restart)")
    st.code(json.dumps({"mcpServers": {"fixfair": {"command": sys.executable, "args": [str(script)],
                                                   "env": {"FIXFAIR_HOMEOWNER": hid}}}}, indent=2), language="json")
    st.caption("Then ask your assistant something like: \"My kitchen sink drips under the cabinet, I'm in 85719. "
               "Find me a fair-priced plumber on FixFair and request a Saturday morning slot.\" The hold shows up in the "
               "Approval queue here.")
    st.markdown("**The tools and the rule on each**")
    st.dataframe(pd.DataFrame([
        {"Tool": "scope_job", "Kind": "read", "Rule at the boundary": "Text redacted for PII and screened before use"},
        {"Tool": "search_pros", "Kind": "read", "Rule at the boundary": "Bios screened; safety jobs forced to licensed pros"},
        {"Tool": "get_price_range", "Kind": "read", "Rule at the boundary": "Every number cites past job ids"},
        {"Tool": "check_license", "Kind": "read", "Rule at the boundary": "Arizona ROC rule in code"},
        {"Tool": "check_availability", "Kind": "read", "Rule at the boundary": "Mock calendar"},
        {"Tool": "get_preferences", "Kind": "read", "Rule at the boundary": "Day, window and ZIP only; budget and history withheld"},
        {"Tool": "request_hold", "Kind": "request", "Rule at the boundary": "Only after check_license passes; real slot only; you approve here"},
        {"Tool": "check_request", "Kind": "read", "Rule at the boundary": "Own homeowner's requests only"},
        {"Tool": "(none)", "Kind": "-", "Rule at the boundary": "No payment, deposit, negotiation or messaging tool exists"},
    ]), hide_index=True, width="stretch")

next_step_link(PAGE)
chapter_footer()

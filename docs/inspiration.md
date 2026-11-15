# UI inspiration: public repos we borrowed ideas from

Researched Oct 30, 2026 for the front interface (branch `frontend-ui`). We borrowed **patterns only**. No code was copied from any repo below. Licenses were checked through the GitHub API on the same day.

| Repo | License | What we took (idea only) | Where it shows up in FixFair |
|---|---|---|---|
| [openai/openai-cs-agents-demo](https://github.com/openai/openai-cs-agents-demo) | MIT | Its guardrail panel shows each guardrail as a small card that turns red when it trips, next to the chat. | Green or red verdict badges for the safety judge, license gate, PII redaction and injection screen. The "Before any money moves" pair of gate cards on the Negotiate page. |
| [langchain-ai/streamlit-agent](https://github.com/langchain-ai/streamlit-agent) | Apache-2.0 | Showing an agent's thought, tool call and observation as separate collapsible steps in Streamlit, instead of one log. | The Booking agent trace: one step per loop, each with Thought, Action (tool name plus arguments) and Observation rendered as a table or badge. Built with Streamlit's native `st.status(type="step")`. |
| [SAIL-Research-Lab/AgenticPay](https://github.com/SAIL-Research-Lab/AgenticPay) | MIT | Buyer and seller negotiation as rounds over a shared contract, with a hard `max_rounds` cap and a time cost for each extra round. | The Negotiate page: a round cap control, one shared deal panel both agents write to, and a monitoring tab (agreement rate, rounds, gate blocks). |
| [openai/openai-agents-python](https://github.com/openai/openai-agents-python) | MIT | Tracing as a first-class view: every run is a trace made of steps you can inspect, plus guardrails that sit outside the model. | Steps-used and outcome metrics under the trace; the deposit kept out of the agent's toolbox and run by page code after approval. |
| [arnaudmiribel/streamlit-extras](https://github.com/arnaudmiribel/streamlit-extras) | Apache-2.0 | Bordered metric cards and inline tags as a visual vocabulary for dashboards. | We got the same look natively (`st.metric(border=True)`, `st.badge`) so no extra package is needed. |

Course source used alongside these: the Chapter 5 lab `05_agents_lab.ipynb` (Prof. Zhang). Its `run_agent` and `next_action` loop, its mock mode (scripted reasoning, real tool execution) and its rule that the order tool stays out of the agent's toolbox are the model for `app/ui/demo_runs.py`.

**Looked at and not used:** [hari7261/Negotiation-MultiAgent](https://github.com/hari7261/Negotiation-MultiAgent) (buyer, seller and mediator agents in a Flask app). It has no license file, so nothing from it was used, not even layout.

**Design system:** the Streamlit skill guidance in this workspace (native components, theme in `.streamlit/config.toml`, Material icons, sentence case). Fonts are Fraunces, Inter and JetBrains Mono from Google Fonts (SIL Open Font License).

# prompts.md

Every system prompt in the app, with at least two documented iterations each (brief, section 6).

Template for each prompt:

## <Agent or feature name> (Ch. N)
- File: `app/...`
- Model: gpt-4o-mini
### v1 (date, author)
```
<system prompt text>
```
What went wrong / why it changed:
### v2 (date, author)
```
<system prompt text>
```

_No prompts yet. The first entry will be the Ch. 3 Safety & Triage labeler._

## Front interface build (Oct 30, 2026): a build prompt, not a system prompt in the app
- Tool: Claude Code (Claude Opus 5.5), MIS 552 course agent, run by Dami
- Prompt (Dami, verbatim): "i want you to start to build the front interface for the 552 project. add all the things in class that the lecturer said in class make the front interface very beautiful and very good look for github repos online that would help to improve the project"
- What it generated: the seven-page Streamlit UI on branch `frontend-ui` (see AI_USE_LOG.md, Oct 30 row).
- Note for prompt owners: the booking agent and the two negotiation agents on screen are **scripted cached replays** (`app/ui/demo_runs.py`), so they have no system prompt yet. When issues #4, #5 and #6 land, their real system prompts go in this file with two versions each, as the brief requires.

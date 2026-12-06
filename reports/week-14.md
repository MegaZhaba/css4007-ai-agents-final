# Semester Week 14 Progress Report

## Completed Work

- **Agent loop with tool calling** (`studypath/agent.py`): the model gets the seven tool definitions, chooses which tools to call, the application runs them through `Toolbox.invoke`, and the results go back to the model. This repeats until the model gives a final answer or a limit stops the run.
- **Explicit execution state** (`AgentState`): goal, constraints, step count, tool call count, failed calls in a row, the last `validate_plan` result and the list of errors.
- **Execution limits** (`studypath/config.py`): `MAX_STEPS = 12`, `MAX_TOOL_CALLS = 30`, `MAX_TOOL_ERRORS = 3`. Each limit has a stop reason.
- **Stop reasons and outcome check**: a run ends as `completed`, `unverified`, `partial` or `failed`. A planning request is `completed` only if the last `validate_plan` call accepted a plan. If the model presents a plan that was not checked, or a check failed, the run is `unverified`.
- **Error handling**: a failed tool call goes back to the model as an error result (`is_error`) with a short code, so the model can correct the call. Too many failures in a row stop the run. A model failure stops the run with a clear message.
- **Replanning**: the system prompt tells the model to change the plan when a tool reports a conflict, a full section or a missing prerequisite. A test runs this case: the first plan has a time conflict, the second plan passes.
- **Execution trace** (`studypath/trace.py`): one JSON line for each event (start, constraints, each model turn, each tool call with its arguments and result, each error, finish). Keys that name a secret are replaced with `[REDACTED]`. Run logs go to `runs/`, which git ignores.
- **Command line**: `python -m studypath --student s1001 "<goal>"` now runs the full agent and prints the answer, the status and the trace file.
- **Tests**: 21 new agent tests, 152 in total. They cover three of the four mandatory guardrail situations from A.md in a first form: an unauthorized tool request, repeated tool failure and the execution limits (steps and tool calls). The prompt-injection test is not written yet.

## Important Commits

- "Add agent loop with tool calling, limits and execution trace (Weeks 13–14)" — everything listed above, plus the Week 13 and Week 14 reports.
- `bb1dfd0` (Week 12) — the tools that the agent now calls.

## Current Functionality

- The complete agent workflow runs end to end with the scripted fake model in the tests: goal → constraints → tool calls → replanning → validated plan → answer, with a trace.
- **The real Claude API has still not been called**, because there is no API key on my machine. Without a key, the command line stops with "The model is not available ... Set LLM_API_KEY in .env". So it is not yet shown that the real model chooses the tools well. This is the biggest open risk.
- Not built yet: the write tools `save_plan` and `register_sections` with human approval, `get_registration`, and explicit prompt-injection tests (Week 15).
- The research paper for the A-level presentation is **not selected yet**. `reports/paper-selection.md` is still empty, although the course asks for it in Week 14.

## Problems Encountered

- The model's answer can contain thinking blocks. They must go back to the API unchanged in the next request, or the request can fail.
- The tool results of one model turn must go back together. If they are split into several messages, the model learns to make fewer parallel calls.
- The model can describe a plan in its final answer without calling `validate_plan`. A plain "finished" status would then report an unchecked plan as a success.
- Without a key, the first version of the command line said "I could not understand the request", which hid the real cause.
- A test helper stored a reference to the message list, so the recorded calls changed after the agent added new messages, and five tests failed.

## Solutions

- The adapter keeps the model's original content blocks, and the loop sends them back unchanged. A test checks this.
- All tool results of one turn go back in one user message, each linked to its call by id.
- The loop checks the outcome itself: only a plan that `validate_plan` accepted gives `completed`. Everything else is `unverified`.
- A model error now gives its own stop reason (`llm_error`) and the real message.
- The test helper now stores a copy of the message list.
- To check that the tests catch real errors, I broke the outcome check and the error counter on purpose. The tests failed both times.

## What I Learned

- In an agent, the application, not the model, must decide when a run is finished and whether the result is verified.
- Limits need a stop reason and a status each, so that a stopped run is never reported as a success.
- A trace that records arguments and results makes it possible to explain every decision of a run afterwards.
- AI assistance disclosure: the code and tests in this commit were written with Claude Code (an AI coding assistant).

## Next Week

- Get an API key and run the full agent on the example requests from the proposal with the real model. Record the results.
- Select the research paper (released 22 June–22 December 2026) and complete `reports/paper-selection.md`.
- Add `save_plan`, `register_sections` and `get_registration` with a human approval step that the model cannot skip.
- Add the prompt-injection test (a course description with hidden instructions) and complete the four mandatory guardrail tests.
- Complete `reports/week-15.md`.

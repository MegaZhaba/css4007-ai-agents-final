# Semester Week 13 Progress Report

## Completed Work

No commits were made in the Week 13 window (23–29 November). The Week 13 milestone (tool calling through the model and trace logging) was not done in this week. It was done in Week 14 and is described in `reports/week-14.md`.

## Important Commits

None in this window. The last commit before it is `bb1dfd0` (Week 12, 22 November). The next commit is the Week 14 commit (6 December).

## Current Functionality

At the end of Week 13 the state was the same as at the end of Week 12: seven read-only tools with argument validation and deterministic planning checks, run from the command line without the model. The model did not call the tools, and the real Claude API was not tested.

## Problems Encountered

- No progress was committed in this week, so the plan fell one week behind.
- There was still no API key, so the integration with the real model could not be tested.

## Solutions

- The Week 13 and Week 14 work was done together in the Week 14 commit, so the project is back on the schedule of the proposal for the agent loop.
- The remaining schedule is now tighter: approval for write actions moved from Week 14 to Week 15, together with the guardrails.

## What I Learned

- A week without commits is visible in the history and in the reports. Small regular commits are safer than one large commit at the end of a week.

## Next Week

- Week 14: connect the tools to the model, add the agent loop with explicit state, limits and stop reasons, and add the execution trace.
- Select the research paper for the A-level presentation.

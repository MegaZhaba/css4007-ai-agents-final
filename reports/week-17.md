# Semester Week 17 Progress Report

## Completed Work

- **Final check from a fresh clone** (21 December): I installed the project by the instructions in `studypath/README.md`, checked the data, ran the tests and sent new requests to the real model (`qwen3:8b`).
- **Bug found and fixed:** a second registration request for the same semester got the answer "you are not registered", but the student was already registered. The application now reads the registration before the tool loop and answers with the registered sections.
- **Demo rehearsal with the final code:** the planned demo request ended with a verified registration of 5 sections (16 credits). The same request again got the correct "already registered" answer.
- **Presentation:** the slides on SPILLWAY are in `reports/spillway-slides.pdf`.
- **Tests:** 2 new cases, 220 in total.

## Important Commits

- `87d4d2c` — correct answer for a student who is already registered.
- "Add the Week 17 report and the presentation slides" — this report. It is the final commit, and its hash is submitted with the link.

## Current Functionality

The project is complete for the demonstration: goal → constraints → tools → checked plan → approval → registration → verification, with limits, guardrails and a trace for every run. The details and the evaluation are in `reports/final-report.md`.

The evaluation numbers are from version `11905c4`. I did not repeat the 18 scenarios after the last fix. Each scenario starts with an empty registration database, so the new check does not change them.

Known weaknesses:

- The local model sometimes treats a question about a course as a planning request.
- The first run on new requests was 6 of 8. The later 8 of 8 is not independent, because I fixed the causes in between.
- The Claude adapter was never run against the live API.
- A student cannot change or cancel a registration.

## Problems Encountered

- The 18 evaluation scenarios did not find the registration bug, because every scenario starts with an empty database.

## Solutions

- I added tests that start with an existing registration and with a broken registration database.

## What I Learned

- A final check must repeat what a real user does, also the second time. An empty start state hides errors.
- AI assistance disclosure: the code, the tests, the slides and this report were written with Claude Code (an AI coding assistant).

## Next Week

The course project ends with the defense. Possible next steps are a larger set of new requests for the evaluation, a run with the Claude API, and a plan for more than one semester.

# StudyPath

Autonomous academic planning agent — see [reports/proposal.md](../reports/proposal.md) for the full design.

## What it does

A student writes a goal in plain language. The agent reads the student's record, lists the available sections, builds a semester plan, checks it, changes it when a check fails, and registers the student after approval.

- 10 tools (`studypath/tools.py`): 9 read-only tools and `register_sections`.
- Code, not the model, decides about prerequisites, conflicts, credits and free seats (`studypath/planning.py`).
- `register_sections` runs only if the exact plan passed `validate_plan` in the same run and a person typed `yes`.
- Limits, stop reasons and replanning (`studypath/agent.py`), and an execution trace for every run in `runs/`.

All university data is mock data.

## Setup

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
```

Then choose the model in `.env`:

- **Local model, no key:** install [Ollama](https://ollama.com), run `ollama pull qwen3:8b`, set `LLM_PROVIDER=ollama`. This is the configuration that was evaluated.
- **Claude:** set `LLM_PROVIDER=anthropic` and `LLM_API_KEY`. This adapter has automated tests, but it has not been run against the live API.

## Run

```bash
.venv/bin/python -m studypath --student s1001 "Plan my Spring 2027 semester with 15-18 credits, no classes before 10:00, and register me"
```

The agent prints its answer, the plan that passed the checks, the registered sections, the status (`completed`, `unverified`, `partial` or `failed`), the stop reason and the trace file. Registrations are stored in `state/registrations.db`. To start again from an empty system, delete that file.

Without a model:

```bash
.venv/bin/python -m studypath --check-data
.venv/bin/python -m studypath --student s1001 --tool list_available_sections --args '{"student_id": "s1001", "semester": "Spring 2027"}'
```

## Test and evaluate

```bash
.venv/bin/python -m pytest -q
LLM_PROVIDER=ollama .venv/bin/python evaluation/evaluate.py
```

The tests use a scripted fake model and need no network. The evaluation runs 10 scenarios with the real model and writes `evaluation/results.json`.

## Layout

| File | Purpose |
|---|---|
| `config.py` | Limits, default model, `.env` loading |
| `data.py` | Loads and validates the mock data |
| `llm.py` | `LLMClient` interface, `AnthropicClient`, `LLMError` |
| `ollama.py` | `OllamaClient` for a local model |
| `constraints.py` | Prompt, JSON schema, validation, `extract_constraints` |
| `planning.py` | Progress, prerequisites, conflicts, plan check |
| `tools.py` | `Toolbox`: tool definitions, argument validation, access limit |
| `registration.py` | Mock registration system (SQLite) |
| `agent.py` | Agent loop, state, limits, replanning, outcome check |
| `trace.py` | Execution trace (JSON Lines, secrets redacted) |
| `testing.py` | `ScriptedLLM` fake model for tests |
| `__main__.py` | Command line entry point |

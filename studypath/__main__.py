"""Command line entry point.

    python -m studypath --student s1001 "Plan my Spring 2027 semester, 15-18 credits, no classes before 10:00"
    python -m studypath --check-data
    python -m studypath --student s1001 --tool check_prerequisites --args '{"student_id": "s1001", "course_code": "CSS 320"}'
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime

from .agent import run_agent
from .config import REGISTRATIONS_DB, RUNS_DIR, load_env
from .data import DataError, load_dataset
from .llm import AnthropicClient, LLMClient, LLMError
from .ollama import OllamaClient
from .registration import RegistrationStore
from .tools import Toolbox, ToolError
from .trace import Trace


def create_client() -> LLMClient:
    provider = os.environ.get("LLM_PROVIDER") or "anthropic"
    if provider == "anthropic":
        return AnthropicClient()
    if provider == "ollama":
        return OllamaClient()
    raise LLMError(f"Unknown LLM_PROVIDER {provider!r}. Use anthropic or ollama.")


def ask_for_approval(summary: str) -> bool:
    """Show the action and accept only an explicit yes. No input (a closed stdin) means no."""
    print(f"\n--- Approval needed ---\n{summary}")
    try:
        return input("Register? Type yes or no: ").strip().lower() == "yes"
    except EOFError:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="studypath", description="StudyPath academic planning agent")
    parser.add_argument("goal", nargs="?", help="planning goal in plain language")
    parser.add_argument("--check-data", action="store_true", help="validate the mock data files and exit")
    parser.add_argument("--tool", metavar="NAME", help="run one tool directly, without the model")
    parser.add_argument("--args", default="{}", metavar="JSON", help="arguments for --tool as a JSON object")
    parser.add_argument("--student", default="s1001", metavar="ID", help="student to plan for (default: s1001)")
    args = parser.parse_args(argv)

    try:
        dataset = load_dataset()
    except DataError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    if args.check_data:
        print(
            f"Data OK: {len(dataset.courses)} courses, {len(dataset.sections)} sections, "
            f"{len(dataset.students)} students, {len(dataset.programs)} programs."
        )
        return 0
    if args.tool is not None:
        try:
            result = Toolbox(dataset, args.student).invoke(args.tool, json.loads(args.args))
        except json.JSONDecodeError as e:
            print(f"Error: --args is not valid JSON: {e}", file=sys.stderr)
            return 2
        except ToolError as e:
            print(f"Error ({e.code}): {e}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2))
        return 0
    if args.goal is None:
        parser.error("a goal is required (or use --check-data or --tool)")

    if args.student not in dataset.students:
        # Checked before the id becomes part of the trace file name.
        print(f"Error: unknown student {args.student!r}", file=sys.stderr)
        return 2
    load_env()
    try:
        llm = create_client()
    except LLMError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    trace = Trace(RUNS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{args.student}.jsonl")
    result = run_agent(args.goal, args.student, dataset, llm, trace=trace,
                       store=RegistrationStore(REGISTRATIONS_DB), approve=ask_for_approval)
    print(result.answer)
    # The next lines come from the state, not from the model's text.
    print("\nChecked plan:" + ("" if result.state.valid_plan else " none"))
    for section_id in result.state.valid_plan:
        s = dataset.sections[section_id]
        print(f"  {section_id}  {dataset.courses[s['course']]['title']}, {'/'.join(s['days'])} {s['start']}-{s['end']}")
    check = result.state.last_plan_check
    for warning in check["warnings"] if check and check["ok"] else []:
        print(f"  Note: {warning['message']}")
    print(f"Registered in this run: {', '.join(result.state.registered) or 'nothing'}")
    print(f"[status: {result.status}, stop reason: {result.stop_reason}, steps: {result.state.steps}, "
          f"tool calls: {result.state.tool_calls}, trace: {trace.path.relative_to(RUNS_DIR.parent)}]")
    return {"completed": 0, "unverified": 3, "partial": 3}.get(result.status, 1)


if __name__ == "__main__":
    sys.exit(main())

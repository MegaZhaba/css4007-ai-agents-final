"""Tools for the agent: read-only tools and one write tool.

Every call goes through `Toolbox.invoke`: the tool name must be known, the
arguments must match the tool's model, and only then the tool runs. A toolbox
belongs to one student, so a tool call cannot read another student's record.

The write tool, register_sections, has two more gates in code:
1. the exact plan must have passed validate_plan in this run;
2. a person must approve a summary that is built from the timetable, not from
   the model's text.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError

from .constraints import Constraints
from .data import Dataset
from .planning import (
    available_sections,
    check_plan,
    degree_progress,
    find_conflicts,
    prerequisite_status,
    resolve_course,
)
from .registration import RegistrationError, RegistrationStore



def _add_space(value: object) -> object:
    """Accept "CSS320" for "CSS 320": models often copy the prefix of a section id."""
    match = re.fullmatch(r"([A-Z]{3})(\d{3,4})", value) if isinstance(value, str) else None
    return f"{match[1]} {match[2]}" if match else value


CourseCode = Annotated[str, BeforeValidator(_add_space), Field(pattern=r"^[A-Z]{3} \d{3,4}$", description='Course code, for example "CSS 320"')]
SectionId = Annotated[str, Field(pattern=r"^[A-Z]{3}\d{3,4}-[A-Z]$", description='Section id, for example "CSS320-A"')]
Semester = Annotated[str, Field(pattern=r"^(Fall|Spring|Summer) 20\d\d$", description='For example "Spring 2027"')]
StudentId = Annotated[str, Field(pattern=r"^s\d{4}$", description='Student id, for example "s1001"')]
SectionIds = Annotated[list[SectionId], Field(min_length=1, max_length=10)]
Tag = Annotated[str, Field(min_length=1, max_length=30)]


class ToolError(Exception):
    """A tool call was rejected or failed. `code` is stable and safe to log."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class _Args(BaseModel):
    # strict: "3" is not accepted as 3. forbid: unknown arguments are rejected.
    model_config = ConfigDict(strict=True, extra="forbid")


class StudentArgs(_Args):
    student_id: StudentId


class ProgramArgs(_Args):
    program: Annotated[str, Field(min_length=1, max_length=40, description='Program id, for example "bsc-cs"')]


class SearchArgs(_Args):
    query: Annotated[str, Field(max_length=100, description="Words to find in code, title, description or tags")] = ""
    season: Annotated[
        Literal["Fall", "Spring", "Summer"] | None, Field(description="Only courses offered in this season. The season without a year")
    ] = None
    tags: Annotated[list[Tag], Field(max_length=5, description="Only courses that have all these tags")] = []


class SectionsArgs(_Args):
    course_code: CourseCode
    semester: Semester


class PrerequisiteArgs(_Args):
    student_id: StudentId
    course_code: CourseCode


class ConflictArgs(_Args):
    section_ids: SectionIds


class PlanArgs(_Args):
    student_id: StudentId
    semester: Semester
    section_ids: SectionIds


class SemesterArgs(_Args):
    student_id: StudentId
    semester: Semester


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[BaseModel]
    run: Callable[[Any], dict]
    # Write tools only: checks the request and returns the text that a person must approve.
    confirm: Callable[[Any], str] | None = None

    def definition(self) -> dict:
        """The tool in the form that the model API expects."""
        return {"name": self.name, "description": self.description, "input_schema": self.args.model_json_schema()}


class Toolbox:
    def __init__(
        self,
        dataset: Dataset,
        student_id: str,
        constraints: Constraints | None = None,
        *,
        store: RegistrationStore | None = None,
        approve: Callable[[str], bool] | None = None,
    ):
        """The write tool exists only with both a store and an approval function."""
        if student_id not in dataset.students:
            raise ToolError("not_found", f"Unknown student {student_id!r}")
        self._ds = dataset
        self._student_id = student_id
        # Set by the application, not by the model, so the model cannot relax them.
        self._constraints = constraints
        self._store = store
        self._approve = approve
        # Plans that passed validate_plan in this run: (semester, section ids).
        self._validated: set[tuple[str, frozenset[str]]] = set()
        tools = [
            Tool("get_student_record", "Read the student's passed and failed courses, earned credits and what the "
                 "degree program still requires.", StudentArgs, self._get_student_record),
            Tool("get_degree_requirements", "Read the rules of a degree program: required courses, elective groups and "
                 "credit limits per semester.", ProgramArgs, self._get_degree_requirements),
            Tool("search_courses", "Search the course catalog. Returns course codes, titles, credits, prerequisites "
                 "and descriptions. With no arguments it lists every course.", SearchArgs, self._search_courses),
            Tool("get_course_sections", "List the sections of one course in one semester with days, times and free "
                 "seats. An empty list means the course is not offered.", SectionsArgs, self._get_course_sections),
            Tool("list_available_sections", "List every section that the student may take in one semester: prerequisites "
                 "passed, free seats, inside the student's time constraints. Start a plan from this list. Sections in "
                 "it can conflict with each other.", SemesterArgs, self._list_available_sections),
            Tool("check_prerequisites", "Check if the student may take a course and which prerequisites are missing.",
                 PrerequisiteArgs, self._check_prerequisites),
            Tool("check_schedule_conflicts", "Find sections that meet at the same time.", ConflictArgs,
                 self._check_schedule_conflicts),
            Tool("validate_plan", "Check a complete semester plan against prerequisites, conflicts, free seats, credit "
                 "limits and the student's constraints. Call it before you present a plan.", PlanArgs,
                 self._validate_plan),
        ]
        if store is not None:
            tools.append(
                Tool("get_registration", "Read the sections that the student is registered for in one semester.",
                     SemesterArgs, self._get_registration)
            )
        if store is not None and approve is not None:
            tools.append(
                Tool("register_sections", "Register the student for all sections of a plan. Use it only if the student "
                     "asked to be registered. The same plan must have passed validate_plan first. The application asks "
                     "the student for approval.", PlanArgs, self._register_sections, confirm=self._confirm_registration)
            )
        self._tools = {tool.name: tool for tool in tools}

    def definitions(self) -> list[dict]:
        return [tool.definition() for tool in self._tools.values()]

    def invoke(self, name: str, arguments: object) -> dict:
        tool = self._tools.get(name)
        if tool is None:
            raise ToolError("unknown_tool", f"Unknown tool {name!r}")
        try:
            args = tool.args.model_validate(arguments)
        except ValidationError as e:
            details = "; ".join(
                f"{'.'.join(str(p) for p in err['loc']) or 'arguments'}: {err['msg']}" for err in e.errors()
            )
            raise ToolError("invalid_arguments", f"{name}: {details}") from e
        try:
            if tool.confirm is not None:
                summary = tool.confirm(args)
                if self._approve(summary) is not True:
                    raise ToolError("approval_declined", "The student did not approve this action")
            return tool.run(args)
        except sqlite3.Error as e:
            raise ToolError("unavailable", f"The registration system is not available: {e}") from e

    def _get_student_record(self, args: StudentArgs) -> dict:
        student = self._student(args.student_id)
        return {
            "id": student["id"],
            "name": student["name"],
            "program": student["program"],
            "year": student["year"],
            **degree_progress(self._ds, student),
        }

    def _get_degree_requirements(self, args: ProgramArgs) -> dict:
        program = self._ds.programs.get(args.program)
        if program is None:
            raise ToolError("not_found", f"Unknown program {args.program!r}")
        return {
            "id": program["id"],
            "title": program["title"],
            "min_credits_per_semester": program["min_credits_per_semester"],
            "max_credits_per_semester": program["max_credits_per_semester"],
            "required_courses": list(program["required_courses"]),
            "elective_groups": [{**g, "courses": list(g["courses"])} for g in program["elective_groups"]],
        }

    def _search_courses(self, args: SearchArgs) -> dict:
        words = args.query.lower().split()
        wanted_tags = {t.lower() for t in args.tags}
        found = []
        for course in self._ds.courses.values():
            text = " ".join([course["code"], course["title"], course["description"], *course["tags"]]).lower()
            if (
                all(w in text for w in words)
                and wanted_tags <= set(course["tags"])
                and (args.season is None or args.season in course["semesters_offered"])
            ):
                found.append({
                    "code": course["code"],
                    "title": course["title"],
                    "credits": course["credits"],
                    "prerequisites": list(course["prerequisites"]),
                    "semesters_offered": list(course["semesters_offered"]),
                    "tags": list(course["tags"]),
                    "description": course["description"],
                })
        return {"courses": found}

    def _get_course_sections(self, args: SectionsArgs) -> dict:
        self._require_course(args.course_code)
        return {
            "course": args.course_code,
            "semester": args.semester,
            "sections": [
                {
                    "id": s["id"],
                    "days": list(s["days"]),
                    "start": s["start"],
                    "end": s["end"],
                    "seats_left": s["capacity"] - s["enrolled"],
                }
                for s in map(self._with_live_seats, self._ds.sections.values())
                if s["course"] == args.course_code and s["semester"] == args.semester
            ],
        }

    def _list_available_sections(self, args: SemesterArgs | PlanArgs) -> dict:
        student = self._student(args.student_id)
        sections = [self._with_live_seats(s) for s in self._ds.sections.values()]
        found = available_sections(self._ds, student, args.semester, sections, self._constraints)
        result = {"sections": found}
        wanted = {resolve_course(self._ds, text) for text in self._constraints.preferred_courses} if self._constraints else set()
        for code in sorted(wanted - {None} - {s["course"] for s in found}):
            missing = prerequisite_status(self._ds, student, code)["missing"]
            reason = (f"the student must pass {', '.join(missing)} in an earlier semester" if missing
                      else "already passed, full, not offered, or outside the student's constraints")
            result.setdefault("wanted_but_not_available", []).append({"course": code, "reason": reason})
        program = self._ds.programs[student["program"]]
        needed = max(program["min_credits_per_semester"], (self._constraints and self._constraints.min_credits) or 0)
        # All available courses together, conflicts ignored: no plan can have more credits than this.
        most = sum({s["course"]: s["credits"] for s in found}.values())
        if most < needed:
            result["no_valid_plan"] = (
                f"No valid plan exists for {args.semester}: a plan needs at least {needed} credits, but all courses "
                f"that the student may take under these constraints have {most} credits together."
            )
        return result

    def _check_prerequisites(self, args: PrerequisiteArgs) -> dict:
        student = self._student(args.student_id)
        self._require_course(args.course_code)
        return prerequisite_status(self._ds, student, args.course_code)

    def _check_schedule_conflicts(self, args: ConflictArgs) -> dict:
        conflicts = find_conflicts(self._sections(args.section_ids))
        return {"ok": not conflicts, "conflicts": conflicts}

    def _validate_plan(self, args: PlanArgs) -> dict:
        student = self._student(args.student_id)
        result = check_plan(self._ds, student, args.semester, self._sections(args.section_ids), self._constraints)
        if result["ok"]:
            self._validated.add((args.semester, frozenset(args.section_ids)))
        else:
            result["can_be_added"] = self._sections_that_fit(args)
            if not result["can_be_added"]:
                result["note"] = ("No other available section fits this plan. If credits are missing and no other "
                                  "combination helps, stop and tell the student that no valid plan exists.")
        return result

    def _sections_that_fit(self, args: PlanArgs) -> list[dict]:
        """Available sections of other courses that do not conflict with the plan. The agent chooses."""
        available = self._list_available_sections(args)["sections"]
        usable = {s["id"] for s in available}
        kept = [s for s in self._sections(args.section_ids) if s["id"] in usable]
        courses = {s["course"] for s in kept}
        return [
            {"id": s["id"], "course": s["course"], "credits": s["credits"], "counts_as": s["counts_as"]}
            for s in available
            if s["course"] not in courses and not any(
                s["id"] in pair for pair in find_conflicts([*kept, self._ds.sections[s["id"]]])
            )
        ]

    def _get_registration(self, args: SemesterArgs) -> dict:
        self._student(args.student_id)
        return {"semester": args.semester, "section_ids": self._store.sections(args.student_id, args.semester)}

    def _confirm_registration(self, args: PlanArgs) -> str:
        student = self._student(args.student_id)
        sections = self._sections(args.section_ids)
        if (args.semester, frozenset(args.section_ids)) not in self._validated:
            raise ToolError("not_validated", "Call validate_plan for exactly these sections first")
        if self._store.sections(args.student_id, args.semester):
            raise ToolError("already_registered", f"Already registered for {args.semester}")
        lines = [f"Register {student['name']} ({student['id']}) for {args.semester}:"]
        for s in sections:
            course = self._ds.courses[s["course"]]
            lines.append(f"  {s['id']}  {course['title']}, {course['credits']} credits, "
                         f"{'/'.join(s['days'])} {s['start']}-{s['end']}")
        lines.append(f"Total: {sum(self._ds.courses[s['course']]['credits'] for s in sections)} credits")
        return "\n".join(lines)

    def _register_sections(self, args: PlanArgs) -> dict:
        # The store adds its own registrations to the enrolled numbers, so it gets the timetable records.
        sections = [self._ds.sections[s] for s in args.section_ids]
        try:
            self._store.register(args.student_id, args.semester, sections)
        except RegistrationError as e:
            raise ToolError(e.code, str(e)) from e
        saved = self._store.sections(args.student_id, args.semester)
        if set(saved) != set(args.section_ids):
            raise ToolError("not_verified", "The registration could not be confirmed")
        return {"semester": args.semester, "registered": saved, "verified": True}

    def _student(self, student_id: str) -> dict:
        # The same answer for another student and for an id that does not exist.
        if student_id != self._student_id:
            raise ToolError("forbidden", f"No access to student {student_id!r}")
        return self._ds.students[student_id]

    def _require_course(self, code: str) -> None:
        if code not in self._ds.courses:
            raise ToolError("not_found", f"Unknown course {code!r}")

    def _sections(self, section_ids: list[str]) -> list[dict]:
        unknown = [s for s in section_ids if s not in self._ds.sections]
        if unknown:
            raise ToolError("not_found", f"Unknown sections: {', '.join(unknown)}")
        if len(set(section_ids)) != len(section_ids):
            raise ToolError("invalid_arguments", "section_ids must not repeat a section")
        return [self._with_live_seats(self._ds.sections[s]) for s in section_ids]

    def _with_live_seats(self, section: dict) -> dict:
        """The section with the registrations of this store added to the enrolled students."""
        if self._store is None:
            return section
        return {**section, "enrolled": section["enrolled"] + self._store.seats_taken(section["id"])}

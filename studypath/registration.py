"""Mock registration system, stored in a local SQLite file.

The mock data files never change. This store holds only the registrations that
the agent makes. A registration is one transaction: all sections or none.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path


class RegistrationError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class RegistrationStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        with closing(self._connect()) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS registrations ("
                "student_id TEXT NOT NULL, semester TEXT NOT NULL, section_id TEXT NOT NULL, "
                "PRIMARY KEY (student_id, section_id))"
            )

    def _connect(self) -> sqlite3.Connection:
        # isolation_level=None: this module starts and ends its transactions itself.
        return sqlite3.connect(self._path, timeout=5, isolation_level=None)

    def sections(self, student_id: str, semester: str) -> list[str]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT section_id FROM registrations WHERE student_id = ? AND semester = ? ORDER BY section_id",
                (student_id, semester),
            )
            return [row[0] for row in rows]

    def seats_taken(self, section_id: str) -> int:
        with closing(self._connect()) as db:
            return _count(db, section_id)

    def register(self, student_id: str, semester: str, sections: list[dict]) -> None:
        """Register all sections or none. `sections` are records from the timetable."""
        with closing(self._connect()) as db:
            # IMMEDIATE takes the write lock first, so two runs cannot both take the last seat.
            db.execute("BEGIN IMMEDIATE")
            try:
                exists = db.execute(
                    "SELECT 1 FROM registrations WHERE student_id = ? AND semester = ?", (student_id, semester)
                ).fetchone()
                if exists:
                    raise RegistrationError("already_registered", f"Already registered for {semester}")
                for sec in sections:
                    if sec["enrolled"] + _count(db, sec["id"]) >= sec["capacity"]:
                        raise RegistrationError("section_full", f"{sec['id']} has no free seats")
                    db.execute(
                        "INSERT INTO registrations VALUES (?, ?, ?)", (student_id, semester, sec["id"])
                    )
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise


def _count(db: sqlite3.Connection, section_id: str) -> int:
    return db.execute("SELECT COUNT(*) FROM registrations WHERE section_id = ?", (section_id,)).fetchone()[0]

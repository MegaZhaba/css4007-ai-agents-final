"""Execution trace: one JSON object per line for each observable event of a run.

The trace records actions, tool arguments, outcomes, errors and the stop
reason. It never records credentials: values whose key names a secret are
replaced before they are written.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# "token(?!s)": "access_token" is a secret, "input_tokens" is a count.
SECRET_KEY = re.compile(r"(api[_-]?key|token(?!s)|secret|password|authorization)", re.IGNORECASE)


class Trace:
    def __init__(self, path: Path | None = None):
        self.events: list[dict] = []
        self.path = path
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("", encoding="utf-8")

    def log(self, event: str, **fields: Any) -> None:
        record = {"time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "event": event}
        record.update(_redact(fields))
        self.events.append(record)
        if self.path is not None:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: "[REDACTED]" if SECRET_KEY.search(str(k)) else _redact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact(v) for v in value]
    return value

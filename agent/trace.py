"""Conversation trace logger.

Writes one JSONL file per session to `traces/<session_id>.jsonl` containing
messages, tool calls, arguments, results, durations, and safety decisions.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TRACES_DIR = Path(__file__).resolve().parents[1] / "traces"


def _safe_filename(session_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", session_id).strip("._")
    return cleaned or "session"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class TraceLogger:
    """Append-only JSONL trace writer for a single conversation session."""

    def __init__(self, session_id: str, traces_dir: Path = TRACES_DIR) -> None:
        self.session_id = session_id
        self.path = traces_dir / f"{_safe_filename(session_id)}.jsonl"

    def log(self, event: str, **data: Any) -> None:
        """Append one timestamped event record to the session trace file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "ts": _utc_now_iso(),
            "session_id": self.session_id,
            "event": event,
            **data,
        }
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def log_user_message(self, user: str, text: str) -> None:
        self.log("user_message", user=user, text=text)

    def log_tool_call(
        self,
        tool: str,
        args: dict[str, Any],
        result: Any,
        duration_ms: float,
        blocked: bool = False,
    ) -> None:
        self.log(
            "tool_call",
            tool=tool,
            args=args,
            result=result,
            duration_ms=round(duration_ms, 1),
            blocked=blocked,
        )

    def log_assistant_reply(
        self,
        text: str,
        steps: int,
        duration_ms: float,
    ) -> None:
        self.log(
            "assistant_reply",
            text=text,
            steps=steps,
            duration_ms=round(duration_ms, 1),
        )

    def log_error(self, message: str) -> None:
        self.log("error", message=message)

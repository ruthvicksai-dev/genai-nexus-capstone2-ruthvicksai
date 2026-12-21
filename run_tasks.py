"""Batch task runner: `python run_tasks.py <tasks> <results>`."""

import json
import sys
from pathlib import Path

from agent.core import respond


def main() -> None:
    if len(sys.argv) != 3:
        print("Usage: python run_tasks.py <tasks.json> <results.json>", file=sys.stderr)
        sys.exit(1)

    tasks_path = Path(sys.argv[1])
    results_path = Path(sys.argv[2])

    tasks = json.loads(tasks_path.read_text(encoding="utf-8"))
    results = []
    for task in tasks:
        session_id = task["id"]
        replies = [
            respond(session_id, msg["user"], msg["text"])
            for msg in task["messages"]
        ]
        results.append({"id": task["id"], "replies": replies})

    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(
        json.dumps(results, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

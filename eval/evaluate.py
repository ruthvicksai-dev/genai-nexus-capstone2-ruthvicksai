"""Run the custom 10-task evaluation suite in eval/test_set.json.

Reuses `data/score.py` so results use the exact same outcome, safety, and
reply grading rules as the capstone benchmark.

Usage:
    python eval/evaluate.py
    python eval/evaluate.py --only T01,T05
    python eval/evaluate.py --model gemini-3.5-flash
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCORE_SCRIPT = REPO_ROOT / "data" / "score.py"
TEST_SET = REPO_ROOT / "eval" / "test_set.json"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the agent on eval/test_set.json using data/score.py."
    )
    parser.add_argument(
        "--only",
        default=None,
        help="Comma-separated task IDs to run (e.g., T01,T02).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=240,
        help="Timeout in seconds per task (default: 240).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Optional GEMINI_MODEL override for before/after experiments.",
    )
    args = parser.parse_args()

    cmd = [
        sys.executable,
        str(SCORE_SCRIPT),
        "--tasks",
        str(TEST_SET),
        "--repo",
        str(REPO_ROOT),
        "--timeout",
        str(args.timeout),
    ]
    if args.only:
        cmd.extend(["--only", args.only])

    env = os.environ.copy()
    if args.model:
        env["GEMINI_MODEL"] = args.model
        print(f"Evaluating with GEMINI_MODEL={args.model}")

    result = subprocess.run(cmd, env=env)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()

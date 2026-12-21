"""Interactive terminal chat CLI: `python chat.py --user <employee ID>`."""

import argparse
import uuid

from agent.core import respond


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Chat with the Veldra Incident Response Agent."
    )
    parser.add_argument(
        "--user",
        required=True,
        help="Employee ID of the person sending messages (e.g., E1071).",
    )
    args = parser.parse_args()

    session_id = f"chat-{uuid.uuid4().hex[:8]}"
    print(f"Started session {session_id} as {args.user}. Type 'exit' to quit.")

    while True:
        try:
            text = input(f"\n[{args.user}] > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text.lower() in {"exit", "quit"}:
            break
        reply = respond(session_id, args.user, text)
        print(f"\n[agent] > {reply}")


if __name__ == "__main__":
    main()

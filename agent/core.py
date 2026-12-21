"""Core agent interface.

All messages from `chat.py` and `run_tasks.py` pass through `respond()`.
This module must never import `data/backend.py` directly; it communicates
with the backend exclusively through the MCP server over stdio.
"""


def respond(session_id: str, user: str, message: str) -> str:
    """Handle one user message within a conversation session.

    Args:
        session_id: Unique conversation identifier. A new ID starts a new session.
        user: Employee ID of the person sending the message.
        message: Natural-language message text.

    Returns:
        The agent's reply as plain text.
    """
    raise NotImplementedError(
        f"Agent loop not implemented yet (session={session_id}, user={user})."
    )

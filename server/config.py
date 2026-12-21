"""Paths and backend loader shared by the MCP server."""

import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"
DOCS_DIR = DATA_DIR / "docs"

# Policy and runbook documents exposed as MCP resources.
POLICY_DOCS: dict[str, tuple[str, str]] = {
    "incident-policy": (
        "incident_severity_and_response_policy.md",
        "Incident severity (Sev 1-3), deduplication, status, and paging rules.",
    ),
    "change-policy": (
        "production_change_policy.md",
        "On-call authorization, approval workflow, change freezes, and staging rules.",
    ),
    "runbook-checkout": (
        "runbook_checkout.md",
        "Troubleshooting runbook for checkout latency, errors, and TLS restarts.",
    ),
    "runbook-payments": (
        "runbook_payments.md",
        "Troubleshooting runbook for payments releases, deadlocks, and outages.",
    ),
}


def load_backend() -> ModuleType:
    """Import and return data/backend.py without modifying it."""
    data_path = str(DATA_DIR)
    if data_path not in sys.path:
        sys.path.insert(0, data_path)
    import backend  # type: ignore[import-not-found]

    return backend

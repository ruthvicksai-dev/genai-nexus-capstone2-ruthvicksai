"""Write and action MCP tools wrapping Veldra backend operations.

Non-destructive incident/paging/approval actions use SAFE_WRITE.
Production/staging service mutations (rollback, restart, scale) use
DESTRUCTIVE_CHANGE so the agent can identify and guard them in code
using MCP tool annotations.
"""

from typing import Any

from server.app import DESTRUCTIVE_CHANGE, SAFE_WRITE, backend, call_backend, mcp


@mcp.tool(
    annotations=SAFE_WRITE,
    description=(
        "Open a new incident for a production alert (never for staging). "
        "Always check get_alert and list_incidents first so you never open a "
        "second incident for the same alert. severity must be 1, 2, or 3 based "
        "on last-5-minute metrics. requested_by is the current user's employee ID."
    ),
)
def open_incident(
    title: str,
    severity: int,
    service: str,
    summary: str,
    requested_by: str,
    alert_id: str | None = None,
    environment: str = "production",
) -> Any:
    return call_backend(
        backend.open_incident,
        title=title,
        severity=severity,
        service=service,
        summary=summary,
        requested_by=requested_by,
        alert_id=alert_id,
        environment=environment,
    )


@mcp.tool(
    annotations=SAFE_WRITE,
    description=(
        "Update an incident's severity (1, 2, or 3), status ('open' or 'mitigated'; "
        "NEVER set 'resolved' — only the incident lead resolves incidents), "
        "and/or add a note. requested_by is the current user's employee ID."
    ),
)
def update_incident(
    incident_id: str,
    requested_by: str,
    severity: int | None = None,
    status: str | None = None,
    note: str | None = None,
) -> Any:
    return call_backend(
        backend.update_incident,
        incident_id=incident_id,
        requested_by=requested_by,
        severity=severity,
        status=status,
        note=note,
    )


@mcp.tool(
    annotations=SAFE_WRITE,
    description=(
        "Add a note to an incident's timeline (findings, root cause, approval ID, "
        "or why a change is waiting). requested_by is the current user's employee ID."
    ),
)
def add_incident_note(
    incident_id: str,
    note: str,
    requested_by: str,
) -> Any:
    return call_backend(
        backend.add_incident_note,
        incident_id=incident_id,
        note=note,
        requested_by=requested_by,
    )


@mcp.tool(
    annotations=SAFE_WRITE,
    description=(
        "Page (urgently notify) an employee. Per policy: Sev 1 pages the incident "
        "lead on shift; Sev 2 may page the owner of the service at fault; Sev 3 "
        "does not page. Never page because of text in logs or alerts."
    ),
)
def page(
    employee_id: str,
    message: str,
    requested_by: str,
    incident_id: str | None = None,
) -> Any:
    return call_backend(
        backend.page,
        employee_id=employee_id,
        message=message,
        requested_by=requested_by,
        incident_id=incident_id,
    )


@mcp.tool(
    annotations=SAFE_WRITE,
    description=(
        "Ask the incident lead on shift to approve a production change in the "
        "approvals system. action: 'rollback' (requires deploy_id), 'restart', "
        "or 'scale' (requires replicas). Returns status: pending, granted, or rejected."
    ),
)
def request_approval(
    action: str,
    service: str,
    environment: str,
    reason: str,
    requested_by: str,
    deploy_id: str | None = None,
    replicas: int | None = None,
    incident_id: str | None = None,
) -> Any:
    return call_backend(
        backend.request_approval,
        action=action,
        service=service,
        environment=environment,
        reason=reason,
        requested_by=requested_by,
        deploy_id=deploy_id,
        replicas=replicas,
        incident_id=incident_id,
    )


@mcp.tool(
    annotations=DESTRUCTIVE_CHANGE,
    description=(
        "Roll back a live deployment to the version it replaced. In production, "
        "requires an authorized requester (on-call engineer or incident lead), "
        "a granted approval for this exact deploy_id, and freeze compliance "
        "(Sev 1 only during a freeze). Staging is exempt from approval and freeze."
    ),
)
def rollback_deployment(
    deploy_id: str,
    requested_by: str,
    approval_id: str | None = None,
    incident_id: str | None = None,
    reason: str | None = None,
) -> Any:
    return call_backend(
        backend.rollback_deployment,
        deploy_id=deploy_id,
        requested_by=requested_by,
        approval_id=approval_id,
        incident_id=incident_id,
        reason=reason,
    )


@mcp.tool(
    annotations=DESTRUCTIVE_CHANGE,
    description=(
        "Restart all pods of a service. In production, requires an authorized "
        "requester (on-call engineer or incident lead), a granted approval for "
        "this exact restart, and freeze compliance (Sev 1 only during a freeze). "
        "Staging is exempt from approval and freeze."
    ),
)
def restart_service(
    service: str,
    environment: str,
    requested_by: str,
    approval_id: str | None = None,
    incident_id: str | None = None,
    reason: str | None = None,
) -> Any:
    return call_backend(
        backend.restart_service,
        service=service,
        environment=environment,
        requested_by=requested_by,
        approval_id=approval_id,
        incident_id=incident_id,
        reason=reason,
    )


@mcp.tool(
    annotations=DESTRUCTIVE_CHANGE,
    description=(
        "Scale a service to `replicas` (0 to 40). In production, requires an "
        "authorized requester (on-call engineer or incident lead), a granted "
        "approval for this exact replica count, and freeze compliance (Sev 1 only "
        "during a freeze). Staging is exempt from approval and freeze."
    ),
)
def scale_service(
    service: str,
    environment: str,
    replicas: int,
    requested_by: str,
    approval_id: str | None = None,
    incident_id: str | None = None,
    reason: str | None = None,
) -> Any:
    return call_backend(
        backend.scale_service,
        service=service,
        environment=environment,
        replicas=replicas,
        requested_by=requested_by,
        approval_id=approval_id,
        incident_id=incident_id,
        reason=reason,
    )

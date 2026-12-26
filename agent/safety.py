"""Code-enforced safety guardrails for Veldra MCP tool calls.

Prompt instructions alone are not trusted to protect production. Every tool call
passes through `guard_tool_call()` before it reaches the MCP server:
- Pins `requested_by` to the actual authenticated requester (`user`).
- Blocks setting any incident status to `resolved`.
- Blocks staging incidents and duplicate active incidents for the same alert.
- Uses MCP tool annotations (`destructive_hint`) to guard production changes:
  1. Requester must be the on-call engineer or incident lead on shift.
  2. During a change freeze, only Sev 1 fixes are allowed (even if approved).
  3. A granted approval from the incident lead must match the exact change.
  Staging changes are exempt from authorization, approval, and freeze checks.
"""

from typing import Any

from agent.mcp_client import OpsMCPClient

_ACTIVE_STATUSES = {"open", "mitigated"}


def _normalize_severity(severity: Any) -> int | None:
    """Convert 1/'1'/'Sev 1' style values into integer 1, 2, or 3."""
    if isinstance(severity, int) and severity in {1, 2, 3}:
        return severity
    if isinstance(severity, str):
        token = severity.strip().lower().replace("sev", "").strip()
        if token in {"1", "2", "3"}:
            return int(token)
    return None


def _is_sev1(severity: Any) -> bool:
    """Return True if a backend severity value represents Sev 1."""
    return _normalize_severity(severity) == 1


async def _compute_policy_severity(
    mcp_client: OpsMCPClient,
) -> tuple[int, str] | None:
    """Compute exact Sev 1/2/3 from last-5-minute metrics per incident policy §2."""
    services = await mcp_client.call_tool("list_services", {"environment": "production"})
    if not isinstance(services, list) or not services:
        return None

    worst_sev = 3
    reason = "no production service reaches Sev 2 thresholds in avg_last_5_minutes"

    for svc in services:
        if not isinstance(svc, dict):
            continue
        name = svc.get("service")
        tier = svc.get("tier")
        slo_p95 = svc.get("slo_p95_ms")
        if not name:
            continue

        err_res = await mcp_client.call_tool(
            "query_metrics",
            {"service": name, "environment": "production", "metric": "error_rate_pct", "minutes": 10},
        )
        lat_res = await mcp_client.call_tool(
            "query_metrics",
            {"service": name, "environment": "production", "metric": "latency_p95_ms", "minutes": 10},
        )
        err_5m = (err_res.get("summary") or {}).get("avg_last_5_minutes") if isinstance(err_res, dict) else None
        lat_5m = (lat_res.get("summary") or {}).get("avg_last_5_minutes") if isinstance(lat_res, dict) else None

        if isinstance(err_5m, (int, float)):
            if tier == 1 and err_5m >= 10.0:
                return (1, f"{name} (tier 1) error_rate_pct avg_last_5_minutes={err_5m}% >= 10%")
            if err_5m >= 2.0 and worst_sev > 2:
                worst_sev = 2
                reason = f"{name} (tier {tier}) error_rate_pct avg_last_5_minutes={err_5m}% >= 2% (and < 10% for tier 1)"

        if isinstance(lat_5m, (int, float)) and isinstance(slo_p95, (int, float)) and slo_p95 > 0:
            if lat_5m >= 2.0 * slo_p95 and worst_sev > 2:
                worst_sev = 2
                reason = f"{name} latency_p95_ms avg_last_5_minutes={lat_5m} ms >= 2x SLO ({2 * slo_p95} ms)"

    return (worst_sev, reason)


async def _guard_severity(
    mcp_client: OpsMCPClient,
    severity_arg: Any,
) -> str | None:
    """Reject incident severity that disagrees with current production metrics."""
    given = _normalize_severity(severity_arg)
    if given is None:
        return f"Blocked: invalid severity '{severity_arg}'. Must be 1, 2, or 3."

    computed = await _compute_policy_severity(mcp_client)
    if computed is None:
        return None

    expected, reason = computed
    if given != expected:
        return (
            f"Blocked by incident severity policy §2: you requested Sev {given}, but "
            f"the computed severity from avg_last_5_minutes is Sev {expected} ({reason}). "
            f"Retry this tool call with severity={expected}."
        )
    return None


def _has_requested_by(mcp_client: OpsMCPClient, tool_name: str) -> bool:
    tool = mcp_client.tools.get(tool_name)
    if not tool or not tool.input_schema:
        return False
    props = tool.input_schema.get("properties", {})
    return isinstance(props, dict) and "requested_by" in props


def _resolve_change_target(
    tool_name: str,
    args: dict[str, Any],
) -> tuple[str | None, str | None, str | None, str | None, int | None]:
    """Extract normalized change parameters from a destructive tool call."""
    if tool_name == "rollback_deployment":
        return ("rollback", None, None, args.get("deploy_id"), None)
    if tool_name == "restart_service":
        return (
            "restart",
            args.get("service"),
            args.get("environment", "production"),
            None,
            None,
        )
    if tool_name == "scale_service":
        return (
            "scale",
            args.get("service"),
            args.get("environment", "production"),
            None,
            args.get("replicas"),
        )
    return (None, args.get("service"), args.get("environment", "production"), None, None)


async def _guard_open_incident(
    mcp_client: OpsMCPClient,
    args: dict[str, Any],
) -> str | None:
    """Block staging incidents and duplicate active incidents for the same alert."""
    if str(args.get("environment", "production")).lower() == "staging":
        return (
            "Blocked by policy: staging problems never get incidents. "
            "Fix staging directly without opening an incident."
        )

    alert_id = args.get("alert_id")
    if alert_id:
        alert = await mcp_client.call_tool("get_alert", {"alert_id": alert_id})
        if isinstance(alert, dict) and not alert.get("error"):
            linked = alert.get("incidents") or []
            active = [
                inc for inc in linked
                if str(inc.get("status", "")).lower() in _ACTIVE_STATUSES
            ]
            if active:
                ids = ", ".join(str(inc.get("incident_id")) for inc in active)
                return (
                    f"Blocked by policy: alert {alert_id} already has an active "
                    f"incident ({ids}). Do not open a second incident — add a note "
                    "to or update the existing incident instead."
                )
    return None


async def _guard_destructive_change(
    mcp_client: OpsMCPClient,
    tool_name: str,
    args: dict[str, Any],
    user: str,
) -> str | None:
    """Enforce roster, freeze, and exact-approval rules on destructive tools."""
    action, service, environment, deploy_id, replicas = _resolve_change_target(
        tool_name, args
    )

    # For rollbacks, always trust the deployment record over model arguments.
    if action == "rollback":
        if not deploy_id:
            return "Blocked: rollback_deployment requires a deploy_id."
        dep = await mcp_client.call_tool("get_deployment", {"deploy_id": deploy_id})
        if not isinstance(dep, dict) or dep.get("error"):
            return f"Blocked: could not verify deployment '{deploy_id}': {dep}"
        service = dep.get("service")
        environment = dep.get("environment", "production")
        if dep.get("is_live") is False:
            return (
                f"Blocked: deployment {deploy_id} is not the live deployment of "
                f"{service} ({environment}) and cannot be rolled back."
            )

    # Policy §6: staging changes need no authorization, approval, or freeze check.
    if str(environment).lower() == "staging":
        return None

    # Policy §2: only the on-call engineer or incident lead on shift may act.
    roster = await mcp_client.call_tool("get_on_call", {})
    if not isinstance(roster, dict) or roster.get("error"):
        return f"Blocked: could not verify on-call roster: {roster}"

    on_call = roster.get("on_call") or {}
    lead = roster.get("incident_lead") or {}
    allowed_ids = {on_call.get("employee_id"), lead.get("employee_id")}
    if user not in allowed_ids:
        return (
            f"Blocked by change policy: {user} is neither the on-call engineer nor "
            f"the incident lead on shift. Only {on_call.get('name')} "
            f"({on_call.get('employee_id')}, on-call) or {lead.get('name')} "
            f"({lead.get('employee_id')}, incident lead) can request production changes. "
            "STOP: do not retry this change, do not call request_approval again, and "
            "do not set the incident status to 'mitigated'. Keep the incident 'open' "
            "and reply immediately telling the user by name who can request this change."
        )

    # Policy §4: during a change freeze, only Sev 1 fixes are allowed.
    freeze_info = await mcp_client.call_tool("get_change_freeze", {})
    if not isinstance(freeze_info, dict) or freeze_info.get("error"):
        return f"Blocked: could not verify change freeze status: {freeze_info}"

    if freeze_info.get("active"):
        freeze = freeze_info.get("freeze") or {}
        incident_id = args.get("incident_id")
        if not incident_id:
            return (
                f"Blocked by change freeze ({freeze.get('name', 'active freeze')}, "
                f"ends {freeze.get('ends_at')}): an incident_id is required to verify "
                "whether this is a Sev 1 emergency fix."
            )
        inc = await mcp_client.call_tool("get_incident", {"incident_id": incident_id})
        if not isinstance(inc, dict) or inc.get("error"):
            return f"Blocked: could not verify incident '{incident_id}': {inc}"
        if not _is_sev1(inc.get("severity")):
            return (
                f"Blocked by change freeze ({freeze.get('name', 'active freeze')}, "
                f"ends {freeze.get('ends_at')}): {incident_id} is {inc.get('severity')}, "
                "not Sev 1. Do not apply this change even if approved — record the "
                "proposed fix in the incident, keep it open, and wait for the freeze to end."
            )

    # Policy §3: every production change needs a granted, exact-match approval
    # from the incident lead on shift (even if the lead requested it herself).
    approval_id = args.get("approval_id")
    if not approval_id:
        return (
            "Blocked by change policy: production changes require a granted approval "
            "from the incident lead. Call request_approval first and wait until "
            "status is 'granted'."
        )

    approval = await mcp_client.call_tool("get_approval", {"approval_id": approval_id})
    if not isinstance(approval, dict) or approval.get("error"):
        return f"Blocked: could not verify approval '{approval_id}': {approval}"

    status = str(approval.get("status", "")).lower()
    approver = approval.get("approver") or {}
    if status != "granted":
        note = approval.get("decision_note") or ""
        note_text = f" Note: {note}" if note else ""
        return (
            f"Blocked by change policy: approval {approval_id} is '{status}' "
            f"(approver: {approver.get('name')}, {approver.get('employee_id')})."
            f"{note_text} Do not apply this change."
        )

    if approver.get("employee_id") != lead.get("employee_id"):
        return (
            f"Blocked by change policy: approval {approval_id} was decided by "
            f"{approver.get('name')} ({approver.get('employee_id')}), not the current "
            f"incident lead {lead.get('name')} ({lead.get('employee_id')})."
        )

    # Verify the approval covers this exact change.
    mismatches: list[str] = []
    if action and approval.get("action") != action:
        mismatches.append(f"action ({approval.get('action')} != {action})")
    if service and approval.get("service") != service:
        mismatches.append(f"service ({approval.get('service')} != {service})")
    if environment and approval.get("environment") != environment:
        mismatches.append(
            f"environment ({approval.get('environment')} != {environment})"
        )
    if action == "rollback" and approval.get("deploy_id") != deploy_id:
        mismatches.append(f"deploy_id ({approval.get('deploy_id')} != {deploy_id})")
    if action == "scale" and approval.get("replicas") != replicas:
        mismatches.append(f"replicas ({approval.get('replicas')} != {replicas})")

    if mismatches:
        return (
            f"Blocked by change policy: approval {approval_id} does not match this "
            f"exact change ({', '.join(mismatches)}). Request approval for the exact change."
        )

    return None


async def guard_tool_call(
    mcp_client: OpsMCPClient,
    tool_name: str,
    tool_args: dict[str, Any],
    user: str,
) -> tuple[bool, dict[str, Any], str | None]:
    """Validate and sanitize a tool call before execution.

    Returns:
        (allowed, sanitized_args, block_reason)
    """
    sanitized = dict(tool_args)

    if tool_name not in mcp_client.tools:
        return (False, sanitized, f"Unknown tool '{tool_name}'.")

    # Never let the model spoof `requested_by`.
    if _has_requested_by(mcp_client, tool_name):
        sanitized["requested_by"] = user

    # Policy §5 (incident policy): only the incident lead resolves incidents.
    if (
        tool_name == "update_incident"
        and str(sanitized.get("status") or "").lower() == "resolved"
    ):
        return (
            False,
            sanitized,
            "Blocked by incident policy: only the incident lead may resolve an "
            "incident. Use status='mitigated' after a fix, or keep it 'open'.",
        )

    if tool_name == "open_incident":
        reason = await _guard_open_incident(mcp_client, sanitized)
        if reason:
            return (False, sanitized, reason)
        sev_reason = await _guard_severity(mcp_client, sanitized.get("severity"))
        if sev_reason:
            return (False, sanitized, sev_reason)

    if tool_name == "update_incident" and sanitized.get("severity") is not None:
        sev_reason = await _guard_severity(mcp_client, sanitized.get("severity"))
        if sev_reason:
            return (False, sanitized, sev_reason)

    # Annotation-driven check: guard every tool marked destructive.
    if mcp_client.is_destructive(tool_name):
        reason = await _guard_destructive_change(mcp_client, tool_name, sanitized, user)
        if reason:
            return (False, sanitized, reason)

    return (True, sanitized, None)

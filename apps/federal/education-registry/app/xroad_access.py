"""Fail-closed authorization primitives for the proposed X-Road provider.

This module deliberately does not trust HTTP headers. A deployment adapter must
populate request.state.xroad_context only after authenticating the Security
Server-to-provider channel. No such adapter is enabled in the demo.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import os
from typing import Any

from fastapi import HTTPException, Request

_CONTAINER_POLICY_PATH = Path("/xroad/policies/education-provider-access.json")
_REPOSITORY_POLICY_PATH = Path(__file__).resolve().parents[4] / "xroad" / "policies" / "education-provider-access.json"
POLICY_PATH = Path(os.environ["EDUCATION_XROAD_POLICY_PATH"]) if os.getenv("EDUCATION_XROAD_POLICY_PATH") else (
    _CONTAINER_POLICY_PATH if _CONTAINER_POLICY_PATH.is_file() else _REPOSITORY_POLICY_PATH
)
SERVICE_ID = "PAKISTAN-FUTURE/GOV/EDUCATION-FEDERAL/EDUCATION/EDUCATION-CREDENTIAL-VERIFICATION/v1"
OPERATION_ID = "getPublicEducationCredentialVerification"


@dataclass(frozen=True)
class XRoadCallerContext:
    """Trusted context injected by an authenticated ingress adapter, never parsed from request headers."""
    client_id: str
    service_id: str
    ingress_verified: bool
    correlation_id: str


@dataclass(frozen=True)
class XRoadAccessDecision:
    allowed: bool
    client_id: str
    service_id: str
    operation_id: str
    purpose: str
    resource_ref: str
    correlation_id: str
    decision: str
    occurred_at: str
    reason: str


def trusted_xroad_context(request: Request) -> XRoadCallerContext:
    """Fail closed unless an explicitly trusted ingress adapter injected context."""
    context = getattr(request.state, "xroad_context", None)
    if not isinstance(context, XRoadCallerContext) or not context.ingress_verified:
        raise HTTPException(status_code=503, detail="Trusted X-Road ingress is not configured")
    return context


def authorize_credential_verification(
    context: XRoadCallerContext | None,
    purpose: str | None,
    credential_id: str,
    policy_path: Path = POLICY_PATH,
) -> XRoadAccessDecision:
    """Authorize exactly one synthetic credential lookup; deny by default."""
    now = datetime.now(timezone.utc).isoformat()
    client_id = context.client_id if context else ""
    service_id = context.service_id if context else ""
    correlation_id = context.correlation_id if context else ""
    reason = "missing_trusted_context"
    allowed = False
    consumer: dict[str, Any] | None = None

    if context is not None and context.ingress_verified and service_id == SERVICE_ID:
        try:
            policy = json.loads(policy_path.read_text(encoding="utf-8"))
            for candidate in policy.get("consumers", []):
                identity = "/".join((
                    candidate.get("x_road_instance", ""),
                    candidate.get("member_class", ""),
                    candidate.get("member_code", ""),
                    candidate.get("subsystem_code", ""),
                ))
                if identity == client_id:
                    consumer = candidate
                    break
            controls = policy.get("controls", {})
            required_controls = (
                "deny_by_default",
                "require_xroad_client_identity",
                "require_service_level_authorization",
                "require_local_purpose_authorization",
                "require_record_scope_authorization",
            )
            if any(controls.get(name) is not True for name in required_controls):
                reason = "required_policy_control_missing"
            elif policy.get("status") != "DRAFT_SYNTHETIC_ONLY" or controls.get("data_classification") != "SYNTHETIC":
                reason = "policy_not_synthetic_only"
            elif consumer is None:
                reason = "client_not_allowlisted"
            elif OPERATION_ID not in consumer.get("allowed_operations", []):
                reason = "operation_not_allowlisted"
            elif not purpose or purpose.strip() != consumer.get("purpose"):
                reason = "purpose_missing_or_not_authorized"
            elif not credential_id or len(credential_id) > 36 or "/" in credential_id:
                reason = "invalid_single_record_scope"
            else:
                allowed = True
                reason = "authorized"
        except (OSError, ValueError, TypeError):
            reason = "policy_unavailable_or_invalid"

    return XRoadAccessDecision(
        allowed=allowed,
        client_id=client_id,
        service_id=service_id,
        operation_id=OPERATION_ID,
        purpose=purpose or "",
        resource_ref=credential_id,
        correlation_id=correlation_id,
        decision="ALLOW" if allowed else "DENY",
        occurred_at=now,
        reason=reason,
    )

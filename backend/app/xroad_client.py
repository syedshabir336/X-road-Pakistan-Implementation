import os

import httpx

from .schemas import IdentityVerifyRequest, IdentityVerifyResponse


class XRoadNotConfigured(RuntimeError):
    pass


class XRoadUpstreamError(RuntimeError):
    pass


def verify_identity_via_xroad(payload: IdentityVerifyRequest) -> IdentityVerifyResponse:
    """Call the NADRA demo service through this member's consumer Security Server."""
    service_url = os.getenv("XROAD_NADRA_VERIFY_URL", "").strip()
    client_id = os.getenv("XROAD_CLIENT_ID", "").strip()
    if not service_url or not client_id:
        raise XRoadNotConfigured(
            "Set XROAD_NADRA_VERIFY_URL and XROAD_CLIENT_ID after configuring the consumer Security Server."
        )

    try:
        response = httpx.post(
            service_url,
            json=payload.model_dump(),
            headers={"X-Road-Client": client_id, "Accept": "application/json"},
            timeout=httpx.Timeout(10.0, connect=5.0),
        )
        response.raise_for_status()
        return IdentityVerifyResponse.model_validate(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise XRoadUpstreamError("The X-Road identity verification request failed.") from exc

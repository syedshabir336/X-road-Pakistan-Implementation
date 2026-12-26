import os
from urllib.parse import urlsplit

import httpx

from .schemas import IdentityVerifyRequest, IdentityVerifyResponse


class XRoadNotConfigured(RuntimeError):
    pass


class XRoadUpstreamError(RuntimeError):
    pass


def _configured_url(variable: str) -> str:
    """Validate an operator-supplied Security Server client-proxy URL."""
    value = os.getenv(variable, "").strip()
    if not value:
        raise XRoadNotConfigured(
            f"Set {variable} after configuring the consumer Security Server."
        )
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise XRoadNotConfigured(
            f"{variable} must be an absolute HTTP(S) URL without embedded credentials or fragments."
        )
    return value


def _configured_client_id() -> str:
    client_id = os.getenv("XROAD_CLIENT_ID", "").strip()
    if not client_id:
        raise XRoadNotConfigured(
            "Set XROAD_CLIENT_ID to the registered consumer member/subsystem identifier."
        )
    return client_id


def _request_xroad(method: str, service_url: str, **kwargs) -> httpx.Response:
    """Send one request to a configured X-Road client proxy.

    TLS verification is on by default. Operators may supply a private trust
    bundle with XROAD_CA_BUNDLE; verification cannot be disabled here.
    Environment proxy variables are ignored so traffic cannot be silently
    diverted away from the configured Security Server.
    """
    ca_bundle = os.getenv("XROAD_CA_BUNDLE", "").strip()
    verify: bool | str = ca_bundle if ca_bundle else True
    headers = {
        "X-Road-Client": _configured_client_id(),
        "Accept": "application/json",
        **kwargs.pop("headers", {}),
    }
    # The caller cannot override the identity asserted for this consumer.
    headers["X-Road-Client"] = _configured_client_id()
    try:
        with httpx.Client(
            verify=verify,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(10.0, connect=5.0),
        ) as client:
            response = client.request(method, service_url, headers=headers, **kwargs)
            response.raise_for_status()
            return response
    except (httpx.HTTPError, ValueError) as exc:
        raise XRoadUpstreamError("The X-Road request failed.") from exc


def verify_identity_via_xroad(payload: IdentityVerifyRequest) -> IdentityVerifyResponse:
    """Call the NADRA demo service through this member's consumer Security Server."""
    service_url = _configured_url("XROAD_NADRA_VERIFY_URL")
    _configured_client_id()
    try:
        response = _request_xroad("POST", service_url, json=payload.model_dump())
        return IdentityVerifyResponse.model_validate(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise XRoadUpstreamError("The X-Road identity verification request failed.") from exc


def list_balochistan_offices_via_xroad(
    office_type: str | None = None,
    district_code: str | None = None,
) -> list[dict]:
    """Read the synthetic Balochistan office directory through the consumer Security Server."""
    service_url = _configured_url("XROAD_BALOCHISTAN_OFFICES_URL")
    _configured_client_id()
    params = {
        key: value for key, value in {
            "office_type": office_type,
            "district_code": district_code,
        }.items() if value is not None
    }
    try:
        response = _request_xroad("GET", service_url, params=params)
        payload = response.json()
        if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
            raise ValueError("Unexpected office directory response.")
        return payload
    except (httpx.HTTPError, ValueError) as exc:
        raise XRoadUpstreamError("The X-Road Balochistan office-directory request failed.") from exc

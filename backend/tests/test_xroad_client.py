import httpx
import pytest

from app.schemas import IdentityVerifyRequest
from app.xroad_client import (
    XRoadNotConfigured,
    XRoadUpstreamError,
    verify_identity_via_xroad,
    list_balochistan_offices_via_xroad,
)


def install_mock_transport(monkeypatch, handler):
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))

def test_xroad_client_requires_explicit_configuration(monkeypatch):
    monkeypatch.delenv("XROAD_NADRA_VERIFY_URL", raising=False)
    monkeypatch.delenv("XROAD_CLIENT_ID", raising=False)
    with pytest.raises(XRoadNotConfigured):
        verify_identity_via_xroad(IdentityVerifyRequest(cnic="00000-0000000-0"))


def test_xroad_client_sends_client_header_and_parses_response(monkeypatch):
    monkeypatch.setenv("XROAD_NADRA_VERIFY_URL", "https://security-server.example/r1/demo")
    monkeypatch.setenv("XROAD_CLIENT_ID", "GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL")
    seen = {}

    def handler(request):
        seen["client"] = request.headers["X-Road-Client"]
        seen["payload"] = request.read().decode()
        return httpx.Response(200, json={
            "verified": True,
            "citizen_id": "PK-SYN-000001",
            "identity_status": "ACTIVE",
            "data_classification": "SYNTHETIC",
            "message": "Matched synthetic demonstration record.",
        })

    install_mock_transport(monkeypatch, handler)
    result = verify_identity_via_xroad(IdentityVerifyRequest(cnic="00000-0000000-0"))
    assert result.verified is True
    assert seen["client"] == "GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL"
    assert "00000-0000000-0" in seen["payload"]


def test_xroad_client_reports_upstream_http_failure(monkeypatch):
    monkeypatch.setenv("XROAD_NADRA_VERIFY_URL", "https://security-server.example/r1/demo")
    monkeypatch.setenv("XROAD_CLIENT_ID", "GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL")

    def handler(request):
        return httpx.Response(502)

    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: httpx.Client(transport=httpx.MockTransport(handler)).post(*args, **kwargs))
    with pytest.raises(XRoadUpstreamError):
        verify_identity_via_xroad(IdentityVerifyRequest(cnic="00000-0000000-0"))


def test_balochistan_office_directory_uses_xroad_client_header_and_filters(monkeypatch):
    monkeypatch.setenv(
        "XROAD_BALOCHISTAN_OFFICES_URL",
        "http://security-server.example/r1/TEST/GOV/BA/CIVIL/BalochistanCivilRegistry/api/v1/balochistan/local-government-offices",
    )
    monkeypatch.setenv("XROAD_CLIENT_ID", "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL")
    seen = {}

    def handler(request):
        seen["client"] = request.headers["X-Road-Client"]
        seen["url"] = str(request.url)
        return httpx.Response(200, json=[{"office_code": "LG-DEMO-QTA"}])

    install_mock_transport(monkeypatch, handler)
    result = list_balochistan_offices_via_xroad(
        office_type="MUNICIPAL_CORPORATION", district_code="BA-SYN-QTA",
    )
    assert result == [{"office_code": "LG-DEMO-QTA"}]
    assert seen["client"] == "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL"
    assert "office_type=MUNICIPAL_CORPORATION" in seen["url"]
    assert "district_code=BA-SYN-QTA" in seen["url"]


def test_balochistan_office_directory_fails_closed_without_configuration(monkeypatch):
    monkeypatch.delenv("XROAD_BALOCHISTAN_OFFICES_URL", raising=False)
    monkeypatch.delenv("XROAD_CLIENT_ID", raising=False)
    with pytest.raises(XRoadNotConfigured):
        list_balochistan_offices_via_xroad()


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://security-server.example/service", "https://user:password@security-server.example/service", "https://security-server.example/service#fragment"])
def test_xroad_client_rejects_unsafe_service_urls(monkeypatch, url):
    monkeypatch.setenv("XROAD_NADRA_VERIFY_URL", url)
    monkeypatch.setenv("XROAD_CLIENT_ID", "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL")
    with pytest.raises(XRoadNotConfigured):
        verify_identity_via_xroad(IdentityVerifyRequest(cnic="00000-0000000-0"))


def test_xroad_client_disables_redirects_and_environment_proxies(monkeypatch):
    monkeypatch.setenv("XROAD_NADRA_VERIFY_URL", "https://security-server.example/r1/demo")
    monkeypatch.setenv("XROAD_CLIENT_ID", "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL")
    seen = {}
    def handler(request):
        return httpx.Response(200, json={"verified": True, "citizen_id": "PK-SYN-000001", "identity_status": "ACTIVE", "data_classification": "SYNTHETIC", "message": "Matched synthetic demonstration record."})
    real_client = httpx.Client
    def client_factory(**kwargs):
        seen.update(kwargs)
        return real_client(transport=httpx.MockTransport(handler), **kwargs)
    monkeypatch.setattr(httpx, "Client", client_factory)
    verify_identity_via_xroad(IdentityVerifyRequest(cnic="00000-0000000-0"))
    assert seen["trust_env"] is False
    assert seen["follow_redirects"] is False
    assert seen["verify"] is True


def test_xroad_client_uses_configured_ca_bundle(monkeypatch):
    monkeypatch.setenv("XROAD_NADRA_VERIFY_URL", "https://security-server.example/r1/demo")
    monkeypatch.setenv("XROAD_CLIENT_ID", "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL")
    monkeypatch.setenv("XROAD_CA_BUNDLE", "/etc/ssl/certs/xroad-test-ca.pem")
    seen = {}
    def handler(request):
        return httpx.Response(200, json={"verified": True, "citizen_id": "PK-SYN-000001", "identity_status": "ACTIVE", "data_classification": "SYNTHETIC", "message": "Matched synthetic demonstration record."})
    real_client = httpx.Client
    def client_factory(**kwargs):
        seen.update(kwargs)
        return real_client(transport=httpx.MockTransport(handler), **kwargs)
    monkeypatch.setattr(httpx, "Client", client_factory)
    verify_identity_via_xroad(IdentityVerifyRequest(cnic="00000-0000000-0"))
    assert seen["verify"] == "/etc/ssl/certs/xroad-test-ca.pem"

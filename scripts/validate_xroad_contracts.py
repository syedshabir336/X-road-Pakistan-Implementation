#!/usr/bin/env python3
"""Offline consistency validation for the proposed Pakistan X-Road contracts."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
XROAD = ROOT / "xroad"
INSTANCE = "PAKISTAN-FUTURE"
IDENTIFIER_PART = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,63}$")


def load(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def client_id(instance: str, member_class: str, member_code: str, subsystem: str) -> str:
    return f"{instance}/{member_class}/{member_code}/{subsystem}"


def main() -> int:
    members = load(XROAD / "registry" / "members.json")
    policy = load(XROAD / "policies" / "education-provider-access.json")
    contract = load(XROAD / "contracts" / "education-credential-verification.openapi.json")

    assert members["status"] == "PROPOSED_NOT_REGISTERED"
    assert members["x_road_instance"] == INSTANCE
    classes = {item["code"] for item in members["member_classes"]}
    known = set()
    for member in members["members"]:
        assert member["member_class"] in classes, member
        assert IDENTIFIER_PART.fullmatch(member["member_code"]), member
        for subsystem in member["subsystems"]:
            assert IDENTIFIER_PART.fullmatch(subsystem), member
            identifier = client_id(INSTANCE, member["member_class"], member["member_code"], subsystem)
            assert identifier not in known, identifier
            known.add(identifier)

    provider = policy["provider"]
    provider_id = client_id(provider["x_road_instance"], provider["member_class"], provider["member_code"], provider["subsystem_code"])
    assert provider_id in known
    assert provider["service_code"] == "EDUCATION-CREDENTIAL-VERIFICATION"
    assert policy["status"] == "DRAFT_SYNTHETIC_ONLY"
    controls = policy["controls"]
    assert controls["deny_by_default"] is True
    assert controls["require_xroad_client_identity"] is True
    assert controls["require_local_purpose_authorization"] is True
    assert controls["require_record_scope_authorization"] is True
    assert controls["prohibit_direct_database_access"] is True
    assert controls["prohibit_bulk_export"] is True
    assert controls["data_classification"] == "SYNTHETIC"

    paths = contract["paths"]
    assert len(paths) == 1, "Only the explicitly reviewed single-record operation is allowed"
    operation = next(iter(paths.values()))["get"]
    assert operation["operationId"] == "getPublicEducationCredentialVerification"
    assert "X-Road-Client" in {p["name"] for p in operation["parameters"] if p["in"] == "header"}
    schema = contract["components"]["schemas"]["CredentialVerification"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {
        "credential_id", "credential_type", "title", "issuer",
        "award_date", "verification_status", "data_classification"
    }
    assert schema["properties"]["data_classification"]["enum"] == ["SYNTHETIC"]
    assert "example.invalid" in contract["servers"][0]["url"]
    assert next(iter(paths)).startswith("/api/v1/education/")
    assert "issuer" in schema["properties"] and "issuer_ref" not in schema["properties"]

    consumers = policy["consumers"]
    assert consumers, "At least one explicitly allow-listed consumer is required"
    for consumer in consumers:
        consumer_id = client_id(consumer["x_road_instance"], consumer["member_class"], consumer["member_code"], consumer["subsystem_code"])
        assert consumer_id in known, consumer_id
        assert consumer["allowed_operations"] == ["getPublicEducationCredentialVerification"]
        assert consumer["purpose"]

    foreign_contract = load(XROAD / "contracts" / "foreign-national-registry.openapi.json")
    foreign_provider = next(
        item for item in members["members"]
        if item["member_code"] == "PK-DEMO-FOREIGN-REGISTRY"
    )
    foreign_provider_id = client_id(INSTANCE, foreign_provider["member_class"], foreign_provider["member_code"], "FOREIGN-NATIONALS")
    assert foreign_provider_id in known
    foreign_paths = foreign_contract["paths"]
    assert set(foreign_paths) == {
        "/api/v1/passports/verify", "/api/v1/visas/verify",
        "/api/v1/provincial-registrations/verify"
    }
    assert foreign_paths["/api/v1/passports/verify"]["post"]["operationId"] == "verifyPassport"
    assert foreign_paths["/api/v1/visas/verify"]["post"]["operationId"] == "verifyVisa"
    assert foreign_paths["/api/v1/provincial-registrations/verify"]["post"]["operationId"] == "verifyProvincialRegistration"
    assert foreign_contract["info"]["title"].startswith("Synthetic Foreign National Registry")
    assert "not an official" in foreign_contract["info"]["description"].lower()

    foreign_policy = load(XROAD / "policies" / "foreign-national-registry-access.json")
    foreign_consumer = foreign_policy["consumers"][0]
    foreign_consumer_id = client_id(foreign_consumer["x_road_instance"], foreign_consumer["member_class"], foreign_consumer["member_code"], foreign_consumer["subsystem_code"])
    assert foreign_consumer_id in known
    assert foreign_policy["status"] == "DRAFT_SYNTHETIC_ONLY"
    assert foreign_policy["controls"]["deny_by_default"] is True
    assert foreign_policy["controls"]["require_provider_mtls_ingress"] is True
    assert foreign_policy["controls"]["prohibit_bulk_export"] is True
    assert foreign_policy["controls"]["prohibit_border_movement_disclosure_to_health_consumers"] is True
    assert set(foreign_consumer["allowed_operations"]) == {"verifyPassport", "verifyVisa", "verifyProvincialRegistration"}
    assert foreign_consumer["bulk_access"] is False

    print(f"Validated {len(known)} proposed member/subsystem identifiers, education policy and service, and {len(foreign_paths)} least-privilege foreign-national operations.")
    print("No member registration, live endpoint, external integration, or production trust is implied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

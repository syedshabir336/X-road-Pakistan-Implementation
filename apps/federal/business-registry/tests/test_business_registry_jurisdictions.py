from app.business_registry_jurisdictions import get_jurisdiction_rules, list_jurisdictions


def test_balochistan_partnership_rule_has_authority_and_legal_sources():
    rules = get_jurisdiction_rules("balochistan")
    assert rules is not None
    partnership = rules["registrars"]["PARTNERSHIP_FIRM"]
    assert partnership["authority_code"] == "BALOCHISTAN_REGISTRAR_OF_FIRMS"
    assert partnership["minimum_partner_count"] == 2
    assert {item["provision"] for item in partnership["statutory_basis"]} == {
        "Sections 57-59",
        "Amendment to section 59; 48-hour wording",
    }


def test_balochistan_48_hour_target_is_not_activated_without_legal_clock_validation():
    partnership = get_jurisdiction_rules("BALOCHISTAN")["registrars"]["PARTNERSHIP_FIRM"]
    target = partnership["registration_service_target"]
    assert target["value"] == 48
    assert target["unit"] == "HOURS"
    assert target["clock_enabled"] is False
    assert target["legal_validation_required"] is True
    assert len(target["unresolved_semantics"]) >= 4


def test_jurisdiction_catalog_returns_defensive_copies():
    first = list_jurisdictions()
    first[0]["registrars"]["PARTNERSHIP_FIRM"]["authority_code"] = "MUTATED"
    second = get_jurisdiction_rules("BALOCHISTAN")
    assert second["registrars"]["PARTNERSHIP_FIRM"]["authority_code"] == "BALOCHISTAN_REGISTRAR_OF_FIRMS"


def test_unknown_jurisdiction_is_not_invented():
    assert get_jurisdiction_rules("UNKNOWN_PROVINCE") is None

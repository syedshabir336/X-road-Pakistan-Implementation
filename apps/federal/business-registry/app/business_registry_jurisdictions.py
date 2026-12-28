"""Versioned jurisdiction policy metadata for the synthetic national registry.

This catalogue describes policy sources; it does not confer statutory authority.
Confirm current consolidated law, rules, delegation, and service-clock semantics
with the competent registrar before enabling production decisions or timers.
"""
from __future__ import annotations

from copy import deepcopy

JURISDICTION_RULES = {
    "BALOCHISTAN": {
        "jurisdiction": "BALOCHISTAN",
        "display_name": "Balochistan",
        "registrars": {
            "PARTNERSHIP_FIRM": {
                "authority_code": "BALOCHISTAN_REGISTRAR_OF_FIRMS",
                "authority_name": "Director of Industries / Registrar of Firms",
                "department": "Directorate General of Industries & Commerce, Government of Balochistan",
                "statutory_basis": [
                    {
                        "instrument": "Partnership Act, 1932 (as applicable in Balochistan)",
                        "provision": "Sections 57-59",
                        "url": "https://industries.balochistan.gov.pk/wp-content/uploads/2025/01/THE-PARTNERSHIP-ACT-1932.doc-1.pdf",
                    },
                    {
                        "instrument": "Partnership Balochistan (Amendment) Act, 2022",
                        "provision": "Amendment to section 59; 48-hour wording",
                        "url": "https://industries.balochistan.gov.pk/wp-content/uploads/2025/01/THE-PARTNERSHIP-BALOCHISTANAMENDMENT-ACT-2022.pdf",
                    },
                ],
                "registration_service_target": {
                    "value": 48,
                    "unit": "HOURS",
                    "source_provision": "Section 59, as amended in 2022",
                    "effective_from": "2022-11-24",
                    "clock_enabled": False,
                    "legal_validation_required": True,
                    "unresolved_semantics": [
                        "qualifying receipt event and evidence of receipt",
                        "treatment of incomplete or defective section 58 statements",
                        "calendar hours versus working hours",
                        "public holidays and office closure",
                        "whether and how a statutory pause is permitted",
                    ],
                },
                "required_application_particulars": [
                    "firm_name",
                    "principal_place_of_business",
                    "other_places_of_business",
                    "partner_joining_dates",
                    "partners_full_names",
                    "partners_addresses",
                    "firm_duration",
                    "signatures_by_all_partners_or_authorised_agents",
                    "prescribed_verification",
                ],
                "minimum_partner_count": 2,
                "official_information_url": "https://dgicb.gob.pk/registration/",
                "implementation_status": "POLICY_REFERENCE_ONLY",
            }
        },
    },
}


def get_jurisdiction_rules(jurisdiction: str) -> dict | None:
    """Return a defensive copy of jurisdiction metadata, if catalogued."""
    record = JURISDICTION_RULES.get(jurisdiction.strip().upper())
    return deepcopy(record) if record is not None else None


def list_jurisdictions() -> list[dict]:
    """Return public policy metadata without exposing mutable module state."""
    return [deepcopy(JURISDICTION_RULES[key]) for key in sorted(JURISDICTION_RULES)]

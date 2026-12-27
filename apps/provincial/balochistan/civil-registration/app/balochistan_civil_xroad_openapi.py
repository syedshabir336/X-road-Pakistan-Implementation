BALOCHISTAN_CIVIL_XROAD_OPENAPI = {
    "openapi": "3.0.3",
    "info": {
        "title": "Balochistan Local Government Civil Registration (Synthetic)",
        "version": "1.0.0",
        "description": (
            "Synthetic birth, death and marriage registration workflows for X-Road "
            "integration testing only. Not an official government service and does not "
            "issue legally valid certificates."
        ),
    },
    "servers": [{"url": "http://pakgov-balochistan-civil:8000"}],
    "paths": {
        "/api/v1/balochistan/local-government-offices": {
            "get": {
                "operationId": "listBalochistanLocalGovernmentOffices",
                "summary": "List synthetic local-government offices by type or district",
                "parameters": [
                    {"name": "office_type", "in": "query", "required": False, "schema": {"type": "string", "enum": ["MUNICIPAL_CORPORATION", "MUNICIPAL_COMMITTEE", "TOWN_COMMITTEE", "DISTRICT_COUNCIL"]}},
                    {"name": "district_code", "in": "query", "required": False, "schema": {"type": "string"}}
                ],
                "responses": {"200": {"description": "Synthetic local-government offices"}}
            }
        },
        "/api/v1/balochistan/civil-registrations": {
            "post": {
                "operationId": "submitBalochistanCivilRegistration",
                "summary": "Submit a synthetic birth, death or marriage registration",
                "requestBody": {
                    "required": True,
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/CivilRegistrationCreate"}}},
                },
                "responses": {
                    "201": {
                        "description": "Synthetic application accepted",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/CivilRegistration"}}},
                    }
                },
            },
            "get": {
                "operationId": "listBalochistanCivilRegistrations",
                "summary": "List synthetic civil registration applications",
                "parameters": [
                    {"name": "event_type", "in": "query", "required": False, "schema": {"type": "string", "enum": ["BIRTH", "DEATH", "MARRIAGE"]}},
                    {"name": "status", "in": "query", "required": False, "schema": {"type": "string"}},
                    {"name": "local_government_code", "in": "query", "required": False, "schema": {"type": "string"}},
                ],
                "responses": {
                    "200": {
                        "description": "Synthetic applications",
                        "content": {"application/json": {"schema": {"type": "array", "items": {"$ref": "#/components/schemas/CivilRegistration"}}}},
                    }
                },
            },
        },
        "/api/v1/balochistan/civil-registrations/{registration_id}": {
            "get": {
                "operationId": "getBalochistanCivilRegistration",
                "summary": "Retrieve a synthetic registration",
                "parameters": [{"name": "registration_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {
                    "200": {
                        "description": "Registration details",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/CivilRegistration"}}},
                    },
                    "404": {"description": "Not found"},
                },
            },
        },
        "/api/v1/balochistan/civil-registrations/{registration_id}/workflow": {
            "post": {
                "operationId": "progressBalochistanCivilRegistration",
                "summary": "Advance a synthetic registration workflow",
                "parameters": [{"name": "registration_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "requestBody": {
                    "required": True,
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/CivilWorkflowAction"}}},
                },
                "responses": {
                    "200": {
                        "description": "Updated registration",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/CivilRegistration"}}},
                    },
                    "409": {"description": "Invalid workflow transition"},
                },
            },
        },
        "/api/v1/balochistan/civil-registrations/{registration_id}/history": {
            "get": {
                "operationId": "getBalochistanCivilRegistrationHistory",
                "summary": "Read workflow audit history",
                "parameters": [{"name": "registration_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Audit events"}},
            },
        },
    },
    "components": {
        "schemas": {
            "CivilRegistrationCreate": {
                "type": "object",
                "required": ["event_type", "local_government_code", "event_date", "event_place", "subject_name", "applicant_name", "applicant_relationship"],
                "properties": {
                    "event_type": {"type": "string", "enum": ["BIRTH", "DEATH", "MARRIAGE"]},
                    "local_government_code": {"type": "string"},
                    "event_date": {"type": "string", "format": "date"},
                    "event_place": {"type": "string"},
                    "subject_name": {"type": "string"},
                    "father_or_groom_name": {"type": "string", "nullable": True},
                    "mother_or_bride_name": {"type": "string", "nullable": True},
                    "other_party_name": {"type": "string", "nullable": True},
                    "applicant_name": {"type": "string"},
                    "applicant_relationship": {"type": "string"},
                    "supporting_reference": {"type": "string", "nullable": True}
                }
            },
            "CivilWorkflowAction": {
                "type": "object",
                "required": ["action"],
                "properties": {
                    "action": {"type": "string", "enum": ["START_REVIEW", "APPROVE", "REJECT", "ISSUE_CERTIFICATE"]},
                    "actor": {"type": "string", "deprecated": True, "description": "Ignored; audit actor is derived from the authenticated bearer identity."},
                    "note": {"type": "string", "nullable": True}
                }
            },
            "CivilRegistration": {
                "type": "object",
                "properties": {
                    "registration_id": {"type": "string"},
                    "registration_number": {"type": "string"},
                    "event_type": {"type": "string", "enum": ["BIRTH", "DEATH", "MARRIAGE"]},
                    "status": {"type": "string"},
                    "certificate_number": {"type": "string", "nullable": True},
                    "data_classification": {"type": "string", "enum": ["SYNTHETIC"]}
                }
            }
        }
    }
}


# Keep the service description explicit about the X-Road caller identity and
# the separate application-user bearer token required by protected operations.
for _path, _path_item in BALOCHISTAN_CIVIL_XROAD_OPENAPI["paths"].items():
    for _method, _operation in _path_item.items():
        if _method not in {"get", "post", "put", "patch", "delete"}:
            continue
        _operation.setdefault("parameters", []).append({
            "name": "X-Road-Client",
            "in": "header",
            "required": True,
            "description": "Authenticated X-Road consumer member/subsystem identifier. The provider Security Server independently enforces service access rights.",
            "schema": {"type": "string"},
        })
        if _path == "/api/v1/balochistan/local-government-offices" and _method == "get":
            _operation["security"] = []
        else:
            _operation["security"] = [{"BearerAuth": []}]

BALOCHISTAN_CIVIL_XROAD_OPENAPI["components"]["securitySchemes"] = {
    "BearerAuth": {"type": "http", "scheme": "bearer"}
}


# Local/Domicile certificate services are part of the same provider service.
_DOMICILE_PATHS = {
    "/api/v1/balochistan/domicile/applications": {
        "get": {"operationId": "listBalochistanDomicileApplications", "summary": "List own or jurisdiction-scoped Local/Domicile applications", "responses": {"200": {"description": "Applications"}}},
        "post": {"operationId": "submitBalochistanDomicileApplication", "summary": "Submit a Local or Domicile certificate application", "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object"}}}}, "responses": {"201": {"description": "Application submitted"}}},
    },
    "/api/v1/balochistan/domicile/applications/{application_id}": {
        "get": {"operationId": "getBalochistanDomicileApplication", "summary": "Get an own or jurisdiction-scoped application", "parameters": [{"name": "application_id", "in": "path", "required": True, "schema": {"type": "string"}}], "responses": {"200": {"description": "Application"}, "404": {"description": "Not found"}}}
    },
    "/api/v1/balochistan/domicile/applications/{application_id}/workflow": {
        "post": {"operationId": "progressBalochistanDomicileApplication", "summary": "Review, field-verify, approve, reject, issue or revoke", "parameters": [{"name": "application_id", "in": "path", "required": True, "schema": {"type": "string"}}], "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object"}}}}, "responses": {"200": {"description": "Workflow result"}, "403": {"description": "Insufficient role or jurisdiction"}, "409": {"description": "Invalid transition"}}}
    },
    "/api/v1/balochistan/domicile/applications/{application_id}/history": {
        "get": {"operationId": "getBalochistanDomicileApplicationHistory", "summary": "Read application audit history", "parameters": [{"name": "application_id", "in": "path", "required": True, "schema": {"type": "string"}}], "responses": {"200": {"description": "Audit history"}}}
    },
    "/api/v1/balochistan/domicile/verify/{token}": {
        "get": {"operationId": "verifyBalochistanDomicileCertificate", "summary": "Publicly verify certificate validity without applicant personal data", "parameters": [{"name": "token", "in": "path", "required": True, "schema": {"type": "string"}}], "responses": {"200": {"description": "Minimal certificate validity metadata"}}}
    },
}
BALOCHISTAN_CIVIL_XROAD_OPENAPI["paths"].update(_DOMICILE_PATHS)
for _path, _item in _DOMICILE_PATHS.items():
    for _method, _operation in _item.items():
        if _path.endswith("/verify/{token}"):
            _operation["security"] = []
            continue
        _operation.setdefault("parameters", []).append({
            "name": "X-Road-Client", "in": "header", "required": True,
            "description": "Authenticated X-Road consumer subsystem identity.",
            "schema": {"type": "string"},
        })
        _operation["security"] = [{"BearerAuth": []}]


BALOCHISTAN_CIVIL_XROAD_OPENAPI["paths"]["/api/v1/balochistan/domicile/xroad/verify"] = {
    "post": {
        "operationId": "verifyBalochistanLocalDomicileForHEC",
        "summary": "Verify an issued Local/Domicile certificate for an authorised HEC scholarship eligibility check",
        "description": "X-Road consumer allow-list required. Returns only verification status, certificate type, province and district code; never returns applicant identity or CNIC.",
        "parameters": [{"name": "X-Road-Client", "in": "header", "required": True, "schema": {"type": "string"}}],
        "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["certificate_type", "certificate_number", "identity_subject_ref", "consent_reference"], "properties": {"certificate_type": {"type": "string", "enum": ["LOCAL", "DOMICILE"]}, "certificate_number": {"type": "string"}, "identity_subject_ref": {"type": "string", "minLength": 8, "maxLength": 128}, "consent_reference": {"type": "string"}}}}}},
        "responses": {"200": {"description": "Minimal certificate verification result"}, "403": {"description": "X-Road consumer not authorised"}}
    }
}

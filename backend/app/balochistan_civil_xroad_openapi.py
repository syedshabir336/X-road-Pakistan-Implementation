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
        "/api/v1/balochistan/civil-registrations": {
            "post": {
                "operationId": "submitBalochistanCivilRegistration",
                "summary": "Submit a synthetic birth, death or marriage registration",
                "responses": {"201": {"description": "Synthetic application accepted"}},
            },
            "get": {
                "operationId": "listBalochistanCivilRegistrations",
                "summary": "List synthetic civil registration applications",
                "parameters": [
                    {"name": "event_type", "in": "query", "required": False, "schema": {"type": "string", "enum": ["BIRTH", "DEATH", "MARRIAGE"]}},
                    {"name": "status", "in": "query", "required": False, "schema": {"type": "string"}},
                    {"name": "local_government_code", "in": "query", "required": False, "schema": {"type": "string"}},
                ],
                "responses": {"200": {"description": "Synthetic applications"}},
            },
        },
        "/api/v1/balochistan/civil-registrations/{registration_id}": {
            "get": {
                "operationId": "getBalochistanCivilRegistration",
                "summary": "Retrieve a synthetic registration",
                "parameters": [{"name": "registration_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Registration details"}, "404": {"description": "Not found"}},
            },
        },
        "/api/v1/balochistan/civil-registrations/{registration_id}/workflow": {
            "post": {
                "operationId": "progressBalochistanCivilRegistration",
                "summary": "Advance a synthetic registration workflow",
                "parameters": [{"name": "registration_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Updated registration"}, "409": {"description": "Invalid workflow transition"}},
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
}

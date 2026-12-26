PUNJAB_XROAD_OPENAPI = {
    "openapi": "3.0.3",
    "info": {
        "title": "Synthetic Punjab Provincial Directory",
        "version": "1.0.0",
        "description": "Fictional directory for local X-Road testing only; not connected to Punjab Government systems or official records.",
    },
    "servers": [{"url": "http://pakgov-synthetic-punjab:8000"}],
    "paths": {
        "/api/v1/punjab/districts": {
            "get": {
                "operationId": "listSyntheticPunjabDistricts",
                "summary": "List fictional Punjab district entries",
                "parameters": [{"name": "division", "in": "query", "required": False, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Synthetic district entries", "content": {"application/json": {"schema": {"type": "array", "items": {"$ref": "#/components/schemas/PunjabDistrict"}}}}}},
            }
        },
        "/api/v1/punjab/districts/{district_code}": {
            "get": {
                "operationId": "getSyntheticPunjabDistrict",
                "summary": "Retrieve a fictional Punjab district entry",
                "parameters": [{"name": "district_code", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {
                    "200": {"description": "Synthetic district entry", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/PunjabDistrict"}}}},
                    "404": {"description": "Synthetic entry not found"},
                },
            }
        },
    },
    "components": {"schemas": {"PunjabDistrict": {
        "type": "object",
        "required": ["district_code", "district_name", "division_name", "region_label", "data_classification"],
        "properties": {
            "district_code": {"type": "string", "example": "PB-SYN-LHR"},
            "district_name": {"type": "string", "example": "Lahore (Demo)"},
            "division_name": {"type": "string", "example": "Lahore Division (Demo)"},
            "region_label": {"type": "string", "example": "Synthetic service region A"},
            "data_classification": {"type": "string", "enum": ["SYNTHETIC"]},
        },
    }}},
}

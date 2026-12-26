BALOCHISTAN_XROAD_OPENAPI = {
    "openapi": "3.0.3",
    "info": {
        "title": "Synthetic Balochistan Provincial Directory",
        "version": "1.0.0",
        "description": (
            "Fictional directory fixtures for local X-Road testing only; "
            "not connected to Balochistan Government systems or official records."
        ),
    },
    "servers": [{"url": "http://pakgov-synthetic-balochistan:8000"}],
    "paths": {
        "/api/v1/balochistan/districts": {
            "get": {
                "operationId": "listSyntheticBalochistanDistricts",
                "summary": "List fictional Balochistan district entries",
                "parameters": [{
                    "name": "division",
                    "in": "query",
                    "required": False,
                    "schema": {"type": "string"},
                }],
                "responses": {
                    "200": {
                        "description": "Synthetic district entries",
                        "content": {"application/json": {
                            "schema": {
                                "type": "array",
                                "items": {"$ref": "#/components/schemas/BalochistanDistrict"},
                            }
                        }},
                    }
                },
            }
        },
        "/api/v1/balochistan/districts/{district_code}": {
            "get": {
                "operationId": "getSyntheticBalochistanDistrict",
                "summary": "Retrieve a fictional Balochistan district entry",
                "parameters": [{
                    "name": "district_code",
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string"},
                }],
                "responses": {
                    "200": {
                        "description": "Synthetic district entry",
                        "content": {"application/json": {
                            "schema": {"$ref": "#/components/schemas/BalochistanDistrict"}
                        }},
                    },
                    "404": {"description": "Synthetic entry not found"},
                },
            }
        },
    },
    "components": {
        "schemas": {
            "BalochistanDistrict": {
                "type": "object",
                "required": [
                    "district_code", "district_name", "division_name",
                    "region_label", "data_classification",
                ],
                "properties": {
                    "district_code": {"type": "string", "example": "BA-SYN-QTA"},
                    "district_name": {"type": "string", "example": "Quetta (Demo)"},
                    "division_name": {"type": "string", "example": "Quetta Division (Demo)"},
                    "region_label": {"type": "string", "example": "Synthetic service region A"},
                    "data_classification": {"type": "string", "enum": ["SYNTHETIC"]},
                },
            }
        }
    },
}

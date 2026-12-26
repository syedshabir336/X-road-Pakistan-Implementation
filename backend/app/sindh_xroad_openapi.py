SINDH_XROAD_OPENAPI = {
    "openapi": "3.0.3",
    "info": {
        "title": "Synthetic Sindh Provincial Directory",
        "version": "1.0.0",
        "description": "Fictional district directory for local X-Road testing. Not connected to Sindh Government systems or official records.",
    },
    "servers": [{"url": "http://pakgov-synthetic-sindh:8000"}],
    "paths": {
        "/api/v1/sindh/districts": {
            "get": {
                "operationId": "listSyntheticSindhDistricts",
                "summary": "List fictional Sindh district directory entries",
                "parameters": [{
                    "name": "division", "in": "query", "required": False,
                    "schema": {"type": "string"},
                }],
                "responses": {
                    "200": {
                        "description": "Synthetic district directory entries",
                        "content": {"application/json": {"schema": {
                            "type": "array",
                            "items": {"$ref": "#/components/schemas/SindhDistrict"},
                        }}},
                    }
                },
            }
        },
        "/api/v1/sindh/districts/{district_code}": {
            "get": {
                "operationId": "getSyntheticSindhDistrict",
                "summary": "Retrieve one fictional district directory entry",
                "parameters": [{
                    "name": "district_code", "in": "path", "required": True,
                    "schema": {"type": "string"},
                }],
                "responses": {
                    "200": {
                        "description": "Synthetic district entry",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/SindhDistrict"}}},
                    },
                    "404": {"description": "Synthetic district entry not found"},
                },
            }
        },
    },
    "components": {
        "schemas": {
            "SindhDistrict": {
                "type": "object",
                "required": ["district_code", "district_name", "division_name", "region_label", "data_classification"],
                "properties": {
                    "district_code": {"type": "string", "example": "SD-SYN-KHI-CENTRAL"},
                    "district_name": {"type": "string", "example": "Karachi Central (Demo)"},
                    "division_name": {"type": "string", "example": "Karachi Division (Demo)"},
                    "region_label": {"type": "string", "example": "Synthetic service region A"},
                    "data_classification": {"type": "string", "enum": ["SYNTHETIC"]},
                },
            }
        }
    },
}

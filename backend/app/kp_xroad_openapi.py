KP_XROAD_OPENAPI = {
    "openapi": "3.0.3",
    "info": {"title": "Synthetic KP Provincial Directory", "version": "1.0.0", "description": "Fictional directory for local X-Road testing only; not connected to KP Government systems or official records."},
    "servers": [{"url": "http://pakgov-synthetic-kp:8000"}],
    "paths": {
        "/api/v1/kp/districts": {"get": {"operationId": "listSyntheticKPDistricts", "summary": "List fictional KP district entries", "parameters": [{"name": "division", "in": "query", "required": False, "schema": {"type": "string"}}], "responses": {"200": {"description": "Synthetic district entries", "content": {"application/json": {"schema": {"type": "array", "items": {"$ref": "#/components/schemas/KPDistrict"}}}}}}}},
        "/api/v1/kp/districts/{district_code}": {"get": {"operationId": "getSyntheticKPDistrict", "summary": "Retrieve a fictional KP district entry", "parameters": [{"name": "district_code", "in": "path", "required": True, "schema": {"type": "string"}}], "responses": {"200": {"description": "Synthetic district entry", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/KPDistrict"}}}}, "404": {"description": "Synthetic entry not found"}}}},
    },
    "components": {"schemas": {"KPDistrict": {"type": "object", "required": ["district_code", "district_name", "division_name", "region_label", "data_classification"], "properties": {"district_code": {"type": "string", "example": "KP-SYN-PES"}, "district_name": {"type": "string", "example": "Peshawar (Demo)"}, "division_name": {"type": "string", "example": "Peshawar Division (Demo)"}, "region_label": {"type": "string", "example": "Synthetic service region A"}, "data_classification": {"type": "string", "enum": ["SYNTHETIC"]}}}}}
}

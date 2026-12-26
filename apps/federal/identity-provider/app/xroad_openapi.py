"""Minimal OpenAPI 3 description published to the X-Road provider Security Server."""

XROAD_OPENAPI = {
    "openapi": "3.0.3",
    "info": {
        "title": "Synthetic NADRA Identity Verification",
        "version": "1.0.0",
        "description": "Test-only identity verification against fictional records. Not connected to NADRA or government systems.",
    },
    "servers": [
        {"url": "http://pakgov-synthetic-nadra:8000"}
    ],
    "paths": {
        "/api/v1/identity/verify": {
            "post": {
                "operationId": "verifySyntheticIdentity",
                "summary": "Verify a synthetic identity identifier",
                "description": "Checks only the local synthetic demonstration dataset.",
                "tags": ["identity"],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["cnic"],
                                "properties": {
                                    "cnic": {
                                        "type": "string",
                                        "example": "00000-0000000-0",
                                        "description": "Reserved fictional identifier used only in this demo.",
                                    }
                                },
                            }
                        }
                    },
                },
                "responses": {
                    "200": {
                        "description": "Verification result from synthetic records.",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["verified", "identity_status", "data_classification", "message"],
                                    "properties": {
                                        "verified": {"type": "boolean"},
                                        "citizen_id": {"type": "string", "nullable": True},
                                        "identity_status": {"type": "string"},
                                        "data_classification": {"type": "string", "enum": ["SYNTHETIC"]},
                                        "message": {"type": "string"},
                                    },
                                },
                                "example": {
                                    "verified": True,
                                    "citizen_id": "PK-SYN-000001",
                                    "identity_status": "ACTIVE",
                                    "data_classification": "SYNTHETIC",
                                    "message": "Matched synthetic demonstration record.",
                                },
                            }
                        },
                    }
                },
            }
        }
    },
}

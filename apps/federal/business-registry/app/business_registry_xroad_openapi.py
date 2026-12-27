BUSINESS_REGISTRY_XROAD_OPENAPI = {
 "openapi":"3.0.3",
 "info":{"title":"Pakistan National Business Registry (Synthetic)","version":"0.1.0","description":"Synthetic business verification API; not an official registrar."},
 "servers":[{"url":"http://pakgov-business-registry:8000"}],
 "paths":{
  "/api/v1/business-registry/entity-types":{"get":{"operationId":"listBusinessEntityTypes","summary":"List supported entity classifications","responses":{"200":{"description":"Entity types and responsible authority"}}}},\n  "/api/v1/business-registry/jurisdictions":{"get":{"operationId":"listBusinessRegistryJurisdictions","summary":"List jurisdiction policy metadata and legal-source references","responses":{"200":{"description":"Jurisdiction policy catalogue; informational only and not a grant of statutory authority"}}}},
  "/api/v1/business-registry/verify/{registration_number}":{"get":{"operationId":"verifyBusinessRegistration","summary":"Verify an active business registration","parameters":[{"name":"registration_number","in":"path","required":True,"schema":{"type":"string"}}],"responses":{"200":{"description":"Minimal public verification record"},"404":{"description":"No active registration found"}}}},
  "/api/v1/business-registry/search":{"get":{"operationId":"searchActiveBusinesses","summary":"Search active public business records","parameters":[{"name":"q","in":"query","required":True,"schema":{"type":"string","minLength":2}}],"responses":{"200":{"description":"Active business records"}}}}
 }
}

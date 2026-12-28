BUSINESS_REGISTRY_XROAD_OPENAPI = {
 "openapi":"3.0.3",
 "info":{"title":"Pakistan National Business Registry (Synthetic)","version":"0.1.0","description":"Synthetic business verification API; not an official registrar."},
 "servers":[{"url":"http://pakgov-business-registry:8000"}],
 "paths":{
  "/api/v1/business-registry/entity-types":{"get":{"operationId":"listBusinessEntityTypes","summary":"List supported entity classifications","responses":{"200":{"description":"Entity types and responsible authority"}}}},
  "/api/v1/business-registry/jurisdictions":{"get":{"operationId":"listBusinessRegistryJurisdictions","summary":"List jurisdiction policy metadata and legal-source references","responses":{"200":{"description":"Jurisdiction policy catalogue; informational only and not a grant of statutory authority"}}}},
  "/api/v1/business-registry/verify/{registration_number}":{"get":{"operationId":"verifyBusinessRegistration","summary":"Verify an active business registration","parameters":[{"name":"registration_number","in":"path","required":True,"schema":{"type":"string"}}],"responses":{"200":{"description":"Minimal public verification record"},"404":{"description":"No active registration found"}}}},
  "/api/v1/business-registry/balochistan/partnership-applications":{"post":{"operationId":"createBalochistanPartnershipApplication","summary":"Create a synthetic section 58 partnership application draft","responses":{"201":{"description":"Application draft"}}}},
  "/api/v1/business-registry/balochistan/partnership-applications/mine":{"get":{"operationId":"listMyBalochistanPartnershipApplications","summary":"List the authenticated applicant's own applications","responses":{"200":{"description":"Applicant-owned applications"}}}},
  "/api/v1/business-registry/balochistan/partnership-applications/mine/{application_id}":{"put":{"operationId":"updateMyBalochistanPartnershipApplication","summary":"Update a draft or correction-requested application","responses":{"200":{"description":"Updated application draft"}}}},
  "/api/v1/business-registry/balochistan/partnership-applications/{application_id}/submit":{"post":{"operationId":"submitBalochistanPartnershipApplication","summary":"Submit a complete partnership application","responses":{"200":{"description":"Submitted application"}}}},
  "/api/v1/business-registry/balochistan/partnership-applications/registrar/queue":{"get":{"operationId":"listBalochistanPartnershipRegistrarQueue","summary":"List applications in the Balochistan Registrar queue","responses":{"200":{"description":"Province-scoped registrar queue"}}}},
  "/api/v1/business-registry/balochistan/partnership-applications/{application_id}/review":{"post":{"operationId":"startBalochistanPartnershipReview","summary":"Start Registrar review","responses":{"200":{"description":"Application under review"}}}},
  "/api/v1/business-registry/balochistan/partnership-applications/{application_id}/corrections":{"post":{"operationId":"requestBalochistanPartnershipCorrections","summary":"Request applicant corrections","responses":{"200":{"description":"Correction-requested application"}}}},
  "/api/v1/business-registry/balochistan/partnership-applications/{application_id}/decision":{"post":{"operationId":"recordBalochistanPartnershipRegistrarDecision","summary":"Record the competent Registrar's decision and official registration number","responses":{"200":{"description":"Registrar-attributed decision"}}}},
  "/api/v1/business-registry/search":{"get":{"operationId":"searchActiveBusinesses","summary":"Search active public business records","parameters":[{"name":"q","in":"query","required":True,"schema":{"type":"string","minLength":2}}],"responses":{"200":{"description":"Active business records"}}}}
 }
}

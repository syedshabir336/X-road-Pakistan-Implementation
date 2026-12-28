import pytest

from app.business_registry_evidence import (
    EvidenceCleanupError, EvidenceIntakeDisabled, EvidenceIntakeService, EvidenceRejected,
)


class MemoryStorage:
    def __init__(self):
        self.quarantine = {}
        self.clean = {}

    def put_quarantine(self, chunks, *, object_key):
        self.quarantine[object_key] = b"".join(chunks)

    def promote_clean(self, *, object_key, evidence_key):
        self.clean[evidence_key] = self.quarantine.pop(object_key)
        return evidence_key

    def delete_quarantine(self, *, object_key):
        self.quarantine.pop(object_key, None)

    def delete_clean(self, *, evidence_key):
        self.clean.pop(evidence_key, None)


class Scanner:
    def __init__(self, result="CLEAN"):
        self.result = result

    def scan(self, *, object_key):
        return self.result


def test_evidence_intake_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("BUSINESS_REGISTRY_EVIDENCE_UPLOAD_ENABLED", raising=False)
    service = EvidenceIntakeService(MemoryStorage(), Scanner())
    with pytest.raises(EvidenceIntakeDisabled):
        service.intake([b"%PDF-1.7 synthetic"], media_type="application/pdf",
                       filename="synthetic.pdf", evidence_key="case/evidence-1")


def test_evidence_intake_quarantines_scans_hashes_and_promotes_clean_file():
    import hashlib
    content = b"%PDF-1.7 synthetic document"
    storage = MemoryStorage()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True)
    receipt = service.intake([content[:8], content[8:]], media_type="application/pdf",
                             filename="sample.pdf", evidence_key="case/evidence-1")
    assert receipt.sha256 == hashlib.sha256(content).hexdigest()
    assert receipt.size_bytes == len(content)
    assert receipt.scan_result == "CLEAN"
    assert storage.clean["case/evidence-1"] == content
    assert not storage.quarantine


def test_evidence_intake_rejects_bad_signature_and_cleans_quarantine():
    storage = MemoryStorage()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True)
    with pytest.raises(EvidenceRejected, match="signature"):
        service.intake([b"not a PDF"], media_type="application/pdf",
                       filename="sample.pdf", evidence_key="case/bad")
    assert not storage.quarantine
    assert not storage.clean


def test_evidence_intake_fails_closed_on_scan_error():
    storage = MemoryStorage()
    service = EvidenceIntakeService(storage, Scanner("ERROR"), enabled=True)
    with pytest.raises(EvidenceRejected, match="malware"):
        service.intake([b"%PDF-1.7 synthetic"], media_type="application/pdf",
                       filename="sample.pdf", evidence_key="case/scan-error")
    assert not storage.quarantine
    assert not storage.clean


def test_evidence_intake_enforces_size_limit():
    storage = MemoryStorage()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True, max_bytes=12)
    with pytest.raises(EvidenceRejected, match="size"):
        service.intake([b"%PDF-1.7 this is too long"], media_type="application/pdf",
                       filename="sample.pdf", evidence_key="case/large")
    assert not storage.quarantine


def test_evidence_intake_rejects_path_like_filename_before_storage():
    storage = MemoryStorage()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True)
    with pytest.raises(EvidenceRejected, match="filename"):
        service.intake([b"%PDF-1.7"], media_type="application/pdf",
                       filename="../sample.pdf", evidence_key="case/path")
    assert not storage.quarantine


def test_evidence_intake_rejects_non_byte_stream_chunk_and_cleans_quarantine():
    storage = MemoryStorage()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True)
    with pytest.raises(EvidenceRejected, match="non-byte"):
        service.intake([b"%PDF-1.7", "not bytes"], media_type="application/pdf",
                       filename="sample.pdf", evidence_key="case/non-byte")
    assert not storage.quarantine
    assert not storage.clean


def test_evidence_intake_requires_positive_size_limit():
    with pytest.raises(ValueError, match="positive integer"):
        EvidenceIntakeService(MemoryStorage(), Scanner(), enabled=True, max_bytes=0)


def test_quarantine_object_key_is_random_and_not_derived_from_evidence_key():
    class RecordingStorage(MemoryStorage):
        def __init__(self):
            super().__init__()
            self.keys = []

        def put_quarantine(self, chunks, *, object_key):
            self.keys.append(object_key)
            super().put_quarantine(chunks, object_key=object_key)

    storage = RecordingStorage()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True)
    content = b"%PDF-1.7 synthetic"
    service.intake([content], media_type="application/pdf", filename="sample.pdf",
                   evidence_key="case/record-1")
    service.intake([content], media_type="application/pdf", filename="sample.pdf",
                   evidence_key="case/record-1")
    assert len(storage.keys) == 2
    assert storage.keys[0] != storage.keys[1]
    assert all(key.startswith("quarantine/") for key in storage.keys)


def test_evidence_intake_cleans_quarantine_when_scanner_raises():
    class RaisingScanner:
        def scan(self, *, object_key):
            raise RuntimeError("scanner unavailable")

    storage = MemoryStorage()
    service = EvidenceIntakeService(storage, RaisingScanner(), enabled=True)
    with pytest.raises(RuntimeError, match="scanner unavailable"):
        service.intake([b"%PDF-1.7 synthetic"], media_type="application/pdf",
                       filename="sample.pdf", evidence_key="case/scanner-exception")
    assert not storage.quarantine
    assert not storage.clean


def test_evidence_intake_cleans_quarantine_when_promotion_fails():
    class FailingPromotionStorage(MemoryStorage):
        def promote_clean(self, *, object_key, evidence_key):
            raise RuntimeError("promotion unavailable")

    storage = FailingPromotionStorage()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True)
    with pytest.raises(RuntimeError, match="promotion unavailable"):
        service.intake([b"%PDF-1.7 synthetic"], media_type="application/pdf",
                       filename="sample.pdf", evidence_key="case/promotion-error")
    assert not storage.quarantine
    assert not storage.clean


def test_evidence_intake_cleans_partial_quarantine_when_storage_write_fails():
    class PartialWriteStorage(MemoryStorage):
        def put_quarantine(self, chunks, *, object_key):
            self.quarantine[object_key] = next(iter(chunks))
            raise RuntimeError("storage write interrupted")

    storage = PartialWriteStorage()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True)
    with pytest.raises(RuntimeError, match="storage write interrupted"):
        service.intake([b"%PDF-1.7 synthetic"], media_type="application/pdf",
                       filename="sample.pdf", evidence_key="case/storage-error")
    assert not storage.quarantine
    assert not storage.clean



from app.business_registry_evidence import (
    EvidenceAuditUnavailable, EvidenceUploadBoundary, EvidenceUploadDenied,
    EvidenceUploadPrincipal, StrictEvidenceUploadAuthorizer,
)


class RecordingAudit:
    def __init__(self, fail_on=None):
        self.events = []
        self.fail_on = fail_on

    def record(self, *, event_type, actor_id, application_id, evidence_key):
        if event_type == self.fail_on:
            raise RuntimeError("audit sink unavailable")
        self.events.append((event_type, actor_id, application_id, evidence_key))


def applicant_principal(**overrides):
    values = dict(actor_id="oidc-subject-123", application_id="application-1",
                  jurisdiction="BALOCHISTAN", roles=("BUSINESS_APPLICANT",),
                  applicant_reference="applicant-1",
                  application_owner_reference="applicant-1")
    values.update(overrides)
    return EvidenceUploadPrincipal(**values)


def test_evidence_upload_boundary_allows_only_verified_application_owner():
    storage = MemoryStorage()
    audit = RecordingAudit()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True)
    boundary = EvidenceUploadBoundary(service, StrictEvidenceUploadAuthorizer(), audit)
    receipt = boundary.intake([b"%PDF-1.7 synthetic"], principal=applicant_principal(),
                              media_type="application/pdf", filename="sample.pdf",
                              evidence_key="evidence-1")
    assert receipt.evidence_key == "evidence-1"
    assert [event[0] for event in audit.events] == [
        "EVIDENCE_UPLOAD_REQUESTED", "EVIDENCE_INTAKE_COMPLETED"
    ]
    assert audit.events[0][1:3] == ("oidc-subject-123", "application-1")


@pytest.mark.parametrize("principal", [
    applicant_principal(application_owner_reference="someone-else"),
    applicant_principal(roles=("AUDITOR",)),
    applicant_principal(jurisdiction="PUNJAB"),
    applicant_principal(roles=("REGISTRAR",), authority="PROVINCIAL_REGISTRAR",
                        province="PUNJAB"),
])
def test_evidence_upload_boundary_denies_wrong_owner_role_or_jurisdiction(principal):
    storage = MemoryStorage()
    audit = RecordingAudit()
    boundary = EvidenceUploadBoundary(
        EvidenceIntakeService(storage, Scanner(), enabled=True),
        StrictEvidenceUploadAuthorizer(), audit
    )
    with pytest.raises(EvidenceUploadDenied):
        boundary.intake([b"%PDF-1.7 synthetic"], principal=principal,
                        media_type="application/pdf", filename="sample.pdf",
                        evidence_key="evidence-2")
    assert not storage.quarantine
    assert not audit.events


def test_evidence_upload_boundary_allows_balochistan_registrar_scope():
    principal = applicant_principal(
        roles=("REGISTRAR",), applicant_reference=None,
        application_owner_reference=None, authority="PROVINCIAL_REGISTRAR",
        province="BALOCHISTAN"
    )
    assert StrictEvidenceUploadAuthorizer().authorize(principal)


def test_evidence_upload_boundary_fails_before_storage_if_audit_unavailable():
    storage = MemoryStorage()
    audit = RecordingAudit(fail_on="EVIDENCE_UPLOAD_REQUESTED")
    boundary = EvidenceUploadBoundary(
        EvidenceIntakeService(storage, Scanner(), enabled=True),
        StrictEvidenceUploadAuthorizer(), audit
    )
    with pytest.raises(EvidenceAuditUnavailable, match="refused"):
        boundary.intake([b"%PDF-1.7 synthetic"], principal=applicant_principal(),
                        media_type="application/pdf", filename="sample.pdf",
                        evidence_key="evidence-3")
    assert not storage.quarantine
    assert not storage.clean


def test_evidence_upload_boundary_fails_closed_on_malformed_principal_roles():
    storage = MemoryStorage()
    audit = RecordingAudit()
    boundary = EvidenceUploadBoundary(
        EvidenceIntakeService(storage, Scanner(), enabled=True),
        StrictEvidenceUploadAuthorizer(), audit
    )
    malformed = applicant_principal(roles=None)
    with pytest.raises(EvidenceUploadDenied):
        boundary.intake([b"%PDF-1.7 synthetic"], principal=malformed,
                        media_type="application/pdf", filename="sample.pdf",
                        evidence_key="evidence-malformed")
    assert not storage.quarantine
    assert not audit.events



def test_evidence_intake_cleans_clean_namespace_when_promotion_moves_then_raises():
    class MoveThenFailStorage(MemoryStorage):
        def promote_clean(self, *, object_key, evidence_key):
            self.clean[evidence_key] = self.quarantine.pop(object_key)
            raise RuntimeError("promotion response lost after move")

    storage = MoveThenFailStorage()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True)
    with pytest.raises(RuntimeError, match="response lost"):
        service.intake([b"%PDF-1.7 synthetic"], media_type="application/pdf",
                       filename="sample.pdf", evidence_key="case/uncertain-promotion")
    assert not storage.quarantine
    assert not storage.clean


def test_evidence_intake_surfaces_uncertain_cleanup_failure():
    class UncleanableStorage(MemoryStorage):
        def delete_clean(self, *, evidence_key):
            raise RuntimeError("clean namespace unavailable")

    class MoveThenFailStorage(UncleanableStorage):
        def promote_clean(self, *, object_key, evidence_key):
            self.clean[evidence_key] = self.quarantine.pop(object_key)
            raise RuntimeError("promotion response lost")

    storage = MoveThenFailStorage()
    service = EvidenceIntakeService(storage, Scanner(), enabled=True)
    with pytest.raises(EvidenceCleanupError, match="cleanup operation"):
        service.intake([b"%PDF-1.7 synthetic"], media_type="application/pdf",
                       filename="sample.pdf", evidence_key="case/uncertain-cleanup")
    assert not storage.quarantine
    assert "case/uncertain-cleanup" in storage.clean

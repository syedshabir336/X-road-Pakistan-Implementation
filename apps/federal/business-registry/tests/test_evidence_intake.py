import pytest

from app.business_registry_evidence import (
    EvidenceIntakeDisabled, EvidenceIntakeService, EvidenceRejected,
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

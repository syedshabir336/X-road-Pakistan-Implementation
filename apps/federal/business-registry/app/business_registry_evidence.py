"""Fail-closed evidence intake orchestration interfaces.

No production storage or malware scanner is bundled. Uploads remain disabled
unless an operator explicitly enables the feature and injects approved adapters.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from typing import Iterable, Protocol
from uuid import uuid4


DEFAULT_MAX_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {
    "application/pdf": (".pdf", b"%PDF-"),
    "image/jpeg": (".jpg", b"\xff\xd8\xff"),
    "image/png": (".png", b"\x89PNG\r\n\x1a\n"),
}


class EvidenceIntakeError(Exception):
    """Base error for rejected evidence intake."""


class EvidenceIntakeDisabled(EvidenceIntakeError):
    """Raised when the feature flag is off or adapters are not configured."""


class EvidenceRejected(EvidenceIntakeError):
    """Raised when file policy or malware scanning rejects an object."""


class QuarantineStorage(Protocol):
    def put_quarantine(self, chunks: Iterable[bytes], *, object_key: str) -> None: ...
    def promote_clean(self, *, object_key: str, evidence_key: str) -> str: ...
    def delete_quarantine(self, *, object_key: str) -> None: ...


class MalwareScanner(Protocol):
    def scan(self, *, object_key: str) -> str: ...


@dataclass(frozen=True)
class EvidenceReceipt:
    evidence_key: str
    sha256: str
    size_bytes: int
    media_type: str
    scan_result: str


def evidence_upload_enabled() -> bool:
    """Uploads are disabled unless explicitly enabled in a controlled environment."""
    return os.getenv("BUSINESS_REGISTRY_EVIDENCE_UPLOAD_ENABLED", "false").strip().lower() == "true"


class EvidenceIntakeService:
    """Quarantine -> scan -> promote pipeline; fail closed on every uncertain outcome."""

    def __init__(self, storage: QuarantineStorage | None = None,
                 scanner: MalwareScanner | None = None, *, enabled: bool | None = None,
                 max_bytes: int = DEFAULT_MAX_BYTES):
        self.storage = storage
        self.scanner = scanner
        self.enabled = evidence_upload_enabled() if enabled is None else enabled
        if not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or max_bytes <= 0:
            raise ValueError("max_bytes must be a positive integer.")
        self.max_bytes = max_bytes

    def intake(self, chunks: Iterable[bytes], *, media_type: str,
               filename: str, evidence_key: str) -> EvidenceReceipt:
        if not self.enabled or self.storage is None or self.scanner is None:
            raise EvidenceIntakeDisabled("Evidence upload is disabled or approved adapters are not configured.")
        if not isinstance(filename, str) or not filename or any(char in filename for char in ("/", chr(92), chr(0))):
            raise EvidenceRejected("Invalid evidence filename.")
        if not isinstance(evidence_key, str) or not evidence_key.strip():
            raise EvidenceRejected("A server-issued evidence key is required.")
        if not isinstance(media_type, str):
            raise EvidenceRejected("Unsupported evidence media type.")
        media_type = media_type.lower().strip()
        policy = ALLOWED_TYPES.get(media_type)
        if policy is None or not filename.lower().endswith(policy[0]):
            raise EvidenceRejected("Unsupported evidence file type.")
        _, magic = policy
        digest = hashlib.sha256()
        size = 0
        prefix = bytearray()

        def bounded_chunks():
            nonlocal size
            for chunk in chunks:
                if not isinstance(chunk, bytes):
                    raise EvidenceRejected("Evidence stream yielded a non-byte chunk.")
                if not chunk:
                    continue
                size += len(chunk)
                if size > self.max_bytes:
                    raise EvidenceRejected("Evidence file exceeds the configured size limit.")
                if len(prefix) < len(magic):
                    prefix.extend(chunk[:len(magic) - len(prefix)])
                digest.update(chunk)
                yield chunk

        # Never derive storage paths from applicant-supplied filenames or identifiers.
        object_key = "quarantine/" + uuid4().hex
        try:
            self.storage.put_quarantine(bounded_chunks(), object_key=object_key)
            if size == 0 or bytes(prefix) != magic:
                raise EvidenceRejected("File signature does not match the allowed media type.")
            scan_result = self.scanner.scan(object_key=object_key)
            if scan_result != "CLEAN":
                raise EvidenceRejected("Evidence did not pass malware scanning.")
            promoted = self.storage.promote_clean(object_key=object_key, evidence_key=evidence_key)
            if not promoted:
                raise EvidenceIntakeError("Evidence storage did not confirm promotion.")
            return EvidenceReceipt(evidence_key=promoted, sha256=digest.hexdigest(),
                                   size_bytes=size, media_type=media_type,
                                   scan_result=scan_result)
        except Exception:
            # Quarantine cleanup is best effort; failure still propagates and never releases content.
            try:
                self.storage.delete_quarantine(object_key=object_key)
            except Exception:
                pass
            raise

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


class EvidenceCleanupError(EvidenceIntakeError):
    """Raised when an intake failure also leaves storage cleanup uncertain."""


class QuarantineStorage(Protocol):
    def put_quarantine(self, chunks: Iterable[bytes], *, object_key: str) -> None: ...
    def promote_clean(self, *, object_key: str, evidence_key: str) -> str: ...
    def delete_quarantine(self, *, object_key: str) -> None: ...
    def delete_clean(self, *, evidence_key: str) -> None: ...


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
        except Exception as intake_error:
            # Promotion adapters can fail after moving bytes. Attempt cleanup in both
            # namespaces so a partial move cannot silently leave an attachable object.
            cleanup_errors = []
            for cleanup in (
                lambda: self.storage.delete_quarantine(object_key=object_key),
                lambda: self.storage.delete_clean(evidence_key=evidence_key),
            ):
                try:
                    cleanup()
                except Exception as cleanup_error:
                    cleanup_errors.append(cleanup_error)
            if cleanup_errors:
                raise EvidenceCleanupError(
                    f"Evidence intake failed and {len(cleanup_errors)} storage cleanup operation(s) failed."
                ) from intake_error
            raise



@dataclass(frozen=True)
class EvidenceUploadPrincipal:
    """Server-verified identity and resource scope; never construct from request fields."""
    actor_id: str
    application_id: str
    jurisdiction: str
    roles: tuple[str, ...]
    applicant_reference: str | None = None
    application_owner_reference: str | None = None
    authority: str | None = None
    province: str | None = None


class EvidenceUploadDenied(EvidenceIntakeError):
    """Raised when the verified actor is not authorised for the application."""


class EvidenceAuditUnavailable(EvidenceIntakeError):
    """Raised when the required audit sink cannot record an event."""


class EvidenceAuditSink(Protocol):
    def record(self, *, event_type: str, actor_id: str,
               application_id: str, evidence_key: str) -> None: ...


class EvidenceUploadAuthorizer(Protocol):
    def authorize(self, principal: EvidenceUploadPrincipal) -> bool: ...


class StrictEvidenceUploadAuthorizer:
    """Default policy: owning applicant or Balochistan Registrar with explicit scope."""

    def authorize(self, principal: EvidenceUploadPrincipal) -> bool:
        if (not isinstance(principal.actor_id, str) or not principal.actor_id.strip()
                or not isinstance(principal.application_id, str) or not principal.application_id.strip()
                or not isinstance(principal.roles, (tuple, list))
                or any(not isinstance(role, str) for role in principal.roles)):
            return False
        roles = set(principal.roles)
        is_owner = (
            bool(principal.applicant_reference)
            and principal.applicant_reference == principal.application_owner_reference
            and bool(roles.intersection({"CITIZEN", "BUSINESS_APPLICANT"}))
        )
        is_registrar = (
            "REGISTRAR" in roles
            and principal.authority == "PROVINCIAL_REGISTRAR"
            and principal.province == "BALOCHISTAN"
            and principal.jurisdiction == "BALOCHISTAN"
        )
        return is_owner or is_registrar


class EvidenceUploadBoundary:
    """Identity-bound, audited entry point around the lower-level intake pipeline.

    The caller must supply identity and application ownership resolved by trusted
    server-side authentication/database code, never by browser-provided fields.
    """

    def __init__(self, intake: EvidenceIntakeService,
                 authorizer: EvidenceUploadAuthorizer,
                 audit: EvidenceAuditSink):
        self.intake_service = intake
        self.authorizer = authorizer
        self.audit = audit

    def intake(self, chunks: Iterable[bytes], *, principal: EvidenceUploadPrincipal,
               media_type: str, filename: str, evidence_key: str) -> EvidenceReceipt:
        if not isinstance(principal, EvidenceUploadPrincipal):
            raise EvidenceUploadDenied("A server-verified upload principal is required.")
        if principal.jurisdiction != "BALOCHISTAN":
            raise EvidenceUploadDenied("Evidence upload is not enabled for this jurisdiction.")
        if not self.authorizer.authorize(principal):
            raise EvidenceUploadDenied("The actor is not authorised for this application.")
        # Audit is a mandatory precondition. If it is unavailable, no bytes are accepted.
        try:
            self.audit.record(event_type="EVIDENCE_UPLOAD_REQUESTED",
                              actor_id=principal.actor_id,
                              application_id=principal.application_id,
                              evidence_key=evidence_key)
        except Exception as exc:
            raise EvidenceAuditUnavailable("Evidence audit is unavailable; upload refused.") from exc
        receipt = self.intake_service.intake(
            chunks, media_type=media_type, filename=filename, evidence_key=evidence_key
        )
        # Record the promotion intent before any later workflow links the receipt.
        try:
            self.audit.record(event_type="EVIDENCE_INTAKE_COMPLETED",
                              actor_id=principal.actor_id,
                              application_id=principal.application_id,
                              evidence_key=receipt.evidence_key)
        except Exception as exc:
            # The content has been promoted; report the audit failure explicitly so
            # the caller can quarantine/hold it operationally rather than link it.
            raise EvidenceAuditUnavailable(
                "Evidence was stored but completion audit failed; do not attach the receipt."
            ) from exc
        return receipt

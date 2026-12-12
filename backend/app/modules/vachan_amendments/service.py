import hashlib
import logging
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.models import Amendment, Document, ExtractedFact, Obligation
from app.modules.vachan_amendments.amendment_engine import build_amendment_candidate
from app.modules.vachan_amendments.document_parser import (
    DocumentValidationError,
    parse_document,
    validate_document,
)
from app.modules.vachan_amendments.evidence import (
    deterministic_obligations,
    verify_payload,
)
from app.modules.vachan_amendments.extraction import (
    AIProviderError,
    ExtractionProvider,
)
from app.modules.vachan_amendments.repository import (
    ProcessingAlreadyActive,
    VachanRepository,
)
from app.modules.vachan_amendments.schemas import (
    AmendmentDecisionRecord,
    AmendmentDecisionRequest,
    AmendmentHistoryResponse,
    AmendmentResolutionResponse,
    DocumentType,
    DocumentStatusItem,
    EvidenceLocation,
    ExtractionResponse,
    ObligationDecisionRequest,
    ProcessingStatusResponse,
    UploadResponse,
    VersionMetadataInput,
)
from app.storage import DocumentStorageError


logger = logging.getLogger(__name__)


class ShipmentNotFoundError(LookupError):
    pass


class DocumentNotFoundError(LookupError):
    pass


class ObligationNotFoundError(LookupError):
    pass


class AmendmentNotFoundError(LookupError):
    pass


class ReviewConflictError(ValueError):
    pass


class VachanService:
    def __init__(
        self,
        repository: VachanRepository,
        *,
        ai_provider: ExtractionProvider | None = None,
        max_upload_bytes: int = 25 * 1024 * 1024,
        max_pdf_pages: int = 20,
    ) -> None:
        self.repository = repository
        self.ai_provider = ai_provider
        self.max_upload_bytes = max_upload_bytes
        self.max_pdf_pages = max(1, max_pdf_pages)

    def _shipment_or_raise(self, shipment_id: UUID):
        shipment = self.repository.get_shipment(shipment_id)
        if shipment is None:
            raise ShipmentNotFoundError(f"Shipment {shipment_id} was not found")
        return shipment

    def _document_or_raise(self, shipment_id: UUID, document_id: UUID) -> Document:
        self._shipment_or_raise(shipment_id)
        document = next(
            (item for item in self.repository.list_documents(shipment_id) if item.id == document_id),
            None,
        )
        if document is None:
            raise DocumentNotFoundError(f"Document {document_id} was not found")
        return document

    def upload_document(
        self,
        shipment_id: UUID,
        *,
        filename: str,
        mime_type: str | None,
        content: bytes,
        document_type: DocumentType,
        version: VersionMetadataInput,
    ) -> UploadResponse:
        self._shipment_or_raise(shipment_id)
        clean_name, normalized_mime, content = validate_document(
            filename,
            mime_type,
            content,
            max_bytes=self.max_upload_bytes,
        )
        existing_versions = self.repository.list_versions(shipment_id)
        explicit_predecessor = version.predecessor_document_id
        if explicit_predecessor is not None:
            predecessor = self.repository.get_version(explicit_predecessor)
            if predecessor is None or predecessor.shipment_id != shipment_id:
                raise DocumentValidationError("Predecessor document must belong to this shipment")
            relationship_status = "explicit"
        else:
            predecessor = next(
                (
                    item
                    for item in reversed(existing_versions)
                    if item.document_type == document_type
                    and item.attachment_of_document_id is None
                ),
                None,
            )
            relationship_status = "inferred" if predecessor else "unlinked"
            if predecessor is not None:
                version = version.model_copy(
                    update={"predecessor_document_id": predecessor.document_id}
                )

        if version.attachment_of_document_id is not None:
            parent = self.repository.get_version(version.attachment_of_document_id)
            if parent is None or parent.shipment_id != shipment_id:
                raise DocumentValidationError("Email attachment parent must belong to this shipment")
            if parent.document_type != "buyer_email":
                raise DocumentValidationError("Attachment parent must be an email document")

        if explicit_predecessor is not None:
            version = version.model_copy(
                update={"predecessor_document_id": explicit_predecessor}
            )

        document = Document(
            id=uuid4(),
            document_type=document_type,
            filename=clean_name,
            mime_type=normalized_mime,
            processing_status="uploaded",
            uploaded_at=datetime.now(timezone.utc),
        )
        digest = hashlib.sha256(content).hexdigest()
        stored_document, duplicate = self.repository.upload_document(
            shipment_id,
            document,
            content,
            digest,
            version,
            relationship_status,
        )
        stored_version = self.repository.get_version(stored_document.id)
        return UploadResponse(
            document=stored_document,
            sha256=digest,
            duplicate=duplicate,
            predecessor_document_id=(
                stored_version.predecessor_document_id if stored_version else None
            ),
            relationship_status=(
                stored_version.relationship_status if stored_version else relationship_status
            ),
        )

    @staticmethod
    def _cached_result(record: dict) -> ExtractionResponse:
        extraction_json = record.get("extraction_json")
        if isinstance(extraction_json, dict):
            return ExtractionResponse.model_validate(extraction_json)
        document_id = record["document_id"]
        return ExtractionResponse(
            document_id=document_id,
            status="needs_review",
            warnings=["Extraction is already in progress or requires retry."],
            attempt_count=record.get("attempt_count", 0),
        )

    def extract_document(self, shipment_id: UUID, document_id: UUID) -> ExtractionResponse:
        document = self._document_or_raise(shipment_id, document_id)
        self.adopt_existing_document(shipment_id, document_id)
        record = self.repository.get_processing_record(document_id)
        if record is None or record.get("shipment_id") != shipment_id:
            raise DocumentNotFoundError(f"Document processing record for {document_id} was not found")

        try:
            started = self.repository.begin_processing(document_id)
        except ProcessingAlreadyActive:
            raise
        if started["processing_status"] in {"extracted", "needs_review", "unsupported_format"}:
            return self._cached_result(started)

        try:
            content = self.repository.get_document_content(document_id)
            if content is None:
                raise DocumentStorageError("Original document bytes are unavailable")
            parsed = parse_document(
                document.mime_type or "",
                content,
                page_parser=self.ai_provider,
                max_pdf_pages=self.max_pdf_pages,
            )
            if parsed.email is not None:
                self.repository.update_email_metadata(
                    document_id,
                    parsed.email.model_dump(mode="python"),
                )

            warnings = list(parsed.warnings)
            if parsed.unsupported:
                result = ExtractionResponse(
                    document_id=document_id,
                    status="unsupported_format",
                    warnings=warnings,
                    attempt_count=started["attempt_count"],
                )
                self.repository.complete_processing(
                    shipment_id,
                    document_id,
                    result,
                    [segment.model_dump(mode="json") for segment in parsed.segments],
                    parsed.full_text,
                    None,
                )
                return result

            if self.ai_provider is None:
                facts: list[ExtractedFact] = []
                obligations, evidence_locations = deterministic_obligations(
                    document_id,
                    parsed.segments,
                )
                if parsed.segments:
                    warnings.append(
                        "AI_PROVIDER=none; deterministic clause proposals only. No facts were inferred."
                    )
            else:
                try:
                    payload = self.ai_provider.extract_document(
                        filename=document.filename,
                        document_type=document.document_type,
                        segments=parsed.segments,
                    )
                except AIProviderError as exc:
                    # Fast deterministic fallback: never leave the user buffering
                    # on a slow/unavailable AI provider.
                    facts = []
                    obligations, evidence_locations = deterministic_obligations(
                        document_id,
                        parsed.segments,
                    )
                    warnings.append(
                        f"AI extraction unavailable ({exc}); deterministic clause "
                        "proposals only. No facts were inferred."
                    )
                else:
                    (
                        facts,
                        obligations,
                        verification_warnings,
                        evidence_locations,
                    ) = verify_payload(
                        document_id,
                        parsed.segments,
                        payload,
                    )
                    warnings.extend(verification_warnings)

            previous_version = self.repository.get_version(document_id)
            amendment = None
            if (
                previous_version is not None
                and previous_version.predecessor_document_id is not None
                and facts
            ):
                predecessor_id = previous_version.predecessor_document_id
                prior_facts = [
                    item
                    for item in self.repository.list_extracted_facts(shipment_id)
                    if item.source.document_id == str(predecessor_id)
                ]
                prior_obligations = [
                    item
                    for item in self.repository.list_obligations(shipment_id)
                    if item.source.document_id == str(predecessor_id)
                ]
                if prior_facts:
                    amendment, conflicts = build_amendment_candidate(
                        shipment_id=shipment_id,
                        previous_document_id=predecessor_id,
                        current_document_id=document_id,
                        received_at=previous_version.received_at,
                        previous_facts=prior_facts,
                        current_facts=facts,
                        previous_obligations=prior_obligations,
                        relationship_explicit=(
                            previous_version.relationship_status == "explicit"
                        ),
                    )
                    warnings.extend(conflicts)

            result_status = (
                "needs_review"
                if facts or obligations or warnings or amendment is not None
                else "extracted"
            )
            result = ExtractionResponse(
                document_id=document_id,
                status=result_status,
                facts=facts,
                candidate_obligations=obligations,
                evidence_locations=evidence_locations,
                warnings=warnings,
                attempt_count=started["attempt_count"],
                amendment=amendment,
            )
            self.repository.complete_processing(
                shipment_id,
                document_id,
                result,
                [segment.model_dump(mode="json") for segment in parsed.segments],
                parsed.full_text,
                amendment,
            )
            return result
        except Exception as exc:
            detail = f"{exc.__class__.__name__}: {exc}"
            try:
                self.repository.fail_processing(shipment_id, document_id, detail[:2000])
            except Exception:
                logger.exception("Could not persist failed Vachan processing status")
            logger.exception(
                "Vachan extraction failed for shipment %s document %s",
                shipment_id,
                document_id,
            )
            raise

    def processing_status(
        self,
        shipment_id: UUID,
        document_id: UUID,
    ) -> ProcessingStatusResponse:
        self._document_or_raise(shipment_id, document_id)
        record = self.repository.get_processing_record(document_id)
        if record is None:
            raise DocumentNotFoundError(f"Document processing record for {document_id} was not found")
        return ProcessingStatusResponse(
            document_id=document_id,
            status=record["processing_status"],
            attempt_count=record["attempt_count"],
            error=record.get("error_detail"),
        )

    def list_documents(self, shipment_id: UUID) -> list[DocumentStatusItem]:
        self._shipment_or_raise(shipment_id)
        self._adopt_legacy_documents(shipment_id)
        items = []
        for document in self.repository.list_documents(shipment_id):
            record = self.repository.get_processing_record(document.id)
            items.append(
                DocumentStatusItem(
                    document=document,
                    status=record["processing_status"] if record else document.processing_status,
                    attempt_count=record["attempt_count"] if record else 0,
                    error=(
                        record.get("error_detail")
                        if record
                        else "Original bytes are unavailable; this legacy document cannot be processed."
                    ),
                )
            )
        return items

    def adopt_existing_document(self, shipment_id: UUID, document_id: UUID) -> None:
        document = self._document_or_raise(shipment_id, document_id)
        if self.repository.get_processing_record(document_id) is not None:
            return
        self._adopt_legacy_document(shipment_id, document)
        if self.repository.get_processing_record(document_id) is None:
            raise DocumentStorageError(
                f"Original bytes for legacy document {document_id} are unavailable"
            )

    def list_facts(self, shipment_id: UUID) -> list[ExtractedFact]:
        self._shipment_or_raise(shipment_id)
        return self.repository.list_extracted_facts(shipment_id)

    def list_obligations(self, shipment_id: UUID) -> list[Obligation]:
        self._shipment_or_raise(shipment_id)
        return self.repository.list_obligations(shipment_id)

    def decide_obligation(
        self,
        shipment_id: UUID,
        obligation_id: UUID,
        request: ObligationDecisionRequest,
    ) -> Obligation:
        self._shipment_or_raise(shipment_id)
        obligation = next(
            (item for item in self.repository.list_obligations(shipment_id) if item.id == obligation_id),
            None,
        )
        if obligation is None:
            raise ObligationNotFoundError(f"Obligation {obligation_id} was not found")
        if obligation.confirmation_status != "proposed":
            raise ReviewConflictError("Only a proposed obligation can be confirmed or rejected")
        updated = self.repository.update_obligation(
            shipment_id,
            obligation_id,
            request.decision,
            request.reviewer_note,
        )
        if updated is None:
            raise ObligationNotFoundError(f"Obligation {obligation_id} was not found")
        return updated

    def amendment_history(self, shipment_id: UUID) -> AmendmentHistoryResponse:
        self._shipment_or_raise(shipment_id)
        self._adopt_legacy_documents(shipment_id)
        return AmendmentHistoryResponse(
            versions=self.repository.list_versions(shipment_id),
            amendments=self.repository.list_amendments(shipment_id),
            decisions=self.repository.list_decisions(shipment_id),
        )

    def _adopt_legacy_documents(self, shipment_id: UUID) -> None:
        for document in self.repository.list_documents(shipment_id):
            if self.repository.get_processing_record(document.id) is None:
                self._adopt_legacy_document(shipment_id, document)

    def _adopt_legacy_document(self, shipment_id: UUID, document: Document) -> None:
        if self.repository.get_processing_record(document.id) is not None:
            return
        content = self.repository.get_document_content(document.id)
        if content is None:
            logger.warning(
                "Cannot adopt legacy document %s for shipment %s: original bytes are unavailable",
                document.id,
                shipment_id,
            )
            return

        facts = [
            item
            for item in self.repository.list_extracted_facts(shipment_id)
            if item.source.document_id == str(document.id)
        ]
        obligations = [
            item
            for item in self.repository.list_obligations(shipment_id)
            if item.source.document_id == str(document.id)
        ]
        cached_result = None
        if document.processing_status in {"extracted", "needs_review", "unsupported_format"}:
            cached_result = ExtractionResponse(
                document_id=document.id,
                status=(
                    document.processing_status
                    if document.processing_status in {"extracted", "unsupported_format"}
                    else "needs_review"
                ),
                facts=facts,
                candidate_obligations=obligations,
                warnings=(
                    ["Existing proposals were retained; re-extraction is disabled to avoid duplicates."]
                    if facts or obligations
                    else []
                ),
            )
        self.repository.adopt_existing_document(
            shipment_id,
            document,
            hashlib.sha256(content).hexdigest(),
            cached_result,
        )

    def resolve_amendment(
        self,
        shipment_id: UUID,
        amendment_id: UUID,
        request: AmendmentDecisionRequest,
    ) -> AmendmentResolutionResponse:
        self._shipment_or_raise(shipment_id)
        amendment = self.repository.get_amendment(shipment_id, amendment_id)
        if amendment is None:
            raise AmendmentNotFoundError(f"Amendment {amendment_id} was not found")
        if amendment.resolution_status in {"confirmed", "rejected"}:
            raise ReviewConflictError("Amendment has already received a final human decision")

        affected_ids: list[UUID] = []
        if request.decision == "confirm_supersession":
            if amendment.candidate_supersession is None:
                raise ReviewConflictError(
                    "Amendment has no unique supersession candidate; resolve the ambiguity first"
                )
            prior_obligation = next(
                (
                    item
                    for item in self.repository.list_obligations(shipment_id)
                    if item.id == amendment.candidate_supersession
                ),
                None,
            )
            if prior_obligation is None:
                raise ReviewConflictError("Supersession candidate no longer exists")
            updated = amendment.model_copy(
                update={
                    "resolution_status": "confirmed",
                    "confirmed_supersession": amendment.candidate_supersession,
                }
            )
            affected_ids.append(prior_obligation.id)
        elif request.decision == "reject_supersession":
            updated = amendment.model_copy(
                update={
                    "resolution_status": "rejected",
                    "confirmed_supersession": None,
                }
            )
        else:
            updated = amendment.model_copy(
                update={
                    "resolution_status": "needs_review",
                    "confirmed_supersession": None,
                }
            )

        decision_record = AmendmentDecisionRecord(
            id=uuid4(),
            shipment_id=shipment_id,
            amendment_id=amendment_id,
            decision=request.decision,
            reviewer_note=request.reviewer_note,
            actor="unattributed_reviewer",
            decided_at=datetime.now(timezone.utc),
        )
        with self.repository.transaction():
            saved = self.repository.update_amendment(shipment_id, updated)
            if request.decision == "confirm_supersession" and affected_ids:
                changed = self.repository.set_obligation_status(
                    shipment_id,
                    affected_ids[0],
                    "superseded",
                )
                if changed is None:
                    raise ReviewConflictError("Supersession candidate could not be updated")
            self.repository.record_decision(decision_record)
        return AmendmentResolutionResponse(
            amendment=saved,
            affected_obligation_ids=affected_ids,
            reevaluation_required=request.decision == "confirm_supersession",
        )

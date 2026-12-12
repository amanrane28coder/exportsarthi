from collections.abc import Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

from app.modules.vachan_amendments.document_parser import (
    DocumentValidationError,
    UnsupportedDocumentFormat,
)
from app.modules.vachan_amendments.extraction import (
    AIProviderResponseError,
    AIProviderTransientError,
)
from app.modules.vachan_amendments.repository import ProcessingAlreadyActive
from app.modules.vachan_amendments.schemas import (
    AmendmentDecisionRequest,
    AmendmentHistoryResponse,
    AmendmentResolutionResponse,
    DocumentStatusItem,
    DocumentType,
    ExtractionResponse,
    ObligationDecisionRequest,
    ProcessingStatusResponse,
    UploadResponse,
    VersionMetadataInput,
)
from app.modules.vachan_amendments.service import (
    AmendmentNotFoundError,
    DocumentNotFoundError,
    ObligationNotFoundError,
    ReviewConflictError,
    ShipmentNotFoundError,
    VachanService,
)
from app.storage import DocumentStorageError


def create_vachan_router(
    service_dependency: Callable[[], VachanService],
) -> APIRouter:
    """Create an isolated router; the integration owner supplies the service dependency."""
    router = APIRouter(tags=["Vachan & Amendment Intelligence"])

    @router.post(
        "/shipments/{shipment_id}/vachan/documents",
        response_model=UploadResponse,
        status_code=201,
        summary="Upload an original document for Vachan processing",
    )
    def upload_document(
        shipment_id: UUID,
        response: Response,
        file: Annotated[UploadFile, File(...)],
        document_type: Annotated[DocumentType, Form(...)],
        sender: Annotated[str | None, Form()] = None,
        received_at: Annotated[datetime | None, Form()] = None,
        predecessor_document_id: Annotated[UUID | None, Form()] = None,
        attachment_of_document_id: Annotated[UUID | None, Form()] = None,
        service: VachanService = Depends(service_dependency),
    ) -> UploadResponse:
        content = file.file.read(service.max_upload_bytes + 1)
        try:
            result = service.upload_document(
                shipment_id,
                filename=file.filename or "",
                mime_type=file.content_type,
                content=content,
                document_type=document_type,
                version=VersionMetadataInput(
                    sender=sender,
                    received_at=received_at,
                    predecessor_document_id=predecessor_document_id,
                    attachment_of_document_id=attachment_of_document_id,
                ),
            )
        except ShipmentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except UnsupportedDocumentFormat as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        except DocumentStorageError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except DocumentValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if result.duplicate:
            response.status_code = 200
        return result

    @router.get(
        "/shipments/{shipment_id}/vachan/documents",
        response_model=list[DocumentStatusItem],
        summary="List Vachan documents and their processing states",
    )
    def list_documents(
        shipment_id: UUID,
        service: VachanService = Depends(service_dependency),
    ) -> list[DocumentStatusItem]:
        try:
            return service.list_documents(shipment_id)
        except ShipmentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post(
        "/shipments/{shipment_id}/vachan/documents/{document_id}/extract",
        response_model=ExtractionResponse,
        summary="Extract and source-verify facts and obligation proposals",
    )
    def extract_document(
        shipment_id: UUID,
        document_id: UUID,
        service: VachanService = Depends(service_dependency),
    ) -> ExtractionResponse:
        try:
            return service.extract_document(shipment_id, document_id)
        except (ShipmentNotFoundError, DocumentNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ProcessingAlreadyActive as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except AIProviderTransientError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AIProviderResponseError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except DocumentStorageError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except DocumentValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @router.get(
        "/shipments/{shipment_id}/vachan/documents/{document_id}/processing",
        response_model=ProcessingStatusResponse,
        summary="Get document processing status and retry information",
    )
    def processing_status(
        shipment_id: UUID,
        document_id: UUID,
        service: VachanService = Depends(service_dependency),
    ) -> ProcessingStatusResponse:
        try:
            return service.processing_status(shipment_id, document_id)
        except (ShipmentNotFoundError, DocumentNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get(
        "/shipments/{shipment_id}/vachan/facts",
        summary="List source-grounded extraction proposals",
    )
    def list_facts(
        shipment_id: UUID,
        service: VachanService = Depends(service_dependency),
    ) -> dict:
        try:
            return {"items": service.list_facts(shipment_id)}
        except ShipmentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get(
        "/shipments/{shipment_id}/vachan/obligations",
        summary="List buyer obligation proposals",
    )
    def list_obligations(
        shipment_id: UUID,
        service: VachanService = Depends(service_dependency),
    ) -> dict:
        try:
            return {"items": service.list_obligations(shipment_id)}
        except ShipmentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.patch(
        "/shipments/{shipment_id}/vachan/obligations/{obligation_id}/decision",
        summary="Human-confirm or reject a proposed obligation",
    )
    def decide_obligation(
        shipment_id: UUID,
        obligation_id: UUID,
        request: ObligationDecisionRequest,
        service: VachanService = Depends(service_dependency),
    ):
        try:
            return service.decide_obligation(shipment_id, obligation_id, request)
        except (ShipmentNotFoundError, ObligationNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ReviewConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @router.get(
        "/shipments/{shipment_id}/vachan/amendments/history",
        response_model=AmendmentHistoryResponse,
        summary="Get document versions and amendment decisions",
    )
    def amendment_history(
        shipment_id: UUID,
        service: VachanService = Depends(service_dependency),
    ) -> AmendmentHistoryResponse:
        try:
            return service.amendment_history(shipment_id)
        except ShipmentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post(
        "/shipments/{shipment_id}/vachan/amendments/{amendment_id}/resolve",
        response_model=AmendmentResolutionResponse,
        summary="Human-resolve an amendment supersession candidate",
    )
    def resolve_amendment(
        shipment_id: UUID,
        amendment_id: UUID,
        request: AmendmentDecisionRequest,
        service: VachanService = Depends(service_dependency),
    ) -> AmendmentResolutionResponse:
        try:
            return service.resolve_amendment(shipment_id, amendment_id, request)
        except (ShipmentNotFoundError, AmendmentNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ReviewConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return router

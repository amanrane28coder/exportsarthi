from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID, uuid4

from app.models import Document, Evaluation, Obligation, Shipment


class Repository(Protocol):
    def list_shipments(self, search: str | None = None, limit: int = 20) -> list[Shipment]: ...
    def create_shipment(self, shipment: Shipment) -> Shipment: ...
    def get_shipment(self, shipment_id: UUID) -> Shipment | None: ...
    def update_shipment(self, shipment_id: UUID, patch: dict) -> Shipment | None: ...
    def add_document(self, shipment_id: UUID, document: Document) -> Document: ...
    def list_documents(self, shipment_id: UUID) -> list[Document]: ...
    def add_obligation(self, shipment_id: UUID, obligation: Obligation) -> Obligation: ...
    def list_obligations(self, shipment_id: UUID) -> list[Obligation]: ...
    def update_obligation(self, shipment_id: UUID, obligation_id: UUID, decision: str, reviewer_note: str | None) -> Obligation | None: ...
    def add_evaluation(self, shipment_id: UUID, evaluation: Evaluation) -> Evaluation: ...
    def latest_evaluation(self, shipment_id: UUID) -> Evaluation | None: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self.shipments: dict[UUID, Shipment] = {}
        self.documents: dict[UUID, list[Document]] = {}
        self.document_contents: dict[UUID, bytes] = {}
        self.obligations: dict[UUID, list[Obligation]] = {}
        self.evaluations: dict[UUID, list[Evaluation]] = {}

    def list_shipments(self, search: str | None = None, limit: int = 20) -> list[Shipment]:
        values = list(self.shipments.values())
        if search:
            needle = search.lower()
            values = [
                item for item in values
                if needle in (item.shipment_reference or "").lower()
                or needle in item.buyer_name.lower()
                or needle in item.product_description.lower()
            ]
        return values[:limit]

    def create_shipment(self, shipment: Shipment) -> Shipment:
        self.shipments[shipment.id] = shipment
        self.documents[shipment.id] = []
        self.obligations[shipment.id] = []
        self.evaluations[shipment.id] = []
        return shipment

    def get_shipment(self, shipment_id: UUID) -> Shipment | None:
        return self.shipments.get(shipment_id)

    def update_shipment(self, shipment_id: UUID, patch: dict) -> Shipment | None:
        shipment = self.shipments.get(shipment_id)
        if not shipment:
            return None
        updated = shipment.model_copy(update={**patch, "updated_at": datetime.now(timezone.utc)})
        self.shipments[shipment_id] = updated
        return updated

    def add_document(self, shipment_id: UUID, document: Document) -> Document:
        self.documents.setdefault(shipment_id, []).append(document)
        return document

    def list_documents(self, shipment_id: UUID) -> list[Document]:
        return list(self.documents.get(shipment_id, []))

    def store_document_content(self, document_id: UUID, content: bytes) -> None:
        self.document_contents[document_id] = content

    def get_document_content(self, document_id: UUID) -> bytes | None:
        return self.document_contents.get(document_id)

    def add_obligation(self, shipment_id: UUID, obligation: Obligation) -> Obligation:
        self.obligations.setdefault(shipment_id, []).append(obligation)
        return obligation

    def list_obligations(self, shipment_id: UUID) -> list[Obligation]:
        return list(self.obligations.get(shipment_id, []))

    def update_obligation(self, shipment_id: UUID, obligation_id: UUID, decision: str, reviewer_note: str | None) -> Obligation | None:
        for index, obligation in enumerate(self.obligations.get(shipment_id, [])):
            if obligation.id == obligation_id:
                confirmation_status = "confirmed" if decision == "confirm" else "rejected"
                updated = obligation.model_copy(update={"confirmation_status": confirmation_status})
                self.obligations[shipment_id][index] = updated
                return updated
        return None

    def add_evaluation(self, shipment_id: UUID, evaluation: Evaluation) -> Evaluation:
        self.evaluations.setdefault(shipment_id, []).append(evaluation)
        return evaluation

    def latest_evaluation(self, shipment_id: UUID) -> Evaluation | None:
        values = self.evaluations.get(shipment_id, [])
        return values[-1] if values else None

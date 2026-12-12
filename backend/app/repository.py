from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID, uuid4

from app.models import Amendment, Document, Evaluation, FinancialExposure, FulfilmentReview, Obligation, Shipment, SourceReference, StatutoryRule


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
    def review_obligation_fulfilment(self, shipment_id: UUID, obligation_id: UUID, status: str, evidence: SourceReference, reviewed_at: datetime, reviewer_note: str | None) -> Obligation | None: ...
    def add_evaluation(self, shipment_id: UUID, evaluation: Evaluation) -> Evaluation: ...
    def latest_evaluation(self, shipment_id: UUID) -> Evaluation | None: ...
    def add_amendment(self, shipment_id: UUID, amendment: Amendment) -> Amendment: ...
    def list_amendments(self, shipment_id: UUID) -> list[Amendment]: ...
    def get_amendment(self, shipment_id: UUID, amendment_id: UUID) -> Amendment | None: ...
    def update_amendment(self, shipment_id: UUID, amendment: Amendment) -> Amendment: ...
    def set_obligation_status(self, shipment_id: UUID, obligation_id: UUID, status: str) -> Obligation | None: ...
    def set_feasibility(self, shipment_id: UUID, result: dict) -> dict: ...
    def get_feasibility(self, shipment_id: UUID) -> dict | None: ...
    def add_statutory_rule(self, rule: StatutoryRule) -> StatutoryRule: ...
    def list_statutory_rules(self) -> list[StatutoryRule]: ...
    def add_exposure(self, shipment_id: UUID, exposure: FinancialExposure) -> FinancialExposure: ...
    def list_exposures(self, shipment_id: UUID) -> list[FinancialExposure]: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self.shipments: dict[UUID, Shipment] = {}
        self.documents: dict[UUID, list[Document]] = {}
        self.document_contents: dict[UUID, bytes] = {}
        self.obligations: dict[UUID, list[Obligation]] = {}
        self.evaluations: dict[UUID, list[Evaluation]] = {}
        self.amendments: dict[UUID, list[Amendment]] = {}
        self.feasibility: dict[UUID, dict] = {}
        self.statutory_rules: dict[str, StatutoryRule] = {}
        self.exposures: dict[UUID, list[FinancialExposure]] = {}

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
        self.amendments[shipment.id] = []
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

    def review_obligation_fulfilment(
        self,
        shipment_id: UUID,
        obligation_id: UUID,
        status: str,
        evidence: SourceReference,
        reviewed_at: datetime,
        reviewer_note: str | None,
    ) -> Obligation | None:
        for index, obligation in enumerate(self.obligations.get(shipment_id, [])):
            if obligation.id == obligation_id:
                review = FulfilmentReview(
                    status=status,
                    evidence=evidence,
                    reviewed_at=reviewed_at,
                    reviewer_note=reviewer_note,
                )
                updated = obligation.model_copy(update={
                    "fulfilment_status": status,
                    "fulfilment_evidence": evidence,
                    "fulfilment_reviewed_at": reviewed_at,
                    "fulfilment_reviewer_note": reviewer_note,
                    "fulfilment_reviews": [*obligation.fulfilment_reviews, review],
                })
                self.obligations[shipment_id][index] = updated
                return updated
        return None

    def add_evaluation(self, shipment_id: UUID, evaluation: Evaluation) -> Evaluation:
        self.evaluations.setdefault(shipment_id, []).append(evaluation)
        return evaluation

    def latest_evaluation(self, shipment_id: UUID) -> Evaluation | None:
        values = self.evaluations.get(shipment_id, [])
        return values[-1] if values else None

    def add_amendment(self, shipment_id: UUID, amendment: Amendment) -> Amendment:
        self.amendments.setdefault(shipment_id, []).append(amendment)
        return amendment

    def list_amendments(self, shipment_id: UUID) -> list[Amendment]:
        return list(self.amendments.get(shipment_id, []))

    def get_amendment(self, shipment_id: UUID, amendment_id: UUID) -> Amendment | None:
        return next(
            (item for item in self.amendments.get(shipment_id, []) if item.id == amendment_id),
            None,
        )

    def update_amendment(self, shipment_id: UUID, amendment: Amendment) -> Amendment:
        values = self.amendments.get(shipment_id, [])
        for index, current in enumerate(values):
            if current.id == amendment.id:
                values[index] = amendment
                break
        return amendment

    def set_obligation_status(self, shipment_id: UUID, obligation_id: UUID, status: str) -> Obligation | None:
        for index, obligation in enumerate(self.obligations.get(shipment_id, [])):
            if obligation.id == obligation_id:
                updated = obligation.model_copy(update={"confirmation_status": status})
                self.obligations[shipment_id][index] = updated
                return updated
        return None

    def set_feasibility(self, shipment_id: UUID, result: dict) -> dict:
        self.feasibility[shipment_id] = result
        return result

    def get_feasibility(self, shipment_id: UUID) -> dict | None:
        return self.feasibility.get(shipment_id)

    def add_statutory_rule(self, rule: StatutoryRule) -> StatutoryRule:
        self.statutory_rules[rule.id] = rule
        return rule

    def list_statutory_rules(self) -> list[StatutoryRule]:
        return list(self.statutory_rules.values())

    def add_exposure(self, shipment_id: UUID, exposure: FinancialExposure) -> FinancialExposure:
        self.exposures.setdefault(shipment_id, []).append(exposure)
        return exposure

    def list_exposures(self, shipment_id: UUID) -> list[FinancialExposure]:
        return list(self.exposures.get(shipment_id, []))

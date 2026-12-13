import copy
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, Protocol
from uuid import UUID, uuid4

from app.models import (
    Amendment,
    AuditEvent,
    Document,
    Evaluation,
    ExtractedFact,
    FinancialExposure,
    FulfilmentReview,
    IncentiveSchedule,
    Obligation,
    RegulatorySource,
    Shipment,
    SourceReference,
    StatutoryRule,
)
from app.modules.regulatory_finance.catalog import (
    initial_incentive_schedules,
    initial_tithi_rules,
    regulatory_sources,
)


class Repository(Protocol):
    def transaction(self) -> Iterator[None]: ...
    def list_shipments(self, search: str | None = None, limit: int = 20) -> list[Shipment]: ...
    def create_shipment(self, shipment: Shipment) -> Shipment: ...
    def get_shipment(self, shipment_id: UUID) -> Shipment | None: ...
    def update_shipment(self, shipment_id: UUID, patch: dict) -> Shipment | None: ...
    def delete_shipment(self, shipment_id: UUID) -> bool: ...
    def add_document(self, shipment_id: UUID, document: Document) -> Document: ...
    def add_document_with_content(self, shipment_id: UUID, document: Document, content: bytes) -> Document: ...
    def list_documents(self, shipment_id: UUID) -> list[Document]: ...
    def update_document_processing_status(
        self,
        shipment_id: UUID,
        document_id: UUID,
        status: str,
    ) -> Document | None: ...
    def store_document_content(self, document_id: UUID, content: bytes) -> None: ...
    def get_document_content(self, document_id: UUID) -> bytes | None: ...
    def add_extracted_fact(self, shipment_id: UUID, fact: ExtractedFact) -> ExtractedFact: ...
    def list_extracted_facts(self, shipment_id: UUID) -> list[ExtractedFact]: ...
    def add_obligation(self, shipment_id: UUID, obligation: Obligation) -> Obligation: ...
    def list_obligations(self, shipment_id: UUID) -> list[Obligation]: ...
    def update_obligation(self, shipment_id: UUID, obligation_id: UUID, decision: str, reviewer_note: str | None) -> Obligation | None: ...
    def review_obligation_fulfilment(self, shipment_id: UUID, obligation_id: UUID, status: str, evidence: SourceReference, reviewed_at: datetime, reviewer_note: str | None) -> Obligation | None: ...
    def add_evaluation(self, shipment_id: UUID, evaluation: Evaluation) -> Evaluation: ...
    def latest_evaluation(self, shipment_id: UUID) -> Evaluation | None: ...
    def add_amendment(self, shipment_id: UUID, amendment: Amendment) -> Amendment: ...
    def list_amendments(self, shipment_id: UUID) -> list[Amendment]: ...
    def get_amendment(self, shipment_id: UUID, amendment_id: UUID) -> Amendment | None: ...
    def update_amendment(
        self,
        shipment_id: UUID,
        amendment: Amendment,
        reviewer_note: str | None = None,
    ) -> Amendment: ...
    def set_obligation_status(self, shipment_id: UUID, obligation_id: UUID, status: str) -> Obligation | None: ...
    def set_feasibility(self, shipment_id: UUID, result: dict) -> dict: ...
    def get_feasibility(self, shipment_id: UUID) -> dict | None: ...
    def add_statutory_rule(self, rule: StatutoryRule) -> StatutoryRule: ...
    def list_statutory_rules(self) -> list[StatutoryRule]: ...
    def get_statutory_rule(self, rule_id: str) -> StatutoryRule | None: ...
    def list_regulatory_sources(self) -> list[RegulatorySource]: ...
    def add_incentive_schedule(self, schedule: IncentiveSchedule) -> IncentiveSchedule: ...
    def update_incentive_schedule(self, schedule: IncentiveSchedule) -> IncentiveSchedule: ...
    def list_incentive_schedules(self) -> list[IncentiveSchedule]: ...
    def add_exposure(self, shipment_id: UUID, exposure: FinancialExposure) -> FinancialExposure: ...
    def list_exposures(self, shipment_id: UUID) -> list[FinancialExposure]: ...
    def record_audit_event(self, shipment_id: UUID | None, event_type: str, previous_value: Any = None, new_value: Any = None, actor: str = "service") -> AuditEvent: ...
    def list_audit_events(self, shipment_id: UUID) -> list[AuditEvent]: ...
    def check_connection(self) -> bool: ...
    def check_storage(self) -> bool: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self.shipments: dict[UUID, Shipment] = {}
        self.documents: dict[UUID, list[Document]] = {}
        self.document_contents: dict[UUID, bytes] = {}
        self.obligations: dict[UUID, list[Obligation]] = {}
        self.evaluations: dict[UUID, list[Evaluation]] = {}
        self.amendments: dict[UUID, list[Amendment]] = {}
        self.feasibility: dict[UUID, dict] = {}
        self.statutory_rules: dict[str, StatutoryRule] = {
            rule.id: rule for rule in initial_tithi_rules()
        }
        self.regulatory_sources: dict[str, RegulatorySource] = {
            source.id: source for source in regulatory_sources()
        }
        self.incentive_schedules: dict[str, IncentiveSchedule] = {
            schedule.id: schedule for schedule in initial_incentive_schedules()
        }
        self.exposures: dict[UUID, list[FinancialExposure]] = {}
        self.extracted_facts: dict[UUID, list[ExtractedFact]] = {}
        self.audit_events: dict[UUID | None, list[AuditEvent]] = {}

    @contextmanager
    def transaction(self) -> Iterator[None]:
        snapshot = copy.deepcopy(self.__dict__)
        try:
            yield
        except BaseException:
            self.__dict__.clear()
            self.__dict__.update(snapshot)
            raise

    def check_connection(self) -> bool:
        return False

    def check_storage(self) -> bool:
        return False

    def record_audit_event(
        self,
        shipment_id: UUID | None,
        event_type: str,
        previous_value: Any = None,
        new_value: Any = None,
        actor: str = "service",
    ) -> AuditEvent:
        event = AuditEvent(
            shipment_id=shipment_id,
            event_type=event_type,
            previous_value=previous_value,
            new_value=new_value,
            actor=actor,
            timestamp=datetime.now(timezone.utc),
        )
        self.audit_events.setdefault(shipment_id, []).append(event)
        return event

    def list_audit_events(self, shipment_id: UUID) -> list[AuditEvent]:
        return list(self.audit_events.get(shipment_id, []))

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
        self.record_audit_event(shipment.id, "shipment_created", new_value=shipment.model_dump(mode="json"))
        return shipment

    def get_shipment(self, shipment_id: UUID) -> Shipment | None:
        return self.shipments.get(shipment_id)

    def update_shipment(self, shipment_id: UUID, patch: dict) -> Shipment | None:
        shipment = self.shipments.get(shipment_id)
        if not shipment:
            return None
        updated = shipment.model_copy(update={**patch, "updated_at": datetime.now(timezone.utc)})
        self.shipments[shipment_id] = updated
        self.record_audit_event(
            shipment_id,
            "shipment_updated",
            previous_value=shipment.model_dump(mode="json"),
            new_value=updated.model_dump(mode="json"),
        )
        return updated


    def delete_shipment(self, shipment_id: UUID) -> bool:
        if shipment_id not in self.shipments:
            return False
        del self.shipments[shipment_id]
        for store in (
            self.documents,
            self.obligations,
            self.evaluations,
            self.amendments,
        ):
            store.pop(shipment_id, None)
        for store_name in (
            "extracted_facts",
            "exposures",
            "feasibility",
            "audit_events",
        ):
            store = getattr(self, store_name, None)
            if isinstance(store, dict):
                store.pop(shipment_id, None)
        return True

    def add_document(self, shipment_id: UUID, document: Document) -> Document:
        self.documents.setdefault(shipment_id, []).append(document)
        self.record_audit_event(shipment_id, "document_added", new_value=document.model_dump(mode="json"))
        return document

    def add_document_with_content(self, shipment_id: UUID, document: Document, content: bytes) -> Document:
        with self.transaction():
            self.add_document(shipment_id, document)
            self.store_document_content(document.id, content)
        return document

    def list_documents(self, shipment_id: UUID) -> list[Document]:
        return list(self.documents.get(shipment_id, []))

    def update_document_processing_status(
        self,
        shipment_id: UUID,
        document_id: UUID,
        status: str,
    ) -> Document | None:
        documents = self.documents.get(shipment_id, [])
        for index, document in enumerate(documents):
            if document.id == document_id:
                updated = document.model_copy(update={"processing_status": status})
                documents[index] = updated
                self.record_audit_event(
                    shipment_id,
                    "document_processing_status_changed",
                    previous_value={
                        "document_id": str(document_id),
                        "processing_status": document.processing_status,
                    },
                    new_value={
                        "document_id": str(document_id),
                        "processing_status": status,
                    },
                )
                return updated
        return None

    def store_document_content(self, document_id: UUID, content: bytes) -> None:
        self.document_contents[document_id] = content

    def get_document_content(self, document_id: UUID) -> bytes | None:
        return self.document_contents.get(document_id)

    def add_extracted_fact(self, shipment_id: UUID, fact: ExtractedFact) -> ExtractedFact:
        self.extracted_facts.setdefault(shipment_id, []).append(fact)
        self.record_audit_event(shipment_id, "fact_proposed", new_value=fact.model_dump(mode="json"))
        return fact

    def list_extracted_facts(self, shipment_id: UUID) -> list[ExtractedFact]:
        return list(self.extracted_facts.get(shipment_id, []))

    def add_obligation(self, shipment_id: UUID, obligation: Obligation) -> Obligation:
        self.obligations.setdefault(shipment_id, []).append(obligation)
        self.record_audit_event(shipment_id, "obligation_proposed", new_value=obligation.model_dump(mode="json"))
        return obligation

    def list_obligations(self, shipment_id: UUID) -> list[Obligation]:
        return list(self.obligations.get(shipment_id, []))

    def update_obligation(self, shipment_id: UUID, obligation_id: UUID, decision: str, reviewer_note: str | None) -> Obligation | None:
        for index, obligation in enumerate(self.obligations.get(shipment_id, [])):
            if obligation.id == obligation_id:
                confirmation_status = "confirmed" if decision == "confirm" else "rejected"
                updated = obligation.model_copy(update={"confirmation_status": confirmation_status})
                self.obligations[shipment_id][index] = updated
                self.record_audit_event(
                    shipment_id,
                    f"obligation_{decision}ed",
                    previous_value=obligation.model_dump(mode="json"),
                    new_value={
                        **updated.model_dump(mode="json"),
                        "reviewer_note": reviewer_note,
                    },
                )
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
                self.record_audit_event(
                    shipment_id,
                    "obligation_fulfilment_reviewed",
                    previous_value=obligation.model_dump(mode="json"),
                    new_value=updated.model_dump(mode="json"),
                )
                return updated
        return None

    def add_evaluation(self, shipment_id: UUID, evaluation: Evaluation) -> Evaluation:
        self.evaluations.setdefault(shipment_id, []).append(evaluation)
        self.record_audit_event(shipment_id, "shipment_evaluated", new_value=evaluation.model_dump(mode="json"))
        return evaluation

    def latest_evaluation(self, shipment_id: UUID) -> Evaluation | None:
        values = self.evaluations.get(shipment_id, [])
        return values[-1] if values else None

    def add_amendment(self, shipment_id: UUID, amendment: Amendment) -> Amendment:
        self.amendments.setdefault(shipment_id, []).append(amendment)
        self.record_audit_event(shipment_id, "amendment_proposed", new_value=amendment.model_dump(mode="json"))
        return amendment

    def list_amendments(self, shipment_id: UUID) -> list[Amendment]:
        return list(self.amendments.get(shipment_id, []))

    def get_amendment(self, shipment_id: UUID, amendment_id: UUID) -> Amendment | None:
        return next(
            (item for item in self.amendments.get(shipment_id, []) if item.id == amendment_id),
            None,
        )

    def update_amendment(
        self,
        shipment_id: UUID,
        amendment: Amendment,
        reviewer_note: str | None = None,
    ) -> Amendment:
        values = self.amendments.get(shipment_id, [])
        for index, current in enumerate(values):
            if current.id == amendment.id:
                previous = current
                values[index] = amendment
                self.record_audit_event(
                    shipment_id,
                    "amendment_resolved",
                    previous_value=previous.model_dump(mode="json"),
                    new_value={
                        **amendment.model_dump(mode="json"),
                        "reviewer_note": reviewer_note,
                    },
                )
                break
        return amendment

    def set_obligation_status(self, shipment_id: UUID, obligation_id: UUID, status: str) -> Obligation | None:
        for index, obligation in enumerate(self.obligations.get(shipment_id, [])):
            if obligation.id == obligation_id:
                updated = obligation.model_copy(update={"confirmation_status": status})
                self.obligations[shipment_id][index] = updated
                self.record_audit_event(
                    shipment_id,
                    "obligation_superseded" if status == "superseded" else "obligation_status_changed",
                    previous_value=obligation.model_dump(mode="json"),
                    new_value=updated.model_dump(mode="json"),
                )
                return updated
        return None

    def set_feasibility(self, shipment_id: UUID, result: dict) -> dict:
        previous = self.feasibility.get(shipment_id)
        self.feasibility[shipment_id] = result
        self.record_audit_event(
            shipment_id,
            "feasibility_updated",
            previous_value=previous,
            new_value=result,
        )
        return result

    def get_feasibility(self, shipment_id: UUID) -> dict | None:
        return self.feasibility.get(shipment_id)

    def add_statutory_rule(self, rule: StatutoryRule) -> StatutoryRule:
        previous = self.statutory_rules.get(rule.id)
        self.statutory_rules[rule.id] = rule
        self.record_audit_event(
            None,
            "statutory_rule_updated",
            previous_value=previous.model_dump(mode="json") if previous else None,
            new_value=rule.model_dump(mode="json"),
        )
        return rule

    def list_statutory_rules(self) -> list[StatutoryRule]:
        return list(self.statutory_rules.values())

    def get_statutory_rule(self, rule_id: str) -> StatutoryRule | None:
        return self.statutory_rules.get(rule_id)

    def list_regulatory_sources(self) -> list[RegulatorySource]:
        return list(self.regulatory_sources.values())

    def add_incentive_schedule(self, schedule: IncentiveSchedule) -> IncentiveSchedule:
        if schedule.id in self.incentive_schedules:
            raise ValueError(f"Incentive schedule {schedule.id} already exists")
        self.incentive_schedules[schedule.id] = schedule
        self.record_audit_event(
            None,
            "incentive_schedule_imported",
            new_value=schedule.model_dump(mode="json"),
        )
        return schedule

    def list_incentive_schedules(self) -> list[IncentiveSchedule]:
        return list(self.incentive_schedules.values())

    def update_incentive_schedule(self, schedule: IncentiveSchedule) -> IncentiveSchedule:
        previous = self.incentive_schedules.get(schedule.id)
        if previous is None:
            raise KeyError(schedule.id)
        self.incentive_schedules[schedule.id] = schedule
        self.record_audit_event(
            None,
            "incentive_schedule_reviewed",
            previous_value=previous.model_dump(mode="json"),
            new_value=schedule.model_dump(mode="json"),
            actor=schedule.reviewer_id or "service",
        )
        return schedule

    def add_exposure(self, shipment_id: UUID, exposure: FinancialExposure) -> FinancialExposure:
        self.exposures.setdefault(shipment_id, []).append(exposure)
        self.record_audit_event(shipment_id, "financial_exposure_created", new_value=exposure.model_dump(mode="json"))
        return exposure

    def list_exposures(self, shipment_id: UUID) -> list[FinancialExposure]:
        return list(self.exposures.get(shipment_id, []))

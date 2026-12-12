from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import create_engine

from app.modules.operations.engine import OperationsError
from app.modules.operations.models import OperationalEventCreate, OperationalRecordCreate
from app.modules.operations.postgres_store import PostgresOperationsStore, metadata


class SQLiteRepository:
    def __init__(self, path):
        self.engine = create_engine(f"sqlite:///{path}")
        self.active_connection = ContextVar(f"test_connection_{id(self)}", default=None)
        metadata.create_all(self.engine)

    @contextmanager
    def transaction(self):
        if self.active_connection.get() is not None:
            yield
            return
        with self.engine.begin() as connection:
            token = self.active_connection.set(connection)
            try:
                yield
            finally:
                self.active_connection.reset(token)

    @contextmanager
    def _connection(self, *, write=False):
        active = self.active_connection.get()
        if active is not None:
            yield active
        elif write:
            with self.engine.begin() as connection:
                yield connection
        else:
            with self.engine.connect() as connection:
                yield connection


def test_postgres_operations_adapter_survives_store_restart(tmp_path):
    shipment_id = uuid4()
    database_path = tmp_path / "operations.db"
    repository = SQLiteRepository(database_path)
    store = PostgresOperationsStore(repository)
    record = store.add_record(shipment_id, OperationalRecordCreate(
        external_id="procurement",
        record_type="procurement",
        name="Fabric dispatch",
        duration_days=3,
        planned_start=date(2026, 1, 5),
        source="supplier email",
    ))
    store.save_plan(shipment_id, date(2026, 1, 5), date(2026, 1, 20), [])
    event = store.create_event(shipment_id, OperationalEventCreate(
        record_external_id=record.external_id,
        event_type="supplier_delay",
        shift_days=4,
        source="supplier email",
        planning_date=date(2026, 1, 5),
        deadline=date(2026, 1, 20),
    ))

    repository.engine.dispose()
    restarted_repository = SQLiteRepository(database_path)
    restarted = PostgresOperationsStore(restarted_repository)
    assert restarted.list_records(shipment_id)[0].external_id == "procurement"
    assert restarted.list_events(shipment_id)[0].id == event.id
    assert restarted.get_plan(shipment_id) == {
        "planning_date": "2026-01-05",
        "deadline": "2026-01-20",
        "holidays": [],
    }

    result = restarted.confirm_event(shipment_id, event.id)
    assert result["event"]["status"] == "CONFIRMED"
    assert restarted.list_records(shipment_id)[0].planned_start == date(2026, 1, 9)
    assert len(PostgresOperationsStore(restarted_repository).list_reports(shipment_id)) == 1


def test_postgres_event_confirmation_rolls_back_related_writes(tmp_path, monkeypatch):
    shipment_id = uuid4()
    repository = SQLiteRepository(tmp_path / "operations.db")
    store = PostgresOperationsStore(repository)
    store.add_record(shipment_id, OperationalRecordCreate(
        external_id="procurement",
        record_type="procurement",
        name="Fabric dispatch",
        duration_days=3,
        planned_start=date(2026, 1, 5),
        source="supplier email",
    ))
    event = store.create_event(shipment_id, OperationalEventCreate(
        record_external_id="procurement",
        event_type="supplier_delay",
        shift_days=4,
        source="supplier email",
        planning_date=date(2026, 1, 5),
        deadline=date(2026, 1, 20),
    ))

    def fail_report(connection, report):
        raise RuntimeError("simulated report failure")

    monkeypatch.setattr(store, "_insert_report", fail_report)
    with pytest.raises(RuntimeError, match="simulated report failure"):
        store.confirm_event(shipment_id, event.id)

    restarted = PostgresOperationsStore(repository)
    assert restarted.list_records(shipment_id)[0].planned_start == date(2026, 1, 5)
    assert restarted.list_events(shipment_id)[0].status == "PENDING"
    assert restarted.list_reports(shipment_id) == []


def test_postgres_csv_import_rejects_graph_errors_without_partial_writes(tmp_path):
    shipment_id = uuid4()
    store = PostgresOperationsStore(SQLiteRepository(tmp_path / "operations.db"))
    csv_text = (
        "external_id,record_type,name,duration_days,depends_on,source\n"
        "procurement,procurement,Fabric,3,,supplier email\n"
        "production,production,Sewing,2,missing,plan\n"
    )

    assert not store.preview_csv(shipment_id, csv_text, "upload.csv")["valid"]
    with pytest.raises(OperationsError):
        store.import_csv(shipment_id, csv_text, "upload.csv")
    assert store.list_records(shipment_id) == []

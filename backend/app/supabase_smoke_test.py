from datetime import datetime, timezone
from uuid import uuid4

from app.config import get_settings
from app.models import Document, Shipment
from app.persistence import PersistenceConfigurationError, PostgresRepository, build_repository
from app.storage import ObjectStorage


class _TrackingStorage:
    def __init__(self, storage: ObjectStorage) -> None:
        self.storage = storage
        self.uploaded_keys: list[str] = []

    def check_connection(self) -> bool:
        return self.storage.check_connection()

    def upload(self, key: str, content: bytes, mime_type: str) -> None:
        self.storage.upload(key, content, mime_type)
        self.uploaded_keys.append(key)

    def download(self, key: str) -> bytes:
        return self.storage.download(key)

    def delete(self, key: str) -> None:
        self.storage.delete(key)
        if key in self.uploaded_keys:
            self.uploaded_keys.remove(key)


class _RollbackSmokeRecords(Exception):
    pass


def run_smoke_test(repository: PostgresRepository) -> None:
    if not repository.check_connection():
        raise RuntimeError("Supabase PostgreSQL connection check failed")
    if not repository.check_storage():
        raise RuntimeError("Supabase Storage connection check failed")

    storage = _TrackingStorage(repository.storage)
    repository.storage = storage
    shipment_id = uuid4()
    document_id = uuid4()
    original_bytes = b"ExportSarthi synthetic Supabase smoke-test document."

    try:
        try:
            with repository.transaction():
                now = datetime.now(timezone.utc)
                repository.create_shipment(Shipment(
                    id=shipment_id,
                    buyer_name="Synthetic smoke-test buyer",
                    product_description="Synthetic smoke-test product",
                    destination_country="ZZ",
                    created_at=now,
                    updated_at=now,
                ))
                repository.add_document_with_content(
                    shipment_id,
                    Document(
                        id=document_id,
                        document_type="other",
                        filename="exportsarthi-smoke-test.txt",
                        mime_type="text/plain",
                        processing_status="uploaded",
                        uploaded_at=now,
                    ),
                    original_bytes,
                )
                if repository.get_shipment(shipment_id) is None:
                    raise RuntimeError("Shipment read-after-write check failed")
                if not any(item.id == document_id for item in repository.list_documents(shipment_id)):
                    raise RuntimeError("Document metadata read-after-write check failed")
                if repository.get_document_content(document_id) != original_bytes:
                    raise RuntimeError("Private Storage round-trip check failed")
                raise _RollbackSmokeRecords
        except _RollbackSmokeRecords:
            pass
    finally:
        cleanup_errors = 0
        for key in list(storage.uploaded_keys):
            try:
                storage.delete(key)
            except Exception:
                cleanup_errors += 1
        repository.storage = storage.storage
        if cleanup_errors:
            raise RuntimeError(
                f"Smoke test could not remove {cleanup_errors} synthetic Storage object(s)"
            )

    if repository.get_shipment(shipment_id) is not None:
        raise RuntimeError("Smoke-test database transaction did not roll back")
    if repository.list_audit_events(shipment_id):
        raise RuntimeError("Smoke-test audit records were not rolled back")


def main() -> None:
    settings = get_settings()
    if settings.demo_mode:
        raise SystemExit("Set DEMO_MODE=false to run the live Supabase smoke test")
    try:
        repository = build_repository(settings)
    except PersistenceConfigurationError as exc:
        raise SystemExit(str(exc)) from exc
    try:
        if not isinstance(repository, PostgresRepository):
            raise RuntimeError("Live Supabase smoke test requires the PostgreSQL repository")
        run_smoke_test(repository)
    finally:
        if isinstance(repository, PostgresRepository):
            repository.engine.dispose()
    print("Supabase PostgreSQL and private Storage smoke test passed; synthetic records were rolled back.")


if __name__ == "__main__":
    main()

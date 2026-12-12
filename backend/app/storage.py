import logging
from typing import Protocol


logger = logging.getLogger(__name__)


class DocumentStorageError(RuntimeError):
    pass


class ObjectStorage(Protocol):
    def check_connection(self) -> bool: ...
    def upload(self, key: str, content: bytes, mime_type: str) -> None: ...
    def download(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


class SupabaseDocumentStorage:
    def __init__(self, client, bucket_name: str) -> None:
        self.client = client
        self.bucket_name = bucket_name

    def _private_bucket(self):
        try:
            bucket = self.client.storage.get_bucket(self.bucket_name)
        except Exception as exc:
            logger.exception("Could not verify Supabase Storage bucket")
            raise DocumentStorageError("Configured Storage bucket is unavailable") from exc
        if getattr(bucket, "public", None) is not False:
            raise DocumentStorageError("Configured Storage bucket must exist and be private")
        return self.client.storage.from_(self.bucket_name)

    def check_connection(self) -> bool:
        self._private_bucket()
        return True

    def upload(self, key: str, content: bytes, mime_type: str) -> None:
        try:
            self._private_bucket().upload(
                key,
                content,
                file_options={"content-type": mime_type, "upsert": "false"},
            )
        except DocumentStorageError:
            raise
        except Exception as exc:
            logger.exception("Supabase Storage document upload failed")
            raise DocumentStorageError("Private document upload failed") from exc

    def download(self, key: str) -> bytes:
        try:
            return self._private_bucket().download(key)
        except DocumentStorageError:
            raise
        except Exception as exc:
            logger.exception("Supabase Storage document download failed")
            raise DocumentStorageError("Private document retrieval failed") from exc

    def delete(self, key: str) -> None:
        try:
            self._private_bucket().remove([key])
        except DocumentStorageError:
            raise
        except Exception as exc:
            logger.exception("Supabase Storage cleanup failed")
            raise DocumentStorageError("Private document cleanup failed") from exc

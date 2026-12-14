"""Path-traversal-proof object storage port (local disk & optional S3/MinIO adapter)."""

from __future__ import annotations

import hashlib
import importlib
import re
from pathlib import Path
from typing import Any, Protocol

_SAFE_KEY_RE = re.compile(r"^[a-f0-9\-]{36}\.bin$")


class ObjectStoragePort(Protocol):
    """Port contract for isolated per-submission binary file storage."""

    def save(self, submission_id: str, content: bytes) -> tuple[str, str]: ...

    def read(self, key: str) -> bytes | None: ...

    def delete(self, key: str) -> None: ...


class SubmissionFileStore:
    """Store each submission's original bytes under its own isolated UUID key (UU PDP safe)."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def save(self, submission_id: str, content: bytes) -> tuple[str, str]:
        """Persist bytes safely under submission_id.bin and return (sha256_hex, storage_key)."""
        sha = hashlib.sha256(content).hexdigest()
        key = f"{submission_id.lower()}.bin"
        target = self._resolve_safe(key)
        target.write_bytes(content)
        return (sha, key)

    def read(self, key: str) -> bytes | None:
        target = self._resolve_safe(key)
        if not target.exists():
            return None
        return target.read_bytes()

    def delete(self, key: str) -> None:
        target = self._resolve_safe(key)
        if target.exists():
            target.unlink()

    def _resolve_safe(self, key: str) -> Path:
        if not _SAFE_KEY_RE.match(key):
            raise ValueError("Invalid storage object key.")
        resolved = (self.root_dir / key).resolve()
        if resolved.parent != self.root_dir:
            raise ValueError("Path traversal attempt blocked.")
        return resolved


class S3SubmissionFileStore:
    """Optional S3-compatible (MinIO / Cloudflare R2 / AWS S3) object store adapter."""

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str | None = None,
        region_name: str = "ap-southeast-3",
        key_prefix: str = "submissions/",
        s3_client: Any | None = None,
    ) -> None:
        self.bucket = bucket.strip()
        self.key_prefix = key_prefix.strip("/")
        if s3_client is not None:
            self._client = s3_client
        else:
            boto3 = importlib.import_module("boto3")
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint_url or None,
                region_name=region_name,
            )

    def _validate_key(self, key: str) -> str:
        if not _SAFE_KEY_RE.match(key):
            raise ValueError("Invalid storage object key.")
        return f"{self.key_prefix}/{key}" if self.key_prefix else key

    def save(self, submission_id: str, content: bytes) -> tuple[str, str]:
        sha = hashlib.sha256(content).hexdigest()
        key = f"{submission_id.lower()}.bin"
        obj_key = self._validate_key(key)
        self._client.put_object(
            Bucket=self.bucket,
            Key=obj_key,
            Body=content,
            ContentType="application/octet-stream",
        )
        return (sha, key)

    def read(self, key: str) -> bytes | None:
        obj_key = self._validate_key(key)
        try:
            resp = self._client.get_object(Bucket=self.bucket, Key=obj_key)
            body = resp.get("Body")
            return bytes(body.read()) if body is not None else None
        except Exception:
            return None

    def delete(self, key: str) -> None:
        obj_key = self._validate_key(key)
        try:
            self._client.delete_object(Bucket=self.bucket, Key=obj_key)
        except Exception:
            return


# Backwards-compatible alias for existing imports
ContentAddressedFileStore = SubmissionFileStore

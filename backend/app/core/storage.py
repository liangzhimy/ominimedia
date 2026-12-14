"""Unified StorageBackend (LocalStorage + S3/MinIO) with HMAC-SHA256 signed URL distribution."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import mimetypes
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import get_settings


@dataclass
class StoredAsset:
    storage_key: str
    local_path: str
    sha256: str
    size_bytes: int
    content_type: str
    signed_url: str


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 128), b""):
            h.update(chunk)
    return h.hexdigest()


class StorageBackend(ABC):
    @abstractmethod
    def put_bytes(self, storage_key: str, data: bytes, content_type: str = "") -> StoredAsset:
        ...

    @abstractmethod
    def put_file(self, storage_key: str, source_path: Path, content_type: str = "") -> StoredAsset:
        ...

    @abstractmethod
    def get_local_path(self, storage_key: str) -> Path:
        ...

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        ...

    @abstractmethod
    def read_bytes(self, storage_key: str) -> bytes:
        ...

    @abstractmethod
    def sign_url(self, storage_key: str, ttl_seconds: int | None = None, base_url: str | None = None) -> str:
        ...


def create_signed_token(storage_key: str, workspace_id: str = "", ttl_seconds: int | None = None) -> str:
    settings = get_settings()
    ttl = ttl_seconds or settings.signed_url_ttl_seconds
    exp = int(time.time()) + ttl
    payload = json.dumps({"k": storage_key, "ws": workspace_id, "exp": exp}, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    sig = hmac.new(settings.resolved_secret_key().encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{payload_b64}.{sig_b64}"


def verify_signed_token(token: str) -> dict[str, Any] | None:
    settings = get_settings()
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(
            settings.resolved_secret_key().encode("utf-8"),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(expected_b64, sig_b64):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None


class LocalStorage(StorageBackend):
    def __init__(self, root_dir: str | Path | None = None):
        settings = get_settings()
        self.root = Path(root_dir or settings.local_storage_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, storage_key: str) -> Path:
        clean = storage_key.lstrip("/").replace("..", "")
        target = (self.root / clean).resolve()
        if not str(target).startswith(str(self.root)):
            raise ValueError(f"Unsafe storage key: {storage_key}")
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def put_bytes(self, storage_key: str, data: bytes, content_type: str = "") -> StoredAsset:
        target = self._safe_path(storage_key)
        target.write_bytes(data)
        ct = content_type or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        digest = compute_sha256_bytes(data)
        return StoredAsset(
            storage_key=storage_key,
            local_path=str(target),
            sha256=digest,
            size_bytes=len(data),
            content_type=ct,
            signed_url=self.sign_url(storage_key),
        )

    def put_file(self, storage_key: str, source_path: Path, content_type: str = "") -> StoredAsset:
        target = self._safe_path(storage_key)
        if source_path.resolve() != target:
            target.write_bytes(source_path.read_bytes())
        ct = content_type or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        digest = compute_sha256_file(target)
        return StoredAsset(
            storage_key=storage_key,
            local_path=str(target),
            sha256=digest,
            size_bytes=target.stat().st_size,
            content_type=ct,
            signed_url=self.sign_url(storage_key),
        )

    def get_local_path(self, storage_key: str) -> Path:
        return self._safe_path(storage_key)

    def exists(self, storage_key: str) -> bool:
        try:
            return self._safe_path(storage_key).is_file()
        except ValueError:
            return False

    def read_bytes(self, storage_key: str) -> bytes:
        return self._safe_path(storage_key).read_bytes()

    def sign_url(self, storage_key: str, ttl_seconds: int | None = None, base_url: str | None = None) -> str:
        settings = get_settings()
        base = (base_url or settings.public_base_url).rstrip("/")
        token = create_signed_token(storage_key, ttl_seconds=ttl_seconds)
        return f"{base}/api/media/signed/{token}"


class S3Storage(LocalStorage):
    """S3 / MinIO compatible backend with SigV4 presigned URLs & local cache mirror."""

    def __init__(self):
        super().__init__()
        settings = get_settings()
        self.bucket = settings.s3_bucket
        self.endpoint = settings.s3_endpoint_url
        self.access_key = settings.s3_access_key
        self.secret_key = settings.s3_secret_key
        self.region = settings.s3_region

    def _s3_client(self):
        try:
            import boto3  # type: ignore
        except ImportError:
            return None
        if not self.bucket or not self.access_key:
            return None
        return boto3.client(
            "s3",
            endpoint_url=self.endpoint or None,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
        )

    def put_bytes(self, storage_key: str, data: bytes, content_type: str = "") -> StoredAsset:
        asset = super().put_bytes(storage_key, data, content_type)
        client = self._s3_client()
        if client:
            client.put_object(Bucket=self.bucket, Key=storage_key, Body=data, ContentType=asset.content_type)
            asset.signed_url = self.sign_url(storage_key)
        return asset

    def sign_url(self, storage_key: str, ttl_seconds: int | None = None, base_url: str | None = None) -> str:
        client = self._s3_client()
        if client:
            ttl = ttl_seconds or get_settings().signed_url_ttl_seconds
            return client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": storage_key},
                ExpiresIn=ttl,
            )
        return super().sign_url(storage_key, ttl_seconds=ttl_seconds, base_url=base_url)


_storage_instance: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _storage_instance
    if _storage_instance is None:
        settings = get_settings()
        if settings.storage_backend.lower() == "s3":
            _storage_instance = S3Storage()
        else:
            _storage_instance = LocalStorage(settings.local_storage_dir)
    return _storage_instance


def reset_storage(root_dir: str | Path | None = None) -> StorageBackend:
    global _storage_instance
    _storage_instance = LocalStorage(root_dir)
    return _storage_instance

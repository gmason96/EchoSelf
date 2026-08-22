"""Object storage. LocalFS encrypts at rest with Fernet (local-first parity
with S3+KMS). Keys are namespaced by family for sweepable deletion."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Protocol

from cryptography.fernet import Fernet

from ..config import settings


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes) -> str: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def list_prefix(self, prefix: str) -> list[str]: ...
    def delete_prefix(self, prefix: str) -> int: ...


def checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class LocalEncryptedStore:
    def __init__(self, root: str | None = None, key_b64: str | None = None) -> None:
        s = settings()
        self.root = Path(root or s.object_store_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        raw = key_b64 or s.recording_key_b64
        if not raw:
            keyfile = self.root / ".dev-key"
            if not keyfile.exists():
                keyfile.write_bytes(Fernet.generate_key())
            raw = keyfile.read_bytes().decode()
        self.fernet = Fernet(raw)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if not p.is_relative_to(self.root.resolve()):
            raise ValueError("path traversal refused")
        return p

    def put(self, key: str, data: bytes) -> str:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(self.fernet.encrypt(data))
        return checksum(data)

    def get(self, key: str) -> bytes:
        return self.fernet.decrypt(self._path(key).read_bytes())

    def delete(self, key: str) -> None:
        p = self._path(key)
        if p.exists():
            p.unlink()

    def list_prefix(self, prefix: str) -> list[str]:
        base = self._path(prefix)
        if not base.exists():
            return []
        if base.is_file():
            return [prefix]
        return sorted(str(f.relative_to(self.root))
                      for f in base.rglob("*") if f.is_file() and f.name != ".dev-key")

    def delete_prefix(self, prefix: str) -> int:
        keys = self.list_prefix(prefix)
        for k in keys:
            self.delete(k)
        return len(keys)


class S3Store:  # pragma: no cover - external service
    def __init__(self) -> None:
        import boto3

        s = settings()
        if not s.s3_bucket:
            raise RuntimeError("s3 bucket not configured")
        self.bucket = s.s3_bucket
        self.client = boto3.client("s3")

    def put(self, key: str, data: bytes) -> str:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data,
                               ServerSideEncryption="aws:kms")
        return checksum(data)

    def get(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def list_prefix(self, prefix: str) -> list[str]:
        out, token = [], None
        while True:
            kw = {"Bucket": self.bucket, "Prefix": prefix}
            if token:
                kw["ContinuationToken"] = token
            resp = self.client.list_objects_v2(**kw)
            out += [o["Key"] for o in resp.get("Contents", [])]
            token = resp.get("NextContinuationToken")
            if not token:
                return out

    def delete_prefix(self, prefix: str) -> int:
        keys = self.list_prefix(prefix)
        for k in keys:
            self.delete(k)  # versioned bucket: lifecycle rule purges versions
        return len(keys)

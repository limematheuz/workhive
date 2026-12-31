from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol
from uuid import uuid4

from app.core.config import settings


@dataclass(frozen=True)
class StoredObject:
    contents: bytes
    content_type: str


class ObjectNotFoundError(Exception):
    pass


class ObjectStorage(Protocol):
    def put(self, key: str, contents: bytes, content_type: str) -> None: ...

    def get(self, key: str) -> StoredObject: ...

    def delete(self, key: str) -> None: ...

    def check(self) -> None: ...


def normalize_key(key: str) -> str:
    path = PurePosixPath(key)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError("Invalid media key")
    return str(path)


class LocalObjectStorage:
    def __init__(self, root: str):
        self.root = Path(root).expanduser().resolve()

    def _path(self, key: str) -> Path:
        normalized = normalize_key(key)
        path = (self.root / normalized).resolve()
        if self.root not in path.parents:
            raise ValueError("Invalid media key")
        return path

    def put(self, key: str, contents: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        temporary.write_bytes(contents)
        temporary.replace(path)
        path.with_suffix(f"{path.suffix}.content-type").write_text(
            content_type,
            encoding="ascii",
        )

    def get(self, key: str) -> StoredObject:
        path = self._path(key)
        content_type_path = path.with_suffix(f"{path.suffix}.content-type")
        try:
            return StoredObject(
                contents=path.read_bytes(),
                content_type=content_type_path.read_text(encoding="ascii"),
            )
        except FileNotFoundError as error:
            raise ObjectNotFoundError(key) from error

    def delete(self, key: str) -> None:
        path = self._path(key)
        path.unlink(missing_ok=True)
        path.with_suffix(f"{path.suffix}.content-type").unlink(missing_ok=True)

    def check(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        probe_key = f".health/{uuid4().hex}"
        self.put(probe_key, b"ok", "application/octet-stream")
        self.delete(probe_key)


def get_object_storage() -> ObjectStorage:
    return LocalObjectStorage(settings.MEDIA_STORAGE_PATH)


def build_media_key(company_id: int, folder: str, extension: str) -> str:
    safe_folder = normalize_key(folder)
    return f"company/{company_id}/{safe_folder}/{uuid4().hex}.{extension}"


def build_document_key(company_id: int, document_type: str, extension: str) -> str:
    """Return an opaque, company-bound key for an immutable business document."""
    safe_type = normalize_key(document_type)
    safe_extension = extension.strip().lstrip(".")
    if not safe_extension or "/" in safe_extension or "\\" in safe_extension:
        raise ValueError("Invalid document extension")
    return f"company/{company_id}/documents/{safe_type}/{uuid4().hex}.{safe_extension}"


def media_url(key: str) -> str:
    return f"{settings.API_V1_STR}/uploads/media/{normalize_key(key)}"


def media_key_from_url(url: str) -> str | None:
    prefix = f"{settings.API_V1_STR}/uploads/media/"
    if not url.startswith(prefix):
        return None
    return normalize_key(url.removeprefix(prefix))

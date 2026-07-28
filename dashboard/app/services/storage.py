"""Path-safe file management scoped to the mounted DATA_DIR subdirectories
(server/plugins/mods/uploads/backups). Every operation resolves the final
path and verifies it never escapes its category root, refuses to follow or
create symlinks, and enforces a logical (application-level) storage quota
before writes - see plan.md's note that Compose bind mounts have no
portable disk quota mechanism.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Mapping


class StorageError(ValueError):
    pass


class PathTraversalError(StorageError):
    pass


@dataclass
class FileEntry:
    name: str
    path: str
    is_dir: bool
    size: int
    modified_at: float


def sanitize_filename(filename: str) -> str:
    name = os.path.basename(filename.replace("\\", "/")).strip()
    if not name or name in (".", ".."):
        raise StorageError("Nombre de archivo invalido")
    return name


class InstanceStorage:
    def __init__(self, roots: Mapping[str, Path], max_upload_bytes: int, quota_bytes: int | None = None):
        self._roots = {name: Path(root).resolve() for name, root in roots.items()}
        self.max_upload_bytes = max_upload_bytes
        self.quota_bytes = quota_bytes

    @property
    def categories(self) -> list[str]:
        return list(self._roots)

    def _root(self, category: str) -> Path:
        root = self._roots.get(category)
        if root is None:
            raise StorageError(f"Categoria de almacenamiento desconocida: {category}")
        return root

    def resolve(self, category: str, relative_path: str) -> Path:
        root = self._root(category)
        cleaned = (relative_path or "").replace("\\", "/").lstrip("/")
        candidate = (root / cleaned).resolve()
        if candidate != root and root not in candidate.parents:
            raise PathTraversalError(f"Ruta fuera de '{category}': {relative_path}")
        return candidate

    def list_dir(self, category: str, relative_path: str = "") -> list[FileEntry]:
        target = self.resolve(category, relative_path)
        root = self._root(category)
        if not target.exists():
            return []
        if not target.is_dir():
            raise StorageError(f"'{relative_path}' no es un directorio")

        entries: list[FileEntry] = []
        for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            if child.is_symlink():
                continue
            try:
                stat_result = child.stat()
            except OSError:
                continue
            entries.append(
                FileEntry(
                    name=child.name,
                    path=child.relative_to(root).as_posix(),
                    is_dir=child.is_dir(),
                    size=stat_result.st_size if child.is_file() else 0,
                    modified_at=stat_result.st_mtime,
                )
            )
        return entries

    def usage_bytes(self, category: str | None = None) -> int:
        categories = [category] if category else self.categories
        total = 0
        for cat in categories:
            root = self._root(cat)
            if not root.exists():
                continue
            for dirpath, _dirnames, filenames in os.walk(root, followlinks=False):
                for name in filenames:
                    file_path = Path(dirpath) / name
                    if file_path.is_symlink():
                        continue
                    try:
                        total += file_path.stat().st_size
                    except OSError:
                        continue
        return total

    def check_quota(self, additional_bytes: int) -> None:
        if self.quota_bytes is None:
            return
        if self.usage_bytes() + additional_bytes > self.quota_bytes:
            raise StorageError("Cuota de almacenamiento de la instancia excedida")

    def save_upload(
        self,
        category: str,
        relative_dir: str,
        filename: str,
        stream: BinaryIO,
        content_length: int | None,
        *,
        overwrite: bool = False,
    ) -> Path:
        if content_length is not None and content_length > self.max_upload_bytes:
            raise StorageError("El archivo excede el tamano maximo permitido (MAX_UPLOAD_MB)")

        safe_name = sanitize_filename(filename)
        target_dir = self.resolve(category, relative_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / safe_name

        if target.is_symlink():
            raise StorageError("No se permite escribir sobre un symlink")
        if target.exists() and not overwrite:
            raise StorageError(f"'{safe_name}' ya existe (confirma sobrescritura)")

        if content_length is not None:
            self.check_quota(content_length)

        tmp_path = target.with_name(f".{safe_name}.part")
        written = 0
        try:
            with open(tmp_path, "wb") as handle:
                while True:
                    chunk = stream.read(1024 * 1024)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > self.max_upload_bytes:
                        raise StorageError("El archivo excede el tamano maximo permitido durante la subida")
                    handle.write(chunk)
            if content_length is None:
                self.check_quota(written)
            os.replace(tmp_path, target)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return target

    def delete(self, category: str, relative_path: str) -> None:
        target = self.resolve(category, relative_path)
        if target.is_symlink():
            raise StorageError("No se permite operar sobre symlinks")
        if not target.exists():
            raise StorageError("El elemento no existe")
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()

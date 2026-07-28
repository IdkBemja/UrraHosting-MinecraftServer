"""Orchestrates catalog installs: download to a temp file inside the target
server directory (so the final os.replace is atomic and same-filesystem),
verify any checksum the provider published, then swap it into place and
record an installation.json manifest. Installs are serialized with a
process-local lock - the dashboard runs as a single gunicorn worker
(multiple threads) specifically so this lock is meaningful; see
dashboard/Dockerfile.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
import subprocess
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

import requests

from .catalog_providers import CatalogError, CatalogService, DownloadInfo

_USER_AGENT = "UrraHosting-MinecraftTemplate/1.0 (+self-hosted)"
_DOWNLOAD_TIMEOUT = 30
_CHUNK_SIZE = 1024 * 1024

_install_lock = threading.Lock()


class InstallError(RuntimeError):
    pass


@dataclass
class InstallResult:
    server_type: str
    version: str
    url: str
    checksum: str | None
    java_version: str
    installed_at: str
    result: str
    launch_mode: str = "jar"


class Installer:
    def __init__(self, catalog: CatalogService, server_dir: Path, max_bytes: int):
        self._catalog = catalog
        self._server_dir = Path(server_dir).resolve()
        self._max_bytes = max_bytes

    def install(self, server_type: str, version: str, target_filename: str, java_version: str) -> InstallResult:
        if not _install_lock.acquire(blocking=False):
            raise InstallError("Ya hay una instalacion en curso para esta instancia, espera a que termine")
        try:
            return self._install_locked(server_type, version, target_filename, java_version)
        finally:
            _install_lock.release()

    def _install_locked(self, server_type: str, version: str, target_filename: str, java_version: str) -> InstallResult:
        download = self._catalog.get_download(server_type, version)
        if download.size and download.size > self._max_bytes:
            raise InstallError("El jar supera el tamano maximo permitido (MAX_UPLOAD_MB)")

        target = (self._server_dir / target_filename).resolve()
        if target != self._server_dir and self._server_dir not in target.parents:
            raise InstallError("Nombre de archivo de destino invalido")

        self._server_dir.mkdir(parents=True, exist_ok=True)
        tmp_fd, tmp_path_str = tempfile.mkstemp(dir=self._server_dir, prefix=".install-", suffix=".jar")
        tmp_path = Path(tmp_path_str)

        try:
            checksum = self._download_and_hash(download, tmp_fd, tmp_path)
            if download.install_kind == "jar":
                os.replace(tmp_path, target)
            elif download.install_kind in {"spigot", "bukkit"}:
                self._build_tools(tmp_path, download.install_kind, version, target)
            elif download.install_kind == "installer":
                self._run_installer(tmp_path)
            else:
                raise InstallError(f"Metodo de instalacion desconocido: {download.install_kind}")
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        tmp_path.unlink(missing_ok=True)

        result = InstallResult(
            server_type=server_type,
            version=version,
            url=download.url,
            checksum=checksum,
            java_version=java_version,
            installed_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            result="success",
            launch_mode="script" if download.install_kind == "installer" else "jar",
        )
        self._write_manifest(result)
        return result

    def _build_tools(self, buildtools: Path, server_type: str, version: str, target: Path) -> None:
        command = ["java", "-jar", str(buildtools), "--rev", version, "--compile", "spigot" if server_type == "spigot" else "craftbukkit"]
        try:
            completed = subprocess.run(command, cwd=self._server_dir, capture_output=True, text=True, timeout=1800, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise InstallError(f"BuildTools no pudo ejecutarse: {exc}") from exc
        if completed.returncode != 0:
            raise InstallError("BuildTools fallo al compilar. Revisa que la version exista y los logs del dashboard.")
        pattern = "spigot-*.jar" if server_type == "spigot" else "craftbukkit-*.jar"
        outputs = sorted(self._server_dir.glob(pattern), key=lambda item: item.stat().st_mtime)
        if not outputs:
            raise InstallError("BuildTools termino pero no genero el jar esperado")
        shutil.copy2(outputs[-1], target)

    def _run_installer(self, installer: Path) -> None:
        try:
            completed = subprocess.run(["java", "-jar", str(installer), "--installServer"], cwd=self._server_dir, capture_output=True, text=True, timeout=900, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise InstallError(f"El instalador no pudo ejecutarse: {exc}") from exc
        if completed.returncode != 0 or not (self._server_dir / "run.sh").exists():
            raise InstallError("El instalador no genero run.sh correctamente")
        (self._server_dir / "run.sh").chmod(0o755)

    def _download_and_hash(self, download: DownloadInfo, tmp_fd: int, tmp_path: Path) -> str | None:
        hasher_sha256 = hashlib.sha256()
        hasher_sha1 = hashlib.sha1()
        hasher_md5 = hashlib.md5()
        written = 0

        try:
            response = requests.get(
                download.url, headers={"User-Agent": _USER_AGENT}, stream=True, timeout=_DOWNLOAD_TIMEOUT
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            os.close(tmp_fd)
            raise InstallError(f"No se pudo descargar el jar: {exc}") from exc

        with os.fdopen(tmp_fd, "wb") as handle:
            for chunk in response.iter_content(chunk_size=_CHUNK_SIZE):
                if not chunk:
                    continue
                written += len(chunk)
                if written > self._max_bytes:
                    raise InstallError("La descarga supero el tamano maximo permitido")
                handle.write(chunk)
                hasher_sha256.update(chunk)
                hasher_sha1.update(chunk)
                hasher_md5.update(chunk)

        sha256, sha1, md5 = hasher_sha256.hexdigest(), hasher_sha1.hexdigest(), hasher_md5.hexdigest()
        if download.sha256 and download.sha256.lower() != sha256:
            raise InstallError("El checksum sha256 no coincide, descarga descartada")
        if download.sha1 and download.sha1.lower() != sha1:
            raise InstallError("El checksum sha1 no coincide, descarga descartada")
        if download.md5 and download.md5.lower() != md5:
            raise InstallError("El checksum md5 no coincide, descarga descartada")

        return download.sha256 or download.sha1 or download.md5

    def _write_manifest(self, result: InstallResult) -> None:
        manifest_path = self._server_dir / "installation.json"
        manifest_path.write_text(json.dumps(asdict(result), indent=2), encoding="utf-8")


__all__ = ["Installer", "InstallError", "InstallResult", "CatalogError"]

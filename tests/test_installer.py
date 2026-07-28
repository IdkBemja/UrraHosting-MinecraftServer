import json
from pathlib import Path

import pytest

from dashboard.app.services import installer as installer_module
from dashboard.app.services.catalog_providers import CatalogService, DownloadInfo
from dashboard.app.services.installer import InstallError, Installer


class _FakeStreamResponse:
    def __init__(self, chunks: list[bytes]):
        self._chunks = chunks

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size=None):
        yield from self._chunks


class _StubCatalog:
    def __init__(self, download: DownloadInfo):
        self._download = download

    def get_download(self, server_type: str, version: str) -> DownloadInfo:
        return self._download


@pytest.fixture
def server_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "server"
    directory.mkdir()
    return directory


def test_install_writes_jar_and_manifest(monkeypatch, server_dir: Path):
    download = DownloadInfo(url="https://example.test/server.jar", filename="server.jar", size=10)
    catalog = _StubCatalog(download)
    monkeypatch.setattr(installer_module.requests, "get", lambda *a, **k: _FakeStreamResponse([b"hello worl", b"d!"]))

    inst = Installer(catalog=catalog, server_dir=server_dir, max_bytes=1024)
    result = inst.install("vanilla", "26.2", "server.jar", java_version="21")

    assert (server_dir / "server.jar").read_bytes() == b"hello world!"
    manifest = json.loads((server_dir / "installation.json").read_text())
    assert manifest["server_type"] == "vanilla"
    assert manifest["version"] == "26.2"
    assert manifest["java_version"] == "21"
    assert result.result == "success"
    assert not list(server_dir.glob(".install-*"))


def test_install_rejects_download_over_max_bytes_reported_size(server_dir: Path):
    download = DownloadInfo(url="https://example.test/server.jar", filename="server.jar", size=10_000_000)
    catalog = _StubCatalog(download)
    inst = Installer(catalog=catalog, server_dir=server_dir, max_bytes=1024)

    with pytest.raises(InstallError):
        inst.install("vanilla", "26.2", "server.jar", java_version="21")


def test_install_aborts_when_actual_download_exceeds_max_bytes(monkeypatch, server_dir: Path):
    download = DownloadInfo(url="https://example.test/server.jar", filename="server.jar")
    catalog = _StubCatalog(download)
    big_chunk = b"x" * 2000
    monkeypatch.setattr(installer_module.requests, "get", lambda *a, **k: _FakeStreamResponse([big_chunk]))

    inst = Installer(catalog=catalog, server_dir=server_dir, max_bytes=1024)
    with pytest.raises(InstallError):
        inst.install("vanilla", "26.2", "server.jar", java_version="21")

    assert not (server_dir / "server.jar").exists()
    assert not list(server_dir.glob(".install-*"))


def test_install_verifies_sha256_checksum_and_aborts_on_mismatch(monkeypatch, server_dir: Path):
    download = DownloadInfo(url="https://example.test/server.jar", filename="server.jar", sha256="0" * 64)
    catalog = _StubCatalog(download)
    monkeypatch.setattr(installer_module.requests, "get", lambda *a, **k: _FakeStreamResponse([b"content"]))

    inst = Installer(catalog=catalog, server_dir=server_dir, max_bytes=1024)
    with pytest.raises(InstallError, match="checksum"):
        inst.install("vanilla", "26.2", "server.jar", java_version="21")

    assert not (server_dir / "server.jar").exists()


def test_install_rejects_target_filename_outside_server_dir(server_dir: Path):
    download = DownloadInfo(url="https://example.test/server.jar", filename="server.jar")
    catalog = _StubCatalog(download)
    inst = Installer(catalog=catalog, server_dir=server_dir, max_bytes=1024)

    with pytest.raises(InstallError):
        inst.install("vanilla", "26.2", "../../etc/passwd", java_version="21")


def test_install_serializes_concurrent_calls(monkeypatch, server_dir: Path):
    download = DownloadInfo(url="https://example.test/server.jar", filename="server.jar")
    catalog = _StubCatalog(download)
    monkeypatch.setattr(installer_module.requests, "get", lambda *a, **k: _FakeStreamResponse([b"x"]))

    inst = Installer(catalog=catalog, server_dir=server_dir, max_bytes=1024)

    installer_module._install_lock.acquire()
    try:
        with pytest.raises(InstallError, match="en curso"):
            inst.install("vanilla", "26.2", "server.jar", java_version="21")
    finally:
        installer_module._install_lock.release()

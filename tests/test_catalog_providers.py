import pytest

from dashboard.app.services import catalog_providers as cp


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_vanilla_list_versions_filters_releases(monkeypatch):
    manifest = {
        "versions": [
            {"id": "26.3-snapshot-1", "type": "snapshot", "url": "https://example.test/snap.json"},
            {"id": "26.2", "type": "release", "url": "https://example.test/26.2.json"},
            {"id": "26.1.2", "type": "release", "url": "https://example.test/26.1.2.json"},
        ]
    }

    def fake_get(url, headers=None, timeout=None):
        assert url == cp.VanillaProvider._MANIFEST_URL
        return _FakeResponse(manifest)

    monkeypatch.setattr(cp.requests, "get", fake_get)

    provider = cp.VanillaProvider(cp._TTLCache(60))
    versions = provider.list_versions()
    assert versions == ["26.2", "26.1.2"]


def test_vanilla_get_download_uses_per_version_manifest(monkeypatch):
    manifest = {
        "versions": [
            {"id": "26.2", "type": "release", "url": "https://example.test/26.2.json"},
        ]
    }
    version_meta = {"downloads": {"server": {"url": "https://example.test/server.jar", "sha1": "abc", "size": 123}}}

    calls = []

    def fake_get(url, headers=None, timeout=None):
        calls.append(url)
        if url == cp.VanillaProvider._MANIFEST_URL:
            return _FakeResponse(manifest)
        return _FakeResponse(version_meta)

    monkeypatch.setattr(cp.requests, "get", fake_get)

    provider = cp.VanillaProvider(cp._TTLCache(60))
    info = provider.get_download("26.2")
    assert info.url == "https://example.test/server.jar"
    assert info.sha1 == "abc"
    assert info.size == 123


def test_vanilla_get_download_unknown_version_raises(monkeypatch):
    manifest = {"versions": []}
    monkeypatch.setattr(cp.requests, "get", lambda *a, **k: _FakeResponse(manifest))

    provider = cp.VanillaProvider(cp._TTLCache(60))
    with pytest.raises(cp.CatalogError):
        provider.get_download("99.99")


def test_paper_get_download_picks_highest_build_id(monkeypatch):
    builds = [
        {"id": 10, "downloads": {"server:default": {"url": "https://example.test/10.jar", "name": "10.jar", "size": 1}}},
        {"id": 12, "downloads": {"server:default": {"url": "https://example.test/12.jar", "name": "12.jar", "size": 2, "checksums": {"sha256": "deadbeef"}}}},
        {"id": 11, "downloads": {"server:default": {"url": "https://example.test/11.jar", "name": "11.jar", "size": 1}}},
    ]
    monkeypatch.setattr(cp.requests, "get", lambda *a, **k: _FakeResponse(builds))

    provider = cp.PaperProvider(cp._TTLCache(60))
    info = provider.get_download("26.2")
    assert info.url == "https://example.test/12.jar"
    assert info.sha256 == "deadbeef"


def test_paper_get_download_no_builds_raises(monkeypatch):
    monkeypatch.setattr(cp.requests, "get", lambda *a, **k: _FakeResponse([]))
    provider = cp.PaperProvider(cp._TTLCache(60))
    with pytest.raises(cp.CatalogError):
        provider.get_download("0.0")


def test_purpur_get_download_requires_success_result(monkeypatch):
    monkeypatch.setattr(cp.requests, "get", lambda *a, **k: _FakeResponse({"result": "FAILURE"}))
    provider = cp.PurpurProvider(cp._TTLCache(60))
    with pytest.raises(cp.CatalogError):
        provider.get_download("26.2")


def test_purpur_get_download_success(monkeypatch):
    monkeypatch.setattr(cp.requests, "get", lambda *a, **k: _FakeResponse({"result": "SUCCESS", "md5": "abc123"}))
    provider = cp.PurpurProvider(cp._TTLCache(60))
    info = provider.get_download("26.2")
    assert info.md5 == "abc123"
    assert info.url.endswith("/26.2/latest/download")


def test_catalog_service_rejects_custom_type():
    service = cp.CatalogService()
    with pytest.raises(cp.CatalogError):
        service.list_versions("custom")


def test_catalog_service_automated_types():
    service = cp.CatalogService()
    assert set(service.automated_types) == {"vanilla", "paper", "purpur", "spigot", "bukkit", "fabric", "forge", "neoforge"}


def test_ttl_cache_expires(monkeypatch):
    cache = cp._TTLCache(ttl_seconds=1000)
    cache.set("k", "v")
    assert cache.get("k") == "v"

    import time

    monkeypatch.setattr(time, "monotonic", lambda: 10_000_000.0)
    assert cache.get("k") is None

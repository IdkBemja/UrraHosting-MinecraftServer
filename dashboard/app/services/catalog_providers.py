"""Catalog providers for automated server jar installation.

Only distributions with an official public API we can call directly are
automated here: Vanilla (Mojang's version manifest), Paper (PaperMC's fill
API) and Purpur (PurpurMC's API). Spigot/Bukkit are intentionally NOT
automated - BuildTools compiles from source under terms that are ambiguous
for redistributing binaries, so those stay "upload your own jar" via the
`custom` server type / the files API instead.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import requests

_USER_AGENT = "UrraHosting-MinecraftTemplate/1.0 (+self-hosted)"
_REQUEST_TIMEOUT = 10
_CACHE_TTL_SECONDS = 300


class CatalogError(RuntimeError):
    pass


@dataclass
class DownloadInfo:
    url: str
    filename: str
    size: int | None = None
    sha1: str | None = None
    sha256: str | None = None
    md5: str | None = None
    install_kind: str = "jar"
    minecraft_version: str | None = None


class _TTLCache:
    def __init__(self, ttl_seconds: float):
        self._ttl = ttl_seconds
        self._store: dict[str, tuple[float, object]] = {}

    def get(self, key: str):
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            del self._store[key]
            return None
        return value

    def set(self, key: str, value: object) -> None:
        self._store[key] = (time.monotonic() + self._ttl, value)


def _get_json(url: str) -> dict:
    try:
        response = requests.get(url, headers={"User-Agent": _USER_AGENT}, timeout=_REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise CatalogError(f"No se pudo consultar el catalogo ({url}): {exc}") from exc
    try:
        return response.json()
    except ValueError as exc:
        raise CatalogError(f"Respuesta invalida del catalogo ({url})") from exc


class VanillaProvider:
    name = "vanilla"
    _MANIFEST_URL = "https://launchermeta.mojang.com/mc/game/version_manifest_v2.json"

    def __init__(self, cache: _TTLCache):
        self._cache = cache

    def list_versions(self) -> list[str]:
        cached = self._cache.get("vanilla:versions")
        if cached is not None:
            return cached
        manifest = _get_json(self._MANIFEST_URL)
        versions = [entry["id"] for entry in manifest["versions"] if entry.get("type") == "release"]
        self._cache.set("vanilla:versions", versions)
        return versions

    def get_download(self, version: str) -> DownloadInfo:
        cache_key = f"vanilla:download:{version}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        manifest = _get_json(self._MANIFEST_URL)
        entry = next((v for v in manifest["versions"] if v["id"] == version), None)
        if entry is None:
            raise CatalogError(f"Version de Vanilla desconocida: {version}")

        version_meta = _get_json(entry["url"])
        server = version_meta.get("downloads", {}).get("server")
        if not server:
            raise CatalogError(f"Vanilla {version} no publica un server.jar oficial")

        info = DownloadInfo(url=server["url"], filename="server.jar", size=server.get("size"), sha1=server.get("sha1"))
        self._cache.set(cache_key, info)
        return info


class PaperProvider:
    name = "paper"
    _PROJECT_URL = "https://fill.papermc.io/v3/projects/paper"
    _BUILDS_URL = "https://fill.papermc.io/v3/projects/paper/versions/{version}/builds"

    def __init__(self, cache: _TTLCache):
        self._cache = cache

    def list_versions(self) -> list[str]:
        cached = self._cache.get("paper:versions")
        if cached is not None:
            return cached
        data = _get_json(self._PROJECT_URL)
        versions: list[str] = []
        for group in data.get("versions", {}).values():
            versions.extend(group)
        self._cache.set("paper:versions", versions)
        return versions

    def get_download(self, version: str) -> DownloadInfo:
        cache_key = f"paper:download:{version}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        builds = _get_json(self._BUILDS_URL.format(version=version))
        if not builds:
            raise CatalogError(f"Paper no tiene builds publicados para {version}")

        latest = max(builds, key=lambda build: build.get("id", 0))
        download = latest.get("downloads", {}).get("server:default")
        if not download:
            raise CatalogError(f"El build {latest.get('id')} de Paper {version} no publica server:default")

        info = DownloadInfo(
            url=download["url"],
            filename=download.get("name", "server.jar"),
            size=download.get("size"),
            sha256=(download.get("checksums") or {}).get("sha256"),
        )
        self._cache.set(cache_key, info)
        return info


class PurpurProvider:
    name = "purpur"
    _PROJECT_URL = "https://api.purpurmc.org/v2/purpur"
    _LATEST_URL = "https://api.purpurmc.org/v2/purpur/{version}/latest"
    _DOWNLOAD_URL = "https://api.purpurmc.org/v2/purpur/{version}/latest/download"

    def __init__(self, cache: _TTLCache):
        self._cache = cache

    def list_versions(self) -> list[str]:
        cached = self._cache.get("purpur:versions")
        if cached is not None:
            return cached
        data = _get_json(self._PROJECT_URL)
        versions = list(data.get("versions", []))
        self._cache.set("purpur:versions", versions)
        return versions

    def get_download(self, version: str) -> DownloadInfo:
        cache_key = f"purpur:download:{version}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        meta = _get_json(self._LATEST_URL.format(version=version))
        if meta.get("result") != "SUCCESS":
            raise CatalogError(f"Purpur {version} no tiene un build exitoso disponible")

        info = DownloadInfo(
            url=self._DOWNLOAD_URL.format(version=version),
            filename=f"purpur-{version}.jar",
            md5=meta.get("md5"),
        )
        self._cache.set(cache_key, info)
        return info


class BuildToolsProvider:
    """Spigot's official BuildTools compiles Spigot/CraftBukkit on demand."""
    _BUILD_TOOLS_URL = "https://hub.spigotmc.org/jenkins/job/BuildTools/lastSuccessfulBuild/artifact/target/BuildTools.jar"

    def __init__(self, cache: _TTLCache, server_type: str):
        self._cache, self.name = cache, server_type

    def list_versions(self) -> list[str]:
        # BuildTools accepts the same released Minecraft revisions as Vanilla.
        return VanillaProvider(self._cache).list_versions()

    def get_download(self, version: str) -> DownloadInfo:
        return DownloadInfo(url=self._BUILD_TOOLS_URL, filename="BuildTools.jar", install_kind=self.name, minecraft_version=version)


class FabricProvider:
    _GAME_URL = "https://meta.fabricmc.net/v2/versions/game"
    _LOADER_URL = "https://meta.fabricmc.net/v2/versions/loader/{version}"

    def __init__(self, cache: _TTLCache): self._cache = cache

    def list_versions(self) -> list[str]:
        cached = self._cache.get("fabric:versions")
        if cached is not None: return cached
        versions = [item["version"] for item in _get_json(self._GAME_URL) if item.get("stable")]
        self._cache.set("fabric:versions", versions)
        return versions

    def get_download(self, version: str) -> DownloadInfo:
        loaders = _get_json(self._LOADER_URL.format(version=version))
        stable = next((item for item in loaders if item.get("loader", {}).get("stable")), None)
        if not stable: raise CatalogError(f"Fabric no tiene un loader estable para {version}")
        loader, installer = stable["loader"]["version"], stable["installer"]["version"]
        url = f"https://meta.fabricmc.net/v2/versions/loader/{version}/{loader}/{installer}/server/jar"
        return DownloadInfo(url=url, filename="fabric-server-launch.jar", minecraft_version=version)


class MavenInstallerProvider:
    def __init__(self, cache: _TTLCache, server_type: str, metadata_url: str, base_url: str):
        self._cache, self.name, self._metadata_url, self._base_url = cache, server_type, metadata_url, base_url

    def list_versions(self) -> list[str]:
        import xml.etree.ElementTree as ET
        cached = self._cache.get(f"{self.name}:versions")
        if cached is not None: return cached
        try:
            response = requests.get(self._metadata_url, headers={"User-Agent": _USER_AGENT}, timeout=_REQUEST_TIMEOUT)
            response.raise_for_status()
            root = ET.fromstring(response.text)
            versions = [node.text for node in root.findall(".//version") if node.text]
        except (requests.RequestException, ET.ParseError) as exc:
            raise CatalogError(f"No se pudo consultar el catalogo de {self.name}: {exc}") from exc
        self._cache.set(f"{self.name}:versions", list(reversed(versions)))
        return list(reversed(versions))

    def get_download(self, version: str) -> DownloadInfo:
        mc_version = version.split("-", 1)[0] if self.name == "forge" else f"1.{version.split('.', 1)[0]}"
        url = f"{self._base_url}/{version}/{self.name}-{version}-installer.jar"
        return DownloadInfo(url=url, filename=f"{self.name}-installer.jar", install_kind="installer", minecraft_version=mc_version)


class CatalogService:
    def __init__(self, ttl_seconds: float = _CACHE_TTL_SECONDS):
        cache = _TTLCache(ttl_seconds)
        self._providers = {
            "vanilla": VanillaProvider(cache),
            "paper": PaperProvider(cache),
            "purpur": PurpurProvider(cache),
            "spigot": BuildToolsProvider(cache, "spigot"),
            "bukkit": BuildToolsProvider(cache, "bukkit"),
            "fabric": FabricProvider(cache),
            "forge": MavenInstallerProvider(cache, "forge", "https://maven.minecraftforge.net/net/minecraftforge/forge/maven-metadata.xml", "https://maven.minecraftforge.net/net/minecraftforge/forge"),
            "neoforge": MavenInstallerProvider(cache, "neoforge", "https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml", "https://maven.neoforged.net/releases/net/neoforged/neoforge"),
        }

    @property
    def automated_types(self) -> list[str]:
        return list(self._providers)

    def list_versions(self, server_type: str) -> list[str]:
        return self._provider(server_type).list_versions()

    def get_download(self, server_type: str, version: str) -> DownloadInfo:
        return self._provider(server_type).get_download(version)

    def _provider(self, server_type: str):
        provider = self._providers.get(server_type)
        if provider is None:
            raise CatalogError(
                f"'{server_type}' no tiene instalacion automatica; usa el gestor de archivos para subir un jar (custom)."
            )
        return provider

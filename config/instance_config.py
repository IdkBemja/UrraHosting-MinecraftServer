"""Shared, dependency-free validation for the per-instance .env contract.

This module is imported by the dashboard (Flask app) and invoked as a CLI by
docker-entrypoint.sh before the Minecraft server starts. It intentionally has
zero third-party dependencies so it can run unmodified inside the minimal
Minecraft server image (which only ships python3 stdlib).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Mapping

_WEAK_SECRETS = {
    "",
    "password123",
    "change_this_rcon_password",
    "change_this_secret",
    "admin",
    "changeme",
    "secreto-unico",
    "secreto-largo-aleatorio",
    "cambia-esta-contrasena-unica",
    "cambia-este-secreto-largo-y-aleatorio",
    "idk2021_",
}

_BOOL_TRUE = {"true", "1", "yes", "on"}
_BOOL_FALSE = {"false", "0", "no", "off"}

_SERVER_TYPES = {"vanilla", "paper", "purpur", "spigot", "bukkit", "fabric", "forge", "neoforge", "custom"}
_DIFFICULTIES = {"peaceful", "easy", "normal", "hard"}
_GAMEMODES = {"survival", "creative", "adventure", "spectator"}
_JAVA_VERSIONS = {"auto", "8", "16", "17", "21", "25"}

_VERSION_RE = re.compile(r"^\d+\.\d+(\.\d+)?$")
_MEMORY_RE = re.compile(r"^\d+[KMG]$")
_JAR_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+\.jar$")
_LEVEL_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_MOTD_MAX_LEN = 200


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


@dataclass
class InstanceConfig:
    instance_id: str
    data_dir: str
    server_port: int
    dashboard_port: int
    eula: bool
    server_type: str
    minecraft_version: str
    server_jar: str
    java_version: str
    max_players: int
    motd: str
    online_mode: bool
    difficulty: str
    gamemode: str
    level_name: str
    rcon_password: str
    app_user: str
    app_password: str
    app_secret: str
    session_cookie_secure: bool
    debug: bool
    max_upload_mb: int
    server_cpu_limit: float
    server_cpu_reservation: float
    server_memory_limit: str
    server_memory_reservation: str
    server_storage_limit_gb: int
    dashboard_cpu_limit: float
    dashboard_memory_limit: str


def _get(env: Mapping[str, str], key: str, default: str | None = None) -> str:
    value = env.get(key)
    if value is None or value == "":
        return default if default is not None else ""
    return value


def _parse_bool(value: str, result: ValidationResult, key: str, *, default: bool) -> bool:
    if value == "":
        return default
    lowered = value.strip().lower()
    if lowered in _BOOL_TRUE:
        return True
    if lowered in _BOOL_FALSE:
        return False
    result.error(f"{key}: valor booleano invalido '{value}' (usa true/false)")
    return default


def _parse_int(value: str, result: ValidationResult, key: str, *, min_value: int | None = None, max_value: int | None = None) -> int | None:
    try:
        parsed = int(value)
    except ValueError:
        result.error(f"{key}: '{value}' no es un entero valido")
        return None
    if min_value is not None and parsed < min_value:
        result.error(f"{key}: debe ser >= {min_value} (recibido {parsed})")
        return None
    if max_value is not None and parsed > max_value:
        result.error(f"{key}: debe ser <= {max_value} (recibido {parsed})")
        return None
    return parsed


def _parse_float(value: str, result: ValidationResult, key: str, *, min_value: float = 0.0) -> float | None:
    try:
        parsed = float(value)
    except ValueError:
        result.error(f"{key}: '{value}' no es un numero valido")
        return None
    if parsed < min_value:
        result.error(f"{key}: debe ser >= {min_value} (recibido {parsed})")
        return None
    return parsed


def _check_secret(value: str, result: ValidationResult, key: str, *, min_length: int) -> None:
    if len(value) < min_length:
        result.error(f"{key}: debe tener al menos {min_length} caracteres")
        return
    if value.strip().lower() in _WEAK_SECRETS:
        result.error(f"{key}: usa un valor por defecto/inseguro conocido, cambialo")


def _check_relative_jar_path(value: str, result: ValidationResult, key: str) -> None:
    if not value:
        result.error(f"{key}: no puede estar vacio")
        return
    normalized = value.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        result.error(f"{key}: debe ser una ruta relativa dentro de {{DATA_DIR}}/server, no absoluta")
        return
    if ".." in normalized.split("/"):
        result.error(f"{key}: no puede contener '..' (traversal)")
        return
    if not _JAR_NAME_RE.match(normalized.split("/")[-1]):
        result.error(f"{key}: '{value}' no parece un nombre de archivo .jar valido")


def validate(env: Mapping[str, str]) -> ValidationResult:
    result = ValidationResult()

    instance_id = _get(env, "INSTANCE_ID")
    try:
        uuid.UUID(instance_id)
    except (ValueError, AttributeError):
        result.error(f"INSTANCE_ID: '{instance_id}' no es un UUID valido")

    data_dir = _get(env, "DATA_DIR")
    if not data_dir:
        result.error("DATA_DIR: no puede estar vacio")
    elif "\x00" in data_dir:
        result.error("DATA_DIR: contiene caracteres invalidos")

    server_port = _parse_int(_get(env, "SERVER_PORT"), result, "SERVER_PORT", min_value=1, max_value=65535)
    dashboard_port = _parse_int(_get(env, "DASHBOARD_PORT"), result, "DASHBOARD_PORT", min_value=1, max_value=65535)
    if server_port is not None and dashboard_port is not None and server_port == dashboard_port:
        result.error("SERVER_PORT y DASHBOARD_PORT no pueden ser el mismo puerto")

    eula = _parse_bool(_get(env, "EULA", "false"), result, "EULA", default=False)
    if not eula:
        result.error("EULA: debe ser true para poder iniciar el servidor (acepta el EULA de Mojang)")

    server_type = _get(env, "SERVER_TYPE", "paper").lower()
    if server_type not in _SERVER_TYPES:
        result.error(f"SERVER_TYPE: '{server_type}' invalido, debe ser uno de {sorted(_SERVER_TYPES)}")

    minecraft_version = _get(env, "MINECRAFT_VERSION")
    if not _VERSION_RE.match(minecraft_version):
        result.error(f"MINECRAFT_VERSION: '{minecraft_version}' no tiene el formato X.Y[.Z]")

    server_jar = _get(env, "SERVER_JAR", "server.jar")
    _check_relative_jar_path(server_jar, result, "SERVER_JAR")

    java_version = _get(env, "JAVA_VERSION", "auto").lower()
    if java_version not in _JAVA_VERSIONS:
        result.error(f"JAVA_VERSION: '{java_version}' invalido, debe ser uno de {sorted(_JAVA_VERSIONS)}")

    max_players = _parse_int(_get(env, "MAX_PLAYERS", "20"), result, "MAX_PLAYERS", min_value=1, max_value=100000)

    motd = _get(env, "MOTD", "Servidor Minecraft")
    if len(motd) > _MOTD_MAX_LEN:
        result.error(f"MOTD: demasiado largo (max {_MOTD_MAX_LEN} caracteres)")

    online_mode = _parse_bool(_get(env, "ONLINE_MODE", "true"), result, "ONLINE_MODE", default=True)

    difficulty = _get(env, "DIFFICULTY", "easy").lower()
    if difficulty not in _DIFFICULTIES:
        result.error(f"DIFFICULTY: '{difficulty}' invalido, debe ser uno de {sorted(_DIFFICULTIES)}")

    gamemode = _get(env, "GAMEMODE", "survival").lower()
    if gamemode not in _GAMEMODES:
        result.error(f"GAMEMODE: '{gamemode}' invalido, debe ser uno de {sorted(_GAMEMODES)}")

    level_name = _get(env, "LEVEL_NAME", "world")
    if not _LEVEL_NAME_RE.match(level_name):
        result.error(f"LEVEL_NAME: '{level_name}' contiene caracteres no permitidos o rutas")

    rcon_password = _get(env, "RCON_PASSWORD")
    _check_secret(rcon_password, result, "RCON_PASSWORD", min_length=8)

    app_user = _get(env, "APP_USER")
    if not app_user:
        result.error("APP_USER: no puede estar vacio")

    app_password = _get(env, "APP_PASSWORD")
    _check_secret(app_password, result, "APP_PASSWORD", min_length=8)
    if app_user and app_password and app_user.lower() == app_password.lower():
        result.error("APP_PASSWORD: no puede ser igual a APP_USER")

    app_secret = _get(env, "APP_SECRET")
    _check_secret(app_secret, result, "APP_SECRET", min_length=32)

    session_cookie_secure = _parse_bool(_get(env, "SESSION_COOKIE_SECURE", "true"), result, "SESSION_COOKIE_SECURE", default=True)
    debug = _parse_bool(_get(env, "DEBUG", "false"), result, "DEBUG", default=False)
    if debug:
        result.warn("DEBUG=true: no uses esto en produccion, expone el debugger interactivo de Flask")
    if debug and session_cookie_secure:
        result.warn("DEBUG=true junto a SESSION_COOKIE_SECURE=true puede impedir el login en http local (sin TLS)")

    max_upload_mb = _parse_int(_get(env, "MAX_UPLOAD_MB", "1024"), result, "MAX_UPLOAD_MB", min_value=1, max_value=20000)

    server_cpu_limit = _parse_float(_get(env, "SERVER_CPU_LIMIT", "2.0"), result, "SERVER_CPU_LIMIT", min_value=0.1)
    server_cpu_reservation = _parse_float(_get(env, "SERVER_CPU_RESERVATION", "0.5"), result, "SERVER_CPU_RESERVATION", min_value=0.0)
    if server_cpu_limit is not None and server_cpu_reservation is not None and server_cpu_reservation > server_cpu_limit:
        result.error("SERVER_CPU_RESERVATION no puede ser mayor que SERVER_CPU_LIMIT")

    server_memory_limit = _get(env, "SERVER_MEMORY_LIMIT", "8G")
    server_memory_reservation = _get(env, "SERVER_MEMORY_RESERVATION", "2G")
    if not _MEMORY_RE.match(server_memory_limit):
        result.error(f"SERVER_MEMORY_LIMIT: '{server_memory_limit}' invalido (formato: numero + K/M/G, ej. 8G)")
    if not _MEMORY_RE.match(server_memory_reservation):
        result.error(f"SERVER_MEMORY_RESERVATION: '{server_memory_reservation}' invalido (formato: numero + K/M/G)")
    if _MEMORY_RE.match(server_memory_limit) and _MEMORY_RE.match(server_memory_reservation):
        if _memory_to_bytes(server_memory_reservation) > _memory_to_bytes(server_memory_limit):
            result.error("SERVER_MEMORY_RESERVATION no puede ser mayor que SERVER_MEMORY_LIMIT")

    server_storage_limit_gb = _parse_int(_get(env, "SERVER_STORAGE_LIMIT_GB", "30"), result, "SERVER_STORAGE_LIMIT_GB", min_value=1, max_value=100000)

    dashboard_cpu_limit = _parse_float(_get(env, "DASHBOARD_CPU_LIMIT", "0.5"), result, "DASHBOARD_CPU_LIMIT", min_value=0.05)
    dashboard_memory_limit = _get(env, "DASHBOARD_MEMORY_LIMIT", "256M")
    if not _MEMORY_RE.match(dashboard_memory_limit):
        result.error(f"DASHBOARD_MEMORY_LIMIT: '{dashboard_memory_limit}' invalido (formato: numero + K/M/G)")

    return result


def _memory_to_bytes(value: str) -> int:
    unit = value[-1]
    number = int(value[:-1])
    multiplier = {"K": 1024, "M": 1024**2, "G": 1024**3}[unit]
    return number * multiplier


def load_from_environ(env: Mapping[str, str]) -> tuple[InstanceConfig | None, ValidationResult]:
    """Validate env and, if valid, build a typed InstanceConfig.

    Returns (None, result) when validation fails; callers must check
    result.ok before using the config.
    """
    result = validate(env)
    if not result.ok:
        return None, result

    config = InstanceConfig(
        instance_id=_get(env, "INSTANCE_ID"),
        data_dir=_get(env, "DATA_DIR"),
        server_port=int(_get(env, "SERVER_PORT")),
        dashboard_port=int(_get(env, "DASHBOARD_PORT")),
        eula=_get(env, "EULA", "false").strip().lower() in _BOOL_TRUE,
        server_type=_get(env, "SERVER_TYPE", "paper").lower(),
        minecraft_version=_get(env, "MINECRAFT_VERSION"),
        server_jar=_get(env, "SERVER_JAR", "server.jar"),
        java_version=_get(env, "JAVA_VERSION", "auto").lower(),
        max_players=int(_get(env, "MAX_PLAYERS", "20")),
        motd=_get(env, "MOTD", "Servidor Minecraft"),
        online_mode=_get(env, "ONLINE_MODE", "true").strip().lower() in _BOOL_TRUE,
        difficulty=_get(env, "DIFFICULTY", "easy").lower(),
        gamemode=_get(env, "GAMEMODE", "survival").lower(),
        level_name=_get(env, "LEVEL_NAME", "world"),
        rcon_password=_get(env, "RCON_PASSWORD"),
        app_user=_get(env, "APP_USER"),
        app_password=_get(env, "APP_PASSWORD"),
        app_secret=_get(env, "APP_SECRET"),
        session_cookie_secure=_get(env, "SESSION_COOKIE_SECURE", "true").strip().lower() in _BOOL_TRUE,
        debug=_get(env, "DEBUG", "false").strip().lower() in _BOOL_TRUE,
        max_upload_mb=int(_get(env, "MAX_UPLOAD_MB", "1024")),
        server_cpu_limit=float(_get(env, "SERVER_CPU_LIMIT", "2.0")),
        server_cpu_reservation=float(_get(env, "SERVER_CPU_RESERVATION", "0.5")),
        server_memory_limit=_get(env, "SERVER_MEMORY_LIMIT", "8G"),
        server_memory_reservation=_get(env, "SERVER_MEMORY_RESERVATION", "2G"),
        server_storage_limit_gb=int(_get(env, "SERVER_STORAGE_LIMIT_GB", "30")),
        dashboard_cpu_limit=float(_get(env, "DASHBOARD_CPU_LIMIT", "0.5")),
        dashboard_memory_limit=_get(env, "DASHBOARD_MEMORY_LIMIT", "256M"),
    )
    return config, result

import uuid

import pytest

from config.instance_config import load_from_environ, validate


def base_env(**overrides: str) -> dict:
    env = {
        "INSTANCE_ID": str(uuid.uuid4()),
        "DATA_DIR": "./instances/test",
        "SERVER_PORT": "25565",
        "DASHBOARD_PORT": "5230",
        "EULA": "true",
        "SERVER_TYPE": "paper",
        "MINECRAFT_VERSION": "1.21.1",
        "SERVER_JAR": "server.jar",
        "JAVA_VERSION": "auto",
        "MAX_PLAYERS": "20",
        "MOTD": "Servidor Minecraft",
        "ONLINE_MODE": "true",
        "DIFFICULTY": "easy",
        "GAMEMODE": "survival",
        "LEVEL_NAME": "world",
        "RCON_PASSWORD": "un-rcon-password-largo",
        "APP_USER": "admin",
        "APP_PASSWORD": "un-app-password-largo",
        "APP_SECRET": "a" * 40,
        "SESSION_COOKIE_SECURE": "true",
        "DEBUG": "false",
        "MAX_UPLOAD_MB": "1024",
        "SERVER_CPU_LIMIT": "2.0",
        "SERVER_CPU_RESERVATION": "0.5",
        "SERVER_MEMORY_LIMIT": "8G",
        "SERVER_MEMORY_RESERVATION": "2G",
        "SERVER_STORAGE_LIMIT_GB": "30",
        "DASHBOARD_CPU_LIMIT": "0.5",
        "DASHBOARD_MEMORY_LIMIT": "256M",
    }
    env.update(overrides)
    return env


def test_valid_env_passes():
    result = validate(base_env())
    assert result.ok, result.errors


def test_load_from_environ_returns_typed_config():
    config, result = load_from_environ(base_env())
    assert result.ok
    assert config is not None
    assert config.server_port == 25565
    assert config.dashboard_port == 5230
    assert config.eula is True


def test_invalid_instance_id_rejected():
    result = validate(base_env(INSTANCE_ID="not-a-uuid"))
    assert not result.ok
    assert any("INSTANCE_ID" in e for e in result.errors)


def test_missing_data_dir_rejected():
    result = validate(base_env(DATA_DIR=""))
    assert not result.ok
    assert any("DATA_DIR" in e for e in result.errors)


def test_same_ports_rejected():
    result = validate(base_env(SERVER_PORT="25565", DASHBOARD_PORT="25565"))
    assert not result.ok
    assert any("mismo puerto" in e for e in result.errors)


def test_port_out_of_range_rejected():
    result = validate(base_env(SERVER_PORT="70000"))
    assert not result.ok


def test_eula_false_rejected():
    result = validate(base_env(EULA="false"))
    assert not result.ok
    assert any("EULA" in e for e in result.errors)


def test_invalid_server_type_rejected():
    result = validate(base_env(SERVER_TYPE="not-a-server"))
    assert not result.ok


@pytest.mark.parametrize("server_type", ["vanilla", "paper", "purpur", "custom"])
def test_valid_server_types_accepted(server_type):
    result = validate(base_env(SERVER_TYPE=server_type))
    assert result.ok, result.errors


def test_invalid_minecraft_version_rejected():
    result = validate(base_env(MINECRAFT_VERSION="not-a-version"))
    assert not result.ok


def test_absolute_server_jar_rejected():
    result = validate(base_env(SERVER_JAR="/etc/passwd"))
    assert not result.ok
    assert any("SERVER_JAR" in e for e in result.errors)


def test_windows_absolute_server_jar_rejected():
    result = validate(base_env(SERVER_JAR="C:\\Windows\\evil.jar"))
    assert not result.ok


def test_traversal_server_jar_rejected():
    result = validate(base_env(SERVER_JAR="../../etc/passwd.jar"))
    assert not result.ok
    assert any("traversal" in e for e in result.errors)


def test_non_jar_server_jar_rejected():
    result = validate(base_env(SERVER_JAR="server.exe"))
    assert not result.ok


def test_invalid_java_version_rejected():
    result = validate(base_env(JAVA_VERSION="11"))
    assert not result.ok


def test_invalid_difficulty_rejected():
    result = validate(base_env(DIFFICULTY="impossible"))
    assert not result.ok


def test_invalid_gamemode_rejected():
    result = validate(base_env(GAMEMODE="godmode"))
    assert not result.ok


def test_level_name_traversal_rejected():
    result = validate(base_env(LEVEL_NAME="../world"))
    assert not result.ok


def test_weak_rcon_password_rejected():
    result = validate(base_env(RCON_PASSWORD="password123"))
    assert not result.ok
    assert any("RCON_PASSWORD" in e for e in result.errors)


def test_short_rcon_password_rejected():
    result = validate(base_env(RCON_PASSWORD="short"))
    assert not result.ok


def test_app_password_equal_user_rejected():
    result = validate(base_env(APP_USER="admin", APP_PASSWORD="Admin"))
    assert not result.ok
    assert any("APP_PASSWORD" in e for e in result.errors)


def test_weak_app_secret_rejected():
    result = validate(base_env(APP_SECRET="change_this_secret"))
    assert not result.ok


def test_short_app_secret_rejected():
    result = validate(base_env(APP_SECRET="short"))
    assert not result.ok


def test_debug_true_warns_but_does_not_fail():
    result = validate(base_env(DEBUG="true"))
    assert result.ok
    assert any("DEBUG" in w for w in result.warnings)


def test_cpu_reservation_above_limit_rejected():
    result = validate(base_env(SERVER_CPU_LIMIT="1.0", SERVER_CPU_RESERVATION="2.0"))
    assert not result.ok


def test_memory_reservation_above_limit_rejected():
    result = validate(base_env(SERVER_MEMORY_LIMIT="2G", SERVER_MEMORY_RESERVATION="8G"))
    assert not result.ok


def test_invalid_memory_format_rejected():
    result = validate(base_env(SERVER_MEMORY_LIMIT="8GB"))
    assert not result.ok


def test_invalid_bool_rejected():
    result = validate(base_env(ONLINE_MODE="maybe"))
    assert not result.ok

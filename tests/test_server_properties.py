from pathlib import Path

from config.server_properties import upsert_properties


def test_creates_file_when_missing(tmp_path: Path):
    target = tmp_path / "server.properties"
    upsert_properties(target, {"server-port": "25565", "motd": "Hola"})

    content = target.read_text(encoding="utf-8")
    assert "server-port=25565" in content
    assert "motd=Hola" in content


def test_preserves_unmanaged_keys_and_comments(tmp_path: Path):
    target = tmp_path / "server.properties"
    target.write_text(
        "#Minecraft server properties\n"
        "spawn-protection=16\n"
        "server-port=25565\n"
        "\n"
        "view-distance=10\n",
        encoding="utf-8",
    )

    upsert_properties(target, {"server-port": "26656"})

    lines = target.read_text(encoding="utf-8").splitlines()
    assert "#Minecraft server properties" in lines
    assert "spawn-protection=16" in lines
    assert "server-port=26656" in lines
    assert "view-distance=10" in lines
    assert "" in lines


def test_appends_managed_key_not_previously_present(tmp_path: Path):
    target = tmp_path / "server.properties"
    target.write_text("server-port=25565\n", encoding="utf-8")

    upsert_properties(target, {"server-port": "25565", "motd": "Nuevo mensaje"})

    lines = target.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "server-port=25565"
    assert "motd=Nuevo mensaje" in lines


def test_values_with_equals_sign_round_trip(tmp_path: Path):
    target = tmp_path / "server.properties"
    upsert_properties(target, {"motd": "a=b=c"})

    content = target.read_text(encoding="utf-8")
    assert "motd=a=b=c" in content


def test_idempotent_second_call_does_not_duplicate_keys(tmp_path: Path):
    target = tmp_path / "server.properties"
    upsert_properties(target, {"server-port": "25565"})
    upsert_properties(target, {"server-port": "26656"})

    lines = target.read_text(encoding="utf-8").splitlines()
    assert lines.count("server-port=26656") == 1
    assert not any(line.startswith("server-port=25565") for line in lines)

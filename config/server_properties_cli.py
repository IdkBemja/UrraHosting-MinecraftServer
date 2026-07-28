"""CLI used by docker-entrypoint.sh to write the managed subset of
server.properties from the instance's environment variables.

Usage: python3 -m config.server_properties_cli /minecraft/server/server.properties

Never prints RCON_PASSWORD or any other secret value; only a key count.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Callable, Mapping

from .server_properties import upsert_properties

_MANAGED: dict[str, Callable[[Mapping[str, str]], str]] = {
    "server-port": lambda env: env.get("SERVER_PORT", "25565"),
    "motd": lambda env: env.get("MOTD", "Servidor Minecraft"),
    "difficulty": lambda env: env.get("DIFFICULTY", "easy"),
    "gamemode": lambda env: env.get("GAMEMODE", "survival"),
    "max-players": lambda env: env.get("MAX_PLAYERS", "20"),
    "online-mode": lambda env: env.get("ONLINE_MODE", "true"),
    "level-name": lambda env: env.get("LEVEL_NAME", "world"),
    "enable-rcon": lambda _env: "true",
    "rcon.port": lambda env: env.get("RCON_PORT", "25575"),
    "rcon.password": lambda env: env.get("RCON_PASSWORD", ""),
}


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("uso: server_properties_cli <ruta server.properties>", file=sys.stderr)
        return 2

    path = Path(argv[0])
    values = {key: getter(os.environ) for key, getter in _MANAGED.items()}
    upsert_properties(path, values)
    print(f"[config] server.properties actualizado ({len(values)} claves gestionadas)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

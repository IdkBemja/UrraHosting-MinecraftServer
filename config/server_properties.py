"""Allowlisted, non-destructive upsert of server.properties.

Only the managed keys passed in `values` are ever touched. Any other line
(comments, blank lines, keys Minecraft itself writes on first boot, plugin
config keys some server jars piggyback into this file, etc.) is preserved
verbatim and in its original position. Managed keys not yet present are
appended at the end.
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping


def upsert_properties(path: Path, values: Mapping[str, str]) -> None:
    existing_lines: list[str] = []
    if path.exists():
        existing_lines = path.read_text(encoding="utf-8").splitlines()

    seen_keys: set[str] = set()
    output_lines: list[str] = []

    for line in existing_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            output_lines.append(line)
            continue

        key = stripped.split("=", 1)[0].strip()
        if key in values:
            output_lines.append(f"{key}={values[key]}")
            seen_keys.add(key)
        else:
            output_lines.append(line)

    for key, value in values.items():
        if key not in seen_keys:
            output_lines.append(f"{key}={value}")

    path.write_text("\n".join(output_lines) + "\n", encoding="utf-8")

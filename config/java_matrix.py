"""Minecraft version -> required Java runtime matrix.

Matrix (per plan.md), used when JAVA_VERSION=auto:
  Java 8  : up to 1.16.5
  Java 16 : 1.17.x
  Java 17 : 1.18 - 1.20.4
  Java 21 : 1.20.5 and newer (best-known default; see caveat below)

Caveat: this matrix reflects the mapping documented in plan.md at the time
it was written. Minecraft/server-software Java requirements keep moving
(a real jar was observed in this repo requiring Java 25, class file version
69, newer than anything plan.md's matrix anticipated) and this module has
no live source of truth to detect that automatically. For that reason an
explicit JAVA_VERSION override is never blocked when it differs from what
the matrix would have picked for JAVA_VERSION=auto - it is honored, with a
warning, exactly as plan.md specifies ("permitira override advertido").
Only a JAVA_VERSION value outside SUPPORTED_JAVA_VERSIONS (i.e. a runtime
this image doesn't actually ship) is rejected.
"""

from __future__ import annotations

SUPPORTED_JAVA_VERSIONS = ("8", "16", "17", "21", "25")


class UnsupportedJavaError(ValueError):
    pass


def _parse_version(version: str) -> tuple[int, ...]:
    parts = version.split(".")
    return tuple(int(p) for p in parts)


def _pad(version: tuple[int, ...], length: int = 3) -> tuple[int, ...]:
    return version + (0,) * (length - len(version))


def required_java_version(minecraft_version: str) -> str:
    parsed = _pad(_parse_version(minecraft_version))

    if parsed < (1, 17, 0):
        return "8"
    if parsed < (1, 18, 0):
        return "16"
    if parsed < (1, 20, 5):
        return "17"
    return "21"


def resolve(minecraft_version: str, java_version: str) -> tuple[str, str | None]:
    """Returns (resolved_java_version, warning_or_None)."""
    required = required_java_version(minecraft_version)

    if java_version == "auto":
        return required, None

    if java_version not in SUPPORTED_JAVA_VERSIONS:
        raise UnsupportedJavaError(
            f"JAVA_VERSION={java_version} no esta entre los runtimes que incluye esta imagen "
            f"({', '.join(SUPPORTED_JAVA_VERSIONS)})."
        )

    if java_version != required:
        warning = (
            f"JAVA_VERSION={java_version} fue forzado; segun la matriz conocida, Minecraft "
            f"{minecraft_version} esperaria Java {required}. Continuando con el valor forzado."
        )
        return java_version, warning

    return java_version, None

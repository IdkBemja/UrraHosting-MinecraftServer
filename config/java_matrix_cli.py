"""CLI used by docker-entrypoint.sh: prints the resolved Java major version
(8/16/17/21) to stdout on success, or an error to stderr and exit 1.

Usage: python3 -m config.java_matrix_cli "$MINECRAFT_VERSION" "$JAVA_VERSION"
"""

from __future__ import annotations

import sys

from .java_matrix import UnsupportedJavaError, resolve


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("uso: java_matrix_cli <minecraft_version> <java_version>", file=sys.stderr)
        return 2

    minecraft_version, java_version = argv
    try:
        resolved, warning = resolve(minecraft_version, java_version)
    except (UnsupportedJavaError, ValueError) as exc:
        print(f"[java] {exc}", file=sys.stderr)
        return 1

    if warning:
        print(f"[java][warn] {warning}", file=sys.stderr)

    print(resolved)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

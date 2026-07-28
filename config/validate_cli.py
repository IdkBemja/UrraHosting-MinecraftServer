"""CLI entry point used by docker-entrypoint.sh to validate the instance env.

Usage: python3 -m config.validate_cli
Reads os.environ, prints errors/warnings to stderr, exits 0 if valid else 1.
Never prints secret values themselves, only which keys are invalid.
"""

from __future__ import annotations

import os
import sys

from .instance_config import validate


def main() -> int:
    result = validate(os.environ)

    for warning in result.warnings:
        print(f"[config][warn] {warning}", file=sys.stderr)

    if not result.ok:
        for error in result.errors:
            print(f"[config][error] {error}", file=sys.stderr)
        print(f"[config] {len(result.errors)} error(es) de configuracion, abortando arranque", file=sys.stderr)
        return 1

    print("[config] configuracion valida", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env bash
set -euo pipefail
if [[ $# -eq 0 ]]; then
  echo "Uso: ./mc-cmd.sh <comando minecraft>"
  exit 1
fi
docker compose exec minecraft /minecraft/server/rcon-wrapper.sh "$@"
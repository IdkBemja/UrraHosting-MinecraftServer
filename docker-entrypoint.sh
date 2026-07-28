#!/bin/bash
set -euo pipefail

export PYTHONPATH="/opt/urrahosting${PYTHONPATH:+:$PYTHONPATH}"

SERVER_DIR="/minecraft/server"
RUNTIME_UID=10000
RUNTIME_GROUP="minecraft"
RCON_PORT="${RCON_PORT:-25575}"

log() {
  echo "[entrypoint] $*"
}

log "Validando configuracion de la instancia..."
if ! python3 -m config.validate_cli; then
  log "Configuracion invalida, abortando arranque (revisa los errores anteriores, nunca se listan valores de secretos)."
  exit 1
fi

RESOLVED_JAVA_VERSION="$(python3 -m config.java_matrix_cli "${MINECRAFT_VERSION}" "${JAVA_VERSION:-auto}")" || {
  log "No se pudo resolver el runtime de Java requerido, abortando."
  exit 1
}
JAVA_BIN="/opt/java/${RESOLVED_JAVA_VERSION}/bin/java"
if [[ ! -x "$JAVA_BIN" ]]; then
  log "Runtime Java ${RESOLVED_JAVA_VERSION} no esta disponible en esta imagen."
  exit 1
fi
log "Runtime seleccionado: Java ${RESOLVED_JAVA_VERSION}"

mkdir -p "$SERVER_DIR/plugins" "$SERVER_DIR/mods"
chown -R "${RUNTIME_UID}:${RUNTIME_GROUP}" "$SERVER_DIR"

cd "$SERVER_DIR"

LAUNCH_MODE="$(python3 -c 'import json; from pathlib import Path; p=Path("installation.json"); print(json.loads(p.read_text()).get("launch_mode", "jar") if p.exists() else "jar")' 2>/dev/null || echo jar)"

# Resolve SERVER_JAR strictly inside SERVER_DIR: reject symlinks or relative
# paths that escape via "..", even though config.validate_cli already
# rejects absolute paths and literal ".." segments at the string level.
SERVER_JAR_REL="${SERVER_JAR:-server.jar}"
RESOLVED_JAR="$(readlink -f -- "$SERVER_DIR/$SERVER_JAR_REL" 2>/dev/null || true)"
if [[ -z "$RESOLVED_JAR" || "$RESOLVED_JAR" != "$SERVER_DIR"/* ]]; then
  log "SERVER_JAR ('$SERVER_JAR_REL') resuelve fuera de $SERVER_DIR, abortando."
  exit 1
fi
if [[ "$LAUNCH_MODE" != "script" && ! -f "$RESOLVED_JAR" ]]; then
  log "No se encontro un jar en $RESOLVED_JAR."
  log "Instala una distribucion (Vanilla/Paper/Purpur) o sube tu propio jar desde el panel antes de iniciar el servidor."
  exit 1
fi

EULA_VALUE="${EULA:-false}"
printf 'eula=%s\n' "$EULA_VALUE" > eula.txt

log "Actualizando server.properties (claves gestionadas unicamente)..."
python3 -m config.server_properties_cli "$SERVER_DIR/server.properties"

chown "${RUNTIME_UID}:${RUNTIME_GROUP}" eula.txt server.properties

# Host-side convenience wrapper for `docker compose exec minecraft ...`
# (used by mc-cmd.sh). RCON itself is never published; this only works from
# inside the container/instance network.
cat > "$SERVER_DIR/rcon-wrapper.sh" <<EOFWRAPPER
#!/bin/bash
exec python3 /usr/local/bin/rcon-client.py -H 127.0.0.1 -p "${RCON_PORT}" -pw "\$RCON_PASSWORD" "\$@"
EOFWRAPPER
chmod +x "$SERVER_DIR/rcon-wrapper.sh"
chown "${RUNTIME_UID}:${RUNTIME_GROUP}" "$SERVER_DIR/rcon-wrapper.sh"

# --- JVM heap sizing -------------------------------------------------------
# Xmx is derived from SERVER_MEMORY_LIMIT (the container's hard memory cap)
# rather than set independently, so it can never exceed what Docker allows
# the container to use. ~75% leaves headroom for off-heap JVM memory
# (metaspace, direct buffers, native libs) so the JVM itself doesn't get
# OOM-killed by the container limit. Xms is set equal to Xmx: Paper/Aikar's
# flags guidance recommends this to avoid heap-resize pauses during play.
memory_to_mb() {
  local value="$1"
  local unit="${value: -1}"
  local number="${value%?}"
  case "$unit" in
    G|g) echo $((number * 1024)) ;;
    M|m) echo "$number" ;;
    K|k) echo $((number / 1024)) ;;
    *) log "SERVER_MEMORY_LIMIT invalido: $value"; exit 1 ;;
  esac
}

MEMORY_LIMIT_MB="$(memory_to_mb "${SERVER_MEMORY_LIMIT:-4G}")"
HEAP_MB=$(( MEMORY_LIMIT_MB * 75 / 100 ))
if (( HEAP_MB < 512 )); then
  HEAP_MB=512
fi

DEFAULT_JAVA_FLAGS="-XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 -XX:+UnlockExperimentalVMOptions -XX:+DisableExplicitGC -XX:+AlwaysPreTouch -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 -XX:G1HeapRegionSize=8M -XX:G1ReservePercent=20 -XX:G1HeapWastePercent=5 -XX:G1MixedGCCountTarget=4 -XX:InitiatingHeapOccupancyPercent=15 -XX:G1MixedGCLiveThresholdPercent=90 -XX:G1RSetUpdatingPauseTimePercent=5 -XX:SurvivorRatio=32 -XX:+PerfDisableSharedMem -XX:MaxTenuringThreshold=1"
JAVA_FLAGS="${JAVA_FLAGS:-$DEFAULT_JAVA_FLAGS}"
read -r -a JVM_FLAG_ARRAY <<< "$JAVA_FLAGS"

log "Iniciando Minecraft (modo: $LAUNCH_MODE, Java: ${RESOLVED_JAVA_VERSION}, heap: ${HEAP_MB}M)"

# --- Graceful shutdown ------------------------------------------------------
# tini is PID 1 (see Dockerfile ENTRYPOINT) and forwards SIGTERM to this
# script. We run java as a background child so the trap below can still ask
# it to save-and-stop via RCON before the container's stop_grace_period
# expires, instead of just SIGKILLing the JVM mid-write.
JAVA_PID=""

graceful_stop() {
  log "Señal de apagado recibida, deteniendo el servidor..."
  if [[ -n "$JAVA_PID" ]] && kill -0 "$JAVA_PID" 2>/dev/null; then
    timeout 5 python3 /usr/local/bin/rcon-client.py -H 127.0.0.1 -p "${RCON_PORT}" -pw "${RCON_PASSWORD}" stop >/dev/null 2>&1 || true
    local waited=0
    while kill -0 "$JAVA_PID" 2>/dev/null && (( waited < 50 )); do
      sleep 1
      waited=$((waited + 1))
    done
    if kill -0 "$JAVA_PID" 2>/dev/null; then
      log "El servidor no se detuvo a tiempo via RCON, forzando cierre."
      kill -TERM "$JAVA_PID" 2>/dev/null || true
    fi
  fi
}
trap graceful_stop TERM INT

if [[ "$LAUNCH_MODE" == "script" ]]; then
  if [[ ! -x "$SERVER_DIR/run.sh" ]]; then
    log "La instalacion modded no contiene run.sh."
    exit 1
  fi
  gosu "${RUNTIME_UID}:${RUNTIME_GROUP}" bash "$SERVER_DIR/run.sh" nogui &
else
  gosu "${RUNTIME_UID}:${RUNTIME_GROUP}" "$JAVA_BIN" "-Xmx${HEAP_MB}M" "-Xms${HEAP_MB}M" "${JVM_FLAG_ARRAY[@]}" -jar "$RESOLVED_JAR" nogui &
fi
JAVA_PID=$!
wait "$JAVA_PID"

from __future__ import annotations

import re
from datetime import datetime, timezone

from flask import Blueprint, Response, current_app, jsonify, request, stream_with_context

from ..services import rcon
from ..services.docker_client import DockerControlError
from .auth import is_authenticated, login_required

bp = Blueprint("console", __name__, url_prefix="/api")

_PLAYERS_RE = re.compile(r"There are\s+(\d+)\s+of a max of\s+(\d+)\s+players online")


def _rcon_execute(command: str, timeout: float = 10.0) -> str:
    config = current_app.config["INSTANCE"]
    return rcon.execute("minecraft", 25575, config.rcon_password, command, timeout=timeout)


def _players_online() -> tuple[int | None, int | None]:
    try:
        output = _rcon_execute("list", timeout=5.0)
    except rcon.RconError:
        return None, None
    match = _PLAYERS_RE.search(output)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2))


def _uptime_seconds(started_at: str) -> int | None:
    if not started_at:
        return None
    try:
        started = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    seconds = int((datetime.now(timezone.utc) - started).total_seconds())
    return max(seconds, 0)


@bp.route("/status")
@login_required
def status():
    docker_client = current_app.config["DOCKER_CLIENT"]
    try:
        state = docker_client.status()
    except DockerControlError as exc:
        return jsonify({"error": str(exc)}), 502

    players_online = players_max = None
    uptime_seconds = None
    if state["running"]:
        players_online, players_max = _players_online()
        uptime_seconds = _uptime_seconds(state["started_at"])

    return jsonify(
        {
            "container": current_app.config["MINECRAFT_CONTAINER_NAME"],
            "running": state["running"],
            "container_status": state["status"],
            "uptime_seconds": uptime_seconds,
            "players_online": players_online,
            "players_max": players_max,
        }
    )


@bp.route("/container", methods=["POST"])
@login_required
def container_action():
    payload = request.get_json(silent=True) or {}
    action = payload.get("action", "")
    docker_client = current_app.config["DOCKER_CLIENT"]

    try:
        if action == "start":
            docker_client.start()
        elif action == "stop":
            docker_client.stop(timeout=60)
        elif action == "restart":
            docker_client.restart(timeout=60)
        else:
            return jsonify({"error": "Accion no valida"}), 400
    except DockerControlError as exc:
        current_app.config["ACTIVITY"].record("container_action_failed", {"action": action, "error": str(exc)})
        return jsonify({"ok": False, "error": str(exc)}), 502

    current_app.config["ACTIVITY"].record("container_action", {"action": action})
    return jsonify({"ok": True})


@bp.route("/command", methods=["POST"])
@login_required
def send_command():
    payload = request.get_json(silent=True) or {}
    command = (payload.get("command") or "").strip()
    if not command:
        return jsonify({"error": "Comando vacio"}), 400

    try:
        output = _rcon_execute(command, timeout=10.0)
    except rcon.RconAuthError:
        return jsonify({"ok": False, "error": "Fallo de autenticacion RCON"}), 502
    except rcon.RconError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502

    current_app.config["ACTIVITY"].record("rcon_command", {"command": command})
    return jsonify({"ok": True, "output": output})


@bp.route("/logs/stream")
def logs_stream():
    if not is_authenticated():
        return Response("event: error\ndata: No autorizado\n\n", status=401, mimetype="text/event-stream")

    docker_client = current_app.config["DOCKER_CLIENT"]

    def generate():
        try:
            for chunk in docker_client.stream_logs(tail=50):
                text = chunk.decode("utf-8", errors="replace")
                for line in text.splitlines():
                    safe_line = line.rstrip()
                    if safe_line:
                        yield f"data: {safe_line}\n\n"
        except DockerControlError as exc:
            yield f"event: error\ndata: {exc}\n\n"

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return Response(stream_with_context(generate()), mimetype="text/event-stream", headers=headers)

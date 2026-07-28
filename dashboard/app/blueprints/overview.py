from __future__ import annotations

import json

from flask import Blueprint, current_app, jsonify, request

from ..services.docker_client import DockerControlError
from .auth import login_required

bp = Blueprint("overview", __name__, url_prefix="/api")


@bp.route("/overview")
@login_required
def overview():
    config = current_app.config["INSTANCE"]
    storage = current_app.config["STORAGE"]
    docker_client = current_app.config["DOCKER_CLIENT"]

    try:
        state = docker_client.status()
    except DockerControlError as exc:
        state = {"status": "unknown", "running": False, "started_at": ""}
        docker_error = str(exc)
    else:
        docker_error = None

    manifest_path = storage.resolve("server", "installation.json")
    installation = None
    if manifest_path.exists():
        try:
            installation = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            installation = None

    usage = {category: storage.usage_bytes(category) for category in storage.categories}
    base_domain = current_app.config["PUBLIC_BASE_DOMAIN"]
    if base_domain:
        connection = {"kind": "domain", "address": f"{config.instance_id}.{base_domain}", "port": config.server_port}
    else:
        forwarded_host = request.headers.get("X-Forwarded-Host", request.host).split(",", 1)[0].strip()
        address = current_app.config["PUBLIC_SERVER_ADDRESS"] or forwarded_host.rsplit(":", 1)[0]
        connection = {"kind": "ip", "address": address, "port": config.server_port}

    return jsonify(
        {
            "instance_id": config.instance_id,
            "server_type": config.server_type,
            "minecraft_version": config.minecraft_version,
            "java_version": config.java_version,
            "server_jar": config.server_jar,
            "running": state["running"],
            "container_status": state["status"],
            "docker_error": docker_error,
            "installation": installation,
            "resources": {
                "server_cpu_limit": config.server_cpu_limit,
                "server_memory_limit": config.server_memory_limit,
                "server_storage_limit_gb": config.server_storage_limit_gb,
                "dashboard_cpu_limit": config.dashboard_cpu_limit,
                "dashboard_memory_limit": config.dashboard_memory_limit,
            },
            "storage": {
                "usage_by_category": usage,
                "usage_bytes": sum(usage.values()),
                "quota_bytes": storage.quota_bytes,
            },
            "connection": connection,
        }
    )


@bp.route("/config")
@login_required
def config_view():
    config = current_app.config["INSTANCE"]
    return jsonify(
        {
            "instance_id": config.instance_id,
            "server_port": config.server_port,
            "dashboard_port": config.dashboard_port,
            "server_type": config.server_type,
            "minecraft_version": config.minecraft_version,
            "java_version": config.java_version,
            "max_players": config.max_players,
            "motd": config.motd,
            "online_mode": config.online_mode,
            "difficulty": config.difficulty,
            "gamemode": config.gamemode,
            "level_name": config.level_name,
            "app_user": config.app_user,
            "max_upload_mb": config.max_upload_mb,
            "session_cookie_secure": config.session_cookie_secure,
            "debug": config.debug,
        }
    )


@bp.route("/activity")
@login_required
def activity():
    activity_log = current_app.config["ACTIVITY"]
    return jsonify({"entries": activity_log.recent(limit=200)})

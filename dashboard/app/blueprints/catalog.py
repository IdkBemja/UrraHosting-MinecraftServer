from __future__ import annotations

import json

from flask import Blueprint, current_app, jsonify, request

from config.java_matrix import UnsupportedJavaError, resolve as resolve_java_version

from ..services.catalog_providers import CatalogError
from ..services.docker_client import DockerControlError
from ..services.installer import InstallError
from .auth import login_required

bp = Blueprint("catalog", __name__, url_prefix="/api/catalog")


@bp.route("/types")
@login_required
def types():
    catalog = current_app.config["CATALOG"]
    return jsonify({"automated": catalog.automated_types, "custom": True})


@bp.route("/<server_type>/versions")
@login_required
def versions(server_type: str):
    catalog = current_app.config["CATALOG"]
    try:
        version_list = catalog.list_versions(server_type)
    except CatalogError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"server_type": server_type, "versions": version_list})


@bp.route("/install", methods=["POST"])
@login_required
def install():
    payload = request.get_json(silent=True) or {}
    server_type = payload.get("server_type", "")
    version = payload.get("version", "")
    restart_after = bool(payload.get("restart", False))

    if not server_type or not version:
        return jsonify({"error": "server_type y version son obligatorios"}), 400

    config = current_app.config["INSTANCE"]
    try:
        download = current_app.config["CATALOG"].get_download(server_type, version)
        resolved_java, java_warning = resolve_java_version(download.minecraft_version or version, config.java_version)
    except (UnsupportedJavaError, CatalogError) as exc:
        return jsonify({"error": str(exc)}), 400

    installer = current_app.config["INSTALLER"]
    try:
        result = installer.install(server_type, version, config.server_jar, resolved_java)
    except (CatalogError, InstallError) as exc:
        current_app.config["ACTIVITY"].record(
            "install_failed", {"server_type": server_type, "version": version, "error": str(exc)}
        )
        return jsonify({"error": str(exc)}), 400

    current_app.config["ACTIVITY"].record("install", {"server_type": server_type, "version": version, "java_version": resolved_java})
    response = {"ok": True, "installation": _installation_to_dict(result), "java_warning": java_warning}

    if restart_after:
        docker_client = current_app.config["DOCKER_CLIENT"]
        try:
            docker_client.restart(timeout=60)
            response["restarted"] = True
        except DockerControlError as exc:
            response["restarted"] = False
            response["restart_error"] = str(exc)

    return jsonify(response)


@bp.route("/installation")
@login_required
def installation():
    storage = current_app.config["STORAGE"]
    manifest_path = storage.resolve("server", "installation.json")
    if not manifest_path.exists():
        return jsonify({"installation": None})
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return jsonify({"installation": None})
    return jsonify({"installation": data})


def _installation_to_dict(result) -> dict:
    return {
        "server_type": result.server_type,
        "version": result.version,
        "url": result.url,
        "checksum": result.checksum,
        "java_version": result.java_version,
        "installed_at": result.installed_at,
        "result": result.result,
    }

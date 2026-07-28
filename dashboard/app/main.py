from __future__ import annotations

import os
from pathlib import Path

from flask import Flask

from config.instance_config import load_from_environ

from .blueprints.auth import bp as auth_bp
from .blueprints.catalog import bp as catalog_bp
from .blueprints.console import bp as console_bp
from .blueprints.dashboard import bp as dashboard_bp
from .blueprints.files import bp as files_bp
from .blueprints.overview import bp as overview_bp
from .extensions import csrf, limiter
from .services.activity import ActivityLog
from .services.catalog_providers import CatalogService
from .services.docker_client import InstanceDockerClient
from .services.installer import Installer
from .services.storage import InstanceStorage
from .services.users import UserStore
from .blueprints.users import bp as users_bp

_DATA_ROOT = Path("/data")


def create_app() -> Flask:
    config, result = load_from_environ(os.environ)
    if config is None:
        raise RuntimeError("Configuracion de instancia invalida: " + "; ".join(result.errors))
    for warning in result.warnings:
        print(f"[dashboard][warn] {warning}")

    app = Flask(__name__, template_folder="templates", static_folder="static")

    app.config["SECRET_KEY"] = config.app_secret
    app.config["APP_USER"] = config.app_user
    app.config["APP_PASSWORD"] = config.app_password
    app.config["INSTANCE"] = config
    app.config["PUBLIC_BASE_DOMAIN"] = os.environ.get("PUBLIC_BASE_DOMAIN", "").strip().strip(".")
    app.config["PUBLIC_SERVER_ADDRESS"] = os.environ.get("PUBLIC_SERVER_ADDRESS", "").strip()

    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = config.session_cookie_secure
    app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 12
    app.config["MAX_CONTENT_LENGTH"] = config.max_upload_mb * 1024 * 1024

    app.config["MINECRAFT_CONTAINER_NAME"] = os.environ.get(
        "MINECRAFT_CONTAINER_NAME", f"{config.instance_id}_minecraft_server"
    )

    csrf.init_app(app)
    limiter.init_app(app)

    storage = InstanceStorage(
        roots={
            "server": _DATA_ROOT / "server",
            "plugins": _DATA_ROOT / "plugins",
            "mods": _DATA_ROOT / "mods",
            "uploads": _DATA_ROOT / "uploads",
            "backups": _DATA_ROOT / "backups",
        },
        max_upload_bytes=app.config["MAX_CONTENT_LENGTH"],
        quota_bytes=config.server_storage_limit_gb * 1024 * 1024 * 1024,
    )
    app.config["STORAGE"] = storage
    app.config["ACTIVITY"] = ActivityLog(_DATA_ROOT / "server" / "activity.log")
    app.config["USERS"] = UserStore(_DATA_ROOT / "panel" / "panel-users.sqlite3", config.app_user, config.app_password)

    app.config["DOCKER_CLIENT"] = InstanceDockerClient(
        docker_host=os.environ["DOCKER_HOST"],
        container_name=app.config["MINECRAFT_CONTAINER_NAME"],
        instance_id=config.instance_id,
    )

    catalog = CatalogService()
    app.config["CATALOG"] = catalog
    app.config["INSTALLER"] = Installer(
        catalog=catalog, server_dir=_DATA_ROOT / "server", max_bytes=app.config["MAX_CONTENT_LENGTH"]
    )

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(console_bp)
    app.register_blueprint(files_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(overview_bp)
    app.register_blueprint(users_bp)

    return app


app = create_app()


if __name__ == "__main__":
    instance = app.config["INSTANCE"]
    app.run(host="0.0.0.0", port=instance.dashboard_port, debug=instance.debug)

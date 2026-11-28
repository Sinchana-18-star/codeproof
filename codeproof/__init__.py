"""CodeProof: source-code originality checks and blockchain copyright records."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from . import ai, db
from .chain import Registry
from .project import MAX_TOTAL_BYTES
from .web import LoginLimiter, bp


def _secret_key(instance: Path) -> str:
    path = instance / "secret_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_path=str(Path(__file__).resolve().parent.parent / "instance"))
    instance = Path(app.instance_path)
    instance.mkdir(parents=True, exist_ok=True)

    public_url = os.environ.get("CODEPROOF_PUBLIC_URL", "")
    app.config.update(
        DATABASE=os.environ.get("CODEPROOF_DATABASE", str(instance / "codeproof.db")),
        # A compressed upload, plus a little room for the rest of the form.
        MAX_CONTENT_LENGTH=MAX_TOTAL_BYTES + 1024 * 1024,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_HTTPONLY=True,
        # Over HTTPS, the session cookie is never sent over plain HTTP.
        SESSION_COOKIE_SECURE=public_url.startswith("https://"),
        SECRET_KEY=os.environ.get("CODEPROOF_SECRET_KEY"),
    )
    app.config.update(config or {})
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = _secret_key(instance)
    if os.environ.get("CODEPROOF_BEHIND_PROXY"):
        # Hosting platforms end HTTPS at their proxy; trust its forwarded headers.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    app.extensions["registry"] = app.config.get("REGISTRY") or Registry()
    app.extensions["login_limiter"] = LoginLimiter()

    db.init_db(app.config["DATABASE"])
    app.teardown_appcontext(db.close_db)
    app.register_blueprint(bp)
    if not app.testing:
        ai.preload()
    return app

"""Application factory."""
import os
import secrets

from flask import Flask, abort, g, jsonify, request, session

from . import auth, community, config, db, maps, pages, sos
from .web import InputError


def _secret_key(folder):
    """Random key created on first run, so no secret is written in the code."""
    path = os.path.join(folder, "secret.key")
    if not os.path.exists(path):
        with open(path, "w") as file:
            file.write(secrets.token_hex(32))
    with open(path) as file:
        return file.read()


def create_app(database=None):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data = os.path.join(root, "data")
    os.makedirs(data, exist_ok=True)
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config.update(DATABASE=database or os.path.join(data, "navcoms.db"),
                      SECRET_KEY=_secret_key(data), SESSION_COOKIE_SAMESITE="Lax",
                      MAX_CONTENT_LENGTH=64 * 1024)
    db.init_app(app)

    @app.before_request
    def load_user_and_check_csrf():
        user_id = session.get("user_id")
        g.user = db.one("SELECT id,name,email,role FROM users WHERE id=?", user_id) if user_id else None
        session.setdefault("csrf", secrets.token_hex(16))
        if request.method != "GET" and request.headers.get("X-CSRF") != session["csrf"]:
            abort(400, "Page expired. Refresh and try again.")

    @app.errorhandler(InputError)
    def bad_input(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(maps.ServiceError)
    def service_down(error):
        return jsonify(error=str(error)), 502

    app.context_processor(lambda: {"codes": config.ALERT_CODES})
    for module in (pages, auth, community, sos, maps):
        app.register_blueprint(module.bp)
    return app

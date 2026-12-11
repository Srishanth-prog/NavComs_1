"""Registration, separate user and admin logins, profile."""
from flask import Blueprint, g, jsonify, redirect, render_template, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import db, web

bp = Blueprint("auth", __name__)


def _password(data, key="password"):
    value = str(data.get(key) or "")
    if not 8 <= len(value) <= 100:
        raise web.InputError("Password must be 8 to 100 characters.")
    return value


def _start_session(user_id):
    csrf = session.get("csrf")
    session.clear()
    session.update(user_id=user_id, csrf=csrf)


@bp.get("/login")
def login():
    return render_template("auth.html", mode="login")


@bp.get("/admin/login")
def admin_login():
    return render_template("auth.html", mode="admin")


@bp.get("/register")
def register():
    return render_template("auth.html", mode="register")


@bp.post("/api/register")
def api_register():
    data = web.body()
    name, address, password = web.text(data, "name", 40), web.email(data), _password(data)
    if db.one("SELECT 1 FROM users WHERE email=?", address):
        raise web.InputError("That email is already registered.")
    _start_session(db.execute("INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                              name, address, generate_password_hash(password), db.now()))
    return jsonify(next="/dashboard")


@bp.post("/api/login")
def api_login():
    data = web.body()
    address = web.email(data)
    web.rate_limit(("login", address), 8, 60)
    role = "admin" if data.get("role") == "admin" else "user"
    user = db.one("SELECT * FROM users WHERE email=? AND role=?", address, role)
    if not user or not check_password_hash(user["password_hash"], str(data.get("password") or "")):
        raise web.InputError("Wrong email or password for this login page.")
    _start_session(user["id"])
    return jsonify(next="/admin" if role == "admin" else "/dashboard")


@bp.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("pages.home"))


@bp.post("/api/profile")
@web.login_required
def update_profile():
    data = web.body()
    db.execute("UPDATE users SET name=? WHERE id=?", web.text(data, "name", 40), g.user["id"])
    return jsonify(ok=True)


@bp.post("/api/password")
@web.login_required
def change_password():
    data = web.body()
    stored = db.one("SELECT password_hash FROM users WHERE id=?", g.user["id"])["password_hash"]
    if not check_password_hash(stored, str(data.get("current") or "")):
        raise web.InputError("Current password is wrong.")
    db.execute("UPDATE users SET password_hash=? WHERE id=?",
               generate_password_hash(_password(data, "new")), g.user["id"])
    return jsonify(ok=True)


@bp.post("/api/admin/users/<int:user_id>/password")
@web.admin_required
def reset_password(user_id):
    """Password reset without an email service: the admin sets a temporary one."""
    password = _password(web.body())
    db.execute("UPDATE users SET password_hash=? WHERE id=? AND role='user'",
               generate_password_hash(password), user_id)
    return jsonify(ok=True)

"""HTML pages. Data is loaded afterwards by JavaScript through the API."""
from flask import Blueprint, g, redirect, render_template

from . import db, web

bp = Blueprint("pages", __name__)


@bp.get("/")
def home():
    return redirect("/dashboard") if g.user else render_template("home.html")


def _page(name):
    def view():
        return render_template(f"{name}.html", page=name)
    bp.add_url_rule(f"/{name}", name, web.login_required(view))


for _name in ("dashboard", "alerts", "sos", "notifications", "profile"):
    _page(_name)


@bp.get("/admin")
@web.admin_required
def admin():
    users = db.query("SELECT id,name,email FROM users WHERE role='user' ORDER BY id")
    return render_template("admin.html", page="admin", users=users)

"""Emergency contacts, SOS incidents and expiring location links.
NavComs never claims to have sent anything: the user sends the email from their own mail app."""
import secrets
from urllib.parse import quote

from flask import Blueprint, abort, g, jsonify, render_template

from . import config, db, web

bp = Blueprint("sos", __name__)


def _contact_fields():
    data = web.body()
    return web.text(data, "name", 40), web.email(data), web.text(data, "phone", 20, required=False)


@bp.get("/api/contacts")
@web.login_required
def contacts():
    return jsonify(db.query("SELECT id,name,email,phone FROM contacts WHERE user_id=?", g.user["id"]))


@bp.post("/api/contacts")
@web.login_required
def add_contact():
    fields = _contact_fields()
    if len(db.query("SELECT 1 FROM contacts WHERE user_id=?", g.user["id"])) >= 5:
        raise web.InputError("You can keep up to 5 contacts.")
    db.execute("INSERT INTO contacts(user_id,name,email,phone) VALUES(?,?,?,?)", g.user["id"], *fields)
    return jsonify(ok=True)


@bp.put("/api/contacts/<int:contact_id>")
@web.login_required
def edit_contact(contact_id):
    db.execute("UPDATE contacts SET name=?,email=?,phone=? WHERE id=? AND user_id=?",
               *_contact_fields(), contact_id, g.user["id"])
    return jsonify(ok=True)


@bp.delete("/api/contacts/<int:contact_id>")
@web.login_required
def delete_contact(contact_id):
    db.execute("DELETE FROM contacts WHERE id=? AND user_id=?", contact_id, g.user["id"])
    return jsonify(ok=True)


def _own_incident(incident_id):
    return db.one("SELECT * FROM incidents WHERE id=? AND user_id=?",
                  incident_id, g.user["id"]) or abort(404)


def _mailto(incident):
    addresses = [c["email"] for c in db.query("SELECT email FROM contacts WHERE user_id=?", g.user["id"])]
    if not addresses:
        return None
    where = "My location could not be determined."
    if incident["lat"] is not None:
        where = (f"My location: https://www.openstreetmap.org/?mlat={incident['lat']}"
                 f"&mlon={incident['lon']}#map=17/{incident['lat']}/{incident['lon']}")
        if incident["is_demo_location"]:
            where = "THIS IS A TEST WITH A DEMO LOCATION.\n" + where
    message = f"{g.user['name']} needs help (NavComs SOS, {incident['created_at']}).\n{where}"
    return (f"mailto:{','.join(quote(a, safe='@') for a in addresses)}"
            f"?subject={quote('SOS - I need help')}&body={quote(message)}")


@bp.get("/api/incidents")
@web.login_required
def incidents():
    rows = db.query("SELECT * FROM incidents WHERE user_id=? ORDER BY id DESC LIMIT 20", g.user["id"])
    for row in rows:
        live = row["share_token"] and row["share_expires_at"] > db.now()
        row["share_path"] = f"/share/{row['share_token']}" if live else None
        row["mailto"] = _mailto(row) if row["status"] == "active" else None
    return jsonify(rows)


@bp.post("/api/incidents")
@web.login_required
def create_incident():
    """SOS must work even without GPS, so the location is optional."""
    data = web.body()
    if data.get("confirm") is not True:
        raise web.InputError("SOS was not confirmed.")
    if db.one("SELECT 1 FROM incidents WHERE user_id=? AND status='active'", g.user["id"]):
        raise web.InputError("You already have an active SOS.")
    lat = lon = token = expires = None
    if data.get("lat") is not None:
        lat, lon = web.coordinate(data, "lat"), web.coordinate(data, "lon")
        token = secrets.token_urlsafe(24)
        expires = db.now(minutes=config.SHARE_LIFETIME_MINUTES)
    incident_id = db.execute(
        "INSERT INTO incidents(user_id,lat,lon,is_demo_location,share_token,share_expires_at,created_at) "
        "VALUES(?,?,?,?,?,?,?)", g.user["id"], lat, lon, int(bool(data.get("demo"))),
        token, expires, db.now())
    db.notify(g.user["id"], "SOS created. Your contacts have NOT been emailed until you press Send.", "/sos")
    return jsonify(id=incident_id)


@bp.post("/api/incidents/<int:incident_id>/<action>")
@web.login_required
def update_incident(incident_id, action):
    _own_incident(incident_id)
    if action in ("resolved", "cancelled"):
        db.execute("UPDATE incidents SET status=?, share_token=NULL WHERE id=?", action, incident_id)
    elif action == "stop-sharing":
        db.execute("UPDATE incidents SET share_token=NULL WHERE id=?", incident_id)
    elif action in ("opened", "sent"):
        status = "draft opened, not confirmed" if action == "opened" else "marked as sent by you"
        db.execute("UPDATE incidents SET email_status=? WHERE id=?", status, incident_id)
        db.notify(g.user["id"], f"SOS email: {status}.", "/sos")
    else:
        abort(404)
    return jsonify(ok=True)


@bp.get("/share/<token>")
def share(token):
    """Anyone holding the secret link can view it, only until it expires or is stopped."""
    incident = db.one(
        """SELECT i.lat,i.lon,i.created_at,i.share_expires_at,i.is_demo_location,u.name
           FROM incidents i JOIN users u ON u.id=i.user_id
           WHERE i.share_token=? AND i.share_expires_at>?""", token, db.now())
    return render_template("share.html", incident=incident), 200 if incident else 404

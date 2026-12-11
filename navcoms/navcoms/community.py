"""Route chat rooms, quick alert codes, notifications and moderation."""
from flask import Blueprint, abort, g, jsonify, request

from . import config, db, web

bp = Blueprint("community", __name__, url_prefix="/api")


def _membership(room_id):
    member = db.one("SELECT * FROM members WHERE room_id=? AND user_id=?", room_id, g.user["id"])
    if not member:
        abort(403)
    return member


def _join(room_id):
    db.execute("INSERT OR IGNORE INTO members(room_id,user_id) VALUES(?,?)", room_id, g.user["id"])


@bp.get("/rooms")
@web.login_required
def rooms():
    return jsonify(db.query(
        """SELECT r.id, r.name, m.user_id IS NOT NULL AS joined,
             (SELECT COUNT(*) FROM messages x WHERE x.room_id=r.id AND x.id>m.last_read
              AND x.user_id!=?) AS unread
           FROM rooms r LEFT JOIN members m ON m.room_id=r.id AND m.user_id=?
           ORDER BY joined DESC, r.id""", g.user["id"], g.user["id"]))


@bp.post("/rooms/<int:room_id>/join")
@web.login_required
def join(room_id):
    if not db.one("SELECT 1 FROM rooms WHERE id=?", room_id):
        abort(404)
    _join(room_id)
    return jsonify(ok=True)


@bp.post("/rooms/<int:room_id>/leave")
@web.login_required
def leave(room_id):
    db.execute("DELETE FROM members WHERE room_id=? AND user_id=?", room_id, g.user["id"])
    return jsonify(ok=True)


@bp.post("/rooms/match")
@web.login_required
def match_route():
    """Join the room whose start and end are both close to this route, or create one.
    Direction matters: A to B and B to A are different rooms."""
    data = web.body()
    ends = [web.coordinate(data, k) for k in ("start_lat", "start_lon", "end_lat", "end_lon")]
    for room in db.query("SELECT * FROM rooms WHERE start_lat IS NOT NULL"):
        if (web.distance_km(*ends[:2], room["start_lat"], room["start_lon"]) <= config.ROUTE_MATCH_KM
                and web.distance_km(*ends[2:], room["end_lat"], room["end_lon"]) <= config.ROUTE_MATCH_KM):
            _join(room["id"])
            return jsonify(id=room["id"], name=room["name"])
    web.rate_limit(("room", g.user["id"]), 5, 600)
    name = web.text(data, "name", 80)
    # Only rounded (about 1 km) positions are stored, for privacy.
    room_id = db.execute("INSERT INTO rooms(name,start_lat,start_lon,end_lat,end_lon,created_at) "
                         "VALUES(?,?,?,?,?,?)", name, *[round(v, 2) for v in ends], db.now())
    _join(room_id)
    return jsonify(id=room_id, name=name)


@bp.get("/rooms/<int:room_id>/messages")
@web.login_required
def messages(room_id):
    _membership(room_id)
    rows = db.query(
        """SELECT * FROM (SELECT m.id, m.body, m.is_alert, m.created_at, u.name AS sender,
             m.user_id=? AS mine FROM messages m JOIN users u ON u.id=m.user_id
           WHERE m.room_id=? AND m.id>? ORDER BY m.id DESC LIMIT 100) ORDER BY id""",
        g.user["id"], room_id, request.args.get("after", 0, type=int))
    if rows:
        db.execute("UPDATE members SET last_read=? WHERE room_id=? AND user_id=?",
                   rows[-1]["id"], room_id, g.user["id"])
    return jsonify(rows)


def _post_message(room_id, message, is_alert=False):
    db.execute("INSERT INTO messages(room_id,user_id,body,is_alert,created_at) VALUES(?,?,?,?,?)",
               room_id, g.user["id"], message, int(is_alert), db.now())


@bp.post("/rooms/<int:room_id>/messages")
@web.login_required
def send(room_id):
    _membership(room_id)
    message = web.text(web.body(), "message", 500)
    web.rate_limit(("chat", g.user["id"]), 5, 10)
    _post_message(room_id, message)
    return jsonify(ok=True)


@bp.post("/messages/<int:message_id>/report")
@web.login_required
def report_message(message_id):
    message = db.one("SELECT room_id FROM messages WHERE id=?", message_id) or abort(404)
    _membership(message["room_id"])
    db.execute("INSERT OR IGNORE INTO message_reports VALUES(?,?)", message_id, g.user["id"])
    return jsonify(ok=True)


@bp.delete("/messages/<int:message_id>")
@web.admin_required
def delete_message(message_id):
    db.execute("DELETE FROM messages WHERE id=?", message_id)
    return jsonify(ok=True)


@bp.get("/alerts")
@web.login_required
def alerts():
    """Active alerts by default; ?history=1 includes resolved and expired ones."""
    history = request.args.get("history") == "1"
    rows = db.query(
        """SELECT a.*, u.name AS reporter, r.name AS room,
             (SELECT COUNT(*) FROM alert_feedback f WHERE f.alert_id=a.id AND f.kind='ack') AS acks,
             (SELECT COUNT(*) FROM alert_feedback f WHERE f.alert_id=a.id AND f.kind='wrong') AS wrongs,
             a.expires_at<=? AS expired
           FROM alerts a JOIN users u ON u.id=a.user_id LEFT JOIN rooms r ON r.id=a.room_id
           WHERE ? OR (a.status!='resolved' AND a.expires_at>?)
           ORDER BY a.id DESC LIMIT 200""", db.now(), history, db.now())
    for row in rows:
        row["category"] = config.ALERT_CODES[row["code"]]
        del row["user_id"]
    return jsonify(rows)


@bp.post("/alerts")
@web.login_required
def create_alert():
    data = web.body()
    code = data.get("code")
    if code not in config.ALERT_CODES:
        raise web.InputError("Unknown alert code.")
    lat, lon = (round(web.coordinate(data, k), 3) for k in ("lat", "lon"))
    description = web.text(data, "description", 200, required=False)
    if data.get("demo"):
        description = ("[DEMO LOCATION] " + description).strip()
    room_id = data.get("room_id") or db.one("SELECT MIN(id) AS id FROM rooms")["id"]
    if not isinstance(room_id, int) or not db.one("SELECT 1 FROM rooms WHERE id=?", room_id):
        raise web.InputError("Unknown chat room.")
    web.rate_limit(("alert", g.user["id"]), 5, 300)
    _join(room_id)
    alert_id = db.execute(
        "INSERT INTO alerts(user_id,room_id,code,description,lat,lon,created_at,expires_at) "
        "VALUES(?,?,?,?,?,?,?,?)", g.user["id"], room_id, code, description, lat, lon,
        db.now(), db.now(hours=config.ALERT_LIFETIME_HOURS))
    label = f"{code} {config.ALERT_CODES[code]} (unverified report)"
    _post_message(room_id, f"{label} {description}".strip(), is_alert=True)
    for member in db.query("SELECT user_id FROM members WHERE room_id=? AND user_id!=?",
                           room_id, g.user["id"]):
        db.notify(member["user_id"], label, "/alerts")
    return jsonify(id=alert_id)


@bp.post("/alerts/<int:alert_id>/<kind>")
@web.login_required
def feedback(alert_id, kind):
    if kind not in ("ack", "wrong") or not db.one("SELECT 1 FROM alerts WHERE id=?", alert_id):
        abort(404)
    db.execute("INSERT OR IGNORE INTO alert_feedback VALUES(?,?,?)", alert_id, g.user["id"], kind)
    return jsonify(ok=True)


@bp.post("/admin/alerts/<int:alert_id>")
@web.admin_required
def set_status(alert_id):
    status = web.body().get("status")
    if status not in ("verified", "resolved"):
        raise web.InputError("Unknown status.")
    alert = db.one("SELECT * FROM alerts WHERE id=?", alert_id) or abort(404)
    db.execute("UPDATE alerts SET status=? WHERE id=?", status, alert_id)
    db.notify(alert["user_id"], f"Your {alert['code']} alert was marked {status}.", "/alerts")
    return jsonify(ok=True)


@bp.get("/admin/reports")
@web.admin_required
def reports():
    return jsonify(db.query(
        """SELECT m.id, m.body, u.name AS sender, COUNT(*) AS reports FROM message_reports p
           JOIN messages m ON m.id=p.message_id JOIN users u ON u.id=m.user_id
           GROUP BY m.id ORDER BY reports DESC"""))


@bp.get("/notifications")
@web.login_required
def notifications():
    return jsonify(db.query("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 100",
                            g.user["id"]))


@bp.post("/notifications/read")
@web.login_required
def mark_read():
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", g.user["id"])
    return jsonify(ok=True)

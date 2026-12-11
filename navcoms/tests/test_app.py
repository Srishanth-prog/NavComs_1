import pytest

from navcoms import create_app, db, maps, web


@pytest.fixture
def app(tmp_path):
    web._hits.clear()
    return create_app(str(tmp_path / "test.db"))


class Client:
    def __init__(self, app):
        self.http = app.test_client()
        self.http.get("/login")

    def call(self, method, url, data=None):
        with self.http.session_transaction() as session:
            token = session["csrf"]
        return self.http.open(url, method=method, json=data, headers={"X-CSRF": token})

    def login(self, email="student@navcoms.local", password="Student@123", role="user"):
        assert self.call("POST", "/api/login", {"email": email, "password": password, "role": role}).status_code == 200
        return self


def admin(app):
    return Client(app).login("admin@navcoms.local", "Admin@123", "admin")


def other(app):
    client = Client(app)
    client.call("POST", "/api/register", {"name": "Ravi", "email": "ravi@example.com", "password": "password1"})
    return client


def test_register_login_logout(app):
    client = other(app)
    assert client.http.get("/dashboard").status_code == 200
    client.http.get("/logout")
    assert client.http.get("/dashboard").status_code == 302
    client.login("ravi@example.com", "password1")


def test_protected_pages_and_separate_logins(app):
    anonymous = Client(app)
    assert anonymous.http.get("/sos").status_code == 302
    assert anonymous.http.get("/api/contacts").status_code == 401
    wrong_page = anonymous.call("POST", "/api/login", {"email": "admin@navcoms.local", "password": "Admin@123"})
    assert wrong_page.status_code == 400
    assert Client(app).login().http.get("/admin").status_code == 403
    assert admin(app).http.get("/admin").status_code == 200


def test_every_page_renders(app):
    client = Client(app)
    for url in ("/", "/login", "/admin/login", "/register"):
        assert client.http.get(url).status_code == 200
    client.login()
    for url in ("/dashboard", "/alerts", "/sos", "/notifications", "/profile"):
        assert client.http.get(url).status_code == 200


def test_request_without_csrf_token_is_rejected(app):
    assert Client(app).login().http.post("/api/contacts", json={}).status_code == 400


def test_chat_membership_messages_and_reports(app):
    a, b = Client(app).login(), other(app)
    assert b.call("GET", "/api/rooms/1/messages").status_code == 403
    for client in (a, b):
        client.call("POST", "/api/rooms/1/join", {})
    a.call("POST", "/api/rooms/1/messages", {"message": "hello"})
    received = b.call("GET", "/api/rooms/1/messages").json
    assert [m["body"] for m in received] == ["hello"]
    assert b.call("GET", f"/api/rooms/1/messages?after={received[0]['id']}").json == []
    b.call("POST", f"/api/messages/{received[0]['id']}/report", {})
    assert a.call("DELETE", f"/api/messages/{received[0]['id']}").status_code == 403
    boss = admin(app)
    assert boss.call("GET", "/api/admin/reports").json[0]["reports"] == 1
    assert boss.call("DELETE", f"/api/messages/{received[0]['id']}").status_code == 200


def test_chat_spam_is_limited(app):
    a = Client(app).login()
    a.call("POST", "/api/rooms/1/join", {})
    codes = [a.call("POST", "/api/rooms/1/messages", {"message": "x"}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [400]


def test_route_rooms_match_nearby_same_direction_only(app):
    a, b = Client(app).login(), other(app)
    trip = {"start_lat": 12.97, "start_lon": 77.59, "end_lat": 12.30, "end_lon": 76.65, "name": "A to B"}
    first = a.call("POST", "/api/rooms/match", trip).json["id"]
    assert b.call("POST", "/api/rooms/match", {**trip, "start_lat": 12.99}).json["id"] == first
    reverse = {"start_lat": 12.30, "start_lon": 76.65, "end_lat": 12.97, "end_lon": 77.59, "name": "B to A"}
    assert b.call("POST", "/api/rooms/match", reverse).json["id"] != first


def test_alert_lifecycle(app):
    a, b, boss = Client(app).login(), other(app), admin(app)
    b.call("POST", "/api/rooms/1/join", {})
    alert = {"code": "1ACC", "lat": 12.971234, "lon": 77.594567, "room_id": 1}
    alert_id = a.call("POST", "/api/alerts", alert).json["id"]
    row = b.call("GET", "/api/alerts").json[0]
    assert (row["status"], row["lat"]) == ("reported", 12.971)
    assert "1ACC" in b.call("GET", "/api/notifications").json[0]["text"]
    for _ in range(2):
        b.call("POST", f"/api/alerts/{alert_id}/ack", {})
    assert b.call("GET", "/api/alerts").json[0]["acks"] == 1
    assert b.call("POST", f"/api/admin/alerts/{alert_id}", {"status": "verified"}).status_code == 403
    boss.call("POST", f"/api/admin/alerts/{alert_id}", {"status": "resolved"})
    assert b.call("GET", "/api/alerts").json == []
    assert b.call("GET", "/api/alerts?history=1").json[0]["status"] == "resolved"
    assert a.call("POST", "/api/alerts", {**alert, "code": "9XXX"}).status_code == 400


def test_contacts_are_private(app):
    a, b = Client(app).login(), other(app)
    a.call("POST", "/api/contacts", {"name": "Mum", "email": "mum@example.com"})
    contact_id = a.call("GET", "/api/contacts").json[0]["id"]
    assert b.call("GET", "/api/contacts").json == []
    b.call("DELETE", f"/api/contacts/{contact_id}")
    assert len(a.call("GET", "/api/contacts").json) == 1
    bad = {"name": "x", "email": "a@b.com?bcc=evil@x.com"}
    assert a.call("POST", "/api/contacts", bad).status_code == 400


def test_sos_status_is_honest_and_link_can_be_stopped(app):
    a, b = Client(app).login(), other(app)
    a.call("POST", "/api/contacts", {"name": "Mum", "email": "mum@example.com"})
    assert a.call("POST", "/api/incidents", {"lat": 1, "lon": 2}).status_code == 400
    incident_id = a.call("POST", "/api/incidents", {"confirm": True, "lat": 12.9, "lon": 77.5}).json["id"]
    row = a.call("GET", "/api/incidents").json[0]
    assert row["email_status"] == "not sent" and row["mailto"].startswith("mailto:mum@example.com?")
    assert Client(app).http.get(row["share_path"]).status_code == 200
    assert b.call("POST", f"/api/incidents/{incident_id}/resolved", {}).status_code == 404
    a.call("POST", f"/api/incidents/{incident_id}/stop-sharing", {})
    assert Client(app).http.get(row["share_path"]).status_code == 404


def test_share_link_expires_and_sos_works_without_gps(app):
    a = Client(app).login()
    first = a.call("POST", "/api/incidents", {"confirm": True, "lat": 1, "lon": 2}).json["id"]
    path = a.call("GET", "/api/incidents").json[0]["share_path"]
    with app.app_context():
        db.execute("UPDATE incidents SET share_expires_at=?", db.now(minutes=-1))
    assert a.http.get(path).status_code == 404
    a.call("POST", f"/api/incidents/{first}/resolved", {})
    assert a.call("POST", "/api/incidents", {"confirm": True}).status_code == 200


def test_password_reset_by_admin(app):
    other(app)
    admin(app).call("POST", "/api/admin/users/3/password", {"password": "temporary1"})
    Client(app).login("ravi@example.com", "temporary1")


def test_search_and_route_parsing(app, monkeypatch):
    a = Client(app).login()
    monkeypatch.setattr(maps, "fetch_json", lambda *_: [{"display_name": "Mysuru", "lat": "12.3", "lon": "76.6"}])
    assert a.call("GET", "/api/search?q=mysuru").json[0]["lat"] == 12.3
    reply = {"code": "Ok", "routes": [{"distance": 1000, "duration": 60,
             "geometry": {"coordinates": [[77.5, 12.9], [76.6, 12.3]]}}]}
    monkeypatch.setattr(maps, "fetch_json", lambda *_: reply)
    route = a.call("GET", "/api/route?start_lat=12.9&start_lon=77.5&end_lat=12.3&end_lon=76.6").json
    assert route["routes"][0]["points"][0] == [12.9, 77.5]


def test_nearby_missing_phone_and_service_failure(app, monkeypatch):
    a = Client(app).login()
    reply = {"elements": [{"lat": 12.9, "lon": 77.5, "tags": {"name": "City Hospital"}}]}
    monkeypatch.setattr(maps, "fetch_json", lambda *_: reply)
    url = "/api/nearby?category=hospital&lat=12.9&lon=77.5"
    assert a.call("GET", url).json[0]["phone"] == ""

    def down(*_):
        raise maps.ServiceError("down")
    monkeypatch.setattr(maps, "fetch_json", down)
    assert a.call("GET", url).status_code == 502


def test_nearby_uses_backup_server_and_route(app, monkeypatch):
    calls = []

    def fake(url, form):
        calls.append((url, form["data"]))
        if len(calls) == 1:
            raise maps.ServiceError("busy")
        return {"elements": [{"lat": 12.9, "lon": 77.5, "tags": {}}]}
    monkeypatch.setattr(maps, "fetch_json", fake)
    url = "/api/nearby?category=clinic&lat=12.9&lon=77.5&along=12.9,77.5,12.8,77.4"
    assert len(Client(app).login().call("GET", url).json) == 1
    assert calls[0][0] != calls[1][0] and "around:1000,12.9,77.5,12.8,77.4" in calls[1][1]

"""Database access. The rest of the app only uses query(), one() and execute()."""
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import current_app, g
from werkzeug.security import generate_password_hash

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user','admin')),
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS contacts(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
  name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS rooms(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  start_lat REAL, start_lon REAL, end_lat REAL, end_lon REAL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS members(
  room_id INTEGER NOT NULL REFERENCES rooms ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
  last_read INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(room_id,user_id));
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, room_id INTEGER NOT NULL REFERENCES rooms ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
  body TEXT NOT NULL, is_alert INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS message_reports(
  message_id INTEGER NOT NULL REFERENCES messages ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE, PRIMARY KEY(message_id,user_id));
CREATE TABLE IF NOT EXISTS alerts(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
  room_id INTEGER REFERENCES rooms ON DELETE SET NULL, code TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '', lat REAL NOT NULL, lon REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'reported' CHECK(status IN ('reported','verified','resolved')),
  created_at TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS alert_feedback(
  alert_id INTEGER NOT NULL REFERENCES alerts ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK(kind IN ('ack','wrong')), PRIMARY KEY(alert_id,user_id,kind));
CREATE TABLE IF NOT EXISTS incidents(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
  lat REAL, lon REAL, is_demo_location INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','resolved','cancelled')),
  email_status TEXT NOT NULL DEFAULT 'not sent', share_token TEXT UNIQUE,
  share_expires_at TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
  text TEXT NOT NULL, link TEXT NOT NULL, is_read INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_messages_room ON messages(room_id,id);
CREATE INDEX IF NOT EXISTS idx_alerts_expiry ON alerts(expires_at);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id,is_read);
"""


def now(**offset):
    """UTC time as sortable ISO text, optionally shifted, e.g. now(hours=6)."""
    return (datetime.now(timezone.utc) + timedelta(**offset)).strftime("%Y-%m-%dT%H:%M:%SZ")


def connection():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def query(sql, *args):
    return [dict(row) for row in connection().execute(sql, args)]


def one(sql, *args):
    rows = query(sql, *args)
    return rows[0] if rows else None


def execute(sql, *args):
    """Run a change, save it, and return the new row id."""
    cursor = connection().execute(sql, args)
    connection().commit()
    return cursor.lastrowid


def notify(user_id, text, link):
    execute("INSERT INTO notifications(user_id,text,link,created_at) VALUES(?,?,?,?)",
            user_id, text, link, now())


def init_app(app):
    @app.teardown_appcontext
    def close(_error):
        db = g.pop("db", None)
        if db:
            db.close()

    with app.app_context():
        connection().executescript(SCHEMA)
        if not one("SELECT 1 FROM users"):
            for name, email, password, role in config.DEMO_ACCOUNTS:
                execute("INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                        name, email, generate_password_hash(password), role, now())
            execute("INSERT INTO rooms(name,created_at) VALUES('General',?)", now())

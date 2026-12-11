"""Shared helpers: login checks, input validation, rate limiting."""
import math
import re
import time
from functools import wraps

from flask import abort, g, jsonify, redirect, request, url_for


class InputError(ValueError):
    """Bad input from the user; shown to them as a message."""


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not g.user:
            if request.path.startswith("/api/"):
                return jsonify(error="Please log in."), 401
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if g.user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapper


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise InputError("Invalid request.")
    return data


def text(data, key, maximum, required=True):
    value = str(data.get(key) or "").strip()
    if required and not value:
        raise InputError(f"{key.capitalize()} is required.")
    if len(value) > maximum:
        raise InputError(f"{key.capitalize()} is too long (max {maximum}).")
    return value


def email(data):
    value = text(data, "email", 120).lower()
    if not re.fullmatch(r"[^@\s,;?&]+@[^@\s,;?&]+\.[^@\s,;?&]+", value):
        raise InputError("Enter a valid email address.")
    return value


def coordinate(data, key):
    limit = 90 if key.endswith("lat") else 180
    try:
        value = float(data[key])
    except (KeyError, TypeError, ValueError):
        raise InputError("A valid location is required.") from None
    if not math.isfinite(value) or abs(value) > limit:
        raise InputError("A valid location is required.")
    return value


def distance_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


_hits = {}


def rate_limit(key, limit, seconds):
    recent = [t for t in _hits.get(key, []) if time.time() - t < seconds]
    if len(recent) >= limit:
        raise InputError("Too many attempts. Please wait a moment.")
    _hits[key] = recent + [time.time()]

"""Search, routing and nearby places. Provider details stay inside this module."""
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import Blueprint, g, jsonify, request

from . import config, web

bp = Blueprint("maps", __name__, url_prefix="/api")

CATEGORIES = {
    "hospital": ("amenity", "hospital"), "clinic": ("amenity", "clinic"),
    "police": ("amenity", "police"), "pharmacy": ("amenity", "pharmacy"),
    "restaurant": ("amenity", "restaurant"), "hotel": ("tourism", "hotel"),
    "fuel": ("amenity", "fuel"),
}


class ServiceError(Exception):
    pass


def fetch_json(url, form=None):
    data = urlencode(form).encode() if form else None
    try:
        with urlopen(Request(url, data, {"User-Agent": config.USER_AGENT, "Accept": "application/json"}), timeout=15) as reply:
            return json.load(reply)
    except (OSError, ValueError) as error:
        print("Map service error:", url.split("?")[0], error)  # shown in the terminal
        raise ServiceError("The map service is not responding. Try again in a minute.") from error


@bp.get("/search")
@web.login_required
def search():
    q = web.text(request.args, "q", 150)
    web.rate_limit("nominatim", 1, 1)  # provider policy: at most one request per second
    found = fetch_json(f"{config.NOMINATIM_URL}?{urlencode({'q': q, 'format': 'json', 'limit': 5})}")
    return jsonify([{"name": p["display_name"], "lat": float(p["lat"]), "lon": float(p["lon"])}
                    for p in found])


@bp.get("/route")
@web.login_required
def route():
    a_lat, a_lon, b_lat, b_lon = (web.coordinate(request.args, k)
                                  for k in ("start_lat", "start_lon", "end_lat", "end_lon"))
    web.rate_limit(("route", g.user["id"]), 20, 20)
    stops = [(a_lat, a_lon), (b_lat, b_lon)]
    detour = "via_lat" in request.args
    if detour:
        stops.insert(1, (web.coordinate(request.args, "via_lat"), web.coordinate(request.args, "via_lon")))
    path = ";".join(f"{lon},{lat}" for lat, lon in stops)
    options = "overview=full&geometries=geojson" + ("" if detour else "&alternatives=3")
    reply = fetch_json(f"{config.OSRM_URL}/{path}?{options}")
    if reply.get("code") != "Ok" or not reply.get("routes"):
        raise ServiceError("No driving route was found between these points.")
    return jsonify(routes=[{"distance_m": r["distance"], "duration_s": r["duration"],
                            "points": [[lat, lon] for lon, lat in r["geometry"]["coordinates"]]}
                           for r in reply["routes"]])


def _place(element, lat, lon):
    tags = element.get("tags", {})
    position = element.get("center", element)
    address = tags.get("addr:full") or ", ".join(
        tags[k] for k in ("addr:housenumber", "addr:street", "addr:suburb", "addr:city") if k in tags)
    return {"name": tags.get("name") or "Unnamed place", "address": address,
            "phone": tags.get("phone") or tags.get("contact:phone") or "",
            "lat": position["lat"], "lon": position["lon"],
            "distance_km": round(web.distance_km(lat, lon, position["lat"], position["lon"]), 2)}


@bp.get("/nearby")
@web.login_required
def nearby():
    category = request.args.get("category")
    if category not in CATEGORIES:
        raise web.InputError("Unknown category.")
    lat, lon = web.coordinate(request.args, "lat"), web.coordinate(request.args, "lon")
    web.rate_limit(("nearby", g.user["id"]), 8, 30)
    key, value = CATEGORIES[category]
    along = _route_line(request.args.get("along", ""))
    areas = ([f"{config.ALONG_ROUTE_RADIUS_M},{along}"] if along else
             [f"{r},{lat},{lon}" for r in (config.NEARBY_RADIUS_M, config.NEARBY_WIDE_RADIUS_M)])
    for area in areas:
        elements = _overpass(f'[out:json][timeout:12];nwr["{key}"="{value}"](around:{area});out center 60;')
        if elements:
            break
    places = [_place(e, lat, lon) for e in elements]
    return jsonify(sorted(places, key=lambda p: p["distance_km"]))


def _route_line(raw):
    """'lat,lon,lat,lon,...' checked and rebuilt as numbers only."""
    if not raw:
        return ""
    parts = raw.split(",")
    if len(parts) % 2 or not 4 <= len(parts) <= 80:
        raise web.InputError("Invalid route.")
    return ",".join(str(web.coordinate({k: v}, k))
                    for i, v in enumerate(parts) for k in [("lat", "lon")[i % 2]])


def _overpass(query):
    for url in config.OVERPASS_URLS:
        try:
            reply = fetch_json(url, {"data": query})
        except ServiceError:
            continue
        # A "remark" with no results means the server gave up, not that nothing exists.
        if reply.get("elements") or not reply.get("remark"):
            return reply.get("elements", [])
    raise ServiceError("All nearby-search servers are busy or blocked. Try again in a minute.")

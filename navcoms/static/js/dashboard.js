const trip = {start: null, end: null, route: null, routes: []};
let pendingCode = null, alerts = [];
let centred = false;

Geo.onChange((position, status) => {
  $("#gps-status").textContent = status;
  MapView.setMarker("me", position && {...position, symbol: "●", kind: "me",
    label: position.demo ? "Demo location" : "You are here"});
  if (position && !centred) { MapView.focus(position); centred = true; }
  showRouteInfo();
});
$("#recenter").onclick = action(() => MapView.focus(Geo.require()));

// ---- Route ----
function setEnd(point, name) {
  clearRoute();
  trip.end = {...point, name};
  MapView.setMarker("end", {...point, symbol: "⚑", kind: "end", label: name});
  $("#route-info").textContent = "Destination: " + name;
}
function setStart(point, name) {
  clearRoute();
  trip.start = point && {...point, name};
  MapView.setMarker("start", point && {...point, symbol: "A", kind: "start", label: name});
}
function clearRoute() {
  trip.route = null; trip.routes = []; MapView.drawRoutes([]); $("#route-options").replaceChildren();
  $("#route-chat").hidden = true; $("#route-info").textContent = "";
}
function wireSearch(selector, choose) {
  onSubmit(selector, async ({q}) => {
    if (!q.trim()) { choose(null); toast("Using your GPS as the start"); return; }
    const found = await api("/api/search?q=" + encodeURIComponent(q));
    fill($("#results"), found, p => el("li", {}, el("button", {class: "link", onclick: () => {
      choose(p, p.name); $("#results").replaceChildren(); MapView.focus(p);
    }}, p.name)), "No places found.");
  });
}
wireSearch("#start-form", setStart);
wireSearch("#end-form", setEnd);
MapView.onClick(point => pendingCode ? action(() => postAlert(point))() : setEnd(point, `Pinned point ${point.lat.toFixed(4)}, ${point.lon.toFixed(4)}`));

// Alerts that block a road, and which of them lie on a given route (within about 150 m).
const roadAlerts = () => alerts.filter(a => a.code !== "4HLP");
const alertsOn = route => roadAlerts().filter(a =>
  route.points.some(([lat, lon], i) => {
    const [lat2, lon2] = route.points[i + 1] || [lat, lon];
    const k = Math.cos(a.lat * Math.PI / 180);
    const x = (lon - a.lon) * k, y = lat - a.lat, dx = (lon2 - lon) * k, dy = lat2 - lat;
    const t = Math.max(0, Math.min(1, -(x * dx + y * dy) / (dx * dx + dy * dy || 1)));
    return Math.hypot(x + t * dx, y + t * dy) * 111 < 0.15;
  }));

async function calculate() {
  if (!trip.end) throw new Error("Choose a destination first.");
  const from = trip.start || Geo.require();
  const q = new URLSearchParams({start_lat: from.lat, start_lon: from.lon, end_lat: trip.end.lat, end_lon: trip.end.lon});
  await showAlerts();
  let {routes} = await api("/api/route?" + q);
  const blocked = alertsOn(routes[0])[0];
  if (blocked && routes.every(r => alertsOn(r).length)) {
    // No clear alternative was offered, so try going through points 1.5 km around the alert.
    for (const [north, east] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      try {
        const extra = await api(`/api/route?${q}&via_lat=${blocked.lat + north * 0.0135}&via_lon=${blocked.lon + east * 0.0135}`);
        if (!alertsOn(extra.routes[0]).length) { routes.push(extra.routes[0]); break; }
      } catch (error) { /* this direction has no road; try the next */ }
    }
  }
  trip.routes = routes; trip.from = from;
  const clear = routes.findIndex(r => !alertsOn(r).length);
  choose(Math.max(clear, 0));
  $("#route-chat").hidden = false;
  if (blocked) toast(clear >= 0 ? "Alert on the usual route. A route avoiding it is selected."
    : "Alert on your route. No route avoiding it was found.");
}

function choose(index) {
  trip.route = {...trip.routes[index], from: trip.from};
  MapView.drawRoutes(trip.routes, index);
  fill($("#route-options"), trip.routes, (r, i) => {
    i = trip.routes.indexOf(r);
    const hits = alertsOn(r).map(a => a.code);
    return el("li", {}, el("button", {class: "small" + (i === index ? "" : " plain"), onclick: () => choose(i)},
      `Route ${i + 1}: ${(r.distance_m / 1000).toFixed(1)} km, ${Math.round(r.duration_s / 60)} min`),
      el("small", {}, hits.length ? "Passes reported " + hits.join(", ") : "No reported alerts on it"));
  }, "");
  showRouteInfo();
}

// Progress is approximate: it finds the closest point of the route to you.
function showRouteInfo() {
  const route = trip.route;
  if (!route) return;
  let text = `${(route.distance_m / 1000).toFixed(1)} km, about ${Math.round(route.duration_s / 60)} min (without live traffic).`;
  const me = Geo.position;
  if (me) {
    const points = route.points.map(([lat, lon]) => ({lat, lon}));
    const gaps = points.map(p => kmBetween(me, p));
    const nearest = gaps.reduce((best, gap, i) => gap < gaps[best] ? i : best, 0);
    if (gaps[nearest] > 0.3) text += " You are away from this route.";
    else {
      let left = 0;
      for (let i = nearest + 1; i < points.length; i++) left += kmBetween(points[i - 1], points[i]);
      text += ` About ${left.toFixed(1)} km remaining.`;
    }
  }
  $("#route-info").textContent = text;
}
$("#route-go").onclick = action(calculate);
$("#route-clear").onclick = () => {
  setStart(null); trip.end = null; MapView.setMarker("end", null); clearRoute(); $("#results").replaceChildren();
};
$("#route-chat").onclick = action(async () => {
  const {from} = trip.route;
  const short = name => (name || "My area").split(",")[0].slice(0, 35);
  const room = await api("/api/rooms/match", "POST", {start_lat: from.lat, start_lon: from.lon,
    end_lat: trip.end.lat, end_lon: trip.end.lon, name: `${short(trip.start?.name)} → ${short(trip.end.name)}`});
  await openRoom(room.id);
});

// ---- Nearby services ----
document.querySelectorAll("[data-category]").forEach(button => button.onclick = action(async () => {
  const me = Geo.require(), category = button.dataset.category;
  let along = "";
  if ($("#along").checked) {
    if (!trip.route) throw new Error("Calculate a route first.");
    const p = trip.route.points, n = Math.min(p.length, 40);
    along = "&along=" + Array.from({length: n}, (_, i) => p[Math.round(i * (p.length - 1) / (n - 1))].join(",")).join(",");
  }
  fill($("#places"), [], null, "Searching…");
  let places;
  try { places = await api(`/api/nearby?category=${category}&lat=${me.lat}&lon=${me.lon}${along}`); }
  catch (error) { fill($("#places"), [], null, error.message); return; }
  MapView.setGroup("places", places.map(p => ({...p, symbol: category[0].toUpperCase(), kind: "place",
    label: `${p.name} – ${p.phone || "Contact number unavailable"}`})));
  fill($("#places"), places, p => el("li", {},
    el("b", {}, p.name), el("small", {}, `${p.distance_km} km (straight line) · ${p.address || "Address unavailable"}`),
    p.phone ? el("a", {href: telLink(p.phone)}, "Call " + p.phone) : el("small", {}, "Contact number unavailable"),
    el("button", {class: "link", onclick: action(async () => { setStart(null); setEnd(p, p.name); await calculate(); })}, "Directions")),
    along ? "Nothing found within 1 km of the route." : "Nothing found within 20 km.");
}));

// ---- Alerts ----
function endAlert() {
  pendingCode = null; $("#alert-cancel").hidden = true;
  $("#alert-hint").textContent = "Press a code, then click the map where it happened.";
}
document.querySelectorAll("[data-code]").forEach(button => button.onclick = () => {
  pendingCode = button.dataset.code; $("#alert-cancel").hidden = false;
  $("#alert-hint").textContent = `Now click the map where the ${pendingCode} is.`;
  toast($("#alert-hint").textContent);
});
$("#alert-cancel").onclick = endAlert;

async function postAlert(point) {
  const code = pendingCode;
  if (!confirm(`Post ${code} at this point on the map?`)) return;
  endAlert();
  await api("/api/alerts", "POST", {code, description: $("#alert-note").value,
    lat: point.lat, lon: point.lon, room_id: currentRoom()});
  $("#alert-note").value = ""; toast("Alert posted");
  if (trip.routes.length) await calculate(); else await showAlerts();
}

async function showAlerts() {
  alerts = await api("/api/alerts");
  MapView.setGroup("alerts", alerts.map(a => ({...a, symbol: "!", kind: "warning",
    label: `${a.code} ${a.category} (${a.status}) ${a.description}`})));
  fill($("#dash-alerts"), alerts.slice(0, 5), a => el("li", {},
    el("b", {}, `${a.code} ${a.category}`), el("small", {}, `${a.status} · ${when(a.created_at)}`),
    el("button", {class: "link", onclick: () => MapView.focus(a)}, "Show on map")), "No active alerts.");
}
showAlerts(); setInterval(() => showAlerts().catch(() => {}), 15000);

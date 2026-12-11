// All Leaflet code lives here. If the map library cannot load, the rest of the page still works.
const MapView = (() => {
  const nothing = () => {};
  if (typeof L === "undefined") {
    $("#map").textContent = "The map could not load. Check your internet connection and refresh.";
    return {setMarker: nothing, setGroup: nothing, drawRoutes: nothing, focus: nothing, onClick: nothing, popup: nothing};
  }
  const map = L.map("map").setView([20.59, 78.96], 5);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    {maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
  const markers = {}, groups = {};
  let lines = [];
  const icon = (symbol, kind) => L.divIcon({className: "pin " + kind, html: symbol, iconSize: [30, 30]});
  const make = p => L.marker([p.lat, p.lon], {icon: icon(p.symbol, p.kind)})
    .bindPopup(el("div", {}, p.label)); // element, not HTML text
  return {
    setMarker(name, point) {
      markers[name]?.remove();
      if (point) markers[name] = make(point).addTo(map);
    },
    setGroup(name, points) {
      groups[name]?.remove();
      groups[name] = L.layerGroup(points.map(make)).addTo(map);
    },
    drawRoutes(routes, chosen) {
      lines.forEach(line => line.remove());
      lines = routes.map((route, i) => L.polyline(route.points,
        {color: i === chosen ? "#1d4ed8" : "#94a3b8", weight: i === chosen ? 6 : 4}).addTo(map));
      if (lines[chosen]) { lines[chosen].bringToFront(); map.fitBounds(lines[chosen].getBounds(), {padding: [30, 30]}); }
    },
    focus(point) { map.setView([point.lat, point.lon], 15); },
    onClick(handler) { map.on("click", e => handler({lat: e.latlng.lat, lon: e.latlng.lng})); },
  };
})();

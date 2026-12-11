// GPS logic. A failed reading is never replaced with a made-up one.
const Geo = (() => {
  const DEMO = {lat: 12.9716, lon: 77.5946, accuracy: null, demo: true}; // Bengaluru
  let position = null, demo = false, listeners = [], status = "Waiting for permission…";

  function publish(next, message) {
    position = next; status = message;
    listeners.forEach(listener => listener(position, status));
  }
  function success({coords}) {
    if (demo) return;
    const {latitude: lat, longitude: lon, accuracy} = coords;
    publish({lat, lon, accuracy, demo: false},
      `${lat.toFixed(5)}, ${lon.toFixed(5)} (±${Math.round(accuracy)} m)` +
      (accuracy > 100 ? " – low accuracy" : ""));
  }
  function failure(error) {
    if (demo) return;
    const reason = {1: "Location permission denied. Allow it in your browser settings.",
      2: "Location is unavailable on this device.", 3: "Location request timed out."}[error.code];
    publish(position, reason + (position ? " Showing your last known position." : ""));
  }
  if (navigator.geolocation) {
    navigator.geolocation.watchPosition(success, failure, {enableHighAccuracy: true, timeout: 20000, maximumAge: 5000});
  } else {
    status = "This browser does not support GPS.";
  }
  return {
    get position() { return position; },
    onChange(listener) { listeners.push(listener); listener(position, status); },
    toggleDemo() {
      demo = !demo;
      if (demo) publish(DEMO, "DEMO LOCATION (not your real position): Bengaluru");
      else {
        publish(null, "Demo off. Waiting for real GPS…");
        navigator.geolocation?.getCurrentPosition(success, failure, {timeout: 20000});
      }
      return demo;
    },
    require() {
      if (!position) throw new Error("No location yet. Allow GPS or use the demo location.");
      return position;
    },
  };
})();

function kmBetween(a, b) {
  const rad = d => d * Math.PI / 180;
  const h = Math.sin(rad(b.lat - a.lat) / 2) ** 2 +
    Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(rad(b.lon - a.lon) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

const demoButton = document.querySelector("#demo");
if (demoButton) demoButton.onclick = () =>
  demoButton.textContent = Geo.toggleDemo() ? "Stop demo location" : "Use demo location";

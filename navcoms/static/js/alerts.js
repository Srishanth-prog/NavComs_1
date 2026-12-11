async function loadAlerts() {
  let alerts = await api("/api/alerts" + ($("#history").checked ? "?history=1" : ""));
  const code = $("#filter").value;
  if (code) alerts = alerts.filter(a => a.code === code);
  if ($("#near").checked) {
    const me = Geo.require();
    alerts = alerts.filter(a => kmBetween(me, a) <= 25);
  }
  const respond = (a, kind) => action(async () => { await api(`/api/alerts/${a.id}/${kind}`, "POST", {}); await loadAlerts(); });
  fill($("#alert-list"), alerts, a => el("li", {class: "card"},
    el("b", {}, `${a.code} ${a.category} `), el("span", {class: "tag " + a.status}, a.status + (a.expired ? " · expired" : "")),
    el("p", {}, a.description),
    el("small", {}, `${a.reporter} · ${when(a.created_at)} · near ${a.lat}, ${a.lon} · ${a.room || ""}`),
    el("button", {class: "small", onclick: respond(a, "ack")}, `Acknowledge (${a.acks})`),
    el("button", {class: "small plain", onclick: respond(a, "wrong")}, `Report incorrect (${a.wrongs})`)),
    "No alerts.");
}
for (const id of ["#filter", "#history", "#near"]) $(id).onchange = action(loadAlerts);
action(loadAlerts)();
setInterval(() => loadAlerts().catch(() => {}), 10000);

Geo.onChange((_, status) => $("#gps-status").textContent = status);

$("#sos").onclick = action(async () => {
  const me = Geo.position;
  const question = me ? `Create an SOS with your ${me.demo ? "DEMO" : "current"} location?`
    : "No location is available. Create an SOS without it?";
  if (!confirm(question)) return;
  await api("/api/incidents", "POST", {confirm: true, lat: me?.lat, lon: me?.lon, demo: me?.demo});
  toast("SOS created. Now email your contacts below."); await loadIncidents();
});

async function loadIncidents() {
  const incidents = await api("/api/incidents");
  const update = (i, name) => action(async () => { await api(`/api/incidents/${i.id}/${name}`, "POST", {}); await loadIncidents(); });
  const button = (i, name, label) => el("button", {class: "small plain", onclick: update(i, name)}, label);
  fill($("#incidents"), incidents, i => el("li", {class: "card"},
    el("b", {}, `${when(i.created_at)} · ${i.status}`),
    el("p", {}, `Email to contacts: ${i.email_status}`),
    i.mailto && el("a", {class: "button danger", href: i.mailto, onclick: () => update(i, "opened")()}, "Open email to contacts"),
    i.status === "active" && !i.mailto && el("p", {}, "Add an emergency contact below to email them."),
    i.status === "active" && i.mailto && button(i, "sent", "I pressed Send"),
    i.share_path && el("p", {}, el("a", {href: i.share_path, target: "_blank"}, "Location link (works on this computer only)")),
    i.share_path && button(i, "stop-sharing", "Stop sharing"),
    i.status === "active" && button(i, "resolved", "I am safe (resolve)"),
    i.status === "active" && button(i, "cancelled", "Cancel (false alarm)")), "No SOS so far.");
}

$("#police").onclick = action(async () => {
  const me = Geo.require();
  fill($("#stations"), [], null, "Searching…");
  let places;
  try { places = await api(`/api/nearby?category=police&lat=${me.lat}&lon=${me.lon}`); }
  catch (error) { fill($("#stations"), [], null, error.message); return; }
  fill($("#stations"), places, p => el("li", {}, el("b", {}, p.name), el("small", {}, `${p.distance_km} km`),
    p.phone ? el("a", {href: telLink(p.phone)}, "Call " + p.phone) : el("small", {}, "Contact number unavailable")),
    "No police stations found within 20 km.");
});

async function loadContacts() {
  const contacts = await api("/api/contacts");
  const form = $("#contact-form");
  fill($("#contacts"), contacts, c => el("li", {}, el("b", {}, c.name), el("small", {}, `${c.email} ${c.phone}`),
    el("button", {class: "link", onclick: () => { for (const k of ["id", "name", "email", "phone"]) form.elements[k].value = c[k]; }}, "Edit"),
    el("button", {class: "link", onclick: action(async () => {
      if (!confirm("Delete this contact?")) return;
      await api("/api/contacts/" + c.id, "DELETE"); await loadContacts(); await loadIncidents();
    })}, "Delete")), "No contacts yet.");
}
onSubmit("#contact-form", async ({id, ...fields}, form) => {
  await api(id ? "/api/contacts/" + id : "/api/contacts", id ? "PUT" : "POST", fields);
  form.reset(); form.elements.id.value = ""; await loadContacts(); await loadIncidents();
});
loadContacts(); loadIncidents();

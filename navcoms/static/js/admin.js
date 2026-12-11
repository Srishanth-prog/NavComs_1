async function load() {
  const alerts = await api("/api/alerts");
  const mark = (a, status) => action(async () => { await api("/api/admin/alerts/" + a.id, "POST", {status}); await load(); });
  fill($("#alert-list"), alerts, a => el("li", {},
    el("b", {}, `${a.code} ${a.category}`), el("small", {}, `${a.status} · ${a.reporter} · ${a.wrongs} said incorrect · ${a.description}`),
    a.status === "reported" && el("button", {class: "small", onclick: mark(a, "verified")}, "Verify"),
    el("button", {class: "small plain", onclick: mark(a, "resolved")}, "Resolve")), "No active alerts.");
  fill($("#reports"), await api("/api/admin/reports"), m => el("li", {},
    el("b", {}, m.sender), el("small", {}, `${m.body} (${m.reports} report)`),
    el("button", {class: "small plain", onclick: action(async () => { await api("/api/messages/" + m.id, "DELETE"); await load(); })}, "Delete message")),
    "No reports.");
}
onSubmit("#reset", async ({user, password}) => {
  await api(`/api/admin/users/${user}/password`, "POST", {password}); toast("Password reset");
});
load(); setInterval(() => load().catch(() => {}), 10000);

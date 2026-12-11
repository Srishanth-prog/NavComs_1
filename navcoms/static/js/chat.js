// The floating chat box. Checks for new messages every 3 seconds.
const chat = {rooms: [], lastId: 0, loading: false};
const currentRoom = () => Number($("#chat-room").value) || null;

async function loadRooms(selectId) {
  chat.rooms = await api("/api/rooms");
  const keep = selectId || currentRoom() || chat.rooms[0]?.id;
  $("#chat-room").replaceChildren(...chat.rooms.map(r =>
    el("option", {value: r.id}, r.name + (r.joined ? "" : " (not joined)") + (r.unread ? ` • ${r.unread}` : ""))));
  $("#chat-room").value = keep;
  const unread = chat.rooms.reduce((sum, r) => sum + r.unread, 0);
  $("#chat-count").textContent = unread; $("#chat-count").hidden = !unread;
}

async function loadMessages() {
  const room = currentRoom();
  if ($("#chat").hidden || !room || chat.loading) return;
  chat.loading = true;
  try {
    const rows = await api(`/api/rooms/${room}/messages?after=${chat.lastId}`);
    if (room !== currentRoom()) return;
    for (const m of rows) {
      if (m.id <= chat.lastId) continue;
      $("#chat-list").append(el("li", {class: (m.mine ? "mine " : "") + (m.is_alert ? "alert-msg" : "")},
        el("b", {}, m.sender), el("small", {}, when(m.created_at)), el("p", {}, m.body),
        !m.mine && el("button", {class: "link", onclick: action(async () => {
          await api(`/api/messages/${m.id}/report`, "POST", {}); toast("Reported to the admin");
        })}, "Report")));
      chat.lastId = m.id;
      $("#chat-list").scrollTop = $("#chat-list").scrollHeight;
    }
  } finally { chat.loading = false; }
}

async function openRoom(id) {
  await api(`/api/rooms/${id}/join`, "POST", {});
  await loadRooms(id);
  chat.lastId = 0; $("#chat-list").replaceChildren();
  $("#chat").hidden = false;
  await loadMessages();
}

$("#chat-toggle").onclick = action(async () => {
  if (!$("#chat").hidden) { $("#chat").hidden = true; return; }
  await loadRooms();
  await openRoom(currentRoom());
});
$("#chat-close").onclick = () => $("#chat").hidden = true;
$("#chat-room").onchange = action(() => openRoom(currentRoom()));
$("#chat-leave").onclick = action(async () => {
  await api(`/api/rooms/${currentRoom()}/leave`, "POST", {});
  $("#chat").hidden = true; await loadRooms(); toast("You left the room");
});
onSubmit("#chat-form", async () => {
  await api(`/api/rooms/${currentRoom()}/messages`, "POST", {message: $("#chat-input").value});
  $("#chat-input").value = "";
  await loadMessages();
});

async function refreshBadge() {
  const count = (await api("/api/notifications")).filter(n => !n.is_read).length;
  $("#unread").textContent = count; $("#unread").hidden = !count;
}
loadRooms(); refreshBadge();
setInterval(() => loadMessages().catch(() => {}), 3000);
setInterval(() => { loadRooms().catch(() => {}); refreshBadge().catch(() => {}); }, 10000);

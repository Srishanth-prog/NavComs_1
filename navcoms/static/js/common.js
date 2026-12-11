// Small helpers shared by every page.
const $ = selector => document.querySelector(selector);

async function api(url, method = "GET", data) {
  const response = await fetch(url, {method,
    headers: {"Content-Type": "application/json", "X-CSRF": $('meta[name="csrf"]').content},
    body: data ? JSON.stringify(data) : undefined});
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "Request failed (" + response.status + ")");
  return result;
}

// Build elements with text nodes only, so user content can never run as HTML.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node[key] = value; else node.setAttribute(key, value);
  }
  node.append(...children.filter(c => c !== null && c !== false && c !== ""));
  return node;
}

function fill(list, items, render, emptyText) {
  list.replaceChildren(...(items.length ? items.map(render) : [el("li", {class: "hint"}, emptyText)]));
}

let toastTimer;
function toast(message) {
  const box = $("#toast");
  box.textContent = message; box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.hidden = true, 4000);
}

// Wrap a click handler so that errors are always shown to the user.
const action = work => async event => {
  try { await work(event); } catch (error) { toast(error.message); }
};

function onSubmit(selector, work) {
  $(selector).addEventListener("submit", action(async event => {
    event.preventDefault();
    await work(Object.fromEntries(new FormData(event.target)), event.target);
  }));
}

const when = iso => new Date(iso).toLocaleString();
// Only digits and + go into a tel: link.
const telLink = phone => "tel:" + phone.split(/[;,]/)[0].replace(/[^+\d]/g, "");

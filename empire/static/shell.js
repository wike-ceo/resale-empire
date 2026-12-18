// Persistent preferences are deliberately limited to two non-sensitive choices.
const paths = {
  home: "M3 3h7v8H3z M14 3h7v5h-7z M3 15h7v6H3z M14 12h7v9h-7z",
  radar: "M12 3a9 9 0 1 0 9 9 M12 7a5 5 0 1 0 5 5 M12 12l8-8 M18 4h2v2",
  globe: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M3 12h18 M12 3q-8 9 0 18 8-9 0-18",
  pulse: "M2 12h5l3-9 4 18 3-9h5",
  wallet: "M20 7H5a2 2 0 0 1 0-4h13v4 M3 5v13q0 2 2 2h15V7 M21 11h-6v5h6z",
  box: "M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5",
  ledger: "M5 3h14v18l-3-2-4 2-4-2-3 2z M9 8h6 M9 12h6 M9 16h3",
  star: "M12 2l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z",
  bell: "M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 20q2 3 4 0M12 1v2",
  chart: "M4 3v17h17 M8 15v-3 M13 15V6 M18 15V9",
  lab: "M9 3h6 M10 3v6L4 19q-1 2 2 2h12q3 0 2-2L14 9V3 M8 14h8",
  server: "M3 4h18v6H3z M3 14h18v6H3z M7 7h1 M7 17h1",
  settings:
    "M4 6h4m4 0h8M4 12h10m4 0h2M4 18h3m4 0h9 M12 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M18 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M11 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1 1 M18 18l1 1 M5 19l1-1 M18 6l1-1",
  moon: "M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12",
  menu: "M3 6h18M3 12h18M3 18h18",
  exit: "M10 4H4v16h6M9 12h12m-5-5 5 5-5 5",
  scan: "M20 9a8 8 0 0 0-14-3L3 9m0-5v5h5 M4 15a8 8 0 0 0 14 3l3-3m0 5v-5h-5",
  arrow: "M4 16l6-6 4 4 7-8 M15 6h6v6",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l4 2",
  list: "M3 5h1m4 0h13M3 12h1m4 0h13M3 19h1m4 0h13",
  table: "M3 4h18v16H3z M3 9h18 M3 14h18 M10 9v11",
  headphones: "M4 15v-3a8 8 0 1 1 16 0v3 M4 13h4v8H5l-1-2z M20 13h-4v8h3l1-2z",
  game: "M9 7h6q5-2 6 5l1 6q-1 3-4 1l-3-3H9l-3 3q-3 2-4-1l1-6q1-7 6-5 M6 12h4m-2-2v4 M15 12h.2M18 10h.2",
  camera: "M3 7h4l2-3h6l2 3h4v13H3zM16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0",
  laptop: "M4 17V5h16v12 M2 17h20l-2 3H4z",
  mobile: "M6 3h12v18H6z M11 18h2",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6",
  flag: "M5 22V4q3-3 7 0t7 0v10q-3 3-7 0t-7 0",
  compare: "M5 3h5v18H5z M14 3h5v18h-5z",
};
function svgNode(tag, props = {}) {
  const x = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(props)) x.setAttribute(k, v);
  return x;
}
function icon(name) {
  const s = svgNode("svg", { viewBox: "0 0 24 24", class: "ico", "aria-hidden": "true" });
  s.append(svgNode("path", { d: paths[name] || paths.box }));
  return s;
}
function ui(tag, cls, text = "") {
  const x = node(tag, text);
  x.className = cls;
  return x;
}
function pill(text, tone = "") {
  return ui("span", "chip " + tone, text);
}
function empty(title, hint = "") {
  const box = ui("div", "empty");
  box.append(icon("pulse"), node("strong", title));
  if (hint) box.append(node("small", hint));
  return box;
}
function amountTone(v) {
  return v > 0 ? "gain" : v < 0 ? "loss" : "";
}
function riskLabel(v) {
  return v.risk.length ? v.risk.join(", ") : v.missing.length ? "Evidencia limitada" : "Sin señales";
}
function productIcon(text) {
  const kind =
    [
      [/foto|cámara|canon|nikon|fuji/i, "camera"],
      [/audio|auricular|bose/i, "headphones"],
      [/consola|ps5|switch|juego/i, "game"],
      [/móvil|iphone|teléfono/i, "mobile"],
      [/portátil|macbook|informática/i, "laptop"],
    ].find(([pattern]) => pattern.test(text))?.[1] || "box";
  const x = ui("span", "productIcon " + kind);
  x.append(icon(kind));
  return x;
}
function tip(text) {
  const box = ui("span", "help");
  const button = action("?", () =>
    button.setAttribute("aria-expanded", button.getAttribute("aria-expanded") !== "true" ? "true" : "false"),
  );
  button.setAttribute("aria-label", text);
  button.onblur = () => button.setAttribute("aria-expanded", "false");
  button.onkeydown = (e) => {
    if (e.key === "Escape") button.blur();
  };
  box.append(button, ui("span", "tooltip", text));
  return box;
}
function table(headers, rows, caption) {
  if (!rows.length) return empty("Sin registros", "Prueba otro filtro o periodo.");
  const wrap = ui("div", "tableWrap");
  wrap.tabIndex = 0;
  wrap.setAttribute("aria-label", caption);
  const t = node("table", ""),
    head = t.createTHead().insertRow(),
    body = t.createTBody();
  t.setAttribute("aria-label", caption);
  for (const h of headers) {
    const th = node("th", h);
    th.scope = "col";
    head.append(th);
  }
  for (const cells of rows) {
    const row = body.insertRow();
    cells.forEach((value, i) => {
      const td = row.insertCell();
      td.dataset.label = headers[i];
      td.append(value ?? "—");
    });
  }
  wrap.append(t);
  return wrap;
}
function formFields(root, fields) {
  root.replaceChildren();
  for (const [key, label, options, meta = {}] of fields) {
    const wrapper = node("label", label);
    const input = document.createElement(Array.isArray(options) ? "select" : "input");
    input.name = key;
    if (Array.isArray(options))
      for (const opt of options) {
        const [v, l] = Array.isArray(opt) ? opt : [opt, opt];
        input.add(new Option(l, v));
      }
    else input.type = options || "text";
    Object.assign(input, meta);
    wrapper.append(input);
    root.append(wrapper);
  }
}
function formValues(form) {
  const values = {};
  for (const [k, v] of new FormData(form)) {
    if (typeof v !== "string" || !v.trim()) continue;
    const field = form.elements.namedItem(k);
    values[k] = field.type === "checkbox" ? true : field.type === "number" ? Number(v) : v.trim();
  }
  return values;
}
function remember(k, value) {
  try {
    localStorage.setItem("re." + k, value);
  } catch {}
}
function preference(k, valid) {
  try {
    const v = localStorage.getItem("re." + k);
    if (valid.includes(v)) return v;
  } catch {}
  return valid[0];
}
const media = matchMedia("(prefers-color-scheme: light)");
function applyTheme(mode) {
  const light = mode === "light" || (mode === "auto" && media.matches);
  document.documentElement.dataset.theme = light ? "light" : "dark";
  el("appearance").value = mode;
  el("theme").replaceChildren(icon(light ? "moon" : "sun"));
  if (dashboard) paintCharts();
}
applyTheme(preference("theme", ["dark", "light", "auto"]));
el("appearance").onchange = (e) => {
  remember("theme", e.target.value);
  applyTheme(e.target.value);
};
el("theme").onclick = () => {
  el("appearance").value = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  el("appearance").dispatchEvent(new Event("change"));
};
media.onchange = () => applyTheme(el("appearance").value);
for (const brand of document.querySelectorAll(".brand")) {
  const mark = svgNode("svg", { viewBox: "0 0 34 32", "aria-hidden": "true" });
  mark.append(
    svgNode("path", { d: "M1 28V18L8 13V28ZM12 28V10L19 5V28ZM23 28V12L30 7V28Z M22 3H33V14L30 11V6H25Z" }),
  );
  const title = node("strong", "Resale ");
  title.append(node("span", "Empire"));
  brand.append(mark, title);
}
const routes = {
  home: ["Inicio", "home", "Resumen del negocio", "Tu actividad comercial de un vistazo."],
  opportunities: [
    "Oportunidades",
    "radar",
    "Oportunidades",
    "Compara anuncios, costes y señales de demanda.",
  ],
  markets: ["Mercados", "globe", "Explorador de mercados", "Categorías y productos de la muestra local."],
  intelligence: [
    "Inteligencia",
    "pulse",
    "Inteligencia comercial",
    "Probabilidades desde la primera oferta observada. Cobertura parcial.",
  ],
  capital: [
    "Capital",
    "wallet",
    "Capital y optimización",
    "Distingue los saldos actuales de las carteras hipotéticas.",
  ],
  inventory: ["Inventario", "box", "Inventario", "Coste acumulado, tiempo y estrategia de salida."],
  ledger: [
    "Operaciones",
    "ledger",
    "Historial de operaciones",
    "Libro local · Fechas UTC e importes efectivos.",
  ],
  following: [
    "Favoritos",
    "star",
    "Favoritos y seguimiento",
    "Última observación, variaciones y avisos vinculados.",
  ],
  notifications: ["Notificaciones", "bell", "Notificaciones", "Historial local y estado del transporte."],
  learning: [
    "Rendimiento",
    "chart",
    "Aprendizaje y rendimiento",
    "Resultados, errores de predicción y versiones.",
  ],
  simulation: [
    "Simulador",
    "lab",
    "Simulador comercial",
    "Las pruebas se mantienen fuera del libro contable.",
  ],
  system: ["Estado del sistema", "server", "Estado del sistema", "Supervisión, conexiones y consumo."],
  preferences: [
    "Configuración",
    "settings",
    "Configuración",
    "Preferencias del panel y límites de operación.",
  ],
};
let currentRoute = "home";
function routeButton(id, label) {
  const b = node("button", label || routes[id][0]);
  b.type = "button";
  b.dataset.route = id;
  b.prepend(icon(routes[id][1]));
  return b;
}
for (const nav of document.querySelectorAll("#rail nav,#drawer nav")) {
  for (const key in routes) {
    const group = { home: "Principal", capital: "Gestión", learning: "Análisis", system: "Sistema" }[key];
    if (group) nav.append(ui("small", "group", group));
    nav.append(routeButton(key));
  }
}
function openMenu() {
  el("drawer").showModal();
}
el("menu").onclick = openMenu;
for (const k of ["home", "opportunities", "inventory", "notifications"])
  el("dock").append(routeButton(k, { opportunities: "Ofertas", notifications: "Avisos" }[k]));
const more = action("Más", openMenu);
more.prepend(icon("menu"));
el("dock").append(more);
el("exitMobile").onclick = logout;
for (const [id, key] of Object.entries({
  menu: "menu",
  bell: "bell",
  edit: "settings",
  exit: "exit",
  scan: "scan",
  showFilters: "settings",
}))
  el(id).prepend(icon(key));
for (const d of document.querySelectorAll("dialog")) {
  if (!d.hasAttribute("aria-label") && d.querySelector("h2")) {
    const title = d.querySelector("h2");
    if (!title.id) title.id = d.id + "Heading";
    d.setAttribute("aria-labelledby", title.id);
  }
}
function navigate(id, focus = true) {
  if (!Object.hasOwn(routes, id)) id = "home";
  el("drawer").close();
  currentRoute = id;
  el("runControls").hidden = !["home", "system"].includes(id);
  for (const page of document.querySelectorAll(".view")) page.hidden = page.id !== id;
  for (const b of document.querySelectorAll("[data-route]")) {
    if (b.dataset.route === id) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  }
  const [name, , title, desc] = routes[id];
  el("crumb").textContent = name;
  el("pageTitle").textContent = title;
  el("subtitle").textContent = desc;
  document.title = title + " · Resale Empire";
  if (focus) {
    el("pageTitle").focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
  if (dashboard) renderActive();
}
document.addEventListener("click", (event) => {
  const b = event.target.closest("[data-route],[data-close],[data-config]");
  if (!b) return;
  if (b.hasAttribute("data-close")) b.closest("dialog").close();
  else if (b.dataset.config) configureAt(b.dataset.config);
  else if (dashboard) {
    if (location.hash !== "#" + b.dataset.route) location.hash = b.dataset.route;
    else navigate(b.dataset.route);
  }
});
function go(id) {
  if (location.hash === "#" + id) navigate(id);
  else location.hash = id;
}
window.addEventListener("hashchange", () => {
  if (dashboard && location.hash !== "#content") navigate(location.hash.slice(1));
});
let toastTimer;
function notify(text) {
  clearTimeout(toastTimer);
  el("notice").textContent = text;
  toastTimer = setTimeout(() => {
    if (el("notice").textContent === text) el("notice").textContent = "";
  }, 4500);
}
function renderActive() {
  const pages = {
    home: renderHome,
    ledger: renderLedger,
    notifications: renderInbox,
    following: renderFollowing,
    intelligence: renderHorizon,
    markets: renderMarkets,
    capital: renderCapital,
    learning: renderLearning,
    system: renderSystem,
  };
  pages[currentRoute]?.(dashboard);
}
function renderShell(data, first) {
  const origins = [
    ...new Set([
      ...data.summary.origins,
      ...data.performance.groups.map((g) => g.origin),
      ...data.performance.concentration.map((g) => g.origin),
    ]),
  ];
  el("origin").textContent = origins.includes("sintético")
    ? origins.length > 1
      ? "Mixto · sintéticos"
      : "Datos sintéticos"
    : origins.join(" · ") || "Libro local";
  el("monitorLink").classList.toggle("live", data.health.running);
  el("bell").replaceChildren(icon("bell"));
  if (data.summary.unread) el("bell").append(ui("b", "badge", Math.min(data.summary.unread, 99)));
  el("effective").textContent = el("range").textContent;
  el("cashLink").textContent = data.health.observation ? "Observación · sin operaciones" : money(data.capital.available) + " disponibles →";
  el("disk").textContent =
    "Base de datos local · " +
    (data.summary.db_bytes / 1048576).toFixed(2) +
    " MB. Última copia sin verificar.";
  if (first) navigate(location.hash.slice(1));
  else renderActive();
}

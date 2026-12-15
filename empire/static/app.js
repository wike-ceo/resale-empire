function money(cents) {
  return cents == null ? "Sin datos" : new Intl.NumberFormat("es-ES", {
    style: "currency", currency: "EUR"
  }).format(cents / 100);
}

function node(tag, value) {
  const element = document.createElement(tag);
  element.textContent = value;
  return element;
}

function renderListing(item, evaluation, showHistory) {
  const card = document.createElement("article");
  card.append(node("small", item.category + " · " + item.state), node("h3", item.title),
    node("p", item.description));
  const stats = document.createElement("dl");
  for (const [label, amount] of [["Anuncio", item.price], ["Coste total", evaluation.cost],
    ["Reventa estimada", evaluation.estimate], ["Margen neto", evaluation.margin],
    ["Venta confirmada", item.sale_price]]) {
    stats.append(node("dt", label), node("dd", money(amount)));
  }
  card.append(stats, node("p", "Confianza " + evaluation.confidence + " · " + evaluation.score + "/100"));
  card.append(node("small", evaluation.comparable_count + " ventas comparables"));
  if (evaluation.days_mean != null) card.append(node("small", "Media observada: " + evaluation.days_mean + " días"));
  if (evaluation.risk.length) card.append(node("p", "Riesgo: " + evaluation.risk.join(", ")));
  for (const reason of evaluation.missing) card.append(node("small", reason));
  if (evaluation.roi != null) card.append(node("p", "Rentabilidad estimada " + evaluation.roi + " %"));
  if (evaluation.opportunity) card.classList.add("opportunity");
  const button = node("button", "Ver historial");
  button.addEventListener("click", () => showHistory(item.external_id));
  card.append(button);
  return card;
}

const el = id => document.getElementById(id);
let session, dashboard, refreshId = 0;
const date = iso => iso ? new Date(iso).toLocaleString("es-ES") : "Sin consultas";

function logout() {
  session?.abort.abort();
  session = dashboard = null;
  refreshId++;
  el("settings").close();
  el("history").close();
  for (const id of ["cards","alerts","timeline","fields","health","notice","invalid","running","last","count","budget","matches","alertTitle"]) el(id).replaceChildren();
  el("login").hidden = false;
  el("desk").hidden = el("exit").hidden = true;
}

async function api(path, method = "GET", data = null) {
  const active = session;
  const headers = {Authorization: "Bearer " + active.token};
  if (data) headers["Content-Type"] = "application/json";
  const result = await fetch("/api/" + path, {method, headers, signal: active.abort.signal,
    credentials: "omit", redirect: "error", body: data ? JSON.stringify(data) : null});
  if (active !== session) throw new DOMException("Cancelado", "AbortError");
  if (result.status === 401) {
    logout();
    el("notice").textContent = "Token inválido. Vuelve a entrar.";
  }
  if (!result.ok) throw new Error("Solicitud rechazada");
  return path === "events" ? result : result.json();
}

function report(error) {
  if (error.name !== "AbortError" && session) el("notice").textContent = "No se pudo completar la operación. Revisa el monitor y vuelve a intentarlo.";
}

async function historyFor(id) {
  try {
    const rows = await api("history/" + encodeURIComponent(id));
    el("timeline").replaceChildren(...rows.map(row => node("p",
      [date(row.observed), row.state, row.present ? money(row.price) : "Ausente en origen",
       row.sale_price ? "Venta " + money(row.sale_price) : "", row.favorites == null ? "" : row.favorites + " favoritos"].filter(Boolean).join(" · "))));
    el("history").showModal();
  } catch (e) { report(e); }
}

async function refresh() {
  const request = ++refreshId;
  const next = await api("dashboard");
  if (request !== refreshId) return;
  dashboard = next;
  const {health, rows, alerts, settings} = next;
  el("desk").hidden = el("exit").hidden = false;
  el("login").hidden = true;
  el("notice").textContent = "";
  el("running").textContent = health.busy ? "Consultando…" : health.running ? "Activo" : "En pausa";
  el("toggle").textContent = health.running ? "Detener monitor" : "Iniciar monitor";
  el("last").textContent = date(health.last_success);
  el("count").textContent = health.count ?? "—";
  el("budget").textContent = money(settings.budget);
  el("health").textContent = (health.error ? "Último fallo de " + health.error + ". " : "") +
    "Fallos acumulados: " + health.failures + " · Intervalo: " + settings.interval + " s";
  el("alertTitle").textContent = "Alertas registradas (" + alerts.length + ")";
  el("alerts").replaceChildren(...alerts.map(a => node("p", date(a.observed) + " · " + a.title +
      " · Margen estimado " + money(a.margin) + " · " + a.score + "/100")));
  el("matches").textContent = "Anuncios filtrados (" + rows.length + ")";
  el("cards").replaceChildren(...rows.map(({item,value}) => renderListing(item,value,historyFor)));
  if (!rows.length) el("cards").append(node("p",health.last_success ?
    "Sin coincidencias. Revisa los filtros." : "Pulsa «Consultar ahora» para cargar los datos de ejemplo."));
}

async function watch(active) {
  while (active === session) {
    let reader;
    try {
      const feed = await api("events");
      reader = feed.body.getReader();
      const decoder = new TextDecoder();
      let pending = "";
      while (active === session) {
        const {done,value} = await reader.read();
        if (done) break;
        pending += decoder.decode(value, {stream:true});
        const messages = pending.split("\n\n");
        pending = messages.pop();
        if (messages.some(msg => msg.startsWith("data: "))) await refresh();
      }
    } catch (e) { report(e); }
    finally { if (reader) await reader.cancel().catch(() => {}); }
    await new Promise(resolve => setTimeout(resolve, 2000));
  }
}

el("login").addEventListener("submit", async event => {
  event.preventDefault();
  session?.abort.abort();
  const active = session = {token:el("token").value,abort:new AbortController()};
  el("token").value = "";
  try {
    await refresh();
    if (active === session) watch(active);
  } catch (e) { report(e); }
});
el("exit").addEventListener("click", logout);
window.addEventListener("pagehide", logout);
el("close").addEventListener("click", () => el("history").close());
el("cancel").addEventListener("click", () => el("settings").close());

for (const id of ["scan","toggle"]) el(id).addEventListener("click", async () => {
  el(id).disabled = true;
  try {
    await api(id === "scan" ? id : dashboard.health.running ? "stop" : "start","POST");
    await refresh();
  } catch (e) { report(e); } finally { el(id).disabled = false; }
});

const fields = {
  query:"Texto",categories:"Categorías",states:"Estados",risk_words:"Palabras de riesgo",
  budget:"Presupuesto",minimum:"Precio mínimo",maximum:"Precio máximo",shipping:"Envío",
  protection:"Protección",repair:"Reparación",selling:"Gastos de venta",
  interval:"Intervalo (s)",min_score:"Puntuación mínima",margin:"Peso · margen",
  turnover:"Peso · rotación",safety:"Peso · seguridad",capital:"Peso · capital",quality:"Peso · calidad"
};
const costs = new Set(["budget","minimum","maximum","shipping","protection","repair","selling"]);

el("edit").addEventListener("click", () => {
  const cfg = dashboard.settings;
  el("invalid").textContent = "";
  el("fields").replaceChildren();
  for (const [key,label] of Object.entries(fields)) {
    const wrapper = node("label",label);
    const input = document.createElement("input");
    input.name = key;
    const value = cfg[key] ?? cfg.weights[key];
    if (typeof value === "number") {
      input.type = "number";
      input.required = true;
      input.min = key === "interval" ? 5 : key === "budget" ? 0.01 : 0;
      input.max = costs.has(key) ? 1000000 : key === "interval" ? 86400 : 100;
      input.step = costs.has(key) ? 0.01 : 1;
      input.value = costs.has(key) ? value / 100 : value;
    } else input.value = Array.isArray(value) ? value.join(", ") : value;
    if (key === "states") input.placeholder = "disponible, reservado…";
    wrapper.append(input);
    el("fields").append(wrapper);
  }
  el("settings").showModal();
});
el("config").addEventListener("submit", async event => {
  event.preventDefault();
  const cfg = {weights:{}};
  for (const [key,value] of new FormData(event.target)) {
    if (key in dashboard.settings.weights) cfg.weights[key] = Number(value);
    else if (costs.has(key)) cfg[key] = Math.round(Number(value)*100);
    else if (key === "query") cfg[key] = value;
    else if (Array.isArray(dashboard.settings[key])) cfg[key] = value.split(",").map(s => s.trim()).filter(Boolean);
    else cfg[key] = Number(value);
  }
  try {
    await api("settings","PUT",cfg);
    el("settings").close();
    await refresh();
  } catch {
    el("invalid").textContent = "No se pudo guardar. Comprueba los importes, pesos y estados.";
  }
});

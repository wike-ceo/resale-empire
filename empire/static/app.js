const euros = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" });
function money(cents) {
  return cents == null ? "Sin datos" : euros.format(cents / 100);
}

function node(tag, value) {
  const element = document.createElement(tag);
  element.textContent = value;
  return element;
}

function renderListing(item, evaluation, showHistory) {
  const card = document.createElement("article");
  card.dataset.listing = item.external_id;
  card.append(
    node("small", item.category + " · " + item.state),
    node("h3", item.title),
    node("p", item.description),
  );
  insight(card, item, evaluation);
  const stats = document.createElement("dl");
  for (const [label, amount] of [
    ["Anuncio", item.price],
    ["Coste total", evaluation.cost],
    ["Reventa estimada", evaluation.estimate],
    ["Margen neto", evaluation.margin],
    ["Venta confirmada", item.sale_price],
  ]) {
    stats.append(node("dt", label), node("dd", money(amount)));
  }
  card.append(node("small", item.origin + " · " + item.platform + " · Precio " + evaluation.price_status));
  if (evaluation.deductions)
    stats.append(node("dt", "Comisión y depreciación"), node("dd", money(evaluation.deductions)));
  card.append(stats, node("p", "Confianza " + evaluation.confidence + " · " + evaluation.score + "/100"));
  card.append(node("small", evaluation.comparable_count + " ventas comparables"));
  if (evaluation.days_mean != null)
    card.append(node("small", "Media observada: " + evaluation.days_mean + " días"));
  if (evaluation.daily != null)
    card.append(
      node("small", "Estimación " + money(evaluation.daily) + "/día · " + evaluation.roi_daily + " % diario"),
    );
  card.append(
    node(
      "small",
      "Oferta activa: " + evaluation.supply + " · Liquidez " + evaluation.components.turnover + "/100",
    ),
  );
  if (item.favorites != null)
    card.append(
      node(
        "small",
        item.favorites +
          " favoritos" +
          (evaluation.favorites_delta == null ? "" : " · Variación " + evaluation.favorites_delta),
      ),
    );
  if (evaluation.inferred)
    card.append(
      node("small", "Identificación estimada por título: " + evaluation.identity.slice(2).join(" ")),
    );
  if (evaluation.cheaper != null)
    card.append(node("small", "Precios confirmados inferiores: " + evaluation.cheaper));
  if (evaluation.popularity != null)
    card.append(node("small", "Supera en favoritos al " + evaluation.popularity + " % de comparables"));
  if (evaluation.trend != null)
    card.append(
      node(
        "small",
        "Mediana de ventas · últimos 45 días frente a los 45 previos: " + evaluation.trend + " %",
      ),
    );
  if (evaluation.change)
    card.append(
      node(
        "strong",
        (evaluation.change < 0 ? "Rebaja de " : "Subida de ") + money(Math.abs(evaluation.change)),
      ),
    );
  if (evaluation.hints.length) card.append(node("p", evaluation.hints.join(" · ")));
  if (!evaluation.affordable || !evaluation.in_range)
    card.append(node("small", "Fuera del límite de compra"));
  if (evaluation.risk.length) card.append(node("p", "Riesgo: " + evaluation.risk.join(", ")));
  for (const reason of evaluation.missing) card.append(node("small", reason));
  if (evaluation.roi != null) card.append(node("p", "Rentabilidad estimada " + evaluation.roi + " %"));
  if (evaluation.opportunity) card.classList.add("opportunity");
  const button = node("button", "Ver historial");
  button.addEventListener("click", () => showHistory(item.external_id));
  const controls = node("div", "");
  controls.className = "controls";
  controls.append(button);
  const saved = dashboard.favorites.some((f) => f.item === item.external_id);
  controls.append(favoriteButton(item.external_id, saved));
  photo(controls, item.image_url);
  if (item.url) controls.append(link(item));
  if (!evaluation.owned && item.state === "disponible")
    controls.append(
      action("Registrar compra", () =>
        movement(
          "buy",
          item.external_id,
          item.price,
          evaluation.decision === "discard" ? null : evaluation.prediction,
        ),
      ),
    );
  if (evaluation.opportunity) card.append(node("strong", "Oportunidad · " + evaluation.confidence));
  analyticsCard(card, item, evaluation);
  card.append(controls);
  return card;
}

const el = (id) => document.getElementById(id);
let session,
  dashboard,
  refreshId = 0;
const date = (iso) => (iso ? new Date(iso).toLocaleString("es-ES") : "Sin consultas");

function logout() {
  session?.abort.abort();
  session = dashboard = null;
  resetPanel();
  resetCommercial();
  resetNotices();
  refreshId++;
  el("settings").close();
  el("history").close();
  el("movement").close();
  el("movementForm").reset();
  draft = null;
  paging.page = paging.alert_page = paging.catalog_page = paging.stock_page = 1;
  for (const id of [
    "analytics",
    "pageReport",
    "watch",
    "usage",
    "sources",
    "prospects",
    "policy",
    "searchRows",
    "limitRows",
  ])
    el(id).replaceChildren();
  el("mode").value = "all";
  el("order").value = "score";
  for (const id of [
    "movementTitle",
    "movementNote",
    "tradeError",
    "balances",
    "range",
    "rangeInfo",
    "sales",
    "queue",
    "stock",
    "stockTitle",
    "cashChart",
    "journal",
    "sectors",
    "catalog",
    "catalogPager",
    "stockPager",
    "alertPager",
    "pager",
    "historyPager",
    "salePager",
  ])
    el(id).replaceChildren();
  for (const id of [
    "cards",
    "alerts",
    "timeline",
    "fields",
    "health",
    "notice",
    "invalid",
    "running",
    "last",
    "count",
    "budget",
    "matches",
    "alertTitle",
  ])
    el(id).replaceChildren();
  el("login").hidden = false;
  el("token").focus();
  el("desk").hidden = el("exit").hidden = true;
}

async function api(path, method = "GET", data = null, signal = null) {
  const active = session;
  const headers = { Authorization: "Bearer " + active.token };
  if (data) headers["Content-Type"] = "application/json";
  const result = await fetch("/api/" + path, {
    method,
    headers,
    signal: signal && AbortSignal.any ? AbortSignal.any([signal, active.abort.signal]) : active.abort.signal,
    credentials: "omit",
    redirect: "error",
    body: data ? JSON.stringify(data) : null,
  });
  if (active !== session) throw new DOMException("Cancelado", "AbortError");
  if (result.status === 401) {
    logout();
    el("notice").textContent = "Token inválido. Vuelve a entrar.";
  }
  if (!result.ok) throw new Error("Solicitud rechazada");
  if (path === "events") return result;
  const body = await result.json();
  if (active !== session) throw new DOMException("Cancelado", "AbortError");
  return body;
}

function report(error) {
  if (error.name !== "AbortError" && session)
    el("notice").textContent = "No se pudo completar la operación. Revisa el monitor y vuelve a intentarlo.";
}

async function historyFor(id, page = 1, salePage = 1) {
  try {
    const key = encodeURIComponent(id);
    const [rows, sales] = await Promise.all([
      api("history/" + key + "?page=" + page + "&size=20"),
      api("sales/" + key + "?page=" + salePage + "&size=20"),
    ]);
    el("timeline").replaceChildren(
      graph(
        rows
          .filter((r) => r.present && r.price_status === "confirmado")
          .map((r) => r.price)
          .reverse(),
        "Precio confirmado",
      ),
      ...rows.map((row) =>
        node(
          "p",
          [
            date(row.observed),
            row.origin,
            row.state,
            row.present ? money(row.price) + " · " + row.price_status : "Ausente en origen",
            row.sale_price ? "Venta " + money(row.sale_price) : "",
            row.favorites == null ? "" : row.favorites + " favoritos",
          ]
            .filter(Boolean)
            .join(" · "),
        ),
      ),
    );
    el("sales").replaceChildren(
      ...sales.map((s) =>
        node(
          "p",
          [
            s.origin,
            s.platform,
            s.sold_at ? date(s.sold_at) : "Fecha sin datos",
            money(s.amount),
            s.days == null ? "Duración sin datos" : s.days + " días",
          ].join(" · "),
        ),
      ),
    );
    if (!sales.length) el("sales").append(node("p", "Sin ventas en esta página"));
    pager("historyPager", page, rows.length === 20, (n) => historyFor(id, n, salePage));
    pager("salePager", salePage, sales.length === 20, (n) => historyFor(id, page, n));
    if (!el("history").open) el("history").showModal();
  } catch (e) {
    report(e);
  }
}

let inflight;
async function refresh(rowsOnly = false) {
  const request = ++refreshId;
  const params = new URLSearchParams({
    ...paging,
    filters: JSON.stringify(browserFilters()),
    watch: el("watch").value,
    mode: el("mode").value,
    order: el("order").value,
  });
  if (rowsOnly && dashboard) params.set("rows_only", "true");
  inflight?.abort();
  inflight = new AbortController();
  el("cards").setAttribute("aria-busy", "true");
  let next;
  try {
    next = await api("dashboard?" + params, "GET", null, inflight.signal);
  } catch (e) {
    if (e.name === "AbortError") return;
    throw e;
  } finally {
    if (request === refreshId) el("cards").removeAttribute("aria-busy");
  }
  const first = !dashboard;
  if (request !== refreshId) return;
  if (!next.summary) {
    if (next.health.revision !== dashboard.health.revision) return refresh();
    Object.assign(dashboard, { rows: next.rows, total: next.total });
    offerPager(next.total);
    renderOffers(dashboard);
    return;
  }
  dashboard = next;
  renderBusiness(next);
  renderTracking(next);
  renderAnalytics(next);
  renderCommercial(next);
  renderTransport(next);
  const { health, alerts, settings } = next;
  el("desk").hidden = el("exit").hidden = false;
  el("login").hidden = true;
  el("notice").textContent = "";
  el("running").textContent = health.busy ? "Consultando…" : health.running ? "Activo" : "En pausa";
  el("toggle").textContent = health.running ? "Detener monitor" : "Iniciar monitor";
  el("last").textContent = date(health.last_success || next.service.last_success);
  el("count").textContent = health.count ?? "—";
  el("budget").textContent = money(settings.budget);
  el("health").textContent =
    (health.error ? "Último fallo de " + health.error + ". " : "") +
    "Fallos acumulados: " +
    health.failures +
    " · Intervalo: " +
    settings.interval +
    " s";
  el("alertTitle").textContent = "Alertas registradas (" + next.alert_count + ")";
  el("alerts").replaceChildren(
    ...alerts.map((a) => {
      const line = node(
        "p",
        [date(a.observed), a.origin, a.title, "Margen estimado " + money(a.margin), a.score + "/100"].join(
          " · ",
        ),
      );
      alertDetails(line, a);
      decisionControls(line, a);
      if (a.url) line.append(link(a));
      return line;
    }),
  );
  renderOffers(next);
  renderShell(next, first);
}

async function watch(active) {
  let reconnect = false;
  while (active === session) {
    let reader;
    try {
      const feed = await api("events");
      reader = feed.body.getReader();
      const decoder = new TextDecoder();
      let pending = "";
      while (active === session) {
        const { done, value } = await reader.read();
        if (done) break;
        pending += decoder.decode(value, { stream: true });
        const messages = pending.split("\n\n");
        pending = messages.pop();
        if (
          messages.some(
            (msg) =>
              msg.startsWith("data: ") && (reconnect || Number(msg.slice(6)) !== dashboard?.health.revision),
          )
        ) {
          await refresh();
          reconnect = false;
        }
      }
    } catch (e) {
      report(e);
    } finally {
      if (reader) await reader.cancel().catch(() => {});
    }
    reconnect = true;
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
}

el("login").addEventListener("submit", async (event) => {
  event.preventDefault();
  session?.abort.abort();
  el("notice").textContent = "Abriendo el panel…";
  const active = (session = { token: el("token").value, abort: new AbortController() });
  el("token").value = "";
  try {
    await refresh();
    if (active === session) watch(active);
  } catch (e) {
    report(e);
  }
});
el("exit").addEventListener("click", logout);
window.addEventListener("pagehide", logout);
el("close").addEventListener("click", () => el("history").close());
el("cancel").addEventListener("click", () => el("settings").close());

for (const id of ["scan", "toggle"])
  el(id).addEventListener("click", async () => {
    el(id).disabled = true;
    try {
      await api(id === "scan" ? id : dashboard.health.running ? "stop" : "start", "POST");
      await refresh();
    } catch (e) {
      report(e);
    } finally {
      el(id).disabled = false;
    }
  });

const fields = {
  query: "Texto",
  categories: "Categorías",
  states: "Estados",
  risk_words: "Palabras de riesgo",
  budget: "Coste máximo por operación",
  reserve: "Reserva de caja",
  other: "Otros gastos",
  min_profit: "Beneficio mínimo",
  min_roi_bps: "Rentabilidad mínima (%)",
  adaptive: "Adaptar al saldo",
  notifications: "Telegram (si está configurado)",
  retention: "Retención (días)",
  minimum: "Precio mínimo",
  maximum: "Precio máximo",
  shipping: "Envío",
  protection: "Protección",
  repair: "Reparación",
  selling: "Gastos de venta",
  interval: "Intervalo (s)",
  min_score: "Puntuación mínima",
  margin: "Peso · margen",
  turnover: "Peso · rotación",
  safety: "Peso · seguridad",
  capital: "Peso · capital",
  quality: "Peso · calidad",
};
const costs = new Set([
  "budget",
  "reserve",
  "other",
  "min_profit",
  "min_roi_bps",
  "minimum",
  "maximum",
  "shipping",
  "protection",
  "repair",
  "selling",
]);

el("edit").addEventListener("click", () => {
  const cfg = dashboard.settings;
  el("invalid").textContent = "";
  el("fields").replaceChildren();
  for (const [key, label] of Object.entries(fields)) {
    const wrapper = node("label", label);
    const input = document.createElement("input");
    input.name = key;
    const value = cfg[key] ?? cfg.weights[key];
    if (typeof value === "boolean") {
      input.type = "checkbox";
      input.checked = value;
    } else if (typeof value === "number") {
      input.type = "number";
      input.required = true;
      input.min = key === "retention" ? 1 : key === "interval" ? 5 : key === "budget" ? 0.01 : 0;
      input.max =
        key === "retention"
          ? 3650
          : key === "min_roi_bps"
            ? 10000
            : costs.has(key)
              ? 1000000
              : key === "interval"
                ? 86400
                : 100;
      input.step = costs.has(key) ? 0.01 : 1;
      input.value = costs.has(key) ? value / 100 : value;
    } else input.value = Array.isArray(value) ? value.join(", ") : value;
    if (key === "states") input.placeholder = "disponible, reservado…";
    wrapper.append(input);
    el("fields").append(wrapper);
  }
  editPolicy(cfg);
  el("settings").showModal();
});
el("config").addEventListener("submit", async (event) => {
  event.preventDefault();
  const cfg = { weights: {}, adaptive: false, notifications: false };
  for (const [key, value] of new FormData(event.target)) {
    if (key === "adaptive" || key === "notifications") cfg[key] = true;
    else if (key in dashboard.settings.weights) cfg.weights[key] = Number(value);
    else if (costs.has(key)) cfg[key] = Math.round(Number(value) * 100);
    else if (key === "query") cfg[key] = value;
    else if (Array.isArray(dashboard.settings[key]))
      cfg[key] = value
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
    else cfg[key] = Number(value);
  }
  try {
    Object.assign(cfg, collectPolicy());
    await api("settings", "PUT", cfg);
    el("watch").value = "";
    paging.page = 1;
    el("settings").close();
    await refresh();
    notify("Preferencias guardadas.");
  } catch {
    el("invalid").textContent = "No se pudo guardar. Comprueba los importes, pesos y estados.";
  }
});
const paging = { page: 1, alert_page: 1, catalog_page: 1, stock_page: 1 };
const kinds = {
  incident: "Incidencia",
  repair: "Reparación",
  maintenance: "Mantenimiento",
  return: "Devolución",
  adjust: "Ajuste manual",
  initial: "Capital inicial",
  available: "Capital disponible",
  buy: "Compra",
  expense: "Gasto",
  sell: "Venta",
};

function action(text, handler) {
  const button = node("button", text);
  button.type = "button";
  button.addEventListener("click", handler);
  return button;
}

function link(item) {
  if (
    !/^https:\/\/(?:(?:(?:www|es)\.)?wallapop\.com\/item\/[a-z0-9_-]+|(?:www\.)?ebay\.(?:es|com)\/itm\/\d{6,20})$/i.test(
      item.url,
    )
  )
    return node("small", "Enlace no disponible");
  const a = node("a", "Abrir anuncio ↗");
  a.href = item.url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

function graph(points, label) {
  const box = document.createElement("section");
  if (points.length < 2) {
    box.append(node("small", "Se necesitan dos registros para mostrar la tendencia."));
    return box;
  }
  const low = Math.min(...points),
    high = Math.max(...points);
  const title =
    label +
    " · " +
    money(low) +
    " – " +
    money(high) +
    " · " +
    points.length +
    " registros en orden cronológico";
  box.append(node("small", title));
  const canvas = document.createElement("canvas");
  canvas.width = 900;
  canvas.height = 180;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", title);
  const ctx = canvas.getContext("2d");
  ctx.strokeStyle = "#e1ebe4";
  ctx.lineWidth = 2;
  for (const y of [10, 90, 170]) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(900, y);
    ctx.stroke();
  }
  ctx.beginPath();
  points.forEach((v, i) => {
    const x = 8 + (884 * i) / (points.length - 1);
    const y = high === low ? 90 : 170 - (160 * (v - low)) / (high - low);
    ctx.lineTo(x, y);
  });
  ctx.strokeStyle = "#00765d";
  ctx.lineWidth = 5;
  ctx.lineJoin = "round";
  ctx.stroke();
  box.append(canvas);
  return box;
}

function pager(id, current, more, go) {
  const wrap = el(id);
  wrap.replaceChildren();
  if (current === 1 && !more) return;
  if (current > 1) wrap.append(action("Anterior", () => go(current - 1)));
  wrap.append(node("small", "Página " + current));
  if (more) wrap.append(action("Siguiente", () => go(current + 1)));
}

function offerPager(total) {
  pager("pager", paging.page, paging.page * 24 < total, (n) => {
    paging.page = n;
    refresh(true)
      .then(() => el("matches").scrollIntoView({ block: "center" }))
      .catch(report);
  });
}
function renderBusiness(data) {
  const { capital: c, limits, settings, inventory, journal, catalog, sectors, health, queue } = data;
  el("balances").replaceChildren(
    ...[
      ["Disponible", c.available],
      ["Invertido", c.invested],
      ["Recuperado", c.recovered],
      ["Beneficio realizado", c.profit],
      ["Inicial", c.initial],
      ["Libre tras reserva", limits.spendable],
    ].map(([label, amount]) => {
      const box = document.createElement("div");
      box.append(node("small", label), node("strong", money(amount)));
      return box;
    }),
  );
  el("range").textContent =
    "Rango efectivo · " +
    (limits.maximum < Math.max(limits.minimum, 1)
      ? "Sin margen de compra"
      : money(limits.minimum) + " – " + money(limits.maximum));
  el("rangeInfo").textContent =
    (limits.suspended ? "Alertas de compra suspendidas · " : "") +
    (settings.adaptive ? "Adaptativo" : "Fijo") +
    " · Reserva " +
    money(settings.reserve) +
    " · Gastos " +
    money(limits.fees);
  el("stockTitle").textContent =
    "Inventario y movimientos · " + c.open + " en cartera · " + c.closed + " vendidos";
  el("stock").replaceChildren(
    ...inventory.map((unit) => {
      const line = node("div", "");
      line.className = "line";
      paintStock(line, unit, c);
      stockDetails(line, unit);
      if (!unit.sold)
        line.append(
          action("Gasto", () => movement("expense", unit.item)),
          action("Vender", () => movement("sell", unit.item)),
        );
      return line;
    }),
  );
  if (!inventory.length)
    el("stock").append(empty("Sin productos", "Registra una compra para seguir su coste y evolución."));
  el("journal").replaceChildren(
    ...journal.map((j) =>
      node(
        "p",
        [
          date(j.stamp),
          kinds[j.kind],
          j.item,
          j.kind === "adjust" ? "Inicial " + money(j.initial) : money(j.amount),
          "Saldo " + money(j.available),
        ]
          .filter(Boolean)
          .join(" · "),
      ),
    ),
  );
  el("cashChart").replaceChildren(graph(journal.map((j) => j.available).reverse(), "Saldo en caja"));
  el("sectors").replaceChildren(
    ...sectors.map((s) => {
      const box = document.createElement("section");
      const bar = document.createElement("meter");
      bar.max = Math.max(1, s.supply);
      bar.value = s.opportunities;
      bar.setAttribute("aria-label", "Oportunidades entre anuncios disponibles");
      box.append(
        node("strong", s.category + " · " + s.origin),
        bar,
        node("p", s.supply + " disponibles · " + s.sales + " ventas · " + s.opportunities + " oportunidades"),
      );
      if (s.potential)
        box.append(node("small", s.potential + " con margen positivo antes de límites y filtros"));
      if (s.best_margin != null) box.append(node("small", "Mayor margen estimado " + money(s.best_margin)));
      return box;
    }),
  );
  el("catalog").replaceChildren(
    ...catalog.map((p) => {
      const line = node("div", "");
      line.className = "line";
      line.append(
        node("strong", [p.category, p.brand, p.model, p.variant].filter(Boolean).join(" / ")),
        node(
          "p",
          [
            p.origin,
            p.supply + " activos",
            p.sales + " ventas",
            "Mediana anunciada " + money(p.median_ask),
            p.favorites == null ? "" : p.favorites + " favoritos",
          ]
            .filter(Boolean)
            .join(" · "),
        ),
      );
      return line;
    }),
  );
  el("queue").textContent =
    (health.notifications && settings.notifications ? "Telegram configurado" : "Telegram desactivado") +
    " · Pendientes " +
    (queue.pending || 0) +
    " · Enviadas " +
    (queue.sent || 0) +
    " · Suspendidas " +
    (queue.suspended || 0) +
    " · Fallidas " +
    (queue.failed || 0) +
    " · Canceladas " +
    (queue.cancelled || 0);
  offerPager(data.total);
  for (const [id, key, total, size] of [
    ["stockPager", "stock_page", c.open + c.closed, 24],
    ["catalogPager", "catalog_page", data.product_count, 24],
    ["alertPager", "alert_page", data.alert_count, 50],
  ]) {
    pager(id, paging[key], paging[key] * size < total, (n) => {
      paging[key] = n;
      refresh().catch(report);
    });
  }
}

let draft;
function movement(kind, item = "", amount = null, prediction = null) {
  const adjust = kind === "adjust";
  el("incidentField").hidden = kind !== "incident";
  el("incident").required = kind === "incident";
  el("incident").value = "";
  el("strategyField").hidden = kind !== "buy";
  el("strategy").value = "rápida";
  el("amount").parentElement.hidden = kind === "incident";
  el("amount").disabled = kind === "incident";
  el("amount").readOnly = kind === "return";
  draft = { kind, prediction, request_id: crypto.randomUUID(), revision: dashboard.capital.revision };
  el("movementTitle").textContent = adjust
    ? "Ajustar capital"
    : kinds[kind] + " · " + (item || "nueva unidad");
  el("movementNote").textContent = adjust
    ? "El capital inicial es una referencia histórica. Solo el disponible limita las compras. Este ajuste no cuenta como beneficio."
    : "Registra el importe efectivo una sola vez. No se ejecutan compras ni pagos externos.";
  if (kind === "return")
    el("movementNote").textContent =
      "Se descontará el ingreso íntegro y se reabrirá la unidad. Las devoluciones vinculadas a ventas de aprendizaje invalidan los modelos anteriores.";
  if (kind === "buy")
    el("movementNote").textContent += prediction
      ? " Se conservará la predicción " + prediction + "."
      : " Sin predicción seleccionada.";
  el("tradeError").textContent = "";
  el("initialField").hidden = !adjust;
  el("initial").required = adjust;
  el("initial").value = adjust ? dashboard.capital.initial / 100 : "";
  el("amountLabel").textContent = adjust ? "Capital disponible (€)" : "Importe efectivo (€)";
  el("itemField").hidden = adjust || !!item;
  el("unit").value = item;
  el("unit").required = !adjust;
  el("amount").min = adjust ? "0" : "0.01";
  el("amount").value = adjust ? dashboard.capital.available / 100 : amount == null ? "" : amount / 100;
  const before = dashboard.capital.available;
  if (kind === "buy" && item) {
    el("movementNote").textContent +=
      " Se modifica el libro local, incluso si el anuncio procede de una fuente de prueba.";
  }
  function preview() {
    const n = Math.round(+el("amount").value * 100);
    const after = adjust ? n : kind === "incident" ? before : before + (kind === "sell" ? n : -n);
    el("preview").textContent = "Saldo actual " + money(before) + " → " + money(after);
  }
  el("amount").oninput = preview;
  preview();
  if (!el("movement").open) el("movement").showModal();
}
el("manage").addEventListener("click", () => movement("adjust"));
el("addTrade").addEventListener("click", () => movement("buy"));

el("cancelTrade").addEventListener("click", () => el("movement").close());
el("movementForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const { kind, request_id, revision } = draft;
  const amount = Math.round(Number(el("amount").value) * 100);
  const change =
    kind === "adjust"
      ? { kind, initial: Math.round(Number(el("initial").value) * 100), available: amount }
      : { kind, amount, item: el("unit").value };
  if (kind === "incident") Object.assign(change, { note: el("incident").value, amount: 0 });
  if (kind === "buy") Object.assign(change, { strategy: el("strategy").value, prediction: draft.prediction });
  el("confirmTrade").disabled = true;
  try {
    await api("movements", "POST", { request_id, revision, action: change });
    el("movement").close();
    el("detail").close();
    el("comparison").close();
    paging.stock_page = 1;
    await refresh();
    notify("Movimiento registrado en el libro local.");
  } catch {
    el("tradeError").textContent =
      "Verifica el saldo, la unidad y los movimientos recientes. Si el saldo cambió, vuelve a abrir el formulario.";
    await refresh().catch(report);
  } finally {
    el("confirmTrade").disabled = false;
  }
});

for (const name of ["watch", "mode", "order"])
  el(name).addEventListener("change", () => {
    paging.page = 1;
    refresh(true).catch(report);
  });

el("addSearch").addEventListener("click", () => addRow(true));
el("addLimit").addEventListener("click", () => addRow(false));

// Search state is ephemeral. Values in the interface are euros and percentages.
const any = [["", "Todos"]],
  positive = { min: 0, max: 1000000, step: 0.01 };
const choices = (...values) => [...any, ...values];
formFields(el("criteria"), [
  ["platform", "Plataforma", choices("wallapop", "ebay", "demo")],
  ["category", "Categoría", [["", "Todas las categorías"]], { id: "categorySelect" }],
  ["condition", "Estado del producto", "text", { maxLength: 80 }],
  ["location", "Ubicación", "text", { maxLength: 80 }],
  ["minimum", "Precio mínimo (€)", "number", positive],
  ["maximum", "Precio máximo (€)", "number", positive],
  ["margin", "Beneficio desde (€)", "number", { ...positive, min: -1000000 }],
  ["roi", "ROI mínimo (%)", "number", { ...positive, min: -100000 }],
  ["sales", "Ventas comparables desde", "number", { min: 0 }],
  ["probability", "Probabilidad a 30 días desde (%)", "number", { min: 0, max: 100 }],
  ["days", "Plazo medio máximo (días)", "number", { min: 0 }],
  ["age", "Antigüedad máxima (horas)", "number", { min: 0 }],
  ["risk", "Riesgo", choices(["flagged", "Con señales"], ["clear", "Sin señales"])],
  ["confidence", "Confianza", choices("alta", "baja", "simulada")],
  [
    "state",
    "Disponibilidad",
    choices("disponible", "reservado", "retirado", "vendido confirmado", "desconocido"),
  ],
  ["origin", "Origen", choices("observado", "sandbox", "sintético")],
  ["affordable", "Cabe en caja", "checkbox"],
  ["favorite", "Solo favoritos", "checkbox"],
  ["suspect", "Precio dudoso", "checkbox"],
  ["verified", "Solo verificables", "checkbox"],
]);
let filters = {},
  searchTimer;
function browserFilters() {
  return filters;
}
const filterForm = el("filterForm");
const categorySelect = el("categorySelect");
const categoryIds = new Map();
const categorySeen = new Set(["Sin clasificar"]);
let categoryGroups = [];
function fillCategories() {
  const current = categorySelect.value;
  const extra = [...categorySeen].filter((c) => !categoryIds.has(c));
  categorySelect.replaceChildren(
    new Option("Todas las categorías", ""),
    ...categoryGroups,
    ...extra.sort((a, b) => a.localeCompare(b, "es")).map((c) => new Option(c, c)),
  );
  categorySelect.value = current;
}
async function loadCategories() {
  const response = await fetch("/categories.json");
  if (!response.ok) throw new Error("Categorías · HTTP " + response.status);
  const groups = new Map();
  for (const { id, path } of await response.json()) {
    const names = path.split(" · ");
    const parent = names[0];
    if (!groups.has(parent)) {
      const group = document.createElement("optgroup");
      group.label = parent;
      groups.set(parent, group);
    }
    const label = names.slice(-2).join(" · ");
    categoryIds.set(label, id);
    groups.get(parent).append(new Option(names.length === 1 ? parent : path, label));
  }
  categoryGroups = [...groups.values()];
  fillCategories();
}
fillCategories();
loadCategories().catch(report);
function search() {
  clearTimeout(searchTimer);
  if (!filterForm.checkValidity()) {
    filterForm.hidden = false;
    el("showFilters").setAttribute("aria-expanded", "true");
    filterForm.reportValidity();
    return;
  }
  const values = formValues(filterForm);
  if (categoryIds.has(values.category)) values.category_id = categoryIds.get(values.category);
  for (const key of ["minimum", "maximum", "margin"])
    if (values[key] != null) values[key] = Math.round(100 * values[key]);
  if (values.minimum > values.maximum) {
    notify("El mínimo supera el máximo.");
    return;
  }
  filters = values;
  paging.page = 1;
  refresh(true).catch(report);
}
el("term").oninput = () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(search, 260);
};
filterForm.onsubmit = (e) => {
  e.preventDefault();
  search();
};
filterForm.addEventListener("reset", () =>
  setTimeout(() => {
    if (session) search();
  }, 0),
);
filterForm.hidden = false;
el("showFilters").setAttribute("aria-expanded", "true");
filterForm.oninput = () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(search, 400);
};
el("showFilters").onclick = () => {
  filterForm.hidden = !filterForm.hidden;
  el("showFilters").setAttribute("aria-expanded", !filterForm.hidden);
};
function investigate(category, origin) {
  filters = { category, origin };
  filterForm.reset();
  if (category && !categoryIds.has(category)) {
    categorySeen.add(category);
    fillCategories();
  }
  for (const key of ["category", "origin"]) filterForm.elements.namedItem(key).value = filters[key];
  el("watch").value = "";
  el("mode").value = "all";
  go("opportunities");
}
const selected = new Set();
let layout = preference("layout", ["cards", "table", "list"]);
for (const [mode, label] of [
  ["cards", "Tarjetas"],
  ["table", "Tabla compacta"],
  ["list", "Lista detallada"],
]) {
  const button = action("", () => {
    layout = mode;
    remember("layout", mode);
    renderOffers(dashboard);
  });
  button.dataset.mode = mode;
  button.title = label;
  button.setAttribute("aria-label", label);
  button.append(icon(mode === "cards" ? "home" : mode));
  el("layout").append(button);
}
function compareStatus() {
  el("compare").textContent = "Comparar" + (selected.size ? " (" + selected.size + ")" : "");
  el("compare").disabled = selected.size < 2;
  for (const input of document.querySelectorAll(".pick input")) input.checked = selected.has(input.value);
  el("clearCompare").hidden = !selected.size;
}
const clearCompare = action("Vaciar selección", () => {
  selected.clear();
  compareStatus();
});
clearCompare.id = "clearCompare";
el("compare").after(clearCompare);
function picker(item) {
  const wrap = ui("label", "pick", "Comparar"),
    input = node("input", "");
  input.type = "checkbox";
  input.value = item.external_id;
  input.setAttribute("aria-label", "Comparar " + item.title);
  input.onchange = () => {
    if (!input.checked) selected.delete(input.value);
    else if (selected.size >= 4) notify("Puedes comparar hasta cuatro anuncios.");
    else selected.add(input.value);
    compareStatus();
  };
  wrap.prepend(input);
  return wrap;
}
const gainPct = (v) => (v == null ? "Sin datos" : v.toLocaleString("es-ES") + " %");
const p30 = (v) => v.forecast.horizons["30"];
const isSaved = (id) => dashboard.favorites.some((f) => f.item === id);
function tagLine(root, i, v) {
  root.append(
    node("small", [i.origin, i.platform, i.category, i.condition, i.state].filter(Boolean).join(" · ")),
    node("small", "Publicado " + date(i.created) + " · Actualizado " + date(i.updated)),
    node(
      "p",
      "Reventa estimada " +
        money(v.estimate) +
        " · Mediana vendida " +
        money(v.typical) +
        " · Costes adicionales " +
        money(v.cost - i.price),
    ),
    node(
      "small",
      v.comparable_count +
        " comparables · Media " +
        duration(v.days_mean) +
        " · Venta a 30 días desde seguimiento " +
        band(p30(v)),
    ),
    node("small", "Confianza " + v.confidence + " · Riesgo · " + riskLabel(v)),
    node("p", v.priority_reason),
  );
}
function offerCard({ item: i, value: v }, expanded) {
  const id = i.external_id,
    card = ui("article", "offer"),
    header = ui("div", "productHead"),
    title = node("div", "");
  card.dataset.listing = id;
  const tag = node("small", i.platform + " · " + i.origin + " · ");
  const cat = action(i.category, () => investigate(i.category, ""));
  cat.className = "chip";
  tag.append(cat);
  title.append(tag, node("h3", i.title));
  header.append(productIcon(i.title + i.category), title);
  const tags = ui("div", "controls");
  tags.append(
    pill(v.score + "/100", v.opportunity ? "gain" : ""),
    pill(v.decision === "discard" ? "Descartada" : v.classification, v.risk.length ? "warning" : ""),
  );
  if (v.change < 0) tags.append(pill("↓ " + money(-v.change), "gain"));
  const figures = ui("div", "figures");
  for (const [k, n, tone] of [
    ["Precio", money(i.price)],
    ["Beneficio est.", money(v.margin), amountTone(v.margin)],
    ["ROI est.", gainPct(v.roi), amountTone(v.roi)],
  ]) {
    const box = node("div", "");
    box.append(node("small", k), ui("b", tone || "", n));
    figures.append(box);
  }
  card.append(
    header,
    tags,
    figures,
    node("small", i.state + " · " + (i.condition || "Estado sin datos") + " · Confianza " + v.confidence),
  );
  if (v.brief) {
    const b = v.brief;
    card.append(node("strong", b.verdict), node("small",
      "Reventa estimada " + money(v.estimate) + " · Gastos previstos " + money(b.expenses) +
      (v.days_mean == null ? " · Plazo desconocido" : " · Ventas similares en " + v.days_mean.toLocaleString("es-ES") + " días de media")));
    if (b.gaps.length) card.append(node("small", b.gaps.join(" · ")));
    card.append(node("small", b.check));
  }
  if (v.risk.length || v.price_status !== "confirmado")
    card.append(ui("small", "warning", "Precio " + v.price_status + " · " + riskLabel(v)));
  if (layout === "list") tagLine(card, i, v);
  else if (!v.brief) card.append(node("small", "Inversión " + money(v.cost) + " · Salida est. " + money(v.estimate)));
  if (i.image_url || i.photos?.length) gallery(card, i);
  const actions = ui("div", "controls");
  const detail = action("Analizar", () => detailFor(id));
  detail.className = "primary";
  actions.append(
    detail,
    action("Ver historial", () => historyFor(id)),
    favoriteButton(id, isSaved(id)),
    picker(i),
  );
  if (i.url) actions.append(link(i));

  const extra = node("div", "");
  analyticsCard(extra, i, v);
  const forecast = extra.querySelector(".forecastData");
  forecast.open = expanded.has(id);
  card.append(actions, forecast);
  return card;
}
function renderOffers(data) {
  const root = el("cards");
  const seenBefore = categorySeen.size;
  for (const { item: i } of data.rows) if (i.category && !categoryIds.has(i.category)) categorySeen.add(i.category);
  if (categorySeen.size !== seenBefore) fillCategories();
  const opened = new Set(
    [...root.querySelectorAll(".forecastData[open]")].map((d) => d.closest("article").dataset.listing),
  );
  root.className = layout;
  for (const b of el("layout").children) b.setAttribute("aria-pressed", b.dataset.mode === layout);
  if (!data.rows.length) {
    const blank = empty(
      "Sin coincidencias",
      data.health.last_success
        ? "Prueba otros filtros."
        : "Consulta las fuentes desde el estado del sistema.",
    );
    blank.append(routeButton("system"));
    root.replaceChildren(blank);
  } else if (layout === "table")
    root.replaceChildren(
      table(
        [
          "Producto",
          "Origen",
          "Precio",
          "Inversión",
          "Beneficio est.",
          "ROI",
          "Ventas",
          "Plazo",
          "Riesgo",
          "Selección",
        ],
        data.rows.map(({ item: i, value: v }) => [
          action(i.title, () => detailFor(i.external_id)),
          i.platform + " · " + i.origin,
          money(i.price),
          money(v.cost),
          money(v.margin),
          gainPct(v.roi),
          v.comparable_count,
          duration(v.days_mean),
          riskLabel(v),
          picker(i),
        ]),
        "Ofertas",
      ),
    );
  else root.replaceChildren(...data.rows.map((r) => offerCard(r, opened)));
  compareStatus();
  el("matches").textContent =
    data.total +
    " anuncios" +
    (Object.keys(filters).length ? " · " + Object.keys(filters).filter((k) => k !== "category_id").length + " filtros" : "");
}
async function lookup(ids) {
  const local = ids.map((id) => dashboard.rows.find((r) => r.item.external_id === id));
  if (local.every(Boolean)) return local;
  const result = await api(
    "dashboard?" + new URLSearchParams({ rows_only: true, filters: JSON.stringify({ ids }) }),
  );
  return ids.map((id) => result.rows.find((r) => r.item.external_id === id)).filter(Boolean);
}
function gallery(root, item) {
  const sources = [...new Set([item.image_url, ...(item.photos || [])])].filter((url) =>
    /^https:\/\/(?:i\.ebayimg\.com|cdn\.wallapop\.com)\//i.test(url),
  );
  if (!sources.length) return;
  const b = action("Cargar fotos externas (" + sources.length + ")", () => {
    const grid = ui("div", "gallery");
    sources.forEach((url, index) => {
      const img = document.createElement("img");
      img.alt = item.title + " · " + (index + 1);
      img.referrerPolicy = "no-referrer";
      img.loading = "lazy";
      img.onerror = () => img.replaceWith(empty("Foto no disponible"));
      img.src = url;
      grid.append(img);
    });
    b.replaceWith(grid);
  });
  root.append(b);
}
let detailRequest = 0;
async function detailFor(id) {
  const ticket = ++detailRequest;
  const root = el("detailBody");
  root.replaceChildren(node("p", "Cargando ficha…"));
  if (!el("detail").open) el("detail").showModal();
  try {
    const [row] = await lookup([id]);
    if (ticket !== detailRequest) return;
    if (!row) {
      root.replaceChildren(
        empty("Fuera de la muestra actual"),
        action("Ver historial", () => historyFor(id)),
      );
      return;
    }
    const { item: i, value: v } = row,
      cfg = dashboard.settings;
    const card = renderListing(i, v, historyFor);
    const ageHours = Math.floor((Date.now() - Date.parse(i.created)) / 3600000);
    card.prepend(
      node(
        "small",
        ageHours < 0
          ? "Fecha de publicación futura"
          : ageHours < 24
            ? "Publicado hace " + ageHours + " h"
            : "Publicado hace " + Math.floor(ageHours / 24) + " días",
      ),
    );
    const top = ui("div", "productHead"),
      intro = node("div", "");
    intro.append(
      node("small", i.platform + " · " + i.origin + " · " + i.state),
      node("h2", i.title),
      node("small", [i.condition, i.location, "Actualizado " + date(i.updated)].filter(Boolean).join(" · ")),
    );
    top.append(productIcon(i.category + i.title), intro);
    const controls = card.querySelector(".controls");
    controls.append(picker(i));
    gallery(controls, i);
    if (v.prediction && !v.owned) {
      const kind = v.decision === "discard" ? "reopen" : "discard";
      controls.append(
        action(dispositions[kind], () =>
          askReason(dispositions[kind] + " · " + i.title, "decisions", {
            request: crypto.randomUUID(),
            prediction: v.prediction,
            kind,
            previous: v.previous_review,
          }),
        ),
      );
    }
    const grid = ui("div", "metrics");
    showKpis(grid, [
      ["wallet", "Inversión", money(v.cost), "Anuncio " + money(i.price)],
      ["arrow", "Beneficio est.", money(v.margin), "ROI " + gainPct(v.roi), amountTone(v.margin)],
      ["chart", "Reventa est.", money(v.estimate), "Mediana " + money(v.typical)],
      ["clock", "Plazo medio", duration(v.days_mean), v.comparable_count + " comparables"],
    ]);
    const reasons = v.explanation?.invalidation_factors || v.invalidation;
    const relevant = dashboard.rows
      .filter(
        (r) =>
          r.item.external_id !== id &&
          r.item.origin === i.origin &&
          r.item.category === i.category &&
          r.value.opportunity,
      )
      .slice(0, 3);
    const alternatives = ui("div", "controls");
    for (const r of relevant)
      alternatives.append(
        action(r.item.title + " · " + money(r.value.margin), () => detailFor(r.item.external_id)),
      );
    root.replaceChildren(
      top,
      grid,
      controls,
      node(
        "p",
        "Envío " +
          money(Math.max(cfg.shipping, i.delivery || 0)) +
          " · Protección " +
          money(cfg.protection) +
          " · Reparación " +
          money(cfg.repair) +
          " · Otros " +
          money(cfg.other) +
          " · Venta fija " +
          money(cfg.selling),
      ),
      node(
        "strong",
        (v.explanation?.priority_reason || v.priority_reason).replace(/(-?\d+) céntimos/g, (_, n) =>
          money(Number(n)),
        ),
      ),
      node(
        "p",
        reasons.length
          ? "Revisar · " + reasons.join(", ")
          : "Cobertura parcial. Verifica precio y disponibilidad.",
      ),
      card,
    );
    if (relevant.length)
      root.append(node("h3", "Alternativas de esta página · Beneficio estimado"), alternatives);
    el("detail").scrollTop = 0;
    card.querySelector(".forecastData").open = true;
    compareStatus();
  } catch (e) {
    if (session)
      root.replaceChildren(
        empty("No se pudo cargar el anuncio"),
        action("Reintentar", () => detailFor(id)),
      );
  }
}
el("detail").onclose = () => {
  ++detailRequest;
  el("detailBody").replaceChildren();
};
el("compare").onclick = async () => {
  try {
    const entries = await lookup([...selected]);
    if (entries.length !== selected.size) {
      notify("Algún anuncio ya no está disponible. Actualiza la selección.");
      return;
    }
    const fields = [
      ["Origen", (v, i) => i.origin + " · " + i.platform],
      ["Inversión", (v) => money(v.cost)],
      ["Gastos iniciales", (v, i) => money(v.cost - i.price)],
      ["Reventa estimada", (v) => money(v.estimate)],
      ["Beneficio estimado", (v) => money(v.margin)],
      ["ROI", (v) => gainPct(v.roi)],
      ["Neto por día", (v) => money(v.daily)],
      ["Ventas comparables", (v) => v.comparable_count],
      ["Venta a 30 días", (v) => band(p30(v))],
      ["Plazo medio", (v) => duration(v.days_mean)],
      ["Liquidez", (v) => (v.days_mean == null ? "Sin datos" : v.components.turnover + "/100")],
      ["Riesgos", (v) => riskLabel(v)],
      ["Confianza", (v) => v.confidence],
      ["Exposición actual", (v, i) => i.category + " · " + money(v.exposure.category)],
      ["Prioridad", (v) => v.priority_reason],
      ["Revisar", (v) => v.invalidation.join(", ") || "Muestra parcial"],
    ];
    el("compBody").replaceChildren(
      node(
        "p",
        "Alternativas individuales. La probabilidad parte de la primera observación y puede basarse en una muestra parcial.",
      ),
      table(
        ["Indicador", ...entries.map((r) => r.item.title)],
        fields.map(([label, read]) => [label, ...entries.map(({ value, item }) => read(value, item))]),
        "Comparación de oportunidades",
      ),
    );
    el("comparison").showModal();
  } catch (e) {
    report(e);
  }
};

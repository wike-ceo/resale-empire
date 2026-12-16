// Charts only consume dated observations. Labels and points expose the same numbers.
const compactEuro = (n) =>
  new Intl.NumberFormat("es-ES", { maximumFractionDigits: 0 }).format(n / 100) + " €";
const shortDate = (iso) =>
  new Date(iso).toLocaleDateString("es-ES", { day: "numeric", month: "short", timeZone: "UTC" });
const labels = { equity: "Capital", profit: "Beneficio", income: "Flujos", units: "Inventario" };
let chartMode = "equity",
  statementCache,
  chartRequest = 0,
  ledgerRequest = 0,
  ledgerPage = 1;
function plot(root, rows, key, format = money) {
  if (rows.length < 2) {
    root.replaceChildren(
      empty("Se necesitan dos fechas", "El gráfico aparecerá al registrar más actividad en este periodo."),
    );
    return;
  }
  const width = Math.max(230, root.clientWidth || 600),
    height = 210;
  const keys = key === "income" ? ["income", "spending"] : [key];
  const values = rows.flatMap((r) => keys.map((k) => r[k]));
  const min = Math.min(...values),
    max = Math.max(...values);
  const step = Math.max((max - min) / 4, 1);
  const lo = ["income", "days", "units"].includes(key)
    ? Math.max(0, Math.floor(min - step * 0.28))
    : Math.floor(min - step * 0.28);
  const hi = Math.ceil(max + step * 0.28);
  const label = (v) => (format === money ? (step < 100 ? money(v) : compactEuro(v)) : format(v));
  const left = Math.max(34, label(lo).length * 7 + 9, label(hi).length * 7 + 9);
  const space = width - left - 11;
  const X = (i) => left + (space * i) / (rows.length - 1),
    Y = (v) => height - 29 - ((v - lo) / (hi - lo)) * (height - 43);
  const svg = svgNode("svg", {
    viewBox: "0 0 " + width + " " + height,
    class: "plot",
    role: "img",
    "aria-label": rows.length + " fechas. Mínimo " + format(min) + ". Máximo " + format(max),
  });
  function text(x, y, value, anchor) {
    const t = svgNode("text", { x, y, "text-anchor": anchor });
    t.textContent = value;
    svg.append(t);
  }
  for (let i = 0; i < 5; i++) {
    const v = lo + (i * (hi - lo)) / 4,
      y = Y(v);
    svg.append(svgNode("line", { x1: left, x2: width - 8, y1: y, y2: y, class: "guide" }));
    text(left - 10, y + 4, label(v), "end");
  }
  const ticks = Math.min(rows.length - 1, Math.max(1, Math.floor(space / 88)));
  for (let i = 0; i <= ticks; i++) {
    const idx = Math.round((i * (rows.length - 1)) / ticks);
    text(X(idx), height - 4, shortDate(rows[idx].day), i === 0 ? "start" : i === ticks ? "end" : "middle");
  }
  const uid = "shade" + crypto.randomUUID();
  const grad = svgNode("linearGradient", { id: uid, x2: "0", y2: "1" });
  for (const [offset, alpha] of [
    ["0%", 0.26],
    ["100%", 0],
  ])
    grad.append(svgNode("stop", { offset, "stop-opacity": alpha, "stop-color": "currentColor" }));
  svg.append(grad);
  for (const series of keys) {
    const points = rows.map((r, i) => [X(i), Y(r[series])]);
    const d = "M" + points.map((p) => p.join(",")).join("L");
    if (keys.length === 1)
      svg.append(
        svgNode("path", { d: d + "V" + (height - 29) + "H" + left + "Z", fill: "url(#" + uid + ")" }),
      );
    svg.append(svgNode("path", { d, class: series === "spending" ? "trace secondary" : "trace" }));
  }
  const readout = ui("small", "chartReadout");
  const marker = svgNode("line", { y1: 10, y2: height - 28, class: "marker" });
  const dot = svgNode("circle", { r: 4.5, class: "dot" });
  svg.append(marker, dot);
  const selector = node("input", "");
  selector.type = "range";
  selector.min = 0;
  selector.max = rows.length - 1;
  selector.setAttribute("aria-label", "Explorar fechas con las flechas");
  function inspect(i) {
    const row = rows[i];
    readout.textContent = [
      row.day,
      ...keys.map((k) => (({ income: "Entradas ", spending: "Salidas " })[k] || "") + format(row[k])),
    ].join("   ·   ");
    selector.value = i;
    selector.setAttribute("aria-valuetext", readout.textContent);
    for (const k of ["x1", "x2"]) marker.setAttribute(k, X(i));
    dot.setAttribute("cx", X(i));
    dot.setAttribute("cy", Y(row[key]));
  }
  selector.oninput = () => inspect(+selector.value);
  svg.onpointermove = svg.onclick = (e) => {
    const rect = svg.getBoundingClientRect();
    inspect(
      Math.min(
        rows.length - 1,
        Math.max(
          0,
          Math.round(((((e.clientX - rect.x) * width) / rect.width - left) / space) * (rows.length - 1)),
        ),
      ),
    );
  };
  inspect(rows.length - 1);
  root.replaceChildren(svg, readout, selector);
}
function showKpis(root, entries) {
  root.replaceChildren(
    ...entries.map(([key, title, value, detail, tone = "", hint]) => {
      const card = ui("section", "metric"),
        cap = ui("div", "caption");
      cap.append(icon(key), node("span", title));
      if (hint) cap.append(tip(hint));
      card.append(cap, ui("strong", tone, value), node("small", detail));
      return card;
    }),
  );
}
function donut(data) {
  const c = data.capital,
    free = data.limits.spendable;
  const total = c.available + c.invested,
    parts = [
      ["Disponible libre", free],
      ["Invertido", c.invested],
      ["Reserva en caja", c.available - free],
    ];
  const root = el("donut"),
    wheel = ui("div", "wheel"),
    center = node("div", "");
  const svg = svgNode("svg", { viewBox: "0 0 124 124", "aria-hidden": "true" });
  const base = { cx: 62, cy: 62, r: 53, pathLength: 100, fill: "none", "stroke-width": 12 };
  svg.append(svgNode("circle", { ...base, class: "ring" }));
  let offset = 0;
  const legend = ui("div", "legend");
  parts.forEach(([title, n], i) => {
    const share = total ? (100 * n) / total : 0;
    if (share)
      svg.append(
        svgNode("circle", {
          ...base,
          class: "slice s" + i,
          "stroke-dasharray": Math.max(0.15, share - (share === 100 ? 0 : 0.65)) + " 100",
          "stroke-dashoffset": -offset,
        }),
      );
    offset += share;
    const line = ui("div", "s" + i);
    line.append(
      node("span", title),
      node("b", money(n)),
      node("small", total ? Math.round(share) + " %" : "—"),
    );
    legend.append(line);
  });
  center.append(node("small", "A coste"), node("strong", money(total)));
  wheel.append(svg, center);
  root.replaceChildren(wheel, legend);
}
function paintCharts() {
  if (!statementCache || currentRoute !== "home") return;
  for (const b of el("chartModes").children) b.setAttribute("aria-pressed", b.dataset.mode === chartMode);
  const r = statementCache.report;
  plot(
    el("chart"),
    r.series,
    chartMode,
    chartMode === "units" ? (n) => Number(n.toFixed(1)) + " ud." : money,
  );
  el("chart").append(
    node(
      "small",
      {
        equity: "Saldo disponible + existencias a coste. Incluye ajustes.",
        income: "Línea continua para ventas y discontinua para salidas. Excluye ajustes.",
        profit: "Beneficio realizado acumulado, neto de devoluciones.",
        units: "Unidades abiertas al cierre de cada fecha.",
      }[chartMode] + " Fechas UTC con actividad.",
    ),
  );
}
for (const [k, v] of Object.entries(labels)) {
  const b = action(v, () => {
    chartMode = k;
    paintCharts();
  });
  b.dataset.mode = k;
  el("chartModes").append(b);
}
el("period").onchange = () => {
  el("customRange").hidden = el("period").value !== "custom";
  if (el("customRange").hidden) loadSeries();
};
el("customRange").onsubmit = (e) => {
  e.preventDefault();
  loadSeries();
};
async function loadSeries() {
  const request = ++chartRequest;
  const period = el("period").value;
  const range = period === "custom" ? formValues(el("customRange")) : {};
  if (period === "custom" && (!range.start || !range.end || range.end < range.start)) {
    statementCache = null;
    el("chart").replaceChildren(empty("Selecciona un intervalo válido"));
    return;
  }
  if (+period) range.start = new Date(Date.now() - (+period - 1) * 86400000).toISOString().slice(0, 10);
  const key = dashboard.capital.revision + JSON.stringify(range);
  if (statementCache?.key === key) {
    paintCharts();
    return;
  }
  statementCache = null;
  el("chart").textContent = "Leyendo el libro…";
  try {
    const report = await api("statement", "POST", { ...range, size: 1 });
    if (request !== chartRequest) return;
    statementCache = { key, report };
    paintCharts();
  } catch (e) {
    if (session && request === chartRequest)
      el("chart").replaceChildren(empty("No se pudo leer el libro"), action("Reintentar", loadSeries));
  }
}
function renderHome(data) {
  const { capital: c, performance: p, summary: s, limits: l } = data;
  el("businessBrief").textContent =
    (data.health.observation ? "Observación · capital de prueba. Compras y ventas bloqueadas. " : "") +
    (data.health.error ? "Revisa los errores en Sistema. " : "") +
    (p.potential == null ? "Sin estimación del inventario." :
      "Beneficio potencial del inventario " + money(p.potential) + ". Aún no se ha ganado.") +
    " La rentabilidad compara el beneficio con el coste. La rotación indica cuánto tarda en venderse. La confianza refleja la evidencia disponible.";
  showKpis(el("kpis"), [
    [
      "wallet",
      "Capital disponible",
      money(c.available),
      "Inicial " + money(c.initial),
      "",
      "Saldo de caja antes de descontar la reserva.",
    ],
    ["box", "Capital invertido", money(c.invested), c.open + " pendientes de venta"],
    [
      "arrow",
      "Beneficio realizado",
      money(c.profit),
      c.closed + " ventas · ROI " + (p.roi == null ? "—" : gainPct(p.roi)),
      amountTone(c.profit),
    ],
    [
      "radar",
      "Oportunidades",
      s.opportunities,
      s.priority + " prioritarias",
      "accent",
      "Prioritaria con 80 puntos o más y hasta dos horas desde publicación.",
    ],
  ]);
  loadSeries();
  donut(data);
  el("leads").replaceChildren(
    ...s.best.map((row) => {
      const b = action("", () => detailFor(row.id));
      b.className = "lead";
      const title = ui("span", "leadTitle");
      title.append(node("b", row.title), node("small", row.category + " · " + row.origin));
      const meta = ui("span", "leadFigures");
      meta.append(ui("b", "gain", "+" + money(row.margin)), node("small", "ROI " + gainPct(row.roi)));
      b.append(
        productIcon(row.category + " " + row.title),
        title,
        ui("span", "quote", money(row.price)),
        meta,
        pill(row.score + " / 100", "good"),
      );
      return b;
    }),
  );
  if (!s.best.length)
    el("leads").append(
      empty("Sin oportunidades elegibles", "Consulta las fuentes o revisa los límites de compra."),
      routeButton("markets", "Explorar mercados"),
    );
  else el("leads").prepend(ui("small", "legendLine", "Anuncio · Precio · Beneficio estimado · Puntuación"));
  el("feed").replaceChildren(
    ...data.notifications.items.slice(0, 4).map((n) => {
      const row = ui("div", "signal"),
        body = node("div", "");
      body.append(node("b", n.label), node("small", n.body.product + " · " + n.body.origin));
      row.append(
        icon(n.kind === "aging" ? "clock" : n.kind === "opportunity" ? "radar" : "bell"),
        body,
        node("small", shortDate(n.stamp * 1000)),
      );
      return row;
    }),
  );
  if (!data.notifications.items.length) el("feed").append(empty("Todavía no hay avisos"));
  el("guidance").replaceChildren();
  for (const [title, detail, route] of [
    [
      "Saldo libre · " + money(l.spendable),
      l.suspended ? "Las alertas de compra están suspendidas." : el("range").textContent,
      "capital",
    ],
    [
      "Inventario · " + money(p.market_value),
      p.priced +
        " de " +
        c.open +
        " con referencia de mercado. " +
        money(p.stale) +
        " llevan al menos 30 días inmovilizados.",
      "inventory",
    ],
    [
      "Beneficio potencial · " + money(p.potential),
      "ROI estimado " +
        (p.potential_roi == null ? "sin datos" : gainPct(p.potential_roi)) +
        " sobre " +
        p.known +
        " objetivos conocidos.",
      "learning",
    ],
    [
      "Revisión · " + s.risk + " anuncios con riesgo",
      s.best[0]?.priority_reason || "Revisa los riesgos y los precios sin confirmar.",
      "opportunities",
    ],
    ...p.attention.map((a) => [a.title, a.note, "inventory"]),
    ...data.analytics.trends
      .slice(0, 2)
      .map((t) => [
        t.name + " · " + t.origin,
        t.emerging ? "Señales de demanda emergente." : "Cambio de mediana " + t.price_change + " %",
        "markets",
      ]),
    [
      "Monitor · " + el("running").textContent,
      data.health.error || "Última consulta " + el("last").textContent,
      "system",
    ],
  ]) {
    const block = ui("section", "subpanel");
    block.append(node("b", title), node("p", detail), routeButton(route));
    el("guidance").append(block);
  }
}
let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    if (dashboard) {
      paintCharts();
      if (currentRoute === "learning") renderLearning(dashboard);
    }
  }, 130);
});

formFields(el("ledgerFilter").querySelector("div"), [
  ["start", "Desde", "date"],
  ["end", "Hasta", "date"],
  ["term", "Producto o ID"],
  ["category", "Categoría"],
  ["platform", "Plataforma", [["", "Todas"], "demo", "wallapop", "ebay", "manual"]],
  ["kind", "Operación", [["", "Todas"], ...Object.entries(kinds)]],
  [
    "result",
    "Resultado",
    [
      ["", "Todos"],
      ["gain", "Beneficio"],
      ["loss", "Pérdida"],
      ["flat", "Equilibrio"],
    ],
  ],
]);
el("ledgerFilter").onsubmit = (e) => {
  e.preventDefault();
  ledgerPage = 1;
  renderLedger();
};
el("ledgerFilter").onreset = () => {
  ledgerPage = 1;
  setTimeout(renderLedger, 0);
};
let ledgerQuery;
async function renderLedger() {
  if (!session) return;
  const query = formValues(el("ledgerFilter")),
    id = ++ledgerRequest;
  const target = el("ledgerResult");
  target.textContent = "Leyendo operaciones…";
  ledgerQuery = null;
  try {
    const result = await api("statement", "POST", { ...query, page: ledgerPage });
    if (id !== ledgerRequest) return;
    ledgerQuery = { ...query, through: result.through };
    target.replaceChildren(
      node("h2", result.count + " movimientos"),
      node(
        "p",
        "Entradas " +
          money(result.income) +
          " · Salidas " +
          money(result.spending) +
          " · Ajustes netos " +
          money(result.adjustments),
      ),
      table(
        [
          "Fecha UTC",
          "Movimiento",
          "Producto",
          "Origen",
          "Cambio en caja",
          "Saldo",
          "Resultado",
          "Plazo",
          "Error vs. original",
        ],
        result.rows.map((r) => [
          r.stamp.slice(0, 16).replace("T", " "),
          kinds[r.kind],
          r.title || r.item || "—",
          [r.origin, r.platform, r.category].filter(Boolean).join(" · ") || "Libro",
          ui("span", amountTone(r.delta), money(r.delta)),
          money(r.available),
          r.profit == null ? "—" : money(r.profit),
          r.days == null ? "—" : duration(r.days),
          r.error == null ? "—" : money(r.error),
        ]),
        "Diario de operaciones",
      ),
    );
    pager("ledgerPager", ledgerPage, result.count > ledgerPage * 30, (n) => {
      ledgerPage = n;
      renderLedger();
    });
  } catch {
    if (session && id === ledgerRequest) target.textContent = "Revisa las fechas e inténtalo de nuevo.";
  }
}
el("export").onclick = async () => {
  if (!ledgerQuery) {
    notify("Espera a que termine la consulta del libro.");
    return;
  }
  const q = ledgerQuery,
    rows = [],
    owner = session;
  el("export").disabled = true;
  try {
    for (let page = 1; ; page++) {
      const r = await api("statement", "POST", { ...q, page, size: 500 });
      if (session !== owner) return;
      rows.push(...r.rows);
      if (rows.length >= r.count || !r.rows.length) break;
    }
    const a = node("a", "");
    a.download = "resale-operaciones.json";
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify({ currency: "EUR", unit: "cent", timezone: "UTC", rows })], {
        type: "application/json",
      }),
    );
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  } catch (e) {
    report(e);
  } finally {
    el("export").disabled = false;
  }
};

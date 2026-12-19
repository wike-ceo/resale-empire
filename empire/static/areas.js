// Route-specific views. Mutations use the ledger revision or an explicit event ID.
function paintStock(line, u, c) {
  const header = ui("div", "productHead"),
    title = node("div", "");
  title.append(
    node("h3", u.title || u.item),
    node(
      "small",
      [u.category, u.platform, u.origin || "Registro manual", date(u.bought)].filter(Boolean).join(" · "),
    ),
  );
  header.append(
    productIcon(u.title || u.item),
    title,
    pill(u.stage, u.sold ? "gain" : u.depreciation_risk === "alto" ? "warning" : ""),
  );
  line.append(header);
  if (u.photo) gallery(line, { title: u.title || u.item, image_url: u.photo });
  line.append(
    node(
      "p",
      [
        "Coste " + money(u.cost),
        "Adicional " + money(u.cost - u.acquisition),
        u.sold
          ? "Venta " +
            money(u.proceeds) +
            " · Beneficio " +
            money(u.profit) +
            " · " +
            u.roi +
            " % · " +
            money(u.daily) +
            "/día"
          : "",
      ]
        .filter(Boolean)
        .join(" · "),
    ),
  );
  const stages = u.sold
    ? ["vendido", "liquidado"]
    : ["en inventario", "en tránsito", "recibido", "en revisión", "en reparación", "preparado", "disponible", "publicado", "reservado"];
  const controls = ui("div", "controls");
  const field = node("select", "");
  field.setAttribute("aria-label", "Etapa de " + u.item);
  for (const name of stages) field.add(new Option(name, name));
  field.value = u.stage;
  const save = action("Cambiar etapa", async () => {
    save.disabled = true;
    try {
      await api("stock-stage", "PUT", {
        item: u.item,
        stage: field.value,
        previous: u.step_id,
        revision: c.revision,
      });
      await refresh();
      notify("Etapa registrada.");
    } catch (e) {
      report(e);
      save.disabled = false;
    }
  });
  field.onchange = () => (save.disabled = !field.value || field.value === u.stage);
  field.onchange();
  controls.append(field, save);
  line.append(controls);
  if (u.steps.length) {
    const log = node("details", "");
    log.append(node("summary", "Últimos cambios de etapa"));
    u.steps.forEach((s) => log.append(node("small", date(s.stamp) + " · " + s.stage)));
    line.append(log);
  }
}
function renderCapital({ performance: p, journal }) {
  const target = el("allocation");
  target.replaceChildren(
    node(
      "p",
      "Valor de mercado estimado " +
        money(p.market_value) +
        " · " +
        p.priced +
        " con referencia · Inmovilizado ≥30 días " +
        money(p.stale),
    ),
  );
  if (p.concentration.length)
    barList(
      target,
      p.concentration.map((g) => [g.origin + " · " + g.category, g.cost]),
      money,
    );
  target.append(
    node(
      "small",
      "Gastos, reparaciones y mantenimiento de los últimos " +
        journal.length +
        " movimientos · " +
        money(
          journal.reduce(
            (sum, j) => sum + (["expense", "maintenance", "repair"].includes(j.kind) ? j.amount : 0),
            0,
          ),
        ),
    ),
  );
}
function portfolioTable(target, p) {
  target.append(
    pill(p.approximate ? "Aproximación · Sin garantía de óptimo" : "Búsqueda exhaustiva"),
    node(
      "small",
      "Concentración HHI " + (p.concentration_hhi ?? "—") + " · Riesgo ponderado " + money(p.risk_amount),
    ),
  );
  if (p.composition?.length)
    target.append(
      table(
        ["Producto", "Categoría", "Coste", "Beneficio esperado", "Plazo"],
        p.composition.map((t) => [t.title, t.category, money(t.cost), money(t.expected), duration(t.days)]),
        "Compras hipotéticas",
      ),
    );
  for (const [day, r] of Object.entries(p.recovery_curve || {}))
    target.append(
      node(
        "small",
        day +
          " días · Recuperación estimada " +
          money(r?.probability) +
          (r ? " · Sensibilidad " + money(r.low) + " – " + money(r.high) : ""),
      ),
    );
}
function renderMarkets({ analytics: a, sectors, catalog }) {
  const root = el("marketInsights");
  root.replaceChildren();
  for (const m of a.markets) {
    const box = ui("section", "subpanel");
    box.append(
      pill(m.origin),
      node("h3", m.category),
      node("small", { explotacion: "Explotación", exploracion: "Exploración" }[m.status] || m.status),
      node("small", "Índice " + m.market_score),
      node(
        "p",
        m.comparables +
          " comparables · " +
          m.active_competition +
          " ofertas · " +
          m.opportunities +
          " oportunidades",
      ),
      node("strong", "Margen medio est. " + money(m.avg_net_margin)),
      node(
        "small",
        "Capital medio " + money(m.avg_capital_required) + " · Señales de riesgo " + percent(m.risk_ratio),
      ),
      action("Explorar categoría", () => investigate(m.category, m.origin)),
    );
    root.append(box);
  }
  for (const entry of a.trends.slice(0, 6)) {
    const card = ui("section", "subpanel");
    card.append(
      pill(entry.origin),
      node("h3", entry.name),
      node("p", entry.emerging ? "Demanda emergente" : "Tendencia de ventas"),
      node(
        "small",
        "Cambio de mediana " +
          gainPct(entry.price_change) +
          " · Ventas en 7 días " +
          (entry.sales["7"] ?? "sin fecha"),
      ),
    );
    root.prepend(card);
  }
  if (!a.markets.length) root.append(empty("Sin mercados para analizar", "Consulta una fuente de anuncios."));
  el("sectors")
    .querySelectorAll("section")
    .forEach((box, i) =>
      box.append(action("Explorar", () => investigate(sectors[i].category, sectors[i].origin))),
    );
  el("catalog")
    .querySelectorAll(".line")
    .forEach((box, i) =>
      box.append(
        action("Ver anuncios", () => {
          const r = catalog[i];
          investigate(r.category, r.origin);
          el("term").value = (r.model || r.brand || "").slice(0, 100);
        }),
      ),
    );
}
function renderHorizon({ analytics: a }) {
  const target = el("horizonPlot"),
    day = el("horizon").value;
  const rows = a.outlook;
  target.replaceChildren(
    node(
      "p",
      "Hasta 30 productos por ventas fechadas en los últimos 30 días. Muestra local parcial. Plazos desde la primera observación.",
    ),
    pill("Predicción · IC del 95 %"),
    tip(
      "Intervalo de confianza del estimador. Las retiradas y los anuncios aún activos son censuras, no ventas.",
    ),
    table(
      [
        "Producto",
        "Origen",
        "Activos",
        "Ventas 30 d",
        "Rotación",
        "Meses de oferta",
        "Anuncios mín. / central / máx.",
        "Muestra",
        "Probabilidad",
      ],
      rows.map((r) => [
        action(r.name, () => detailFor(r.id)),
        r.origin,
        r.supply,
        r.sales,
        percent(r.turnover),
        r.saturation,
        r.ask.map(money).join(" / ") || "—",
        r.units,
        band(r.horizons[day]),
      ]),
      "Demanda por variante",
    ),
  );
  if (rows.length) {
    target.append(node("h3", "Ventas verificadas a 30 días"));
    barList(
      target,
      rows.slice(0, 8).map((r) => [r.name + " · " + r.origin, r.sales]),
    );
  }
}
el("horizon").onchange = () => renderHorizon(dashboard);
function renderFollowing({ favorites }) {
  const root = el("favorites");
  root.replaceChildren(
    ...favorites.map((f) => {
      const row = ui("div", "panel");
      row.append(
        pill(f.active ? "Activo" : f.state),
        node("h3", f.title),
        node("strong", money(f.price)),
        node(
          "p",
          "Rebajas confirmadas acumuladas " + money(f.drops) + " · Última observación " + date(f.last),
        ),
        node("small", f.risk.join(" · ") || "Sin señales registradas"),
        action("Analizar", () => detailFor(f.item)),
        action("Ver historial", () => historyFor(f.item)),
        favoriteButton(f.item, true),
        action(f.alerts + " avisos", () => {
          inboxForm.reset();
          inboxForm.elements.item.value = f.item;
          inboxStack = [];
          go("notifications");
        }),
      );
      return row;
    }),
  );
  if (!favorites.length)
    root.append(
      empty("Sin favoritos", "Usa «Seguir anuncio» en una ficha para recibir sus cambios."),
      routeButton("opportunities"),
    );
}
const inboxForm = el("inboxFilter");
formFields(inboxForm, [
  ["text", "Buscar", "search", { maxLength: 80 }],
  [
    "kind",
    "Tipo",
    choices(
      ["opportunity", "Oportunidad"],
      ["price", "Precio"],
      ["favorite", "Favorito"],
      ["market", "Mercado"],
      ["depreciation", "Depreciación"],
      ["aging", "Inmovilizado"],
    ),
  ],
  ["level", "Prioridad", choices(["priority", "Prioritaria ≥75"], ["critical", "Crítica según umbral"])],
  [
    "status",
    "Entrega",
    choices(
      ["local", "Local"],
      ["pending", "En cola"],
      ["sent", "Aceptada"],
      ["failed", "Fallida"],
      ["suspended", "Suspendida"],
      ["cancelled", "Cancelada"],
    ),
  ],
  ["item", "ID del anuncio", "search", { maxLength: 80 }],
  [
    "group",
    "Agrupar",
    [
      ["", "Cronológico"],
      ["kind", "Tipo"],
      ["day", "Fecha"],
    ],
  ],
  ["unread", "Solo nuevos", "checkbox"],
]);
let inboxStack = [],
  inboxRequest = 0,
  inboxTimer;
const clearInbox = action("Limpiar filtros", () => {
  inboxForm.reset();
  inboxStack = [];
  renderInbox();
});
inboxForm.append(clearInbox);
inboxForm.oninput = () => {
  clearTimeout(inboxTimer);
  inboxStack = [];
  inboxTimer = setTimeout(renderInbox, 230);
};
inboxForm.onsubmit = (e) => {
  e.preventDefault();
  renderInbox();
};
async function receipt(payload) {
  try {
    await api("read", "PUT", payload);
    await refresh();
  } catch (e) {
    report(e);
  }
}
el("readAll").onclick = () => receipt({ through: dashboard.summary.latest });
async function renderInbox() {
  if (!dashboard) return;
  const id = ++inboxRequest,
    query = formValues(inboxForm),
    mode = query.group;
  delete query.group;
  if (inboxStack.length) query.before = inboxStack.at(-1);
  const target = el("notices"),
    pager = el("older");
  el("inboxTitle").textContent = dashboard.summary.unread + " avisos nuevos";
  el("readAll").disabled = !dashboard.summary.unread;
  try {
    const page = await api("inbox", "POST", query);
    if (id !== inboxRequest) return;
    const groups = new Map();
    noticeBlocks(page).forEach((block, i) => {
      const event = page.items[i];
      const key =
        mode === "kind"
          ? event.label
          : mode === "day"
            ? new Date(event.stamp * 1000).toLocaleDateString("es-ES")
            : "";
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(block);
    });
    target.replaceChildren();
    for (const [name, blocks] of groups) {
      if (name) target.append(node("h3", name));
      target.append(...blocks);
    }
    if (!groups.size) target.append(empty("Sin avisos en esta página"));
    pager.replaceChildren();
    if (inboxStack.length)
      pager.append(
        action("Más recientes", () => {
          inboxStack.pop();
          renderInbox();
        }),
      );
    if (page.more)
      pager.append(
        action("Anteriores", () => {
          inboxStack.push(page.items.at(-1).id);
          renderInbox();
        }),
      );
  } catch (e) {
    if (session && id === inboxRequest)
      target.replaceChildren(empty("Error al consultar avisos"), action("Reintentar", renderInbox));
  }
}
async function inspectService(target) {
  try {
    const d = await api("system");
    if (!session || !target.isConnected) return;
    const mb = bytes => bytes == null ? "sin lectura" : (bytes / 1048576).toFixed(1) + " MiB";
    const channel = v => v ? "configurado" : "desactivado";
    target.replaceChildren(
      node("p", "Arranque " + date(d.startup) + " · Última sincronización " + (d.last_sync ? date(d.last_sync) : "pendiente")),
      node("p", "Memoria " + mb(d.rss) + " · CPU media " + d.cpu + " % de un núcleo · Disco libre " + mb(d.free) + " · Caché IA " + mb(d.cache_bytes)),
      node("p", "Firebase " + channel(d.firebase) + " · " + d.devices + " registros · Telegram " + channel(d.telegram) + " · Cola " + d.pending),
      node("p", "Copia " + (!d.backup ? "pendiente" : (d.backup.ok ? "verificada " : "fallida ") + date(d.backup.time * 1000))),
      node("p", d.degraded ? "Análisis externo pendiente de configuración. Se aplican las reglas locales." :
        "Análisis externo " + channel(d.active) + " · " + d.routes.join(", ")),
      node("p", "Últimas 24 h · " + d.incomplete + " análisis sin completar"),
      ...d.providers.map(p => node("small", p.provider + " · " + p.calls + " solicitudes · " + p.tokens + " tokens · reserva máxima " + money(p.cents) + " · errores " + p.errors + " · último estado " + p.state))
    );
    if (d.observation) {
      const trial = await api("observation");
      if (!session || !target.isConnected) return;
      target.append(node("strong", "Observación · " + trial.estado));
      for (const day of trial.dias) {
        const box = node("details","");
        box.append(node("summary", "Día " + day.día + (day["con ciclos"] ? "" : " · sin ciclos registrados")));
        for (const [k,v] of Object.entries(day.métricas)) box.append(node("p", k + " · " + v));
        target.append(box);
      }
    }
  } catch { if (target.isConnected) target.textContent = "Diagnóstico no disponible"; }
}
function sourceSuspended(c) {
  return c.name === "wallapop_live" && c.cooling && c.error?.startsWith("acceso denegado");
}

function renderSystem({ health: h, summary: s, connectors }) {
  el("runningStatus").textContent = el("running").textContent;
  const root = el("runtime");
  const details = node("div","");
  const denial = connectors.find(sourceSuspended);
  const warning = [];
  if (denial) {
    warning.push(node("p", "Wallapop está suspendido. Iniciar el monitor o reiniciar el servidor no reanuda las consultas a esta fuente."));
    warning.push(node("p", denial.error === "acceso denegado"
      ? "El rechazo anterior se guardó sin código HTTP ni etapa."
      : denial.error));
  }
  root.replaceChildren(
    ...warning,
    action("Consultar diagnóstico y observación", () => inspectService(details)), details,
    node(
      "p",
      "Tiempo en ejecución " +
        Math.floor(h.uptime / 60) +
        " min · Próximo ciclo del monitor " +
        (h.next_scan ? date(h.next_scan * 1000) : "sin programar") +
        " · SQLite " +
        (s.db_bytes / 1048576).toFixed(2) +
        " MB",
    ),
    node(
      "small",
      "Las cuotas son límites configurados localmente. El estado externo requiere validación del proveedor.",
    ),
    table(
      ["Fuente", "Estado", "Último ciclo", "Resultados", "Tiempo", "Errores"],
      connectors.map((c) => [
        c.name,
        sourceSuspended(c) ? "Suspendido" : c.error
          ? "Error"
          : c.cooling
            ? "En espera"
            : !h.running
              ? "Monitor pausado"
              : c.inactive
                ? "Inactivo"
                : c.stamp
                  ? "Con respuesta"
                  : "Pendiente de validar",
        date(c.stamp),
        c.items,
        c.ms + " ms",
        c.failures,
      ]),
      "Salud de conectores",
    ),
  );
}
function renderLearning({ performance: p }) {
  const target = el("learningPlot");
  target.replaceChildren();
  const segments = p.groups.filter((g) => g.dimension === "category" || g.dimension === "categoría");
  if (segments.length) {
    target.append(node("h3", "Beneficio realizado por categoría"));
    const known = segments.filter((g) => g.roi != null);
    if (known.length) {
      const max = Math.max(1, ...known.map((g) => Math.abs(g.roi)));
      for (const g of known) {
        const row = ui("div", "sampleBar"),
          magnitude = node("meter", "");
        magnitude.max = max;
        magnitude.value = Math.abs(g.roi);
        magnitude.setAttribute("aria-label", "Magnitud del ROI de " + g.key);
        row.append(
          node("span", g.origin + " · " + g.key),
          magnitude,
          ui("strong", amountTone(g.roi), gainPct(g.roi)),
        );
        target.append(row);
      }
    }
    target.append(
      table(
        ["Origen", "Categoría", "Ventas", "Resultado", "ROI", "Plazo medio"],
        segments.map((g) => [g.origin, g.key, g.closed, money(g.profit), gainPct(g.roi), duration(g.days)]),
        "Rendimiento",
      ),
    );
  }
  for (const [title, values, key, fmt] of [
    ["Duración por cierre", p.duration_series, "days", duration],
    ["Error de beneficio · Cierres personales vinculados", p.error_series, "error", money],
  ]) {
    target.append(node("h3", title));
    if (values.length < 2) {
      target.append(node("small", "Se necesitan al menos dos cierres."));
      continue;
    }
    const chart = ui("div", "chart");
    target.append(chart);
    plot(
      chart,
      values.map((v) => ({ ...v, day: v.stamp.slice(0, 10) })),
      key,
      fmt,
    );
  }
}
function configureAt(id) {
  el("edit").click();
  const target = id === "capital" ? el("fields").querySelector("[name=reserve]") : el(id);
  (target.querySelector("input,select") || target).focus({ preventScroll: true });
  target.scrollIntoView({ block: "center" });
}
for (const [id, title, hint] of [
  ["fields", "General y filtros", "Importes, consulta, intervalo y retención."],
  ["capital", "Capital y estrategia", "Reserva de caja y costes de operación."],
  ["limitRows", "Categorías", "Exposición y reglas específicas."],
  ["searchRows", "Monitorización", "Búsquedas por producto, fuente y frecuencia."],
  ["policy", "Proveedores e IA", "Cuotas, consumo, exploración y riesgo."],
  ["alertPolicy", "Notificaciones y Telegram", "Preferencias, horarios UTC y límites."],
]) {
  const block = ui("section", "panel");
  const b = action("Configurar", () => configureAt(id));
  block.append(node("h3", title), node("p", hint), b);
  el("settingsLinks").append(block);
}
function resetPanel() {
  clearTimeout(searchTimer);
  clearTimeout(inboxTimer);
  inboxStack = [];
  filters = {};
  categorySeen.clear();
  categorySeen.add("Sin clasificar");
  fillCategories();
  statementCache = null;
  ledgerQuery = null;
  ledgerPage = 1;
  ++chartRequest;
  ++ledgerRequest;
  ++inboxRequest;
  document.querySelectorAll("dialog").forEach((d) => d.close());
  for (const id of ["inboxFilter", "customRange", "ledgerFilter", "filterForm"]) el(id).reset();
  for (const id of [
    "kpis",
    "chart",
    "donut",
    "leads",
    "feed",
    "guidance",
    "effective",
    "cashLink",
    "marketInsights",
    "horizonPlot",
    "allocation",
    "ledgerResult",
    "ledgerPager",
    "learningPlot",
    "runtime",
    "disk",
    "detailBody",
    "origin",
    "preview",
    "runningStatus",
    "inboxTitle",
    "bell",
  ])
    el(id).replaceChildren();
  history.replaceState(null, "", location.pathname);
  el("period").value = "30";
  el("customRange").hidden = true;
}
window.addEventListener("offline", () => {
  if (session) el("notice").textContent = "Sin conexión. Los datos pueden estar desactualizados.";
});
window.addEventListener("online", () => {
  if (session) refresh().catch(report);
});

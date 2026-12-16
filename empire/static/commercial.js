// Decisions use the version shown when the dialogue opened, even across a refresh.
let pendingReason;
const dispositions = { discard: "Descartar", accept: "Aceptar", reopen: "Reabrir" };
function resetCommercial() {
  pendingReason = null;
  el("reasonDialog").close();
  for (const id of ["reasonForm", "capitalForm", "replayForm"]) el(id).reset();
  for (const id of [
    "results",
    "models",
    "modelStatus",
    "reasonTitle",
    "reasonError",
    "scenarios",
    "replayResult",
  ])
    el(id).replaceChildren();
}
function askReason(title, path, payload, experimental = false) {
  pendingReason = { path, payload };
  el("reasonForm").reset();
  el("reasonTitle").textContent = title;
  el("reasonError").textContent = "";
  el("experimentalField").hidden = !experimental;
  el("experimental").required = experimental;
  el("reasonDialog").showModal();
}
function decisionControls(line, a) {
  if (!a.original) {
    line.append(node("small", "Registro anterior sin predicción vinculable"));
    return;
  }
  const plan = a.original.plans["rápida"];
  line.append(
    node(
      "small",
      "Predicción original #" +
        a.seq +
        " · v" +
        plan.version +
        " · Beneficio rápido " +
        money(plan.expected) +
        " · " +
        duration(plan.days),
    ),
  );
  for (const c of a.decisions)
    line.append(node("small", date(c.stamp) + " · " + dispositions[c.kind] + " · " + c.reason));
  if (a.purchased) return;
  const last = a.decisions[0];
  const options =
    last?.kind === "discard" ? ["reopen"] : last?.kind === "accept" ? ["discard"] : ["accept", "discard"];
  for (const kind of options) {
    const label = dispositions[kind];
    line.append(
      action(label, () =>
        askReason(label + " · " + a.title, "decisions", {
          request: crypto.randomUUID(),
          prediction: a.seq,
          kind,
          previous: last?.seq || 0,
        }),
      ),
    );
  }
}
function stockDetails(line, u) {
  line.append(
    node(
      "small",
      duration(u.age) +
        " en inventario · Adquisición " +
        money(u.acquisition) +
        " · " +
        (u.strategy || "Sin estrategia"),
    ),
  );
  if (!u.sold) {
    line.append(
      node(
        "small",
        "Riesgo por antigüedad y depreciación " +
          u.depreciation_risk +
          " · Valor declarado " +
          money(u.declared),
      ),
      node(
        "small",
        "Objetivo " +
          money(u.target) +
          " · Equilibrio " +
          money(u.break_even) +
          " · Potencial " +
          money(u.potential),
      ),
      node(
        "small",
        "Referencia inferior " +
          money(u.reference) +
          " · Diferencia con objetivo " +
          (u.depreciation == null ? "sin datos" : u.depreciation + " %"),
      ),
      node("strong", u.note + (u.suggestion ? " · " + money(u.suggestion) : "")),
      action("Reparación", () => movement("repair", u.item)),
      action("Mantenimiento", () => movement("maintenance", u.item)),
    );
  } else line.append(action("Devolución", () => movement("return", u.item, u.proceeds)));
  line.append(action("Incidencia", () => movement("incident", u.item)));
  const details = node("details", "");
  details.append(node("summary", "Previsión y movimientos"));
  if (u.forecast) {
    const f = u.forecast,
      e = u.errors;
    details.append(
      node(
        "p",
        "Original v" +
          f.version +
          " · Compra " +
          money(f.price) +
          " · Coste " +
          money(f.cost) +
          " · Salida " +
          money(f.estimate) +
          " · Beneficio " +
          money(f.expected) +
          " · " +
          duration(f.days),
      ),
      node(
        "p",
        "Diferencias reales frente a previsión · Compra " +
          money(e.purchase) +
          " · Coste " +
          money(e.cost) +
          " · Venta " +
          money(e.sale) +
          " · Beneficio " +
          money(e.profit) +
          " · " +
          duration(e.days),
      ),
    );
  } else details.append(node("p", "Sin predicción original asociada"));
  if (u.marks.length) {
    details.append(node("p", "Cuartil inferior de ventas comparables"));
    barList(
      details,
      u.marks.map((m) => [m.day, m.estimate]),
      money,
    );
  }
  for (const e of u.events)
    details.append(
      node("small", date(e.stamp) + " · " + kinds[e.kind] + " · " + (e.note || money(e.amount))),
    );
  line.append(details);
}
function renderCommercial({ performance: p, models: m, analytics }) {
  const box = el("results"),
    models = el("models");
  const rate = (value) => (value == null ? "Sin datos" : value + " %");
  box.replaceChildren(
    node(
      "p",
      "Libro completo · Realizado " +
        money(p.profit) +
        " · ROI " +
        rate(p.roi) +
        " · Venta media " +
        duration(p.days),
    ),
    node(
      "p",
      "Potencial estimado " +
        money(p.potential) +
        " sobre " +
        p.known +
        " unidades con previsión · Capital con 30 días o más " +
        money(p.stale),
    ),
    node("h3", "Concentración del inventario"),
  );
  if (p.concentration.length)
    barList(
      box,
      p.concentration.map((g) => [g.origin + " · " + g.category, g.cost]),
      money,
    );
  else box.append(node("p", "Sin capital inmovilizado"));
  box.append(node("h3", "Rendimiento por origen y segmento"));
  for (const g of p.groups)
    box.append(
      node(
        "p",
        [
          g.origin,
          g.dimension,
          g.key,
          g.closed + " ventas",
          money(g.profit),
          "ROI " + rate(g.roi),
          duration(g.days),
        ].join(" · "),
      ),
    );
  window.EmpirePerformance.renderPerformance(box, analytics);
  box.append(
    node("h3", "Aprendizaje personal"),
    node("p", p.personal + " cierres vinculados · Error absoluto medio en beneficio " + money(p.mae)),
    node(
      "small",
      "Sesgo de selección posible. Solo se conocen resultados de compras cerradas. " +
        Object.entries(p.selection)
          .map(([k, n]) => (dispositions[k] || k) + " " + n)
          .join(" · "),
    ),
  );
  if (p.selection_warning)
    box.append(
      node("strong", "Muestra seleccionada · " + p.open_linked + " compras vinculadas siguen abiertas"),
    );
  for (const g of p.selection_groups)
    box.append(
      node(
        "small",
        g.category +
          " · " +
          g.detected +
          " detectadas / " +
          g.bought +
          " compradas / " +
          g.closed +
          " cerradas · Puntuación media " +
          g.average_score +
          " frente a " +
          (g.closed_score ?? "sin datos") +
          " entre las cerradas",
      ),
    );
  if (p.drift)
    box.append(
      node(
        "p",
        "Error en dos bloques de cinco cierres · " +
          money(p.drift.previous) +
          " → " +
          money(p.drift.recent) +
          (p.drift.degraded ? " · Posible degradación" : "") +
          (p.drift.shift ? " · Cambio de sesgo" : ""),
      ),
    );
  for (const s of p.parallel)
    box.append(
      node(
        "small",
        "Seguimiento en paralelo v" + s.model + " · " + s.n + " casos · Error medio absoluto " + money(s.mae),
      ),
    );
  models.replaceChildren(
    node("strong", "Activa v" + m.active),
    action("Evaluar candidato", async () => {
      try {
        const result = await api("models", "POST", {
          kind: "evaluate",
          reason: "Evaluación manual",
          version: m.active,
          revision: m.revision,
        });
        el("modelStatus").textContent = result.candidate
          ? "Evaluada v" + result.candidate
          : "Datos cronológicos insuficientes.";
        await refresh();
      } catch (error) {
        report(error);
      }
    }),
  );
  for (const v of m.versions) {
    const r = v.report;
    const row = node("section", "");
    row.append(node("p", "v" + v.version + " · " + r.reason));
    if (v.parent)
      row.append(
        node(
          "small",
          "Frente a v" +
            v.parent +
            " · Corte " +
            date(r.cutoff) +
            " · " +
            r.train +
            " entrenamiento / " +
            r.test +
            " evaluación · Error " +
            money(r.active_mae) +
            " → " +
            money(r.candidate_mae),
        ),
      );
    if (v.invalid) row.append(node("strong", "Invalidada por devolución"));
    else if (v.version !== m.active && (v.used || v.parent === m.active)) {
      const label = (v.used ? "Restaurar" : "Activar") + " v" + v.version;
      row.append(
        action(label, () =>
          askReason(
            label,
            "models",
            { kind: v.used ? "restore" : "activate", version: v.version, revision: m.revision },
            !r.qualified,
          ),
        ),
      );
    }
    models.append(row);
  }
  for (const c of m.changes)
    models.append(
      node("small", (c.stamp ? date(c.stamp) : "Inicio") + " · v" + c.version + " · " + c.reason),
    );
}
document.addEventListener("DOMContentLoaded", () => {
  el("cancelReason").onclick = () => el("reasonDialog").close();
  el("reasonForm").onsubmit = async (event) => {
    event.preventDefault();
    const { path, payload } = pendingReason;
    if (path === "models") payload.experimental = el("experimental").checked;
    try {
      await api(path, "POST", { ...payload, reason: el("reason").value });
      el("reasonDialog").close();
      el("detail").close();
      await refresh();
    } catch {
      if (session) el("reasonError").textContent = "Revisa el motivo y actualiza la decisión o la versión.";
    }
  };
  el("capitalForm").onsubmit = async (event) => {
    event.preventDefault();
    const target = el("scenarios");
    target.textContent = "Calculando con el inventario actual…";
    try {
      const rows = await api("capital", "POST", { amount: Math.round(el("virtualCash").value * 100) });
      target.replaceChildren(
        node("p", "Simulación puntual · " + date(new Date()) + " · El saldo real permanece intacto"),
      );
      for (const row of rows) {
        target.append(node("strong", money(row.cash)));
        if (!Object.keys(row.portfolios).length) target.append(node("p", "Sin oportunidades compatibles"));
        for (const [name, p] of Object.entries(row.portfolios)) {
          portfolioTable(target, p);
          target.append(
            node(
              "p",
              [
                name,
                p.units + " compras virtuales",
                "Coste " + money(p.cost),
                "Beneficio esperado " + money(p.expected),
                "Bajo caída " + money(p.stress),
                p.unsupported + " sin probabilidad a 30 días",
                p.gap == null ? "Sin contraste exhaustivo" : "Brecha de utilidad " + p.gap,
              ].join(" · "),
            ),
          );
        }
      }
    } catch {
      if (session) target.textContent = "No se pudo completar la comparación.";
    }
  };
  el("replayForm").onsubmit = async (event) => {
    event.preventDefault();
    const target = el("replayResult"),
      file = el("replayFile").files[0],
      active = session;
    try {
      if (file.size > 65536) throw new Error();
      const input = JSON.parse(await file.text());
      if (active !== session) return;
      const data = await api("simulate", "POST", input);
      target.replaceChildren(node("h3", "Simulación · " + data.origin + " · " + data.trace));
      for (const r of data.results) {
        target.append(
          node(
            "strong",
            (r.diversify ? "Diversificar" : "Sin límite por categoría") +
              " · " +
              (r.reinvest ? "Reinvertir" : "Conservar ganancias"),
          ),
          node(
            "p",
            [
              r.buys + " compras",
              r.sold + " ventas",
              r.unfilled + " pendientes",
              "Caja " + money(r.cash),
              "Inmovilizado " + money(r.locked),
              "Resultado " + money(r.realized),
              "Pérdidas " + money(r.losses),
              "Gastos " + money(r.fees),
              "Reparación " + money(r.repairs),
              "Déficit máximo " + money(r.deficit),
            ].join(" · "),
          ),
          graph(
            r.curve.map((c) => c.cash),
            "Caja virtual",
          ),
        );
        for (const [id, s] of Object.entries(r.stock))
          target.append(
            node("small", id + " · Coste " + money(s.cost) + " · Última referencia " + money(s.mark)),
          );
      }
    } catch {
      if (active === session)
        target.textContent = "Histórico incompatible. Revisa tamaño, importes y secuencia de eventos.";
    }
  };
});

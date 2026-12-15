(function () {
  function fmtEur(cents) {
    if (cents === null || cents === undefined) return "—";
    return (cents / 100).toFixed(2) + " €";
  }

  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = String(text);
    if (cls) node.className = cls;
    return node;
  }

  function renderPerformance(container, data) {
    container.replaceChildren();
    if (!data || !data.account) {
      container.appendChild(el("p", "Sin datos de rendimiento disponibles."));
      return;
    }
    const grid = el("div", null, "perf-grid");
    const items = [
      ["Capital inicial", fmtEur(data.account.initial)],
      ["Capital disponible", fmtEur(data.account.available)],
      ["Beneficio realizado", fmtEur(data.account.profit)],
      ["Beneficio potencial", fmtEur(data.inventory_summary.potential_profit)],
      ["ROI realizado", (data.realized_roi * 100).toFixed(1) + " %"],
      ["Capital inmovilizado", fmtEur(data.inventory_summary.immobilized_capital)],
      [
        "Tiempo medio venta",
        data.avg_sale_days !== null ? data.avg_sale_days + " d" : "—",
      ],
      ["Modelo activo", data.models.active.version],
    ];
    for (const [label, value] of items) {
      const card = el("div", null, "perf-card");
      card.appendChild(el("small", label));
      card.appendChild(el("strong", value));
      grid.appendChild(card);
    }
    container.appendChild(grid);

    const err = data.prediction_errors;
    const errLine =
      "Operaciones cerradas: " +
      err.counts.closed_sales +
      " · Descartadas: " +
      err.counts.discarded +
      " · Abiertas: " +
      err.counts.bought_open +
      (err.brier_30 !== null ? " · Brier 30d: " + err.brier_30 : "");
    container.appendChild(el("p", errLine));

    const diag = data.models.diagnostics;
    const diagLine =
      "Deriva: " +
      diag.drift.reason +
      " · Degradación: " +
      diag.degradation.reason;
    container.appendChild(el("p", diagLine));
  }

  window.EmpirePerformance = { renderPerformance: renderPerformance };
})();

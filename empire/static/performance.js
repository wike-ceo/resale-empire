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
    container.appendChild(el("h3","Mercados de la muestra local"));
    for (const m of data.markets) {
      container.appendChild(el("p",[m.category,m.origin,m.status,m.comparables+" comparables",m.active_competition+" ofertas", "margen medio "+fmtEur(m.avg_net_margin), "índice "+m.market_score].join(" · ")));
    }
    for (const [origin, plan] of Object.entries(data.portfolios)) {
      if (plan.picks.length) container.appendChild(el("small",origin+" · Concentración por categoría (HHI) "+plan.concentration_hhi+" · Pérdida total de la mayor unidad "+fmtEur(plan.worst_single_loss)+" · Conservar efectivo 0 €"));
    }
    if (data.allocation_preview) container.appendChild(el("small","Distribución orientativa de consultas · "+Object.entries(data.allocation_preview.allocation).map(([k,v])=>k+" × "+v).join(" · ")));
  }

  window.EmpirePerformance = { renderPerformance: renderPerformance };
})();

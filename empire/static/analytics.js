// All API-derived values enter the DOM as plain text.
const percent = v => v == null ? "Sin datos" : (100*v).toLocaleString("es-ES",{maximumFractionDigits:1})+" %";
const duration = d => d == null ? "Sin plazo" : d.toLocaleString("es-ES",{maximumFractionDigits:2})+" días";
const band = p => p ? percent(p.probability)+" · IC 95 % de "+percent(p.low)+" a "+percent(p.high) : "Datos insuficientes";

function barList(box,values,format=String) {
  const max=Math.max(1,...values.map(v=>v[1]??0));
  for (const [label,v] of values) {
    const row=node("div","");
    row.className="sampleBar";
    const line=node("meter","");
    line.max=max;
    line.value=v??0;
    line.hidden=v==null;
    line.setAttribute("aria-label",label);
    row.append(node("span",label),line,node("strong",v==null?"—":format(v)));
    box.append(row);
  }
}

function renderForecast(card,item,v) {
  const {demand:d,forecast:f,strategies}=v;
  card.append(node("strong",v.classification+" · v"+v.model),
    node("small",v.priority_reason),
    node("small","Caja necesaria "+percent(v.exposure.cash_fraction)+" · En producto "+money(v.exposure.product)+" · En categoría "+money(v.exposure.category)),
    node("small","Beneficio según modelo "+money(v.personal_margin)+" · "+(v.invalidation.join(" · ")||"Muestra parcial, venta incierta")));
  if(v.conditional) card.append(node("small","Tras "+duration(v.conditional.age)+" de seguimiento, venta en 7 días adicionales · "+band(v.conditional.p7)));
  if (v.hints.length || v.risk.length || v.duplicate) {
    const review=node("details","");
    review.className="forecast";
    review.append(node("summary","Revisar indicios"),
      node("p","Anuncio "+money(item.price)+" · Mediana de ventas "+money(v.typical)),
      node("small","Identidad comparada · "+v.identity.slice(1).filter(Boolean).join(" · ")),
      node("small",[...v.hints,...v.risk,v.duplicate?"Publicación repetida de "+v.duplicate:""].filter(Boolean).join(" · ")),
      node("small","Contrasta la descripción, la unidad ofertada y las ventas del historial antes de decidir."));
    card.append(review);
  }
  const panel=node("details","");
  panel.className="forecast forecastData";
  panel.append(node("summary","Demanda y estrategias"),
    node("small",item.origin+" · Muestra local parcial · Las cifras se refieren a esta variante."),
    node("h3","Oferta y ventas verificadas"));
  barList(panel,[["Activos",d.supply],...Object.entries(d.sales).map(([k,n])=>[k+" días",n])]);
  panel.append(node("small",d.dated+" ventas fechadas · "+d.undated+" sin fecha · — sin datos"),
    node("small","Precios confirmados en ofertas activas · "+percent(d.price_quality)),
    node("p","Rotación a 30 días · "+percent(d.turnover)),
    node("small","Ventas por oferta · "+(d.demand_supply??"—")+" · Meses de oferta · "+(d.saturation??"—")),
    node("small","Concentración HHI · "+(d.seller_hhi??"—")+" · "+d.known_sellers+" ofertas con vendedor identificado"),
    node("small","Favoritos por día de antigüedad · "+(d.favorites_per_day??"—")));
  if (d.emerging) panel.append(node("strong","Demanda emergente en la última semana"));
  if (d.supply_history.length) {
    panel.append(node("h3","Oferta activa por día observado"));
    barList(panel,d.supply_history.map(x=>[x.day,x.active]));
  }
  panel.append(node("h3","Mediana de venta por tramo"));
  barList(panel,d.price_history.map(h=>[(h.days_ago+15)+"–"+h.days_ago+" d",h.median]),money);
  if (d.seasonality) {
    panel.append(node("h3","Estacionalidad · media = 1"));
    barList(panel,d.seasonality.map((v,i)=>[new Intl.DateTimeFormat("es",{month:"long"}).format(new Date(2020,i,1)),v]));
  } else panel.append(node("small","Estacionalidad · sin dos años completos"));
  panel.append(node("h3","Probabilidad estimada de venta"),
    node("small","Desde la primera observación · "+f.units+" unidades · "+f.events+" ventas · "+f.censored+" censuradas"));
  if (f.reason) panel.append(node("p","Datos insuficientes. "+f.reason));
  else {
    for (const [k,p] of Object.entries(f.horizons)) {
      panel.append(node("strong",k==="1"?"24 horas":k+" días"),node("small",band(p)+(p?" · "+p.at_risk+" en seguimiento":"")));
    }
    panel.append(node("p","Mediana · "+duration(f.median)),node("small","Límites de la mediana al 95 % · "+duration(f.median_low)+" / "+duration(f.median_high)));
  }
  panel.append(node("h3","Estrategias de reventa"),node("small","Estimaciones por precios de venta verificados. El plazo depende del seguimiento de ofertas de precio similar."));
  if (!strategies.length) panel.append(node("p","Datos insuficientes o precio pendiente de verificar."));
  for (const s of strategies) {
    const row=node("section","");
    row.append(node("strong",s.strategy+" · "+money(s.price)),
      node("p","Neto "+money(s.profit)+" · ROI "+s.roi+" %"),
      node("small","Comisión y depreciación "+money(s.deductions)),
      node("small",duration(s.days)+" · "+s.units+" unidades · Confianza "+s.confidence),
      node("small","Riesgo · "+(s.risk.join(" · ")||"sin indicios adicionales")));
    panel.append(row);
  }
  card.append(panel);
}

function renderAnalytics(data) {
  const a=data.analytics;
  const target=el("analytics");
  target.replaceChildren(node("small",a.coverage+" · "+date(a.as_of)+" · Estimaciones sujetas a cobertura y sesgo de selección."));
  target.append(node("small","La liquidez se ordena por el límite inferior del intervalo al 95 %. Los márgenes corresponden a oportunidades elegibles."));
  const group=node("div","");
  group.className="analysisGrid";
  for (const [label,rows,render] of [
    ["Liquidez a 30 días",a.rank,r=>r.category+" · "+r.name+" · "+band(r.p30)+" · "+duration(r.days)+" · "+r.units+" unidades"],
    ["Categorías por margen mediano",a.categories,r=>r.category+" · "+money(r.median)+" estimados · "+r.count+" oportunidades"],
    ["Tendencias",a.trends,r=>r.name+" · "+(r.emerging?"Demanda emergente · ":"")+(r.price_change==null?"Sin tendencia de precio":"Precio de venta "+r.price_change+" %")]
  ]) {
    const block=node("section","");
    block.append(node("h3",label));
    if (!rows.length) block.append(node("p","Datos insuficientes"));
    for (const r of rows) block.append(node("p",render(r)),node("small",r.origin));
    group.append(block);
  }
  target.append(group,node("h3","Asignación de capital a 30 días"),
    node("small","Simulación por origen. Las combinaciones son alternativas. Solo se incluyen oportunidades con probabilidad estimable. El capital sin vender sigue inmovilizado."));
  if (!Object.keys(a.portfolios).length) target.append(node("p","Sin oportunidades que cumplan los filtros."));
  for (const [origin,plan] of Object.entries(a.portfolios)) {
    target.append(node("strong",origin+" · "+plan.evaluated+" evaluadas · "+plan.unsupported+" sin probabilidad a 30 días"));
    if (!plan.picks.length) {
      target.append(node("p","Sin combinación respaldada por datos y límites de caja."));
      continue;
    }
    target.append(node("p","Coste "+money(plan.cost)+" · Saldo libre restante "+money(plan.remaining)),
      node("p","Capital recuperable estimado "+money(plan.recovery)+" · Beneficio esperado "+money(plan.expected)),
      node("small",(plan.approximate?"Búsqueda aproximada":"Comparación exhaustiva")+" · Se penalizan la incertidumbre, los riesgos y repetir categoría."));
    target.append(node("strong","Capital recuperable por plazo"));
    for (const [day,r] of Object.entries(plan.recovery_curve)) {
      target.append(node("small",day+" d · "+(r ? money(r.probability)+" · Sensibilidad "+money(r.low)+" – "+money(r.high) : "Datos insuficientes")));
    }
    const alt=plan.best_single;
    if (alt) target.append(node("p","Mejor compra individual · "+alt.title+" · "+money(alt.expected)+" esperados con "+money(alt.cost)));
    target.append(node("p","Mantenimiento "+money(plan.holding)+" · Riesgo ponderado "+money(plan.risk_amount)+" · Resultado con caída del "+plan.stress_percent+" % en salida neta "+money(plan.stress)),
      node("small",plan.correlations.length?plan.correlations.map(c=>c.a[3]+" / "+c.b[3]+" · r ajustada "+c.r+" en "+c.weeks+" semanas").join(" · "):"Correlación sin evidencia suficiente"));
    for (const x of plan.picks) {
      target.append(node("strong",x.title+" · "+money(x.cost)+" · "+x.category),
        node("small",x.factors.join(" · ")) ,
        node("small","Margen si se vende "+money(x.margin)+" · Venta a 30 días · "+band(x.probability)+" · "+duration(x.days)),
        node("small","Beneficio esperado "+money(x.expected)+" · "+money(x.daily)+"/día · ROI estimado "+x.expected_roi+" % · Coste de oportunidad "+money(x.hurdle)+" · Penalización por riesgo "+percent(x.risk_penalty)));
    }
  }
  const pages=el("pageReport");
  pages.replaceChildren();
  if (data.coverage.length) pages.append(node("h3","Cobertura aproximada de Browse"));
  for (const p of data.coverage) {
    const sample = p.unique_items + " anuncios únicos" + (p.total ? " de ≈" + p.total : " · Total desconocido");
    pages.append(node("p",p.term+" · "+sample+" · Página "+p.last_page+
      (p.capped?" · Límite o página repetida":p.cursor?" · Hay más páginas":"")+(p.partial?" · Parcial":"")),
      node("small",p.hits+" oportunidades nuevas en "+p.runs+" consultas · Bonificación de prioridad "+p.bonus+" · "+date(p.updated*1000)));
  }
}

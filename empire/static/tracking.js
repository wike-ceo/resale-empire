// Configuration is serialized explicitly. No secrets enter these controls.
const trackingLabels = {
  product_limit:"Exposición por producto (€)", category_limit:"Exposición por categoría (€)",
  risk_budget:"Tope de riesgo ponderado (€)", holding_daily:"Mantenimiento diario por unidad (€)", stress_percent:"Caída simulada de la salida neta (%)",
  commission_bps:"Comisión de venta (%)",depreciation_bps:"Depreciación prevista (%)",
  hurdle_bps:"Coste de oportunidad a 30 días (%)",browse_pages:"Páginas por búsqueda eBay",
  allocation:"Tope acumulado para nuevas compras (€)",
  discovery:"Descubrimiento automático", exploration:"Cuota experimental (%)",
  candidates:"Máximo de candidatos", browse_daily:"Límite eBay / 24 h",
  browse_interval:"Pausa mínima eBay (s)", ai:"Proveedor de análisis",
  ai_budget:"Tope mensual reservado (€)", ai_reserve:"Reserva por consulta (€)",
  ai_daily:"Consultas de IA / 24 h", ai_photos:"Autorizar análisis de foto",
  query:"Producto o palabras", category:"Categoría", category_id:"ID de categoría eBay",
  interval:"Frecuencia (s)", platform:"Plataforma", experimental:"Experimental",
  minimum:"Mínimo (€)", maximum:"Máximo (€)", budget:"Coste máximo (€)",
  min_profit:"Beneficio mínimo (€)", min_roi_bps:"ROI mínimo (%)"
};
const policyKeys=["category_limit","product_limit","risk_budget","holding_daily","stress_percent","commission_bps","depreciation_bps","hurdle_bps","browse_pages","discovery","exploration","candidates","browse_interval","browse_daily","ai","ai_daily","ai_budget","ai_reserve","ai_photos"];
const moneyFields=["category_limit","product_limit","risk_budget","holding_daily","commission_bps","depreciation_bps","hurdle_bps","allocation","ai_budget","ai_reserve","minimum","maximum","budget","min_profit","min_roi_bps"];
const bounds={stress_percent:[0,100],commission_bps:[0,100],depreciation_bps:[0,100],hurdle_bps:[0,100],browse_pages:[1,200],exploration:[0,100],candidates:[1,20],browse_interval:[20,86400],browse_daily:[1,5000],ai_daily:[0,1000],interval:[5,86400]};
function policyInput(key,value,required=true) {
  const box=node("label",trackingLabels[key]);
  const options=key==="platform"?{all:"Todas",wallapop:"Wallapop",ebay:"eBay",demo:"Demo"}:
    key==="ai"?{rules:"Solo reglas",openai:"OpenAI · opcional"}:null;
  const input=document.createElement(options?"select":"input");
  input.dataset.field=key;
  if (options) {
    for (const [k,v] of Object.entries(options)) input.add(new Option(v,k));
    input.value=value;
  } else if (typeof value==="boolean") {
    input.type="checkbox";
    input.checked=value;
  } else if (bounds[key] || moneyFields.includes(key)) {
    const [min,max]=bounds[key] || [key==="ai_reserve"?0.01:0,1000000];
    input.type="number";
    input.min=min; input.max=max; input.required=required;
    input.step=moneyFields.includes(key)?0.01:1;
    if (value!=null) input.value=value/(moneyFields.includes(key)?100:1);
  } else {
    input.value=value||"";
    input.maxLength=80;
    if (key==="category_id") input.pattern="[0-9]{1,12}";
  }
  box.append(input);
  return box;
}

function readPolicy(root) {
  const data={};
  for (const input of root.querySelectorAll("[data-field]")) {
    const key=input.dataset.field;
    if (input.type==="checkbox") data[key]=input.checked;
    else if (input.value.trim()) data[key]=input.type!=="number"?input.value.trim():
      Math.round(Number(input.value)*(moneyFields.includes(key)?100:1));
  }
  return data;
}

function addRow(search,data={}) {
  const row=node("div","");
  row.className="ruleRow";
  const values=search?{query:"",category:"",category_id:"",interval:300,platform:"all",experimental:false,...data}:
    {category:"",product_limit:null,category_limit:null,allocation:null,minimum:null,maximum:null,budget:null,min_profit:null,min_roi_bps:null,...data};
  for (const [k,v] of Object.entries(values)) row.append(policyInput(k,v,search));
  row.append(action("Quitar",()=>row.remove()));
  el(search?"searchRows":"limitRows").append(row);
}

function editPolicy(cfg) {
  el("policy").replaceChildren(...policyKeys.map(k=>policyInput(k,cfg[k],!["category_limit","product_limit","risk_budget"].includes(k))));
  el("searchRows").replaceChildren();
  el("limitRows").replaceChildren();
  for (const q of cfg.searches) addRow(true,q);
  for (const [category,rule] of Object.entries(cfg.category_limits)) addRow(false,{category,...rule});
}

function collectPolicy() {
  const limits=Object.create(null);
  for (const row of el("limitRows").children) {
    const {category,...rule}=readPolicy(row);
    if (!category || category in limits) throw new Error("Categoría vacía o duplicada");
    limits[category]=rule;
  }
  return {...readPolicy(el("policy")),searches:Array.from(el("searchRows").children,readPolicy),category_limits:limits};
}

function renderTracking(data) {
  const {health,ai_stats:ai,settings}=data;
  el("usage").textContent="eBay "+health.ebay_mode+" · "+data.browse_usage+"/"+settings.browse_daily+
    " consultas en 24 h · IA "+(settings.ai==="rules"?"local":health.ai_available?"OpenAI":"sin clave")+
    " · Mes: "+ai.calls+" llamadas · "+ai.tokens+" tokens comunicados · "+data.ai_unreported+" llamadas sin consumo informado · "+money(ai.reserved)+" de "+money(settings.ai_budget)+
    " reservados · "+ai.failures+" errores · "+ai.hits+" aciertos de caché acumulados";
  el("sources").replaceChildren(...data.connectors.map(c=>node("p",
    [c.name,date(c.stamp),c.calls+" ciclos",c.items+" resultados",c.ms+" ms",c.failures+" fallos",c.partial?"ventana parcial":"",c.error].filter(Boolean).join(" · "))));
  const watch=el("watch"),last=watch.value;
  watch.replaceChildren(new Option("Todas las búsquedas",""));
  for (const w of data.watches) {
    const q=w.query;
    watch.add(new Option([q.platform,q.category,q.query,q.category_id,w.matches+" coincidencias",w.last?w.last.runs+" ciclos":""].filter(Boolean).join(" · "),w.key));
  }
  if (data.watches.some(w=>w.key===last)) watch.value=last;
  el("prospects").replaceChildren(...data.discovery.map(c=>{
    const row=node("section","");
    const q=c.search;
    row.append(node("strong",[q.category,q.query].filter(Boolean).join(" · ")+" · "+c.score+"/100"),
      node("small",c.origin+" · "+(q.experimental?"Experimental":"Consolidada")),
      node("p",c.sales+" ventas · "+(c.active==null?"oferta desconocida":c.active+" activos")+" · Liquidez "+c.liquidity+"/100"),
      node("small","Margen estimado "+money(c.margin)+" · "+(c.affordable==null?"Sin precio de compra":c.affordable?"Dentro del límite":"Fuera de rango")));
    row.append(node("small",[c.coverage,c.sample_fraction==null?"Cobertura desconocida":"Ventana "+percent(c.sample_fraction),"Evidencia "+c.quality+"/100",c.frequency+" oportunidades en 90 días",c.personal+" cierres personales",c.personal_roi==null?"":"ROI "+c.personal_roi+" %"].filter(Boolean).join(" · ")));
    return row;
  }));
  if (!data.discovery.length) el("prospects").append(node("p",settings.discovery?"Esperando candidatos.":"Descubrimiento desactivado."));
}

function photo(anchor,url) {
  if (!url || !/^https:\/\/(?:i\.ebayimg\.com|cdn\.wallapop\.com)\//i.test(url)) return;
  const a=node("a","Fotografía ↗");
  a.rel="noopener noreferrer"; a.target="_blank"; a.href=url;
  anchor.append(a);
}

function alertDetails(line,a) {
  const d=a.detail;
  if (!d) return;
  line.prepend(node("strong",d.platform+" · Prioridad "+d.priority+" · Confianza "+d.confidence));
  line.append(node("small","Anuncio "+money(a.price)+" · Coste "+money(a.cost)+" · Reventa estimada "+
    money(a.estimate)+" · ROI "+d.roi+" % · "+(d.days==null?"Sin plazo":d.days+" días estimados")+
    " · Antigüedad al detectar: "+d.age_minutes+" min"),
    node("small","Riesgos: "+(d.risk.join(", ")||"sin señales")+" · "+d.reasons.join(" · ")));
  if (d.photo) {
    const preview=action("Ver fotografía",()=>{
      const img=document.createElement("img");
      img.alt=d.product;
      img.referrerPolicy="no-referrer";
      img.src=d.photo;
      img.loading="lazy";
      preview.replaceWith(img);
    });
    line.append(preview);
    photo(line,d.photo);
  }
}

function insight(card,item,v) {
  const info=v.analysis;
  const tags=[info.brand,info.model,info.variant,info.version,info.condition,info.warranty,...info.accessories].filter(Boolean);
  if (tags.length) card.append(node("small","Ficha local · "+tags.join(" · ")));
  const hints=Object.values(v.suggestions);
  if (hints.length) card.append(node("small","IA · Revisar: "+hints.join(" · ")));
  if (v.duplicate) card.append(node("small","Posible duplicado de "+v.duplicate));
  if (v.previous_state) card.append(node("strong",v.previous_state+" → "+item.state));
  if (v.favorites_daily!=null) card.append(node("small",v.favorites_daily+" favoritos/día"));
  card.append(node("small","Publicado "+date(item.created)));
}

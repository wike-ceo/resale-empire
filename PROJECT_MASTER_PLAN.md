# Plan maestro de Resale Empire

**Lectura actual** · [Inicio](START_HERE.md) y [control de fase 7A](PHASE_7_PROGRESS.md). Las fases 0–6 siguen entregadas. Infraestructura 7A cerrada. 7B autorizada e integrada, con validación pendiente según el control de fase. El registro de requisitos y aceptación por fase al final amplía las tablas históricas y sustituye las órdenes antiguas de detenerse antes de Android.

## Fase 0 · Base local implementada

Objetivo verificable: abrir el panel, consultar una fuente sintética, valorar y registrar una oportunidad, repetir la consulta sin duplicar la alerta y revisar su historial. El procedimiento y los importes de control están en README.md.

| Responsabilidad | Código | Decisión |
|---|---|---|
| Contratos y valoración | `empire/domain.py` | Validación estricta, EUR en céntimos, separación de precio solicitado, venta y estimación. Protocolos Source y Analyst |
| Entradas y salidas | `empire/adapters.py` | Instantánea local completa, Notifier y Telegram con transporte inyectable |
| Persistencia | `empire/storage.py` | SQLite, migración inicial con user_version 1, observaciones y oportunidad única por ID y precio |
| Ciclo | `empire/monitor.py` | Una consulta simultánea, tres intentos ante fallos transitorios, espera 0,25 y 0,5 s, plazo de 10 s por intento |
| Seguridad y experiencia | `security.py`, `empire/web.py`, `empire/static/` | Portador en memoria, servidor local, SSE con revisiones y reconexión, interfaz en español |

## Condiciones para ampliar

1. Acordar una fuente autorizada, procedencia de ventas y límites de uso. Separar ausencia, páginas incompletas y fallo antes de aceptar datos reales.
2. Versionar el esquema para identificar fuentes y productos comparables. Medir volumen, calidad y sesgos por categoría. Incorporar retención, restauración y paginación.
3. Evaluar las heurísticas con ventas trazables antes de ampliar inventario, demanda, aprendizaje o integraciones de IA. Mantener revisión humana.
4. Tratar acceso remoto y cliente Android como revisiones de seguridad independientes. Ningún despliegue automático.

## Fase 1 · Inteligencia comercial local

Implementada sobre la base de fase 0. La lectura de datos está separada de las transacciones manuales del inventario y los resultados estimados nunca acreditan dinero.

| Área | Responsabilidad |
|---|---|
| empire/finance.py | Asientos idempotentes, revisión de caja, coste real por unidad, beneficio cerrado y límites adaptativos |
| empire/market.py | Normalización, detección de señuelos y riesgos, evidencia temporal, tendencias, confianza y puntuación |
| empire/catalog.py | Catálogo dinámico por origen, resolución de identidad, ventas sin duplicados, competencia, oferta y potencial por categoría |
| empire/sources.py | Exportaciones Wallapop JSON y eBay CSV normalizadas, identificadores por plataforma, lectura completa o fallo |
| empire/storage.py | Esquema SQLite v2, historial con retención, paginación, intención de arranque y cola transaccional |
| empire/monitor.py y empire/adapters.py | Recuperación, revalidación de alertas, entrega opcional a Telegram, reintentos limitados |
| empire/maintenance.py | Copia, restauración conservadora e importadores de ventas y precios |
| empire/web.py y empire/static/ | API privada de movimientos, históricos y panel de análisis y gestión de capital |

La siguiente decisión comercial depende de obtener fuentes autorizadas con ventas y duraciones trazables. La validación actual cubre cálculos y flujos con entradas controladas. La capacidad predictiva sigue sin calibrar.

## Fase 2 · Monitorización inteligente multiplataforma

La aplicación sigue siendo local. El flujo de operación y sus límites se describen en [MONITORING.md](MONITORING.md). El flujo original de instantáneas permanece disponible para adaptadores simples.

| Área | Responsabilidad actual |
|---|---|
| empire/fleet.py y empire/monitor.py | Ciclos sin solapamiento, archivos concurrentes, turnos Browse, aislamiento de errores, cuotas persistentes y métricas por conector |
| empire/ebay.py | OAuth de aplicación, búsqueda de precio fijo en EBAY_ES, validación de identidad y enlaces, separación de entornos, espera del proveedor |
| empire/discovery.py | Selección de mercados por evidencia, reparto de capacidad, identificación de publicaciones repetidas, velocidad de favoritos y detalle de alertas |
| empire/intelligence.py | Reglas locales, interfaz Provider, OpenAI opcional, evidencia textual, foto bajo autorización, reserva antes de llamar y caché |
| empire/catalog.py y empire/market.py | Comparables estrictos, límites por categoría, riesgos y confianza independiente de la popularidad |
| empire/storage.py | Esquema v3, observaciones y cobertura por consulta, archivo de fichas de Browse, revalidación de alertas y salud de conectores |
| empire/static/tracking.js | Planificación, proveedores, controles presupuestarios, candidatos, métricas y fotografías bajo demanda |

El objetivo siguiente es validar cobertura y precisión con fuentes autorizadas y medir comportamiento prolongado. La prueba local de carga y las integraciones con respuestas simuladas permiten reproducir decisiones sin acceder a cuentas externas.

## Fase 3 · Inteligencia predictiva y demanda

El [contrato estadístico y la guía de auditoría](PREDICTION.md) detallan fórmulas, ventanas, incertidumbre, sesgos conocidos, simulación y pruebas de referencia. Se mantiene la base v3 y se incorpora una extensión analítica versionada de forma independiente.

| Área | Función |
|---|---|
| empire/cohorts.py | Extensión analítica v1, observaciones trazables, importación transaccional, cortes por fecha de conocimiento |
| empire/survival.py | Kaplan–Meier, censura derecha, intervalos log-log de Greenwood y abstención por horizonte |
| empire/demand.py | Estadística por identidad y procedencia, estacionalidad, concentración, escenarios de reventa y clasificación de mercados |
| empire/portfolio.py | Comparación de carteras a 30 días con límites de caja y categoría, incertidumbre y recuperación por plazo |
| empire/backtest.py | Evaluación cronológica independiente y de solo lectura, Brier ordinario y ponderado, error absoluto, calibración y referencias |
| empire/pagination.py, fleet.py, discovery.py, ebay.py | Páginas por búsqueda con cuotas, progreso persistente, prioridad adaptativa y cobertura aproximada |
| empire/static/analytics.js | Análisis de ficha, revisión de indicios, oferta y ventas, estrategias, clasificaciones y asignación |

La fase termina con revisión externa de la PR #1. Quedan abiertas la validación con datos reales autorizados y la auditoría independiente posterior prevista por el responsable del proyecto.

## Fase 4 · Optimización comercial, rentabilidad y aprendizaje autónomo

Implementada sobre la rama `work` (commit base `474fe85`). Se conserva el esquema SQLite v3 + `analytics_schema` v1 y se añade la extensión independiente `learning_schema` v1. El paquete completo de auditoría está en [AUDIT_HANDOFF_PHASE_4.md](AUDIT_HANDOFF_PHASE_4.md).

| Área | Función |
|---|---|
| empire/learning.py | Extensión `learning_schema` v1, decisiones/resultados con predicciones originales inmutables y aislamiento estricto de ámbitos |
| empire/models.py | Calibración jerárquica ligera (Empirical Bayes), deriva, degradación, sesgo de selección, evaluación cronológica, versionado, sombra y rollback |
| empire/capital.py | Escenarios multi-capital (100 €–5.000 €+) de solo lectura, solver exacto branch-and-bound vs aproximado, estrés, HHI y correlación |
| empire/inventory.py | Seguimiento inteligente de inventario, depreciación, punto de equilibrio y recomendaciones explicables sin edición externa automática |
| empire/discovery.py | Descubrimiento abierto de mercados (no limitado a tecnología), clasificación multi-criterio y equilibrio exploración/explotación |
| empire/decisions.py | Motor de decisiones explicables (`verificable`, `especulativa`, `revision_manual`) e impacto en inventario |
| empire/simulator.py | Simulador cronológico independiente sin fuga futura, hipótesis configurables de compra y venta y aislamiento total del libro |
| empire/web.py y empire/static/performance.js | API privada de rendimiento, inventario, modelos, escenarios y simulación; módulo de panel seguro |

La consolidación añade commercial_schema e integration_schema v1. El diario de finance y las predicciones de commercial alimentan calibration. learning y models se limitan a declaraciones del laboratorio. El motor de portfolio comparte restricciones entre búsqueda exacta y aproximada. simulation mantiene la cartera virtual común. Ver PHASE_4_INTEGRATION_REPORT.md e INTERNAL_AUDIT_PHASE_4.md. Auditoría independiente pendiente.

## Fase 5 · Operación continua

El monitor conserva la programación de Fleet y la intención de arranque. alerts genera señales y mantiene alert_schema v1. dispatch limita, revalida y reserva trabajo en SQLite. El trabajador de Monitor gestiona la entrega y el control periódico de salud independientemente de los ciclos de búsqueda. Telegram es opcional. SSE y un cursor autenticado permiten preparar consumidores móviles de solo lectura. Ver MONITORING.md y PHASE_5_REPORT.md. La auditoría externa sigue pendiente.

## Fase 6 · Panel profesional y experiencia de usuario

El propietario autorizó la fase 6 sobre f42860e. Código validado en 52efab2. Las 13 secciones comparten navegación, componentes, preferencias de tema y contrato de datos. El resumen comercial, la búsqueda por criterios y el comparador se apoyan en los modelos existentes. El libro conserva el control de saldos. panel_schema v1 añade lecturas y etapas de inventario. El simulador comparte la presentación y conserva su libro virtual independiente.

Consultar [informe de fase 6](PHASE_6_REPORT.md), [diseño](DESIGN_SYSTEM.md), [contratos móviles](ANDROID_HANDOFF.md) y [mediciones](docs/phase6/validation.txt). La auditoría externa sigue pendiente. Al cerrar la fase 6 se detuvo el desarrollo antes de iniciar Android. El estado vigente figura en la fase 7.

## Estado de transferencia y reglas de aceptación de las fases 0–8

La instrucción de cierre anterior corresponde a la entrega web. **El propietario autorizó Android, pausó 7A para una transferencia y después autorizó terminar solo 7A.** [START_HERE.md](START_HERE.md) identifica la rama y el orden de lectura. Las tablas previas se mantienen como registro de cada entrega. El contrato consolidado de fase 4 prevalece sobre la descripción de cualquiera de sus padres. Las fases cerradas se conservan, no se vuelven a ejecutar por cambiar de cuenta.

### Requisitos transversales

- Herramienta operativa en español, EUR, equipos modestos, arquitectura modular, prioridad a seguridad, fiabilidad, rendimiento, mantenimiento, procedencia y accesibilidad. Trabajar en archivos reales y publicar puntos de recuperación en work. Mantener memoria, pruebas y documentación. Ante un bloqueo documentar su alcance y avanzar donde se pueda dentro del mandato vigente. No inventar resultados ni ocultar limitaciones.
- Respetar [decisiones](PROJECT_DECISIONS.md), [seguridad](SECURITY.md), límites de fuentes y referencias históricas. Ninguna compra, venta, contacto, despliegue, envío real, gasto, acceso innecesario o publicación comercial. Autorización explícita para servicios externos. La automatización analiza, clasifica y notifica. El propietario decide.
- Preservar pruebas anteriores. Añadir unidades e integración, casos adversos, carga y regresiones. En hitos transversales comprobar contabilidad, migración, persistencia, recuperación, copias, análisis estático, dependencias, Docker/Compose y navegadores cuando correspondan. Para Android añadir pruebas de plataforma. Usar fixtures, salas de prueba y conectores simulados. Marcar datos reales, declarados, sintéticos, de sandbox, observados, verificados, estimados, derivados o insuficientes según proceda. Una métrica sin soporte no vale cero.
- Las cifras de pruebas del diario corresponden a su versión y entorno. Los criterios siguientes mantienen los requisitos funcionales y de verificación, incluidas las ampliaciones del propietario. Los textos originales disponibles completos son la [directiva inicial](CODEX_MASTER_PROMPT.md), [seguridad inicial](PHASE_0_SECURITY.md) y el [encargo Android](PHASE_7_MASTER_PROMPT.md). Para 1–6 esta sección recoge requisitos por tema junto a las tablas, historial e informes, sin atribuirles carácter de transcripción literal.

### 0 · Seguridad, base operativa y rendimiento local

Cumplir los bloques A–D de la directiva inicial. Inspección técnica de WallaMonitor con comprobación de licencia y atribución, sin ejecutar instaladores ni copiar secretos. Adaptadores intercambiables, anuncios no fiables, salida segura sin comandos interpolados, autenticación en API y SSE, controles de origen, CSP, URLs, secretos, mínimo privilegio y contenedor aislado. Configuración persistente, monitor arrancable y detenible, panel local, catálogo, valoración y alertas.

**Aceptación** · Flujo real de fixture a historial sin duplicar alerta, casos de entrada hostil, fallos y reanudación, pruebas integradas y procedimiento reproducible. Base entregada en `02088c6`. La prueba local no acredita seguridad de exposición pública.

### 1 · Inteligencia comercial y ampliación obligatoria

- Capital inicial de referencia y saldo disponible independientes y editables desde panel, ajustes fuera del beneficio. Disponibilidad, inversión, recuperación, compras, ventas y gastos automáticos en el libro al registrar manualmente cada hecho una sola vez. Filtros en SQLite con mínimo, máximo, tope por operación, reserva, beneficio mínimo EUR, ROI mínimo y adaptación automática. Coste total con envío, protección, reparación, comisiones y otros. Al cambiar saldo o configuración recalcular en caliente y suspender solo avisos de compra inviables.
- Catálogo abierto de marcas, modelos y variantes, normalización, históricos de precios y ventas verificadas, oferta, competencia, demanda, tiempo de venta, margen por operación y día, rebajas, popularidad, favoritos, averías, falsificaciones, riesgo y confianza. Descubrimiento más allá de ordenadores. Conectores y cargas de históricos autorizados independientes.
- Analizar precio, valor habitual, título, descripción y categoría, importes simbólicos como 0,01 €, 1 € y 123 €, consultas por privado, ofertas, importes simbólicos o por pieza. Diferenciar precio confirmado, sospechoso, no confirmado y señuelo. No descartar solo por precio bajo. No alimentar evidencia fiable ni alertas de alta confianza con precios sin confirmar o demanda y rotación insuficientes.
- Monitor recuperable, cola persistente con reintentos, notificaciones seguras, enlaces directos, paginación, retención, backup y restauración. Panel ligero adaptativo con rango efectivo, saldo, históricos, tendencias, oportunidades, inventario y resultado.

**Aceptación** · Probar ediciones independientes, ajustes, compra, gastos, venta, filtros dinámicos y engaños sin depender de terceros. Entrega `415f1c4`. Importación y límites en [IMPORTS.md](IMPORTS.md). Validación real pendiente según fuente.

### 2 · Monitorización inteligente multiplataforma

- Operación continua, búsquedas por producto y categoría en paralelo entre fuentes, novedades primero, frecuencia y límites por proveedor, control de fallos, rendimiento por conector, rebajas, disponibilidad, duplicados entre búsquedas y plataformas, histórico y velocidad de favoritos, adaptación al saldo. Conservar importadores y conector oficial eBay Browse con sandbox y producción separados. Fallo, resultado parcial o desaparición nunca prueban venta.
- Candidatos automáticos por demanda, ventas, competencia, margen, rotación, riesgo, estabilidad de precios y capital. Mercados consolidados y experimentales con recursos configurables. Comparables por estado, versión, accesorios, garantías y defectos. Mínimo inicial editable 10 € y límites por categoría. Popularidad aislada insuficiente.
- IA intercambiable para texto y fotografías opcionales. Identificar modelos, variantes, estado, accesorios, averías, falsificaciones y precio engañoso. Reglas y caché antes del proveedor, presupuesto, consentimiento y consumo en panel. No inventar precios, ventas ni características.
- Avisos priorizados sin repeticiones con producto, imagen y enlace disponibles, plataforma, precio, coste total, reventa conservadora, neto y ROI estimados, tiempo si hay soporte, antigüedad, riesgo, confianza y justificación.

**Aceptación** · Comprobar proveedores con respuestas controladas, recuperación, rendimiento, integración y distinción entre operativo, simulado y pendiente de configuración. Entrega `7fd77fb`. Validación con cuentas externas pendiente. Ver [MONITORING.md](MONITORING.md).

### 3 · Demanda y predicción con incertidumbre

- Ventas de 7/14/30/60/90 días, oferta activa, rotación y relación oferta-demanda. Evolución de precios, estacionalidad, saturación, favoritos por edad, concentración de vendedores y tendencias. Indicar cobertura local incompleta.
- Datos censurados incluidos. Probabilidades en 24 h y 3/7/14/30 días, mediana e intervalos. Abstenerse si faltan datos. Escenarios rápido, equilibrado y margen con precio, beneficio neto, tiempo, ROI, riesgo y confianza tras comisiones, protección, envío, reparaciones, depreciación y competencia. Los precios pedidos no acreditan venta.
- Selección conjunta frente a una compra cara o varias pequeñas. Saldo, reserva, topes, beneficio esperado, liquidez, riesgo, diversificación, rendimiento diario, coste de oportunidad e incertidumbre. Planificador adaptativo por demanda, hallazgos, rentabilidad, antigüedad y cobertura. Paginación bajo cuotas para detectar truncamiento a 50. Preservar exploración.
- Anomalías explicables revisables de precios extremos, engaños, cambios bruscos, lotes unitarios, variantes, duplicados, averías, copias y ambigüedad. Panel con rankings, tendencias, oferta, demanda, escenarios, recuperación y calidad de evidencia.

**Aceptación** · Entrenamiento y evaluación cronológicos separados, pruebas de fuga futura, calibración, errores y comparación con referencias simples. Publicar supuestos y límites de datos sintéticos. Entrega `474fe85` y [PREDICTION.md](PREDICTION.md). Pendientes sesgos de censura y generalización comercial.

### 4 · Aprendizaje, optimización, preservación y consolidación

- Capturar detección, descarte con motivo, aceptación, compra y resultados finales. Predicciones inmutables de importes, costes, tiempo, estrategia y beneficio frente a resultados efectivos, pérdidas, reparaciones, incidencias, devoluciones y stock abierto. Separar hechos personales, importados, simulados y sandbox. Descarte y aceptación no son cierres.
- Calibración ligera jerárquica por producto, marca, variante, categoría, plataforma, estado, precio y estrategia. Regularización, deriva, degradación, sesgo de selección, versiones, historial, sombra, justificación, activación experimental manual y restauración. Comparar cronológicamente con activo y referencia. No promover sin evidencia. Sin GPU obligatoria.
- Carteras exactas y aproximadas contrastadas con casos manejables. Escenarios 100/250/500/1.000/2.000/5.000 € y superiores, efectivo frente a reinversión, reserva, exposición por producto y categoría, inventario, capital retenido, riesgo acumulado, rentabilidad por euro y día, mantenimiento, depreciación, correlación respaldada y estrés de pérdidas. No prometer crecimiento.
- Seguimiento de edad, coste, objetivos, equilibrio, potencial, realizado y evolución. Explicar mantenimiento, reducción con margen y evidencia, cambio de estrategia, revisión o liquidación sin edición externa. Mercado abierto con exploración y explotación equilibradas, demanda, rotación, margen, competencia, estabilidad, riesgo, frecuencia, coste, antecedentes personales y calidad de datos.
- Explicaciones verificables, especulativas o de revisión manual, alternativas e impacto en inventario. Simulación aislada y cronológica con capital, costes, compras y ventas hipotéticas, probabilidad de ejecución, pérdidas, cambios de mercado, estrategias e inventario, sin información futura ni venta garantizada. Panel de capital, beneficio real y potencial, ROI, categorías, plataformas, tiempo, modelos, errores, comparativas, mercados y recomendaciones.
- Conservar los dos originales y base, evaluar por módulo sin favorecer autor ni volumen de código, revisar integración provisional y migrar esquemas sin duplicar sistemas. Cubrir contabilidad, carreras, consistencia de identidad, pérdidas, duplicados, paginación, cuotas, gasto IA, incertidumbre, sesgos, optimalidad, reinicios y carga. Preservar pruebas útiles. Comparar con condiciones equivalentes y señalar bloqueos.

**Aceptación** · Padres `846f846` y `5e53823` integrados en `ebd8bf4`, migraciones y revisión interna documentadas. [Integración](PHASE_4_INTEGRATION_REPORT.md), [revisión interna](INTERNAL_AUDIT_PHASE_4.md) y [expediente](AUDIT_HANDOFF_PHASE_4.md). La auditoría externa fue aplazada por decisión del propietario. Sigue pendiente y no se presume aprobada.

### 5 · Operación continua y avisos

- Monitor 24/7 recuperable, latencia según proveedor, prioridad por urgencia, rentabilidad, confianza y demanda. Avisos de novedades, cambios de precio, favoritos, depreciación, inmovilización y cambios relevantes del mercado. Prevención de duplicados y saturación, silencio, criticidad, frecuencia y personalización.
- Telegram robusto, persistencia, historial, aceptación o confirmación cuando sea posible, reintentos, recuperación tras cortes, supervisión de procesos, conectores inactivos, cuotas y presupuesto de IA. Optimización de CPU, RAM y disco, preparación para Android. Cada aviso usa solo los campos respaldados de fase 2 y añade demanda, probabilidad, capital y motivo cuando existan.

**Aceptación** · Probar entrega simulada, reinicios, caídas, salud, límites y separación de permisos. Entrega `f42860e`, [informe](PHASE_5_REPORT.md). No garantizar recepción instantánea o lectura. Falta validación externa prolongada.

### 6 · Experiencia profesional y contratos móviles

- Identidad original, oscuro principal, claro y sistema persistentes, semántica accesible, tipografía, iconos, movimiento reducido, componentes reutilizables para navegación, tablas, formularios, selección, filtros, búsqueda, confirmación, paginación, gráficos, indicadores y estados de carga, error y vacío. Sin botones ficticios, cifras inventadas ni cambios de algoritmo por estética.
- Inicio con capital, exposición, inventario, realizados frente a estimaciones, ROI, operaciones, oportunidades, urgencias, alertas, monitor y resumen accionable. Series interactivas de saldo, beneficio, flujo, inventario, distribución, duración y rendimiento según cobertura. Hoy, 7/30/90/365 días, histórico y fechas propias.
- Oportunidades en tarjetas, tabla y lista con foto o alternativa, origen, estado, precios, costes, margen, ROI, demanda, predicción, riesgo, antigüedad, disponibilidad y enlace. Filtrar por identidad, plataforma, ubicación, precios, margen, ROI, demanda, probabilidad, tiempo, riesgo, confianza, edad, disponibilidad, saldo, favoritos, sospecha y verificación. Ordenar por métricas comerciales, liquidez, novedad, rebaja e inversión con desconocidos explícitos. Preservar filtros, detalle, galería, histórico, comparables, evidencia, desglose, escenarios, alternativas, compra manual, favorito, descarte y comparación razonada sin ganador injustificado.
- Mercados e inteligencia con navegación categoría/producto, emergentes, infravaloración, saturación, rotación, diversificación, tendencias, precios, ventas, muestras, horizonte, seguimiento, cobertura e incertidumbre. Capital independiente, optimizador con escenarios hasta 10.000 € y personalizados, método y límites visibles. Confirmación previa, historial filtrable y exportación segura. Inventario con etapas compatibles, costes, fotos, equilibrio, depreciación, alertas y recomendaciones.
- Favoritos persistentes, cambios y riesgo. Notificaciones con acceso a ficha, filtros, grupos, búsqueda, marcado individual/masivo, leídos, severidad, preferencias, reintentos, errores y SSE reconectable. Rendimiento con resultados y predicciones originales, deriva, error, versiones, referencias y confirmación de activación/restauración. Simulador aislado y rotulado, variables admitidas, estrategias, semilla, operaciones, riesgos e inventario virtual. Sistema con salud, latencias, límites, cuotas, IA, cola, copias y control del monitor. Configuración central persistente con privacidad y secretos protegidos.
- Android móvil primero y escritorio, controles táctiles y teclado, WCAG 2.2 AA cuando sea viable, lectores, contraste y foco. Probar 320/360/390/412/768/1024/1280/1920 px, modos y errores en Chromium. Seguridad XSS, CSP, CSRF, sesiones, enlaces, fotos y exportaciones. Carga diferida, paginación, cancelación, caché y actualización parcial según necesidad. Medir carga, recursos, peticiones, memoria, navegación y filtros. Mantener backend, integridad, compatibilidad y bajo consumo.

**Aceptación** · 13 secciones conectadas y verificaciones visuales, funcionales y de rendimiento. Entrega `2c85aaf`. Ver [alcance y limitaciones medidos](PHASE_6_REPORT.md), [diseño](DESIGN_SYSTEM.md), [contratos](ANDROID_HANDOFF.md), [capturas sintéticas](docs/phase6/visual.zip). Quedan dispositivos físicos, revisión humana de accesibilidad y comprobaciones externas. No confundir las capturas web con la app nativa.

## Fase 7 · Infraestructura 7A cerrada y 7B en validación y 7C pendiente

[PHASE_7_MASTER_PROMPT.md](PHASE_7_MASTER_PROMPT.md) se incorpora íntegramente a este plan. Los 28 apartados y la instrucción final son el alcance original. [PHASE_7_PROGRESS.md](PHASE_7_PROGRESS.md) define el estado real y el próximo paso. [RECOVERY.md](RECOVERY.md) permite reconstruir el entorno desde GitHub.

| Bloque | Estado y requisito para aceptarlo |
|---|---|
| 7A · puntos 1–8 | Cerrada sobre `9aee167`. Sesión, privacidad, lectura, compatibilidad, sincronización, recuperación y validación de acuses. Emulador API 30, pruebas JVM y FastAPI temporal. [Resultados y pendientes físicos](ANDROID_TESTING.md). |
| 7B · puntos 9–19 | En validación. Alcance solicitado, experiencia Compose en español, uso a una mano y tablets, las 13 vistas, cifras y gráficos trazables, filtros, comparación, cálculo hipotético, fotos, privacidad, flujos contables e inventario. Validar navegación, errores, restauración y accesibilidad. |
| 7C · puntos 20–28 | Pendiente. Datos sintéticos recuperados, falta interfaz demo aislada. Entregar avisos, permisos, canales, silencios, recuperación, FCM opcional, consumo medido, pruebas, expediente visual real cuando sea viable y APK debug con hash, instalación y actualización o flujo manual de CI ante bloqueo. Documentar release sin firma definitiva. |

Conservar las 176 pruebas anteriores, verificar las nuevas y entregar los documentos especificados. No confundir integración de herramientas con funcionamiento en un teléfono. Publicar solo en work. No abrir la fase siguiente automáticamente.

## Fase 8 · Reservada, sin iniciar

Las instrucciones disponibles exigen **detenerse antes de la fase 8** y registrar trabajo pendiente al concluir Android. No se dispone de un pliego original de fase 8, funcionalidades definidas ni criterios de aceptación autorizados para ella. No se han inferido a partir de otras fases. Para planificarla se necesita un encargo explícito del propietario. Los pendientes de auditoría o validación no constituyen una autorización.

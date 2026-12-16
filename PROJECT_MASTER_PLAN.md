# Plan maestro de Resale Empire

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

Consultar [informe de fase 6](PHASE_6_REPORT.md), [diseño](DESIGN_SYSTEM.md), [contratos móviles](ANDROID_HANDOFF.md) y [mediciones](docs/phase6/validation.txt). La auditoría externa sigue pendiente. La aplicación Android no se ha iniciado. Detener el desarrollo antes de fase 7.

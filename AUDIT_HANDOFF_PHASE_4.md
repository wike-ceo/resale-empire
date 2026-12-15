# AUDIT HANDOFF — RESALE EMPIRE V1.0 (FIN DE FASE 4)

> **Estado:** Congelado temporalmente al cierre de la Fase 4 para auditoría independiente integral mediante **Gemini Neon**.
> **Rama:** `work` (PR #1 abierta; `main` intacta en `76a20fa`).
> **Advertencia:** Este documento describe la arquitectura real, decisiones discutibles, limitaciones y procedimientos reproducibles de verificación. No afirma haber superado ninguna auditoría independiente ni acredita rentabilidad comercial real.

---

## 1. Arquitectura completa

RESALE EMPIRE V1.0 es una aplicación local de un solo proceso (Python 3.12 + FastAPI + SQLite + frontend vanilla JS sin dependencias externas en navegador) organizada en capas:

1. **Dominio y seguridad (`security.py`, `empire/domain.py`)**: Contratos Pydantic estrictos (`extra="forbid"`), importes en céntimos enteros (`Money`), validación de URLs permitidas, sanitización de texto y autenticación fail-closed mediante token portador en memoria.
2. **Ingesta y monitorización (`empire/adapters.py`, `empire/sources.py`, `empire/ebay.py`, `empire/pagination.py`, `empire/fleet.py`, `empire/monitor.py`)**: Instantáneas locales, exportaciones autorizadas por archivo (Wallapop JSON / eBay CSV), cliente eBay Browse OAuth con paginación persistente y cuotas, cola de notificaciones Telegram inyectable.
3. **Valoración, catálogo y demanda (`empire/market.py`, `empire/catalog.py`, `empire/cohorts.py`, `empire/survival.py`, `empire/demand.py`, `empire/backtest.py`, `empire/intelligence.py`)**: Normalización, detección de señuelos, Kaplan–Meier con censura derecha e intervalos log-log de Greenwood, evaluación cronológica de solo lectura (`as_of`), extracción por reglas e interfaz opcional de IA con reserva contable.
4. **Contabilidad y optimización de capital (`empire/finance.py`, `empire/portfolio.py`, `empire/capital.py`)**: Libro transaccional idempotente con control de revisión y saldos `initial` y `available` independientes; optimizador de carteras 0/1 (haz acotado y exacto por branch-and-bound), escenarios multi-capital de solo lectura y pruebas de estrés.
5. **Aprendizaje, modelos adaptativos, inventario, decisiones y simulación (`empire/learning.py`, `empire/models.py`, `empire/inventory.py`, `empire/decisions.py`, `empire/simulator.py`, `empire/discovery.py`)**: Registro persistente con predicciones originales inmutables, calibración jerárquica ligera (Empirical Bayes), detección de deriva/degradación/sesgo de selección, versionado con rollback y modo sombra, gestión inteligente de inventario, explicabilidad de recomendaciones, descubrimiento abierto de mercados y simulador cronológico aislado.
6. **Persistencia y mantenimiento (`empire/storage.py`, `empire/maintenance.py`)**: SQLite v3 + extensión `analytics_schema` v1 + extensión `learning_schema` v1; copia en caliente y restauración a ruta nueva.
7. **Interfaz web y API (`empire/web.py`, `empire/static/index.html`, `app.js`, `tracking.js`, `analytics.js`, `performance.js`, `style.css`)**: Servidor local con CSP estricta (`default-src 'none'; script-src 'self'`), SSE autenticado y panel adaptable.

---

## 2. Inventario de módulos

| Módulo | Responsabilidad principal |
|---|---|
| `security.py` | Validación de token portador, sanitización, URLs permitidas, redacción de secretos |
| `empire/domain.py` | Modelos Pydantic, `Money` entero en céntimos, `Listing`, `Evidence`, `Settings`, `State` |
| `empire/storage.py` | Esquema SQLite v3 + extensiones v1 (`analytics_schema`, `learning_schema`), consultas y agregaciones |
| `empire/finance.py` | Libro contable transaccional idempotente (`account`, `journal`, `inventory`) |
| `empire/market.py` | Valoración, costes, detección de señuelos, riesgos, confianza y puntuación |
| `empire/catalog.py` | Resolución de identidad, comparables estrictos, oferta y competencia |
| `empire/discovery.py` | Descubrimiento abierto de mercados, clasificación multi-criterio y equilibrio exploración/explotación |
| `empire/cohorts.py` | Extensión `analytics_schema` v1, seguimiento trazable y cortes temporales |
| `empire/survival.py` | Kaplan–Meier, censura derecha, intervalos de Greenwood y abstención por horizonte |
| `empire/demand.py` | Demanda en 5 ventanas, estacionalidad, HHI y escenarios de reventa |
| `empire/portfolio.py` | Optimizador aproximado 0/1 (beam search) a 30 días |
| `empire/capital.py` | Escenarios multi-capital (100 €–5.000 €+), solver exacto branch-and-bound, estrés, HHI y correlación |
| `empire/backtest.py` | Evaluación cronológica de solo lectura (Brier ordinario/ponderado, MAE, calibración) |
| `empire/learning.py` | Extensión `learning_schema` v1, predicciones inmutables, aislamiento por `data_scope` |
| `empire/models.py` | Calibración jerárquica Empirical Bayes, evaluación cronológica, deriva, degradación, versionado y rollback |
| `empire/inventory.py` | Seguimiento de inventario, depreciación, punto de equilibrio y recomendaciones explicables |
| `empire/decisions.py` | Explicabilidad de recomendaciones y clasificación (`verificable`, `especulativa`, `revision_manual`) |
| `empire/simulator.py` | Simulador cronológico independiente con tasas realistas de ejecución/venta y aislamiento contable |
| `empire/web.py` | API privada autenticada, middleware de seguridad, SSE y archivos estáticos |
| `empire/maintenance.py` | Copia de seguridad SQLite (`copy_database`), importación de ventas/precios históricos |

---

## 3. Flujos de datos y esquema de almacenamiento

- **Esquema base SQLite (`PRAGMA user_version = 3`)**: `config`, `listings`, `observations`, `opportunities`, `account`, `journal`, `inventory`, `sales`, `outbox`, `connectors`, `browse_calls`, `watch_state`, `coverage`, `ai_calls`, `ai_cache`.
- **Extensión analítica (`analytics_schema = 1`)**: Tablas de seguimiento de cohortes, disponibilidad temporal (`available_at`), oferta diaria y cursores de paginación.
- **Extensión de aprendizaje (`learning_schema = 1`)**:
  - `decisions`: Predicciones originales inmutables + `action` (`detected`, `discarded`, `bought`) + `data_scope` (`personal`, `external`, `simulation`, `sandbox`).
  - `outcomes`: Resultados reales (compra, costes, reparaciones, reventa, días, devoluciones, incidencias, no vendido).
  - `model_versions` y `model_audit`: Versiones de modelos adaptativos, parámetros JSON, métricas, explicaciones y auditoría de promociones/rollbacks/activaciones manuales.
  - `inventory_meta`: Metadatos comerciales de inventario vinculados a `inventory.item` sin alterar el libro contable.
  - `market_exploration`: Rendimiento personal y cobertura por categoría.

---

## 4. Invariantes contables

1. Todos los importes monetarios se almacenan como enteros en céntimos de euro (`Money`). No existen escrituras en coma flotante al libro.
2. `account.initial` y `account.available` son independientes y editables explícitamente.
3. `account.available >= 0` reforzado tanto en SQL (`CHECK(available>=0)`) como en lógica transaccional (`BEGIN IMMEDIATE`).
4. Idempotencia estricta por `journal.request_id` único y control optimista por `account.revision`.
5. Las ventas de mercado observadas, simulaciones, escenarios multi-capital y recomendaciones de inventario **nunca** escriben en `account`, `journal` ni `inventory`.
6. Una oportunidad `discarded` nunca se contabiliza como operación fallida; una oportunidad `bought` en estado `open` nunca se contabiliza como venta exitosa.

---

## 5. Fórmulas estadísticas y modelos

- **Supervivencia (Fase 3)**: Kaplan–Meier con censura derecha, varianza de Greenwood en escala log-log, abstención si soporte insuficiente.
- **Calibración jerárquica adaptativa (Fase 4, `empire/models.py`)**:
  - Factor global encogido hacia 1.0 con fuerza a priori $\tau = 5$:
    $$\hat{m}_{\text{global}} = \frac{\sum r_i + \tau \cdot 1.0}{n + \tau}$$
  - Por cada nivel jerárquico (`product`, `brand`, `variant`, `category`, `platform`, `condition`, `price_band`, `strategy`):
    $$\hat{m}_{k,v} = \frac{\sum_{i \in (k,v)} r_i + \tau \cdot \hat{m}_{\text{global}}}{n_{k,v} + \tau}$$
  - Combinación ponderada por $w = \frac{n}{n + \tau}$ para suavizar muestras pequeñas sin redes neuronales ni GPU.
- **Criterios de promoción (`train_and_evaluate`)**:
  - División cronológica estricta (60 % entrenamiento / 40 % validación, mínimo `min_train + min_eval = 8` ventas cerradas en el ámbito).
  - Solo se promueve automáticamente si `candidate.resale_mae < active.resale_mae` (o empate de MAE con mejora en `brier_30`).
  - Soporta modo `shadow`, `rollback_model` y activación manual experimental (`manual_override=1`).
- **Optimizador exacto vs aproximado (`empire/capital.py`)**:
  - `exact_allocate` resuelve el 0/1 por branch-and-bound para $N \le 18$ usando el mismo orden de evaluación que `portfolio.allocate`, permitiendo medir el hueco de utilidad (`utility_gap`).

---

## 6. Superficies de ataque y seguridad

- **Autenticación**: Token portador `RESALE_TOKEN` (32–128 caracteres base64url) validado en tiempo constante; sin cookies ni credenciales ambientales.
- **Protecciones HTTP**: `TrustedHostMiddleware` (`127.0.0.1`, `localhost`), validación de `Origin` y `Sec-Fetch-Site` (bloqueo CSRF 403), límite de cuerpo 64 KiB (413), CSP estricta sin `unsafe-inline`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
- **Frontend**: Uso exclusivo de `document.createElement` y `textContent` (sin `innerHTML` con datos no confiables).
- **Dependencias**: Sin nuevas dependencias en Fase 4; `pip-audit --disable-pip --require-hashes -r requirements.txt -r dev.txt` limpio (0 vulnerabilidades conocidas).

---

## 7. Procedimientos reproducibles de prueba

```bash
.venv/bin/python -m unittest discover -v
.venv/bin/python -m tests.prediction_demo
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m compileall -q empire tests security.py
node --check empire/static/app.js empire/static/analytics.js empire/static/tracking.js empire/static/performance.js
.venv/bin/python -m pip check
.venv/bin/pip-audit --disable-pip --require-hashes -r requirements.txt -r dev.txt
RESALE_TOKEN=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa docker compose config -q
```

---

## 8. Limitaciones conocidas, decisiones discutibles y riesgos

1. **Validación con datos reales pendiente**: Ninguna métrica de calibración, deriva o rentabilidad ha sido validada todavía con operaciones reales de mercado ni con credenciales reales de eBay/OpenAI/Telegram.
2. **Sesgo de selección en aprendizaje**: Los modelos adaptativos entrenan sobre operaciones cerradas (`bought` -> `closed`), que están condicionadas a las oportunidades que el usuario decidió comprar. Aunque se detecta y reporta el sesgo de selección (`selection_bias`), no se aplica reponderación por propensión (IPW) por falta de contrafactuales observados.
3. **Penalización de correlación en `empire/capital.py`**: Requiere correlaciones empíricas externas entre categorías; en ausencia de matriz empírica, la penalización es 0 y solo actúa la penalización del 10 % por concentración intra-categoría heredada de `portfolio.allocate`.
4. **Orden en optimizador 0/1 con penalización secuencial**: Dado que la penalización 0.90 por categoría repetida depende de cuál ítem entra primero, tanto el solver aproximado como el exacto fijan el orden `(-utility/cost, id)`. Un auditor puede cuestionar si la penalización debería ser simétrica sobre el conjunto.
5. **Rendimiento de escritura individual en SQLite**: 300 pares decisión+resultado con `commit()` individual tardan ~7–8 s por `fsync` en disco virtualizado. Para importaciones masivas futuras convendría agrupar transacciones en lotes.
6. **Aplicación local de un solo proceso**: No está diseñada para múltiples operadores concurrentes ni exposición directa a Internet sin revisión independiente de TLS, sesiones y aislamiento de libros.
7. **Estabilidad del simulador**: El simulador usa sorteos deterministas reproducibles (`SHA-256`) sobre `fill_probability` y `sale_probability`, lo cual evita optimismo irreal, pero sus tasas por defecto (0,75 / 0,80) son parámetros configurables y no calibraciones empíricas.

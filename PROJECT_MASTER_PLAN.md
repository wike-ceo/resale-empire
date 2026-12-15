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

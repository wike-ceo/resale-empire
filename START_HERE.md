# RESALE EMPIRE V1.0 · Empieza aquí

**Estado** · Uso exclusivamente personal, sin Google Play. Fases 0–6 y 7A entregadas. El propietario acepta 7B y confirma grabación de la demo. 7C implementada en work. Consultar [evidencias y pendientes](PHASE_7_PROGRESS.md) y la [guía personal](ANDROID_PERSONAL.md). Fase 8 implementada para observación. Empezar por [la guía personal](LEEME_SERVIDOR.md). Ver [progreso](PHASE_8_PROGRESS.md). Auditoría independiente pendiente.

RESALE EMPIRE ayuda al propietario a decidir qué comprar para revender, a qué coste, con qué incertidumbre y por cuánto tiempo comprometer su dinero. Combina monitorización multicategoría, oportunidades, inventario, caja y aprendizaje de resultados personales. El propietario decide y registra manualmente. El producto está orientado al mercado español y opera en euros.

## Ubicación y límites

Repositorio privado [wike-ceo/resale-empire](https://github.com/wike-ceo/resale-empire). Desarrollar exclusivamente en [work](https://github.com/wike-ceo/resale-empire/tree/work). Mantener [PR #1](https://github.com/wike-ceo/resale-empire/pull/1) abierta, sin fusionar. GitHub abre `main` por defecto y esa rama **no contiene el desarrollo**.

| Referencia | Uso |
|---|---|
| `work` | Desarrollo. Consultar [el último control](PHASE_8_PROGRESS.md) y [el diario](DEVELOPMENT_LOG.md) |
| `backup/phase-7a-handoff` | [Corte fijo de transferencia](https://github.com/wike-ceo/resale-empire/tree/backup/phase-7a-handoff). Su SHA identifica la entrega, aunque después avance work |
| `main` → `76a20fa` | Protegida |
| `archive/phase-3` → `474fe85` | Base histórica, conservar |
| `phase-4/astra` → `846f846` y `phase-4/neon` → `5e53823` | Implementaciones originales, conservar ambas |

Sin force push, reescritura, despliegues ni operaciones reales. La autorización se limita a la fase 8. No iniciar fase 9.

## Lectura en orden

1. [Normas de colaboración](AGENTS.md) y [decisiones vigentes](PROJECT_DECISIONS.md). Ante un conflicto, prevalecen las instrucciones actuales del propietario sobre los hitos antiguos.
2. [Estado exacto de Android](PHASE_7_PROGRESS.md) y [recuperación desde cero](RECOVERY.md). Comprobar la rama y diferencias locales antes de editar. Obtener acceso de GitHub con la nueva cuenta o entorno.
3. [Encargo íntegro de fase 7](PHASE_7_MASTER_PROMPT.md), [plan completo](PROJECT_MASTER_PLAN.md), [pendientes](TODO.md) y últimas entradas del [diario](DEVELOPMENT_LOG.md). Las órdenes de detenerse al cierre de fases anteriores se leen como hitos históricos.
4. [Contratos del backend](ANDROID_HANDOFF.md), [seguridad](SECURITY.md), [monitorización](MONITORING.md), [diseño](DESIGN_SYSTEM.md) e [informe web](PHASE_6_REPORT.md). Consultar solo las secciones necesarias. Los informes de integración y auditoría están enlazados en el plan.

## Dónde está cada cosa

- `empire/__main__.py` y `empire/web.py` sirven FastAPI local, panel estático y API protegida. `empire/storage.py` gestiona SQLite. `finance.py` y `commercial.py` dentro de empire mantienen caja, decisiones y predicciones. La aplicación móvil no debe replicar los motores.
- Monitor, conectores, análisis, cartera, aprendizaje, simulación y cola permanecen en el servidor. El cliente web de `empire/static/` es la referencia funcional para las 13 vistas. `tests/` contiene pruebas y fixtures de apoyo. `docs/phase6/` contiene evidencias.
- `android/` es el proyecto Kotlin nativo, con wrapper Gradle. Transporte, dominio, repositorio, cifrado y primeras pruebas existen. `scripts/android_demo.py` y `android/app/src/main/assets/demo.json` son material sintético ya generado. Se ha conectado el asistente de acceso, la verificación de demo y el estado de sincronización. Ver [instalación](ANDROID_SETUP.md), [arquitectura](ANDROID_ARCHITECTURE.md), [seguridad móvil](ANDROID_SECURITY.md) y [pruebas](ANDROID_TESTING.md).

## Al recibir la orden de continuar

Comprobar el estado de Git según [RECOVERY.md](RECOVERY.md). Conservar cambios locales. Consultar el último bloque y sus limitaciones en [PHASE_8_PROGRESS.md](PHASE_8_PROGRESS.md). No reabrir la fusión histórica ni repetir 7A.

### Recuperación

Verifica el último commit de work y la PR #1. Lee PHASE_8_PROGRESS.md. Quedan comprobaciones de dispositivo, red privada y Firebase opcional. Espera una autorización nueva para cualquier fase posterior.

# RESALE EMPIRE V1.0 · Empieza aquí

**Estado de entrega** · Fases 0–6 desarrolladas. Fase 7A parcial, en pausa para transferencia. Sin APK verificado. La auditoría externa sigue pendiente. Esta copia del proyecto permite continuar sin historial de chat.

RESALE EMPIRE ayuda al propietario a decidir qué comprar para revender, a qué coste, con qué incertidumbre y por cuánto tiempo comprometer su dinero. Combina monitorización multicategoría, oportunidades, inventario, caja y aprendizaje de resultados personales. El propietario decide y registra manualmente. El producto está orientado al mercado español y opera en euros.

## Ubicación y límites

Repositorio privado [wike-ceo/resale-empire](https://github.com/wike-ceo/resale-empire). Desarrollar exclusivamente en [work](https://github.com/wike-ceo/resale-empire/tree/work). Mantener [PR #1](https://github.com/wike-ceo/resale-empire/pull/1) abierta, sin fusionar. GitHub abre `main` por defecto y esa rama **no contiene el desarrollo**.

| Referencia | Uso |
|---|---|
| `work` | Desarrollo. Último código de infraestructura 7A en `8a63a72`, seguido de recuperación de los datos demo y memoria |
| `backup/phase-7a-handoff` | [Corte fijo de transferencia](https://github.com/wike-ceo/resale-empire/tree/backup/phase-7a-handoff). Su SHA identifica la entrega, aunque después avance work |
| `main` → `76a20fa` | Protegida |
| `archive/phase-3` → `474fe85` | Base histórica, conservar |
| `phase-4/astra` → `846f846` y `phase-4/neon` → `5e53823` | Implementaciones originales, conservar ambas |

Sin force push ni reescritura de historia. Sin despliegues, puertos públicos, mensajes, movimientos reales, credenciales innecesarias o gastos. No iniciar fase 8. Ninguna declaración de auditoría externa superada. El mandato de transferencia pausa el desarrollo aunque el prompt archivado pida continuar automáticamente. Reanudar solo cuando el propietario lo indique.

## Lectura en orden

1. [Normas de colaboración](AGENTS.md) y [decisiones vigentes](PROJECT_DECISIONS.md). Ante un conflicto, prevalecen las instrucciones actuales del propietario sobre los hitos antiguos.
2. [Estado exacto de Android](PHASE_7_PROGRESS.md) y [recuperación desde cero](RECOVERY.md). Comprobar la rama y diferencias locales antes de editar. Obtener acceso de GitHub con la nueva cuenta o entorno.
3. [Encargo íntegro de fase 7](PHASE_7_MASTER_PROMPT.md), [plan completo](PROJECT_MASTER_PLAN.md), [pendientes](TODO.md) y últimas entradas del [diario](DEVELOPMENT_LOG.md). Las órdenes de detenerse al cierre de fases anteriores se leen como hitos históricos.
4. [Contratos del backend](ANDROID_HANDOFF.md), [seguridad](SECURITY.md), [monitorización](MONITORING.md), [diseño](DESIGN_SYSTEM.md) e [informe web](PHASE_6_REPORT.md). Consultar solo las secciones necesarias. Los informes de integración y auditoría están enlazados en el plan.

## Dónde está cada cosa

- `empire/__main__.py` y `empire/web.py` sirven FastAPI local, panel estático y API protegida. `empire/storage.py` gestiona SQLite. `finance.py` y `commercial.py` dentro de empire mantienen caja, decisiones y predicciones. La aplicación móvil no debe replicar los motores.
- Monitor, conectores, análisis, cartera, aprendizaje, simulación y cola permanecen en el servidor. El cliente web de `empire/static/` es la referencia funcional para las 13 vistas. `tests/` contiene pruebas y fixtures de apoyo. `docs/phase6/` contiene evidencias.
- `android/` es el proyecto Kotlin nativo, con wrapper Gradle. Transporte, dominio, repositorio, cifrado y primeras pruebas existen. `scripts/android_demo.py` y `android/app/src/main/assets/demo.json` son material sintético ya generado. No hay pantallas conectadas todavía.

## Al recibir la orden de continuar

Ejecutar el bloque de verificación de [RECOVERY.md](RECOVERY.md). Si `work` ha avanzado desde el respaldo, leer el delta y utilizar el punto más reciente válido. Conservar todo cambio local. No restaurar la fusión histórica. La siguiente tarea técnica al corte es **conectar el arranque 7A** con `MainActivity` y un ViewModel que restaure el repositorio y distinga sesión administrativa, lectura y demo aislada. Ver el orden y las comprobaciones en [PHASE_7_PROGRESS.md](PHASE_7_PROGRESS.md). No volver a generar los archivos existentes para empezar.

### Texto que puede proporcionar el propietario

> Continúa RESALE EMPIRE desde el último punto de control de la rama work del repositorio privado wike-ceo/resale-empire. Lee primero START_HERE.md y sigue AGENTS.md, PHASE_7_PROGRESS.md y PHASE_7_MASTER_PROMPT.md. Autorizo reanudar la fase 7 pendiente y continuar con 7B y 7C. Conserva el respaldo y las ramas históricas, publica solo en work sin force push, deja abierta la PR #1 y detente antes de la fase 8.

# RESALE EMPIRE V1.0 · Empieza aquí

**Estado** · Fases 0–6 desarrolladas y 7A cerrada. Último código validado de infraestructura Android en `9aee167`. La interfaz comercial 7B refinada está integrada en work. Pendiente validar capturas y vídeo en HyperOS con 1.0.1 (8). Consultar el alcance comprobado y los pendientes en [progreso](PHASE_7_PROGRESS.md). No comenzar 7C. La auditoría independiente sigue pendiente.

RESALE EMPIRE ayuda al propietario a decidir qué comprar para revender, a qué coste, con qué incertidumbre y por cuánto tiempo comprometer su dinero. Combina monitorización multicategoría, oportunidades, inventario, caja y aprendizaje de resultados personales. El propietario decide y registra manualmente. El producto está orientado al mercado español y opera en euros.

## Ubicación y límites

Repositorio privado [wike-ceo/resale-empire](https://github.com/wike-ceo/resale-empire). Desarrollar exclusivamente en [work](https://github.com/wike-ceo/resale-empire/tree/work). Mantener [PR #1](https://github.com/wike-ceo/resale-empire/pull/1) abierta, sin fusionar. GitHub abre `main` por defecto y esa rama **no contiene el desarrollo**.

| Referencia | Uso |
|---|---|
| `work` | Desarrollo. Ver [control 7A](PHASE_7_PROGRESS.md), código validado `9aee167` y cierre documental posterior |
| `backup/phase-7a-handoff` | [Corte fijo de transferencia](https://github.com/wike-ceo/resale-empire/tree/backup/phase-7a-handoff). Su SHA identifica la entrega, aunque después avance work |
| `main` → `76a20fa` | Protegida |
| `archive/phase-3` → `474fe85` | Base histórica, conservar |
| `phase-4/astra` → `846f846` y `phase-4/neon` → `5e53823` | Implementaciones originales, conservar ambas |

Sin force push ni reescritura de historia. Sin despliegues, puertos públicos, mensajes, movimientos reales, credenciales innecesarias o gastos. No iniciar fase 8. Ninguna declaración de auditoría externa superada. La autorización de 7B termina con la entrega de pruebas y no permite comenzar 7C.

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

Comprobar el estado de Git según [RECOVERY.md](RECOVERY.md). Conservar cambios locales. Consultar el último bloque y sus limitaciones en [PHASE_7_PROGRESS.md](PHASE_7_PROGRESS.md). No reabrir la fusión histórica ni repetir 7A.

### Texto que puede proporcionar el propietario

> Continúa RESALE EMPIRE en work del repositorio privado wike-ceo/resale-empire. Autorizo exclusivamente 7B. Lee START_HERE.md, AGENTS.md, PHASE_7_PROGRESS.md y los puntos 9–19 de PHASE_7_MASTER_PROMPT.md. Reutiliza 7A y conserva sus pruebas, las ramas históricas y el respaldo. Publica en work sin force push. Mantén abierta la PR #1 y detente antes de 7C.

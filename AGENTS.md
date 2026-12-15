# Continuación de Resale Empire

Lee CODEX_MASTER_PROMPT.md, PHASE_0_SECURITY.md, SECURITY.md, PROJECT_MASTER_PLAN.md, DEVELOPMENT_LOG.md y TODO.md antes de ampliar el alcance. Revisa el estado de Git y conserva los cambios del usuario. Trabaja sobre la rama de trabajo y evita modificar main directamente.

Ejecuta desde la raíz con Python 3.12. Instala dev.txt con verificación de hashes en un entorno virtual. Usa `python -m unittest discover -v`, `ruff check .`, `ruff format --check .` y las comprobaciones del README. Si cambias la interfaz o autenticación, prueba también `python -m tests.browser`. Registra resultados y pendientes reales en los documentos de continuidad.

Mantén los tests sin conexiones externas mediante fixtures, SQLite temporal y transportes simulados. No registres secretos, no ejecutes instaladores de referencia, no despliegues ni conectes fuentes reales sin autorización. Conserva el contrato de instantáneas completas y la distinción entre ausencia y venta. Los cambios de esquema requieren migración versionada y prueba de reapertura. Actualiza dependencias en los archivos .in, regenera los bloqueos con hashes según sus cabeceras y repite las auditorías.

Fase 1 continúa en work y la PR #1 permanece abierta para revisión. Lee IMPORTS.md para los contratos de archivo. El esquema actual es v2. Conserva los dos saldos independientes, importes enteros, control de revisión e idempotencia de movimientos. No mezcles el origen sintético con la evidencia observada. Usa SQLite temporal para pruebas, desactiva los conectores del entorno y simula Telegram. Restaurar siempre a una ruta nueva. Revisa las 40 pruebas y los dos anchos del navegador antes de entregar cambios de interfaz.

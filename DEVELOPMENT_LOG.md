# Registro de desarrollo

## V1.0 · Fase 0 · rama work sobre 76a20fa

Se recuperó la sesión tras una desconexión del ejecutor. Se leyeron CODEX_MASTER_PROMPT.md, PHASE_0_SECURITY.md, el módulo de seguridad y sus pruebas. Se implementaron los bloques locales descritos en PROJECT_MASTER_PLAN.md.

### Evidencia de referencia

El ZIP por commit de codeload.github.com produjo SHA-256 `fbb00854472a5766e47e503f82a033fec0546e0e112b6eed437a40cedde024dc`, distinto del ZIP histórico. Se comparó cada contenido descomprimido con el identificador de blob del árbol Git de `6eadbeb8c29a4721e36ce4d00110bca50d1ea267` obtenido mediante clonación bare. Coincidieron 38 de 38 archivos. No se atribuye la diferencia de los ZIP a una causa sin comprobar. Hallazgos y decisión de reutilización en SECURITY.md.

### Comprobaciones ejecutadas

- Python 3.12.14, FastAPI 0.168.1, Uvicorn 0.57.0, Pydantic 2.14.4, HTTPX 0.29.0. Instalación limpia con `python -m pip install --require-hashes -r requirements.txt` y `python -m pip check` correctas. Arranque y parada de `python -m empire` con base temporal, salud HTTP, rechazo de SSE anónimo y consulta autenticada. Siete resultados y una alerta de 77 € con puntuación 95.
- `python -m unittest discover -v` pasó 23 de 23 sin omisiones. Incluye dos ciclos reales con intervalo de cinco segundos, cancelación, concurrencia, backoff simulado, fallo de datos, rollback, reapertura de SQLite, autenticación, entradas hostiles, estados, filtros, costes y Telegram simulado.
- `python -m tests.browser` con Playwright 1.66.0 y Chromium 156.0.8078.79 pasó a 390 y 1280 px. Login, SSE autenticado, consulta, texto hostil sin crear imagen, historial, inicio y parada, cambio de filtro y cierre de sesión.
- `python -m compileall -q empire tests security.py`, `node --check empire/static/app.js`, `ruff check .`, `ruff format --check .` y `git diff --check` correctos. Ruff 0.17.7.
- pip-audit 2.10.1 con `--disable-pip --require-hashes -r` sobre requirements.txt y dev.txt no encontró vulnerabilidades conocidas. Se fijaron versiones y hashes con uv. No se auditó el sistema operativo de la imagen.
- Docker 29.9.2, Compose 2.40.3. La primera compilación falló al verificar la CA del proxy. Se resolvió con montaje efímero del almacén de CA del host mediante BuildKit. El primer arranque sin privilegios falló por permisos de lectura heredados del entorno. Se corrigieron los permisos del código en la imagen. Se validó `docker compose config -q` y se probó la imagen con `docker run` sin red externa, raíz de solo lectura, volumen temporal, sin capacidades y con no-new-privileges. Usuario 10001, healthcheck healthy y consulta autenticada con siete anuncios. No se desplegó ningún servicio.

### Límites

Las pruebas cubren la aplicación local. No se conectaron cuentas, fuentes reales ni bots. No se compiló Android. No se ejecutó código de la referencia. Los límites de capacidad, entrega externa y validación comercial siguen en TODO.md.

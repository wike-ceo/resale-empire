# Registro de desarrollo

**Punto actual** · [Cierre 7A](PHASE_7_PROGRESS.md). El registro es cronológico. Consultar [START_HERE.md](START_HERE.md) al cambiar de cuenta.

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

## V1.0 · Fase 1 · rama work y PR #1 sobre 02088c6

### Cambios y decisiones

- Migración automática v1→v2. El antiguo presupuesto inicializa ambos saldos y se conserva como tope independiente por compra. Las compras y los gastos son movimientos explícitos. Las ventas de mercado nunca abonan dinero en caja.
- Libro transaccional por unidad con referencia única y control de revisión. Ajuste conjunto de capital inicial y disponible, cambios de filtros en caliente y reserva de caja separada de los costes.
- Catálogo normalizado por procedencia y variante, detección de señuelos y riesgos, ventas con ventana de 90 días, medición de competencia, favoritos, liquidez y márgenes diarios. El origen sintético no obtiene confianza alta. Las estimaciones no constituyen ventas.
- Exportaciones por archivo y carga de históricos. Al activar una exportación cambia la base predeterminada para separar la operación de la demo. Se conservan las credenciales fuera de SQLite.
- Reanudación con estado deseado, cola opcional, reintentos, retención y copia/restauración. Dos pruebas de fase 0 fallaron inicialmente por inyección tardía del notificador. Se corrigió la activación de la cola al consultar y se conservaron las pruebas.

### Verificación de fase 1

- Antes de editar pasaron las 23 pruebas anteriores. Con Python 3.12.14, `python -m unittest discover -v` pasó 40 de 40 sin omisiones. Incluye ajustes independientes y conjuntos, duplicados, dos gastos concurrentes de compra, rollback, pérdidas, límites, señuelos, venta histórica, tendencia, caducidad, competencia, reserva, reintentos, pausa y migración.
- `python -m tests.browser` pasó en Chromium 156.0.8078.79 a 390 y 1280 px. También se comprobó el ajuste de ambos saldos, suspensión, rango efectivo, compra, gasto, venta, gráficos y cierre.
- Tres arranques locales de `python -m empire` con SQLite temporal verificaron pausa inicial, reanudación tras terminar el servidor y pausa después de detener el monitor manualmente. Un cargo de 80 € reenviado dejó 420 € y un asiento. Los comandos backup y restore de `python -m empire.maintenance` conservaron el saldo restaurado.
- `python -m compileall -q empire tests security.py`, `node --check empire/static/app.js`, `ruff check .`, `ruff format --check .`, `python -m pip check` y `git diff --check` correctos. Los bloqueos de dependencias no cambiaron. pip-audit sobre requirements.txt y dev.txt no notificó vulnerabilidades conocidas.
- Imagen resale-empire:phase1 compilada con la CA efímera descrita en README. Compose validado, prueba Docker sin red externa, usuario 10001, raíz de solo lectura y volumen temporal. Estado healthy y consulta autenticada con siete anuncios.
- Sin compras reales, despliegues ni tráfico de pruebas a plataformas o Telegram. Las pruebas de conectores usan archivos de prueba, las de Telegram usan dobles de transporte y las auditorías de dependencias se realizan por separado.

## V1.0 · Fase 2 · rama work y PR #1 sobre 415f1c4

### Implementación

- Se verificaron la rama de trabajo, la PR abierta y las 40 pruebas originales antes de modificar código. Se consultó la especificación Browse 1.20.4, OAuth y límites de eBay. No se encontraron credenciales para validar servicios reales.
- Migración automática v2→v3 con conservación de ajustes, saldos e historial. El servidor y la CLI inicializan las bases nuevas con mínimo de 10 €. Los contratos internos permiten un mínimo cero. Las pruebas conservan la cobertura de precios simbólicos.
- Planificador por consulta, exploración con reparto de turnos, recuperación y cuotas en SQLite. El monitor ejecuta fuentes en paralelo. Se preserva el estado de fuentes fallidas y se tratan las respuestas recortadas como observaciones parciales. Se corrigió el conflicto entre CSV de eBay atrasado y ficha de Browse más reciente. Se separó la validación previa de las exportaciones.
- Cambios de disponibilidad y precio, crecimiento de favoritos, agrupación por características, deduplicación y nuevos mínimos de alerta. Se incorporó el archivo de fichas de Browse transcurridas 24 horas sin confirmación. Se corrigió una prueba que usaba una publicación antigua como observación actual y se añadió cobertura específica de caducidad y reaparición.
- Extracción local y proveedor opcional de IA. Los campos propuestos no generan comparables. Los costes se reservan incluso ante error. Las fotografías del panel se solicitan por acción del operador. El formulario gestiona intervalos, exploración, límites por categoría y consumo. La prueba del selector se adaptó al título hostil que ya usaba el ensayo de XSS.
- La documentación de operación y las restricciones conocidas están en MONITORING.md, IMPORTS.md, SECURITY.md y TODO.md.

### Verificación de fase 2

- Python 3.12.14, `python -m unittest discover -v` completó 65 de 65 en 7,772 s. Se mantienen las 40 anteriores y se añaden 25. La prueba de 1.000 anuncios sintéticos midió 0,161 s de ingesta y 0,222 s de generación de la primera página de 24 anuncios en esa ejecución local. El umbral de regresión conjunto es 10 s. No mide carga sostenida.
- Se comprobó el recorrido desde tres ventas de prueba hasta búsqueda automática, comparación, prioridad y entrega simulada. También se ensayaron 401, 429, respuesta duplicada o parcial, caída simultánea, caché de IA, presupuesto, selección de fragmentos literales y rechazo de fotos no permitidas. Las pruebas de terceros usan dobles de transporte.
- `python -m tests.browser` pasó en Chromium 156.0.8078.79 a 390 y 1280 px. La prueba añadió edición de búsqueda, límite por categoría, cuota experimental, presupuesto de IA y persistencia de ajustes.
- Ruff, compileall, comprobación de sintaxis de ambos JavaScript y pip check correctos. pip-audit sobre requirements.txt y dev.txt no notificó vulnerabilidades conocidas. Sin cambios de dependencias.
- Imagen resale-empire:phase2 compilada con la CA temporal del host. Compose validado con config -q. Contenedor efímero sin red externa, raíz de solo lectura, usuario 10001, sin capacidades, salud healthy y consulta autenticada de siete anuncios.
- Sin pruebas de red con cuentas de eBay, OpenAI o Telegram, sin compra ni despliegue. Los resultados controlados no acreditan precisión comercial ni funcionamiento indefinido.

## V1.0 · Fase 3 · rama work y PR #1 sobre 7fd77fb

### Continuidad e implementación

- La base 7fd77fb pasó sus 65 pruebas. Al reanudar se comprobaron de nuevo el HEAD, la PR abierta y los 13 archivos modificados y siete nuevos sin publicar. Se conservó esa implementación. La referencia de main era 76a20fa.
- La extensión analítica v1 se añade a SQLite v3 en una transacción independiente del libro. Se guardan seguimiento, disponibilidad temporal de cada dato, oferta diaria y progreso de Browse. La carga de cohortes acepta trazabilidad e impide reescribir el pasado mediante conflictos. Se conserva el inventario.
- El motor separa recuentos, ratios y estimaciones. Kaplan–Meier estima horizontes cuando hay exposición y eventos suficientes. Se calculan límites puntuales al 95 %, mediana y soporte por plazo. El panel muestra también ventas por ventana, estacionalidad, saturación, competencia y concentración.
- Se incorporaron escenarios de reventa, comisión, depreciación, coste de oportunidad y carteras por origen. La selección usa todas las oportunidades elegibles antes de paginar y compara la combinación con la mejor unidad individual. La simulación no escribe en el libro. El detalle de objetivos y límites está en PREDICTION.md.
- Browse avanza por páginas de 50 resultados con una reserva de cuota por intento. Los ensayos recorrieron 120 ID únicos en tres páginas y comprobaron reinicio, cuota, caída de servicio, offset incorrecto, página repetida y cambio de saldo. No se siguieron URL de respuesta. Los recortes conservan los anuncios ausentes.
- Se corrigieron la pérdida de duración al incorporar una venta con fechas, el redondeo de los escenarios extremos en muestras de tres ventas, el cómputo de la propia oferta entre competidores y la diferencia entre mediana cero y plazo desconocido. Una repetición de Chromium detectó que un refresco SSE podía cerrar la sección de predicción. Se conserva el estado de cada sección por ID al reconstruir tarjetas y se añadió una consulta explícita con el gráfico desplegado.

### Verificación de fase 3

- Python 3.12.14, `python -m unittest discover -v` pasó 91 de 91 en 8,430 s. Se mantienen las 65 pruebas originales y se agregan 26. La medición local de 1.000 anuncios sintéticos registró 0,126 s de ingesta y 0,109 s para la primera página de 24 anuncios. La medición es puntual.
- El ensayo `python -m tests.prediction_demo` separó 24 unidades de entrenamiento y 24 posteriores. A 30 días quedaron 20 evaluables y cuatro censuras tempranas. Brier de 0,25022 frente a 0,25694 de la referencia empírica. A 3, 7 y 14 días ganó la referencia empírica. El informe completo y sus limitaciones están en PREDICTION.md. No se ha medido precisión comercial real.
- Se compararon el JSON del generador, el comando de evaluación independiente y la evaluación sobre una restauración en destino nuevo. Los tres archivos resultaron idénticos. El SHA-256 de la base se conservó tras el backtest de solo lectura. Las pruebas incluyen un evento anterior al corte conocido después, una importación contradictoria y la reapertura del esquema anterior.
- Ruff, compileall, Node sobre los tres JavaScript, pip check y comprobación de diferencias Git correctos. pip-audit 2.10.1 no notificó vulnerabilidades conocidas en requirements.txt ni dev.txt. Sin nuevas dependencias.
- Chromium 156.0.8078.79 pasó dos ejecuciones consecutivas a 390 y 1280 px después de corregir el refresco. Incluye intervalos, abstención, gráfico abierto al actualizar, cartera, ajustes y flujos de fases anteriores. La imagen resale-empire:phase3 se compiló con el montaje efímero de CA. Compose validado con config -q. Docker sin red externa, usuario 10001, raíz de solo lectura y sin capacidades. Salud healthy, consulta autenticada, siete fichas, tres escenarios y recurso JavaScript de analítica disponibles.
- Las pruebas usan archivos y transportes simulados. Sin llamadas reales de prueba a plataformas, IA o Telegram. Sin despliegue, compras automáticas ni inicio de fase 4.

## V1.0 · Fase 4 · rama work y PR #1 sobre 474fe85

### Implementación

- Se verificaron la rama `work` en `474fe85` y las 91 pruebas existentes antes de introducir cambios.
- Se añadió la extensión SQLite `learning_schema` v1 (`empire/learning.py`) sin romper el esquema base v3 ni `analytics_schema` v1. Las predicciones originales son inmutables y los ámbitos (`personal`, `external`, `simulation`, `sandbox`) permanecen estrictamente separados. Las oportunidades descartadas nunca se interpretan como fallos ni las compras abiertas como ventas exitosas.
- Se implementaron modelos adaptativos jerárquicos ligeros (`empire/models.py`) mediante regularización Empirical Bayes (sin redes neuronales ni GPU), detección de deriva, degradación y sesgo de selección, evaluación cronológica con puerta de promoción, versionado, modo sombra, rollback y activación manual experimental.
- Se amplió el optimizador de capital (`empire/capital.py`) con escenarios multi-capital de solo lectura (100 € a 5.000 €+), solver exacto branch-and-bound contrastado frente al haz aproximado, reserva de liquidez, concentración HHI, correlación, pruebas de estrés y comparación reinversión vs efectivo.
- Se añadió gestión inteligente de inventario (`empire/inventory.py`), descubrimiento abierto de mercados con equilibrio exploración/explotación (`empire/discovery.py`), explicabilidad de decisiones (`empire/decisions.py`), simulador cronológico aislado (`empire/simulator.py`), endpoints privados en `empire/web.py` y módulo de panel seguro `empire/static/performance.js`.
- Se creó `AUDIT_HANDOFF_PHASE_4.md` para la auditoría independiente mediante Gemini Neon.

### Verificación de fase 4

- `python -m unittest discover -v`: 101 de 101 pruebas superadas (91 conservadas + 10 nuevas de Fase 4).
- `python -m tests.prediction_demo`, `ruff check .`, `ruff format --check .`, `python -m compileall -q empire tests security.py`, `node --check` sobre los 4 JS, `python -m pip check`, `pip-audit --disable-pip --require-hashes -r requirements.txt -r dev.txt` (0 vulnerabilidades) y `docker compose config -q` superados.
- Sin nuevas dependencias, sin compras reales, sin despliegues ni conexiones externas no autorizadas. Proyecto congelado para auditoría independiente (prohibido iniciar Fase 5).

## Consolidación posterior autorizada en work

Revisión de tres referencias, dos resguardos y la integración interrumpida. El usuario levantó la congelación para integrar y continuar tras validación interna. La auditoría de Claude quedó suspendida y la independiente sigue pendiente. Se conservaron los padres 846f846 y 5e53823. Resultados y matriz en PHASE_4_INTEGRATION_REPORT.md, hallazgos en INTERNAL_AUDIT_PHASE_4.md y recorrido en AUDIT_HANDOFF_PHASE_4.md. Pasaron 144 pruebas, migraciones de ambos padres, Chromium, estáticos, dependencias, predicción, rendimiento y Docker con reinicio. Próximo paso autorizado tras publicación de la consolidación en work, fase 5 de monitorización. No iniciar fase 6.

## Cierre de fase 5 en work

Base consolidada ebd8bf4ea018f58a8c415fb011027ab3e1442e53. Se añadió alert_schema v1, generación transaccional, recuperación de reservas, Telegram opcional, avisos comerciales y de inventario, controles de silencio y presupuesto, credencial de lectura, favoritos y salud. Informe y comandos en PHASE_5_REPORT.md. Pasaron 161 pruebas en 16,574 s, tres migraciones, Chromium, Docker tras reinicio con monitor activo, estáticos y dependencias. Se repitió íntegramente Docker tras un fallo intermedio al editar el script durante su lectura. Prueba local acelerada de 1440 ciclos, con un único aviso. Sin operaciones comerciales reales ni transporte real. Validación externa pendiente. Detenerse aquí antes de fase 6.

## Fase 6 autorizada · primer punto de recuperación

Nueva directiva expresa para completar el panel en work desde f42860e. Auditoría independiente aún pendiente. Implementada extensión panel_schema v1 para estados y lecturas locales, informes del diario y criterios de exploración antes de paginar. Medición base en Chromium mediante tests/ui_lab.py, 1000 anuncios sintéticos y tres cargas. Medianas de 165,50 ms hasta completar el campo de acceso, 575,16 ms hasta panel y 217,36 ms al ordenar. Heap retenido 2537520 B y recursos 74958 B. Pendientes la interfaz, validación integral, expediente visual y documentación. No iniciar fase 7.

## Fase 6 · Entrega de panel web en work

Sobre f42860e se conservaron los resguardos y referencias previas. Puntos de recuperación 3d6c5f5 para lecturas y migración, 5f31b8a para navegación y 13 vistas, 9ecab2f para consulta parcial, pruebas y recuperación y 52efab2 para galerías, ajuste móvil y validación Docker ampliada. La prueba de equivalencia detectó que el listado parcial omitía los recuentos de competencia y popularidad. Se recuperó la anotación del catálogo antes del retorno parcial. Se corrigieron también la reconexión SSE con revisión repetida y la falta de foco del diario desplazable.

Validación final con 176 pruebas superadas, 15 nuevas. Chromium 156, ocho anchos, 90 capturas sintéticas, 52 comprobaciones de sección con axe sin infracciones comunicadas tras la corrección. Copia y restauración probadas desde las implementaciones de fase 4, su consolidación y f42860e. Docker sin red, Compose, reinicio, monitor, favoritos, avisos y lectura verificados. Ruff, Node, pip check y las dos auditorías de dependencias correctas. Comparación secuencial repetida en un mismo entorno tras reanudar la sesión. Inicio hasta panel 550,79 a 571,00 ms, reordenación 223,77 a 183,30 ms. Se documenta el mayor peso y el coste de acceso. Evidencia en docs/phase6/validation.txt e informe PHASE_6_REPORT.md. No se usaron proveedores reales ni dinero real. Auditoría independiente y comprobación con dispositivos físicos pendientes. Detenerse antes de fase 7.

## Transferencia entre cuentas · historia verificada en Git

| Hito | Resultado y límites |
|---|---|
| 0 · `02088c6` | Base autenticada local, referencia WallaMonitor inspeccionada como texto, monitor y fixtures. 23 pruebas anteriores a fase 1. |
| 1 · `415f1c4` | Inteligencia multicategoría, señuelos, caja, libro, retención y recuperación. 40 pruebas. |
| 2 · `7fd77fb` | Múltiples fuentes, cuotas, descubrimiento y proveedores de IA. 65 pruebas. Validación simulada de servicios externos. |
| 3 · `474fe85` | Demanda, censura, incertidumbre, paginación y carteras. 91 pruebas. Cobertura y validez comercial externa pendientes. |
| 4 · `846f846` y `5e53823` | Durante el trabajo de Astra, Neon publicó su implementación paralela en work sin autorización del propietario. Se pausó la integración y se resguardaron las dos versiones, base, índice, cinco conflictos y cambios provisionales. Se preservaron archive/phase-3, phase-4/astra y phase-4/neon. El propietario autorizó posteriormente la consolidación. |
| 4 consolidada · `ebd8bf4` | Ambos commits son padres del commit de consolidación. Predicciones y diario vinculados, laboratorio de modelos separado, evaluación cronológica, optimización, inventario, simulación y pruebas de migración. 144 pruebas. La auditoría de Claude Opus se suspendió por cuota. La revisión interna no sustituye la externa por Gemini Neon o Gemini Carbon. |
| 5 · `f42860e` | Operación continua, supervisión, favoritos, entrega y canal de lectura. 161 pruebas. Sin pruebas de mensajería real. |
| 6 · `2c85aaf` | Panel web de 13 secciones y contratos Android. 176 pruebas y evidencia visual web. Pendientes validaciones físicas y auditoría independiente. |
| 7A · `8a63a72` | Desarrollo nativo autorizado sobre el cierre de fase 6. Gradle, Kotlin, contratos, OkHttp, Vault y Repository. Compatibilidad de configuración, etapas y filtros. 11 pruebas JVM y 25 pruebas específicas del backend. Falta el arranque de la interfaz, validación en dispositivo y suite integral. |

### Corte backup/phase-7a-handoff

El propietario pidió pausar el desarrollo para transferencia. En el momento de inspección GitHub y HEAD coincidían en `8a63a72` y PR #1 seguía abierta. El seguimiento local de origin/work estaba atrasado respecto al servidor. Se identificaron dos archivos sin añadir, `scripts/android_demo.py` y `android/app/src/main/assets/demo.json`. Se conservan sin regenerar. Son datos sintéticos y una receta, no un modo demo ya operativo. No se modificó la lógica de la aplicación para la entrega.

Se añadió [START_HERE](START_HERE.md), [encargo original](PHASE_7_MASTER_PROMPT.md), [decisiones](PROJECT_DECISIONS.md), [procedimiento](RECOVERY.md), memoria y manifiesto de integridad. Se comprobaron los registros locales de pruebas anteriores y los hashes del archivo histórico de fase 4. El control de transferencia se basa en Git y una copia independiente, sin repetir auditorías ni suites. El corte fijo identifica el commit de recuperación. Al reanudar, comenzar por el arranque 7A según PHASE_7_PROGRESS. La fase 8 no está autorizada.

## 7A · cierre de infraestructura móvil tras la transferencia

El propietario autorizó exclusivamente terminar 7A a partir de fd5e5de. Se verificaron el árbol y hashes antes de editar. La fase web y las versiones preservadas no se reiniciaron. e5b3e5e añade verificación de identidad, permisos y acuses. 2161656 conecta Compose, ViewModel, sincronización en primer plano y bloqueo. 9aee167 endurece el aislamiento del paquete, comprueba TLS y ejercita la recuperación de un proceso nuevo sin conexión contra FastAPI temporal en emulador. La diferencia entre una compilación parcial y una app con arranque se cerró con pruebas de dispositivo.

180 pruebas Python y 25 JVM correctas. Tres métodos instrumentados en API 30 y una segunda ejecución sin conexión. Chromium a 390 y 1280 px. Android debug instalable, release sin firmar. Ruff correcto, Lint sin errores. [Procedimientos, incidencias y límites](ANDROID_TESTING.md). No se enviaron avisos externos ni se operó en un libro real. Quedan pendientes verificación física de HyperOS y biometría, VPN privada con TLS de confianza y auditoría independiente. Esperar una nueva orden antes de 7B.

## 7B · Interfaz comercial

Autorización limitada a 7B. Se sincronizó por avance rápido desde la copia de main hasta 3d1797b. Los cambios de capturas de 7A permanecen intactos. Se implementaron cinco destinos en Compose para las trece secciones, reutilizando la cuenta, el repositorio y la muestra de 7A. Las vistas de catálogo emplean filas diferidas y las consultas de lectura admiten caché acotada. Los ensayos locales no escriben asientos. Consultar [hitos y límites](PHASE_7_PROGRESS.md) y [laboratorio](ANDROID_TESTING.md) antes de continuar. Sin autorización para 7C, fase 8 o auditoría externa.

Estado tras 597afed. El APK de 06c5e98 y los 28 renders están preparados. Se verificaron los cambios posteriores de pruebas del contrato y de protección selectiva. La máquina sin KVM no sostuvo el servicio de Android durante dos arranques de AOSP 30. Los métodos instrumentados no llegaron a ejecutarse. Queda abierta la validación final de 7B, con procedimiento y límites en PHASE_7_PROGRESS.

## Refinamiento de 7B tras la prueba del propietario

Último código del APK en `ac444536b648a50c1f227723b51a41f5967f2a88` de work. La captura bloqueada en el teléfono motivó el aislamiento de la ventana de demostración y el consentimiento por libro en c57fb16. Presentación progresiva en da78403 y refinamiento comercial en 6b203cb. Integración en ac44453 con guía, adaptación del inventario y recorridos de compra y venta de ejemplo. Los 33 casos JVM y los 11 casos de interfaz pasaron. Se conservan en [progreso](PHASE_7_PROGRESS.md) los hashes y límites de la entrega. La siguiente verificación corresponde al propietario con HyperOS. La auditoría independiente sigue pendiente. La autorización termina aquí.

## 7C · Consolidación Android para uso personal

El propietario aceptó 7B y confirmó la grabación dentro de la demo. Desde a5ca9d9 se publicaron 52607f9 (avisos nativos), d644f3d (trabajo diferido y FCM opcional), 608b17d (consultas y caché) y `2ad1f0383bdd482a360ab350af209deaf4f366ff` (código final del APK 1.1.0, versión 9). Se resolvieron la inicialización de WorkManager en el laboratorio y la observación del diagnóstico. Pasaron 184 casos Python, 37 JVM y 18 casos distintos de Android simulado. Las evidencias, los hashes y el alcance de las compilaciones constan en PHASE_7_PROGRESS.md. El APK personal prescinde del SDK de Firebase.

Reanudar con la comprobación física de ANDROID_PERSONAL.md en HyperOS y registrar los resultados del propietario. No atribuir al laboratorio pruebas de entrega real, batería o ejecución del sistema en reposo. El servidor privado definitivo y sus fuentes requieren autorización posterior. Sin publicación pública, fase 8 ni auditoría general.

## 8 · Entrega para observación privada

Desde 4d8adbc hasta `4c717b5c83b7bece2da5b73006dcb4fdc204dd6f` se completaron los ocho bloques de desarrollo documentados en PHASE_8_PROGRESS.md. Paquete extraído desde esa revisión, ResaleEmpire-8-servidor.zip, 233 200 bytes, SHA-256 `2705d73f53da3c705dc55bd307456b30a4bd7f604d08fca13b5d10db7c3452db`. Se descomprimió el archivo entregado en un directorio nuevo. En Linux se ejecutaron install con paquetes verificados descargados previamente, sources sin fuentes activas, run, status, stop, backup y offline. Sin credenciales incluidas. Huellas de APK y ZIP de Android en PHASE_8_PROGRESS.md. Entregables privados fuera de Git.

Para continuar tras esta entrega, consultar el resultado físico del propietario, confirmar el sistema elegido y revisar el informe real solo cuando exista. No iniciar automáticamente una prueba nueva ni una fase posterior. La guía para revisores es SECURITY_AUDIT_HANDOFF.md. El entorno de laboratorio bloqueó el acceso a la documentación pública de terceros, quedan por confirmar contratos y vigencia. No hay servidor productivo, inversión autorizada ni evidencia comercial prospectiva.

## 8.9 experimental · feature/wallapop

Conector opcional en observación. 203 pruebas Python correctas. Pendientes Chromium, cobertura y validación externa autorizada. Ver [informe 8.9](PHASE_8_9_REPORT.md). Sin fusión ni fase 9.

### 8.9.1 · Diagnóstico local

206 pruebas correctas. Suspensión conservada. Pendiente validar laboratorio Chromium actualizado en Windows. Ver PHASE_8_9_REPORT.md.

### 8.9.2 · Estado del conector y laboratorio local

El panel distingue suspensión y monitor activo, así como rechazos anteriores sin código. Laboratorio simulado con opción --edge, sin perfil persistente, sin modificar la fuente en vivo ni la espera. 208 pruebas Python y cuatro casos de presentación con Node correctos. Pendiente en Windows ejecutar python -m tests.wallapop_lab y python -m tests.wallapop_lab --edge. Faltan los ejecutables en el entorno de desarrollo. Sin validación externa.

### Monitor de anuncios y paginación profunda · diciembre de 2026

En `feature/wallapop` se separó el navegador, se corrigieron las continuaciones por pestaña y los errores 422 que devolvían datos privados. El panel tiene seis rutas, paginación de 12, filtros por jerarquía y caché por revisión. Pasaron 220 pruebas, el laboratorio sin conexión, la consulta real de 40 anuncios, las interacciones y las pruebas visuales. Tras un tiempo de espera al intentar avanzar sin botón, la tercera página se comprobó con 40 anuncios distintos en una búsqueda de texto. Otras consultas se solapan. Ver [resultados y límites](PHASE_8_9_REPORT.md).

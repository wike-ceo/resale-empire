# Android · 7A cerrada y 7B en validación en work

**Detenerse antes de 7C.** La autorización actual comprende solo 7B. El estado más reciente figura al final. Auditoría independiente pendiente.

## Control de versiones

| Punto | Estado |
|---|---|
| `2c85aaf` | Cierre web con 176 pruebas |
| `8a63a72` | Contratos, transporte y persistencia iniciales. 11 pruebas JVM |
| `fd5e5de` | Corte fijo backup/phase-7a-handoff. Recuperados generador y JSON. Se verificaron los hashes antes de editar. La copia contiene el estado histórico en pausa |
| `e5b3e5e` | Identidad de libro, acuse, validación de sesiones, nuevo laboratorio y 17 pruebas JVM |
| `2161656` | MainActivity, ViewModel, pantalla de conexión, bloqueo y ciclo SSE. 22 pruebas JVM y arranque nativo |
| [`9aee167d346da282c4040eb4924a947e4dca6be6`](https://github.com/wike-ceo/resale-empire/commit/9aee167d346da282c4040eb4924a947e4dca6be6) | Último código validado de 7A. Incluye controles TLS y reinicio sin conexión. El commit posterior de cierre solo actualiza documentación |

Para recuperar el inventario exacto ejecutar `git diff --name-status fd5e5de..9aee167` en work. No editar el manifiesto del corte. La historia de control anterior permanece accesible con `git show fd5e5de:PHASE_7_PROGRESS.md`.

## Implementación y discrepancias corregidas

- En el corte se declaraba la entrada de la app pero no existía MainActivity, no había ViewModel ni pantalla funcional. La versión ausente se aceptaba implícitamente y una respuesta de saldo podía confundirse con un acuse. Tampoco existía una identidad persistente de libro para detectar sustituciones.
- Se conservaron Kotlin, Gradle, Compose Material 3, OkHttp, DataStore, Flow, Keystore y el único repositorio local. Se añadieron MainActivity, security/DeviceGate, sync/ForegroundSync y ui/SessionApp y SessionViewModel. Se ajustaron Remote, Vault, Repository, Contracts, XML de debug, icono y configuración de pruebas. [Arquitectura](ANDROID_ARCHITECTURE.md) y [seguridad](ANDROID_SECURITY.md).
- En empire/storage.py y empire/web.py se añadieron mobile_schema v1, alcance, máximo de secuencia, control de libro y consulta de acuse. Las rutas web conservan su compatibilidad. Comprobación de sesión, revisión, respuesta válida, duplicados y recuperación sin reenvío. El panel sigue siendo la interfaz comercial.
- El generador scripts/android_demo.py se formateó por Ruff sin cambiar el JSON. La app solo comprueba la lectura aislada del asset sintético. Se añadieron SessionTest, ViewModelTest, TlsTest y SessionDeviceTest, tests/android_lab.py y ampliaciones en tests/test_mobile.py. El laboratorio ejecuta Kotlin contra FastAPI temporal, también a través de ADB en emulador.
- Se corrigieron los hallazgos de Lint y la exportación auxiliar de debug. Un test de tiempo virtual mantenía vivo el flujo y se corrigió el ciclo de cierre del ensayo. El primer arranque por software excedió el plazo de ADB. La actividad llegó a mostrarse y se verificó mediante Compose.

## Cierre comprobado

180 pruebas Python, 25 JVM sin omisiones, tres métodos instrumentados sobre API 30 más una segunda ejecución sin conexión en proceso nuevo. Chromium a 390 y 1280 px. Debug firmado localmente, release sin firmar y Lint con 0 errores y 9 advertencias. Procedimientos y límites en [ANDROID_TESTING.md](ANDROID_TESTING.md) e [instalación](ANDROID_SETUP.md). Sin comprobación física en HyperOS, verificación biométrica con sensor, TLS positivo por VPN ni despliegue. Los accesos y la recuperación se probaron con datos de laboratorio. No presentar el APK de infraestructura como entrega de la fase 7 completa.

## Plan original de 7B

1. Verificar `work` y la PR #1. Revisar cambios desde el último código validado. Leer los puntos 9–19 del mandato, DESIGN_SYSTEM, ANDROID_HANDOFF y las guías 7A. Mantener el respaldo fijo y la historia.
2. Comenzar por la navegación adaptable de las 13 vistas dentro de la sesión administrativa. Reutilizar MainActivity, SessionViewModel, Repository y los contratos. Mantener acceso mínimo de feed, privacidad, modo desconectado y separación de demo. Conservar la pantalla de conexión como acceso y configuración.
3. Desarrollar las vistas y confirmaciones de 7B con pruebas específicas. No delegar cálculo comercial al cliente ni marcar movimientos sin confirmación. Los avisos nativos avanzados, FCM, pruebas de rendimiento físico y entrega final de fase 7 son trabajo posterior. No iniciar automáticamente otros bloques.

### 7B.1 · Navegación adaptable, temas y separación de sesión y demo
Base 3d1797b. Validación integrada reservada para 7B.5. Continuar solo dentro de 7B.

### 7B.2 · Inicio, explorador, detalle y comparativa con datos de panel y demo
Base 6cb4465. Validación integrada reservada para 7B.5. Continuar solo dentro de 7B.

### 7B.3 · Diario, inventario y confirmación de movimientos con revisión e idempotencia
Base 1ae71ea. Validación integrada reservada para 7B.5. Continuar solo dentro de 7B.

### 7B.4 · Mercados, previsiones, rendimiento, simulación, avisos, monitor y preferencias
Base cb0bb12. Validación integrada reservada para 7B.5. Continuar solo dentro de 7B.

### 7B.5 · Integración y validación comercial

Trabajo exclusivamente en work sobre 3d1797b, sin tocar MainActivity ni su protección selectiva. Hitos en orden de aplicación

- 6cb4465 incorpora Commerce, SessionApp, preferencias y acceso a la demo.
- 1ae71ea añade Explore con inicio, filtros, fichas, comparación y fuentes de evidencia.
- cb0bb12 integra Finance, inventario, diario, revisión y confirmación de asientos.
- a9e19f6 incorpora Insights con inteligencia, mercados, rendimiento, simulación, notificaciones, sistema y ajustes.
- Integración final en los mismos componentes. Catálogo con composición diferida, dos columnas a partir de 880 dp, ajustes de contraste, filtros en horas, estado de conectores por lista y pruebas reproducibles en CommercialTest, RenderTest y SessionDeviceTest.

Se mantienen los permisos de feed de 7A. Las escrituras exigen administración, una copia reciente y enlace activo. Los importes de compra y gasto son independientes. No volver a introducir un movimiento pendiente. Consultar el acuse antes de reenviar su misma referencia. La demo conserva 13 anuncios, 62 asientos y 13 avisos. Permite selección, simulación, seguimiento y cambios locales de lectura. El ensayo de un asiento muestra su efecto y termina sin contabilizar. Los ajustes de ensayo no regeneran estimaciones. El cliente no sustituye los modelos del servidor.

Validación integrada en esta máquina. 180 pruebas Python, Ruff y formato correctos. Chromium 156 superó browser, interactions y visual. El laboratorio temporal de FastAPI superó 30 pruebas JVM sin omisiones. Las cuatro pruebas opcionales de renderizado de Compose pasaron en API simulada 34. Incluyen trece secciones en teléfono claro y tableta oscura, búsqueda sin resultados, detalle, confirmación de compra ficticia, salida, comparación y recreación de la actividad. No confundir los renders con capturas del emulador.

Código comercial publicado en 06c5e98. La ampliación posterior de SessionTest valida con FastAPI temporal el recorrido completo descrito en ANDROID_TESTING. Segunda ejecución con 30 pruebas JVM correctas, ninguna omitida. No se suman como pruebas distintas. El build final con Gradle 8.9, JDK 17 y SDK 35 generó debug, pruebas instrumentadas y release sin firma. Lint debug sin errores y dos avisos previos (recurso alert sin usar y carpeta v26). Verificada la política release compilada, solo raíces del sistema y tráfico en claro prohibido.

APK debug de esta máquina, fuera de Git. Paquete es.resale.empire.debug, 1.0 (7), minSdk 28, targetSdk 35. ResaleEmpire-7B-commercial-debug.apk pesa 29 171 522 bytes. SHA-256 `99c43e0e9b8b8e4ecf08646a446d2b9565a2254b69cfd73085b9ec2abc0fdf2d`. Firma verificada con apksigner y alineación con zipalign. Certificado Android Debug SHA-256 `ec7be7ea75d819407d98c7100ba76a007f3d3563b8b214f9f7a90c965b9085f4`. No suponer que coincide con 7A.

### Punto de recuperación tras 597afed

Las cuatro pruebas Robolectric pasaron también con comprobación explícita de FLAG_SECURE en el acceso, en cada render de la demo y tras volver a conexión. Los PNG se distribuyen en ResaleEmpire-7B-Compose.zip. Son pruebas JVM, no instrumentación. La ampliación de SessionTest y estas comprobaciones solo cambian pruebas, no el APK.

Bloqueo de validación independiente de la aplicación. Sin KVM se arrancó el AVD AOSP API 30 por software. El primer arranque tardó 402 s. Se instalaron los dos APK intermedios mediante adb install --no-streaming. Android había reiniciado system_server y el usuario permaneció en RUNNING_LOCKED. run-as no pudo acceder al directorio privado, así que tests.android_lab --device no llegó a ejecutar los métodos. Con un núcleo y 3072 MiB el arranque tardó 349 s y se reprodujo el bloqueo del hilo android.fg y el reinicio del sistema. Sin capturas útiles del emulador ni instalación comprobada del APK final. No atribuir a 7B los resultados instrumentados de 7A.

Próximo paso exacto antes de cerrar 7B. Usar un AVD limpio con aceleración, confirmar RUNNING_UNLOCKED, instalar los dos APK finales y repetir el apartado de emulación de ANDROID_TESTING.md con FastAPI temporal y restauración en proceso nuevo. Verificar en dispositivo real el tamaño de letra, TalkBack, biometría, fotos remotas admitidas, recuperación tras cortes de red y fluidez de listas largas. Sin transacciones reales. No avanzar a 7C.

Límites funcionales. Los filtros de inventario y diario actúan por página. No se descargan todas las páginas sin conexión. La demo no tiene fotos reales y no persiste asientos ni recalcula carteras. El comparador refleja el instante de selección. El simulador incluye hipótesis y escenarios de presupuesto, no el editor de cronologías de Replay ni administración de versiones de modelos. El formulario de configuración cubre preferencias habituales, no todas las opciones avanzadas del servidor. Validar estos límites con el propietario antes del cierre.

## Refinamiento 7B tras 873f610

A · DemoActivity aislada y WindowPolicy centralizada. Nueva preferencia explícita en Privacidad para el administrador. Versión 1.0.1 (8). Primer control dirigido con 5 pruebas de render y acceso y 9 de ViewModel correcto. Tras ese control se reforzaron el retorno bloqueado y el almacenamiento de la huella del permiso. Revalidar en D. El teléfono del propietario contradijo la prueba simulada anterior. No declarar resuelto en HyperOS sin captura y vídeo físicos. Siguiente bloque B, presentación progresiva.

B · Sobre c57fb16, Presentation.kt incorpora tipografía, opciones táctiles, métricas y análisis desplegable. Sencillo predeterminado, Avanzado, tema y densidad persistentes en DataStore. Controles de presentación en Configuración. Pasaron 10 pruebas de ViewModel y las de acceso y recorridos salvo el toque de detalle en móvil. Se acortó la tarjeta moviendo los indicadores secundarios al detalle y pasó la repetición dirigida de actions. Siguiente paso C, aplicar estos componentes al resto de vistas.

C · Sobre da78403, Explore y ProductArt muestran saldo, evolución, selección del panel, tarjetas de producto y comparador. Ilustraciones locales solo para ejemplos. Finance separa resultados, estimaciones, gastos y confirmación. Insights agrupa evidencia, glosario, cartera y ajustes. Gráficos con selección y referencia cero para barras. Se mantienen los contratos, límites por página e idempotencia. Pasaron 5 recorridos de render/acceso y 10 pruebas del modelo. Tras revisar los PNG se ajustaron la selección del inicio, las dos columnas en tableta y la explicación del margen. Compilación Kotlin correcta. Siguiente paso D, guía, recorridos finales en app/build/refined-renders, laboratorio y APK.

D · Sobre 6b203cb, guía breve en Inicio y Configuración, entrada directa a la demo desde el acceso, inventario con composición diferida, ficha persistente durante la sesión y formularios adaptados a letra grande. Se corrigió el aislamiento de preferencias entre recorridos gráficos y se añadió una comprobación del tema en cada vista. La prueba de venta ahora desplaza la lista hasta la ficha antes de pulsar la acción.

Control final de 1.0.1 (8). Pasaron 11 pruebas Robolectric API 34 y 33 JVM con el laboratorio FastAPI temporal, incluido el ciclo financiero. Se compilaron debug, pruebas instrumentadas y release sin firma. Lint sin errores, dos advertencias de recursos (mipmap v26 y drawable alert). En release se comprobó la prohibición de tráfico en claro y la confianza en certificados del sistema. Se verificaron alineación, firma v2, manifiesto y muestra incluida de 13 anuncios, 62 movimientos y 13 avisos. Sin cambios en el backend ni movimientos reales.

Entregables fuera de Git. Paquete es.resale.empire.debug, mínimo 28, objetivo 35. El certificado debug coincide con el de la versión 7 anterior. Los ZIP se verificaron y el APK extraído coincide byte a byte.

| Archivo | Bytes | SHA-256 |
|---|---:|---|
| ResaleEmpire-7B-refined-debug.apk | 28649918 | `4898faceb92ce8a21428ad65b94a293f94f862e29aaefd7deab54380c998bcce` |
| ResaleEmpire-7B-refined-APK.zip | 9550340 | `35a62c43e97bd9ba73820dd89b79c72f909e8803ead79de6e1691b935df8c8de` |
| ResaleEmpire-7B-refined-Compose.zip | 3990556 | `836b1e998296645578bdfc7199c283f6d58d1717c4d02af95ffdf47b779b9359` |

El ZIP visual tiene 52 vistas de las trece secciones en teléfono y tableta en ambos temas y 11 ejemplos adicionales, entre ellos el componente de privacidad aislado con fuente al 130 %. No acreditan la captura de pantalla del sistema. No se repitió el arranque por software tras los fallos anteriores. Esta máquina sigue sin KVM y ADB no muestra dispositivos. Quedan pendientes las pruebas instrumentadas en Android, TalkBack, biometría, fluidez física y escenarios de red real. Siguen vigentes los filtros por página y las preferencias avanzadas parciales indicadas arriba.

Próximo paso exacto. Actualizar sobre 1.0 (7) en el teléfono del propietario y seguir la comprobación de HyperOS de ANDROID_TESTING.md. Confirmar imágenes y vídeo durante toda la demo y protección al volver al acceso. No dar por resuelto el problema físico ni avanzar a 7C.

## 7C · Avisos y consolidación para uso personal

7C.1 sobre a5ca9d9. Aceptación de la interfaz y grabación en demo confirmadas por el propietario. Otras pruebas físicas pendientes. NativeAlerts, DeviceAlerts y sesión conectan el consumo de eventos con canales de Android, permiso, horarios, filtros locales y prueba. Se amplían filtros de la bandeja y preferencias comerciales. El feed añade estado de lectura, prioridad crítica y categoría para nuevos eventos. Pasaron 12 pruebas JVM de filtros y modelo y 32 Python de avisos y panel. Falta integrar transporte diferido, diagnóstico y validación de sistema. Próximo bloque 7C.2. No iniciar fase 8.

7C.2 sobre 52607f9. WorkManager conectado con intervalo de 15 a 360 minutos, reintentos y control de sesión. El trabajo lee el feed con el mismo repositorio serializado de SSE. Sender opcional y ruta PUT de registro por propietario y libro, renovación, baja y caducidad. El APK normal no lleva Firebase. Diagnóstico y guía HyperOS en Configuración. Pasaron 3 pruebas Python de registro y transporte simulado, 12 JVM dirigidas y compilación Kotlin con SDK de Firebase e identificadores ficticios. Sin contacto con un proyecto real. Ver ANDROID_PERSONAL.md. Siguiente paso 7C.3, filtros globales y coste de sincronización.

7C.3 sobre d644f3d. POST /api/stock-page aplica texto y estado antes de paginar. Reutiliza stock_plan y attach_unit del panel. Diario envía término y tipo al contrato statement y conserva el corte through entre páginas. Sin red se informa de la copia local. Android evita consultar de nuevo la primera página de catálogo y de inventario ya sincronizadas. La caché de imágenes en memoria se limita a 16 MiB y se limpia al ocultar o vaciar datos. Sin caché de disco de fotos. Prueba ASGI local con las fixtures y 26 compras de 100 céntimos y una venta de laboratorio, segunda página de 24, mismos dos identificadores en ambos casos. GET dashboard completo devolvió 40 153 bytes de cuerpo JSON y POST stock-page devolvió 1 645. No mide tiempo ni batería en dispositivo. Pasaron 39 pruebas Python dirigidas y 37 JVM con FastAPI temporal. Siguiente paso 7C.4, pruebas simuladas Android, validación conjunta, compilación y entrega.

### 7C.4 · Integración y entrega personal sobre 608b17d

El aviso de prueba de demostración abre únicamente la demo. Se agrupan las ráfagas de recuperación, se cancelan avisos leídos y se separa la lectura local del acceso limitado. WorkManager se inicializa a demanda con la configuración de EmpireApp. El diagnóstico observa los cambios de la sesión en Compose. Ver [guía del propietario](ANDROID_PERSONAL.md) y [procedimiento de pruebas](ANDROID_TESTING.md).

- Pasaron 184 pruebas Python, Ruff y la comprobación de Chromium a 390 y 1280 px. Pasaron 37 pruebas JVM con laboratorio temporal de FastAPI, incluidos permisos, operaciones, recuperación, paginación y transporte simulado.
- Android simulado API 34 con Robolectric, 18 casos distintos superados. La ejecución conjunta cubrió 17. Tras corregir las lecturas del diagnóstico señaladas por lint se repitieron los seis casos de NativeAlertsRenderTest y se añadió un séptimo que comprueba la actualización en pantalla.
- Compilaron debug, AndroidTest y release sin firma. Lint terminó con cero errores y un aviso por el directorio de iconos v26 redundante. El XML de red de release rechaza HTTP y confía solo en certificados del sistema. La variante opcional con identificadores de prueba compiló. No se conectó a Firebase. El APK personal se recompiló sin Firebase y se comprobó su contenido.
- Paquete es.resale.empire.debug 1.1.0 (9), API mínima 28, objetivo 35. Alineación verificada, firma v2 Android Debug con SHA-256 de certificado `ec7be7ea75d819407d98c7100ba76a007f3d3563b8b214f9f7a90c965b9085f4`, idéntico al de 1.0.1 (8). Entrega privada fuera de Git. Se comprobó que el APK extraído es idéntico.

| Archivo | Bytes | SHA-256 |
|---|---:|---|
| ResaleEmpire-7C-personal-debug.apk | 29893982 | `f910abfa8ad272a2fd5f81fea2e7cf1a691969241719b8a2558988dd9d86d7fd` |
| ResaleEmpire-7C-personal-APK.zip | 9628778 | `844f642b3bf5fe4354c5e7d5bcdcbf8103a4b23647fc6aabfe204ab87380def8` |

Próxima comprobación del propietario. Actualizar sobre 7B y probar el aviso en demo. En un libro de laboratorio verificar bloqueo, reconexión, reinicio, permisos y retrasos de HyperOS. Sin KVM ni dispositivo ADB no se ejecutaron pruebas instrumentadas. Quedan pendientes las mediciones físicas de consumo y rendimiento, TalkBack, biometría, la matriz de capturas y la entrega real opcional por FCM. No hay servidor definitivo ni se ha iniciado la fase 8 o la auditoría independiente.

## Confirmación posterior del propietario

7C instalada y en uso, grabación de demo y avisos locales en HyperOS confirmados. Navegación aparentemente fluida. Se desinstaló 7A, causa de incompatibilidad sin confirmar. Falta comprensión de indicadores. Autorizada la fase 8.

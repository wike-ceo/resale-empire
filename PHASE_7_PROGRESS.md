# Android nativo · reanudación exclusiva de 7A

**Control 3 sobre 2161656**. Cliente y servidor integrados en un emulador Android 11 (API 30) con origen temporal local. Se retiró el manifiesto auxiliar que exportaba una segunda actividad de debug y se acotó el caché. Se probaron conexión, reapertura de Keystore, alteración de archivos, salida, control Compose y arranque de un nuevo proceso sin red. Resultados finales de código: 180 pruebas Python, 25 JVM, tres pruebas de dispositivo con una segunda ejecución de PrivateOriginTest tras el corte. Compilaciones debug y release sin firma comercial, Lint sin errores. Siguiente paso: cerrar guías, memoria y verificación de GitHub sin iniciar otra fase.

**Control 2 sobre e5b3e5e**. Incorporados MainActivity, SessionViewModel, SessionApp, DeviceGate y ForegroundSync. El arranque distingue datos inaccesibles, conexión, bloqueo, perfil limitado, sesión administrativa y comprobación aislada de la demo. Se conectaron DataStore, privacidad, lectura de estado y últimos avisos, acuse pendiente, limpieza, cierre y recuperación. Sin pantallas comerciales ni entrega de avisos del sistema. Se añadió ViewModelTest y pruebas de dispositivo en SessionDeviceTest.kt.

22 pruebas JVM correctas con el laboratorio local. Compilaron assembleDebug y assembleDebugAndroidTest. Lint señaló el atributo de subdominios en debug y el productor del indicador temporal. Se corrigieron, pasando a 0 errores. ADB detectó el emulador API 30, el arranque en frío superó el plazo de am start y el sistema registró después la actividad visible. Pendientes: terminar las comprobaciones instrumentadas, revisar el manifiesto combinado y la recuperación, ejecutar validación final y documentar. No empezar 7B.

**Control 1 sobre fd5e5de**. El propietario autorizó terminar únicamente 7A. No iniciar 7B, 7C ni fase 8. Se comprobó el manifiesto del corte original y las referencias. No existían MainActivity ni ViewModel. El cliente admitía una versión ausente y una respuesta de saldo sin vincular al movimiento. Se añade mobile_schema v1 con identificador de libro, control X-Resale-Book, alcance de credencial, validación de contrato y consulta idempotente de acuse sin escritura. El repositorio comprueba el identificador de la petición, protege pendientes al caducar la credencial y conserva resumen local acotado. Cambios en empire/{web,storage}.py, Android data y domain, configuración Gradle y pruebas.

Comprobadas 44 pruebas seleccionadas de Python y 17 JVM (11 heredadas y 6 nuevas), incluidas llamadas desde Kotlin a FastAPI local con credenciales efímeras y libro temporal mediante `python -m tests.android_lab gradle`. Próximo paso exacto: conectar MainActivity y ViewModel, bloqueo, estado sin conexión y reconexión SSE, probar Android y cerrar la documentación. La auditoría externa sigue pendiente.

## Archivo de la transferencia original (estado anterior, sustituido por los controles superiores)
# Android nativo · punto de transferencia 7A

**Estado real** · 7A parcial. Se pausa por petición del propietario para transferir el proyecto. 7B y 7C no están completadas. No se ha generado ni validado un APK. [Mandato original](PHASE_7_MASTER_PROMPT.md) y [recuperación](RECOVERY.md). Auditoría externa pendiente.

- Base web validada `2c85aafa65471fd5f94f433a14558dd7ea9be7be`.
- Último commit de código 7A con pruebas específicas correctas [8a63a72f535087fce5dd1faedb552fc64e1d20e1](https://github.com/wike-ceo/resale-empire/commit/8a63a72f535087fce5dd1faedb552fc64e1d20e1).
- El commit de recuperación es el señalado por `refs/heads/backup/phase-7a-handoff`, identificable desde fuera con `git ls-remote origin refs/heads/backup/phase-7a-handoff`. Añade el generador y el JSON que estaban fuera del índice, junto con la memoria de transferencia. El respaldo permanece fijo. Ver cambios posteriores en `work` antes de retomar. No se ha continuado programando durante el respaldo.

## Qué se conserva

Rutas Kotlin relativas a `android/app/src/main/java/es/resale/empire/`.

| Archivo creado | Implementado y límites |
|---|---|
| `domain/Contracts.kt` | Objetos JSON, formatos españoles de fecha, euros y porcentajes, identificadores y enlaces permitidos, páginas y órdenes, filtros, previsión de saldo y cálculo hipotético, validación de instantánea y eventos, deduplicación, silencio y esperas. Son utilidades, sin flujo de navegación todavía. |
| `data/Remote.kt` | Gateway, sesión con alcance, OkHttp con Bearer sin redirecciones ni reintento automático de escrituras, HTTPS y excepción debug 127.0.0.1. Cancelación, límite de 64 KiB de petición y 8 MiB de respuesta, SSE de revisiones, catálogo parcial, consulta de 1–4 elementos y mensajes de error. |
| `data/Vault.kt` | Store y Vault con AndroidKeyStore, AES-256/GCM, IV del proveedor, nombre del archivo autenticado, AtomicFile en noBackupFilesDir y eliminación de clave al cerrar sesión. Falta prueba en Android real. |
| `data/Repository.kt` | Sesión única, StateFlow y Mutex, inicialización con histórico descendente, cursor ascendente por lote tras procesarlo, hasta cuatro páginas por llamada y 100 avisos retenidos. Instantánea cifrada si ocupa hasta 1.500.000 caracteres, marca temporal, restauración y limpieza. Persistencia previa a enviar un movimiento y reuso del cuerpo pendiente por identificador. |
| `EmpireApp.kt` | Application con repositorio, preferencias DataStore y cliente de imágenes Coil sin redirecciones ni caché de disco. Las claves de preferencias no implican pantallas ni políticas de bloqueo activas. |

Otros archivos nuevos en `android/`

- `.gitignore` (incluye excepción para código en data), `settings.gradle.kts`, `gradle.properties`, `gradlew`, `gradlew.bat`, `gradle/wrapper/gradle-wrapper.{jar,properties}` y `app/build.gradle.kts`.
- `app/src/main/AndroidManifest.xml`, `res/drawable/{alert,mark}.xml`, `res/mipmap-anydpi-v26/empire.xml`, `res/values/styles.xml`, `res/xml/{extraction,network}.xml` bajo main y `app/src/debug/res/xml/network.xml`. El manifiesto declara la futura `.MainActivity`, que **todavía no existe**. Un paquete ensamblado sin esa clase no permitiría iniciar la aplicación.
- `app/src/test/java/es/resale/empire/ContractsTest.kt`, 11 pruebas JVM. Sin pruebas de dispositivo ejecutadas.

En el servidor y panel se modificaron `empire/monitor.py`, `empire/storage.py` y `empire/web.py` para exponer `mobile_version=1` y `settings_digest` en dashboard completo y aceptar `PUT /api/settings?expected=<digest>`. El digest SHA-256 es control de concurrencia, nunca credencial. La comprobación y escritura se hacen con BEGIN IMMEDIATE. El cliente anterior puede omitir el parámetro. `empire/panel.py` añade `unreviewed` y etapas «en tránsito», «recibido», «en revisión», «publicado» y «reservado». `empire/static/areas.js` las expone. Ventas y devoluciones siguen pasando por el libro. Sin migración nueva. Se creó `tests/test_mobile.py` y se modificó `tests/test_api.py`. Se inició este documento.

### Material de demostración recuperado

- `scripts/android_demo.py` y `android/app/src/main/assets/demo.json` eran los dos archivos pendientes. El generador usa `tests.visual`, un Store SQLite temporal y asientos creados para la prueba. Incluye board, ledger, feed, history, sales y plans. Se conservan los bytes originales. 13 anuncios con plataforma demo y origen sintético, 62 filas del diario y 13 avisos. Los registros «manual» de este archivo también son sintéticos.
- No está conectado al cliente. En la futura demo usar estado efímero independiente, marca visible permanente y cero tráfico o escrituras en el libro real. La receta `PYTHONPATH=. python scripts/android_demo.py` **sobrescribe** el archivo con marcas de tiempo nuevas. Solo usar en una copia de pruebas si se desea regenerarlo. Para recuperar exactamente usar el JSON versionado.

## Arquitectura y herramientas al corte

Módulo `:app`, Kotlin y plugin Compose 2.0.21, AGP 8.7.3, DSL Kotlin, wrapper Gradle 8.9 con SHA-256, JDK 17, compile/target 35 y mínimo 28. Versión 1.0, código 7. Identificador `es.resale.empire` con sufijo `.debug` en pruebas. Release configura reducción de código y recursos, sin identidad de firma comercial. Repositorios definidos en settings. Instalación en RECOVERY.

Dependencias declaradas en `app/build.gradle.kts` bajo android. Compose BOM 2024.12.01, Material 3, iconos core, Activity Compose 1.10.0, Lifecycle ViewModel/Runtime Compose 2.8.7, WorkManager 2.10.0, DataStore Preferences 1.1.2, OkHttp y MockWebServer 4.12.0, Coil 2.7.0. Pruebas con JUnit 4.13.2, org.json 20240303, coroutines-test 1.9.0, AndroidX runner 1.6.2 y Compose UI Test. Sin Room ni Firebase configurado. No se necesita replicar el libro en una BD local. El servidor es autoridad. Los datos mínimos cifrados se guardan por archivo.

## Evidencia previa a la transferencia

| Comprobación | Resultado y alcance |
|---|---|
| `gradle :app:compileDebugKotlin` y `gradle testDebugUnitTest` en android, con Gradle 8.9 instalado | Compilación Kotlin y 11 pruebas correctas. Informe XML local de ContractsTest con 0 errores, 0 fallos, 0 omitidas. Pruebas de importes, saldo, filtros, URL, silencios, restricción de lectura, HTTP simulado y SSE, respuestas incompletas, límite con 10.000 objetos, pérdida de acuse y entrega interrumpida. Almacén de prueba en memoria. No demuestra el funcionamiento de Keystore ni un catálogo renderizado. |
| `python -m unittest tests.test_mobile tests.test_panel tests.test_api` | 25 correctas en 2,555 s, incluidas las dos nuevas de configuración concurrente y etapas/revisión. No sumar a las 176 de fase 6 como si fueran suites disjuntas. |
| Fase 6 | 176 correctas antes de Android. Pendiente suite integral después de los cambios 7A. |
| Emulador | Se preparó AOSP x86_64 API 30 sin KVM y ADB detectó el emulador. No se confirmó el arranque completo ni se ejecutó la app. Sin capturas reales de Android. |

Al principio faltaban JDK de desarrollo, SDK y aceleración. Se instalaron herramientas fuera del repositorio. La prueba de Telegram con transporte simulado consultaba la lista antes de la recepción asíncrona. Tras reproducir la carrera, se esperó el evento hasta tres segundos conservando la aserción de una sola entrega. No se enviaron mensajes reales. El respaldo se comprueba por integridad y clonación, sin repetir la suite.

## Próxima acción exacta cuando el propietario reanude

1. Seguir [RECOVERY.md](RECOVERY.md), comprobar el delta en work y reproducir las dos pruebas específicas anteriores. **Crear `MainActivity.kt` en el paquete raíz y un ViewModel de sesión**, restaurar `EmpireApp.repo` fuera del hilo UI y representar carga, error, sesión, lectura y demo aislada. Conectar configuración inicial, validación de versión, cambio de servidor y cierre. Evitar exponer datos antes del desbloqueo.
2. Cerrar 7A. Comprobar Keystore y recuperación tras muerte del proceso en Android. Tratar corrupción, cambio de cuenta, 401, permisos, bloqueo biométrico opcional, protección de pantalla y privacidad. El validador actual admite versión ausente como 1 por compatibilidad. Verificar explícitamente el contrato y condicionar escrituras nuevas a sus capacidades. Conectar ciclo de vida, SSE en primer plano, reconexión con espera, refresco, marca de obsolescencia y limpieza. Probar respuesta parcial, más de cuatro páginas, reinicio de servidor y sustitución del libro.
3. Para dinero exigir confirmación, revisión vigente e identificador estable. Ante pérdida de acuse, reconciliar el pendiente con el servidor y el diario. No inventar una nueva referencia ni marcar éxito local. Resolver explícitamente pendientes antes de borrar sesión. Verificar integración con backend temporal y dos clientes. Comprobar lint, compilación y arranque real. Registrar resultados y commit.
4. 7B pendiente. Implementar vistas Compose de las 13 secciones, temas, pantalla grande, accesibilidad, filtros, detalle y cálculo, movimientos, comparación, preferencias, demo y pruebas funcionales. Ver apartados 9–19 del encargo.
5. 7C pendiente. Avisos Android, canales y permisos, WorkManager, FCM opcional, límites de HyperOS, rendimiento, suite integral, capturas reales y APK verificable o alternativa manual de CI. Entregar los documentos restantes de los apartados 27–28. Sin publicación comercial, sin iniciar fase 8.

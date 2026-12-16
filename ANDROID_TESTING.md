# Android 7A · pruebas reproducibles

Validación de código en [9aee167](https://github.com/wike-ceo/resale-empire/commit/9aee167d346da282c4040eb4924a947e4dca6be6) sobre el corte `fd5e5de`. Datos sintéticos, token efímero, un único emulador de laboratorio y servicios locales. No se usaron cuentas comerciales ni entregas reales. Las cifras no son mediciones de un Xiaomi.

## Comandos desde la raíz

Preparar Python 3.12, `dev.txt` con hashes, JDK 17 y SDK según [RECOVERY.md](RECOVERY.md). Disponer de keytool del JDK completo, adb y Build Tools 35 en PATH. En esta sesión se usó la instalación existente de Gradle 8.9 en lugar de redescargarla. En otro equipo se puede usar el wrapper incluido sustituyendo gradle por ./gradlew dentro de android y omitiendo el argumento gradle del laboratorio.

```bash
python -m unittest tests.test_mobile tests.test_panel tests.test_api tests.test_notifications
python -m tests.android_lab gradle
(cd android && gradle :app:assembleDebug :app:assembleDebugAndroidTest :app:lintDebug :app:assembleRelease)
apk=android/app/build/outputs/apk/debug/app-debug.apk
apksigner verify "$apk"
zipalign -c 4 "$apk"
aapt dump badging "$apk"
sha256sum "$apk"
```

El laboratorio crea FastAPI en un puerto libre de 127.0.0.1, SQLite temporal y dos portadores aleatorios. El proceso de pruebas solo recibe la ruta de un archivo efímero privado. Gradle tiene ese parámetro como entrada para no reutilizar otra ejecución. Eliminar variables de proveedores del entorno de pruebas. Si se ejecuta `testDebugUnitTest` sin laboratorio se omite la prueba de FastAPI real. La prueba TLS genera una identidad autofirmada desechable solo para su servidor de bucle local, sin alterar la confianza del cliente.

## Android real en emulación

Usar un único AVD desechable, limpio, sin bloqueo de pantalla, con animaciones desactivadas para las pruebas UI. Nunca usar un perfil con sesiones o datos personales. Se ejecutó AOSP x86_64 API 30, pantalla 720 × 1440, densidad 320, 2 GiB de RAM. Sin /dev/kvm. Se reutilizó el AVD en modo de solo lectura y aceleración por software. El primer arranque de ADB puede agotar su espera en estos hosts. Verificar por separado que el sistema completó el inicio.

```bash
adb -e shell getprop sys.boot_completed
adb -e install -r -t android/app/build/outputs/apk/debug/app-debug.apk
adb -e install -r -t android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
python -m tests.android_lab --device
adb -e reverse --list
```

El comando comprueba ro.kernel.qemu, crea un mapeo ADB inverso privado y temporal sin reemplazar otros y transfiere el acceso efímero por stdin a una ruta privada con run-as de la app debug. El ensayo lo elimina y el controlador retira el mapeo en finally. Si se interrumpe desde fuera, verificar `adb -e reverse --list`, quitar únicamente el puerto del ensayo mediante `adb -e reverse --remove tcp:PUERTO` y descartar el AVD de laboratorio. No exponer ese servicio en la red.

La primera ejecución cubre conexión, autenticación desde Android, lectura del catálogo sintético y cursor, ventana protegida, demo y vuelta al inicio, escritura y reapertura de Vault, manipulación del texto cifrado, intercambio de archivos y borrado de la clave. Tras retirar la conexión se fuerza el cierre del paquete y se ejecuta de nuevo PrivateOriginTest. Este proceso nuevo verifica restauración de sesión, datos y cursor, error de red sin avance y salida local. No contar esa repetición como otra clase de prueba.

## Regresión y resultados registrados

```bash
python -m unittest discover -v
python -m tests.browser
ruff check .
ruff format --check .
```

| Control | Resultado real |
|---|---|
| Selección Python | 44 correctas, incluidas en la suite completa |
| Suite Python | 180 correctas en 20,542 s. Las 176 de fase 6 y cuatro de tests/test_mobile.py, dos de ellas presentes ya en el corte |
| Web | Chromium 156.0.8078.79 correcto a 390 y 1280 px |
| JVM con origen local | 25 correctas, 0 omitidas. 11 ContractsTest previas, 6 SessionTest, 7 ViewModelTest, 1 TlsTest. Se comprobaron también permisos, caducidad, versiones, respuesta parcial, revocación, espera progresiva con reloj virtual, sesión obsoleta, privacidad, fallo de almacenamiento y rechazo de TLS no fiable |
| Android instrumentado | Tres métodos pasaron en la ejecución conectada (37,467 s) y una segunda ejecución del método de restauración pasó sin red (2,506 s). Antes también pasaron las dos pruebas de Compose y Vault independientes |
| APK debug | Instalado en emulador, firma debug y alineación válidas. 27.333.506 bytes, SHA-256 `7280845a00a0ae32ea4969a2b067e4a3a2e51c1bb3ce4196daabbaf7ce56dcf0`. El hash identifica esta compilación y depende de la clave local |
| Release | R8 y empaquetado sin firma correctos, 2.743.610 bytes. No instalado ni distribuido. Manifest y recurso compilado sin permiso de tráfico en claro. API mínima 28 y objetivo 35 en ambas variantes |
| Análisis | Android Lint debug sin errores, 9 avisos (7 de versiones disponibles, carpeta v26 redundante e icono reservado sin uso). Lint vital release pasó. Ruff correcto, 89 archivos formateados |

Incidencias resueltas: el AVD antiguo conservaba un bloqueo y se usó -read-only. El arranque frío de la primera compilación excedió am start -W. ActivityTaskManager registró la visualización después de 59,119 s de emulación y la posterior detención al reinstalar. El ensayo de Compose pasó. Se corrigieron los dos errores iniciales de Lint sobre includeSubdomains e indicador de tiempo y se retiró la actividad auxiliar que exportaba el manifiesto de prueba. Un ensayo de revocación con tiempo virtual dejó activo el recolector al terminar. Se interrumpió ese trabajador, se cerró el ciclo en el ensayo y se añadió la comprobación de pausa. La repetición pasó. Se corrigió el formato del generador de demo y se verificó en memoria sin sobrescribir el JSON.

No se ha medido el rendimiento físico. Pendientes el flujo biométrico con sensor y PIN reales, API 28/29 y 35 en dispositivo, restricciones de HyperOS, TLS positivo sobre VPN y accesibilidad manual. La comprobación de demo es de infraestructura. Las vistas comerciales y los avisos avanzados no forman parte de esta validación.

## Validación adicional de 7B

En android, ejecutar `gradle -PcommercialRender :app:testDebugUnitTest --tests '*RenderTest'` por separado. Esta opción añade Robolectric solo a la tarea de pruebas y requiere descargar sus artefactos de Maven Central en la primera ejecución. Usa Compose real y gráficos nativos en JVM sobre la muestra de la APK, sin credenciales. Produce PNG en `app/build/refined-renders`. Los recorridos cubren las trece secciones en 390 × 844 dp y 1024 × 768 dp con los dos temas. También se generan detalle, comparación, guía, niveles de presentación y una vista aislada de la opción de privacidad con texto al 130 %. La última usa un estado sintético del componente. Los PNG se dibujan desde la vista de Compose, sin pasar por el mecanismo de captura del sistema. No son mediciones de dispositivo. El laboratorio normal debe ejecutarse sin esa propiedad, desde la raíz con `python -m tests.android_lab gradle`.

En el emulador comprobar también `adb -e shell am get-started-user-state 0` y esperar RUNNING_UNLOCKED. Un dispositivo visible para ADB o un sys.boot_completed anterior a un reinicio de system_server no garantizan la disponibilidad del almacenamiento privado. No usar datos de producción.

En SessionTest.fastApiLoopback el contrato de prueba móvil se extiende tras el ajuste idempotente. Se marca un favorito, se consultan catálogo, observaciones y ventas, se marca leído el último aviso y se valida la lectura administrativa. Se envían las preferencias con digest y se comprueba un escenario de capital. Con SQLite temporal se registra una compra de 50 €, cambio a publicado, 1 € de gastos, venta de 65 € y devolución íntegra. Sobre 200 € de saldo previo quedan 149 € y cinco asientos contando el ajuste. Los cambios de estado no producen asientos. No ejecutar sobre una cuenta real.


### Comprobación pendiente en HyperOS

En un entorno de prueba sin datos privados, abrir Explorar demostración desde el acceso. Probar captura y vídeo del inicio, detalle, comparador y diálogo de ensayo. Cambiar tema, rotar, pasar a segundo plano y volver durante el recorrido. Comprobar el archivo guardado y la reproducción. Volver a conexión y confirmar que las credenciales quedan protegidas. Con una sesión de laboratorio, comprobar el bloqueo inicial, activar el permiso en Más → Configuración → Privacidad y salir a una pantalla comercial con importes visibles. Reabrir la app y repetir tras desbloquear. Confirmar la protección en Configuración, con importes ocultos, en formularios de movimiento y al revocar el permiso. No introducir secretos en la grabación. Registrar dispositivo y versión de sistema.

## Control de 7C

Desde la raíz, en entorno aislado con fixtures, ejecutar `python -m unittest discover -v`, `ruff check .`, `ruff format --check .`, `python -m tests.browser` y `python -m tests.android_lab gradle`. En android ejecutar por separado `gradle -PcommercialRender :app:testDebugUnitTest --tests '*RenderTest'` y `gradle :app:assembleDebug :app:assembleDebugAndroidTest :app:lintDebug :app:assembleRelease`. Los XML de cada ejecución de testDebugUnitTest sustituyen los de la anterior. Conservar sus resultados antes de cambiar de tarea. Para la variante Firebase de prueba usar un fichero externo ficticio según ANDROID_PERSONAL.md. Volver a compilar sin la propiedad antes de entregar el APK normal. Verificar paquete, firma y alineación con aapt, apksigner y zipalign.

NativeAlertsRenderTest usa Android simulado API 34. Comprueba el permiso, canales, visibilidad, test de demostración, un trabajo periódico único con red, etiquetas de notificación, navegación a un evento retenido y silencio en recuperaciones. BackgroundTest comprueba el contrato de registro con un proveedor ficticio y el mismo cursor frente a consumidores concurrentes y reinicio. tests/test_push.py no contacta a Google. Los recorridos no sustituyen el programador de un dispositivo físico.

Para validación manual posterior usar exclusivamente un libro de prueba. Verificar cada permiso concedido y denegado, la privacidad al bloquear, la retirada del aviso al marcar leído, la apertura tras desbloquear y la vuelta a la demo. Cortar la conexión, crear dos avisos distintos del mismo artículo en laboratorio, restablecer la red y comprobar una sola entrada por evento. Repetir después de reiniciar el teléfono y desbloquear. Medir tiempos y batería con y sin sincronización diferida. Si se autoriza Firebase, comprobar entrega de una señal sin datos, renovación y baja. Anotar los retrasos del sistema y diferenciar historial recuperado de aviso visible.

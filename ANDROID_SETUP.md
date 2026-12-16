# Android 7A · puesta en marcha

Esta versión sirve para validar la conexión y la recuperación de sesión. El negocio completo se administra desde el panel web. La aplicación Android todavía no dispone de las vistas de 7B ni de avisos de 7C.

## Compilar

Recuperar `work` según [RECOVERY.md](RECOVERY.md). Con JDK 17 y SDK Android 35 en el entorno, abrir el directorio `android` en Android Studio o ejecutar desde la raíz en Bash.

```bash
(cd android && ./gradlew :app:assembleDebug)
adb devices
adb install -r -t android/app/build/outputs/apk/debug/app-debug.apk
```

El APK `es.resale.empire.debug` es de laboratorio, versión 1.0, código 7, API 28 o superior. Las actualizaciones requieren la misma firma local. Si cambia de equipo y clave, conciliar el diario antes de desinstalar y reinstalar. `adb uninstall es.resale.empire.debug` elimina la sesión y la caché locales. No distribuyas un keystore. El artefacto release no tiene firma comercial.

## Conectar con datos temporales

1. Usar un dispositivo o emulador de pruebas. Para comprobar solo la lectura del asset pulsar **Comprobar demo aislada** sin introducir credenciales.
2. En un equipo propio autorizado, preparar la base efímera y el token del apartado 2 de RECOVERY. Arrancar `python -m empire` según esa receta. Evitar credenciales reales y conectores externos.
3. En una segunda terminal con un único dispositivo de laboratorio conectado por USB o AVD, ejecutar `adb reverse --no-rebind tcp:3000 tcp:3000`. El servidor permanece en loopback. En debug usar `http://127.0.0.1:3000`. Para el diseño de acceso con VPN consultar [ANDROID_SECURITY.md](ANDROID_SECURITY.md).
4. **Comprobar conexión** comprueba salud. Introducir el token temporal. Usar **Solo lectura de avisos** exclusivamente con el token de lectura. Pulsar **Validar e iniciar sesión**. Si falta la nueva API, confirmar que cliente y servidor proceden del mismo checkout actualizado de work.
5. Verificar el estado y la última sincronización. La ocultación de importes está activada al inicio. Configurar el bloqueo del dispositivo antes de activar la protección opcional. Cortar la conexión para comprobar el aviso de copia local y volver a conectar. **Actualizar ahora** intenta reabrir el canal SSE.
6. Cerrar sesión antes de cambiar de servidor. Si existe un pendiente, consultar el acuse y revisar el diario. Cerrar la instancia temporal y retirar el mapeo propio con `adb reverse --remove tcp:3000`. Ver [ANDROID_TESTING.md](ANDROID_TESTING.md) para el ensayo automatizado y los resultados.

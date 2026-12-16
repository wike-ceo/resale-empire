# Android 7A · seguridad y operación privada

El servidor mantiene un único operador y libro por proceso. No se habilita escucha pública. La APK de debug es para un dispositivo de laboratorio y datos desechables. No usar credenciales comerciales en una aplicación depurable. Un dispositivo desbloqueado, rooteado o administrado por terceros queda fuera de las garantías.

## Canales y credenciales

- La aplicación acepta un origen HTTPS con puerto opcional. Se rechazan usuario incluido en URL, ruta adicional, parámetros y fragmentos. Certificados y nombre de host se validan mediante Android y OkHttp con autoridades del sistema. No se admiten redirecciones ni credenciales en URL. Una excepción restringida a `127.0.0.1` se activa únicamente en debug, en validación Kotlin y XML. No abarca 10.0.2.2 ni direcciones LAN.
- Probar la dirección sin clave mediante `GET /health`. Antes de introducirla comprobar el dominio. Que un sitio responda no identifica al operador. Introducir la credencial con campo de contraseña. El formulario no usa preferencias ni SavedStateHandle para guardarla. No pegar secretos en ADB, líneas de comandos, registros o informes. Los mensajes de error omiten cuerpos remotos.
- `RESALE_TOKEN` administra y puede escribir. `RESALE_FEED_TOKEN` debe ser diferente y solo autoriza GET sobre notificaciones y eventos. El servidor declara el alcance y el cliente comprueba que coincida con la selección. Los dos reciben datos privados. El acceso limitado no permite consultar la caja, usar el diario ni marcar lectura. No existen permisos de escritura granulares ni revocación por dispositivo en el servidor actual.
- Cerrar sesión antes de cambiar de origen. Se borra la clave de la instalación y los archivos protegidos. Esto no revoca un portador ya copiado. Para rotarlo, reemplazar la variable secreta correspondiente en el servidor y reiniciar. Un 401 activo retira la credencial local y solicita una nueva del mismo libro. Ante pérdida del teléfono, rotar las credenciales inmediatamente. Un cliente desconectado no detecta revocaciones hasta intentar conectarse.

## Red doméstica y VPN

Para desarrollo usar un servidor temporal en loopback y `adb reverse` en un dispositivo de laboratorio, siguiendo [las pruebas](ANDROID_TESTING.md). Para una futura conexión privada, mantener FastAPI en `127.0.0.1:3000`, situar delante un proxy HTTPS accesible solo desde la LAN autorizada o la interfaz privada de la VPN y permitir en el cortafuegos únicamente esos clientes. Proteger la VPN con claves revocables por equipo y usar DNS privado y un certificado válido para el nombre utilizado. La VPN no reemplaza TLS.

El proxy debe limitar hosts externos, eliminar cabeceras reenviadas aportadas por terceros, usar `Host: 127.0.0.1:3000` hacia el servidor local y preservar Authorization, X-Resale-Book y las longitudes de los cuerpos. Mantener SSE sin almacenamiento intermedio ni caché y soportar pausas entre latidos. No registrar cabeceras de autenticación ni cuerpos. Conservar los controles de origen del panel web, que sigue siendo local. No publicar el backend en Internet ni abrir el router. Esta topología no se ha desplegado ni certificado.

## Dispositivo

- Vault usa AndroidKeyStore y AES-256/GCM con IV de 12 bytes generado por el proveedor, verificación de autenticidad y nombre del archivo como datos asociados. La clave no se exporta. No se exige StrongBox. El nivel físico depende del dispositivo. No registrar Snapshot, cuerpos, imágenes, credenciales o datos del inventario.
- Session, snapshot, feed y pending están bajo noBackupFilesDir. Se desactiva el backup y se excluyen datos en las reglas de extracción. DataStore conserva preferencias de interfaz. FLAG_SECURE limita capturas y vista de recientes. Solo MainActivity queda exportada sin permiso en los manifiestos combinados examinados y no consume órdenes, enlaces ni credenciales de intents. Los componentes AndroidX exportados requieren permisos del sistema.
- La ocultación está activada inicialmente y se recupera al salir. El bloqueo local es opcional, con autenticación al habilitar, modificar o deshabilitar. Puede actuar al salir, tras uno o cinco minutos. En arranque en frío se exige antes de restaurar si estaba configurado. BiometricPrompt admite biometría fuerte o credencial del sistema en API 30+. En API 28–29 se ofrece la confirmación de credencial del sistema como alternativa. El bloqueo protege la interfaz y la restauración, no exige una operación criptográfica biométrica por cada lectura de Keystore. No sustituye el bloqueo del teléfono.
- Ante corrupción, probar desbloqueo y reinicio. Si hace falta descartar la copia local, inspeccionar antes el diario del servidor por si hubiera asientos sin acuse. Si ya no es posible autenticar el dispositivo, restablecer las credenciales del servidor y los datos de la app después de conciliar. No copiar archivos cifrados de otra instalación. El borrado no garantiza sobrescritura física de memoria flash.

## Recuperación financiera

Usar la misma referencia y revisión para un mismo acto. No reenviar automáticamente al recuperar Internet. Consultar el acuse por el cuerpo original. Una respuesta negativa puede coincidir con una transacción aún en curso. Revisar el diario antes de descartar la referencia. Los controles móviles no admiten una segunda operación con otro ID mientras exista un pendiente. Ver [arquitectura](ANDROID_ARCHITECTURE.md) y [seguridad del servidor](SECURITY.md).

Pendientes externos: comprobación en Xiaomi/HyperOS, biometría física, validación de la topología privada HTTPS, políticas de fabricante y auditoría independiente. No hay FCM ni entrega Android en segundo plano en 7A.

## Refinamiento 7B · ventanas

El propietario observó bloqueo de capturas y grabación en la demo anterior pese a que Robolectric veía el flag retirado. No se conoce la causa exacta en HyperOS. DemoActivity es interna, opaca y nunca marca su ventana como segura. Solo usa el activo sintético, con repositorio sin transporte ni almacenamiento de cuenta. Sus diálogos permiten capturar. La ventana de acceso permanece protegida debajo.

WindowPolicy centraliza la decisión y la reaplica al recuperar foco. MainActivity protege por defecto el arranque, acceso, recuperación, pausa, bloqueo, lectura limitada, privacidad financiera, Configuración, pendientes y formularios de movimiento. Los diálogos privados siempre están protegidos. El permiso de captura solo se aplica al resto de vistas administrativas. Se guarda la huella de origen y libro en las preferencias y se retira al cerrar sesión. La app no puede anular políticas del sistema, del fabricante o de administración del dispositivo. Pendiente probar captura y vídeo físicos.

## 7C · Entrega privada

El propietario confirmó la grabación en la demostración refinada. La confirmación no incluye todas las pantallas sensibles ni notificaciones de HyperOS. Los avisos son locales al dispositivo con visibilidad secreta para Android. Los importes y el producto se omiten de forma predeterminada. Se exige además privacidad financiera desactivada y ausencia de bloqueo de la aplicación para mostrar detalles. Aplicar bloqueo u ocultación elimina avisos ya publicados. Android puede dar acceso a los avisos a otros servicios autorizados por el propietario. Mantén activada la ocultación si hay lectores de notificaciones.

El trabajo diferido solo se habilita voluntariamente. Puede leer la sesión cifrada después del desbloqueo del dispositivo aunque la interfaz mantenga su propio bloqueo. No la muestra ni autoriza movimientos. La sesión limitada no registra dispositivos ni modifica lecturas. El envío FCM opcional es una invalidación sin información de negocio. La recepción no acepta comandos. El servidor usa registros volátiles por instalación con expiración y los descarta al reiniciar. Nunca compartas credenciales de servicio o de sesión. El APK personal de la entrega no incorpora el SDK de Firebase. Revisa las condiciones y el almacenamiento gestionado por el SDK antes de elegir una compilación con él.

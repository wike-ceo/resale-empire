# Android nativo · arquitectura de 7A, 7B y 7C

El módulo `android/:app` es un cliente de una sola cuenta. FastAPI y SQLite son la autoridad de los datos. El teléfono mantiene una copia acotada para consulta. El rol de lectura mantiene la pantalla de conexión y diagnóstico. El administrador entra en Commerce y la demo usa la misma presentación con una fuente local independiente. Para las vistas de negocio consultar [contratos](ANDROID_HANDOFF.md) y [encargo 7B](PHASE_7_MASTER_PROMPT.md).

## Componentes

Rutas relativas a `android/app/src/main/java/es/resale/empire`. Kotlin 2.0.21, Compose BOM 2024.12.01, Material 3, JDK 17, AGP 8.7.3 y Gradle 8.9. Mínimo API 28, compile/target 35. Las dependencias se fijan en el módulo. No se añadió un framework alternativo, una BD comercial móvil ni un servicio residente.

| Archivo | Responsabilidad |
|---|---|
| EmpireApp.kt | Proporciona un Repository y Vault por proceso, preferencias DataStore sin credenciales y cargador de imágenes sin redirecciones ni caché de disco |
| MainActivity.kt | Entrada protegida, ciclo de vida, callback de red y composición de dependencias |
| DemoActivity.kt | Ventana interna para la muestra sintética con repositorio sin acceso al almacén privado ni cliente remoto |
| security/WindowPolicy.kt | Protección de ventanas y política de diálogos. Ver ANDROID_SECURITY.md |
| ui/SessionViewModel.kt | StateFlow de arranque, bloqueo, conexión, sesión, demo y recuperación. Lleva E/S fuera del hilo UI. Serializa acciones de interfaz y cancela el seguimiento fuera del primer plano |
| ui/SessionApp.kt | Pantalla Compose en español. Dirección, prueba de salud, credencial según alcance, privacidad, última copia, estado, resumen mínimo, verificación de acuse, caché y salida |
| security/DeviceGate.kt | BiometricPrompt y credencial del sistema. [Garantías y límites](ANDROID_SECURITY.md) |
| domain/Contracts.kt | Validación de campos indispensables, identificadores, enlaces, filtros y formato en euros. Previsualizaciones sin efectos contables |
| data/Remote.kt | Gateway sobre OkHttp, JSON, cancelación, límites y flujo SSE. Los errores se traducen sin mostrar cuerpos remotos |
| data/Vault.kt | Store cifrado, clave Android Keystore y escritura atómica por archivo. El almacén en memoria existe solo en pruebas |
| data/Repository.kt | Mutex, sesión y consultas por identidad, restauración, instantánea, cursor, caducidad y movimiento sin acuse |
| sync/ForegroundSync.kt | Un colector en primer plano, revisión SSE, drenaje incremental, recuperación y espera progresiva |

## Sesión y contrato

1. DataStore resuelve privacidad y tiempo de bloqueo. Si se exige desbloqueo en arranque, se pospone la restauración. Si falla el descifrado se presenta recuperación. La comprobación de demo local solo valida el origen sintético de los 13 registros desde assets. No usa token, red, caché de sesión ni libro.
2. La comprobación manual de `GET /health` sin Bearer requiere HTTP 200 y `ok=true`. No acredita permisos. El inicio consulta `GET /api/notifications?before=9223372036854775807` autenticado. Valida v1, `scope` (owner o feed), `book` de 32 hexadecimales, `high_water`, dirección y cursor de la página. Solicitar lectura con credencial administrativa se rechaza para no guardar una clave más potente que la elegida.
3. En administración se valida también `GET /api/dashboard`, incluido `mobile_version=1`. La revisión de capital y la del monitor son independientes. Las llamadas vinculadas llevan `X-Resale-Book`. El servidor rechaza otro libro con 412. La extensión SQLite `mobile_schema` v1 crea un identificador aleatorio persistente por libro. Es una defensa contra confusión accidental, no autentica al servidor. Clientes web previos sin esa cabecera siguen admitidos.
4. El repositorio persiste la sesión al final del inicio. Cada nuevo acceso asigna otro UUID local. El flujo activo se cancela antes de limpiar la copia o salir. Un 401 activo retira la credencial y el acceso a la copia, conserva lo necesario para la conciliación y permite renovar únicamente en el mismo servidor, libro y alcance. Para cambiar de servidor hay que salir explícitamente.
5. Se puede consultar el último saldo, estado del monitor y hasta tres avisos guardados al desactivar la ocultación. La copia se identifica como potencialmente desactualizada durante desconexiones, pausas, reconexiones o si supera dos minutos. Vaciar caché limpia el detalle, conserva cursor, sesión y pendientes y pausa la sincronización hasta el siguiente refresco o reentrada.

## Sincronización

El servidor emite una revisión al abrir SSE y después al cambiar. La revisión puede repetirse tras reinicio. Cada señal solicita avisos posteriores al cursor y una instantánea actual para administración. Solo el canal de avisos se transfiere incrementalmente. Para listado paginado existen `catalog` y `lookup`. No cargar todas las páginas comerciales en memoria.

El histórico inicial se recibe en orden descendente. El consumo posterior exige identificadores crecientes, permite huecos por retención y exige que el cursor coincida con el último elemento. Hay hasta cuatro páginas por llamada con pausa de 250 ms entre bloques si queda trabajo. Los avisos y el cursor comparten archivo. Si falla el procesamiento, el lote se vuelve a leer. Los consumidores futuros deberán ser idempotentes por libro e ID. El límite es 100 avisos y 512 KiB de elementos. La instantánea de más de 1.500.000 bytes se reduce en disco a capital y salud. La lectura no incluye automáticamente cambios retroactivos de avisos antiguos.

Al cerrar normalmente SSE se reabre tras un segundo. Ante E/S transitoria, HTTP 408, 429 o 5xx, el intervalo crece de 1 a 60 segundos. Una red recuperada permite reintentar antes. Certificado inválido, incompatibilidad, permisos o libro incorrecto no causan un bucle automático. El cliente no mantiene SSE en segundo plano. La entrega diferida se describe en el apartado de 7C.

## Operaciones y recuperación

No hay formularios de compraventa en 7A. Para 7B conservar `preview`, confirmación previa, UUID y revisión original. `submit` persiste primero el cuerpo. Los reintentos admiten solo la referencia pendiente y reutilizan el cuerpo guardado. El servidor usa transacción inmediata, unicidad de referencia y coincidencia de contenido antes de revisar el saldo. Si dos dispositivos usan referencias distintas sobre la misma revisión solo uno puede escribir. No hay deduplicación semántica de dos actos independientes con revisiones diferentes.

La respuesta de movimiento móvil requiere HTTP 200, libro y referencia coincidentes, saldo entero no negativo y revisión superior a la original. Una respuesta parcial o corte deja el pendiente. Un rechazo explícito por conflicto o validación no constituye éxito. `POST /api/movements/check` compara la petición íntegra con el asiento, sin insertarlo. Solo un booleano verdadero con libro y referencia correctos confirma. Ausencia en ese instante no demuestra rechazo ni autoriza reenvío. La pantalla permite consultar y revisar antes de borrar, nunca reenvía dinero automáticamente.

## Límites de consistencia

Los archivos locales son atómicos por separado. Una caída entre un cierre de sesión y el borrado completo puede exigir recuperación. Tras restaurar el servidor, un retroceso del máximo de avisos o de la revisión contable detiene la actualización. Copias de la misma BD conservan su identificador y podrían haber alcanzado de nuevo contadores antiguos. Revisar pendientes en el diario y volver a emparejar tras cualquier restauración. No ejecutar copias divergentes con las mismas credenciales.

## Composición comercial de 7B

Dentro de `ui/`, Commerce.kt asocia los cinco destinos a las trece páginas del panel. Más abre Notificaciones. A partir de 720 dp se usa barra lateral. SessionViewModel mantiene Explorer en memoria y lo reemplaza al cambiar de sesión, vaciar caché o bloquear. La navegación guarda nombres de página y desplazamiento, sin copiar el libro ni el portador en la ruta. Los formularios no enviados pueden perderse. La referencia de una solicitud enviada sí persiste cifrada en Repository.

Explore.kt combina la consulta paginada de catálogo con filtros sobre la copia local en ausencia de conexión. La comparación conserva las filas seleccionadas, no cotizaciones en directo. Finance.kt presenta el diario, el inventario y los movimientos. Insights.kt consume escenarios, horizontes y agrupaciones ya calculados. Hypothesis solo evalúa importes introducidos a modo de simulación. La demo ensaya cambios en memoria, no actualiza la base ni invoca servicios. Las imágenes externas requieren permiso durante la sesión y una URL admitida.


Presentation.kt unifica la jerarquía tipográfica y el análisis desplegable. La primera visita muestra el modo sencillo. DataStore conserva el nivel, la densidad de tarjetas, el tema y la omisión de la guía. Son preferencias de presentación compartidas en el dispositivo. El permiso de capturar tiene su propio ámbito y nunca se hereda de la demostración. Desde 880 dp Inicio combina balance y destacados en paralelo. Las tarjetas se adaptan al espacio y a la escala de texto. ProductArt.kt dibuja únicamente productos de ejemplo y respeta el consentimiento para fotos de origen autorizado en sesión privada.

## 7C · Sincronización de avisos

EmpireApp comparte un repositorio por proceso. WorkManager se inicializa bajo demanda con Configuration.Provider. Se programa trabajo periódico único con red disponible y espera exponencial. Si SSE está consumiendo el feed, la tarea evita una consulta paralela. En segundo plano solo se consulta el feed, hasta cuatro páginas por intento. Los fallos de red admiten hasta cuatro reintentos por ciclo. La sincronización diferida requiere activación, permiso y sesión. No abre SSE, no ejecuta predicciones ni reenvía movimientos.

Repository serializa la validación del libro, rol y secuencia, entrega los avisos y guarda la página con el cursor en el almacén cifrado. El historial inicial no genera avisos. Un mismo evento conserva etiqueta de sistema por sesión e identificador, con setOnlyAlertOnce. Hasta cuatro avisos elegibles se muestran individualmente. En una recuperación mayor se agrupa la página y se abre el historial. No se agrupa por producto. Las actualizaciones del mismo artículo tienen identificadores distintos. Si se interrumpe el proceso entre la entrega y la escritura del cursor, Android puede sustituir el aviso activo. No hay transacción atómica entre Android y el disco. No se garantiza entrega exactamente una vez tras descartar un aviso y perder el punto de control.

NativeAlerts usa canales del sistema, intents inmutables y referencias a eventos retenidos. Se valida la huella de la sesión antes de navegar. El producto se resuelve desde la copia autorizada o mediante lookup. Si falta se abre la sección. Nunca se aceptan operaciones o URLs de un intent. El rol de lectura dispone de historial local, sin marcar leído en el servidor. La prueba de demo abre exclusivamente DemoActivity.

La variante normal usa src/plain. Solo una compilación con firebaseConfig incluye src/firebase y WakeService. Se omiten datos comerciales en el mensaje push. El cliente no escribe el token en WorkManager, DataStore ni archivos. Los detalles del SDK opcional y la caducidad de registros se describen en ANDROID_PERSONAL.md. La caché de fotos queda en memoria, máximo 16 MiB. Se conserva el límite de cien avisos y 512 KiB, y el resumen alternativo para paneles superiores a 1 500 000 bytes.

## 8 · Resumen comercial compartido

El dashboard autenticado añade health.observation. Desk identifica el saldo de prueba y bloquea los formularios financieros. El servidor aplica la política independientemente del cliente. El campo opcional value.brief de las filas lleva explicación, gastos, carencias y comprobaciones por categoría desde market.brief. El teléfono conserva los datos previos cuando esos campos faltan. La entrega normal omite Firebase. Se validan los cuatro nombres de las propiedades públicas y una ubicación externa en la variante opcional.

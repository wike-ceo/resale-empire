# Seguridad de la aplicación local

## Límites de confianza

La aplicación está diseñada para un operador en un equipo de confianza. El navegador carga por defecto recursos propios. El operador puede abrir imágenes externas validadas. El formulario público no contiene datos. Se permite acceso anónimo a la portada, JavaScript, CSS y `GET /health`. La API, incluido `GET /api/events`, valida el portador en la cabecera Authorization antes de procesar entradas. Las peticiones mutantes necesitan la misma autenticación, tienen límite de 64 KiB y no admiten transferencia por partes. La configuración requiere JSON.

El token vive en el entorno del servidor y en memoria de la página. No se crean cookies, URL firmadas ni almacenamiento web. El botón Salir cancela las solicitudes de esa página. Para invalidar copias del token, cámbialo y reinicia. Usa un secreto aleatorio y exclusivo. No lo pongas en argumentos, Git, capturas, ficheros de anuncios ni consultas URL. No registres cabeceras ni cuerpos. Los fallos devuelven mensajes genéricos y el monitor registra categorías fijas. Los operadores con privilegios del sistema o acceso al daemon Docker pueden leer el entorno.

El servidor acepta Host local y comprueba Origin cuando está presente. No habilita CORS. La CSP restringe scripts, conexiones y estilos al mismo origen y bloquea marcos, formularios externos y objetos. Solo permite imágenes HTTPS de i.ebayimg.com y cdn.wallapop.com. El panel crea nodos DOM con texto plano y eventos separados. El modelo rechaza fotos fuera de los destinos y formatos permitidos, identificadores fuera de formato, URLs distintas de HTTPS en los hosts admitidos de Wallapop y eBay y rutas de anuncio ambiguas. La demo no descarga recursos de anuncios. Las notificaciones no pasan por shells. Telegram está desactivado por defecto. Su activación requiere configuración explícita del proceso.

El almacén usa consultas parametrizadas y transacciones por instantánea. Los archivos SQLite contienen datos en claro. Protege la carpeta, usa una copia de seguridad con el servidor detenido y no abras bases o rutas controladas por terceros. Las observaciones tienen retención configurable. Los asientos y ventas requieren una política de archivo propia. No expongas el puerto a una LAN o a Internet. Un uso remoto requiere revisar TLS, sesiones, rotación, límites de acceso y despliegue.

## Inspección de WallaMonitor

Referencia de yalerooo, [commit 6eadbeb](https://github.com/yalerooo/WallaMonitor/tree/6eadbeb8c29a4721e36ce4d00110bca50d1ea267). Se leyeron los archivos como texto, sin ejecutar código ni instaladores. El README declara MIT. No se encontró un archivo LICENSE o NOTICE independiente en ese árbol. Se aplicaron los conceptos de filtros sobre título y descripción, vistos, monitor periódico, difusión de eventos y notificación separada. No se copiaron fuentes, artefactos, configuraciones, automatizaciones ni recursos. Antes de importar código se debe confirmar el aviso de copyright y conservar el texto de licencia correspondiente.

| Evidencia en la referencia | Decisión local |
|---|---|
| `wallapop_monitor.py` usa comandos de escritorio en Windows y macOS | Alerta persistida en la aplicación y adaptador de texto sin ejecución de comandos |
| `web_app.py` admite orígenes, métodos y cabeceras con comodines | API privada de origen local con validación del token y SSE mediante fetch |
| `templates/index.html` genera HTML y eventos en atributos de tarjetas | DOM seguro, CSP y prueba con carga HTML hostil en Chromium |
| Compose deshabilita el perfil seccomp | Perfil predeterminado, usuario 10001, capacidades eliminadas, raíz de solo lectura y volumen para datos |
| Android admite tráfico en claro y WebView con JavaScript sin restricción de navegación en el manejador revisado | No se reutiliza el cliente ni se genera APK. Para retomarlo hacen falta HTTPS, autenticación, almacenamiento protegido, navegación restringida y pruebas de reconexión |

Los resultados corresponden a esta implementación local. No se parcheó el repositorio de terceros. Los hashes verifican identidad de artefactos y pip-audit contrasta avisos conocidos. Ninguna de estas comprobaciones certifica la ausencia de código malicioso. Si se detecta una fuga, detén el proceso, rota el secreto y comunica la incidencia por un canal privado sin adjuntar datos sensibles.

## Fase 1 · Operación, conectores y datos

- Usa un solo proceso por base. Las transacciones serializan movimientos con BEGIN IMMEDIATE. Envía una referencia única por operación y conserva la misma al reintentar. Una revisión obsoleta devuelve 409. Ninguna acción del panel ordena pagos.
- La demo usa su propia base predeterminada. No fuerces la misma ruta RESALE_DB para una prueba y una actividad comercial. Los campos de confirmación y procedencia aportados por un proveedor son declaraciones, no pruebas criptográficas. Comprueba los permisos, la exactitud y la cobertura antes de importar.
- Los enlaces salientes se abren por decisión del operador con aislamiento de ventana y sin enviar el referente. El servidor no sigue los enlaces. Los destinos externos controlan su propia navegación. Mantén precaución con ofertas sospechosas.
- Para Telegram, proporciona RESALE_BOT_TOKEN y RESALE_CHAT_ID desde el gestor de secretos. RESALE_TELEGRAM_ENABLED=1 habilita el transporte únicamente en el proceso. Desactiva Telegram en Ajustes si quieres pausar la cola sin cambiar credenciales. Las nuevas oportunidades pueden transmitir título, procedencia, margen y enlace al destino configurado. No se almacenan credenciales ni respuestas del proveedor en la cola. Verifica el destinatario antes de habilitar o cambiar el bot, especialmente si hay entregas pendientes. Ante una interrupción tras el envío puede haber entregas repetidas.
- No publiques la base ni las copias. La restauración comprueba integridad y referencias, no autenticidad. Usa solo archivos propios de confianza, preferiblemente en almacenamiento cifrado. El destino nuevo comienza con monitor detenido y entregas pendientes canceladas. Reducir la retención elimina observaciones al guardar.

## Fase 2 · Servicios externos y fotografías

- Configura únicamente las claves necesarias para el entorno en uso. Los valores se inyectan en el proceso. No se solicitan por el panel. Compose puede heredarlos y su salida de configuración puede exponerlos. Usa `docker compose config -q` para validar. Rota claves comprometidas en su proveedor y reinicia con las nuevas.
- El modo eBay predeterminado es off. OAuth usa credenciales de aplicación y un token temporal en memoria. Las llamadas van a hosts fijos por HTTPS, sin redirecciones ni proxies heredados. Al activarlo se transmiten términos de búsqueda, categorías y filtros de precio, incluidos los derivados del histórico si se permite descubrimiento. El operador debe comprobar la autorización y las condiciones de conservación y uso de los datos. No escribas información privada en búsquedas.
- La vista de foto requiere una acción del usuario. La solicitud del navegador revela su dirección de red al destino externo. La URL se valida con lista de dominios y extensiones admitidos. No se descarga desde el servidor local. Telegram puede recibir además la dirección de la imagen, valoración y motivos.
- El proveedor de IA está apagado por defecto. Activarlo puede transferir títulos y descripciones a OpenAI, incluida información personal si apareciera en el anuncio. Las imágenes requieren otra opción explícita. Usa solo contenido autorizado. Las instrucciones de los anuncios se tratan como datos y la respuesta estructurada no tiene herramientas ni capacidad para realizar operaciones. La extracción puede equivocarse incluso al seleccionar texto literal.
- Las reservas de consumo, términos de búsqueda y caché de análisis son datos locales sensibles. El periodo de retención de observaciones no borra el libro, las fichas, las ventas ni la caché. Los límites de API son por base y pueden retroceder al restaurar copias. Comprueba las cuotas con el proveedor antes de reanudar. Revisa [la guía](MONITORING.md) antes de activar integraciones.

## Fase 3 · Histórico, privacidad y validación

- La extensión analítica v1 se añade a la base v3. Haz una copia antes de actualizar y antes de importar históricos. Para volver a una versión anterior recupera la copia previa en una ruta nueva. Los ajustes nuevos pueden ser incompatibles con clientes antiguos.
- Las referencias de origen, los seguimientos y las ventas permanecen en SQLite en claro. Los identificadores de vendedor de eBay se transforman con SHA-256 antes de almacenar la ficha y se omiten de la respuesta del panel. Un hash estable puede correlacionarse o revertirse mediante diccionarios. Utiliza referencias seudónimas en archivos propios, evita nombres y protege copias y exportaciones.
- La retención de observaciones incluye el resumen de oferta diaria y el progreso de búsquedas inactivas. Los seguimientos para evaluación histórica tienen almacenamiento independiente y no caducan automáticamente. Define una política de custodia y eliminación compatible con la autorización de cada fuente.
- El comando de evaluación abre la base en modo de solo lectura y no necesita claves externas. La simulación se crea solo en una ruta nueva o temporal. No mezcles datos de prueba con actividad comercial.
- El panel presenta estimaciones sobre la muestra. Las recomendaciones no escriben en el libro contable. Las señales revisables no autorizan compras, pagos ni cambios de confianza. El operador conserva las decisiones comerciales. Documenta el origen de cada muestra y cualquier incidencia de cobertura.

## Revisión interna de fase 4

Ver INTERNAL_AUDIT_PHASE_4.md. Las copias contienen movimientos, motivos de decisiones y datos importados. Mantenerlas en almacenamiento privado, separadas por libro. Migrar sin procesos concurrentes. Los disparadores protegen frente a escrituras accidentales en la aplicación. Quien pueda cambiar el archivo SQLite puede alterar su contenido. Validar externamente la procedencia de ficheros y la custodia de copias.

## Fase 5 · Lectura de avisos

El token opcional RESALE_FEED_TOKEN debe ser distinto del principal. Da acceso al historial íntegro de notificaciones, incluidos costes de inventario. Asignarlo solo a un consumidor de confianza. No usarlo en URLs, registros o almacenamiento web. Para revocarlo, retirarlo del entorno y reiniciar. La opción de enviar inventario por Telegram viene desactivada y es independiente del acceso local al historial. Un bot habilitado puede recibir ejemplos sintéticos. Usar una base y un destino separados para validación. Evitar el reenvío de mensajes. Las copias restauradas conservan favoritos, configuraciones y avisos anteriores.

## Panel de fase 6

El token del propietario se mantiene en memoria de la pestaña. Tema y modo de presentación son las únicas preferencias persistentes del navegador. La consulta del diario, la bandeja del propietario, las etapas y los cambios de lectura requieren el token de administración. La lectura del canal no habilita estas rutas. Los filtros de oportunidad viajan en la URL de consulta. Evita registrar las consultas privadas en proxies. Los JSON exportados contienen información comercial y deben tratarse como archivos privados. La exportación excluye notas de incidentes y credenciales. Solicitar fotos externas revela una conexión al CDN autorizado. No habilitar accesos remotos o proveedores externos para reproducir los ensayos del panel.

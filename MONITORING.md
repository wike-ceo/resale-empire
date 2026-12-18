# Monitorización multiplataforma · Fase 3

## Qué funciona y cómo se verificó

| Componente | Alcance de la comprobación |
|---|---|
| Panel, SQLite v3, capital, reglas y planificación | Ejecución local con archivos y bases temporales. Conserva los ajustes de instalaciones anteriores. El mínimo inicial en la aplicación y las importaciones nuevas es 10 €. |
| Wallapop y eBay por archivo | Lectura paralela de exportaciones normalizadas con límites y validación por fuente. Ver [formatos](IMPORTS.md). Wallapop requiere que el operador actualice el archivo autorizado. |
| eBay Browse | Cliente OAuth y búsqueda oficial de solo lectura en EBAY_ES. Solicitudes de sandbox y producción comprobadas mediante httpx.MockTransport. No se conectaron cuentas. |
| Análisis | Reglas locales siempre disponibles. Adaptador de OpenAI, extracción, consentimiento de imagen, caché y reservas comprobados con respuestas simuladas. |
| Alertas | Generación local y cola SQLite operativas. Las pruebas sustituyen el transporte de Telegram. No se enviaron mensajes externos. |

Una prueba con resultados controlados comprueba el procedimiento. La precisión de las recomendaciones y el rendimiento continuo con tráfico real siguen pendientes de medición. La aplicación nunca compra productos.

## Primera sesión

1. Sigue la [instalación](README.md) y pulsa **Consultar ahora**. En **Seguimiento y descubrimiento** revisa origen, consultas, última duración, resultados, fallos y candidatos. La demo simula el mercado.
2. En **Ajustes** añade una búsqueda por producto, categoría o ID de categoría eBay. Elige plataforma y frecuencia. Admite hasta 40 búsquedas manuales. Puedes combinar palabras con categoría. El selector en **Anuncios** filtra los resultados locales y **Más recientes** ordena por fecha de publicación.
3. En **Límites por categoría** ajusta mínimo, máximo, tope por operación, beneficio y ROI. Las celdas vacías heredan el valor general. El rango de cabecera es el general. La valoración aplica la regla de la categoría de cada ficha, el mayor de envío previsto y tarifa recibida, y los demás costes. La modificación de caja despierta el monitor y actualiza la evaluación sin reiniciar.
4. **Iniciar monitor** guarda la intención de funcionamiento y consulta en segundo plano. Puedes cerrar la página. **Detener monitor** persiste la pausa. El proceso debe permanecer activo. Compose usa un volumen y la política `unless-stopped` cuando el motor Docker está en marcha. Utiliza un solo proceso por base.
5. Los archivos se comparten entre búsquedas y se leen una vez por ciclo. Cada búsqueda registra coincidencias a su propio intervalo. Los filtros comerciales generales siguen determinando las alertas sobre el conjunto recibido. El selector de búsqueda solo cambia la vista. Los intervalos son mínimos y dependen de la duración del ciclo, la cuota y la disponibilidad de la fuente.

## eBay Browse API opcional

Usa un gestor de secretos para inyectar **solo** las variables del entorno elegido. Mantén fuera del repositorio los identificadores y secretos. Cada cambio de modo o credenciales requiere reiniciar el servidor. Configurar el modo sin las claves correspondientes impide el arranque.

| RESALE_EBAY_MODE | Variables adicionales | Base predeterminada |
|---|---|---|
| off o sin definir | Ninguna | data/empire.sqlite3 en demo o data/market.sqlite3 con exportaciones |
| sandbox | RESALE_EBAY_SANDBOX_ID y RESALE_EBAY_SANDBOX_SECRET | data/sandbox.sqlite3 |
| production | RESALE_EBAY_PRODUCTION_ID y RESALE_EBAY_PRODUCTION_SECRET | data/market.sqlite3 |

Los ID y secretos son Client ID y Client Secret del entorno correspondiente de eBay Developers. Para producción comprueba antes los permisos de Buy APIs, condiciones de tratamiento y cuota concedida. Mantén el sandbox separado de las exportaciones reales. Si defines RESALE_DB sustituye la ruta predeterminada. El sandbox etiqueta sus anuncios, omite enlaces comerciales y carece de ventas observadas. Evita reutilizar bases entre entornos, incluidas las copias con la intención de arranque activa.

- El cliente obtiene un token de aplicación mediante client credentials. Lo conserva en memoria hasta poco antes de su caducidad y lo invalida tras un 401. Solo consulta los hosts oficiales. La búsqueda usa precio fijo en EUR, orden de publicación y páginas de hasta 50 resultados. La descripción abreviada y el contador de seguidores son opcionales. eBay requiere permiso específico para `watchCount`.
- El término se envía en `q`. El ID numérico se envía en `category_ids`. Usa un ID de la taxonomía española para restringir la consulta remota. Las categorías de primer nivel requieren además un término. Sin ID se usa la categoría como texto cuando falta el producto. La coincidencia local exige la categoría normalizada si se indicó. El precio se recalcula al programar cada petición. Si falta efectivo continúa el estudio del mercado con los límites de precio de la configuración y se bloquean las compras inasumibles.
- Se ejecuta como máximo una búsqueda Browse por ciclo. Por defecto transcurren al menos 120 segundos entre intentos y se permiten 1.000 solicitudes en 24 horas por base. El panel admite de 20 a 86.400 segundos y de 1 a 5.000 búsquedas. Ajusta la cuota a la concedida y considera otros usos de la misma clave. El límite local no incluye la obtención de tokens. Consultar a mano y reiniciar respetan las reservas ya registradas.
- Cada conector tiene un plazo de 15 segundos. El siguiente ciclo vuelve a intentarlo. Browse respeta además la espera de servicio, la de autorización y Retry-After de un 429. Un fallo conserva los datos previos de esa fuente. Las demás pueden avanzar. Las métricas se guardan por conector. No se siguen enlaces de paginación.
- Los avisos, errores, identificadores repetidos y respuestas inválidas se aíslan. Las ventanas recortadas o con un total aproximado distinto de las filas recibidas solo aportan observaciones presentes. Tras una respuesta completa, una ausencia pasa a desconocida cuando ninguna otra búsqueda cubre el anuncio. Tras 24 horas sin reconfirmación una ficha Browse queda fuera del análisis activo, salvo referencias conservadas por inventario. No puede alertar. Se mantiene la ficha archivada y se puede consultar el historial por ID. Ninguna ausencia acredita una venta.
- Para un mismo ID de eBay prevalece la versión más reciente entre CSV y Browse. Las ventas explícitas siguen sujetas a verificación. Para varios ID se usa `shared_ref` o coincidencia exacta de URL de imagen, título y descripción normalizados con descripción de al menos 40 caracteres, dentro del mismo origen. Se conserva la ficha de menor precio como representante de la oferta activa. Las imágenes de catálogo reutilizadas pueden producir falsos positivos. No se deduplican por similitud de título.

Referencias del proveedor consultadas para la implementación
- [Browse search](https://developer.ebay.com/api-docs/buy/browse/resources/item_summary/methods/search)
- [OpenAPI Browse 1.20.4](https://developer.ebay.com/api-docs/master/buy/browse/openapi/3/buy_browse_v1_oas3.json)
- [OAuth de aplicación](https://developer.ebay.com/api-docs/static/oauth-client-credentials-grant.html)
- [Límites por API](https://developer.ebay.com/develop/get-started/api-call-limits)

## Paginación y prioridad adaptativa

Cada turno Browse reserva y solicita **una página** con limit 50 y offset múltiplo de 50. El ajuste de páginas admite de 1 a 200, con cuatro por defecto y un techo de 10.000 resultados por recorrido. El servidor calcula los offsets localmente. La presencia de next o una página llena con más filas declaradas programa la siguiente página para otro turno de la búsqueda. Nunca se abre una URL de paginación recibida. Se mantienen los límites de frecuencia y cuota incluso en recorridos largos.

La posición se confirma en la misma transacción que los anuncios. Un fallo conserva la posición del último éxito. Al cambiar el rango de precios efectivo, el entorno o el límite que deja fuera la página pendiente se vuelve al inicio. También se reinicia después de 24 horas, al llegar al tope o al encontrar una página sin nuevos identificadores. Una búsqueda que desaparece de la planificación puede quedar interrumpida. El control **Seguimiento y descubrimiento** muestra los últimos 100 recorridos por búsqueda con el total aproximado, los ID únicos y las señales de recorte. Una página corta inconsistente permanece parcial. Las páginas posteriores o con recortes nunca se utilizan para inferir ausencias.

La proporción de ID únicos sobre el total aproximado describe ese recorrido. Los resultados pueden cambiar entre peticiones, incluidos desplazamientos por nuevas publicaciones. Ni siquiera una proporción del 100 % acredita exhaustividad. El panel presenta por separado el rendimiento histórico por consulta y el último conjunto de resultados.

Dentro del grupo de turnos correspondiente tienen prioridad las búsquedas que más intervalos llevan esperando. Una búsqueda nueva parte con cuatro intervalos. La bonificación suma hasta un punto por cada factor de demanda, ROI, frecuencia de alertas nuevas y cobertura pendiente. La demanda se satura en diez ventas comparables, el ROI en 50 %, la frecuencia en una alerta por ciclo y la cobertura en un punto por cursor pendiente o medio punto por recorte al límite. Los valores de demanda y ROI corresponden al máximo de la última página. La espera crece sin un tope de bonificación. Las búsquedas que aún no cumplen su intervalo quedan excluidas.

## Descubrimiento y señales

El panel permite desactivar el descubrimiento, limitar el número de candidatos locales de 1 a 20 y asignar una cuota experimental del 0 al 100 %. Por defecto se eligen hasta seis candidatos y se reserva un 20 % de los turnos de Browse. Cuando ambas clases tienen trabajo se reparte por turnos y se aplica prioridad adaptativa dentro del grupo. Se presta capacidad ociosa al otro grupo. Un 0 % excluye las búsquedas experimentales de Browse.

Al empezar sin datos, el planificador puede explorar consolas, herramientas, LEGO, videojuegos, móviles y electrónica. Son términos de exploración, sin ventas ni rentabilidad atribuidas. Un histórico de tres ventas verificadas en los últimos 90 días puede originar una búsqueda experimental aunque se desconozcan el coste y la oferta actual. Las búsquedas derivadas se regeneran con la evidencia disponible. Desactivar el descubrimiento deja las búsquedas manuales.

La puntuación de candidatos activos pondera hasta 20 puntos por ventas, 15 por demanda frente a oferta, 20 por margen, 15 por rotación, 10 por estabilidad, 10 por riesgo y 10 por capacidad de compra. Se excluyen riesgos explícitos. Para consolidar se exige una oportunidad elegible, tres ventas o más, confianza suficiente y al menos 60 puntos. El origen controla el grupo de comparables y los candidatos que se pueden enviar a Browse. Las medidas comerciales de la demo son simuladas.

Las comparaciones separan estado del producto, versión, accesorios, garantía y desperfectos declarados. Los campos ausentes permanecen desconocidos. Las sugerencias de extracción no cambian la identidad verificada. La velocidad de favoritos se expresa por día con tres observaciones distintas o más, separadas por al menos una hora entre extremos, sobre las últimas 1.000 con dato. El contador y su variación no acreditan ventas ni rentabilidad.

Las alertas nuevas conservan la valoración al detectarse, razones, riesgos, confianza, plazo, antigüedad y prioridad. Incluyen enlace y foto si existen. En el panel se carga la foto al pulsar el botón. Telegram recibe texto con la URL de la foto. En la etiqueta histórica de la oportunidad, la prioridad alta requiere al menos 80 puntos y un anuncio de hasta dos horas. La media requiere 65 puntos. Una oportunidad de compra solo se repite al mejorar el mínimo anterior. Los favoritos también pueden informar de subidas y cambios de disponibilidad. El envío se revalida contra el saldo y la ficha actuales.

## Análisis externo opcional

Las reglas extraen indicios locales sin clave. Para usar OpenAI configura RESALE_OPENAI_KEY en el proceso, selecciona OpenAI y fija un presupuesto mensual positivo, una reserva por consulta y un límite diario. Para parar las llamadas elige **Solo reglas** o establece presupuesto cero. La opción de foto habilita por separado el envío de su URL para revisar la legibilidad. El operador debe tener autorización para transferir los datos. No hay reconocimiento fotográfico de autenticidad.

La interfaz Provider acepta analizadores sustituibles. El adaptador incluido usa gpt-4o-mini con respuesta estructurada y salida máxima de 300 tokens. Se consultan fichas disponibles de precio confirmado cuando falta información relevante o se ha solicitado revisar una foto. El texto enviado se limita al título y la descripción. Los fragmentos devueltos deben estar presentes literalmente. Las sugerencias se muestran para revisión. Una alerta de riesgo puede reducir la confianza. La IA no acredita ventas, precios, modelos ni rentabilidad.

La huella incluye origen, título, descripción y la URL cuando se autoriza. Las respuestas válidas se almacenan en SQLite. Hay un máximo de dos llamadas por ciclo y una por huella y hora, con límites adicionales por 24 horas y mes UTC. Cada intento reserva el importe configurado antes de llamar, incluso si falla. La reserva inicial de 0,05 € es una decisión de control local. **El importe reservado no mide la factura**. Configura límites de gasto en el proveedor. El panel muestra reservas, llamadas, errores y tokens declarados del mes, además de aciertos acumulados de caché. Los fallos dejan operativas las reglas.

La fase 4 añade comparaciones de mercados por origen, cuota experimental y análisis de cartera. La distribución de capacidad que muestra el panel es orientativa. Fleet decide las consultas reales dentro de la cuota. El monitor revalida la configuración antes de reservar cada nueva llamada de IA.

## Operación continua de fase 5

Una instalación usa una instancia de Uvicorn y un volumen SQLite persistente. Arranca en pausa en una base nueva. **Iniciar monitor** persiste la intención de funcionamiento. Cerrar el navegador permite que el servidor siga activo. **Detener monitor** interrumpe la adquisición. El trabajador de avisos e inventario continúa mientras viva el proceso. Desactiva Telegram en el panel para pausar el canal. Para apagarlo completamente detén el proceso. La política de Compose `unless-stopped` requiere que el host, Docker y su volumen estén disponibles. La comprobación de salud por sí sola no reinicia un contenedor bloqueado.

En el panel, consulta **Notificaciones y favoritos** y **Seguimiento y descubrimiento**. La señal interna se escribe cada 30 segundos y se considera antigua a los 90. El último ciclo, último éxito, fallos acumulados y antigüedad de la cola se conservan. Se marca un conector sin actividad reciente al superar tres intervalos o 90 segundos, el mayor de ambos. Contrasta este aviso con las pausas de proveedor, la programación por búsqueda y la cuota, especialmente con Browse. No equivale por sí solo a una avería. Los datos del último registro de un favorito pueden haber caducado. Verifica siempre la ficha original.

### Reglas de aviso

- Las nuevas oportunidades conservan la evidencia y se notifican una vez por mínimo mejorado. Un nuevo mínimo y un cambio de precio de la misma oportunidad comparten evento. La consulta de **Seguir anuncio** guarda el ID del anuncio. Informa de cambios de disponibilidad y de precio si la fuente vuelve a observarlo. No obliga al proveedor a incluirlo en otra página.
- Los cambios de mercado comparan el cuartil inferior por identidad y origen con la última referencia registrada. Requieren al menos tres comparables y estabilidad de 50 o más. El umbral inicial es 15 %. El inventario compara ese cuartil con el de la predicción vinculada, independientemente de la estrategia elegida. El aviso por inmovilización se activa tras 30 días por defecto, incluso sin nueva consulta. Los cruces similares se limitan por tiempo y estado. Pueden omitirse oscilaciones durante la pausa.
- Las fichas se ordenan para entrega sumando hasta 20 puntos de urgencia, 25 de ROI, 20 de demanda, 25 de confianza y 10 por seguimiento. El inventario depreciado recibe 95, la antigüedad 80 y el mercado 55. Son pesos heurísticos. En el historial se muestra la situación al detectar. Antes del envío se revalida la oportunidad con el saldo y la valoración actuales. El aviso de un favorito es informativo y puede indicar un precio fuera del presupuesto.
- El silencio se expresa en horas UTC con inicio incluido y fin excluido. Por ejemplo 22 y 6 incluye medianoche. Dos valores iguales desactivan el silencio. Solo los avisos que alcanzan el umbral crítico pueden saltarlo si se habilita expresamente. Se mantienen los topes de proveedor y el máximo de intentos en ventana móvil de una hora. Configuración inicial de 20 intentos por hora y 30 minutos de pausa por señal secundaria repetida.
- El panel registra las oportunidades incluso con el canal apagado. Para Telegram se requieren `RESALE_TELEGRAM_ENABLED=1`, `RESALE_BOT_TOKEN`, `RESALE_CHAT_ID`, transporte activo y el tipo de aviso habilitado. Los costes y avisos de inventario se quedan en local salvo permiso específico. Las claves no se guardan en la base. Una aceptación de Telegram y su eventual identificador de mensaje no prueban lectura. Un fallo entre aceptación remota y confirmación de SQLite puede duplicar un mensaje. Se conservan los estados terminales. Las entregas en vuelo pueden completarse después de un cambio de configuración.
- Una copia restaurada queda detenida y se cancelan los envíos pendientes y suspendidos. Antes de reanudar, verifica configuración, volumen, reloj UTC y que no existe otro proceso sobre el mismo libro. La retención elimina alertas secundarias vencidas sin entregas pendientes. Se conservan movimientos, oportunidades y predicciones originales. Vigilar espacio y custodia de las copias.

### Contrato para un cliente de solo lectura

Un cliente futuro puede usar la cabecera Authorization con el esquema Bearer y una clave `RESALE_FEED_TOKEN` de 32 a 128 caracteres base64url, distinta del token de administración. Solo permite GET en las dos rutas siguientes. Mantener el servicio en bucle local. No exponer el puerto a Internet. Para uso en otro dispositivo habría que diseñar un canal protegido y autorizar el destino.

1. GET /api/notifications?after=0&size=30 devuelve version 1, items, cursor y more. Cada aviso contiene id, stamp en segundos UTC, kind, prioridad, cuerpo, estado de transporte y recibo si existe. Guardar cursor después de procesar el lote, deduplicar por libro e id, repetir mientras more sea verdadero. Los identificadores pueden tener huecos por retención. Para revisar el pasado usar before con el primer identificador de la página más antigua visible, en orden descendente. No mezclar ambos sentidos. Tamaño de 1 a 100.
2. GET /api/events anuncia revisiones SSE. Conectar, leer desde el cursor y repetir tras cada señal o reconexión. La revisión de pantalla es volátil. El cursor de historial persiste. Para consultar cambios de entrega de avisos antiguos, volver a leer su página. Tras restaurar otra base, reiniciar el cursor. Sin cliente Android nativo, FCM ni permisos de dispositivo en esta entrega.

## Panel de fase 6

**Estado del sistema** muestra las últimas señales disponibles, el intervalo, la próxima ejecución programada, los conectores, el consumo y la cola. **Notificaciones** utiliza el historial persistente y permite agrupar y marcar localmente eventos como leídos. El estado de lectura es común al libro y no modifica las entregas. Un evento SSE solicita una nueva lectura. Tras una reconexión el panel también actualiza si la revisión coincide con la anterior. La credencial de lectura conserva sus dos rutas. Consultar [contratos móviles](ANDROID_HANDOFF.md) y [validación](PHASE_6_REPORT.md).

# Contratos del panel y Android personal

**Actualización posterior** · Infraestructura 7A cerrada. Ver [arquitectura](ANDROID_ARCHITECTURE.md), [estado y próxima tarea](PHASE_7_PROGRESS.md) y [seguridad](ANDROID_SECURITY.md). El dashboard completo añade mobile_version y settings_digest. PUT /api/settings admite expected opcional con el digest anterior y responde 409 ante conflicto. El filtro unreviewed y las etapas adicionales figuran en empire/panel.py. El acceso remoto público sigue fuera del alcance.

Documento de referencia de fase 6. Al cerrar esa fase el cliente nativo y el acceso remoto estaban pendientes de autorización. El servidor actual funciona en bucle local con un único libro y operador. No habilitar el puerto en Internet ni reutilizar el token de administración como clave distribuida.

## Transporte e identidad

- Las API privadas esperan la cabecera `Authorization: Bearer <token>`. El token del propietario vive en `RESALE_TOKEN`, con 32 a 128 caracteres base64url. `RESALE_FEED_TOKEN` es opcional, distinto y limitado a dos lecturas del canal de avisos.
- Usar JSON con longitud explícita y un máximo de 65536 bytes para cuerpos. Los cambios con JSON requieren `Content-Type: application/json`. Inicio, pausa y consulta aceptan POST vacío con longitud cero. No enviar secretos en parámetros de URL, enlaces, copias, informes ni registros.
- Un 401 invalida la sesión. Un 403 requiere revisar el origen. Ante 409, releer el libro o la entidad antes de repetir. Un 413, 415 o 422 requiere corregir tamaño, formato o valores. Un 429 indica ocupación o límite. Aplicar espera acotada con dispersión para lecturas transitorias.
- El servidor protege el navegador con comprobaciones de origen, CSP, no-store y no-referrer. Antes de admitir teléfonos remotos habrá que autorizar y diseñar TLS, emparejamiento, permisos por operación, rotación y revocación. Proteger futuras claves con Android Keystore y excluirlas de las copias. Evitar exponer importes y detalles de inventario en la pantalla bloqueada.

## API con permisos de propietario

| Método y ruta | Datos y comportamiento |
|---|---|
| GET /api/dashboard | Instantánea de salud, configuración, caja, límites, resumen, inventario, ofertas, avisos, mercados y modelos. Paginación `page`, `size` de 1 a 100 y páginas `stock_page`, `alert_page`, `catalog_page` |
| GET /api/dashboard?rows_only=true | Solo `rows`, `total` y `health`. Usar el filtro JSON codificado en `filters` y orden, modo o búsqueda. Recargar el conjunto si cambia la revisión del monitor |
| GET /api/history/{key} y /api/sales/{key} | Observaciones y ventas comparables por separado, con página y tamaño |
| POST /api/statement | Lectura del diario. Fechas ISO `start` y `end` inclusivas UTC, `term`, `category`, `platform`, `kind`, `result`, `page`, `size` hasta 500 y corte `through` |
| POST /api/movements | `request_id`, `revision` contable y `action` discriminada. Confirmar previamente el efecto en caja |
| PUT /api/stock-stage | `item`, `stage`, `revision` contable, `previous` igual al último `step_id`. La venta y la devolución requieren movimiento |
| PUT /api/favorites | `item` y `enabled` booleano |
| POST /api/inbox | Lectura de hasta 24 avisos con `kind`, `text`, `item`, `status`, `level`, `unread`, `before`. Continuar desde el último id si hay `more` |
| PUT /api/read | `event` y `read` para alternar lectura. `through` marca todos hasta el corte, incluidos los que no estén visibles |
| POST /api/decisions | Referencia de predicción, decisión anterior, identificador de solicitud, motivo y acción |
| POST /api/capital | `amount` en céntimos para comparar saldo hipotético con los niveles de referencia |
| POST /api/simulate | Cronología Replay o `events`, `config`, `compare` y corte `as_of` con zona. El libro virtual es independiente |
| POST /api/models | Evaluación, activación y restauración personal con versión, revisión y motivo |
| GET /api/performance?data_scope=simulation | Declaraciones por ámbito. También sandbox, external y personal. Las rutas de laboratorio se documentan en el código de `empire/web.py` |
| PUT /api/settings | Configuración completa validada. Los secretos se configuran en servidor |
| POST /api/start, /api/stop, /api/scan | Intención persistente de ejecución y consulta manual |

Cada fila de oferta une `item` y `value`. La identidad del anuncio es `external_id`. El origen distingue observado, sintético y sandbox. Las ventas se confirman con evidencia, nunca por desaparición. Dinero en céntimos EUR salvo ratios y métricas derivadas. El ROI de oferta ya está en porcentaje, el de hipótesis `realized_roi` es fracción. Las probabilidades y los límites son fracciones entre cero y uno. Los importes de contabilidad son enteros y los ajustes de caja quedan fuera del beneficio. Las fechas comerciales ISO incluyen zona. Los avisos usan segundos Unix. Modelar nulos como ausencia de evidencia.

### Ejemplo de lectura del diario

```json
{"page":1,"size":30,"kind":"sell","result":"gain"}
```

Para continuar, copiar `through` de la primera respuesta y mantener los filtros. La serie de saldos representa el libro al término de las fechas seleccionadas, no la suma aislada del subconjunto filtrado. Para el gráfico general utilizar solo el rango temporal.

### Operaciones y recuperación

Mostrar saldo anterior y posterior antes de enviar. Generar un identificador nuevo por intención de registro y conservar cuerpo, identificador y revisión ante pérdida de respuesta. Repetir solo el mismo cuerpo para la misma intención. Tras conflicto reconciliar con la última revisión del libro. Precios, compras y devoluciones requieren confirmación explícita. Los cambios de etapa no afectan a caja. Los resultados del laboratorio no actualizan inventario ni recomendaciones personales.

### Vinculación del cliente 7A

GET /api/notifications añade book, scope y high_water. El cliente asociado envía X-Resale-Book. HTTP 412 indica un libro diferente. POST /api/movements con esta cabecera responde con book y request_id además del saldo. POST /api/movements/check requiere privilegios de administración y el mismo cuerpo del movimiento. Devuelve book, request_id y committed, sin modificar caja. La ausencia de acuse no autoriza a duplicar el movimiento. Las apps anteriores sin cabecera mantienen el contrato del libro.

## Canal de solo lectura

1. Abrir GET /api/events con Bearer. Cada trama SSE con `data` indica una revisión volátil. La conexión del servidor rota aproximadamente cada minuto. El número puede repetirse tras reiniciar.
2. Al conectar, recibir una señal o reconectar, consultar GET /api/notifications?after=0&size=30 desde el cursor local. La respuesta v1 contiene `items`, `more` y `cursor`. Deduplicar por libro e id y persistir el cursor solo después de procesar el lote. Continuar mientras haya páginas. No mezclar `before` y `after`. Revisar páginas previas para cambios de entrega.
3. Separar registro de aviso, aceptación por el transporte, recibo y lectura local. El token de lectura no autoriza marcar como leído. Los huecos por retención son posibles. Al sustituir o restaurar el libro, reiniciar el cursor.
4. En 7C, la tarea de WorkManager consume el mismo cursor. Una señal de FCM opcional pide recuperar el feed. No sustituye a la API autenticada ni garantiza inmediatez.

La referencia de interacción comprende inicio, exploración, comparación de hasta cuatro anuncios, seguimiento, avisos, libro, inventario, modelos, simulación y diagnóstico. Reutilizar [la identidad visual](DESIGN_SYSTEM.md), confirmar el comportamiento con TalkBack y verificar la procedencia de cada dato. Revisar [operación continua](MONITORING.md), [importaciones](IMPORTS.md) y [pruebas de contrato](tests/test_panel.py) antes de diseñar el cliente.

## Implementación 7B

Los nombres de las páginas se conservan en Page y su agrupación en Commerce.kt. La consulta de catálogo utiliza páginas de 24 y antigüedad en horas. Historial, comparables y escenarios de capital devuelven matrices JSON. Los avisos administrativos usan inbox para consultar seen y read para cambiarlo. El canal de lectura no llama a estas rutas. Los gastos y comisiones se registran antes de cerrar una venta. Una devolución requiere el importe íntegro de la venta vigente. No existe un asiento autónomo para marcar pérdidas.

## Uso del refinamiento 7B

En la pantalla de acceso, Explorar demostración abre los 13 anuncios sintéticos sin servidor. La guía se puede omitir en Inicio y reabrir en Más → Configuración. El modo sencillo permite desplegar el análisis de cada ficha. El avanzado presenta la evidencia desde el principio. En ambos se puede comparar hasta cuatro anuncios o reducir la altura de las tarjetas. Los costes reales se registran desde Inventario antes de cerrar una venta. Las previsiones sin evidencia suficiente quedan sin datos.

En una sesión comercial, el permiso de capturar se encuentra en Más → Configuración → Privacidad. Empieza desactivado. Al salir de Configuración se aplica sin reiniciar, siempre que los datos financieros estén visibles y no haya una operación protegida. Al cerrar sesión se revoca. Para probarlo en HyperOS seguir [la guía de pruebas](ANDROID_TESTING.md).

## Extensiones de 7C

- GET /api/notifications mantiene versión 1 y añade monitor_issue, seen y critical. Los nuevos eventos de producto incluyen category. Un elemento sin ese dato no satisface un filtro local de categoría. Las preferencias de notificación del teléfono no cambian la política de selección del servidor.
- POST /api/stock-page admite term, mode (all, open, sold), page y size (1–100, 24 por defecto). Devuelve inventory y more aplicando filtros normalizados antes del límite. Dashboard añade inventory_more. POST /api/statement sigue usando term, kind, page, size y through. Ambos requieren administración. La copia sin conexión y los ejemplos solo filtran datos disponibles. Actualizar servidor y aplicación juntos.
- PUT /api/device y su configuración se documentan en [la guía personal](ANDROID_PERSONAL.md). El servidor solo recibe el token para mensajes de datos si se configura la integración. No se crea una nueva credencial de acceso al libro.

## Entrega 8

1.2.0 (10), debug es.resale.empire.debug. Comparar hash y certificado de PHASE_8_PROGRESS.md y consultar ANDROID_SIGNING.md. En el teléfono verificar actualización desde 7C sin pérdida de preferencias, grabación de toda la demo, bloqueo al autenticar, notificación local, acceso desde wifi y datos móviles privados, retorno tras reiniciar, modo sin conexión, silencio y recuperación sin duplicados. Comprobar que Observación permite seguir y simular pero no comprar o vender. Pedir al propietario interpretar precio, reventa, gastos, ganancia, plazo, limitaciones y prueba necesaria en dos categorías. Pendientes las pruebas con TalkBack y batería de HyperOS.

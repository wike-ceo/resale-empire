# Conectar datos autorizados

Para empezar usa una exportación propia y permitida. Detén el servidor. Edita el objeto environment de tu config.json privado, sin borrar las dos claves que generó install. Los valores son cadenas de texto. Usa rutas absolutas locales con barras / también en Windows. No envíes este archivo al soporte. Guarda, ejecuta la orden sources con el script de instalación, revisa los recuentos, arranca y realiza un escaneo manual desde el panel. El diagnóstico previo no consume API. Sin fuentes se mantiene el libro vacío.

## Anuncios y ventas

- RESALE_WALLAPOP_JSON indica un archivo UTF-8 con una lista JSON de anuncios normalizados. RESALE_EBAY_CSV indica CSV con cabecera. Ambos requieren external_id estable sin prefijo, title, description, category, created y updated en ISO 8601 con zona, price en céntimos positivos, currency EUR y state. Admite disponible, reservado, retirado, desconocido o vendido confirmado. Opcionales brand, model, variant, delivery en céntimos y price_confirmed booleano (CSV true/false). Ver empire/domain.py para restricciones. Hasta 1.000 filas y 4 MB por archivo. Sustituye atómicamente una instantánea completa de igual cobertura. No pases una página suelta ni un archivo vacío accidental. Cada ausencia podría registrar una pérdida de seguimiento.
- Solo aporta sale_price y sold_at si puedes acreditar la venta. Una desaparición o una venta probable sin comprobante sigue siendo un resultado sin verificar. No cuenta como importe realizado. Para histórico confirmado existen import-sales y el formato HistoricSale de empire/maintenance.py. Conserva evidencia y fechas reales. No cargues ejemplos de demo en este libro.
- eBay Browse de producción requiere permiso, mercado ES y claves de aplicación propias. Solo tras confirmar permisos y coste, configura RESALE_EBAY_MODE con production y agrega RESALE_EBAY_PRODUCTION_ID y RESALE_EBAY_PRODUCTION_SECRET. Usa términos y categorías del panel. Empieza con límites de llamadas inferiores a tu cuota real, un intervalo amplio y un solo término. El planificador aplica el mínimo inicial de 10 €, presupuesto y límites por categoría. Hay paginación, deduplicación, pausas ante cuota, renovación OAuth y diagnóstico por conector. Los anuncios de precio fijo son oferta activa. No prueban ventas completadas.
- Sandbox requiere otro directorio de datos y el arranque de laboratorio de ANDROID_PERSONAL.md con RESALE_EBAY_MODE en sandbox, RESALE_EBAY_SANDBOX_ID, RESALE_EBAY_SANDBOX_SECRET y RESALE_DB independiente. No mezcles exportaciones reales. La instalación personal excluye sandbox y fixtures.
- Para otras plataformas hace falta un adaptador de origen autorizado con identidad, moneda, cobertura y tratamiento de ausencias comprobados. Wallapop se limita a exportación manual permitida. No se verificó un acceso automatizado autorizado. No uses credenciales de navegación ni herramientas de extracción.

## Ajustes por categoría

Usa categorías separadas y sus límites de importe, margen, rentabilidad y asignación. Empieza sin extrapolar tasas de venta entre categorías. Compara informática por modelo y memoria, móviles por capacidad y batería, consolas por edición y mandos, juegos por plataforma y formato, herramientas por batería y cargador, electrodomésticos por funcionamiento y transporte, muebles por medidas y recogida y deporte por talla y desgaste. Si faltan comparables homogéneos conserva la incertidumbre.

La red de desarrollo denegó el acceso a la documentación externa (HTTP 403). Consulta los [contratos de Browse](https://developer.ebay.com/api-docs/buy/browse/resources/item_summary/methods/search), [límites](https://developer.ebay.com/develop/get-started/api-call-limits) y [condiciones de Wallapop](https://about.wallapop.com/condiciones-de-uso/) antes de activar cualquier fuente. No se verificó la autorización de una cuenta real.

## IA opcional con presupuesto inicial de 0 €

El modo predeterminado Solo reglas funciona sin cuentas. La prioridad de experimentación es NVIDIA. No se verificaron disponibilidad, contrato, precios ni derechos de uso actualizados. La red de este entorno bloqueó las consultas. No se recomienda ningún plan gratuito para explotación comercial. Incluso una prueba de reventa personal puede tener finalidad comercial. Comprueba en tu propia cuenta la región, los modelos disponibles, uso permitido, conservación de datos y un bloqueo efectivo del cobro en origen. Si algo falta, usa Solo reglas.

| Ruta | Contrato preparado | Revisión previa |
|---|---|---|
| nvidia | NIM, chat compatible | [términos](https://build.nvidia.com/terms-of-use), créditos y restricciones de desarrollo frente a producción |
| gemini | compatibilidad OpenAI | [condiciones](https://ai.google.dev/gemini-api/terms), región y uso de datos del nivel gratuito |
| groq | chat compatible | [límites](https://console.groq.com/docs/rate-limits), condiciones y cupos por modelo |
| openrouter | chat compatible | [condiciones](https://openrouter.ai/terms), proveedor subyacente y rutas alternativas de facturación |
| openai | chat con esquema | [precios](https://openai.com/api/pricing/), requiere autorización previa si tiene coste |

1. Tras verificar derechos y ausencia de cargos, crea un archivo privado fuera del código. Sustituye el marcador por el modelo permitido. La lista routes indica prioridad y alternativas autorizadas. Ninguna dirección URL se toma de esta configuración.
```json
{"daily_cents":0,"monthly_cents":0,"paid":false,"routes":[{"provider":"nvidia","model":"REEMPLAZAR","consent":"sin_cargos_verificado","daily":3,"interval":120,"timeout":6,"maximum_cents":0}]}
```
2. En environment añade RESALE_PROVIDER_FILE con la ruta absoluta y solo las claves correspondientes, RESALE_AI_NVIDIA, RESALE_AI_GEMINI, RESALE_AI_GROQ, RESALE_AI_OPENROUTER o RESALE_AI_OPENAI. Reinicia y selecciona Proveedores autorizados en el panel para dar consentimiento. Primero valida con texto de prueba sin datos privados. No envíes contenido de terceros sin permiso. Se omiten fotos y se filtran patrones comunes de contacto, sin garantía de anonimización.
3. El servidor aplica las cuotas del panel y por ruta, intervalo entre solicitudes, corte de una hora tras tres fallos y reintento diferido en escaneos posteriores. Las respuestas deben respetar el esquema y los campos deben proceder literalmente del texto. No hay herramientas ni acceso a operaciones. Si falla todo, revisa Sistema y conserva las reglas. Para retirar consentimiento vuelve a Solo reglas y retira archivo y claves.
4. No mezcles rutas de pago y gratuitas. El soporte futuro de pago exige nueva autorización, paid activo, consentimiento pago_autorizado por ruta, techo por solicitud verificado en céntimos, límites diarios, mensuales y presupuesto del panel. Se reserva el máximo aun ante errores. Es una cota configurada, no una factura. El cliente no puede verificar el contrato de un proveedor. No uses claves con facturación habilitada en esta fase.

# Fuentes e históricos

Trabaja desde la raíz y con el entorno virtual del README. Solo importa archivos cuya procedencia y uso estén autorizados. Estos son contratos locales de intercambio. Requieren normalizar previamente los formatos de cada proveedor. Los importadores no consultan servicios externos. La conexión opcional a [eBay Browse](MONITORING.md) es independiente.

## Instantáneas completas

Define una o ambas variables y reinicia el proceso para cambiar las fuentes. El monitor lee de nuevo los archivos en cada ciclo. Actualiza el archivo con una sustitución atómica. Una exportación representa **toda** la oferta monitorizada de esa plataforma. Evita mezclar series con coberturas distintas. El monitor lee las fuentes en paralelo y aísla los fallos por archivo. Cada instantánea válida actualiza su propia cobertura. Una instantánea vacía válida sí puede convertir disponibles y reservados en desconocidos. La desaparición nunca prueba una venta.

| Variable | Contrato |
|---|---|
| `RESALE_FIXTURES` | Lista JSON de anuncios sintéticos. Ver fixtures/demo.json. Solo se usa sin exportaciones ni Browse. |
| `RESALE_WALLAPOP_JSON` | Lista JSON de anuncios de origen observado. Usa los campos de Listing en empire/domain.py, sin prefijo en external_id. |
| `RESALE_EBAY_CSV` | CSV separado por comas con cabecera. Los campos mínimos se indican abajo. Usa enteros decimales para precios y favoritos, y true o false para confirmar precios. |

```text
external_id,title,description,price,currency,category,state,created,updated,brand,model,variant,price_confirmed,favorites,url
```

Son obligatorios los nueve primeros campos. Cada archivo admite hasta 4 MB y 1.000 anuncios. UTF-8, EUR, importes en céntimos, fechas ISO 8601 con zona horaria, identificadores alfanuméricos con guion o guion bajo. Queda reservado espacio para los prefijos internos `wallapop_` y `ebay_` dentro de los 80 caracteres. Las direcciones admiten HTTPS en Wallapop para /item/slug y eBay España o .com para /itm/id numérico. No se admiten consultas, redirecciones como destino arbitrario ni parámetros de seguimiento.

El campo `price_confirmed` se omite o vale false si no consta confirmación. Usa `sale_price` solo con el estado vendido confirmado. Usa `sold_at` para la fecha explícita de venta. Una venta observada sin fecha se muestra en su ficha y no alimenta la demanda reciente. El JSON admite `sales` como lista de comparables. Los campos son los mismos que para `sale` en la tabla siguiente. No dupliques una transacción con otro identificador.

## Datos opcionales de fase 2

- `condition`, `version` y `warranty` son textos cortos. `accessories` y `defects` son listas de hasta 12 etiquetas. Usa los mismos atributos en las ventas para que las comparaciones respeten el estado y equipamiento. Una característica desconocida se omite.
- `category_ids` es una lista de ID numéricos como cadenas. En CSV las listas se codifican como JSON dentro de la celda con el escape propio de CSV. `delivery` es un coste en céntimos. `image_url` admite enlaces HTTPS directos sin consulta a imágenes JPG, JPEG, PNG o WebP de los dos CDN admitidos.
- `shared_ref` identifica una misma unidad publicada en varias plataformas. No uses aquí un código común de modelo. Para que un CSV coincida con Browse usa como external_id el número de anuncio eBay, con sufijo de guion bajo y número de variación cuando sea distinto de cero. El origen de los archivos comerciales es observado. Omite `feed` o usa `file`.
- El monitor descarta las versiones de archivo anteriores a una observación de Browse de esa unidad. Un archivo que retrocede respecto a su propia versión se aísla en ese ciclo. Publica siempre instantáneas completas y coherentes.

## Importación histórica

Detén el proceso para una carga reproducible y haz una copia. Selecciona la misma base que usarás con los conectores. Cada archivo es una lista JSON de hasta 4 MB y 10.000 registros. Las cargas son transaccionales y una repetición idéntica no añade filas.

```bash
python -m empire.maintenance import-sales data/ventas.json --db data/market.sqlite3
python -m empire.maintenance import-prices data/precios.json --db data/market.sqlite3
```

| Registro | Campos |
|---|---|
| Venta histórica | platform (wallapop o ebay), origin (observado), currency (EUR), category, model, objeto sale y opcionalmente brand, variant y atributos de estado y equipamiento |
| Objeto sale | sale_id único por plataforma, amount positivo, verified igual a true, sold_at no futura y days opcional de 0 a 3650 |
| Precio histórico | platform, observed con zona y objeto listing completo de ese anuncio, sin prefijo. Debe corresponder a una ficha actual ya importada. La fecha respeta la retención y la versión de la ficha. |

Los precios históricos se consultan en el gráfico y la cronología sin modificar el anuncio actual, el saldo ni las alertas. Para volver a evaluar tras incorporar ventas, inicia el monitor o pulsa Consultar ahora. Los contratos completos y los casos reproducibles están en empire/sources.py, empire/maintenance.py y tests/test_market.py. Los datos de prueba se generan en directorios temporales.

## Cohortes de seguimiento de fase 3

`import-followup` admite una lista JSON de hasta 10.000 registros y 4 MB con seguimiento trazable de unidades individuales. Detén el monitor y usa una copia privada antes de incorporar datos. Mantén en el histórico tanto las ofertas que siguen disponibles como las vendidas. Un extracto de ventas aisladas se incorpora con `import-sales`.

| Campo | Contrato |
|---|---|
| platform | wallapop o ebay |
| trace | Referencia local de origen o lote con 1 a 80 caracteres alfanuméricos, guion o guion bajo. Conserva aparte el documento de procedencia |
| known_at | Instante ISO 8601 con zona en que se pudo conocer ese registro. Debe ser igual o posterior a updated y no estar en el futuro |
| listing | Ficha observada normalizada del mismo contrato de exportación, con external_id sin prefijo, modelo explícito y sin comparables adjuntos |

Para cada unidad incluye inicialmente una ficha disponible con precio confirmado. En las reconfirmaciones avanza `updated` solo si hay evidencia de disponibilidad. Para cerrar una venta exige estado `vendido confirmado`, `sale_price` positivo y `sold_at` entre creación y actualización. Las fechas deben ser coherentes con el seguimiento previo. El registro de venta usa como referencia el ID interno con prefijo de plataforma. No dupliques la venta en otros archivos. La duración comercial de una venta con fechas se redondea hacia arriba a días desde la creación. El modelo longitudinal emplea días fraccionarios desde la primera oferta observada.

El importador ordena por conocimiento, omite repeticiones idénticas y rechaza conflictos en una transacción. No admite añadir información anterior al último registro de la unidad salvo repeticiones idénticas. Verifica los datos antes de asignar una referencia compartida entre plataformas. Una misma unidad debe mantener su identidad durante el seguimiento. `seller_ref` es un identificador seudónimo opcional por vendedor, de 1 a 80 caracteres alfanuméricos, guion o guion bajo. Evita cualquier dato personal. Los seguimientos alimentan la estadística y las ventas del catálogo, sin crear fichas activas ni movimientos de caja.

```bash
python -m empire.maintenance import-followup data/seguimiento.json --db data/market.sqlite3
python -m empire.backtest --db data/market.sqlite3 --origin observado \
  --cutoff 2025-09-01T00:00:00Z --end 2025-12-01T00:00:00Z
```

Ajusta el corte y la fecha final a la cobertura real. Si solo conoces el momento de importación usa esa fecha como `known_at`. No retrodates la disponibilidad para simular cobertura histórica. El contrato de ejemplo se construye en `tests/test_prediction.py`, en la prueba de importación y reversión. Para una simulación independiente usa [la guía predictiva](PREDICTION.md).

## Reproducción y laboratorio de fase 4

El formulario de simulación y `python -m empire.simulation archivo.json` aceptan Replay. Ejemplo estrictamente sintético con una posición abierta y sin venta imputada.

```json
{"capital":50000,"reserve":10000,"origin":"sintético","trace":"demo","commission_bps":500,"events":[{"known_at":"2025-01-01T10:00:00Z","kind":"offer","item":"a","amount":8000,"target":13000,"category":"libros"},{"known_at":"2025-01-02T10:00:00Z","kind":"fill","item":"a","amount":7500,"fees":100}]}
```

La API privada /api/simulate acepta además SimEvent con config, compare y as_of. Los campos de ejecución son hipótesis. Usar fechas con zona y tiempos de conocimiento crecientes. La API admite 64 KiB y la CLI hasta 4 MB. POST /api/decisions admite DecisionInput de learning para declaraciones. POST /api/outcomes exige una compra declarada. Asignar identificadores distintos por operación y ámbito. Las consultas /api/performance y /api/models aceptan data_scope. Los datos se declaran bajo responsabilidad del operador y no alteran caja. El panel registra por separado una decisión vinculada a un número de predicción comercial y solo /api/movements aplica un movimiento.

## Presentación en fase 6

Los anuncios admiten los campos opcionales `location` y `photos`, además de `image_url`. Las fotos adicionales se limitan a ocho direcciones de CDN validadas por `security.photo_url`. El panel solo las carga a petición del usuario.

El formulario de hipótesis acepta una lista JSON de SimEvent o un objeto con la propiedad `events`. Se aplican los controles del formulario, incluidos corte UTC, estrategia, reserva y semilla. Los campos opcionales sustituyen el valor de cada evento. Si se dejan vacíos, se conserva su valor o el predeterminado del modelo. El siguiente ejemplo es **sintético**, con dinero en céntimos. La salida requiere una ejecución y una venta simuladas, ambas sujetas a las restricciones elegidas.

```json
[
  {
    "event_id": "ejemplo-1",
    "category": "Audio",
    "observed_at": "2025-03-01T10:00:00Z",
    "available_at": "2025-03-01T10:05:00Z",
    "buy_cost": 4000,
    "estimated_resale": 7500,
    "repair_cost": 500,
    "commission_bps": 500,
    "fill_probability": 0.75,
    "sale_probability": 0.80,
    "actual_resale": 7000,
    "actual_days": 10
  }
]
```

El formulario Replay conserva su formato anterior. La descarga de Operaciones es una proyección de lectura para análisis. La restauración del libro requiere una copia de SQLite.

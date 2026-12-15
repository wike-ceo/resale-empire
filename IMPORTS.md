# Fuentes e históricos

Trabaja desde la raíz y con el entorno virtual del README. Solo importa archivos cuya procedencia y uso estén autorizados. Estos son contratos locales de intercambio. Requieren normalizar previamente los formatos de cada proveedor. No se incluyen credenciales, scraping ni llamadas a Wallapop o eBay.

## Instantáneas completas

Define una o ambas variables y reinicia el proceso para cambiar las fuentes. El monitor lee de nuevo los archivos en cada ciclo. Actualiza el archivo con una sustitución atómica. Una exportación representa **toda** la oferta monitorizada de esa plataforma. Evita mezclar series con coberturas distintas. Con varias fuentes la lectura es conjunta. Si una falla no se confirma ninguna. Una instantánea vacía válida sí puede convertir disponibles y reservados en desconocidos. La desaparición nunca prueba una venta.

| Variable | Contrato |
|---|---|
| `RESALE_FIXTURES` | Lista JSON de anuncios sintéticos. Ver fixtures/demo.json. Solo se usa sin exportaciones activas. |
| `RESALE_WALLAPOP_JSON` | Lista JSON de anuncios de origen observado. Usa los campos de Listing en empire/domain.py, sin prefijo en external_id. |
| `RESALE_EBAY_CSV` | CSV separado por comas con cabecera. Los campos mínimos se indican abajo. Usa enteros decimales para precios y favoritos, y true o false para confirmar precios. |

```text
external_id,title,description,price,currency,category,state,created,updated,brand,model,variant,price_confirmed,favorites,url
```

Son obligatorios los nueve primeros campos. Cada archivo admite hasta 4 MB y 1.000 anuncios. UTF-8, EUR, importes en céntimos, fechas ISO 8601 con zona horaria, identificadores alfanuméricos con guion o guion bajo. Queda reservado espacio para los prefijos internos `wallapop_` y `ebay_` dentro de los 80 caracteres. Las direcciones admiten HTTPS en Wallapop para /item/slug y eBay España o .com para /itm/id numérico. No se admiten consultas, redirecciones como destino arbitrario ni parámetros de seguimiento.

El campo `price_confirmed` se omite o vale false si no consta confirmación. Usa `sale_price` solo con el estado vendido confirmado. Usa `sold_at` para la fecha explícita de venta. Una venta observada sin fecha se muestra en su ficha y no alimenta la demanda reciente. El JSON admite `sales` como lista de comparables. Los campos son los mismos que para `sale` en la tabla siguiente. No dupliques una transacción con otro identificador.

## Importación histórica

Detén el proceso para una carga reproducible y haz una copia. Selecciona la misma base que usarás con los conectores. Cada archivo es una lista JSON de hasta 4 MB y 10.000 registros. Las cargas son transaccionales y una repetición idéntica no añade filas.

```bash
python -m empire.maintenance import-sales data/ventas.json --db data/market.sqlite3
python -m empire.maintenance import-prices data/precios.json --db data/market.sqlite3
```

| Registro | Campos |
|---|---|
| Venta histórica | platform (wallapop o ebay), origin (observado), currency (EUR), category, model, opcionalmente brand y variant, y objeto sale |
| Objeto sale | sale_id único por plataforma, amount positivo, verified igual a true, sold_at no futura y days opcional de 0 a 3650 |
| Precio histórico | platform, observed con zona y objeto listing completo de ese anuncio, sin prefijo. Debe corresponder a una ficha actual ya importada. La fecha respeta la retención y la versión de la ficha. |

Los precios históricos se consultan en el gráfico y la cronología sin modificar el anuncio actual, el saldo ni las alertas. Para volver a evaluar tras incorporar ventas, inicia el monitor o pulsa Consultar ahora. Los contratos completos y los casos reproducibles están en empire/sources.py, empire/maintenance.py y tests/test_market.py. Los datos de prueba se generan en directorios temporales.

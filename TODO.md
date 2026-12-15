# Continuidad · Fase 2

## Entregado

- [x] Conservar y verificar el flujo de fase 0, autenticación, SSE y panel adaptable.
- [x] Ajustes independientes de capital, caja, inventario, gastos, ventas, beneficios e idempotencia.
- [x] Límites dinámicos, reserva, ROI, costes adicionales, filtros y suspensión por saldo.
- [x] Detección de señuelos, evidencia mínima de demanda y rotación, ranking, catálogo y análisis por variante y categoría.
- [x] Enlaces validados, exportaciones autorizadas por archivo y cargas de ventas y precios históricos.
- [x] Recuperación del monitor, cola persistente y Telegram opcional probado con transporte simulado.
- [x] Migración v2, paginación, retención de observaciones, copia, restauración y verificación en navegador y contenedor.

- [x] SQLite v3, mínimo inicial editable, límites por categoría, cambios de precio y estado, velocidad de favoritos, comparables por características y alertas enriquecidas.
- [x] Planificador persistente, conectores concurrentes, Browse con OAuth, cuotas y pruebas simuladas de sandbox y producción. Control de duplicados, fallos parciales y fichas antiguas.
- [x] Descubrimiento por evidencia y búsquedas experimentales con cuota configurable. Análisis por reglas e interfaz de proveedores, caché y reservas. Integración simulada con OpenAI.
- [x] Suite de 65 pruebas, comprobaciones estáticas, Chromium y Docker local. Guía de operación en MONITORING.md.

## Límites y siguientes comprobaciones

- [ ] Con permisos y claves de prueba, validar OAuth, campos opcionales, cuotas, categorías y recortes de página en el sandbox de eBay. Revisar condiciones de uso y autorización antes de producción. Wallapop continúa por archivo.
- [ ] Medir cobertura de la ventana de 50 resultados, precisión de las coincidencias de producto y duplicados con fotos compartidas. Revisar el tratamiento de variaciones y costes de envío por ubicación. Contrastar las ventas declaradas.
- [ ] Medir calidad y consumo real de IA solo con datos transferibles y presupuesto autorizado. Contrastar las reservas con facturación. Revisar caducidad de caché y contadores.
- [ ] Medir con resultados reales la precisión por categoría de los umbrales, el plazo estimado y la detección de precios señuelo. Mantener revisión humana.
- [ ] Ensayar entrega real solo con consentimiento, credenciales seguras y destino de prueba. Evaluar conciliación ante confirmaciones ambiguas o cortes durante el envío.
- [ ] Medir rendimiento con históricos grandes y fijar política de archivo para ventas y contabilidad. Definir custodia, cifrado y periodicidad de copias.
- [ ] Antes de múltiples operadores o acceso remoto, revisar sesiones, TLS, separación de libros, auditoría de imagen y privilegios. El producto sigue siendo local, de un solo proceso.

# Continuidad · Fase 1

## Entregado

- [x] Conservar y verificar el flujo de fase 0, autenticación, SSE y panel adaptable.
- [x] Ajustes independientes de capital, caja, inventario, gastos, ventas, beneficios e idempotencia.
- [x] Límites dinámicos, reserva, ROI, costes adicionales, filtros y suspensión por saldo.
- [x] Detección de señuelos, evidencia mínima de demanda y rotación, ranking, catálogo y análisis por variante y categoría.
- [x] Enlaces validados, exportaciones autorizadas por archivo y cargas de ventas y precios históricos.
- [x] Recuperación del monitor, cola persistente y Telegram opcional probado con transporte simulado.
- [x] Migración v2, paginación, retención de observaciones, copia, restauración y verificación en navegador y contenedor.

## Límites y siguientes comprobaciones

- [ ] Obtener permiso y muestras documentadas antes de automatizar accesos en línea a plataformas. Revisar cobertura, identidad, deduplicación entre proveedores y calidad de las ventas declaradas.
- [ ] Medir con resultados reales la precisión por categoría de los umbrales, el plazo estimado y la detección de precios señuelo. Mantener revisión humana.
- [ ] Ensayar entrega real solo con consentimiento, credenciales seguras y destino de prueba. Evaluar conciliación ante confirmaciones ambiguas o cortes durante el envío.
- [ ] Medir rendimiento con históricos grandes y fijar política de archivo para ventas y contabilidad. Definir custodia, cifrado y periodicidad de copias.
- [ ] Antes de múltiples operadores o acceso remoto, revisar sesiones, TLS, separación de libros, auditoría de imagen y privilegios. El producto sigue siendo local, de un solo proceso.

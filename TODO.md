# Continuidad · Fase 3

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

- [x] Demanda en cinco ventanas, rotación, oferta, competencia, concentración, estacionalidad y evolución temporal. Incertidumbre explícita y revisión de anomalías.
- [x] Seguimientos trazables, Kaplan–Meier con censura, evaluación cronológica de solo lectura y referencias reproducibles.
- [x] Escenarios de precio y beneficios, carteras comparadas con compras individuales, límites agregados por categoría y recuperación por horizonte.
- [x] Priorización adaptativa, cobertura de Browse y paginación entre ciclos con recuperación tras fallo.
- [x] 91 pruebas y verificación de panel, contenedor, copia, restauración y repetibilidad. Mapa de auditoría en PREDICTION.md.

## Límites y siguientes comprobaciones

- [ ] Validar la independencia de la censura, el sesgo de captación, el desfase entre primera observación y publicación y la estabilidad temporal en varias cohortes reales. Medir calibración por producto, plataforma y categoría frente a las referencias simples.
- [ ] Estudiar el impacto de cambios de precio durante el seguimiento, la dependencia entre unidades de un vendedor y las correlaciones de cartera. Contrastar la búsqueda aproximada con óptimos exactos en muestras manejables.
- [ ] Definir política de archivo para followup, límites de conservación por licencia y pruebas de carga sostenida con múltiples años de seguimiento.
- [ ] Mantener la fase 4 sin iniciar hasta recibir la siguiente directiva. Preparar la auditoría externa al término de esa fase según las instrucciones del responsable.

- [ ] Con permisos y claves de prueba, validar OAuth, campos opcionales, cuotas, categorías y recortes de página en el sandbox de eBay. Revisar condiciones de uso y autorización antes de producción. Wallapop continúa por archivo.
- [ ] Medir cobertura de las páginas de 50 resultados con cambios simultáneos de catálogo, precisión de las coincidencias de producto y duplicados con fotos compartidas. Revisar el tratamiento de variaciones y costes de envío por ubicación. Contrastar las ventas declaradas.
- [ ] Medir calidad y consumo real de IA solo con datos transferibles y presupuesto autorizado. Contrastar las reservas con facturación. Revisar caducidad de caché y contadores.
- [ ] Medir con resultados reales la precisión por categoría de los umbrales, el plazo estimado y la detección de precios señuelo. Mantener revisión humana.
- [ ] Ensayar entrega real solo con consentimiento, credenciales seguras y destino de prueba. Evaluar conciliación ante confirmaciones ambiguas o cortes durante el envío.
- [ ] Medir rendimiento con históricos grandes y fijar política de archivo para ventas y contabilidad. Definir custodia, cifrado y periodicidad de copias.
- [ ] Antes de múltiples operadores o acceso remoto, revisar sesiones, TLS, separación de libros, auditoría de imagen y privilegios. El producto sigue siendo local, de un solo proceso.

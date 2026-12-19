# Continuidad · Consolidación

## Prioridad de transferencia y reanudación

- [x] Conservar el commit 7A `8a63a72`, el generador y la instantánea sintética. Inventario, resultados y pasos en [PHASE_7_PROGRESS.md](PHASE_7_PROGRESS.md).
- [x] Reanudación exclusiva de 7A desde el respaldo verificado. Infraestructura entregada, con procedimientos en [ANDROID_TESTING.md](ANDROID_TESTING.md).
- [x] 7A. Entrada Compose, sesión, bloqueo opcional, cifrado, permisos, cursor y acuses. Comprobados servidor temporal y reinicio sin conexión en emulador.
- [ ] Validaciones externas pendientes. Xiaomi Redmi 15 5G, sensor y credencial del dispositivo, TalkBack, red privada HTTPS con certificado confiable y restricciones de HyperOS.
- [x] 7B. Interfaz aceptada y grabación de la demo confirmada por el propietario.
- [x] 7C. Implementación para uso personal. Recuperación del trabajo en [progreso](PHASE_7_PROGRESS.md).
- [ ] Verificar en HyperOS la actualización, permisos por canal, capturas protegidas, apertura de avisos en frío y tras bloqueo, horario de silencio, suspensión, reinicio y recuperación con red intermitente. Medir autonomía y memoria. Validar FCM solo si se configura con autorización. No iniciar fase 8.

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

- [x] Fase 4: Motor de aprendizaje persistente (`learning_schema` v1) con predicciones inmutables y aislamiento estricto de ámbitos (`personal`, `external`, `simulation`, `sandbox`).
- [x] Fase 4: Modelos adaptativos jerárquicos ligeros (Empirical Bayes), detección de deriva/degradación/sesgo de selección, evaluación cronológica, versionado, modo sombra, rollback y activación manual experimental.
- [x] Fase 4: Optimizador de capital multi-escenario (100 €–5.000 €+) de solo lectura, solver exacto branch-and-bound contrastado con aproximado, pruebas de estrés, HHI y correlación.
- [x] Fase 4: Gestión inteligente de inventario con depreciación, punto de equilibrio y recomendaciones explicables sin edición automática externa.
- [x] Fase 4: Descubrimiento abierto de mercados con equilibrio exploración/explotación, motor de decisiones explicables, simulador cronológico aislado y API/panel de rendimiento.
- [x] Fase 4 consolidada con 144 pruebas y dos migraciones desde las implementaciones originales.

- [x] Fase 5 con favoritos, avisos de mercado, precios e inventario, cola recuperable, silencio y cupo horario, supervisión y contrato móvil de lectura. 161 pruebas en total. Ver PHASE_5_REPORT.md.

- [x] Fase 6 sobre f42860e. Trece secciones, versión móvil, temas, comparador, filtros, diario, lectura de avisos y etapas de inventario. Experimentos separados del libro.
- [x] 176 pruebas, comprobaciones de Chromium, accesibilidad automática, migraciones, contenedor, dependencias, rendimiento y expediente de 90 capturas. Consultar PHASE_6_REPORT.md.

## Límites y siguientes comprobaciones

- [ ] Probar TalkBack, zoom, teléfonos físicos y otros navegadores cuando haya autorización. Medir el libro y la descarga de JSON con historiales extensos. Validar externamente el comportamiento continuado, recepción móvil, márgenes y fiabilidad de fuentes con autorizaciones específicas. Revisar la simulación de pérdida de acuse de entrega frente al servicio real y evaluar la política de retención del historial a largo plazo.

- [ ] Auditoría independiente posterior de Gemini Carbon o Gemini Neon. Conservar ambas ramas y verificar hallazgos antes de ampliar el alcance.
- [ ] Validar la independencia de la censura, el sesgo de captación, el desfase entre primera observación y publicación y la estabilidad temporal en varias cohortes reales. Medir calibración por producto, plataforma y categoría frente a las referencias simples.
- [ ] Estudiar el impacto de cambios de precio durante el seguimiento, la dependencia entre unidades de un vendedor y las correlaciones de cartera. Contrastar la búsqueda aproximada con óptimos exactos en muestras manejables.
- [ ] Definir política de archivo para followup, límites de conservación por licencia y pruebas de carga sostenida con múltiples años de seguimiento.

- [ ] Con permisos y claves de prueba, validar OAuth, campos opcionales, cuotas, categorías y recortes de página en el sandbox de eBay. Revisar condiciones de uso y autorización antes de producción. Wallapop continúa por archivo.
- [ ] Medir cobertura de las páginas de 50 resultados con cambios simultáneos de catálogo, precisión de las coincidencias de producto y duplicados con fotos compartidas. Revisar el tratamiento de variaciones y costes de envío por ubicación. Contrastar las ventas declaradas.
- [ ] Medir calidad y consumo real de IA solo con datos transferibles y presupuesto autorizado. Contrastar las reservas con facturación. Revisar caducidad de caché y contadores.
- [ ] Medir con resultados reales la precisión por categoría de los umbrales, el plazo estimado y la detección de precios señuelo. Mantener revisión humana.
- [ ] Ensayar entrega real solo con consentimiento, credenciales seguras y destino de prueba. Evaluar conciliación ante confirmaciones ambiguas o cortes durante el envío.
- [ ] Medir rendimiento con históricos grandes y fijar política de archivo para ventas y contabilidad. Definir custodia, cifrado y periodicidad de copias.
- [ ] Antes de múltiples operadores o acceso remoto, revisar sesiones, TLS, separación de libros, auditoría de imagen y privilegios. El producto sigue siendo local, de un solo proceso.

## Estado vigente tras el desarrollo de 8

- [x] El propietario confirmó en 7C la instalación, grabación de demo y prueba local de aviso. No trasladar esos resultados a 8.
- [ ] Instalar la versión 8 en HP y Android. Validar hipervínculos, comprensión, accesibilidad, actualización, bloqueo, recuperación, autoinicio, estabilidad del disco, VPN y consumo en la máquina elegida.
- [ ] Confirmar permisos y condiciones de datos y servicios antes de habilitarlos. Sin facturación. Revisar muestra y observación real durante siete días con el propietario.
- [ ] Auditoría independiente y comprobación de predicciones con resultados posteriores. Sin fase 9 ni inversión real autorizada.

## 8.9 experimental · feature/wallapop

Conector opcional en observación. 203 pruebas Python correctas. Pendientes Chromium, cobertura y validación externa autorizada. Ver [informe 8.9](PHASE_8_9_REPORT.md). Sin fusión ni fase 9.

### 8.9.1 · Diagnóstico local

206 pruebas correctas. Suspensión conservada. Pendiente validar laboratorio Chromium actualizado en Windows. Ver PHASE_8_9_REPORT.md.

### 8.9.2 · Estado del conector y laboratorio local

El panel distingue suspensión y monitor activo, así como rechazos anteriores sin código. Laboratorio simulado con opción --edge, sin perfil persistente, sin modificar la fuente en vivo ni la espera. 208 pruebas Python y cuatro casos de presentación con Node correctos. Pendiente en Windows ejecutar python -m tests.wallapop_lab y python -m tests.wallapop_lab --edge. Faltan los ejecutables en el entorno de desarrollo. Sin validación externa.

### Seguimiento del monitor de anuncios

El panel de seis rutas y la navegación hasta la tercera página se validaron en Windows. Durante la observación prolongada, revisar las repeticiones por búsqueda y la memoria de las pestañas. Al reiniciar, cada búsqueda vuelve a su primera página y conserva el historial. No inferir cobertura completa. Ver [resultados y límites](PHASE_8_9_REPORT.md).

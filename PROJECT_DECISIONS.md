# Decisiones vigentes del propietario

Estas decisiones se conservan entre cuentas. Los cambios de alcance se registran en [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md). Las referencias de validación son históricas, no acreditan precisión comercial ni aprobación externa.

## Negocio y evidencia

- Capital inicial y disponible son independientes, editables en cualquier momento. Los ajustes se anotan sin atribuirles beneficios. Compras, gastos, reparaciones, ventas y devoluciones afectan al saldo una sola vez. Céntimos EUR, revisión y clave idempotente por operación. La confirmación del servidor es obligatoria. Mostrar saldo previo, variación, saldo posterior y consecuencias antes de confirmar.
- No ejecutar compras o ventas reales automáticamente, enviar mensajes a vendedores ni modificar publicaciones externas. Solo registrar a petición humana. Los ensayos se hacen con libros temporales. No automatizar operaciones reales durante desarrollo.
- Cubrir múltiples plataformas y cualquier categoría permitida por las fuentes. No fijar un capital de 500 €. Precio mínimo inicial de 10 € editable, presupuesto y reserva adaptativos, límites por categoría. Si el capital no basta, suspender alertas de compra afectadas y mantener el análisis.
- Separar hechos observados, ventas verificadas, predicciones, datos derivados, desconocidos, sandbox y sintéticos. No convertir ausencia en venta, favoritos en demanda suficiente, descarte en pérdida o aceptación en beneficio. Un precio excepcional no basta para descartarlo. Conservar evidencia, costes, tiempo, incertidumbre y predicción original. Los modelos y la IA no alteran el libro.
- Preservar el valor técnico de Astra y Neon consolidado en `ebd8bf4`. Una única contabilidad y un laboratorio separado. No retomar la fusión antigua, descartar una autoría ni duplicar algoritmos. Ver [matriz comparativa](PHASE_4_INTEGRATION_REPORT.md).

## Operación, seguridad y móvil

- Monitorización continua en servidor, recuperación tras corte, límites por proveedor y presupuesto de IA. Avisos comerciales útiles, explicables, priorizados y sin duplicados. Silencio, límites de frecuencia, reintentos y controles de privacidad. Aceptación por un transporte, entrega y lectura son estados distintos.
- Priorizar seguridad, fiabilidad e integridad contable. API privada, mínimo privilegio, separación de lectura y administración, HTTPS con validación estricta, backend de un solo proceso local. Acceso exterior futuro solo mediante arquitectura segura autorizada. Sin puertos públicos ni secretos en código, conversación, APK, registros o copias. Proveedores, Telegram, IA, despliegues y gastos reales requieren autorización adicional.
- Android verdaderamente nativo con Kotlin y Compose, sin WebView sustitutiva. Servidor como autoridad comercial y estadística. Experiencia en español, euros y fechas de España, coherente con fase 6. Uso con una mano, accesibilidad, escalado de texto y adaptación a teléfonos y tablets. Referencia Xiaomi Redmi 15 5G, 8 GB físicos, HyperOS. Bajo consumo de batería, RAM y CPU. Mantener el panel web.
- Preservar historial, trabajo local y pruebas. Publicar commits coherentes en `work` y mantener abierta la PR #1. Proteger `main`, `archive/phase-3`, `phase-4/astra`, `phase-4/neon` y el corte `backup/phase-7a-handoff`. Sin force push, fusión con main ni eliminación de ramas.
- La auditoría independiente por Gemini Neon o Gemini Carbon sigue pendiente. La revisión interna no la sustituye. La transferencia se verificó y el propietario autorizó 7B tras 7A. Se mantienen los cinco destinos nativos y el libro del servidor. La autorización de 7C se registra más abajo. Fase 8 sin autorización ni pliego disponible.

## Refinamiento de 7B

El propietario probó la primera APK comercial y pidió corregir las capturas en HyperOS y reducir la densidad visual. Sencillo es la presentación inicial y Avanzado amplía la misma información de servidor. La densidad compacta y el tema son independientes del nivel de detalle. Se conserva el modelo de cinco destinos, las trece secciones y la separación de cuentas. La prueba física tiene prioridad sobre los flags observados en el laboratorio.

## 7C · Uso personal

El propietario acepta la interfaz de 7B y confirma grabación de pantalla en demostración. La confirmación no cubre toda la matriz de capturas, bloqueo o accesibilidad. La única autorización nueva abarca 7C. Uso exclusivamente personal, sin publicación en Google Play ni despliegue. El servidor selecciona los eventos y mantiene el libro. El teléfono aplica preferencias locales de aviso y nunca emite operaciones contables desde una notificación.

## 8 · Servidor privado

Se adopta [el encargo personal](PHASE_8_MASTER_PROMPT.md). Libro de observación aislado del laboratorio y de la contabilidad. Sin activaciones externas predeterminadas.

# Continuidad

## Completado y comprobado

- [x] Demo multicategoría local, validación, monitor, SQLite, configuración persistente, panel móvil, SSE y alertas únicas.
- [x] Presupuesto y gastos configurables, beneficio neto, rentabilidad, ponderaciones, señales de riesgo y bloqueo por baja confianza.
- [x] Pruebas de seguridad, integración y navegador, auditorías de paquetes Python y arranque de contenedor sin privilegios.

## Pendiente antes de usar datos reales

- [ ] Obtener autorización de la fuente y validar exhaustividad de cada instantánea. Las ventas de ejemplo son sintéticas.
- [ ] Establecer trazabilidad y antigüedad de comparables, calibrar puntuaciones y revisar falsos positivos por categoría.
- [ ] Antes de múltiples fuentes, usar claves compuestas y ensayar migración y restauración en una copia. Añadir retención para observaciones y paginación.
- [ ] Si se habilitan integraciones externas, definir consentimiento, secretos, reintentos de entrega idempotentes y gestión de fallos. El adaptador Telegram actual solo tiene pruebas con transporte simulado.
- [ ] Confirmar avisos y licencia antes de copiar componentes externos. Revisar periódicamente las dependencias y auditar la imagen base por separado.
- [ ] Mantener Android, acceso remoto, inventario avanzado y modelos de IA fuera de la demo hasta su revisión específica.

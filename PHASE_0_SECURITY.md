# RESALE EMPIRE — Fase 0: seguridad y base técnica

Estado: planificación. No se ha importado ni ejecutado WallaMonitor.

## Objetivo
Construir una base segura, ligera y modular para descubrir oportunidades de reventa en distintas categorías, estimar margen neto y rotación, y notificar al usuario. No limitar el catálogo a ordenadores.

## Fuente de referencia
- https://github.com/yalerooo/WallaMonitor
- ZIP original, commit indicado por el archivo: `6eadbeb8c29a4721e36ce4d00110bca50d1ea267`.
- SHA-256 del ZIP: `51988b795a27060cb1b15a86891f2d9a8d53dbf2d0436f0c94a4785020f3db22`.
- Integridad ZIP comprobada. Licencia y avisos de atribución pendientes de verificación antes de importar código.

## Tareas de seguridad
- [ ] Sustituir interpolación de datos externos en comandos PowerShell/AppleScript (wallapop_monitor.py).
- [ ] Añadir autenticación, proteger credenciales y restringir orígenes y exposición de red (web_app.py).
- [ ] Renderizar datos externos como texto y validar URLs; eliminar manejadores inline generados con datos no fiables (templates/index.html).
- [ ] Endurecer contenedores y scripts de instalación; no desactivar seccomp.
- [ ] Revisar dependencias, fijar versiones verificadas, auditar cadena de suministro.
- [ ] Revisar Android: TLS, navegación, autenticación, almacenamiento y reconexión.
- [ ] Separar los conectores de datos del resto del sistema; probar con fixtures locales y utilizar interfaces autorizadas para integración real.

## Criterios de aceptación
- Pruebas automatizadas de entradas maliciosas, autorización y secretos; ninguna ejecución de código externo como parte de las pruebas.
- Pruebas de arranque, parada, configuración, persistencia, duplicados y notificaciones con datos simulados.
- No ejecutar instaladores originales ni desplegar el proyecto antes de revisión.
- Registrar resultados reales y limitaciones, sin declarar el software libre de malware sin evidencia.

## Siguiente fase
Catálogo multidisciplinar, fuentes de precios y ventas, demanda, coste total y beneficio neto, confianza de las estimaciones, tiempo de rotación, alertas, inventario y aprendizaje de operaciones reales.

# RESALE EMPIRE — Directiva maestra de Codex, fase 0

Actúa como ingeniero principal de software y seguridad. Trabaja sobre wike-ceo/resale-empire. Objetivo de esta tarea: entregar una base funcional, segura y verificable, no solo un plan. Lee PHASE_0_SECURITY.md, security.py y tests/test_security.py antes de editar. Conserva los cambios existentes.

## Fuente y alcance
Referencia: https://github.com/yalerooo/WallaMonitor, commit 6eadbeb8c29a4721e36ce4d00110bca50d1ea267. Inspecciona los archivos como texto, sin ejecutar sus instaladores, y verifica licencia y atribución antes de reutilizar código. Si no puedes recuperar la fuente, continúa con una implementación independiente basada en requisitos y fixtures locales; registra la limitación. No inventes archivos ni resultados. No copies credenciales, automatizaciones de despliegue del autor ni código de evasión de controles de acceso. Usa adaptadores sustituibles y fuentes de datos autorizadas; no es necesario tener acceso real a Wallapop para probar la aplicación.

## Ejecución autónoma
Completa todos los bloques viables en esta tarea sin pedir confirmación entre bloques. Prioriza seguridad, funcionamiento y pruebas sobre estética. Haz cambios pequeños y coherentes, pero no termines tras crear documentación. Si encuentras un bloqueo externo, registra qué falta y sigue con bloques independientes. No despliegues, compres productos ni hagas llamadas reales a servicios de terceros durante las pruebas. No simules resultados de pruebas.

## Bloque A — Seguridad
- Revisar y corregir el módulo security.py; integrar las funciones, no dejarlas aisladas.
- Sustituir notificaciones que interpolan contenido externo en PowerShell o AppleScript por mecanismos seguros sin ejecución de comandos construidos con datos de anuncios.
- Autenticar todas las rutas privadas y SSE; denegar por defecto, no exponer tokens, proteger sesiones y peticiones mutantes; bind local por defecto, CORS restrictivo.
- Tratar anuncios, IDs, fotos, URLs y mensajes de error como no fiables. Usar DOM seguro, textContent, eventos separados, CSP y validación de destinos. No renderizar HTML externo.
- Guardar secretos en variables de entorno o gestor de secretos; .gitignore, .dockerignore, logs redactados.
- Auditar dependencias con herramientas disponibles, fijar versiones verificadas y documentar las comprobaciones que no puedan hacerse. Contenedores sin privilegios, seccomp normal, healthcheck, sin despliegue automático.
- Android, si se reutiliza: HTTPS, autenticación, reconexión SSE, navegación restringida y permisos mínimos. No generar APK sin pruebas ni afirmar que se compiló si no fue posible.

## Bloque B — Motor funcional
- Arquitectura Python ligera, SQLite con migraciones, FastAPI, interfaz web adaptable al móvil.
- Adaptadores de fuentes con contratos tipados; implementar primero fuente local de fixtures reproducible, con identificador externo, título, descripción, precio, moneda, categoría, estado y fechas.
- Monitor programable, inicio/parada, deduplicación, reintentos limitados, backoff, estado de salud y registro de errores; distinguir fallo de red de cero resultados. Gestionar concurrencia y cancelación.
- Persistir anuncios, historial de precios, observaciones y estado: disponible, reservado, vendido confirmado, retirado, desconocido. Nunca interpretar desaparición como venta confirmada. Favoritos opcionales si se proporcionan.
- Filtros de texto, categorías, precio, estado y palabras de riesgo; rechazar datos inválidos y precios ausentes. Configuración validada y actualizable.
- Panel con anuncios, historial, configuración, salud, inicio/parada y alertas. Notificaciones in-app y adaptador Telegram desacoplado, probado con mocks. No transmitir datos en pruebas.

## Bloque C — Base comercial mínima
- No limitar a ordenadores: consolas, videojuegos, móviles, electrónica, herramientas, LEGO y otras categorías configurables.
- Presupuesto inicial configurable: 500 EUR de coste total. Calcular coste de compra + envío + protección + reparación + gastos de venta, margen neto estimado y rentabilidad.
- Separar precios anunciados, ventas confirmadas y estimaciones. Valor de reventa conservador, confianza y datos faltantes; no inventar demanda ni días de venta.
- Puntuación configurable por margen, rotación con evidencia, riesgo, capital inmovilizado y calidad de datos. No alertar automáticamente con confianza insuficiente. No ejecutar compras.
- Registrar oportunidades y evitar alertas duplicadas. Preparar interfaces para IA futura sin exigir modelos locales ni API de pago.

## Bloque D — Verificación y entrega
- Tests unitarios e integración para auth, secretos, XSS, URLs, entradas maliciosas, estados de anuncios, deduplicación, precios, margen, persistencia, configuración, arranque/parada, fallos y alertas.
- Ejecutar tests realmente; validar sintaxis y realizar análisis estático. Probar flujo completo con fixtures: nueva oferta -> valoración -> alerta -> historial. Registrar comandos, versiones y resultados. Ejecutar auditoría de dependencias si el entorno lo permite.
- README en español con instalación segura, ejecución de demo local, configuración, pruebas, limitaciones y resolución de problemas. No exigir PC potente.
- Crear AGENTS.md, PROJECT_MASTER_PLAN.md, DEVELOPMENT_LOG.md, TODO.md y SECURITY.md; reflejar estados reales.
- Entregar cambios en rama de trabajo y PR si está disponible; no forzar push ni sobrescribir main. Incluir resumen de cambios, pruebas, riesgos restantes, archivos y pasos para ejecutar la demo.

## Criterio de finalización
La fase 0 no termina por haber escrito un plan: debe existir una aplicación arrancable y un flujo funcional con fixtures, pruebas reproducibles y documentación, o un informe preciso de los bloqueos que impidan cumplirlo junto con todo el código que sí se haya podido completar. No iniciar funciones comerciales avanzadas ni declarar listo para producción antes de verificar la base. Continúa hasta cumplir el alcance viable de esta tarea.

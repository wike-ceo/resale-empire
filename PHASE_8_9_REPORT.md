# 8.9 · Wallapop experimental

Base work b3793ab. Rama independiente feature/wallapop, sin fusión. Adaptación del borrador facilitado por el propietario. Exclusivamente observación. Desactivado por defecto. Sin cambios en Android ni transacciones.

## Contrato y alcance

- El monitor elige una búsqueda por ciclo con Fleet. Las consultas generales se identifican por plataforma. Contadores diarios, espera y cursor separados. La cifra histórica browse_usage del panel sigue siendo agregada. Solo una fuente viva a la vez. Se mantienen los archivos.
- Se reutilizan scope y limits, importes EUR estrictos y validación de enlaces. Se aplica el intervalo localmente. Con capital insuficiente continúa la observación general. No se asigna disponibilidad por defecto ni se infiere una venta por ausencia. Los datos pasan por el análisis y avisos existentes, sujetos a evidencia y preferencias.
- Sin coordenadas predeterminadas. No se puede garantizar cobertura nacional. Solo se reconoce el esquema propuesto. Páginas siempre parciales. Se avanza en pasos de 40 únicamente si el origen indica posición, página llena y continuación. Un cursor opaco sin posición limita la cobertura a la primera página. No se debe inferir cobertura completa. La cuota cuenta trabajos, no solicitudes secundarias del navegador.
- Chromium sin sesión privada, reutilizado durante la ejecución, sin perfil en disco. No se recuperan cookies ni credenciales. Solo lectura. Denegación HTTP 401/403 en documento o búsqueda suspende la fuente de manera persistente. 429 respeta espera. No hay solución de desafíos ni reintentos por otra vía. Un desafío HTML con código 200 podría aparecer como error de formato o espera. Desactivar la fuente en caso de desafío.
- El servidor personal lee environment de su configuración privada. RESALE_WALLAPOP_LIVE queda ausente por defecto. El modo experimental requiere RESALE_OBSERVE=1 y eBay off. Usar solo con acceso autorizado. Playwright ya figura en dev.txt, fuera de la instalación mínima. No se ha habilitado en el equipo personal.

## Validación reproducible

Python 3.12.16 con dependencias disponibles del entorno. python -m unittest discover pasó 203 casos (193 anteriores y 10 nuevos) en 10,428 s. python -m unittest tests.test_wallapop, compileall, git diff --check y pip check correctos. Se corrigieron una referencia accidental en crosspost y un import ausente en una prueba antes de la ejecución final. SQLite temporal y dobles sin red. Sin ejecución de Ruff, Docker ni de la instalación bloqueada por hashes.

Pendiente ejecutar python -m tests.wallapop_lab con Chromium instalado para Playwright. El entorno de trabajo carece del binario. El laboratorio intercepta todas las peticiones localmente. Verificar después en fuente autorizada los campos, filtros, cobertura, navegación, memoria y entregas de avisos antes de fusionar. No se ha realizado acceso comercial real. Auditoría independiente y fase 9 pendientes.

## 8.9.1 · Diagnóstico de denegaciones

La consulta en Lenovo con 6242942 registró acceso denegado en 3594 ms. No se puede recuperar la etapa ni el código del error anterior. No se alteran esperas, permisos, rutas de red ni configuración. Los errores HTTP nuevos distinguen documento y búsqueda. En denegaciones se guarda el tiempo de arranque o la reutilización del navegador y la duración de consulta hasta el fallo, sin datos de sesión. El total del panel también incluye procesamiento y cierre. Persistencia mediante connectors.error sin migraciones.

206 pruebas Python correctas (13 del conector), compileall y git diff --check correctos. Cuatro denegaciones simuladas y reapertura de SQLite temporal verificadas. No se consultó Wallapop. Pendiente repetir python -m tests.wallapop_lab en Windows con Chromium instalado, ya que el ejecutable falta en el entorno de desarrollo. La prueba anterior del usuario corresponde al laboratorio de 8.9.

### 8.9.2 · Estado del conector y laboratorio local

El panel distingue suspensión y monitor activo, así como rechazos anteriores sin código. Laboratorio simulado con opción --edge, sin perfil persistente, sin modificar la fuente en vivo ni la espera. 208 pruebas Python y cuatro casos de presentación con Node correctos. Pendiente en Windows ejecutar python -m tests.wallapop_lab y python -m tests.wallapop_lab --edge. Faltan los ejecutables en el entorno de desarrollo. Sin validación externa.

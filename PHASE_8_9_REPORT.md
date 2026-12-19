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

## 8.9 · Monitor y paginación profunda en Windows

En `feature/wallapop`, la configuración persistente del libro de observación pasó de 2 a 50 páginas y de 700 a 1.500 consultas diarias, con el servicio parado. Se mantuvieron el presupuesto, las búsquedas y el intervalo de 120 segundos. No hubo migración de anuncios. El techo temporal es de 30 consultas por hora, hasta 1.200 resultados brutos si llegan 40 por consulta, y 720 consultas en 24 horas.

La web ignora `start` al cargar la primera página. Cada búsqueda usa una pestaña del mismo contexto de Edge. Se conservan hasta doce pestañas de resultados. La primera continuación usa «Cargar más» cuando está visible. Al desaparecer el botón, el desplazamiento al final solicita la página siguiente. El conector espera la respuesta de `/api/v3/search/section` y registra cobertura parcial. El servidor conserva la posición numérica, pero al perder la pestaña vuelve a navegar por URL y registra la primera página con offset 0. No se guarda la continuación del proveedor.

Se comprobó en seco que seis búsquedas reanudaban en 80 con un límite de 2.000 y que el conector aceptaba ese offset. En el arranque en frío las siete búsquedas efectivas volvieron a la página 1. La prueba `test_service_restart_reopens_each_search_at_its_first_page` cierra el monitor, reabre SQLite y reproduce dos búsquedas. El laboratorio local usa un perfil temporal. Las pruebas de comportamiento originales de Wallapop siguen intactas.

En la hora iniciada el 19 de diciembre de 2026 a las 23:19:30 en Madrid, el archivo creció de 948 a 1.291 anuncios. Hubo 28 consultas del monitor, una espera agotada antes del ajuste de desplazamiento y ninguna denegación. Los 343 registros nuevos tenían imagen y taxonomía. Una serie posterior de texto recibió 40 identificadores nuevos por página en los offsets 0, 40 y 80. La tercera página respondió en 922 ms. Otras terceras páginas reales devolvieron entre 23 y 33 identificadores nuevos sobre 40. Estos recuentos se refieren a una búsqueda, mientras que el crecimiento horario cuenta altas en todo el libro.

El panel conserva seis rutas. El selector agrupa las 333 rutas de 17 familias de la API española y añade las categorías del catálogo autenticado. La caché comparte el análisis por revisión y conserva hasta ocho respuestas paginadas. Con 500 registros sintéticos, la primera respuesta tardó 145 ms y la mediana de cinco repeticiones fue de 15 ms. Consultar una segunda página reutilizó el análisis. Cambiar la revisión volvió a ejecutarlo.

La suite inicial tenía dos fallos por datos privados en los errores de validación. Ahora el 422 limita los detalles a 400 caracteres y omite la entrada. Pasaron 220 pruebas unitarias, los cinco casos del laboratorio local, las interacciones en Chromium y la revisión visual entre 320 y 1920 píxeles. La consulta en vivo devolvió 40 anuncios. Ruff sigue indicando dos avisos de estilo en el código trasladado y otro en la prueba protegida. Sin fusión ni publicación.

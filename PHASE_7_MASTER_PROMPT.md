RESALE EMPIRE V1.0 — FASE 7
DESARROLLO DE LA APLICACIÓN ANDROID NATIVA

Astra, queda autorizado el inicio de la fase 7 de RESALE EMPIRE V1.0.

Trabaja autónomamente hasta completar el alcance viable de esta fase. Organiza el desarrollo en los bloques 7A, 7B y 7C, conservando el progreso entre sesiones y evitando consumir recursos innecesariamente.

No necesitas solicitar confirmación entre bloques.

==================================================
1. ESTADO ACTUAL DEL PROYECTO
==================================================

Repositorio
https://github.com/wike-ceo/resale-empire

Rama de desarrollo: work
Último commit comunicado: 2c85aaf
Pull Request: #1
Estado anterior: Fase 6 completada.
Pruebas anteriores: 176 superadas.

Verifica el estado actual del repositorio antes de modificarlo.

Ramas que deben permanecer intactas:

- main
- archive/phase-3
- phase-4/astra
- phase-4/neon

Conserva las implementaciones consolidadas de Astra y Neon.

La auditoría independiente mediante Gemini Neon o Gemini Carbon sigue pendiente y se realizará posteriormente.

No inicies la fase 8.
No fusiones la PR con main.
No utilices force push.
No elimines trabajo anterior.

==================================================
2. GESTIÓN EFICIENTE DE RECURSOS Y CONTINUIDAD
==================================================

Actualmente disponemos de una cuota limitada de ejecución.

Prioriza la eficiencia sin sacrificar la calidad, seguridad, mantenibilidad ni funcionalidad.

Consulta inicialmente las secciones relevantes de:

- AGENTS.md
- PROJECT_MASTER_PLAN.md
- DEVELOPMENT_LOG.md
- TODO.md
- ANDROID_HANDOFF.md
- DESIGN_SYSTEM.md
- PHASE_6_REPORT.md
- SECURITY.md
- MONITORING.md

Consulta otros documentos cuando resulte necesario.

Evita:

- Releer repetidamente documentos extensos.
- Repetir auditorías completas de fases anteriores.
- Volver a comparar las implementaciones de Neon y Astra.
- Reescribir componentes funcionales sin justificación.
- Generar informes redundantes.
- Ejecutar la suite completa después de cada modificación.
- Generar cientos de capturas innecesarias.
- Mantener bucles de ejecución sin progreso.
- Crear agentes adicionales sin necesidad.

Durante el desarrollo utiliza pruebas específicas de los componentes modificados.

Ejecuta la validación integral al finalizar y cuando existan cambios que puedan afectar transversalmente al sistema.

Crea un documento persistente:

PHASE_7_PROGRESS.md

Debe conservar:

- Bloque actual.
- Objetivos completados.
- Archivos modificados.
- Arquitectura adoptada.
- Decisiones técnicas.
- Pruebas ejecutadas.
- Errores encontrados.
- Correcciones realizadas.
- Trabajo pendiente.
- Próximo paso exacto.
- Último commit válido.

Actualízalo en puntos de control significativos.

Realiza commits incrementales coherentes y publica los avances funcionales en work.

Si se interrumpe la sesión por agotamiento de cuota, el proyecto debe poder retomarse mediante la instrucción:

«Continúa desde donde lo dejaste».

No dependas de conocer el porcentaje de cuota restante, puesto que posiblemente no tengas acceso a esa información.

==================================================
3. OBJETIVO PRINCIPAL
==================================================

Desarrollar una aplicación Android nativa profesional, rápida, segura, intuitiva y visualmente atractiva para administrar RESALE EMPIRE desde el teléfono.

El teléfono será el principal centro de control del usuario.

El servidor existente continuará realizando los procesos intensivos de monitorización, análisis estadístico, aprendizaje comercial y detección de oportunidades.

La aplicación deberá permitir consultar y gestionar el negocio desde cualquier lugar cuando exista una conexión segura con el servidor.

Debe funcionar correctamente en dispositivos de gama media.

Dispositivo principal de referencia:

- Xiaomi Redmi 15 5G.
- 8 GB de RAM física.
- HyperOS.
- Pantalla de gran formato.
- Android moderno.

Diseñar también para dispositivos inferiores, superiores y tablets.

Priorizar:

- Fluidez.
- Bajo consumo energético.
- Bajo consumo de memoria.
- Rapidez de apertura.
- Estabilidad.
- Seguridad.
- Facilidad de uso con una sola mano.
- Escalabilidad.
- Compatibilidad futura.

La aplicación debe tener identidad propia y conservar la coherencia visual con la fase 6.

==================================================
FASE 7A — ARQUITECTURA E INFRAESTRUCTURA ANDROID
==================================================

4. TECNOLOGÍA Y ESTRUCTURA

Analiza el entorno disponible y prepara un proyecto Android reproducible.

Preferencias tecnológicas:

- Kotlin.
- Jetpack Compose.
- Material Design 3 personalizado.
- Arquitectura modular mantenible.
- ViewModel.
- Coroutines y Flow.
- Room para persistencia local cuando sea necesario.
- DataStore para preferencias.
- WorkManager cuando corresponda.
- Android Keystore.
- Gradle Kotlin DSL.
- Dependencias oficiales y mantenidas.

Selecciona versiones estables y compatibles.

Evita frameworks innecesariamente pesados.

La aplicación debe ser verdaderamente nativa. No utilizar una WebView como sustituto de la implementación Android.

Estructura el código separando adecuadamente:

- Presentación.
- Dominio.
- Datos.
- Comunicaciones.
- Seguridad.
- Persistencia.
- Sincronización.
- Notificaciones.
- Componentes visuales reutilizables.

Reutiliza los contratos API existentes.

Evita duplicar en Android los motores estadísticos, financieros y comerciales del servidor.

El backend seguirá siendo la fuente de verdad de las operaciones comerciales y contables.

5. CONEXIÓN CON EL SERVIDOR

Implementa un asistente de configuración inicial.

Debe permitir:

- Introducir la dirección del servidor.
- Comprobar conectividad.
- Validar compatibilidad de versiones.
- Configurar credenciales.
- Verificar autenticación.
- Detectar errores de conexión.
- Mostrar el estado del servidor.
- Cambiar de servidor de forma segura.
- Cerrar sesión.
- Revocar o reemplazar credenciales cuando el backend lo permita.

Preparar compatibilidad con:

- Servidor local.
- Red doméstica.
- VPN privada.
- Servidor remoto mediante HTTPS.

Documenta una arquitectura segura para utilizar el servicio fuera de casa.

Evita la exposición pública innecesaria del backend.

No abras puertos ni despliegues servicios externos durante esta fase.

6. SEGURIDAD Y PRIVACIDAD

Implementa cuando corresponda:

- Protección de secretos mediante Android Keystore.
- Autenticación biométrica opcional.
- Bloqueo automático configurable.
- Protección de información financiera.
- Validación estricta de certificados.
- Validación de enlaces externos.
- Separación entre permisos de lectura y escritura.
- Protección contra operaciones duplicadas.
- Eliminación segura de datos de sesión.
- Exclusión de información sensible de registros y copias.
- Protección de componentes Android exportados.
- Ocultación opcional del contenido de notificaciones.
- Modo privado para ocultar el capital y los beneficios.

No incluyas secretos reales en el código, repositorio, APK o archivos de configuración publicados.

No desactives la validación TLS.

Cualquier excepción de desarrollo para conexiones locales debe estar aislada de las versiones de producción.

7. SINCRONIZACIÓN Y FUNCIONAMIENTO SIN CONEXIÓN

Implementa una estrategia eficiente de sincronización.

Debe contemplar:

- Caché local.
- Actualizaciones incrementales.
- Cursores persistentes.
- Recuperación de conexiones interrumpidas.
- Reintentos con espera progresiva.
- Prevención de duplicados.
- Recuperación tras cierre inesperado.
- Reconexión al recuperar Internet.
- Indicador de última sincronización.
- Identificación de datos desactualizados.
- Limitación del almacenamiento local.
- Limpieza configurable de caché.

Permite consultar sin conexión los datos previamente sincronizados cuando sea seguro.

Las operaciones financieras pendientes jamás deben aparecer como confirmadas hasta recibir confirmación del servidor.

Evita que dos dispositivos puedan provocar movimientos contables duplicados.

8. PUNTO DE CONTROL 7A

Comprueba:

- Estructura Android.
- Compilación disponible.
- Comunicación con el backend.
- Autenticación.
- Persistencia.
- Sincronización.
- Recuperación de errores.
- Compatibilidad con la API existente.

Guarda el progreso y realiza un commit coherente.

Continúa automáticamente con 7B.

==================================================
FASE 7B — INTERFAZ Y FUNCIONALIDADES COMERCIALES
==================================================

9. IDENTIDAD VISUAL

Diseña una aplicación con calidad comercial.

Nombre visible:

RESALE EMPIRE

Desarrolla:

- Icono adaptativo original.
- Pantalla de inicio.
- Identidad visual coherente.
- Tema oscuro premium.
- Tema claro.
- Tema automático del sistema.
- Tipografía legible.
- Jerarquía visual clara.
- Microinteracciones.
- Transiciones fluidas.
- Estados de carga.
- Estados vacíos cuidadosamente diseñados.
- Mensajes de error comprensibles.
- Componentes reutilizables.

Evita diseños genéricos, interfaces saturadas y exceso de elementos decorativos.

Inspírate en la calidad de aplicaciones financieras profesionales, plataformas comerciales modernas y herramientas avanzadas de gestión empresarial, manteniendo una identidad original.

Utiliza correctamente el espacio disponible, respetando los tamaños táctiles y las áreas seguras del dispositivo.

La aplicación debe estar en español.

Formato monetario europeo en euros y fechas adaptadas a España.

10. NAVEGACIÓN PRINCIPAL

Diseña una navegación móvil eficiente.

Propuesta inicial:

- Inicio.
- Oportunidades.
- Inventario.
- Capital.
- Más.

Permite acceder rápidamente a las notificaciones desde las pantallas principales.

Dentro de Más organiza las funcionalidades restantes.

Adapta la navegación a tablets y pantallas grandes.

Mantén el estado de navegación, filtros y posición de desplazamiento al cambiar de sección cuando sea apropiado.

11. PANEL DE INICIO

Implementa un resumen comercial con:

- Capital inicial.
- Capital disponible.
- Capital invertido.
- Capital reservado.
- Capital recuperado.
- Beneficio realizado.
- Beneficio potencial identificado.
- Rentabilidad.
- Evolución del capital.
- Operaciones abiertas.
- Productos pendientes de venta.
- Oportunidades prioritarias.
- Alertas urgentes.
- Estado del monitor.
- Última actualización.

Incorpora gráficos interactivos y periodos seleccionables.

Permite ocultar los importes financieros mediante un botón de privacidad.

12. EXPLORADOR DE OPORTUNIDADES

Implementa tarjetas de producto profesionales con:

- Fotografía.
- Título.
- Plataforma.
- Categoría.
- Precio actual.
- Precio anterior.
- Coste total.
- Precio estimado de reventa.
- Beneficio neto estimado.
- ROI.
- Puntuación comercial.
- Confianza.
- Riesgo.
- Antigüedad del anuncio.
- Favoritos disponibles.
- Probabilidad de venta.
- Tiempo estimado de venta.
- Disponibilidad.
- Motivos de recomendación.

Añade:

- Búsqueda instantánea.
- Filtros avanzados.
- Ordenación.
- Favoritos.
- Comparación de hasta cuatro oportunidades.
- Actualización manual.
- Paginación eficiente.
- Acceso al anuncio original.
- Historial de precios.
- Galería de fotografías.
- Descarte con motivo.
- Ocultación de oportunidades revisadas.

Conserva las reglas existentes de precios señuelo, anuncios sospechosos, duplicados y capital disponible.

El usuario debe poder modificar el precio mínimo y máximo.

Mantén el precio mínimo inicial de 10 € configurable.

13. FICHA DETALLADA DE PRODUCTO

La ficha individual debe incluir:

- Fotografías ampliables.
- Descripción.
- Características identificadas.
- Marca, modelo y variante.
- Evolución del precio.
- Comparables disponibles.
- Gastos estimados.
- Demanda.
- Competencia.
- Liquidez.
- Riesgos.
- Procedencia y calidad de los datos.
- Explicación de la puntuación.
- Recomendaciones comerciales.
- Estrategia rápida.
- Estrategia equilibrada.
- Estrategia de mayor margen.

Añade una calculadora interactiva que permita modificar hipotéticamente:

- Precio negociado.
- Envío.
- Reparaciones.
- Comisiones.
- Otros gastos.
- Precio de venta esperado.

Actualiza la rentabilidad y el beneficio estimado sin modificar el libro contable real.

Muestra claramente cuándo faltan datos suficientes.

14. CAPITAL Y CONTABILIDAD

Permite gestionar:

- Capital inicial editable.
- Capital disponible editable.
- Reserva.
- Presupuesto máximo.
- Límites por categoría.
- Precio mínimo.
- Compras.
- Ventas.
- Reparaciones.
- Gastos.
- Devoluciones.
- Pérdidas.
- Ajustes manuales.
- Historial de movimientos.
- Beneficios realizados.
- Capital inmovilizado.

Cualquier modificación financiera debe mostrar previamente:

- Saldo actual.
- Importe del movimiento.
- Saldo resultante.
- Consecuencias de la operación.

Mantén todos los controles transaccionales e idempotentes implementados en el backend.

La modificación manual del capital no debe generar beneficios ficticios.

Los cambios deben actualizar los límites de búsqueda y las recomendaciones correspondientes.

15. INVENTARIO INTELIGENTE

Permite consultar y gestionar:

- Productos comprados.
- En tránsito.
- Recibidos.
- En revisión.
- En reparación.
- Preparados para venta.
- Publicados.
- Reservados.
- Vendidos.
- Devueltos.
- Pérdidas.

Incluye cuando exista soporte:

- Fotografías.
- Coste acumulado.
- Días en inventario.
- Precio de equilibrio.
- Valor estimado.
- Depreciación.
- Beneficio potencial.
- Gastos adicionales.
- Historial de estados.
- Notas.
- Recomendaciones comerciales.

Respeta las transiciones válidas de inventario.

16. INTELIGENCIA COMERCIAL

Integra las funcionalidades existentes de:

- Descubrimiento de mercados.
- Productos con mayor rotación.
- Categorías emergentes.
- Saturación.
- Competencia.
- Demanda.
- Tendencias.
- Evolución histórica.
- Optimización de cartera.
- Diversificación.
- Predicciones.
- Evaluación de estrategias.
- Rendimiento de los modelos.

Diseña visualizaciones adecuadas para pantallas pequeñas.

Diferencia expresamente:

- Datos observados.
- Datos verificados.
- Datos estimados.
- Datos derivados.
- Datos sintéticos.
- Datos desconocidos.

17. RESTO DE FUNCIONALIDADES

Garantiza acceso móvil a las 13 secciones desarrolladas en la fase 6:

1. Inicio.
2. Oportunidades.
3. Mercados.
4. Inteligencia comercial.
5. Capital.
6. Inventario.
7. Operaciones.
8. Favoritos.
9. Notificaciones.
10. Rendimiento.
11. Simulador.
12. Sistema.
13. Configuración.

Adapta cada sección al entorno móvil.

El simulador debe permanecer completamente aislado de la contabilidad real.

El usuario debe poder consultar el estado del servidor, iniciar o detener el monitor cuando tenga permisos suficientes y modificar las configuraciones disponibles.

18. ACCESIBILIDAD

Incluye:

- Compatibilidad con TalkBack.
- Descripciones de elementos relevantes.
- Escalado de texto.
- Contraste adecuado.
- Controles táctiles accesibles.
- Navegación coherente.
- Compatibilidad con reducción de animaciones.
- Información comprensible sin depender exclusivamente del color.

19. PUNTO DE CONTROL 7B

Valida las funcionalidades implementadas.

Comprueba especialmente:

- Navegación.
- Operaciones financieras.
- Filtros.
- Inventario.
- Visualización de fotografías.
- Sincronización.
- Recuperación del estado.
- Manejo de errores.

Actualiza la memoria persistente.

Realiza un commit coherente.

Continúa automáticamente con 7C.

==================================================
FASE 7C — NOTIFICACIONES, OPTIMIZACIÓN Y APK
==================================================

20. NOTIFICACIONES ANDROID

Implementa una arquitectura de notificaciones eficiente y fiable.

Prepara integración con Firebase Cloud Messaging mediante configuración externa opcional.

La aplicación debe poder compilarse y utilizarse sin credenciales Firebase reales, conservando las alternativas disponibles.

Aprovecha la infraestructura de notificaciones desarrollada en la fase 5.

Contempla:

- Notificaciones de nuevas oportunidades.
- Rebajas de precios.
- Cambios de disponibilidad.
- Cambios relevantes en favoritos.
- Alertas de inventario.
- Capital inmovilizado.
- Oportunidades de alta prioridad.
- Incidencias del monitor.
- Errores importantes del servidor.

Ejemplo visual orientativo:

🔥 OPORTUNIDAD EXCEPCIONAL

PlayStation 5 Slim

Compra: 220 €
Coste total: 236 €
Reventa estimada: 350 €
Beneficio estimado: 114 €
ROI: 48,31 %

Puntuación: 94/100

[Ver oportunidad] [Guardar] [Descartar]

Los informes y notificaciones deben reflejar únicamente información disponible y señalar las estimaciones.

Incluye:

- Fotografías cuando estén disponibles.
- Canales configurables.
- Prioridades.
- Sonidos.
- Vibración.
- Horarios de silencio.
- Agrupación.
- Prevención de duplicados.
- Historial.
- Enlaces internos seguros.
- Gestión de permisos.
- Recuperación de notificaciones pendientes.

Evita conexiones permanentes innecesarias que perjudiquen la batería.

Utiliza SSE cuando la aplicación esté activa si resulta técnicamente apropiado.

Respetar las restricciones de segundo plano de Android.

Documentar las particularidades de Xiaomi y HyperOS que puedan afectar a las entregas.

No prometas entrega instantánea cuando dependa del sistema operativo, red o configuración externa.

21. OPTIMIZACIÓN

Establece objetivos de rendimiento y mide los resultados posibles.

Prioriza:

- Apertura rápida.
- Desplazamiento fluido.
- Carga progresiva.
- Caché eficiente de imágenes.
- Redimensionamiento de fotografías.
- Paginación.
- Reducción de recomposiciones innecesarias.
- Cancelación de solicitudes obsoletas.
- Consumo mínimo en segundo plano.
- Ausencia de actividad innecesaria en reposo.
- Tamaño razonable del APK.
- Ausencia de fugas de memoria.

Evita cargar miles de anuncios simultáneamente.

Comprueba escenarios con 1.000, 10.000 y, cuando resulte viable, mayores volúmenes de registros sintéticos.

22. PRUEBAS

Añade pruebas automatizadas específicas para Android.

Incluye cuando sea técnicamente viable:

- Pruebas unitarias.
- Pruebas de ViewModel.
- Pruebas de repositorios.
- Persistencia.
- Migraciones locales.
- Autenticación.
- Sincronización.
- Reconexión.
- Respuestas parciales.
- Errores HTTP.
- Sesiones caducadas.
- Operaciones duplicadas.
- Pérdida de conexión durante una operación.
- Notificaciones.
- Recuperación tras cierre.
- Navegación.
- Interfaces Compose.
- Compatibilidad entre Android y backend.

Conserva las 176 pruebas anteriores.

No elimines ni debilites pruebas para ocultar regresiones.

Ejecuta la suite integral al finalizar.

Corrige las regresiones detectadas.

23. VALIDACIÓN VISUAL

Si el entorno permite utilizar emuladores Android, comprueba:

- Teléfonos pequeños.
- Teléfonos estándar.
- Teléfonos grandes.
- Tablets.
- Tema claro.
- Tema oscuro.
- Texto ampliado.
- Diferentes orientaciones cuando proceda.

Genera una selección representativa de capturas reales de la aplicación ejecutándose.

Prioriza las pantallas principales.

No es necesario generar 90 capturas nuevamente.

No presentes imágenes conceptuales o simulaciones como capturas reales del APK.

24. COMPILACIÓN Y ENTREGA DEL APK

Intenta preparar y verificar el entorno Android necesario.

Comprueba la disponibilidad de:

- JDK compatible.
- Android SDK.
- Gradle.
- Build Tools.
- Herramientas de pruebas.
- Emulador y aceleración disponibles.

Gestiona las dependencias necesarias mediante fuentes oficiales y confiables.

Si una herramienta no está disponible, intenta alternativas legítimas y reproducibles.

Objetivo prioritario:

Generar un APK de pruebas instalable en mi Xiaomi Redmi 15 5G.

Nombre orientativo:

ResaleEmpire-v1.0-phase7-debug.apk

Cuando sea posible, entrega:

- APK descargable.
- SHA-256.
- Tamaño del archivo.
- Versión.
- Identificador de aplicación.
- Compatibilidad Android.
- Instrucciones de instalación.
- Instrucciones de conexión con el servidor.
- Procedimiento de actualización.
- Procedimiento de desinstalación.

Prepara también la configuración de compilación release.

No publiques claves privadas.
No generes una identidad definitiva de firma comercial sin coordinación.
No publiques la aplicación en Google Play.

Si el entorno impide compilar localmente, prepara un flujo reproducible de GitHub Actions con permisos mínimos para generar el APK mediante ejecución manual y conservarlo como artefacto.

No confundas la existencia de un proyecto compilable con una compilación realmente verificada.

25. MODO DEMOSTRACIÓN

Implementa un modo demostración local aislado y claramente identificado que permita explorar la aplicación incluso antes de configurar un servidor real.

Incluye datos sintéticos variados de:

- Ordenadores.
- Tarjetas gráficas.
- Teléfonos.
- Consolas.
- Componentes informáticos.
- Bicicletas.
- Herramientas.
- Electrodomésticos.
- Otras categorías comerciales.

Debe permitir comprobar visualmente las principales pantallas y flujos compatibles.

Los datos de demostración jamás deben mezclarse con operaciones, capital, estadísticas ni aprendizaje comerciales reales.

==================================================
26. RESTRICCIONES GENERALES
==================================================

- No ejecutar compras reales.
- No realizar ventas reales.
- No enviar mensajes a vendedores.
- No utilizar credenciales reales innecesariamente.
- No realizar despliegues públicos.
- No modificar las ramas de preservación.
- No romper la compatibilidad con el panel web.
- No sustituir funcionalidades existentes por demostraciones.
- No inventar resultados de pruebas.
- No declarar verificaciones que no se hayan ejecutado.
- No introducir costes externos sin autorización.
- No iniciar la fase 8.

Mantén los conectores existentes y sus límites documentados.

==================================================
27. DOCUMENTACIÓN Y MEMORIA PERSISTENTE
==================================================

Actualiza los documentos relevantes existentes.

Añade:

- ANDROID_SETUP.md
- ANDROID_ARCHITECTURE.md
- ANDROID_SECURITY.md
- ANDROID_TESTING.md
- PHASE_7_PROGRESS.md
- PHASE_7_REPORT.md

Documenta:

- Arquitectura.
- Instalación.
- Configuración.
- Compilación.
- Comunicación con el servidor.
- Seguridad.
- Notificaciones.
- Funcionamiento sin conexión.
- Limitaciones.
- Pruebas.
- Procedimientos de recuperación.
- Trabajo pendiente para la fase 8.

Mantén la documentación concisa y útil para futuras sesiones y auditorías.

==================================================
28. ENTREGA FINAL
==================================================

Al completar la fase 7, presenta un informe con:

1. Estado real de los bloques 7A, 7B y 7C.
2. Arquitectura implementada.
3. Funcionalidades disponibles.
4. Funcionalidades pendientes.
5. Pruebas ejecutadas y resultados reales.
6. Compatibilidad con el backend.
7. Rendimiento medido.
8. Capturas disponibles.
9. APK descargable, si se ha generado.
10. Procedimiento de instalación.
11. Limitaciones técnicas.
12. Estado de GitHub.
13. Commit final.
14. Preparación para la auditoría independiente.
15. Trabajo pendiente para la fase 8.

Publica los cambios en la rama work y conserva abierta la PR #1.

Cuando termines, detente antes de la fase 8.

==================================================
INSTRUCCIÓN FINAL
==================================================

Quiero una aplicación Android profesional, funcional y preparada para evolucionar hacia un producto comercial real.

Toma decisiones técnicas razonables de forma autónoma.

No reduzcas la calidad por ahorrar cuota. Ahorra cuota evitando trabajo redundante.

Si una funcionalidad depende de credenciales externas, hardware físico o infraestructura todavía no disponible, desarrolla todos los componentes independientes posibles, utiliza pruebas controladas y documenta exactamente lo que falta.

No abandones el resto del desarrollo por un bloqueo parcial.

Empieza ahora por la fase 7A y continúa automáticamente con 7B y 7C mientras dispongas de recursos.

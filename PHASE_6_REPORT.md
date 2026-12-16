# RESALE EMPIRE V1.0 · Fase 6

Código validado en `52efab2`, descendiente de `f42860e907ec815b8b8cb6b0386028c5e8b73a49`. El trabajo de esta fase se limita al panel web local, sus contratos y su verificación. La auditoría independiente sigue pendiente. La fase 7 queda sin iniciar.

[Expediente visual de demostración](docs/phase6/visual.zip) · [Mediciones y resultados](docs/phase6/validation.txt) · [Sistema de diseño](DESIGN_SYSTEM.md) · [Contratos para Android](ANDROID_HANDOFF.md)

## Uso y cobertura

| Sección | Funciones y procedencia |
|---|---|
| Inicio | Caja, inversión a coste, beneficio realizado, ROI, oportunidades, actividad y señales accionables. La serie UTC se reconstruye del diario. La cartera se valora solo donde hay referencias. Las prioritarias del resumen son elegibles con ≥80 puntos y antigüedad de hasta dos horas |
| Oportunidades | Tarjetas, lista detallada y tabla. Búsqueda con espera de 260 ms, 20 criterios además del texto libre y 13 órdenes antes de paginar. Compara de dos a cuatro anuncios entre páginas. La ficha reúne fotos bajo petición, costes, probabilidad, escenarios, explicación, alternativas de la página, historial y comparables. Decisiones personales vinculadas a una predicción registrada |
| Mercados | Clasificación por procedencia, competencia, margen estimado, riesgo, actividad y tendencias. Navegación a la categoría o al producto. Las propuestas de descubrimiento conservan la evidencia y cobertura calculadas |
| Inteligencia | Hasta 30 variantes activas por ventas a 30 días. Oferta, ventas fechadas, rotación, meses de oferta, tres valores de la distribución de precios confirmados y estimaciones a 1, 3, 7, 14 y 30 días. Los detalles muestran muestra, censura, seguimiento, estacionalidad e intervalos donde existen |
| Capital | Inicial y disponible independientes. Ajustes con confirmación y vista previa del saldo. Exposición, flujos y optimizador con siete niveles de 100 a 10.000 € y una cifra adicional. Composición, recuperación, concentración y riesgo. Etiqueta de búsqueda exhaustiva o aproximación según el motor |
| Inventario | Historial de etapas, adquisición, gastos, equilibrio, plazo, depreciación, objetivos y recomendaciones. Compra, gasto, reparación, mantenimiento, incidencia, venta y devolución mediante el libro existente. Liquidado solo para unidades vendidas |
| Operaciones | Diario paginado con filtros temporales, categoría, producto, plataforma, movimiento y resultado. Diferencia de beneficio frente a previsión y descarga JSON con corte de secuencia. Sin token, identificadores de petición, texto de incidencias ni cuerpo del movimiento |
| Favoritos | Persistencia, disponibilidad, última observación, historial y avisos vinculados. Rebajas como suma de descensos confirmados en el histórico conservado, independiente de las subidas posteriores |
| Notificaciones | Búsqueda y filtros por tipo, prioridad, anuncio, lectura y transporte. Agrupación por día o tipo dentro de la página. Lectura individual reversible y masiva hasta el último id conocido. Aceptación de Telegram separada de lectura. Umbrales, horario y límites configurables |
| Rendimiento | Resultados por origen, categoría, plataforma y estrategia. Duración, errores, selección, deriva, degradación, versiones y evaluación temporal. Confirmación manual de cambios. Laboratorio de declaraciones en bloque independiente |
| Simulador | Reproducción de históricos y comparación de hipótesis con caja, reserva, periodo UTC, estrategia, cuota por categoría, semilla, ejecución, venta, reparación, comisión y variación de mercado. Curva de caja y posiciones virtuales sin escrituras en el libro |
| Sistema | Arranque, pausa, consulta manual, latido, siguiente consulta programada, salud de fuentes, tiempos, cuotas locales, cobertura, uso de IA, cola y almacenamiento SQLite |
| Configuración | Tema, estrategia, límites globales y de categoría, búsquedas, proveedores, IA, avisos, privacidad y procedimiento local de copia. Los secretos continúan en el servidor |

### Cómo interpretar las cifras

El capital del gráfico es caja más inventario a coste. El beneficio se reconoce al vender y se revierte al devolver. La caja cambia con los ajustes manuales, el beneficio comercial no. Los ingresos corresponden a entradas por venta y las salidas incluyen compras, costes y reembolsos. Las curvas muestran cierres de fechas UTC con actividad y agrupan a un máximo de 180 puntos. Los valores acumulados incluyen movimientos anteriores al rango. Las barras por categoría comparan magnitudes y conservan el signo en la etiqueta.

El precio de compra, el coste completo, la salida conservadora y la mediana de ventas son magnitudes diferentes. El comparador usa la evidencia de cada alternativa por separado. Una muestra insuficiente no se transforma en una probabilidad nula. El filtro por probabilidad excluye resultados desconocidos incluso si se pide un mínimo de cero. Las fechas sin venta confirmada siguen las reglas de censura de [PREDICTION.md](PREDICTION.md). El saldo de la demo pertenece a una base desechable. Registrar manualmente una compra desde una ficha sintética sí modifica el libro del operador si se confirma. Para ensayos utilizar otra base o el simulador.

## Arquitectura

- HTML semántico, CSS con tokens y JavaScript servido localmente. Sin frameworks, fuentes remotas, SDK ni nuevas dependencias de ejecución. El símbolo e iconos son SVG propios. Se mantuvieron analytics.js, commercial.js, tracking.js y performance.js y sus cálculos de negocio.
- shell.js define rutas por fragmento, menú móvil, tema, iconos, formularios, tablas y mensajes. reports.js construye series navegables, distribución y diario. explore.js mantiene filtros, comparación y detalle. areas.js conecta las demás vistas. app.js conserva autenticación, eventos, configuración y movimientos. Las respuestas obsoletas de búsqueda se cancelan o se ignoran. El tema y la presentación se guardan por navegador.
- El HTML y los recursos públicos están limitados a una lista explícita. Los campos externos se insertan como texto. Las fotos externas requieren una acción del usuario, URL HTTPS de un CDN permitido y política de referente vacía. Se conserva CSP sin scripts ni estilos inline. El formulario del token se limpia tras el envío y las lecturas privadas usan Bearer en memoria.
- GET /api/dashboard admite filtros validados y `rows_only=true`. Para ordenar y filtrar se calculan los comparables de toda la identidad de las filas visibles, se mantiene el contexto de la competencia y se omiten los informes globales. La primera comparación de rutas descubrió la pérdida de `cheaper` y `popularity`. Se corrigió el orden de la anotación del catálogo. La prueba compara el contenido completo por los 13 órdenes.
- La selección se mantiene por id y se reconsulta cuando queda fuera de página. Los filtros comerciales guardados continúan definiendo el universo de exploración. El resumen de negocio abarca las oportunidades elegibles del catálogo. Las fichas y las hipótesis son instantáneas de la consulta. Una compra usa la revisión y las validaciones del libro.
- SSE sigue la revisión del monitor. Al reconectar se vuelve a leer aunque el contador se repita. El panel evita repetir la carga inicial ante la misma revisión. Los cambios globales refrescan el panel paginado y la ruta activa. Los informes de caja se almacenan en memoria por revisión e intervalo. La lectura del laboratorio se solicita al acceder y al cambiar de ámbito.
- `panel.py` agrega consultas de avisos, seguimiento, resumen y etapas. `statement.py` reconstruye los saldos y limita el contrato de exportación. La ampliación `panel_schema` v1 crea `read_notices`, `stock_steps` e índices de etapas y rebajas. Conserva la versión base y las extensiones previas. Una lectura no altera el transporte. El cambio manual de etapa exige revisión contable y último paso coincidentes bajo bloqueo de escritura. Cada etapa automática se confirma en la transacción del movimiento y respeta reintentos.
- domain.py y ebay.py admiten localidad y hasta ocho fotos adicionales validadas. demand.py y commercial.py exponen resultados ya calculados y series de cierres. simulator.py registra la curva y el inventario virtuales al corte. No se modificaron los criterios de promoción, el algoritmo de precios ni el asignador. El contrato detallado está en [ANDROID_HANDOFF.md](ANDROID_HANDOFF.md).

## Resultados reproducibles

**176 pruebas de unittest superadas en 19,915 s**, con las 161 heredadas y 15 nuevas en tests/test_panel.py. Las verificaciones de navegador se ejecutaron aparte. Se adaptó el recorrido anterior a la navegación por secciones y se mantuvieron sus comprobaciones, incluida la prueba de texto malicioso.

| Prueba | Resultado medido |
|---|---|
| Migración y recuperación | Astra, Neon, fase 4 consolidada y fase 5. Restauración, reapertura, integridad, reintento idempotente y conservación de predicciones. Se probaron etapas, lectura y favoritos en copia restaurada |
| Concurrencia y contabilidad | Un único cambio ante dos ediciones de la misma etapa. Reversión completa al simular fallo de escritura. Compra, costes, venta con pérdida, devolución y reventa. Verificación de corte del diario y simulación sin fuga al futuro |
| Chromium 156.0.8078.79 | Recorrido anterior a 390 y 1280 px. Nuevo recorrido por las 13 vistas, detalle y comparador a 320, 360, 390, 412, 768, 1024, 1280 y 1920 px. Comprobaciones de ancho de página y de diálogos |
| Interacciones | Filtros, cambios de vista y tema, teclado del gráfico, comparación entre búsquedas, galería fallida sin salida externa, exportación de 28 ventas sintéticas, lectura, inventario, cancelación, carteras, simulación, recuperación de 503 y reconexión SSE con la misma revisión |
| Accesibilidad | axe-core 4.10.3, 52 recorridos de sección, dos temas y dos anchos. Una región desplazable sin foco detectada inicialmente. Corregida. Cero infracciones automáticas en la repetición |
| Estáticos y paquetes | Ruff, formato, compileall, node --check, git diff --check y pip check correctos. pip-audit sobre ambos archivos bloqueados sin vulnerabilidades conocidas comunicadas |
| Docker y Compose | Construcción, validación de configuración, usuario 10001, sin red, raíz de solo lectura y sin capacidades. Salud, autenticación, recursos del panel, lectura, saldo, escenarios y persistencia de monitor, favorito y lectura tras reinicio |
| Monitor y alertas | 1440 ciclos acelerados, 10080 observaciones, 6 reaperturas, un aviso, 9,272 s. 30 arranques locales hasta receptor simulado, mediana 23,51 ms y p95 36,67 ms |
| Predicción y asignación | Ensayo sintético con 24 unidades de entrenamiento y 24 de prueba. En 50 lotes de 14 se reprodujo el óptimo. En el caso adverso de diversificación tardía la utilidad aproximada fue 536,72 y la exacta 615,53 |

### Rendimiento observado

Comparación secuencial sobre el mismo ejecutor. Base extraída de f42860e y comprobada contra Git. Mismo intérprete, Chromium y scripts finales. La carga de interfaz utiliza 1000 anuncios sintéticos, tres pestañas nuevas y cinco cambios de orden por pestaña. Medianas locales. «Panel utilizable» termina con sesión y primera página construidas. No espera informes secundarios ni equivale a una métrica de interacción en Android físico.

| Métrica | Fase 5 | Fase 6 |
|---|---:|---:|
| Abrir y rellenar el acceso | 157,39 ms | 246,99 ms |
| Inicio hasta panel utilizable | 550,79 ms | 571,00 ms |
| Cambio de orden | 223,77 ms | 183,30 ms |
| Memoria JS retenida tras recolección | 2.537.628 B | 2.669.472 B |
| Peticiones hasta panel / tras ordenar | 10 / 15 | 14 / 19 |
| HTML, JS y CSS en disco | 74.958 B | 185.903 B |
| Ingesta y panel, 30 ciclos de 400 anuncios | 105,44 ms | 111,07 ms |
| p95 de los 30 ciclos | 220,04 ms | 206,43 ms |
| SQLite tras carga comparable | 3.317.760 B | 3.338.240 B |
| RSS máximo del proceso de comparación | 46.344 KiB | 46.316 KiB |

El nuevo panel tardó 20,21 ms más en abrir y 40,47 ms menos al reordenar. El coste mayor de la carga inicial coincide con cuatro solicitudes adicionales y 110.945 B más en recursos. En la nueva interfaz se midieron 98,10 ms de mediana para navegar y 295,86 ms al buscar en 13 anuncios, incluida la espera de escritura. Las cifras varían según la carga del ejecutor. El archivo de resultados incluye también una ejecución de rendimiento concurrente con otras pruebas. Esta muestra no acredita una mejora universal ni rentabilidad comercial.

### Repetición

Usar Python 3.12 y las dependencias con hashes del README. Ejecutar en un entorno de pruebas sin secretos reales. Chromium debe estar instalado. Los scripts de navegador usan servidores en bucle local, tokens efímeros y SQLite temporal.

```bash
python -m unittest discover -v
python -m tests.browser
python -m tests.interactions
python -m tests.visual /tmp/resale-capturas
python -m tests.ui_lab
python - < tests/comparison.py
python -m tests.prediction_demo
python -m tests.benchmark_phase4
python -m tests.benchmark_notifications
python -m pip check
python -m compileall -q empire tests security.py
ruff check .
ruff format --check .
for file in empire/static/*.js; do node --check "$file"; done
git diff --check
pip-audit --disable-pip --require-hashes -r requirements.txt
pip-audit --disable-pip --require-hashes -r dev.txt
bash scripts/verify-docker.sh
```

Para comprobar migraciones y repetir la comparación histórica, usar exportaciones limpias y temporales.

```bash
temp=$(mktemp -d)
root=$PWD
for ref in 846f846 5e53823 ebd8bf4 f42860e; do
  mkdir "$temp/$ref"
  git archive "$ref" | tar -x -C "$temp/$ref"
done
python -m tests.check_migrations "$temp/846f846" "$temp/5e53823" "$temp/ebd8bf4"
python -c 'from tests.check_migrations import check; import sys; check(sys.argv[1],"fase5")' "$temp/f42860e"
(cd "$temp/f42860e" && python - < "$root/tests/ui_lab.py" && python - < "$root/tests/comparison.py")
```

axe-core fue una herramienta temporal de verificación. Prettier 3.5.3 se usó para dar formato fuera del proyecto. Ninguna de las dos se incluye en la aplicación.

```bash
audit=$(mktemp -d)
npm install --prefix "$audit" --ignore-scripts --no-audit --no-fund axe-core@4.10.3
python -m tests.accessibility "$audit/node_modules/axe-core/axe.min.js"
```

## Expediente y riesgos pendientes

El ZIP contiene 90 PNG y un archivo de contexto. Se capturaron las 13 secciones más ficha y comparador, oscuro y claro, a 390×844, 768×1024 y 1280×880. Las imágenes representan la ventana visible con datos sintéticos. Se revisó visualmente una selección de los tres formatos. Se compactaron filtros y controles móviles, se revisó el ajuste de las etapas y se retiró información repetida de la ficha. SHA-256 del archivo `c7322a0b73a73ba386061b70c5a5702ddb386033debba649f2255b416709e40f`.

- Auditoría externa pendiente. Sin despliegue, compraventa real, Telegram real, llamadas de IA ni validación con credenciales de plataforma. Las muestras sintéticas no permiten inferir precisión comercial.
- Navegador de escritorio con tamaños de pantalla emulados. Falta validar en Android físico, TalkBack, lectores de pantalla de escritorio, zoom y otras familias de navegador. La prueba de axe no certifica WCAG 2.2 AA.
- El libro es único y local. No hay cuentas por operador, cifrado del archivo exportado ni custodia de copias desde el navegador. La fecha de última copia queda sin verificar. Proteger los JSON y las copias fuera del servicio.
- La reconstrucción del diario recorre movimientos y la exportación reúne las páginas en memoria. Para libros muy largos medir memoria antes de exportar. Las consultas parciales siguen valorando el catálogo local. Las vistas globales reciben una instantánea paginada tras cambios SSE.
- La detección de inactividad se basa en los últimos ciclos disponibles. Ni una cuota estimada ni la aceptación del mensaje por el transporte prueban disponibilidad continua o lectura humana. Persisten los límites de cobertura y reintento de [MONITORING.md](MONITORING.md).
- Las galerías dependen de fotos compatibles suministradas por una fuente autorizada. El navegador revela la conexión al CDN al solicitar una imagen. El simulador web requiere JSON de hasta 64 KiB. No se ha iniciado desarrollo nativo.

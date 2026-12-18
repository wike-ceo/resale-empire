# Inteligencia predictiva y demanda · Fase 3

## Lectura del panel

Abre **Demanda, liquidez y asignación de capital** para comparar productos y categorías. En **Demanda y estrategias** de cada ficha se muestran ventas por ventana, oferta, cobertura, evolución de precios, curva de venta e hipótesis de reventa. **Revisar indicios** reúne las advertencias, la identidad comparada y la mediana de ventas. Contrasta los datos con el historial y la fuente antes de decidir. La revisión manual no invalida automáticamente una alerta de riesgo.

La aplicación presenta una **muestra local parcial**. Una búsqueda completa según un proveedor puede omitir otros mercados, anuncios antiguos, ventas fuera de su cobertura o unidades retiradas entre consultas. Las respuestas parciales solo aportan observaciones positivas. El operador elige las fuentes autorizadas y verifica sus declaraciones de venta. Una ausencia, retirada o reserva nunca equivale a una venta.

| Tipo | Interpretación |
|---|---|
| Observado | Precio o estado comunicado, seguimiento fechado, ventas verificadas declaradas por la fuente y recuentos en la muestra |
| Derivado | Razones, variaciones, índices, percentiles y concentración calculados sobre esa muestra |
| Estimado | Escenarios, probabilidades, plazos, márgenes y recuperación potencial. El capital real cambia únicamente mediante movimientos del operador |
| Desconocido | Se utiliza `null` cuando falta evidencia. La interfaz muestra «Datos insuficientes», «Sin datos», «Sin plazo» o un guion |
| Sintético o sandbox | Origen separado en los grupos de comparables y en los resultados. El sandbox no alimenta el modelo de seguimiento. Los resultados sintéticos solo comprueban el procedimiento |

Consulta también [las fuentes y formatos](IMPORTS.md), [el planificador](MONITORING.md) y [los límites de seguridad](SECURITY.md).

## Ensayo reproducible sin credenciales

Con el entorno de desarrollo activo, `python -m tests.prediction_demo` crea una base temporal, ejecuta la evaluación sintética e imprime JSON. Para inspeccionar además el panel, usa una base nueva de uso exclusivo para la simulación. El generador rechaza rutas existentes.

```bash
python -m tests.prediction_demo --db data/prediction-demo.sqlite3
python -m empire.backtest --db data/prediction-demo.sqlite3 \
    --origin sintético --cutoff 2024-03-01T00:00:00Z --end 2024-05-10T00:00:00Z
```

Para abrir esta base en el panel configura RESALE_TOKEN según el README. Ejecuta en la misma terminal desde la raíz y sin conectores externos.

```bash
RESALE_DB=data/prediction-demo.sqlite3 RESALE_EBAY_MODE=off \
  RESALE_WALLAPOP_JSON= RESALE_EBAY_CSV= RESALE_TELEGRAM_ENABLED=0 \
  RESALE_OPENAI_KEY= RESALE_FIXTURES=fixtures/demo.json python -m empire
```

En la consola portátil de la demo enriquecida hay seguimiento sintético. Las otras fichas ilustran la abstención. La demo ordinaria de siete anuncios conserva las tres ventas sin fecha de esa consola, suficientes para ensayar el flujo comercial anterior. Carece de seguimiento longitudinal suficiente para calcular probabilidades.

## Estadística descriptiva

El motor agrupa por origen, categoría, marca, modelo, variante y características declaradas. Puede combinar plataformas dentro de un mismo origen. Las identidades ambiguas quedan sin resolver. El precio activo de una oferta jamás acredita una venta.

- Las ventanas de 7, 14, 30, 60 y 90 días cuentan ventas verificadas con fecha incluida entre el instante de consulta menos la ventana y el instante de consulta. Los cálculos temporales usan UTC. Sin ninguna venta fechada utilizable se desconoce el recuento. Con historial fechado un cero significa cero registros en esa ventana. La cobertura de la ventana puede ser incompleta.
- Sea V el número de ventas a 30 días y A el número de ofertas disponibles sin duplicados confirmados. La rotación aproximada es V/(V+A), la demanda por oferta es V/A y la saturación en meses de oferta es A/V. Los denominadores nulos producen valores desconocidos. La oferta actual es una instantánea del stock y puede diferir del stock medio del periodo.
- Se muestran hasta diez días con observaciones de oferta por producto, usando la última cifra de cada día. No se rellenan los días ausentes. Se calculan las medianas de ventas de seis tramos consecutivos de 15 días. Los gráficos de cada anuncio conservan sus precios solicitados por separado.
- Hay señal emergente si los últimos siete días incluyen al menos 1,5 veces las ventas de los siete anteriores y el tramo anterior tenía al menos tres. La tendencia de precio compara dos tramos de 45 días con tres ventas como mínimo en cada uno. Una variación absoluta de al menos el 30 % exige revisión.
- La estacionalidad usa años naturales terminados que tienen ventas en los doce meses. Exige dos años así. Para cada mes promedia las ventas del mes divididas por la media mensual de su año. El índice 1 indica la media. El volumen de captura y cambios de cobertura pueden imitar estacionalidad.
- El índice Herfindahl-Hirschman suma los cuadrados de las cuotas de anuncios por vendedor y plataforma, entre 0 y 1. Se requieren al menos tres anuncios activos e identificadores para todos. Un mismo vendedor en dos plataformas puede contar dos veces.
- Los favoritos por día de antigüedad se calculan hasta la última actualización de la ficha con al menos un día de edad. La velocidad reciente usa las observaciones del historial, según MONITORING.md. Ninguna de las dos señales valida demanda por sí sola.

## Seguimiento y estimación de plazos

El tiempo empieza con la **primera oferta confirmada observada**. Una venta se considera evento solo si el anuncio ya se siguió, su estado es vendido confirmado y se reciben fecha y precio efectivos. La última observación positiva de disponibilidad determina el final del seguimiento sin venta. Se trata como censura por la derecha. Un anuncio observado una sola vez sin duración medible queda fuera del ajuste. El tiempo desde la publicación puede ser mayor que el observado. Se asume que el seguimiento perdido es independiente del tiempo de venta dentro del grupo. Retiradas selectivas, cambios de precio, ventas no comunicadas y visibilidad desigual pueden violar ese supuesto.

La tabla `followup` registra unidad, momento de disponibilidad de la información, fecha observada, identidad del producto, precio pedido, evento y referencia de trazabilidad. En el monitor, la fecha de conocimiento se toma de la captura local y la observación de `updated`. El monitor limita las reconfirmaciones de disponibilidad de una misma unidad a una por hora observada. Los eventos explícitos se procesan inmediatamente. Los datos se agrupan por origen e ID de plataforma o por referencia compartida. Los duplicados detectados y anuncios con riesgos se excluyen del seguimiento automático. Los históricos importados requieren controles de identificación y calidad en origen.

El modelo Kaplan–Meier multiplica en cada instante con ventas el factor 1 − ventas / unidades en riesgo. La probabilidad acumulada es 1 menos esa supervivencia. Los eventos se resuelven antes de retirar las censuras del mismo instante. Los horizontes son 24 horas, 3, 7, 14 y 30 días desde el inicio del seguimiento. Estas probabilidades describen cohortes comparables. No son probabilidades condicionales de venta a partir de hoy de un anuncio que ya lleva semanas activo.

Los mínimos operativos elegidos son 12 unidades con seguimiento, cinco ventas y al menos una unidad censurada. Exigir censura protege frente a archivos que solo recogen éxitos, aunque también puede excluir una cohorte completa ya liquidada. Cada horizonte requiere algún evento anterior o simultáneo y al menos cinco unidades en riesgo justo antes del horizonte. Se evita extrapolar la cola y se omiten los tramos degenerados. La mediana es el primer cruce del 50 %. Los límites de la mediana se obtienen invirtiendo la banda de la curva. Un extremo que nunca cruza queda sin estimar.

Los intervalos puntuales del 95 % usan la varianza de Greenwood y la transformación log-log. Reflejan incertidumbre de muestreo bajo los supuestos del modelo. No corrigen sesgos de selección, dependencia entre anuncios del mismo vendedor, errores de identidad o falta de cobertura. El ajuste utiliza el seguimiento histórico disponible para el producto. Las ventanas recientes se aplican por separado a la demanda y los precios, por lo que un cambio de régimen puede afectar al plazo estimado.

## Reventa y asignación

Para generar escenarios se requiere precio confirmado y al menos tres ventas comparables en 90 días. La demo admite sus comparables sin fecha únicamente para simular los precios. En una serie ordenada de n ventas, se usan índices desde cero. El escenario rápido toma la parte entera de 0,25(n−1), el equilibrado la de 0,5(n−1) y el de mayor margen redondea 0,75(n−1) hacia arriba. Los precios pueden coincidir si las ventas tienen el mismo importe. Los plazos se estiman con cohortes cuyo precio pedido inicial está dentro de ±10 % del objetivo. No se impone que un escenario más barato vaya a venderse antes.

Los escenarios muestran el número de ofertas rivales más baratas, excluyendo la propia ficha. Precios dispersos, rivales más baratos, riesgos, plazos sin soporte o una muestra menor de 12 ventas limitan la confianza. Como máximo se indica confianza moderada en un escenario. La confianza comercial de la regla de fase 1 se muestra por separado.

El coste incluye compra, envío, protección, reparación, gasto fijo de venta y otros gastos. Al precio de reventa se restan además la comisión porcentual y la depreciación porcentual prevista, redondeadas en conjunto al céntimo superior. Son parámetros editables, inicialmente a cero. La depreciación es un descuento del escenario, independiente del plazo. El ROI divide el beneficio neto por el coste. No repitas una comisión en el gasto fijo. El coste de oportunidad es una preferencia para asignar capital y no genera asientos.

El optimizador evalúa el conjunto de oportunidades elegibles de cada origen antes de paginar. Necesita una probabilidad a 30 días. Se aplican caja disponible menos reserva, límites por operación y el tope acumulado opcional de compras nuevas por categoría. Cada unidad aparece una vez. Las carteras de orígenes diferentes son alternativas independientes. Nunca se ordenan compras.

1. El beneficio esperado a 30 días es el margen conservador multiplicado por la probabilidad del producto. El inventario sin vender se considera inmovilizado, sin beneficio realizado ni pérdida imputada. Se muestra la recuperación del principal por horizonte como suma de coste por probabilidad, solo con soporte de todas las unidades elegidas. Los extremos de sensibilidad suman los extremos individuales y carecen de garantía de cobertura conjunta.
2. La puntuación por unidad parte del margen multiplicado por la media entre la probabilidad y su límite inferior. Aplica un factor de rapidez 1 + 7/(7+d), con d igual a la mediana en días, mínimo uno, o 30 si no se identifica. Se muestra además el beneficio esperado dividido por d.
3. La penalización de riesgo es la mitad de la pérdida de estabilidad relativa de precios, más 0,10 por Browse y 0,10 si hay indicios de precio. Tiene tope 0,50. Se multiplica la puntuación por uno menos esa penalización y se resta el coste de oportunidad mensual prorrateado hasta 30 días. Se descartan valores no positivos. Repetir categoría descuenta un 10 % de la puntuación adicional en el orden de utilidad por coste.
4. Se comparan incluir y excluir cada unidad. Si la frontera supera 512 combinaciones se conservan las 384 de mayor puntuación y hasta 128 alternativas de menor coste. El panel señala la aproximación y muestra la mejor compra individual. Esta búsqueda acotada puede omitir el óptimo global. No modela el impacto de revender muchas unidades iguales ni la correlación entre ventas.

## Evaluación cronológica

`python -m empire.backtest` abre SQLite en modo de solo lectura. El corte incluye solo información conocida hasta ese instante. El ensayo evalúa unidades cuya primera observación y conocimiento son estrictamente posteriores al corte. Sus resultados se limitan a la fecha final. No usa el catálogo actual, ventas agregadas ni el último estado de una ficha para reconstruir el pasado. Los modelos se ajustan por identidad y origen. Se puede repetir la ejecución con distintos cortes sobre una copia para evaluar estabilidad temporal.

- El informe separa unidades sin modelo, censuras antes del plazo y casos evaluables. En estos últimos se miden error absoluto medio, Brier, calibración por cinco intervalos de probabilidad y ECE ponderado por tamaño. El error de la mediana en días usa solo ventas resueltas cuando la mediana era identificable. Está sujeto a selección.
- Las referencias son una tasa empírica por producto que incluye las censuras en el denominador y una predicción constante de ausencia de venta. Un Brier menor corresponde a menor error cuadrático.
- Se añade Brier con ponderación inversa de la probabilidad de seguimiento (IPCW). La distribución de censura se estima exclusivamente con entrenamiento. Las observaciones con resultado conocido reciben peso 1/G(t−) en la venta o en el horizonte. Se divide por el total con modelo, incluidas las censuras tempranas. Si se requiere G inferior a 0,05 se omite esa métrica. La comparación ordinaria excluye las censuras tempranas y puede tener sesgo.

### Resultados del ensayo sintético de referencia

Se generaron 24 unidades de entrenamiento y 24 posteriores de un producto ficticio. El grupo posterior desplaza en un día las duraciones. La siguiente tabla reproduce `python -m tests.prediction_demo`. El redondeo corresponde a cinco decimales.

| Días | Evaluables | Censuras tempranas | Brier | Brier empírico | Brier siempre sin venta | ECE | Brier IPCW | Empírico IPCW |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 24 | 0 | 0,00694 | 0,00694 | 0,00000 | 0,08333 | 0,00694 | 0,00694 |
| 3 | 24 | 0 | 0,11202 | 0,11111 | 0,12500 | 0,05147 | 0,12436 | 0,12294 |
| 7 | 20 | 4 | 0,16078 | 0,16007 | 0,20000 | 0,02794 | 0,15272 | 0,15143 |
| 14 | 20 | 4 | 0,21095 | 0,21007 | 0,30000 | 0,03088 | 0,20657 | 0,20467 |
| 30 | 20 | 4 | 0,25022 | 0,25694 | 0,50000 | 0,01471 | 0,24994 | 0,25540 |

La tasa simple obtiene menor error a 3, 7 y 14 días. El modelo obtiene menor error a 30 días. El primer día la referencia constante acierta todos los casos. En el corte de entrenamiento la mediana no llega a identificarse. Con un único producto la calibración de cada horizonte solo ocupa un grupo. **Este ensayo comprueba el procedimiento y no acredita precisión comercial real.**

## Puntos de auditoría

| Invariante | Implementación | Verificación |
|---|---|---|
| Los datos futuros no cambian un ajuste anterior | cohorts.py, backtest.py | test_asof_backtest_no_future_leak |
| Censuras, empates, intervalos y falta de soporte | survival.py | SurvivalTests |
| Idempotencia, migración, trazabilidad y recuperación | storage.py, cohorts.py, maintenance.py | PredictionTests |
| Escenarios, comisiones y revisión de riesgos | market.py, demand.py, catalog.py | test_pricing_and_net_costs, test_anomalies_explained, test_sudden_shift |
| Saldos, límites y ausencia de escrituras contables | portfolio.py | PortfolioTests, test_followup_import_and_rollback |
| Paginación y fallos sin ventas ficticias | ebay.py, pagination.py, fleet.py | tests/test_pagination.py, tests/test_fleet.py |
| DOM, controles y anchos de pantalla | static/analytics.js, static/tracking.js | python -m tests.browser |

## Evaluación posterior

Consultar AUDIT_HANDOFF_PHASE_4.md para las fórmulas de ajuste residual y utilidad. El modelo comercial se ajusta con detecciones y cierres personales vinculados. Las declaraciones de terceros se limitan al laboratorio. Comprobar el campo prospective antes de interpretar una comparación por cierres. Un tamaño insuficiente devuelve métricas nulas.

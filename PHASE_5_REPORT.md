# Fase 5 · Monitorización y entrega de avisos

Base consolidada [ebd8bf4](https://github.com/wike-ceo/resale-empire/commit/ebd8bf4ea018f58a8c415fb011027ab3e1442e53). La [PR #1](https://github.com/wike-ceo/resale-empire/pull/1) se mantiene para revisión. La auditoría independiente sigue pendiente. No se han ejecutado operaciones comerciales, entregas a cuentas externas ni despliegues.

## Qué está operativo

| Función | Comportamiento verificable |
|---|---|
| Proceso continuo | Monitor asíncrono con intención persistente. El trabajador de avisos comprueba el pulso cada 30 segundos y recupera una tarea de consulta finalizada si el operador no pidió pausa. El arranque del proceso tras un fallo del host corresponde al gestor externo. Compose conserva el volumen y usa unless-stopped. |
| Detección | Un ciclo confirmado despierta la entrega sin esperar al siguiente sondeo. El navegador recibe revisiones SSE. La adquisición sigue la frecuencia del archivo o de Browse. Una página incompleta, un error o una ausencia no confirman una venta. |
| Alertas | Oportunidades, nuevos mínimos, cambios de precio y disponibilidad de favoritos, variación de referencias de mercado, antigüedad y depreciación del inventario. Se guarda la evidencia disponible, con origen, precio, coste, margen, ROI, demanda, confianza, motivos y enlaces cuando existen. Para ventas a 7 y 30 días se muestran probabilidades e intervalos solo con soporte suficiente. Se usa tiempo residual cuando hay antigüedad de seguimiento válida. |
| Priorización y control | Urgencia, ROI, demanda, confianza y favorito determinan el orden. Configuración de silencios UTC, avisos críticos, umbrales, pausas, activación por tipo y cupo horario. Los cambios del saldo reactivan la evaluación de entregas suspendidas. Se anulan precios superados y avisos incompatibles con la ficha actual. |
| Transporte | Telegram con texto plano y sin vista previa, plazo, respuesta acotada, clasificación de errores 4xx, retroceso exponencial y espera de cuota 429 persistente. Guarda aceptación y message_id cuando existe. El envío del inventario requiere consentimiento específico. Las pruebas sustituyen el transporte por HTTPX local. |
| Android | Contrato de lectura versión 1. GET /api/notifications con cursor persistente y GET /api/events para revisiones. Clave de lectura opcional, sin acceso a ajustes, panel completo ni registro de movimientos. Cliente nativo, permisos del dispositivo y entrega FCM quedan fuera de esta implementación. |
| Operación y recursos | Estado del ciclo, fallos, conectores sin actividad, ventanas de cuota, primer pendiente y última señal en el panel. Respeta las reservas de IA y los límites persistentes de Browse. Retención de avisos secundarios, índices de cola y ventana horaria. El historial de oportunidades y predicciones queda preservado. |

El procedimiento para configurar cada control y el contrato de consulta figuran en [MONITORING.md](MONITORING.md). Revisar [SECURITY.md](SECURITY.md) antes de utilizar secretos. Las fichas y los avisos locales se conservan incluso sin Telegram en las condiciones descritas en la guía.

## Flujo y recuperación

1. Fleet consulta fuentes autorizadas. Store valida la instantánea, calcula señales y guarda la observación, la oportunidad si procede, la predicción y sus avisos en una transacción. Si falla la inserción del aviso se revierte el lote. El seguimiento del inventario comprueba el tiempo incluso sin respuestas del conector.
2. La extensión alert_schema v1 añade favorites, notice, signal_state, transport_calls y service. La migración copia el estado de outbox y conserva la asociación por número de oportunidad. Las señales auxiliares usan secuencias negativas internas. El cursor público utiliza id creciente de notice. Las alertas anteriores quedan identificadas como históricas, sin construir pronósticos retrospectivos.
3. dispatch selecciona una entrega permitida en BEGIN IMMEDIATE. Antes de emitir una compra vuelve a evaluar saldo, estado, identidad, precio y señales de riesgo. Una reserva exclusiva de 60 segundos y el registro previo del intento limitan carreras. Se libera el bloqueo antes de acceder al transporte. Las respuestas tardías de reservas sustituidas no sobrescriben el resultado. Una reserva abandonada vuelve a estar disponible al caducar. El presupuesto es de cinco intentos, también si se interrumpe el proceso.
4. Los intentos fallidos transitorios esperan 10, 20, 40 y 80 segundos, ampliables por cuota. La aceptación impone una separación mínima de un segundo. La pausa global y la cuota persisten al reabrir la base. No se garantiza entrega exactamente una vez si el servicio remoto aceptó un mensaje antes de perderse el acuse local. El identificador de Telegram no confirma lectura. Un evento del historial local y una aceptación de transporte son hechos independientes.

## Resultados locales medidos

| Prueba | Resultado |
|---|---|
| Suite completa | 161 de 161 en 16,574 s. Conserva las 144 de la consolidación y añade 17 de fase 5. |
| Migración y restauración | Bases temporales generadas por 846f846, 5e53823 y ebd8bf4. Verificados saldo, compra idempotente, avisos, pausa tras restauración, claves externas, integridad y reapertura. |
| Chromium 156.0.8078.79 | 390 y 1280 px. Seguimiento y retirada de favorito, horario y límite persistentes, alertas, intervalos, controles anteriores, cierre de sesión y ausencia de desbordamiento en los puntos comprobados. |
| Carga de 1000 anuncios | Ingesta 0,148 s, panel 0,119 s. |
| Trabajo común de comparación | 30 ciclos de 400 artículos. Mediana 111,59 ms, p95 157,02 ms. SQLite 3317760 bytes y RSS máximo 45932 KiB en el punto de medida. P95 superior a los 148,63 ms medidos en la consolidación. No se concluye una mejora general de rendimiento. |
| Latencia local | 30 arranques independientes. Desde la llamada de consulta de siete anuncios de archivo hasta la entrada en un receptor simulado, mediana 24,27 ms y p95 35,13 ms. Excluye la espera del proveedor, red y dispositivo. |
| Repetición acelerada | 1440 ciclos, 10080 observaciones, seis reaperturas, un aviso, 8,731 s, SQLite 2945024 bytes e integrity_check correcto. No es una ejecución de 24 horas. |
| Predicción y asignación sintéticas | 24 casos de entrenamiento y 24 de prueba. A 30 días, 20 evaluables, Brier 0,250216 frente a 0,256944 de referencia. Sin casos para MAE de mediana. En 50 carteras de 14 alternativas se alcanzó la utilidad exacta, pero el caso adverso sigue en 536,72 frente a 615,53. |
| Estáticos y dependencias | compileall, pip check, Ruff, formato de 70 archivos, node --check para todos los JS, git diff --check y pip-audit para requirements.txt y dev.txt correctos. Sin vulnerabilidades conocidas reportadas por esas consultas. |
| Docker y Compose | Construcción local, UID 10001, raíz de solo lectura, red aislada, capacidades retiradas y no-new-privileges. Salud, rechazo 401, siete anuncios, ocho escenarios sin cambiar el libro y reinicio con monitor activo, trabajador, favorito, predicción y un aviso persistentes. |

Durante una ejecución intermedia se modificó el script de comprobación de Docker mientras Bash lo leía y falló con `crt: command not found` tras construir la imagen. Se repitió el script íntegro y después la validación completa con el fichero estable. Ambas ejecuciones posteriores terminaron correctamente.

## Reproducción

Usar el entorno de README y un directorio temporal. Desactivar transporte externo, IA y credenciales de plataforma. No ejecutar con una base comercial. Los análisis de dependencias y la compilación pueden consultar repositorios públicos.

```bash
unset RESALE_OPENAI_KEY RESALE_BOT_TOKEN RESALE_CHAT_ID RESALE_FEED_TOKEN RESALE_WALLAPOP_JSON RESALE_EBAY_CSV
export RESALE_EBAY_MODE=off RESALE_TELEGRAM_ENABLED=0
d=$(mktemp -d)
for rev in 846f846 5e53823 ebd8bf4; do
  mkdir "$d/$rev"
  git archive "$rev" | tar -x -C "$d/$rev"
done
python -m tests.check_migrations "$d/846f846" "$d/5e53823" "$d/ebd8bf4"
python -m unittest discover -v
python -m tests.browser
python -m tests.prediction_demo
python - < tests/comparison.py
python -m tests.benchmark_phase4
python -m tests.benchmark_notifications
python -m compileall -q empire tests security.py
python -m pip check
ruff check .
ruff format --check .
for file in empire/static/*.js; do node --check "$file"; done
pip-audit --disable-pip --require-hashes -r requirements.txt
pip-audit --disable-pip --require-hashes -r dev.txt
bash scripts/verify-docker.sh
```

## Validación externa pendiente

No se ha medido la latencia desde la publicación de un anuncio hasta un teléfono. Los conectores disponibles usan sondeo. La cobertura, precisión, demora y estabilidad de cuotas reales, facturación de IA, entrega real, duplicados por acuse perdido, cambio de reloj, agotamiento de disco y resistencia durante varios días requieren pruebas adicionales. Los tiempos dependen de la máquina y la muestra. El cálculo del panel y la revalidación recorren el catálogo local. La permanencia del diario aumenta la base con el tiempo. El token de lectura da acceso a información sensible. No hay despliegue de producción, funcionamiento multiusuario ni inferencia de rentabilidad comercial desde los casos generados. Mantener el proyecto detenido antes de fase 6 a la espera de la revisión independiente.

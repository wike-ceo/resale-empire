# Consolidación de fase 4

Base 474fe85, padres 846f846 (Astra) y 5e53823 (Neon). Se revisó la integración provisional en work y se resolvieron los cinco conflictos de índice. Los originales se mantienen en archive/phase-3, phase-4/astra y phase-4/neon. La comparación es interna. La auditoría externa permanece pendiente.

## Matriz de decisiones

| Área | Diferencia funcional | Elección y límite |
|---|---|---|
| Arquitectura y persistencia | Astra enlazaba predicción y diario. Neon aceptaba importaciones con resultados y metadatos separados | Conservar ambos contratos con una sola fuente de caja. Migrar decisions de Astra a reviews, sin reconstruir predicciones de alertas antiguas de Neon. Evitar el cambio de nombre indiscriminado de tablas de la integración provisional. |
| Seguridad y API | Ambas parten de la autenticación local. Los nuevos comandos necesitaban el mismo control de cuerpo y origen | Unificar rutas por modelos estrictos, conservar SSE, CSP, límite de 64 KiB y validación de enlaces. Las pruebas utilizan transporte privado local. |
| Contabilidad y decisiones | Astra verifica unidad, precio, revisión y vinculación. Los resultados importados de Neon permiten representar devoluciones e incidencias de otra procedencia | Un diario idempotente y transaccional, motivos inmutables, imports sin efecto contable. Rechazar cierres incoherentes, repetición de una compra y corrección de predicciones. |
| Predicción y regularización | Astra ajusta el error del beneficio por niveles con contracción. Neon ajusta multiplicadores de reventa, plazo y probabilidad | Usar el primero para el libro por la evidencia de cierre anterior a detección. Recuperar el segundo como laboratorio por ámbito con diagnósticos de deriva y Brier. Sin transferencia automática al libro. |
| Versiones | Astra maneja candidatos, invalidación por devolución y consentimiento. Neon conserva auditoría de promoción y rollback | Versiones inmutables comerciales y registro de cambios. Aislar el laboratorio y añadir corte prospectivo. Archivar al migrar modelos cuyo ámbito no pueda acreditarse. |
| Exacto y aproximado | Astra enumeraba estados completos en modo exacto. Neon acotaba por suma restante y exponía HHI y pérdida de una unidad | Adoptar la poda de Neon con la misma función de factibilidad y utilidad del haz de Astra. Exposición previa, reserva, producto, categoría, correlación y riesgo se aplican en ambos caminos. Eliminar el segundo solver. |
| Escenarios e inventario | La ruta de Neon leía una clave de panel ausente y la valoración generaba una referencia desde el coste. Astra recalcula cada capital y usa evidencia | Recalcular en lectura por origen, recuperar HHI, estrés, metadatos y revisión por antigüedad. Una única política de precios exige evidencia, comisiones y mínimos. Sin modificaciones externas. |
| Mercados y explicabilidad | Astra programa búsquedas por cobertura y actividad. Neon ofrece una clasificación abierta y comparación con pares | Usar el planificador persistente, mostrar índice y distribución orientativa. Obtener rendimiento personal desde cierres vinculados. Separar procedencias y contar una vez cada muestra por identidad. Explicar prioridades, concentración e invalidaciones. |
| Simulación | Astra reproduce eventos constatados. Neon permite probabilidades de ejecución, cambios de mercado y estrategias con semilla | Una cartera virtual compartida. Los cierres hipotéticos se procesan por fecha mediante cola ordenada. Se descarta el crédito inmediato. |
| Panel | Dos resúmenes podían presentar ROI calculado sobre poblaciones diferentes | Ampliar el panel de Astra con el módulo de mercados y concentración de Neon. Mostrar riesgos de inventario y causas de prioridad. Mantener el API de importación aparte. |
| Pruebas | 91 comunes, 36 específicas de Astra y 10 de Neon | Preservadas todas. Solo cambió el nombre de importación de learning a calibration en dos suites de Astra. Añadidas siete pruebas de integración y el ejercicio de migración entre revisiones. |

## Ejecuciones locales reproducibles

Mismo intérprete y entorno de dependencias, directorios separados. `tests/comparison.py` genera 30 ciclos de 400 anuncios con reapertura, 12 401 observaciones al final, y una cartera de 13 alternativas. Mediana y p95 inclusivo miden ingesta y panel. Tamaño de fichero medido antes de la última instantánea. Pico Python con tracemalloc incluye importación del adaptador si existe. RSS máximo del proceso en KiB en el punto de medida. Una ejecución por revisión, sujeta a carga de máquina.

| Métrica sintética | Astra | Neon | Integración |
|---|---:|---:|---:|
| Suite propia, pruebas y segundos | 127 / 10,816 | 101 / 10,352 | 144 / 14,316 |
| Mediana / p95 en ms | 118,17 / 168,38 | 102,59 / 124,60 | 111,50 / 148,63 |
| SQLite en bytes | 3174400 | 3166208 | 3264512 |
| RSS en KiB | 45336 | 44940 | 46088 |
| Pico exacto en bytes | 3499756 | 204940 | 214724 |
| Utilidad exacta / haz | 615,53 / 536,72 | 615,53 / 536,72 | 615,53 / 536,72 |
| Predicción original adjunta | sí | ausente | sí |
| Potencial al comprar por 100 € sin referencia | desconocido | 26,25 € | desconocido |
| Cierres anticipados | 0 | 1 | 0 |

El caso temporal de Astra reproduce un prefijo de eventos explícitos. Neon e integración usan la interfaz de hipótesis con venta en diez días y corte al día uno. Las diferencias de tiempos entre suites no miden rendimiento relativo del producto. La integración consume más disco y su p95 supera el de Neon. En 50 lotes aleatorios de 14 candidatos el haz coincidió con el exacto. En el caso de diversificación tardía perdió 78,81 puntos. No extrapolar la muestra a rentabilidad real ni a otras máquinas.

Chromium 156.0.8078.79 pasó en las tres revisiones a 390 y 1280 px. La integrada procesó 1000 anuncios en 0,175 s y su panel en 0,142 s en la prueba de carga. Pasaron migración y restauración de ambos padres, reinicio, contabilidad, concurrencia, degradación, simulación, predicción sintética, compilación, Ruff, JavaScript, pip check y las dos auditorías de dependencias sin vulnerabilidades conocidas reportadas. Docker y Compose validados sin red en ejecución, UID 10001, raíz de solo lectura y sin capacidades. Tras reinicio permanecieron siete anuncios, una alerta y su predicción, revisión de caja 0. No se detectaron bloqueos graves o críticos pendientes en estas verificaciones. Ver INTERNAL_AUDIT_PHASE_4.md para riesgos residuales.

## Repetición

Desde la revisión consolidada, con el entorno del README y conectores deshabilitados, ejecutar también lo siguiente en Bash. Los comandos de archivo exportan árboles limpios sin tocar ramas.

```bash
root=$PWD
d=$(mktemp -d)
for rev in 846f846 5e53823; do
  mkdir "$d/$rev"
  git archive "$rev" | tar -x -C "$d/$rev"
  (cd "$d/$rev" && python -m unittest discover && python -m tests.browser && python - < "$root/tests/comparison.py")
done
python -m tests.check_migrations "$d/846f846" "$d/5e53823"
python - < tests/comparison.py
python -m tests.benchmark_phase4
bash scripts/verify-docker.sh
```

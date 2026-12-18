# Resale Empire V1.0 · Fase 6

**Continuidad del desarrollo** · Comienza por [START_HERE.md](START_HERE.md) en la rama work. [Recuperación independiente](RECOVERY.md) · [Android nativo 7A validado](PHASE_7_PROGRESS.md). [Instalar y comprobar el acceso móvil](ANDROID_SETUP.md). El resto de este README documenta la versión web entregada.

[Informe y pruebas](PHASE_6_REPORT.md) · [Sistema de diseño](DESIGN_SYSTEM.md) · [Capturas sintéticas](docs/phase6/visual.zip) · [Contratos para Android](ANDROID_HANDOFF.md)

El panel local tiene 13 secciones. **Inicio** reúne caja, inventario a coste, resultados, avisos y oportunidades. **Oportunidades** permite ver tarjetas, lista o tabla y seleccionar de dos a cuatro anuncios para comparar. **Capital** muestra los efectos de un ajuste antes de confirmarlo. **Operaciones** permite filtrar y exportar el diario a JSON. En móvil usa **Más** para acceder a las demás áreas. La auditoría externa sigue pendiente.

Pulsa **Iniciar monitor** para activar la consulta periódica y **Seguir anuncio** en una ficha para guardar un favorito. **Favoritos** reúne los anuncios seguidos. **Notificaciones** muestra el historial y los estados de entrega y lectura. **Estado del sistema** muestra la última señal del servicio. En configuración puedes fijar silencios UTC y umbrales. El envío del inventario personal requiere autorización adicional en el panel. Ver [informe de fase 5](PHASE_5_REPORT.md) y [operación continua](MONITORING.md).

Abre **Rendimiento**, **Inventario** y **Mercados** para ver cierres, predicciones, mercados y modelos. **Simulador** trabaja con saldo virtual. Consulta el [informe de integración](PHASE_4_INTEGRATION_REPORT.md), la [revisión interna](INTERNAL_AUDIT_PHASE_4.md) y el [expediente de auditoría pendiente](AUDIT_HANDOFF_PHASE_4.md). Antes de actualizar, haz una copia de la base con la versión que la creó.

Monitor local de oportunidades de reventa. Carga siete anuncios **sintéticos**, calcula costes y márgenes en euros, guarda cada observación en SQLite y registra alertas. Por defecto, la demo funciona sin cuentas externas, GPU ni modelos de IA. Sin activar conectores, no hay consultas externas, envíos ni compras.

**Fase 3** · Abre **Demanda, liquidez y asignación de capital** para comparar categorías y carteras. En cada anuncio despliega **Demanda y estrategias** para revisar datos, incertidumbre y escenarios. La [guía predictiva](PREDICTION.md) incluye un ensayo reproducible, criterios de abstención, fórmulas, métricas y mapa de pruebas. Guarda una copia de la base antes de incorporar la extensión analítica v1 sobre SQLite v3. Los ajustes existentes se conservan.

**Monitorización** · [Guía de monitorización, permisos y límites](MONITORING.md). El panel permite programar búsquedas, explorar categorías, seguir cambios y acotar el consumo de eBay e IA. La demo y los importadores funcionan sin claves de terceros. Los servicios externos se han comprobado con respuestas simuladas. Antes de abrir una base de fase 1, guarda una copia para la migración automática a SQLite v3.

## Instalación y demo local

Usa Python 3.12 y una terminal Bash en la raíz del proyecto. Para generar el token, utiliza un gestor de contraseñas con 43 caracteres aleatorios del alfabeto A–Z, a–z, 0–9, guion y guion bajo. Conserva el valor en el gestor para pegarlo en el formulario. La entrada de la terminal es silenciosa.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
python -m pip check
read -rsp 'Token local: ' RESALE_TOKEN && echo
export RESALE_TOKEN
python -m empire
```

1. Abre http://127.0.0.1:3000 en el mismo equipo. Introduce el token y pulsa **Consultar ahora**.
2. En una base nueva aparecen siete anuncios y una alerta. La consola cuesta 120 € más 5 € de envío, 3 € de protección, 0 € de reparación y 5 € de venta. Coste total 133 €, estimación 210 €, margen 77 € y rentabilidad 57,89 %.
3. Repite la consulta y abre **Ver historial**. Verás dos observaciones y una sola alerta. En **Ajustes** prueba la categoría LEGO y después vacía el filtro.
4. **Iniciar monitor** consulta inmediatamente y repite cada 60 segundos de forma predeterminada. **Detener monitor** interrumpe el ciclo. **Salir** borra la sesión del navegador y deja intacto el proceso. Termina el servidor con Ctrl+C y ejecuta `unset RESALE_TOKEN`.

## Capital e inventario

En **Ajustar capital** puedes modificar el inicial y el disponible a la vez o dejar uno intacto. La referencia histórica y la caja se guardan por separado. Ambos parten de 500 € en una base nueva. La migración desde fase 0 usa el antiguo presupuesto como punto de partida. Comprueba los importes antes de operar. El dinero es un registro contable local introducido por el operador. No hay integración bancaria ni ejecución de pagos.

1. Abre una ficha y pulsa **Registrar compra**, o usa **Inventario y movimientos → Registrar compra manual** con un identificador único por unidad. Introduce el desembolso real.
2. Registra cada gasto efectivo una sola vez. Si incluiste el envío al comprar, no lo vuelvas a registrar. Los costes estimados de la configuración solo se emplean para analizar oportunidades.
3. En **Vender**, registra el dinero cobrado. La venta cierra la unidad. El coste acumulado deja de estar invertido. El importe cobrado se suma a la caja y al total recuperado. El beneficio realizado es el cobro menos compra y gastos, incluidas las pérdidas. Los ajustes de caja quedan fuera del beneficio.
4. Por ejemplo, con 500 € disponibles, una compra de 80 € y un gasto de 20 € dejan 400 € en caja y 100 € invertidos. Una venta por 120 € deja 520 € en caja, 120 € recuperados y 20 € de beneficio.

Cada petición de movimiento lleva una referencia y la revisión del saldo. Los reenvíos idénticos no duplican el cargo. Si dos pestañas parten de la misma revisión, solo puede escribir una. Ante un 409 revisa los últimos movimientos y abre de nuevo el formulario. El gráfico incluye hasta 50 movimientos. El histórico completo queda en SQLite.

## Configuración

| Variable de entorno | Uso |
|---|---|
| `RESALE_TOKEN` | Obligatoria. De 32 a 128 caracteres base64url sin relleno. Reinicia para rotarla. |
| `RESALE_DB` | Ruta privada. Por defecto `data/empire.sqlite3` para la demo y `data/market.sqlite3` para producción o exportaciones. El sandbox usa `data/sandbox.sqlite3`. Mantén separados los libros. |
| `RESALE_FIXTURES` | Archivo sintético local. Por defecto `fixtures/demo.json`. |
| `RESALE_WALLAPOP_JSON`, `RESALE_EBAY_CSV` | Exportaciones normalizadas y autorizadas. Activar cualquiera sustituye la demo. |
| `RESALE_EBAY_MODE` | `off` por defecto. Los valores `sandbox` y `production` requieren las claves correspondientes de la [guía](MONITORING.md). |
| `RESALE_OPENAI_KEY` | Opcional. Requiere selección del proveedor y presupuesto en el panel para llamar al servicio. |
| `RESALE_FEED_TOKEN` | Credencial opcional distinta de la principal para leer eventos e historial de avisos. Da acceso a información sensible. |
| `RESALE_TELEGRAM_ENABLED` | Solo el valor `1` activa el transporte externo. |
| `RESALE_BOT_TOKEN`, `RESALE_CHAT_ID` | Secretos del proceso para Telegram. Se necesitan solo al activar el transporte. |

En bases nuevas el mínimo editable es 10 €. Las bases anteriores conservan el valor guardado. **Ajustes** guarda los precios mínimo y máximo, coste máximo por operación, reserva, gastos fijos, beneficio mínimo, ROI mínimo, pesos, intervalo, retención y filtros. Se usan euros en la pantalla y céntimos enteros en los contratos. El ROI mínimo se guarda en puntos básicos (1 % equivale a 100). La búsqueda adaptativa aplica las siguientes reglas.

- Caja libre = máximo entre cero y disponible menos reserva.
- Gastos = el mayor entre el envío previsto y la tarifa comunicada + protección + reparación + venta + otros.
- Techo anunciado = el menor entre el precio máximo y el tope de operación menos gastos. Con adaptación activa el tope se limita también a la caja libre. La reserva se conserva en caja, sin imputarla como gasto.
- Aunque desactives la adaptación, una operación que exceda la caja libre no dispara alertas. El panel actualiza las valoraciones al guardar. El monitor activo vuelve a consultar. En pausa puedes ejecutar **Consultar ahora** para generar nuevas alertas.

**Todo el mercado filtrado** conserva anuncios fuera de presupuesto para analizarlos. **Dentro del rango** aplica el techo y **Oportunidades** exige además liquidez, seguridad, coste asumible y rentabilidad. Los filtros de estado aceptan disponible, reservado, vendido confirmado, retirado y desconocido. Las alertas anteriores permanecen aunque cambies filtros. La paginación cubre catálogo, anuncios, alertas, inventario, ventas y observaciones. Las fichas admiten enlaces HTTPS directos validados.

### Cómo se valora el mercado

La identidad combina origen, categoría, marca, modelo, variante, estado, versión, accesorios, garantía y desperfectos normalizados. Cuando falta el modelo, una coincidencia completa y unívoca del título con una identidad conocida se marca como inferida. La demo y los datos observados tienen conjuntos de comparables distintos. El indicador de popularidad compara favoritos cuando hay tres anuncios con ese dato. La competencia cuenta precios confirmados inferiores. **Mercados** destaca también márgenes positivos antes de aplicar límites de caja y filtros.

La detección de señuelos cruza texto, valor típico, importes simbólicos y categoría. Clasifica el precio como confirmado, sospechoso, no confirmado o señuelo. Una ganga explícitamente confirmada puede pasar incluso por 0,01 € si ajustas el mínimo. Expresiones como «precio por privado» invalidan el precio anunciado aunque esté marcado como confirmado. Solo los confirmados contribuyen a la mediana de oferta y al gráfico de precios. Un precio de anuncio nunca se usa como venta.

Para obtener confianza alta en datos observados se requieren modelo identificado, precio confirmado, ausencia de señales de riesgo y ventas verificadas de los últimos 90 días. Debe haber al menos tres ventas, tantas como ofertas activas de ese producto, tres duraciones documentadas con media de hasta 90 días y un máximo que no supere el doble del mínimo. Las fechas y la verificación dependen del proveedor autorizado. El programa no certifica por sí solo las transacciones. La confianza de la demo puede ser simulada o baja. Sus ventas sin fecha solo sirven para la simulación.

La valoración comercial utiliza el cuartil inferior de ventas y el promedio de duraciones conocidas. El panel predictivo estima por separado la mediana de venta con censura y probabilidades a 1, 3, 7, 14 y 30 días. La tendencia de ventas compara las medianas de los últimos 45 días y los 45 anteriores si hay tres ventas en cada tramo. El margen resta todos los costes, incluida la comisión porcentual y la depreciación prevista si se configuran. El ROI lo divide por el coste. Para el rendimiento diario se usa al menos un día. Los pesos iniciales de margen, rotación, seguridad, capital y calidad son 40, 15, 15, 10 y 20. El umbral inicial es 65/100. Los valores estimados son heurísticos. El inventario calcula beneficios realizados a partir de los movimientos del operador.

### Notificaciones y recuperación

Las alertas nuevas incorporan prioridad, evaluación, motivos y enlaces disponibles. Se repiten solo ante un mínimo inferior para la misma unidad. Para Telegram configura las tres variables privadas en un gestor de secretos y activa la opción del panel. Si configuras el bot en una demo, podrá enviar anuncios sintéticos. Sin credenciales, deja el transporte desconectado. No se encolan retroactivamente alertas anteriores a su activación.

La cola persistente revalida cada oportunidad antes de enviar. Una falta de fondos suspende la entrega hasta que cambien los saldos o la configuración. Las entregas fallidas tienen hasta cinco intentos con esperas de 10, 20, 40 y 80 segundos. El trabajador se despierta al confirmar una consulta, vuelve a comprobar la cola cada cinco segundos en reposo y puede continuar entregas pendientes con el monitor parado. Telegram puede imponer una espera mayor. Los errores permanentes pueden cerrar el aviso antes de cinco intentos. Para pausar los envíos desmarca Telegram en Ajustes. Un corte entre aceptación por el proveedor y confirmación local puede repetir un mensaje.

El monitor arranca en pausa en una base nueva y recuerda si estaba activo al cerrar el proceso. **Detener monitor** conserva la pausa. El host debe arrancar el servicio tras reiniciar la máquina.

### Mantenimiento local

Antes de actualizar una base existente crea una copia. Usa rutas privadas de confianza. La copia emplea la API de SQLite y valida integridad y claves externas. La restauración exige un archivo de destino nuevo, deja el monitor en pausa y cancela entregas pendientes para evitar reenvíos. Conserva el original hasta validar la copia.

```bash
python -m empire.maintenance backup data/copia.sqlite3 --db data/empire.sqlite3
python -m empire.maintenance restore data/copia.sqlite3 --db data/restaurada.sqlite3
export RESALE_DB=data/restaurada.sqlite3
```

La retención se aplica al guardar ajustes y en cada consulta válida. El valor predeterminado es 365 días. Reducirlo elimina las observaciones más antiguas. Los asientos, las ventas verificadas, las oportunidades y la última ficha se conservan. Consulta [formatos e importación](IMPORTS.md) para trabajar con fuentes autorizadas.

## Pruebas y análisis

En el entorno virtual anterior, instala las herramientas de desarrollo si vas a ejecutar todas las comprobaciones. La suite base usa las dependencias de ejecución.

```bash
python -m unittest discover -v
python -m pip install --require-hashes -r dev.txt
python -m compileall -q empire tests security.py
ruff check .
ruff format --check .
for file in empire/static/*.js; do node --check "$file"; done
python -m tests.benchmark_notifications
python -m tests.prediction_demo
python -m tests.browser
python -m tests.interactions
python -m tests.visual
python -m tests.ui_lab
pip-audit --disable-pip --require-hashes -r requirements.txt
pip-audit --disable-pip --require-hashes -r dev.txt
```

La prueba de navegador requiere Chromium en PATH o el Chromium correspondiente de Playwright. Node solo comprueba sintaxis. Los tests usan archivos temporales, bucle local y transporte simulado. Las instalaciones y auditorías consultan repositorios de paquetes por separado.

## Docker opcional

Con el token exportado, ejecuta `docker compose up --build` y después `docker compose down`. El volumen conserva los datos. Compose hereda las claves opcionales de eBay, IA y Telegram que estén presentes en la sesión. Evita exportar secretos ajenos a la instalación. La política de reinicio es `unless-stopped`. Solo se publica el puerto de bucle local. Si un proxy autorizado requiere una CA adicional, usa el almacén de confianza validado del host durante la compilación, por ejemplo en Linux:

```bash
docker build --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt -t resale-empire:phase3 .
```

## Diagnóstico y límites

- Si el arranque falla, revisa el formato del token, que el puerto 3000 esté libre y que la carpeta de datos sea escribible. No compartas la variable ni el resultado de inspeccionar el entorno.
- Ante un 401 vuelve a introducir el token actual. Ante un 403 usa el origen local exacto. Los proxies, accesos remotos y CORS externo quedan fuera del diseño.
- Si aparecen cero resultados, revisa los filtros y la última consulta válida. Un fallo de datos requiere verificar el JSON, los identificadores, las fechas y los importes. Una consulta simultánea devuelve 409.
- Un solo proceso por base, acceso local y un operador. El único conector de mercado en línea es eBay Browse con activación explícita. Recorre páginas de 50 resultados, una por turno y hasta cuatro por recorrido de forma predeterminada. Se muestran cobertura, progreso y límites. Las ventas verificadas requieren una fuente histórica autorizada. No hay integración bancaria ni cliente Android.

Consulta [seguridad](SECURITY.md), [plan](PROJECT_MASTER_PLAN.md), [registro](DEVELOPMENT_LOG.md) y [pendientes](TODO.md).

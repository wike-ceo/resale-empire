# Resale Empire V1.0 · Fase 0

Monitor local de oportunidades de reventa. Carga siete anuncios **sintéticos**, calcula costes y márgenes en euros, guarda cada observación en SQLite y registra alertas. La demo funciona sin cuentas externas, GPU ni modelos de IA. No consulta Wallapop, envía mensajes ni realiza compras.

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

## Configuración

| Variable | Uso |
|---|---|
| `RESALE_TOKEN` | Obligatoria. De 32 a 128 caracteres base64url sin relleno. Reinicia para rotarla. |
| `RESALE_DB` | Ruta local privada. Por defecto `data/empire.sqlite3`. Usa un archivo nuevo para aislar una demo. |
| `RESALE_FIXTURES` | Archivo JSON local. Por defecto `fixtures/demo.json`. Usa una copia para simular cambios. |

El panel acepta euros. En JSON y SQLite los importes son **céntimos enteros**. El presupuesto inicial de 500 € se aplica al coste total de cada oportunidad. Los gastos configurados son importes fijos por anuncio. Los filtros de categoría y estado admiten listas separadas por comas. Estados admitidos: disponible, reservado, vendido confirmado, retirado y desconocido. Las palabras de riesgo bloquean alertas y se muestran en la ficha. Las alertas anteriores permanecen aunque cambies filtros.

Cada archivo representa una instantánea completa de hasta 1.000 anuncios y 4 MB. Sigue el esquema de `empire/domain.py`. Usa identificadores estables, fechas con zona, precio positivo y EUR. Para probar una rebaja, cambia `price` y avanza `updated` en la copia. Reemplaza el archivo de forma atómica. Un anuncio disponible o reservado que desaparece pasa a desconocido. Una consulta fallida conserva el estado anterior. Solo una confirmación explícita acredita una venta. Las observaciones incluyen favoritos si el origen los facilita.

### Cómo se decide una alerta

- `sales` contiene ventas comparables confirmadas por la fuente, simuladas aquí. La estimación toma el cuartil inferior por índice redondeado hacia abajo. Se necesita un mínimo de tres identificadores distintos y un máximo que no supere el doble del mínimo para confiar en la estimación.
- El margen resta todos los costes. La rentabilidad divide ese margen por el coste. La puntuación pondera margen, rotación, seguridad, capital disponible y calidad con pesos iniciales 40, 15, 15, 10 y 20. Solo se puntúa rotación con al menos tres duraciones observadas. Las fórmulas están en `evaluate`. Son heurísticas sin calibración comercial.
- Se exige coincidencia con filtros, disponibilidad, confianza suficiente, ausencia de señales de riesgo, margen positivo, coste dentro del presupuesto y puntuación mínima de 65 por defecto. Se guarda una oportunidad por identificador y precio. La interfaz muestra las últimas 50 alertas y hasta 100 observaciones por anuncio.

## Pruebas y análisis

En el entorno virtual anterior, instala las herramientas de desarrollo si vas a ejecutar todas las comprobaciones. La suite base usa las dependencias de ejecución.

```bash
python -m unittest discover -v
python -m pip install --require-hashes -r dev.txt
python -m compileall -q empire tests security.py
ruff check .
ruff format --check .
node --check empire/static/app.js
python -m tests.browser
pip-audit --disable-pip --require-hashes -r requirements.txt
pip-audit --disable-pip --require-hashes -r dev.txt
```

La prueba de navegador requiere Chromium en PATH o el Chromium correspondiente de Playwright. Node solo comprueba sintaxis. Los tests usan archivos temporales, bucle local y transporte simulado. Las instalaciones y auditorías consultan repositorios de paquetes por separado.

## Docker opcional

Con el token exportado, ejecuta `docker compose up --build` y después `docker compose down`. El volumen conserva los datos. Solo se publica el puerto de bucle local. Si un proxy autorizado requiere una CA adicional, usa el almacén de confianza validado del host durante la compilación, por ejemplo en Linux:

```bash
docker build --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt -t resale-empire:phase0 .
```

## Diagnóstico y límites

- Si el arranque falla, revisa el formato del token, que el puerto 3000 esté libre y que la carpeta de datos sea escribible. No compartas la variable ni el resultado de inspeccionar el entorno.
- Ante un 401 vuelve a introducir el token actual. Ante un 403 usa el origen local exacto. Los proxies, accesos remotos y CORS externo quedan fuera del diseño.
- Si aparecen cero resultados, revisa los filtros y la última consulta válida. Un fallo de datos requiere verificar el JSON, los identificadores, las fechas y los importes. Una consulta simultánea devuelve 409.
- Un solo proceso por base. El monitor arranca en pausa. No hay retención automática de historial, TLS remoto, usuarios múltiples ni fuentes reales. Telegram es un adaptador desconectado probado con mocks. Android queda fuera de esta entrega.

Consulta [seguridad](SECURITY.md), [plan](PROJECT_MASTER_PLAN.md), [registro](DEVELOPMENT_LOG.md) y [pendientes](TODO.md).

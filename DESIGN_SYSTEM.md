# Resale Empire · Sistema visual de la fase 6

## Identidad y lectura

El símbolo propio representa tres columnas ascendentes y una flecha. Se dibuja en SVG local junto al nombre de producto. La barra lateral reserva la izquierda para orientación. La cabecera reúne procedencia, estado de monitor, tema y avisos. El área de trabajo presenta primero la decisión frecuente de cada sección. La información secundaria se despliega en fichas, informes y diálogos.

El tema inicial es oscuro. En Configuración se puede elegir claro o seguir el sistema mediante `prefers-color-scheme`. El botón superior alterna entre preferencias explícitas. Solo se persisten `re.theme` y `re.layout` en el navegador. La sesión, las selecciones y los importes de los formularios permanecen en memoria.

| Token CSS | Oscuro | Claro | Uso |
|---|---|---|---|
| bg | #0B1017 | #F4F6FA | Fondo y superficies de lectura secundaria |
| rail | #0F151E | #FFFFFF | Navegación |
| panel | #131B26 | #FFFFFF | Superficie principal |
| sub | #192331 | #EFF3F8 | Control secundario |
| line | #283443 | #DCE2EB | Separación visual |
| ink | #F0F5FC | #162435 | Titulares e importes |
| text | #C7D2E0 | #334355 | Texto funcional |
| muted | #9EADC1 | #54657B | Unidades y contexto |
| accent | #51E2B2 | #007659 | Ganancia, selección y caja libre |
| negative | #FF979E | #B52340 | Pérdida y error |
| gold | #F3BE6C | #935208 | Revisión, reserva y procedencia especial |
| iris | #9FAFFF | #4E55BF | Capital invertido e información complementaria |
| focus | #80CDFF | #2054D7 | Foco de teclado |

La cifra, el signo, la leyenda, la etiqueta o el patrón de línea acompañan al color. Las cifras ausentes se indican con «Sin datos», «Datos insuficientes» o un guion largo. Un cero es una medición. La demo para documentación añade «Demo sintética» al encabezado y a los diálogos. Las fotografías se muestran solo bajo petición y las siluetas de categoría son iconos orientativos.

## Escala y composición

- Tipografía de sistema sin descargas, base de 15 px, interlineado 1,48 y cifras tabulares. Cuerpo auxiliar de 0,865 rem. Titulares adaptables y peso de 630 a 680 para importes y encabezados.
- Separación de controles de 8 a 12 px. El espacio entre paneles se adapta de 9 a 22 px. Radio habitual de 9 px en controles y 14 px en paneles. Usar las variables `--r`, `--pad`, `--gap`, `--side` y `--gutter` de `empire/static/style.css`.
- El escritorio combina una barra lateral de 202 a 245 px, contenido centrado de hasta 1620 px y cuatro métricas por fila. A 970 px o menos aparecen la bandeja modal y la navegación inferior de cinco accesos con margen para el área segura. Los gráficos se apilan y las métricas pasan a dos columnas.
- Hasta 680 px, las tablas presentan cada registro como pares etiqueta y valor. Se conserva la cabecera semántica. En pantallas intermedias el desplazamiento de tablas anchas queda dentro de su región. Se revisan también los puntos de corte de 399 y 359 px.
- La iconografía usa una cuadrícula de 24 unidades, trazo de 1,75 y extremos redondeados. Cada botón exclusivamente gráfico necesita nombre accesible. Acciones móviles habituales de al menos 44 px de alto. Los controles auxiliares de ayuda son más pequeños. En una traducción nativa se recomienda un área táctil de 48 dp y texto en sp.

## Contrato de componentes

| Componente | Referencia | Regla |
|---|---|---|
| Navegación | `routes`, `navigate`, `routeButton` | Actualizar URL, título, sección visible, foco y aria-current |
| Acción y selector | `action`, `.primary`, `.segment` | Botón nativo, acción explícita y estado pressed o disabled |
| Campos y filtros | `formFields`, `formValues` | Etiquetas asociadas, límites locales y validación de servidor |
| Indicador | `pill`, `showKpis`, `barList` | Indicar origen, denominador y unidades. El ROI por categoría muestra magnitud en la barra y signo en el texto |
| Producto | `offerCard`, `gallery`, `productIcon` | Mostrar procedencia, precio, coste y alcance de la evidencia |
| Tabla y paginador | `table`, `pager` | Cabecera por columna, nombre de región y páginas acotadas |
| Gráfico | `plot`, `donut`, `graph` | SVG con lectura por puntero y flechas, leyenda escrita para proporciones y lienzo histórico con resumen textual |
| Ayuda y estados | `tip`, `notify`, `empty`, `report` | Foco y Escape, región de estado, reintento o explicación accionable |
| Confirmación | `dialog.showModal()`, `movement`, `askReason` | Título accesible, salida con Escape, resumen previo y confirmación deliberada |

Las fechas del libro y del selector de intervalos se expresan en UTC. Los gráficos financieros usan una posición por fecha con movimientos, agrupada si hay más de 180 fechas. No interpolar días sin observaciones. Las series de cierres usan una posición por cierre. Una venta prevista necesita indicar horizonte, muestra y límites cuando estén disponibles.

## Verificación

Conservar la preferencia de movimiento reducido, el foco visible, el enlace para saltar al contenido, la navegación táctil y la lectura mediante teclado. Repetir `tests.visual`, `tests.interactions` y `tests.accessibility` al cambiar estos componentes. El análisis automático cubre una parte de WCAG. Quedan la lectura en dispositivos físicos, TalkBack, ampliación de texto del sistema y pruebas con usuarios. Consultar [el informe](PHASE_6_REPORT.md) y [el expediente](docs/phase6/visual.zip).

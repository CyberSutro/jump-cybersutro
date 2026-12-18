# CYBER-JUMP — Interfaz

SPA en HTML + CSS + JS plano (ES modules, sin build, sin CDN, sin fuentes externas). Gráficos con
Apache ECharts 5.6 (`web/vendor/echarts.min.js`, licencia Apache-2.0). Pensada para 1920×1080 a
pantalla completa en GTK4 + WebKit 6. Idioma: español de Chile (números `es-CL`: `41,3`, fechas `dd-mm-aaaa`).

## Archivos

```
web/index.html          armazón de la app (carga echarts + js/app.js)
web/report.html         reporte A4 imprimible (?session=ID | ?athlete=ID)
web/css/app.css         sistema de diseño (tema oscuro) y todas las pantallas
web/css/report.css      reporte (tema claro, A4)
web/js/app.js           arranque, navegación por hash (#/live, #/athletes/ID, #/session/ID, #/settings), SSE
web/js/api.js           cliente HTTP y SSE (único lugar con rutas /api)
web/js/store.js         estado global + bus de eventos
web/js/util.js          formato es-CL, métricas genéricas (META), estadística de respaldo, logo, crédito
web/js/charts.js        temas ECharts "cyber-dark"/"cyber-light" y constructores de gráficos
web/js/icons.js         íconos SVG propios
web/js/ui.js            avisos, modales, ficha de atleta, vista previa de reporte
web/js/views/*.js       live, athletes, session, settings
web/js/report.js        reporte (paginación A4 propia + señal ready)
web/js/mock.js          maqueta de API/SSE (solo con ?mock=1)
```

## Pantallas

- **En vivo** (F1): panel izquierdo para elegir atleta (búsqueda o «Nuevo»), test (con su protocolo),
  masa corporal, carga extra y altura de caída (si el test la pide). Botón grande INICIAR → crea la sesión
  y empieza a capturar; luego PAUSAR/REANUDAR (también con **Espacio**) y TERMINAR SESIÓN.
  Un salto que no sirve se borra al instante con el botón **Borrar** bajo el número grande, con la tecla
  **Supr** (⌫ en Mac) o con el basurero de la tabla; aparece un aviso con **Deshacer** por unos segundos.
  Al centro: franja de estado de la alfombra (CONTACTO verde lima / EN EL AIRE cian con cronómetro de
  vuelo / SIN CONTACTO / DESCONECTADA), reacciona al evento SSE `contact` sin pasar por red ni re-render.
  Altura del último salto en 184 px (legible a ~4 m), provisional al llegar `landing` y definitiva con `jump`;
  comparación con el mejor de la sesión y con el récord personal (aviso «¡Nuevo récord personal!»).
  KPIs: mejor, media ± DE, CV (con rango), RSI (si el test lo tiene) o récord personal.
  Gráfico de barras que se llena en vivo con línea de media (★ = mejor, gris rayado = excluido; clic en
  una barra la excluye/incluye). Para tests continuos con contacto (RJ) se agrega TV/TC por salto.
  Tabla de registro con excluir (ojo) y borrar. `jump_rejected` muestra un aviso ámbar por 5 s.
- **Atletas** (F2): lista con búsqueda; ficha (editar, eliminar, «Evaluar ahora», reporte histórico);
  récords personales por test con mini‑tendencia; evolución por test y métrica (mejor por sesión,
  media discontinua y banda media ± DE, marca RP; clic en un punto abre la sesión); índices comparativos
  con su calificación (bajo/normal/bueno/excelente con barra de 4 tramos + texto); lista de sesiones.
- **Sesión**: KPIs por métrica, gráfico por salto (elegir métrica), estadísticas, resumen del test,
  TV/TC si hay contacto, tabla editable, botones Ver reporte (vista previa en la app), Reporte PDF
  (`POST /report`), Excel y CSV.
- **Ajustes** (F3): estado de la alfombra, modo demo (simular salto con `POST /api/simulate`),
  atajos y créditos.
- **Pie de página** siempre visible: crédito del autor leído de `GET /api/meta` → `app.author`
  (con respaldo local idéntico), y «CYBER-JUMP v{versión} · GPL-3.0+».

Todo se muestra de forma genérica con `METRICS` (label, unit, decimals, higher_is_better) y `TESTS`
(metrics, primary_metric, mode, uses_contact, needs_drop_height, protocol). Solo se asumen por nombre
`height_cm`, `flight_ms`, `contact_ms` (y `rsi` si existe, para la tarjeta RSI).

## Reporte (`report.html`)

A4 vertical, fondo blanco, `@page { size: A4; margin: 12mm }`. Como WebKit no repite pies fijos al
imprimir, `report.js` pagina por su cuenta: hojas de 186 × 270 mm, encabezado corrido en páginas 2+,
pie con el crédito del autor y «Pág. n/N» en todas, tablas largas partidas con «(continuación)».
Gráficos en SVG con `animation:false`. Al terminar: `document.body.dataset.ready = "1"` (si falla,
también pone `ready="1"` y deja el mensaje en `data-error` para no colgar a `report.py`).

## Sistema de diseño

| Token | Valor | Uso |
|---|---|---|
| Fondo | `#090D12` | base, con dos halos radiales muy suaves |
| Superficies | `#121821` / `#161E29` / `#1C2632` | tarjetas, paneles, hover |
| Bordes | `#212C3A` / `#2C394B` | |
| Texto | `#E8EEF5` / `#A9B6C8` / `#8593A8` | primario / secundario / terciario (≥ 4,5:1 sobre superficies) |
| Cian (acento) | `#2CD5EE` (UI) · `#10A9C4` (series) | información, en el aire, selección |
| Lima (acción) | `#B4EA3A` (UI) · `#6DB01A` (series) | botón principal, contacto, mejor salto/récord |
| Ámbar | `#F5B53D` | pausa, avisos, salto rechazado |
| Rojo | `#F2777A` | desconexión, borrar |

Paletas de series validadas (banda de luminosidad OKLCH, separación para daltonismo y contraste ≥ 3:1):
oscuro `#10A9C4, #6DB01A, #9A7BF3, #D47E08` sobre `#121821`; claro (reporte) `#0891B2, #65A30D, #7C3AED, #D97706`.
Los estados nunca dependen solo del color (texto, ícono ★, rayado en excluidos).

Tipografía: `"Inter", "Adwaita Sans", "Cantarell", system-ui` (fuentes del sistema; Adwaita Sans es la de
GNOME) con cifras tabulares en todo lo numérico; monoespaciada `JetBrains Mono`/`Adwaita Mono` solo para fórmulas.
Radios 12–18 px, micro‑animaciones ≤ 0,6 s y `prefers-reduced-motion` respetado.

## Licencias y originalidad

Diseño, logo (alfombra + trayectoria de salto) e íconos dibujados a mano para este proyecto en SVG inline;
sin imágenes, íconos ni fuentes de terceros. No se imitó ninguna app existente. Única dependencia:
Apache ECharts 5.6 (Apache-2.0). Las fuentes se toman del sistema (no se distribuyen).

## Modo maqueta (sin backend)

```bash
cd web && python3 -m http.server 8765 --bind 127.0.0.1
# abrir:
http://127.0.0.1:8765/index.html?mock=1                 # sesión CMJ en curso, saltos cada ~5 s
http://127.0.0.1:8765/index.html?mock=1&nosession=1     # sin sesión activa (formulario)
http://127.0.0.1:8765/index.html?mock=1&test=rj         # sesión de rebotes (TV/TC)
http://127.0.0.1:8765/index.html?mock=1&auto=0          # sin saltos automáticos
http://127.0.0.1:8765/report.html?session=1&mock=1      # reporte de sesión
http://127.0.0.1:8765/report.html?athlete=1&mock=1      # reporte histórico
```

`mock.js` se importa dinámicamente solo si la URL trae `?mock=1`; reemplaza `fetch('/api/…')` y
`EventSource`, con 6 atletas y ~7 meses de historial. En la consola: `__JUMP_MOCK__.simulateJump(520, null)`.

## Supuestos sobre la API

- La app y `report.html` se sirven desde el mismo origen que `/api` (rutas absolutas `/api/...`).
- `stats[m].cv` viene en **porcentaje** (4,2 = 4,2 %). Si `stats` falta o no coincide con los saltos
  no excluidos, la interfaz recalcula media/DE/CV localmente como respaldo.
- `GET /api/athletes/{id}/sessions`: cada sesión trae `stats` (con `best` por métrica); también se
  aceptan `best` (número de la métrica principal u objeto) y `n_jumps`. `GET /api/athletes` puede traer
  `last_session` (ISO) para la lista.
- `summary`: se muestra genérico; ideal `{clave: {label, value, unit}}` o `{clave: número}` con clave de METRICS.
- `POST /sessions/{id}/capture` solo necesita responder 2xx; la app relee `/api/state` al reconectar el SSE.
- Tras excluir/borrar un salto el servidor debería emitir `session`; igual la app vuelve a pedir la sesión.
- `jump` llega antes o junto con `session`; ambos se aceptan en cualquier orden.
- `report.py`: cargar `report.html?session=ID`, esperar `document.body.dataset.ready == "1"` e imprimir
  con `Gtk.PageSetup` A4 y **márgenes de 12 mm** (WebKitGTK usa los márgenes del PageSetup, no los de `@page`).
- Excel/CSV usan `<a download>`: `app.py` debe aceptar la descarga de WebKit (señal `download-started`).

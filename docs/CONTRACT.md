# JUMP-CYBERSUTRO — Contrato de integración

App de evaluación de saltos con alfombra de contacto USB. Usuario único (entrenador/evaluador),
Linux Fedora (Wayland, 1920×1080). Idioma de la interfaz: **español (Chile)**. Todo local, sin internet.

## Stack (fijo)

- Python 3.15 del sistema, **solo librería estándar** (+ PyGObject/GTK4/WebKit 6 ya instalados, solo en `app.py`).
- Backend: `http.server` (ThreadingHTTPServer) en `127.0.0.1`, eventos en vivo por **SSE**.
- Acceso: cada ejecución crea un secreto aleatorio (`JumpApp.token`). La ventana entra con
  `/?k=<secreto>`; el servidor lo guarda en una cookie `HttpOnly; SameSite=Strict` y redirige sin él.
  Toda página y toda llamada a `/api` exigen esa cookie (o la cabecera `X-Jump-Token`); además se
  rechazan Host ajeno, Origin ajeno y cuerpos que no sean JSON, y nada se puede incrustar en iframes de otros sitios.
- Base de datos: SQLite (`data/jump.db`).
- Frontend: HTML + CSS + JS plano (ES modules, sin build), gráficos con **ECharts 5.6** en `web/vendor/echarts.min.js` (ya está ahí, sin CDN).
- Ventana: GTK4 + WebKit 6 a pantalla completa (`app.py`).
- Windows 10/11: `app.py` delega en `app_win.py` (ventana de Microsoft Edge en modo `--app`); PDF con Edge headless (`winplat.py`); alfombra por la API de joystick winmm (`mat_win.py`, mismos canales `K<n>`/`A<n>`). Instalador: PyInstaller + Inno Setup en GitHub Actions.
- macOS 11+: `app.py` delega en `app_mac.py` (ventana Cocoa + WKWebView por PyObjC); PDF con WKWebView/NSPrintOperation, lanzando el mismo programa con `--print-pdf` (`macplat.py`; Chrome/Edge headless como respaldo); alfombra por IOKit HID Manager (`mat_mac.py`, mismos canales `K<n>`/`A<n>`). Exportaciones a Descargas. Paquete: PyInstaller universal2 → `.dmg`, e `install-mac.sh` en GitHub Actions.
- Captura Bluetooth (`tools/captura_bluetooth.py`, aparte de la app): con bleak graba servicios, lecturas, notificaciones y anuncios BLE de una alfombra durante 4 fases guiadas, y analiza qué byte cambia con el contacto. Se arma con PyInstaller para Windows (.exe), Mac (universal2) y Linux (x86_64); `captura-bluetooth.sh` la descarga y la abre en Mac y Linux. Ver [BLUETOOTH.md](BLUETOOTH.md).
- PDF: WebKit imprime `web/report.html` a PDF.

## Estructura y dueños

```
jump-cybersutro/
  app.py          ventana GTK/WebKit, arranca server            (software)
  server.py       HTTP + API + SSE + orquestación               (software)
  db.py           SQLite                                        (software)
  report.py       PDF via WebKit                                (software)
  mat.py          lectura alfombra, filtro, detector de saltos  (electrónica)
  science.py      tests, fórmulas, métricas, índices            (sport science)
  web/            index.html, report.html, css/, js/            (interfaz)
  tests/          pruebas de cada módulo (python3 -m unittest)
  docs/           especificaciones de cada especialista
```

Cada especialista solo escribe sus archivos (más `tests/test_<modulo>.py` y `docs/<area>.md`).

## Hardware (medido el 2026-12-08)

- Dispositivo: `/dev/input/by-id/usb-0079_USB_Gamepad-event-joystick` (DragonRise 0079:0011, evdev).
  El usuario tiene permiso de lectura (ACL). No hay módulo `evdev`: leer `struct input_event` crudo
  (`'llHHi'`, 24 bytes) con `os.read` + `select`.
- Varios canales indican contacto: EV_KEY códigos 290, 294, 295, 297 (value 1 = pisado) y
  EV_ABS code 1 (127 = reposo, otro valor = pisado). **Contacto = cualquier canal activo.**
- Reporte USB cada ~8 ms. Rebotes de contacto de 16–48 ms al aterrizar/despegar.
- Registro real: `tests/probe_cmj_y_rebotes.log` (formato `seg.usec TIPO code=N value=V`).
  Contenía: de pie ~8 s, 3 CMJ fuertes (sin saltitos intermedios), pausa, 5 rebotes seguidos.
  Con filtro simple de 60 ms aparecieron falsos vuelos de 152 ms y 216 ms entre los CMJ: deben desaparecer.

## Interfaz de `mat.py`

```python
class MatReader:                     # hilo propio, se reconecta solo si se desenchufa
    def __init__(self, on_event, device_path=None, **tuning): ...
    def start(self): ...
    def stop(self): ...
class SimulatedMat:                  # misma interfaz; reproduce un log o genera saltos sintéticos
    def __init__(self, on_event, log_path=None, speed=1.0, **tuning): ...
```
`on_event(ev: dict)` se llama desde el hilo lector. Eventos (`t` = timestamp del kernel en segundos float):

| type | campos |
|---|---|
| `status` | `connected: bool`, `device: str` |
| `contact` | `on: bool`, `t` — cambio de estado ya filtrado (para el indicador en vivo) |
| `takeoff` | `t`, `contact_ms: float`, `contact_from_landing: bool` (True si ese contacto empezó con un aterrizaje, o sea rebote/DJ) |
| `landing` | `t`, `flight_ms: float`, `takeoff_t` |

## Interfaz de `science.py` (funciones puras, sin I/O)

```python
TESTS: dict[str, dict]    # id -> {name, short, description, protocol: [pasos], mode: 'single'|'continuous',
                          #        needs_drop_height: bool, uses_contact: bool, primary_metric, metrics: [keys]}
                          # ids mínimos: 'sj','cmj','abk','dj','rj','free'
METRICS: dict[str, dict]  # key -> {label, unit, decimals, higher_is_better, description}
def compute_jump(test_id, flight_ms, contact_ms, body_mass_kg, extra_mass_kg=0.0, drop_height_cm=None) -> dict  # métricas
def validate_jump(test_id, flight_ms, contact_ms, previous_jumps: list[dict]) -> tuple[bool, str|None]
def session_stats(jumps: list[dict], test_id) -> dict      # metric -> {mean, sd, cv, n, min, max, best}
def session_summary(jumps, test_id) -> dict                # p.ej. RJ: fatiga, estabilidad; best jump idx
def comparative_indices(best_by_test: dict[str, dict]) -> list[dict]
    # [{id, name, formula, value, unit, rating: 'bajo'|'normal'|'bueno'|'excelente', interpretation, reference}]
```
Un "jump dict" en listas tiene al menos `flight_ms`, `contact_ms`, `metrics`, `excluded`.

## API HTTP (server.py, todo JSON, prefijo `/api`)

| Método y ruta | Descripción |
|---|---|
| `GET /api/meta` | `{tests: TESTS, metrics: METRICS, app: {name, version}}` |
| `GET /api/state` | `{mat: {connected, device, simulated}, live: {contact: bool}, session: Session \| null, capturing: bool}` |
| `GET /api/events` | SSE. `event:` = `status`, `contact`, `takeoff`, `landing`, `jump` (data: Jump guardado), `jump_rejected` (data: `{flight_ms, reason}`), `session` (data: Session completa) |
| `GET /api/athletes` / `POST` | lista / crear |
| `GET/PUT/DELETE /api/athletes/{id}` | Athlete |
| `GET /api/athletes/{id}/sessions` | Sessions del atleta (sin jumps, con `best` y `stats` resumidos) |
| `GET /api/athletes/{id}/history?test=cmj&metric=height_cm` | `[{session_id, date, best, mean, sd, n}]` |
| `GET /api/athletes/{id}/indices` | `comparative_indices` usando el mejor salto por test (últimos 30 días) |
| `POST /api/sessions` | body `{athlete_id, test_id, body_mass, extra_mass, drop_height_cm, notes}` → Session (queda como sesión activa) |
| `GET /api/sessions/{id}` | Session completa |
| `POST /api/sessions/{id}/capture` | body `{on: bool}` inicia/pausa captura |
| `POST /api/sessions/{id}/close` | termina la sesión activa |
| `DELETE /api/sessions/{id}` | |
| `PATCH /api/jumps/{id}` | body `{excluded: bool}` |
| `DELETE /api/jumps/{id}` | |
| `POST /api/sessions/{id}/report` | genera PDF → `{path}` (en `~/Documentos/JUMP-CYBERSUTRO/`) |
| `GET /api/sessions/{id}/export.csv` y `.xlsx` | descarga |
| `POST /api/simulate` | body `{flight_ms, contact_ms?}` inyecta un salto falso (solo modo demo; fuera de él responde 403) |

Objetos:
```
Athlete = {id, name, birth_date, sex, sport, body_mass, height_cm, notes, created_at}
Session = {id, athlete_id, athlete_name, test_id, created_at (ISO), body_mass, extra_mass, drop_height_cm,
           notes, closed: bool, jumps: [Jump], stats: {metric: {mean, sd, cv, n, min, max, best}},
           summary: {...}, best_jump_id}
Jump    = {id, session_id, idx, t_takeoff, flight_ms, contact_ms, excluded, exclusion_reason, metrics: {...}}
```
Errores: HTTP 4xx con `{error: "mensaje en español"}`.

## Página de reporte

`web/report.html?session=ID` (o `?athlete=ID` para reporte histórico): página A4 vertical, imprimible,
fondo claro, logo/nombre JUMP-CYBERSUTRO, datos del atleta, tabla de saltos, estadísticas, gráficos ECharts
(con `animation: false`), índices comparativos, historial. Cuando termina de dibujar debe poner
`document.body.dataset.ready = "1"` (report.py espera esa señal antes de imprimir).

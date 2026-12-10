<div align="center">

<img src="packaging/jump-cybersutro.svg" width="96" alt="Ícono JUMP-CYBERSUTRO">

# JUMP-CYBERSUTRO

**Evaluación de saltos verticales con alfombra de contacto USB**
SJ · CMJ · Abalakov · Drop Jump · Saltos reactivos · Test de Bosco 15 s

Software libre (GPL-3.0) · Windows 10/11, macOS y Linux · 100 % local, sin internet ni cuentas

</div>

![Pantalla en vivo](docs/screenshots/en-vivo.png)

## ¿Qué hace?

- **Captura en vivo** con indicador CONTACTO / EN EL AIRE y la altura de cada salto en grande, legible a varios metros.
- **Historial por atleta**: récords personales, evolución por test y métrica (mejor, media ± DE por sesión) e índices comparativos (uso de brazos, elasticidad, reactividad).
- **Reportes PDF** listos para entregar, con gráficos, estadísticas e interpretación: por sesión, historial del atleta y **grupales**.
- **Comparación grupal**: elige los atletas que quieras y compáralos en un test (ranking, media ± DE, CV, puntaje z, menor diferencia importante según Hopkins et al. 2009) o en **todos los tests a la vez** (matriz de rendimiento, perfil radar de cada atleta y ranking por z global).
- **Prueba de alfombra**: muestra en vivo qué sectores detectan el pie para encontrar zonas sin sensor antes de evaluar.
- **Exportación** a Excel (.xlsx) y CSV.
- **Métricas con respaldo científico**: altura por tiempo de vuelo, RSI, potencia (Sayers 1999), potencia de Bosco, rigidez vertical y fuerza máxima por el modelo sinusoidal (Dalleau 2004, Morin 2005). Las fórmulas y referencias, verificadas contra PubMed, están en [docs/sport_science.md](docs/sport_science.md).
- **Filtro de señal robusto** para alfombras con rebote eléctrico o zonas que se abren en el contramovimiento ([docs/electronica.md](docs/electronica.md)).

| Atletas e historial | Reporte PDF |
|---|---|
| ![Atleta](docs/screenshots/atleta.png) | ![Reporte](docs/screenshots/reporte.png) |

| Comparación grupal: perfil de todos los tests |
|---|
| ![Grupos](docs/screenshots/grupos.png) |

## Instalación

| Sistema | Descarga | Requisitos |
|---|---|---|
| **Windows** | [JUMP-CYBERSUTRO-Setup.exe](https://github.com/CyberSutro/jump-cybersutro/releases/latest/download/JUMP-CYBERSUTRO-Setup.exe) | Windows 10 u 11 (usa Microsoft Edge, que ya viene instalado) |
| **Mac** | [JUMP-CYBERSUTRO-macOS.dmg](https://github.com/CyberSutro/jump-cybersutro/releases/latest/download/JUMP-CYBERSUTRO-macOS.dmg) o una línea en Terminal | macOS 11 Big Sur o posterior · Apple Silicon (M1–M4) e Intel |
| **Linux** | una línea en la terminal | Fedora, Ubuntu/Debian, Arch, openSUSE |

En los tres sistemas: no necesita internet ni cuentas, los datos quedan solo en tu equipo y **al actualizar (instalar la versión nueva encima) tus atletas y sesiones se mantienen**. Para probarla sin alfombra, ábrela en **modo demostración**.

### Windows 10/11

1. Descarga **[JUMP-CYBERSUTRO-Setup.exe](https://github.com/CyberSutro/jump-cybersutro/releases/latest/download/JUMP-CYBERSUTRO-Setup.exe)** y ábrelo con doble clic.
2. Si aparece *«Windows protegió su PC»* (el programa es nuevo y no está firmado por una empresa): **Más información → Ejecutar de todas formas**.
3. Sigue el asistente (Siguiente → Instalar). No pide contraseña de administrador.
4. Ábrela desde el menú Inicio: **JUMP-CYBERSUTRO**. Sin alfombra: **JUMP-CYBERSUTRO (demostración)**.

Desinstalar: *Configuración → Aplicaciones → JUMP-CYBERSUTRO → Desinstalar* (tus datos no se borran).

### Mac (macOS 11 o posterior)

**Opción rápida (recomendada):** abre la app **Terminal** (⌘ Espacio, escribe «Terminal») y pega:

```bash
curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/install-mac.sh | bash
```

Descarga la última versión, la copia a **Aplicaciones** y la abre. No pide contraseña ni muestra avisos de seguridad. Para actualizar, vuelve a pegar la misma línea.

**Opción con descarga:**

1. Descarga **[JUMP-CYBERSUTRO-macOS.dmg](https://github.com/CyberSutro/jump-cybersutro/releases/latest/download/JUMP-CYBERSUTRO-macOS.dmg)** y ábrelo.
2. Arrastra **JUMP-CYBERSUTRO** a la carpeta **Aplicaciones**.
3. La primera vez, macOS dice que *no puede verificar al desarrollador* (la app es gratuita y no está firmada con una cuenta de pago de Apple). Ciérralo y ve a **Ajustes del Sistema → Privacidad y seguridad**; abajo aparece *«Se bloqueó JUMP-CYBERSUTRO»*: haz clic en **Abrir igualmente** y confirma. Solo se hace una vez. (En macOS 13 o anterior basta con clic derecho sobre la app → **Abrir**.)

La app abre a pantalla completa. Modo demostración: menú **JUMP-CYBERSUTRO → Abrir en modo demostración**. Al guardar el primer PDF, macOS pregunta si la app puede usar la carpeta Documentos: responde **Permitir**.

Desinstalar: arrastra JUMP-CYBERSUTRO desde Aplicaciones a la Papelera (tus datos no se borran).

### Linux

En una terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/install.sh | bash
```

O descargando el código: `git clone https://github.com/cybersutro/jump-cybersutro.git && cd jump-cybersutro && ./install.sh`

El instalador agrega lo que falte (Python 3, GTK 4 y WebKitGTK 6; te pedirá tu contraseña solo para eso) y crea el acceso **JUMP-CYBERSUTRO** en el menú de aplicaciones. También se abre desde la terminal:

```bash
jump-cybersutro            # pantalla completa
jump-cybersutro --demo     # modo demostración (sin alfombra)
jump-cybersutro --windowed # en ventana
```

Desinstalar: `~/.local/share/jump-cybersutro/app/uninstall.sh` (tus datos no se borran).

### Dónde quedan tus datos

| | Atletas, sesiones y saltos | Reportes PDF | Exportaciones Excel/CSV | Registro de errores |
|---|---|---|---|---|
| Windows | `%LOCALAPPDATA%\JUMP-CYBERSUTRO\` | `Documentos\JUMP-CYBERSUTRO\` | Descargas | `%LOCALAPPDATA%\JUMP-CYBERSUTRO\registro.txt` |
| Mac | `~/Library/Application Support/JUMP-CYBERSUTRO/` | `Documentos/JUMP-CYBERSUTRO/` | Descargas | `~/Library/Application Support/JUMP-CYBERSUTRO/registro.txt` |
| Linux | `~/.local/share/jump-cybersutro/` | `~/Documentos/JUMP-CYBERSUTRO/` | `~/Documentos/JUMP-CYBERSUTRO/` | la terminal |

Para respaldar o pasar los datos a otro equipo, copia la carpeta de la primera columna (con la app cerrada).

### Teclado

| | Windows | Mac | Linux |
|---|---|---|---|
| En vivo · Atletas · Grupos · Alfombra · Ajustes | F1 · F2 · F3 · F4 · F5 | ⌘1 · ⌘2 · ⌘3 · ⌘4 · ⌘5 (o fn+F1…F5) | F1 · F2 · F3 · F4 · F5 |
| Iniciar / pausar captura | Espacio | Espacio | Espacio |
| Pantalla completa | F11 | ⌃⌘F | F11 |
| Recargar | Ctrl+R | ⌘R | Ctrl+R |
| Salir | Alt+F4 | ⌘Q | Ctrl+Q |

## Hardware compatible

Cualquier alfombra de contacto que el computador reconozca como **control de juego USB** (HID: evdev en Linux, «Dispositivos de juego» en Windows, IOKit HID en Mac). Se probó con una alfombra basada en el chip DragonRise `0079:0011` ("USB Gamepad"). La app lee todos los botones y ejes del dispositivo: hay contacto cuando cualquiera está activo.

### Antes de evaluar: mapea tu alfombra

Muchas alfombras baratas (incluidas las de baile) **no detectan en toda su superficie**: tienen sectores con sensor y zonas muertas entre ellos. La unidad de prueba tiene 7 sectores. Si el atleta despega o cae en una zona muerta, la app ve un "vuelo" falso o pierde el salto.

1. Abre **Alfombra** (`F4`; en Mac `⌘4`) y párate en distintos puntos. En verde hay sensor; en ámbar, estando de pie, hay una zona muerta.
2. Marca con cinta dónde va cada pie, idealmente cada uno sobre un sector distinto.
3. Evalúa siempre en esa misma posición. Antes de cada salto, la pantalla en vivo debe decir **CONTACTO**.

La app además protege los datos: descarta vuelos imposibles (más de 85 cm). En SJ, CMJ y Abalakov también excluye los saltos que no parten desde apoyo quieto; quedan marcados, y el evaluador puede incluirlos de nuevo.

Si la alfombra no aparece:
- **Windows:** conéctala y espera unos segundos. Debe aparecer en *Panel de control → Dispositivos e impresoras* o al escribir `joy.cpl` en Inicio («Configurar dispositivos de juego USB»). Ahí mismo puedes ver qué botones se encienden al pisar.
- **Mac:** conéctala directo o con un adaptador USB-C. Debe aparecer en *menú Apple → Acerca de este Mac → Más información → Informe del sistema → USB* (por ejemplo «USB Gamepad»). Los controles de juego no necesitan permisos especiales.
- **Linux:** revisa que esté conectada (`ls /dev/input/by-id/`). En distribuciones sin systemd-logind puede faltar el permiso de lectura: agrega tu usuario al grupo `input`.

### Alfombras Bluetooth (en preparación)

Las alfombras **Bluetooth** (por ejemplo, la versión inalámbrica de DM Jump) todavía no se pueden usar: cada marca envía los datos a su manera y no lo publica. Si tienes una, puedes ayudar a agregarla con la **Captura Bluetooth**. Es una herramienta aparte que graba en un minuto lo que envía la alfombra mientras el atleta se sube y salta. Con ese archivo se escribe el lector.

| Sistema | Captura Bluetooth |
|---|---|
| Windows | Descarga [JUMP-CYBERSUTRO-CapturaBluetooth.exe](https://github.com/CyberSutro/jump-cybersutro/releases/latest/download/JUMP-CYBERSUTRO-CapturaBluetooth.exe) y ábrelo |
| Mac y Linux | `curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/captura-bluetooth.sh \| bash` |

La herramienta solo escucha: no cambia nada en la alfombra. Los pasos, qué contiene el archivo y cómo enviarlo están en [docs/BLUETOOTH.md](docs/BLUETOOTH.md).

## Limitaciones honestas

Una alfombra de contacto mide **tiempos**, no fuerzas. Altura, potencia, fuerza y rigidez son **estimaciones** a partir del tiempo de vuelo y de contacto, y la app las marca así. Aterrizar con las rodillas flexionadas alarga el vuelo y sobrestima la altura. Distintas alfombras dan valores absolutos distintos (Whitmer et al. 2015), así que compara a cada atleta consigo mismo y con el mismo equipo.

## Desarrollo

```bash
python3 server.py --demo --port 8765     # servidor solo, abre http://127.0.0.1:8765
python3 app.py --demo --windowed --dev   # ventana con inspector web
python3 -m unittest discover tests       # pruebas
python app_win.py --demo --windowed      # en Windows (con Python 3.13 instalado)
python3 app_mac.py --demo --windowed     # en Mac (pip install pyobjc-framework-WebKit)
```

Solo usa la biblioteca estándar de Python, PyGObject (GTK 4 + WebKit 6, solo en Linux), PyObjC (solo en Mac, va incluido en el .app) y [Apache ECharts](https://echarts.apache.org) para los gráficos. En Windows la ventana y los PDF los pone Microsoft Edge (`app_win.py`, `winplat.py`) y la alfombra se lee con la API de joystick de Windows (`mat_win.py`). En Mac la ventana y los PDF usan WebKit nativo por PyObjC (`app_mac.py`, `macplat.py`) y la alfombra se lee con IOKit HID (`mat_mac.py`). Los instaladores de Windows (.exe) y Mac (.dmg universal) los arma y prueba GitHub Actions en equipos reales ([.github/workflows/build.yml](.github/workflows/build.yml)); para publicar una versión basta con subir la etiqueta `vX.Y.Z` que coincida con `APP_VERSION`. La arquitectura está descrita en [docs/CONTRACT.md](docs/CONTRACT.md).

## Dedicatoria

> *Saltar es desafiar la gravedad por un instante. Aprender, también.*
>
> A mi maestro, el profesor **Eduardo Báez**, y a mis colegas y futuros estudiantes de **Tecnología en Deportes y Recreación de la Universidad de Playa Ancha**. Venimos de aulas donde el equipamiento escasea, y aprendimos que el conocimiento que no se comparte se vuelve privilegio. Para quienes nunca hemos tenido de sobra, el acceso libre y el código abierto son nuestro único camino. Los invito a seguir inquietos en este tiempo de inteligencia artificial y desigualdad abrumadora: a desarmar, preguntar, medir y volver a armar.
>
> Este código es de ustedes. Úsenlo, mejórenlo y vuelvan a regalarlo. — *Luis Salinas*
>
> [Leer la dedicatoria completa](DEDICATORIA.md)

## Licencia y autoría

Copyright © 2026 **Luis Salinas** · Tecnólogo en Deportes y Recreación · Magíster en Ciencias de la Salud y el Deporte · Ingeniero en Ciberseguridad · [adansalinas.cl](https://adansalinas.cl)

JUMP-CYBERSUTRO es software libre: puedes usarlo, estudiarlo, modificarlo y redistribuirlo bajo los términos de la [Licencia Pública General GNU v3 o posterior](LICENSE). Las versiones modificadas que distribuyas deben mantener la misma licencia.

Incluye Apache ECharts 5.6 (licencia Apache-2.0, ver `web/vendor/`).

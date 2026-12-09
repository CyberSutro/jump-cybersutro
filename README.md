<div align="center">

<img src="packaging/jump-cybersutro.svg" width="96" alt="Ícono JUMP-CYBERSUTRO">

# JUMP-CYBERSUTRO

**Evaluación de saltos verticales con alfombra de contacto USB**
SJ · CMJ · Abalakov · Drop Jump · Saltos reactivos · Test de Bosco 15 s

Software libre (GPL-3.0) · Windows 10/11 y Linux · 100 % local, sin internet ni cuentas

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

## Instalación en Windows 10/11

1. **Descarga el instalador:** [JUMP-CYBERSUTRO-Setup.exe](https://github.com/CyberSutro/jump-cybersutro/releases/latest/download/JUMP-CYBERSUTRO-Setup.exe)
2. **Ábrelo con doble clic.** Como el programa es nuevo y no está firmado por una empresa, Windows puede mostrar *«Windows protegió su PC»*. Haz clic en **Más información** y luego en **Ejecutar de todas formas**.
3. Sigue el asistente (Siguiente → Instalar). No pide contraseña de administrador ni instala nada más.
4. Abre **JUMP-CYBERSUTRO** desde el menú Inicio (o desde el escritorio, si marcaste el acceso directo). Para probarla sin alfombra usa **JUMP-CYBERSUTRO (demostración)**.

La app usa **Microsoft Edge**, que ya viene con Windows 11, como ventana: se abre sin barra de direcciones ni pestañas, y al cerrarla se cierra la app. Para actualizar, descarga e instala la versión nueva encima; tus datos se mantienen. Para desinstalar: *Configuración → Aplicaciones → JUMP-CYBERSUTRO → Desinstalar* (tus datos no se borran).

- Datos (atletas, sesiones y saltos): `%LOCALAPPDATA%\JUMP-CYBERSUTRO\`
- PDF: `Documentos\JUMP-CYBERSUTRO\` · Exportaciones Excel/CSV: carpeta *Descargas*
- Si algo falla, el registro está en `%LOCALAPPDATA%\JUMP-CYBERSUTRO\registro.txt`

Todas las versiones están en [Releases](https://github.com/CyberSutro/jump-cybersutro/releases).

## Instalación en Linux

En una terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/install.sh | bash
```

O descargando el código:

```bash
git clone https://github.com/cybersutro/jump-cybersutro.git
cd jump-cybersutro
./install.sh
```

El instalador agrega lo que falte (Python 3, GTK 4 y WebKitGTK 6) en Fedora, Ubuntu/Debian, Arch y openSUSE. Además crea el comando y el acceso en el menú de aplicaciones. No instala nada fuera de tu usuario salvo esas dependencias.

## Uso en Linux

```bash
jump-cybersutro            # abre la app a pantalla completa
jump-cybersutro --demo     # pruébala sin alfombra (saltos simulados)
jump-cybersutro --windowed # en ventana
```

También aparece como **JUMP-CYBERSUTRO** en el menú de aplicaciones. Teclas: `F11` pantalla completa · `Ctrl+R` recargar · `Ctrl+Q` salir (en Windows: `F11` y `Ctrl+R` igual; para salir, `Alt+F4` o cierra la ventana).

Tus datos (atletas, sesiones y saltos) se guardan en `~/.local/share/jump-cybersutro/`. Los PDF y las exportaciones quedan en `~/Documentos/JUMP-CYBERSUTRO/`.

## Hardware compatible

Cualquier alfombra de contacto que el computador reconozca como **control de juego USB** (HID: evdev en Linux, «Dispositivos de juego» en Windows). Se probó con una alfombra basada en el chip DragonRise `0079:0011` ("USB Gamepad"). La app lee todos los botones y ejes del dispositivo: hay contacto cuando cualquiera está activo.

### Antes de evaluar: mapea tu alfombra

Muchas alfombras baratas (incluidas las de baile) **no detectan en toda su superficie**: tienen sectores con sensor y zonas muertas entre ellos. La unidad de prueba tiene 7 sectores. Si el atleta despega o cae en una zona muerta, la app ve un "vuelo" falso o pierde el salto.

1. Abre **Alfombra** (tecla `F4`) y párate en distintos puntos. En verde hay sensor; en ámbar, estando de pie, hay una zona muerta.
2. Marca con cinta dónde va cada pie, idealmente cada uno sobre un sector distinto.
3. Evalúa siempre en esa misma posición. Antes de cada salto, la pantalla en vivo debe decir **CONTACTO**.

La app además protege los datos: descarta vuelos imposibles (más de 85 cm). En SJ, CMJ y Abalakov también excluye los saltos que no parten desde apoyo quieto; quedan marcados, y el evaluador puede incluirlos de nuevo.

Si la alfombra no aparece:
- **Windows:** conéctala y espera unos segundos. Debe aparecer en *Panel de control → Dispositivos e impresoras* o al escribir `joy.cpl` en Inicio («Configurar dispositivos de juego USB»). Ahí mismo puedes ver qué botones se encienden al pisar.
- **Linux:** revisa que esté conectada (`ls /dev/input/by-id/`). En distribuciones sin systemd-logind puede faltar el permiso de lectura: agrega tu usuario al grupo `input`.

## Limitaciones honestas

Una alfombra de contacto mide **tiempos**, no fuerzas. Altura, potencia, fuerza y rigidez son **estimaciones** a partir del tiempo de vuelo y de contacto, y la app las marca así. Aterrizar con las rodillas flexionadas alarga el vuelo y sobrestima la altura. Distintas alfombras dan valores absolutos distintos (Whitmer et al. 2015), así que compara a cada atleta consigo mismo y con el mismo equipo.

## Desarrollo

```bash
python3 server.py --demo --port 8765     # servidor solo, abre http://127.0.0.1:8765
python3 app.py --demo --windowed --dev   # ventana con inspector web
python3 -m unittest discover tests       # pruebas
python app_win.py --demo --windowed      # en Windows (con Python 3.13 instalado)
```

Solo usa la biblioteca estándar de Python, PyGObject (GTK 4 + WebKit 6, solo en Linux) y [Apache ECharts](https://echarts.apache.org) para los gráficos. En Windows la ventana y los PDF los pone Microsoft Edge (`app_win.py`, `winplat.py`) y la alfombra se lee con la API de joystick de Windows (`mat_win.py`). El instalador de Windows lo arma y lo prueba GitHub Actions en un Windows real ([.github/workflows/build.yml](.github/workflows/build.yml)); para publicar una versión basta con subir la etiqueta `vX.Y.Z` que coincida con `APP_VERSION`. La arquitectura está descrita en [docs/CONTRACT.md](docs/CONTRACT.md).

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

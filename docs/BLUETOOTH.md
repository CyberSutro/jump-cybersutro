# Alfombras Bluetooth: cómo ayudar a agregarlas

JUMP-CYBERSUTRO lee hoy alfombras **USB** (las que el computador reconoce como control de juego). Las alfombras **Bluetooth** (por ejemplo, la versión inalámbrica de DM Jump) usan cada una su propio idioma, que no está publicado. Para aprender ese idioma hace falta grabar lo que la alfombra envía mientras alguien se sube y salta. Eso hace la **Captura Bluetooth**: con un archivo de captura se puede escribir el lector de esa alfombra.

La herramienta **solo escucha**: no cambia la configuración de la alfombra ni le envía órdenes.

## 1. Descarga y abre la herramienta

| Sistema | Cómo |
|---|---|
| **Windows 10/11** | Descarga [JUMP-CYBERSUTRO-CapturaBluetooth.exe](https://github.com/CyberSutro/jump-cybersutro/releases/latest/download/JUMP-CYBERSUTRO-CapturaBluetooth.exe) y ábrelo con doble clic. Si aparece *«Windows protegió su PC»*: **Más información → Ejecutar de todas formas**. |
| **Mac** (macOS 11+) | Abre **Terminal** y pega:<br>`curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/captura-bluetooth.sh \| bash`<br>La primera vez macOS pregunta si Terminal puede usar Bluetooth: responde **Permitir**. |
| **Linux** (64 bits) | En una terminal:<br>`curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/captura-bluetooth.sh \| bash` |

No se instala nada: el programa se ejecuta y se borra al cerrar (en Windows queda solo el .exe descargado).

## 2. Antes de empezar

- Enciende la alfombra y déjala a menos de 2 metros del computador.
- **Cierra la app del celular** que usa la alfombra, o apaga el Bluetooth del celular. Muchas alfombras aceptan una sola conexión a la vez.
- Revisa que el Bluetooth del computador esté encendido.

## 3. Graba (un minuto)

1. La herramienta busca durante 10 segundos y muestra los dispositivos cercanos. Los que tienen un nombre parecido a una alfombra salen primero, marcados con ★. Escribe el **número** de tu alfombra y presiona Enter. Si no aparece, presiona Enter para buscar de nuevo.
2. Escribe la marca y el modelo (opcional).
3. La herramienta se conecta y muestra lo que la alfombra ofrece. Presiona Enter para empezar.
4. El atleta sigue las instrucciones que aparecen en pantalla:

   | Fase | Qué hacer | Duración |
   |---|---|---|
   | 1 | Bajarse de la alfombra y no tocarla | 8 s |
   | 2 | Subirse con los dos pies y quedarse quieto | 8 s |
   | 3 | Hacer **5 saltos**, cayendo siempre sobre la alfombra | 20 s |
   | 4 | Bajarse de la alfombra | 6 s |

   Mientras tanto, en la pantalla aparecen los datos que cambian.
5. Al terminar, la herramienta dice si encontró la señal de contacto (por ejemplo: *«La alfombra SÍ envía el contacto… contó 5 despegues»*). Guarda el archivo `captura-bluetooth-….json` en tu **Escritorio** y abre la carpeta.

Si algo sale mal, puedes repetir la grabación las veces que quieras. Ctrl+C la corta y guarda lo grabado hasta ese momento.

## 4. Envía la captura

Abre un aviso en [github.com/CyberSutro/jump-cybersutro/issues/new](https://github.com/CyberSutro/jump-cybersutro/issues/new) con el título **«Captura Bluetooth: marca y modelo»** y arrastra el archivo `.json` al mensaje. Si puedes, agrega una foto de la etiqueta de la alfombra.

### Qué contiene el archivo

- El nombre y la dirección Bluetooth **de la alfombra elegida**. No guarda los demás dispositivos de la lista.
- La lista de servicios Bluetooth de la alfombra y lo que envió durante las fases, con la hora de cada dato.
- El sistema operativo y la versión de la herramienta.

No contiene datos de atletas ni de tu computador.

## Si la alfombra no envía nada

Si el resultado dice *«No llegó ningún dato»* o *«ninguno cambió claramente al subirse»*, la alfombra probablemente espera una orden de su app antes de empezar a enviar. Envía igual la captura y, si tienes un **celular Android** con la app de la alfombra, agrega un registro de esa app:

1. En Android activa las **Opciones de desarrollador** (Ajustes → Acerca del teléfono → toca 7 veces *Número de compilación*).
2. En Opciones de desarrollador activa **Registro de rastreo HCI de Bluetooth** (*Bluetooth HCI snoop log*). Apaga y enciende el Bluetooth.
3. Abre la app de la alfombra, conéctala y haz las mismas cuatro fases.
4. Desactiva el registro y genera un **informe de errores** (Opciones de desarrollador → *Crear informe de errores*). El archivo `btsnoop_hci.log` va dentro del .zip; envía ese .zip o ese archivo junto con la captura.

## Para quien escribe el lector

Cada captura trae, en `analisis.candidatos`, qué dato cambia entre «fuera» y «encima», en qué byte, y cuántos despegues contó en la fase de saltos. Con eso basta para un lector que traduzca las notificaciones a contacto/sin contacto y alimente `JumpDetector` (`mat.py`), igual que los lectores USB. La herramienta usa [bleak](https://github.com/hbldh/bleak), que funciona en Windows, Mac y Linux. Para probarla sin alfombra: `python3 tools/captura_bluetooth.py --autoprueba`.

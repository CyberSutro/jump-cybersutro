## Novedades de la 1.4.2

### Aviso de «Medición dudosa»

Si la alfombra no detecta bien los pies, el tiempo de vuelo puede salir inflado (por ejemplo, un SJ de 39 cm en alguien que salta 23). Ahora la app lo detecta: cuando la alfombra se corta justo antes del salto y solo un sector marca el despegue, o cuando se despega en un sector y se cae en otro, el salto queda **excluido como «Medición dudosa»** y aparece un aviso. Si estás seguro de que fue bueno, inclúyelo con el ojo.

**Consejo:** ubica los pies sobre la unión de dos sectores de la alfombra. Párate en puntillas: la pantalla debe seguir diciendo CONTACTO.

### Drop Jump corregido

En el test **DJ** todos los saltos quedaban excluidos con el motivo «no partió desde posición quieta». Ya se registran normalmente, con su tiempo de contacto y RSI.

## Novedades de la 1.4.1

### Borrar saltos al instante en la pantalla En vivo

Si un salto no sirve, bórralo en el momento con:

- el botón **Borrar** junto a «Último salto», arriba del número grande,
- la tecla **Supr** (en Mac, la tecla **delete ⌫**),
- o el basurero de cada fila del Registro.

Ya no pide confirmación: aparece un aviso con **Deshacer** durante unos segundos por si te equivocas, y el salto vuelve con su mismo número y valores.

### Menos saltos falsos después de aterrizar

Al reacomodar el peso justo después de caer, la alfombra a veces deja de marcar contacto unos 200–300 ms y aparecía un segundo «salto» pequeño. Ahora se descarta solo cuando claramente no es el salto real.

**Consejo:** la alfombra puede dejar de detectar a una persona que mueve mucho el peso de un pie al otro. Pide al atleta que se quede quieto antes y después de cada salto, y usa la pantalla **Alfombra** para ver qué sectores marcan.

## Instalar CYBER-JUMP

### Mac (macOS 11 o posterior · Apple Silicon e Intel)

**Lo más rápido:** abre **Terminal** y pega

```
curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/install-mac.sh | bash
```

La descarga, la copia a Aplicaciones y la abre, sin avisos de seguridad.

**O con descarga:** baja **CYBER-JUMP-macOS.dmg** (en *Assets*, aquí abajo), ábrelo y arrastra la app a **Aplicaciones**. La primera vez macOS dice que no puede verificar al desarrollador (la app es gratuita y no está firmada con una cuenta de pago de Apple): ve a **Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente**. Solo una vez.

### Windows 10/11

Descarga **CYBER-JUMP-Setup.exe** (en *Assets*), ábrelo y sigue el asistente. Si aparece *«Windows protegió su PC»*: **Más información → Ejecutar de todas formas**.

### Linux

```
curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/install.sh | bash
```

En los tres sistemas, instalar encima de una versión anterior **mantiene tus atletas y sesiones**.

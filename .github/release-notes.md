## JUMP-CYBERSUTRO ahora también funciona en Mac

### Mac (macOS 11 o posterior · Apple Silicon e Intel)

**Lo más rápido:** abre **Terminal** y pega

```
curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/install-mac.sh | bash
```

La descarga, la copia a Aplicaciones y la abre, sin avisos de seguridad.

**O con descarga:** baja **JUMP-CYBERSUTRO-macOS.dmg** (en *Assets*, aquí abajo), ábrelo y arrastra la app a **Aplicaciones**. La primera vez macOS dice que no puede verificar al desarrollador (la app es gratuita y no está firmada con una cuenta de pago de Apple): ve a **Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente**. Solo una vez.

### Windows 10/11

Descarga **JUMP-CYBERSUTRO-Setup.exe** (en *Assets*), ábrelo y sigue el asistente. Si aparece *«Windows protegió su PC»*: **Más información → Ejecutar de todas formas**.

### Linux

```
curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/install.sh | bash
```

En los tres sistemas, instalar encima de una versión anterior **mantiene tus atletas y sesiones**.

### Novedades

- **macOS:** app nativa (ventana con WebKit, reportes PDF, lectura de la alfombra USB por IOKit), universal para Apple Silicon e Intel. Atajos ⌘1–⌘5 y menú para abrir en modo demostración.
- **Pantallas de notebook:** la pantalla en vivo, los indicadores y el menú lateral se adaptan a 1280–1600 px de ancho (MacBook y notebooks de 13–15"), sin textos montados ni cifras cortadas.
- **Linux:** el instalador ahora deja `uninstall.sh` junto a la app.

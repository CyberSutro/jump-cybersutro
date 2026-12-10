## Novedades de la 1.3.1

### Captura Bluetooth: para agregar alfombras inalámbricas

Las alfombras **Bluetooth** (por ejemplo, la versión inalámbrica de DM Jump) todavía no se pueden usar en JUMP-CYBERSUTRO, porque cada marca envía los datos a su manera. Esta versión trae una herramienta aparte para que quien tenga una ayude a agregarla. En un minuto graba lo que envía la alfombra mientras el atleta se baja, se sube y hace 5 saltos. Al final dice si encontró la señal de contacto y deja un archivo en el Escritorio para enviar. Solo escucha: no cambia nada en la alfombra.

- **Windows:** descarga **JUMP-CYBERSUTRO-CapturaBluetooth.exe** (en *Assets*) y ábrelo.
- **Mac y Linux:** en Terminal, `curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/captura-bluetooth.sh | bash`

Instrucciones completas: [docs/BLUETOOTH.md](https://github.com/CyberSutro/jump-cybersutro/blob/main/docs/BLUETOOTH.md).

La app no cambia respecto de la 1.3.0.

## Instalar JUMP-CYBERSUTRO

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

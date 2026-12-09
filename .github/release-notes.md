## JUMP-CYBERSUTRO ahora también funciona en Windows 10/11

### Instalar en Windows

1. Descarga **JUMP-CYBERSUTRO-Setup.exe** (en *Assets*, aquí abajo).
2. Ábrelo con doble clic. Si Windows muestra *«Windows protegió su PC»*, haz clic en **Más información** y luego en **Ejecutar de todas formas**. Aparece porque el programa es nuevo y no está firmado por una empresa.
3. Sigue el asistente. No pide contraseña de administrador.
4. Abre **JUMP-CYBERSUTRO** desde el menú Inicio. Para probarla sin alfombra usa **JUMP-CYBERSUTRO (demostración)**.

La app usa Microsoft Edge, que ya viene con Windows 11, como ventana. Tus datos quedan en tu equipo (`%LOCALAPPDATA%\JUMP-CYBERSUTRO`) y los PDF en `Documentos\JUMP-CYBERSUTRO`.

**Actualizar:** instala la versión nueva encima de la anterior; los datos se mantienen.

### Linux

Sigue igual: `curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/install.sh | bash`

### Novedades

- **Windows 10/11:** instalador, lectura de la alfombra USB, ventana y reportes PDF.
- **En vivo:** botón *Cambiar test* para pasar de un test a otro sin terminar la sesión.
- **Seguridad:** el servidor local solo responde a la ventana de la app (clave secreta por ejecución), con protección contra clickjacking. Además, la simulación de saltos solo funciona en modo demo y el instalador de Linux ya no toma archivos de la carpeta actual.

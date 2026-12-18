# Electrónica y procesamiento de señal (`mat.py`)

## 1. Hardware y lectura

- Alfombra con codificador DragonRise 0079:0011 ("USB Gamepad"), leída como evdev.
- `mat.py` lee directamente `struct input_event` (`'llHHi'`, 24 bytes) con `os.read` + `select`.
  La implementación es propia y solo se basa en la documentación del kernel de Linux.
- Al abrir el dispositivo, y después de un `SYN_DROPPED`, se lee el estado actual con
  `ioctl(EVIOCGKEY)` y `ioctl(EVIOCGABS)`. Así no se pierde el caso de alguien que ya está encima.
- Búsqueda del dispositivo, en este orden: la ruta dada, `/dev/input/by-id/*Gamepad*event*` y
  `/proc/bus/input/devices` (nombre "Gamepad" o `Vendor=0079 Product=0011`).
- Si se desenchufa (`read` devuelve error o EOF): se emite `contact off` (si había contacto) y
  `status connected=false`, y se reintenta cada 1 s. Al volver se emite `status connected=true`.
- Los tiempos usados son los timestamps del kernel de cada evento (CLOCK_REALTIME, el reloj por
  defecto de evdev). `time.time()` solo sirve para avanzar los temporizadores cuando no llegan eventos.
- Contacto = cualquier canal activo: EV_KEY 290/294/295/297 con value 1, o EV_ABS 1 distinto de 127.

## 2. Hallazgos del log `tests/probe_cmj_y_rebotes.log`

Los tiempos son relativos al primer evento. El usuario declaró: de pie unos 8 s, 3 CMJ fuertes con
pausa, pausa larga y unos 5 rebotes.

Comportamiento por canal:

| canal | cuándo aparece | comportamiento |
|---|---|---|
| K295 | de pie 0.6–8.15 s, pausa larga 14.5–18.6 s, rebotes | estable. Durante la fase de CMJ solo da destellos de 24 ms, uno de ellos **aislado en pleno vuelo** (12.280 s) |
| A1 (eje) | solo de pie al inicio | "flota": alterna 127↔255 con huecos de 16–72 ms mientras K295 sigue firme. Por sí solo no causa nada, porque K295 lo cubre |
| K294 | toda la fase de CMJ | **es el canal problemático**. Durante esa fase es casi el único activo y muestra caídas de 16, 24, 40, 48, 152, 216, 392 y 416 ms con la persona encima |
| K297 | 2 destellos (64 y 72 ms) junto con K294 | irrelevante |
| K290 | rebotes, junto con K295 | rebotes de 16–24 ms al final |

Duraciones del OR de todos los canales en la zona de CMJ (OFF = todos libres):

```
de pie 8152 | OFF 416 | on 40 | off 24 | on 112 | OFF 152 | on 128 | OFF 552 | on 1200 |
OFF 216 | on 112 | OFF 392 | on 592 | OFF 192 | on 24 | OFF 328 | on 1328 (huecos 40,16) |
off 48 | on 104 | OFF 400 | on 4104 (pausa)
```

Interpretación:

1. **Rebotes del interruptor (≤ 48 ms)** al apoyar y al soltar, como dice el contrato.
2. **Aperturas largas en apoyo (152–416 ms)**. Aparecen siempre justo **antes** del vuelo real de
   cada CMJ, y la secuencia encaja con la fase de **descarga (unweighting) del contramovimiento**:
   la fuerza baja de golpe del peso corporal, y en la zona K294 la presión no alcanza a mantener
   cerrado el contacto. Después la frenada y el impulso (fuerza > peso) lo vuelven a cerrar
   durante 450–600 ms y llega el despegue real. Los CMJ 1 y 2 muestran exactamente esto:
   `OFF 416 … on … OFF 552(vuelo)` y `OFF 216, on 112, OFF 392, on 592, OFF 544(vuelo)`.
3. **Conclusión importante:** un artefacto de 392–416 ms es **indistinguible por duración** de
   un salto real de ~19–21 cm. Ningún filtro de tiempo local (debounce, histéresis, tiempos
   mínimos) puede separarlos. Hace falta contexto: lo que pasa después (sección 3.3).

## 3. Algoritmo (3 capas, lógica pura en `JumpDetector`, testeable con logs)

### 3.1 Capa 1: debounce asimétrico con fechado al primer flanco (`ContactDebouncer`)
- Para creer un despegue, todos los canales deben estar libres `release_confirm_ms = 60` seguidos
  (cubre las caídas de ≤ 48 ms en apoyo).
- Para creer un aterrizaje, algún canal debe estar activo `touch_confirm_ms = 40` seguidos (filtra
  el destello aislado de 24 ms en vuelo).
- Si durante la confirmación vuelve el estado anterior por menos de `bounce_ms = 60`, es un
  rebote y la transición **sigue fechada en su primer flanco**, que es el instante físico real.
  Ejemplo: despegue de los rebotes con `off 40 / on 48 / off 304` → despegue en el primer flanco.
- Esta capa emite los eventos `contact` en vivo (latencia de 40–60 ms).

### 3.2 Capa 2: límites físicos (`JumpSegmenter`)
- `min_flight_ms = 100`: un vuelo más corto no es humano y el contacto se considera continuo.
- `min_contact_ms = 80`: un contacto más corto entre dos vuelos no es humano (los reactivos
  reales son ≥ 80–100 ms) y los dos vuelos se unen.
- `max_flight_ms = 1000` (h = 1,23 m): un "vuelo" más largo significa que la alfombra quedó vacía
  (bajó, o se subió al cajón del DJ). No se cuenta como salto, y el contacto siguiente cuenta como
  "empezó con un aterrizaje" (DJ).

### 3.3 Capa 3: cadenas y preludios de contramovimiento
- Una **cadena** es una secuencia de saltos separados por contactos ≤ `stance_ms = 800`. Un
  contacto más largo es un apoyo estable y cierra la cadena.
- Al cerrar una cadena de 2 a `max_prelude + 1 = 4` vuelos: si el **último** vuelo es
  ≥ `prelude_ratio = 1.2` veces el mayor de los anteriores, los anteriores son artefactos de la
  descarga y se descartan. Solo se emite el último, con `contact_ms` contado desde el inicio del
  apoyo. Esto codifica el hallazgo: los artefactos van antes del salto real y son más cortos.
- Lo mismo vale **después** del salto: si en la cadena hay un vuelo dominante (≥ 1,2 veces todos
  los demás), los demás se descartan aunque vengan después. Caso real (18-12-2026, sesión SJ): tras
  un salto de 456 ms la persona apoya 112 ms y la alfombra se abre 280 ms mientras reacomoda el
  peso; antes eso salía como un segundo "salto" de 9,6 cm.
- Si la cadena llega a 5 vuelos, es una serie reactiva (RJ): se emite todo y el resto de la serie
  sale en vivo.
- `contact_from_landing = True` solo si el contacto empezó con un aterrizaje (o una caída desde
  cajón) y duró ≤ `stance_ms`.
- **Latencia:** un salto aislado se emite unos 0,8 s después de aterrizar, cuando se confirma el
  apoyo. Es el precio de mirar el contexto. En series, desde el 5.º salto sale en vivo.
  `takeoff` y `landing` llegan juntos y con sus timestamps reales.

Todos los parámetros se pueden cambiar con `**tuning` (por ejemplo `prelude_ratio=0` desactiva
la capa 3).

## 4. Resultado sobre el log real

| # | tipo | vuelo (ms) | contacto previo (ms) | altura g·t²/8 |
|---|---|---|---|---|
| 1 | CMJ | 552 | apoyo | 37,4 cm |
| 2 | CMJ | 544 | apoyo | 36,3 cm |
| 3 | CMJ | 400 | apoyo | 19,6 cm |
| 4 | rebote (salida desde apoyo) | 392 | apoyo | 18,9 cm |
| 5 | rebote | 312 | 216 | 11,9 cm |
| 6 | rebote | 288 | 192 | 10,2 cm |
| 7 | rebote | 304 | 240 | 11,3 cm |
| 8 | rebote | 240 | 200 | 7,1 cm |

Se descartaron como preludios los vuelos falsos de 416, 152, 216 y 392 ms. Sin la capa 3 salen 12
"saltos".

**Lo que no se puede asegurar con estos datos:**
- **CMJ 3:** la secuencia es `apoyo … off 48 | on 104 (K294) | OFF 400 | aterriza en K295`.
  Si los 104 ms de contacto fueron reales (el final del impulso en la punta del pie, como el
  `on 128` antes del vuelo del CMJ 1), el vuelo es de **400 ms (19,6 cm)**, y eso es lo que
  reporta el detector. Si en cambio fueran un contacto falso en el aire, el vuelo sería de 552 ms
  (37,4 cm), igual que los otros dos. Esa segunda opción exigiría aceptar "contactos falsos" de
  104 ms, lo que rompe el mínimo físico de 80 ms y borraría contactos reales de DJ. No la adopté.
  Si el usuario está seguro de que los 3 CMJ fueron parecidos, conviene repetir la prueba.
- **Primer rebote:** 392 ms (primer flanco) o 304 ms (último flanco). La regla del primer flanco
  sale del rebote de 48 ms descrito en el contrato. Además, el primer salto de una serie suele ser
  más alto, porque lleva contramovimiento.
- **Aperturas con la persona de pie** (`tests/probe_parado_moviendo_peso.log`, 18-12-2026): de
  pie y moviendo el peso sin despegar (pasar el peso de un pie al otro, puntillas, flexionar), la
  alfombra deja **todos** los sectores libres durante 130 ms a 1,2 s (vistos: 312, 1160, 808, 176,
  128 ms). Con la persona quieta no pasa (K288 firme 9 s). Si esas aperturas quedan aisladas
  (con más de 0,8 s de apoyo antes y después), no hay contexto que las separe de un salto real:
  ningún sector informa contacto. La pantalla muestra EN EL AIRE y se puede registrar un salto
  falso. Es un límite de la alfombra: hay que pedir al atleta que se quede quieto antes y después
  de cada salto, y revisar con "Prueba de alfombra" qué sectores dejan de marcar.
- El filtro de preludios es una **heurística fundada en el mecanismo de descarga, no una ley
  física**. Riesgo: en una serie de 2 a 4 saltos encadenados en que uno sea ≥ 20 % más alto
  que todos los demás, solo se conserva ese. En un test de un solo salto eso es lo
  deseado. En un RJ de 5 o más saltos no aplica.

## 4.1 Medición dudosa (servidor, 1.4.2)

Grabaciones del 18-12-2026 (`tests/probe_*_x3.log`, `tests/probe_sj_cmj_abk_un_sector.log`): con los pies
sobre la unión de **dos sectores**, ambos se sueltan al despegar con 0–16 ms de diferencia y vuelven juntos
al aterrizar; la medición es limpia (CMJ 22–25,5 cm, ABK 26–28 cm, SJ 21–24 cm). Con los pies sobre **un
solo sector** (K294), la alfombra se corta en la sentadilla y el vuelo sale inflado: un SJ de 568 ms
(39,5 cm) en un atleta de ~23 cm. Lo más probable es que el sector marque el despegue al levantar el talón
y el aterrizaje al apoyarlo, con la punta del pie fuera de la zona que detecta.

En los tests de salto único (SJ, CMJ, ABK, DJ), `JumpApp.doubtful_reason` excluye el salto con el motivo
«Medición dudosa» (el evaluador puede incluirlo con el ojo) si:

1. **Despegó en un sector y aterrizó en otro distinto** (sectores que cambian en los 150 ms del despegue y
   del aterrizaje, sin ninguno en común): es un cambio de apoyo, no un salto.
2. **Hubo cortes del contacto filtrado** (de hasta 1 s; uno más largo es bajarse de la alfombra) en los 5 s
   previos al despegue, contados desde el aterrizaje del último salto válido y desde el inicio de la
   captura, **y el despegue lo marcó un solo sector**.

Sobre las grabaciones: los 13 saltos buenos quedan limpios; los dos SJ inflados y los falsos saltos por
cambio de apoyo quedan dudosos. Los cortes solos no bastan: en un CMJ/ABK la descarga del contramovimiento
puede abrir la alfombra aunque la medición sea buena (ABK 1 de `probe_abk_x3.log`).

## 5. Precisión esperada

- Muestreo de unos 8 ms. Cada flanco tiene una incertidumbre de 0–8 ms, así que el vuelo tiene un
  error de ±8 ms.
- h = g·t²/8, por lo que dh = g·t/4 · dt. Con t = 0,5 s y dt = 8 ms: **±1,0 cm** (unos ±3 % a
  30 cm). Con t = 0,3 s: ±0,6 cm (unos ±5 % a 11 cm).
- Contacto: también ±8 ms, que es **±4 % en un contacto de 200 ms**.
- Hay un sesgo sistemático que no se puede medir sin una referencia: el umbral de presión de la
  alfombra adelanta el despegue y atrasa el aterrizaje. Eso **acorta** el vuelo y **subestima** la
  altura. Además, en la zona K294 ese umbral parece alto, lo que agranda el sesgo.

## 6. Recomendaciones de hardware

1. **Revisar la zona/canal K294**: es la que se abre con el peso encima. Puede ser un contacto
   sucio, una lámina con poca presión o un cable flojo. Una alfombra que se mantenga cerrada en
   apoyo haría innecesaria la capa 3 y quitaría la latencia.
2. Durante las pruebas, **pararse en la zona K295/K290**, que se comporta bien. Si se puede,
   marcar en la alfombra el área "buena".
3. Calibrar contra una referencia (plataforma de fuerza, o un video de 240 fps con el despegue y
   el aterrizaje visibles) para medir el sesgo de la sección 5.
4. Si el eje A1 molesta, se puede excluir o darle zona muerta: `abs_rest={}` o `abs_deadzone`.

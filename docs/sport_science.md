# JUMP-CYBERSUTRO — Ciencias del deporte (`science.py`)

Este documento describe los tests, las ecuaciones, los supuestos y las limitaciones del módulo
`science.py`. Cada fórmula o rango viene de la literatura científica citada (autor, año) o se
declara de forma explícita como **definición propia del proyecto**. Los textos son redacción
propia; no se copiaron definiciones, rangos ni umbrales de ningún software comercial.

## 1. Qué mide (y qué no) una alfombra de contacto

La alfombra solo detecta si hay pie apoyado o no. De ahí salen dos tiempos:

- **TV (tiempo de vuelo)**: desde el despegue hasta el aterrizaje.
- **TC (tiempo de contacto)**: desde un aterrizaje hasta el despegue siguiente (solo tiene sentido
  en saltos con rebote: Drop Jump y saltos continuos).

Todo lo demás se **deriva** de esos dos tiempos y de la masa mediante un modelo físico. No hay
medición de fuerza a lo largo del tiempo, por eso:

- **No se calcula RFD** (tasa de desarrollo de fuerza). Requiere la curva fuerza-tiempo de una
  plataforma de fuerza; cualquier "RFD" sacado de una alfombra sería un número inventado.
- **No se calcula RSI modificado** (altura / tiempo hasta el despegue en CMJ), porque la alfombra
  no ve el inicio del contramovimiento.
- **No se calcula fuerza pico en SJ/CMJ/ABK**. Solo hay una estimación de fuerza *media* si se
  conoce la distancia de impulso (método de Samozino, opcional).

Las métricas que son modelos o regresiones están marcadas como **ESTIMACIÓN** en
`METRICS[...]["description"]`.

### Fuentes de error típicas

1. **Postura de aterrizaje.** El método del tiempo de vuelo supone que el centro de masa está a la
   misma altura al despegar y al aterrizar. Si el atleta aterriza con rodillas o caderas flexionadas,
   o en puntas exageradas, el TV se alarga y la altura se **sobreestima**; si despega en puntas y
   aterriza con talones, ocurre lo contrario (Kibele 1998; Linthorne 2001). Por eso todos los
   protocolos piden aterrizar con piernas extendidas.
2. **Encoger las piernas en el aire** alarga el TV de forma artificial.
3. **Resolución temporal.** La alfombra reporta cada ~8 ms; un error de ±8 ms en un TV de 500 ms
   equivale a ~±1 cm de altura.
4. **Rebotes del contacto eléctrico** (16-48 ms en este hardware). Los filtra `mat.py`; `science.py`
   además rechaza vuelos < 150 ms y contactos < 80 ms.
5. **Comparación con otros instrumentos.** Los sistemas basados en tiempo de vuelo son fiables
   entre sesiones pero pueden tener sesgos sistemáticos frente a plataforma de fuerza
   (Glatthorn et al. 2011; Whitmer et al. 2015). Comparar siempre con el mismo instrumento.

## 2. Convenciones

- g = 9,81 m/s². Tiempos de entrada en ms; cálculo interno en unidades SI.
- **Masa del sistema** m_tot = masa corporal + masa extra (chaleco, barra). Magnitudes absolutas
  (N, W, N·s) usan m_tot; las **relativas (W/kg, N/kg) se dividen por la masa corporal**, para que
  reflejen la capacidad del atleta.
- **RSI = altura (m) / TC (s)**, en m/s (Young 1995; Flanagan & Comyns 2008; Flanagan, Ebben & Jensen 2008). El cociente TV/TC
  se entrega aparte como `tv_tc` (adimensional). No se mezclan ambas convenciones.
- Las métricas se redondean según `METRICS[k]["decimals"]`.

## 3. Tests (`TESTS`)

| id | Nombre | Modo | Contacto | Métrica principal |
|---|---|---|---|---|
| `sj` | Squat Jump | single | no | `height_cm` |
| `cmj` | Countermovement Jump | single | no | `height_cm` |
| `abk` | Abalakov (CMJ con brazos) | single | no | `height_cm` |
| `dj` | Drop Jump | single | sí (necesita altura de caída) | `rsi` |
| `rj` | Saltos reactivos continuos (~10 rebotes) | continuous | sí | `rsi` |
| `rj15` | Saltos continuos 15 s (Bosco) | continuous | sí | `bosco_power_wkg` |
| `free` | Modo libre | continuous | sí, si hay rebote | `height_cm` |

El protocolo paso a paso de cada test está en `TESTS[id]["protocol"]` (lo muestra la UI).
Resumen:

- **SJ**: semisentadilla (~90° de rodilla) mantenida 2-3 s, manos en la cintura, salto sin
  contramovimiento. Mide la capacidad concéntrica. Si se ve un descenso previo, anular el intento.
- **CMJ**: desde de pie, contramovimiento rápido y salto, manos en la cintura. Es el test más
  usado para seguimiento neuromuscular (Claudino et al. 2017).
- **ABK**: CMJ con balanceo libre de brazos.
- **DJ**: caída desde cajón (empezar con 30 cm; habitual 20-60 cm), dejándose caer sin impulsarse,
  y rebote inmediato con máxima altura y mínimo contacto. La altura de caída se registra por sesión.
- **RJ**: tras un CMJ inicial (que no cuenta como reactivo), ~10 rebotes con mínimo contacto y
  máxima altura. Evalúa fuerza reactiva y rigidez.
- **RJ15**: test de saltos continuos de Bosco et al. (1983) en su versión de 15 s; el evaluador
  controla la duración (`duration_s` = 15). Estima potencia mecánica media.
- **Libre**: cualquier salto. Siempre calcula las métricas de vuelo; añade las reactivas cuando el
  contacto previo dura entre 80 y 1000 ms (rebote).

**Justificación de `rj15`**: es el único test de la familia que entrega una potencia validada a
partir solo de TV y TC (Bosco et al. 1983), y permite cuantificar la caída de rendimiento. No se
añadió un "CMJ con carga" como test aparte porque cualquier test acepta `extra_mass_kg`.

Campo extra `optional_metrics` (SJ/CMJ/ABK): métricas de Samozino que solo existen si se entrega
la distancia de impulso.

## 4. Métricas (`compute_jump`)

`compute_jump(test_id, flight_ms, contact_ms, body_mass_kg, extra_mass_kg=0, drop_height_cm=None, *, push_off_cm=None)`

### 4.1 De vuelo (todos los tests)

| clave | fórmula | fuente / tipo |
|---|---|---|
| `flight_ms` | medido | directa |
| `height_cm` | h = g·TV²/8 | Asmussen & Bonde-Petersen 1974; Bosco et al. 1983 |
| `v0_ms` | V0 = g·TV/2 = √(2gh) | cinemática de caída libre |
| `impulse_ns` | J = m_tot·V0 | impulso **neto** (cambio de momento desde el reposo; excluye el impulso para sostener el peso) |

Ejemplo: TV = 0,500 s → h = 9,81·0,25/8 = 0,30656 m = **30,66 cm**; V0 = 2,45 m/s.

### 4.2 Potencia en saltos simples (SJ, CMJ, ABK, libre)

| clave | fórmula | fuente / tipo |
|---|---|---|
| `power_w` | P = 60,7·h(cm) + 45,3·m_tot − 2055 | **ESTIMACIÓN**, regresión de Sayers et al. (1999); error típico de estimación de cientos de W |
| `power_wkg` | `power_w` / masa corporal | **ESTIMACIÓN** |

Se eligió Sayers sobre Harman et al. (1991) porque se derivó de una muestra mayor y con SJ y CMJ.
Es una regresión poblacional: sirve para comparar a un atleta consigo mismo, no como medición
individual exacta. En ABK y con carga extra es extrapolación (la ecuación se obtuvo sin brazos
y sin carga). Si el resultado sale ≤ 0 (saltos minúsculos), se devuelve `None`.

### 4.3 Método de Samozino (opcional)

Si se entrega `push_off_cm` (hpo: distancia vertical recorrida por el centro de masa durante el
impulso, medida en el atleta como longitud de pierna extendida menos altura en la posición inicial),
para SJ/CMJ/ABK:

- `mean_force_n` = m_tot·g·(h/hpo + 1)
- `mean_velocity_ms` = √(g·h/2)
- `mean_power_w` = F·v

Fuente: Samozino et al. (2008), validado contra plataforma de fuerza en SJ. Son valores
**medios** durante el impulso, no picos. Todas **ESTIMACIÓN**.

### 4.4 Métricas reactivas (DJ, RJ, RJ15, libre con rebote)

Solo se calculan si 80 ms ≤ TC ≤ 1000 ms. Un contacto más largo no es un rebote (p. ej. el primer
salto de una serie, que parte desde parado) y deja estas métricas en `None`. El servidor debería
además pasar `contact_ms=None` cuando el contacto no empezó con un aterrizaje.

| clave | fórmula | fuente / tipo |
|---|---|---|
| `contact_ms` | medido | directa |
| `rsi` | h(m) / TC(s) | Young 1995; Flanagan & Comyns 2008 |
| `tv_tc` | TV / TC | cociente vuelo/contacto (Flanagan & Comyns 2008) |
| `bosco_power_wkg` | g²·TV·(TV+TC) / (4·TC) · m_tot / masa corporal | **ESTIMACIÓN**, Bosco et al. 1983 |
| `bosco_power_w` | g²·TV·(TV+TC) / (4·TC) · m_tot | **ESTIMACIÓN** |
| `peak_force_n` | Fmax = π/(2·TC) · m_tot · (v_in + v_out + g·TC) | **ESTIMACIÓN**, modelo sinusoidal (Dalleau et al. 2004; Morin et al. 2005) |
| `rel_force_nkg` | Fmax / masa corporal | **ESTIMACIÓN** |
| `k_vert_knm` | k = Fmax/Δy; Δy = Fmax·TC²/(m_tot·π²) − g·TC²/8 | **ESTIMACIÓN**, Morin et al. 2005 (no en DJ) |
| `impact_velocity_ms` (DJ) | √(2·g·h_caída) | **ESTIMACIÓN** (caída libre desde la altura nominal) |

**Modelo sinusoidal.** Se supone que la fuerza vertical durante el contacto es media onda seno.
Su área (2·Fmax·TC/π) debe igualar el impulso total del contacto: m·(v_in + v_out) + m·g·TC.
- En rebotes estables v_in = v_out = g·TV/2 y se obtiene la forma clásica
  Fmax = m·g·(π/2)·(TV/TC + 1) (Morin et al. 2005).
- En **DJ** la velocidad de llegada no es la de salida: se usa v_in = √(2·g·h_caída). Esta
  generalización es una **adaptación propia del proyecto** del mismo balance de impulso. Supone
  que el atleta se dejó caer sin impulsarse; si salta hacia arriba desde el cajón o baja agachado,
  v_in real difiere.
- La **rigidez vertical** se omite en DJ porque el modelo masa-resorte supone rebotes simétricos
  en estado estable (Dalleau et al. 2004), lo que no ocurre en una caída con ganancia de energía.
- El modelo es razonable con contactos cortos y rebotes con poca flexión; con contactos largos y
  mucha flexión de rodilla la forma de la curva deja de parecerse a un seno. Más rigidez **no** es
  siempre mejor, por eso `higher_is_better` es `None` (no se elige "mejor" valor).

Ejemplo (m = 70 kg, TV = 0,5 s, TC = 0,2 s): RSI = 1,53 m/s; TV/TC = 2,5; Bosco = 42,1 W/kg;
Fmax = 3775 N; Δy = 0,1695 m; k = 22,3 kN/m.

**Potencia de Bosco**: la ecuación original se aplica a la serie completa
P = g²·ΣTV·(ΣTV+ΣTC) / (4·n·ΣTC). Por salto se usa la misma con n = 1; en `session_summary` se
calcula con las sumas (`bosco_mean_power_wkg_mass`, por kg de masa movida).

## 5. Validación (`validate_jump`)

Umbrales (definiciones propias del proyecto, con su justificación):

| regla | umbral | justificación |
|---|---|---|
| vuelo mínimo | TV < 150 ms → rechazo | equivale a < 2,8 cm: rebote mecánico, paso o saltito, no un salto de test |
| altura máxima | h > 110 cm (TV > ~947 ms) → rechazo | supera lo registrado en saltos verticales sin carrera; típicamente el atleta salió de la alfombra |
| contacto mínimo | TC < 80 ms → rechazo (tests con contacto) | los contactos más breves descritos en carrera de velocidad de élite rondan los 80-90 ms; por debajo es ruido eléctrico |
| DJ sin contacto o con TC > 1000 ms | rechazo | no se registró la caída o el atleta se detuvo: no es un DJ |

**Outliers respecto a la serie** (definición propia, basada en el z modificado de Iglewicz &
Hoaglin 1993):

- Solo se evalúan si hay **≥ 3 saltos válidos previos** (no excluidos).
- Se calcula la mediana y la MAD (desviación absoluta mediana) del TV previo, y
  z_mod = 0,6745·|TV − mediana| / MAD.
- Se rechaza si **z_mod > 3,5 y además** |TV − mediana| > 25 % de la mediana. La segunda
  condición evita rechazar saltos normales cuando la serie es muy homogénea (MAD casi 0); un 25 %
  de TV equivale a ~56 % de altura, algo que no se explica por variabilidad biológica.
- En tests **continuos** solo se rechazan desviaciones hacia arriba: la caída por fatiga es esperable.
- Se usa mediana/MAD en vez de media ± k·DE porque con 3-6 saltos la DE es muy inestable y el
  propio outlier la infla (Iglewicz & Hoaglin 1993).

Los rechazos devuelven un motivo en español. `detect_outliers(values)` ofrece el mismo criterio
(z_mod > 3,5, n ≥ 4) para revisar una serie ya guardada.

## 6. Estadísticas y resumen de sesión

`session_stats(jumps, test_id)` → por métrica: `mean`, `sd` (muestral, n−1; `None` si n < 2),
`cv` (% = DE/media·100), `n`, `min`, `max`, `best` (máximo o mínimo según `higher_is_better`;
`None` si la métrica no tiene dirección). Ignora saltos `excluded`.

`session_summary(jumps, test_id)`:

- Todos: `primary_metric`, `best_jump_index` (índice en la lista recibida), `best_value`,
  `n_total`, `n_valid`, `n_excluded`, `best_height_cm`.
- Simples: `mean_height_cm`, `mean_best2_height_cm` (promedio de los 2 mejores; para seguimiento
  el promedio es más sensible que el máximo, Claudino et al. 2017), `consistency`.
- Continuos (solo rebotes con métricas reactivas): `n_rebounds`, `mean_height_cm`,
  `mean_contact_ms`, `mean_rsi`, `best_rsi`, `series_time_s`, `bosco_mean_power_wkg_mass`,
  `mean_bosco_power_wkg`, y con ≥ 6 rebotes:
  - `fatigue_index_pct` = (media del primer tercio − media del último tercio) / primer tercio × 100
    sobre la altura; `rsi_fatigue_pct` igual sobre RSI. **Definición propia** (no hay un índice de
    fatiga estándar para saltos continuos; esta forma por tercios es robusta a un salto aislado).
  - `height_slope_pct_per_jump`: pendiente de la recta altura-vs-número de salto, en % de la media
    por salto (negativa = pérdida).

### Índice de consistencia (0-100) — definición propia

`consistency_index(values, detrend)`: **100·max(0, 1 − CV/20)**, con n ≥ 4.

- Saltos simples: CV de la métrica principal.
- Continuos: CV calculado con la DE de los **residuos de una recta** (n−2 g.l.), de modo que una
  caída progresiva por fatiga no se confunda con inestabilidad. Se aplica sobre RSI (o altura si
  no hay RSI).
- Bandas: ≥ 90 excelente (CV ≤ 2 %), 75-90 bueno (CV 2-5 %), 50-75 normal (CV 5-10 %),
  < 50 bajo (CV > 10 %). El tramo 2-5 % corresponde a la variabilidad intra-sesión habitual del
  SJ/CMJ en adultos entrenados (Markovic et al. 2004; Hopkins 2000 para el uso del CV como error
  típico).
- Es simplemente una transformación lineal del CV para facilitar la lectura; no pretende medir un
  constructo "neuromuscular" distinto del CV.

## 7. Índices comparativos (`comparative_indices`)

Usa la altura del mejor salto de cada test. Si faltan los tests necesarios, el índice se omite.
Todos los rangos son **orientativos**.

| id | fórmula | origen del índice | bandas (rating) |
|---|---|---|---|
| `iub` Utilización de brazos | (ABK − CMJ)/CMJ × 100 | la literatura describe mejoras medias con brazos del orden de 10 % (Harman et al. 1990; Lees et al. 2004) | propias: < 5 bajo, 5-10 normal, ≥ 10 bueno; aviso si > 15 % (posible CMJ bajo) |
| `ie` Elasticidad | (CMJ − SJ)/SJ × 100 (+ EUR = CMJ/SJ) | Bosco & Komi 1979; EUR: McGuigan et al. 2006 | propias: < 0 error técnico, < 5 bajo, 5-10 normal, > 10 bueno; aviso si > 20 % |
| `dj_cmj` Reactividad | (DJ − CMJ)/CMJ × 100 | definición propia (la comparación DJ vs CMJ como expresión de fuerza reactiva se discute en Young 1995) | propias: < −10 bajo, −10-0 normal, 0-10 bueno, > 10 excelente |
| `rj_cmj` Rebote | altura mejor rebote (RJ15 o RJ) / CMJ × 100 | definición propia | propias: < 70 bajo, 70-85 normal, 85-100 bueno, > 100 excelente |

Nota sobre el "índice de elasticidad": su nombre es histórico. Van Hooren & Zolotarjova (2017)
muestran que la ventaja del CMJ sobre el SJ se explica sobre todo por más tiempo para desarrollar
fuerza y mayor activación al inicio del impulso, y solo en parte por energía elástica. La
interpretación en la app lo describe como "utilización del contramovimiento".

## 8. Normas poblacionales (`percentile_hint`)

**No implementado a propósito.** No se dispone de tablas normativas con calidad suficiente para el
mismo instrumento (alfombra de contacto), por sexo, edad, nivel y deporte, y las diferencias
sistemáticas entre instrumentos (sección 1) impiden trasladar normas de plataforma de fuerza u
otros sistemas. Inventar percentiles daría una falsa precisión. La recomendación es usar al atleta
como su propia referencia (historial, CV, cambio mínimo detectable).

## 9. Referencias

- Asmussen E, Bonde-Petersen F (1974). Storage of elastic energy in skeletal muscles in man. *Acta Physiol Scand* 91:385-392. PMID: 4846332. doi:[10.1111/j.1748-1716.1974.tb05693.x](https://doi.org/10.1111/j.1748-1716.1974.tb05693.x)
- Bosco C, Komi PV (1979). Potentiation of the mechanical behavior of the human skeletal muscle through prestretching. *Acta Physiol Scand* 106:467-472. PMID: 495154. doi:[10.1111/j.1748-1716.1979.tb06427.x](https://doi.org/10.1111/j.1748-1716.1979.tb06427.x)
- Bosco C, Luhtanen P, Komi PV (1983). A simple method for measurement of mechanical power in jumping. *Eur J Appl Physiol* 50:273-282. PMID: 6681758. doi:[10.1007/BF00422166](https://doi.org/10.1007/BF00422166)
- Claudino JG, Cronin J, Mezêncio B, et al. (2017). The countermovement jump to monitor neuromuscular status: a meta-analysis. *J Sci Med Sport* 20:397-402. PMID: 27663764. doi:[10.1016/j.jsams.2016.08.011](https://doi.org/10.1016/j.jsams.2016.08.011)
- Dalleau G, Belli A, Viale F, Lacour JR, Bourdin M (2004). A simple method for field measurements of leg stiffness in hopping. *Int J Sports Med* 25:170-176. PMID: 15088239. doi:[10.1055/s-2003-45252](https://doi.org/10.1055/s-2003-45252)
- Flanagan EP, Ebben WP, Jensen RL (2008). Reliability of the reactive strength index and time to stabilization during depth jumps. *J Strength Cond Res* 22(5):1677-1682. PMID: 18714215. doi:[10.1519/JSC.0b013e318182034b](https://doi.org/10.1519/JSC.0b013e318182034b)
- Flanagan EP, Comyns TM (2008). The use of contact time and the reactive strength index to optimize fast stretch-shortening cycle training. *Strength Cond J* 30(5):32-38. *(No indexada en PubMed)* doi:[10.1519/SSC.0b013e318187e25b](https://doi.org/10.1519/SSC.0b013e318187e25b) (verificada en Crossref)
- Glatthorn JF, Gouge S, Nussbaumer S, Stauffacher S, Impellizzeri FM, Maffiuletti NA (2011). Validity and reliability of Optojump photoelectric cells for estimating vertical jump height. *J Strength Cond Res* 25:556-560. PMID: 20647944. doi:[10.1519/JSC.0b013e3181ccb18d](https://doi.org/10.1519/JSC.0b013e3181ccb18d)
- Harman EA, Rosenstein MT, Frykman PN, Rosenstein RM (1990). The effects of arms and countermovement on vertical jumping. *Med Sci Sports Exerc* 22:825-833. PMID: 2287261. doi:[10.1249/00005768-199012000-00015](https://doi.org/10.1249/00005768-199012000-00015)
- Harman EA, Rosenstein MT, Frykman PN, Rosenstein RM, Kraemer WJ (1991). Estimation of human power output from vertical jump. *J Appl Sport Sci Res* 5(3):116-120. *(No indexada en PubMed)* doi:[10.1519/1533-4287(1991)005<0116:EOHPOF>2.3.CO;2](https://doi.org/10.1519/1533-4287(1991)005%3C0116:EOHPOF%3E2.3.CO;2) (verificada en Crossref)
- Hopkins WG (2000). Measures of reliability in sports medicine and science. *Sports Med* 30:1-15. PMID: 10907753. doi:[10.2165/00007256-200030010-00001](https://doi.org/10.2165/00007256-200030010-00001)
- Iglewicz B, Hoaglin DC (1993). *How to Detect and Handle Outliers*. ASQC Quality Press. *(No indexada en PubMed)* (libro; verificado en el catálogo Open Library)
- Kibele A (1998). Possibilities and limitations in the biomechanical analysis of countermovement jumps: a methodological study. *J Appl Biomech* 14:105-117. *(No indexada en PubMed)* doi:[10.1123/jab.14.1.105](https://doi.org/10.1123/jab.14.1.105) (verificada en Crossref)
- Lees A, Vanrenterghem J, De Clercq D (2004). Understanding how an arm swing enhances performance in the vertical jump. *J Biomech* 37:1929-1940. PMID: 15519601. doi:[10.1016/j.jbiomech.2004.02.021](https://doi.org/10.1016/j.jbiomech.2004.02.021)
- Linthorne NP (2001). Analysis of standing vertical jumps using a force platform. *Am J Phys* 69:1198-1204. *(No indexada en PubMed)* doi:[10.1119/1.1397460](https://doi.org/10.1119/1.1397460) (verificada en Crossref)
- Markovic G, Dizdar D, Jukic I, Cardinale M (2004). Reliability and factorial validity of squat and countermovement jump tests. *J Strength Cond Res* 18:551-555. PMID: 15320660. doi:[10.1519/1533-4287(2004)18<551:RAFVOS>2.0.CO;2](https://doi.org/10.1519/1533-4287(2004)18<551:RAFVOS>2.0.CO;2)
- McGuigan MR, Doyle TLA, Newton M, et al. (2006). Eccentric utilization ratio: effect of sport and phase of training. *J Strength Cond Res* 20:992-995. PMID: 17194252. doi:[10.1519/R-19165.1](https://doi.org/10.1519/R-19165.1)
- Morin JB, Dalleau G, Kyröläinen H, Jeannin T, Belli A (2005). A simple method for measuring stiffness during running. *J Appl Biomech* 21:167-180. PMID: 16082017. doi:[10.1123/jab.21.2.167](https://doi.org/10.1123/jab.21.2.167)
- Samozino P, Morin JB, Hintzy F, Belli A (2008). A simple method for measuring force, velocity and power output during squat jump. *J Biomech* 41:2940-2945. PMID: 18789803. doi:[10.1016/j.jbiomech.2008.07.028](https://doi.org/10.1016/j.jbiomech.2008.07.028)
- Sayers SP, Harackiewicz DV, Harman EA, Frykman PN, Rosenstein MT (1999). Cross-validation of three jump power equations. *Med Sci Sports Exerc* 31:572-577. PMID: 10211854. doi:[10.1097/00005768-199904000-00013](https://doi.org/10.1097/00005768-199904000-00013)
- Van Hooren B, Zolotarjova J (2017). The difference between countermovement and squat jump performances: a review of underlying mechanisms with practical applications. *J Strength Cond Res* 31:2011-2020. PMID: 28640774. doi:[10.1519/JSC.0000000000001913](https://doi.org/10.1519/JSC.0000000000001913)
- Whitmer TD, Fry AC, Forsythe CM, et al. (2015). Accuracy of a vertical jump contact mat for determining jump height and flight time. *J Strength Cond Res* 29:877-881. PMID: 24852256. doi:[10.1519/JSC.0000000000000542](https://doi.org/10.1519/JSC.0000000000000542)
- Young W (1995). Laboratory strength assessment of athletes. *New Stud Athlet* 10:89-96. *(No indexada en PubMed)* (sin DOI; no se pudo verificar en bases abiertas. El uso del RSI queda respaldado además por Flanagan, Ebben & Jensen 2008, indexada.)

> **Verificación (2026-12-08):** las referencias con PMID se contrastaron una a una contra PubMed
> (autores, año, revista, volumen y páginas). Las marcadas «No indexada en PubMed» se verifican
> aparte por su DOI o ISBN.

### Estadística grupal (reporte grupal)

- Valor por atleta: mejor marca del período en el test y la métrica elegidos.
- Descriptivos: media, DE (muestral), CV = DE/media×100, mediana, Q1–Q3 (n ≥ 4), mínimo y máximo.
- Puntaje z = (marca − media) / DE (con el signo invertido en métricas donde menos es mejor).
- Menor diferencia importante = 0,2 × DE entre atletas. Hopkins WG, Marshall SW, Batterham AM, Hanin J. Progressive statistics for studies in sports medicine and exercise science. *Med Sci Sports Exerc* 2009;41(1):3-13. PMID 19092709, doi:10.1249/MSS.0b013e31818cb278 (verificado en PubMed).
- El CV del grupo describe la heterogeneidad entre atletas, no la fiabilidad de la medición.

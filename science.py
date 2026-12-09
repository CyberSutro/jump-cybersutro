# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""JUMP-CYBERSUTRO - science.py

Tests, ecuaciones, métricas e índices para saltos medidos con alfombra de
contacto (solo tiempo de vuelo TV y tiempo de contacto TC).

Funciones puras, solo librería estándar. Ver docs/sport_science.md para las
fórmulas, supuestos, limitaciones y referencias.

Convenciones
------------
- Tiempos de entrada en milisegundos; internamente se trabaja en SI (s, m, kg).
- g = 9.81 m/s^2.
- Masa del sistema (m_tot) = masa corporal + masa extra. Las magnitudes
  absolutas (N, W, N*s) usan m_tot; las relativas (W/kg, N/kg) se dividen por
  la masa CORPORAL (capacidad del atleta).
- RSI = altura (m) / TC (s)  [m/s]  (Flanagan & Comyns 2008).
  El cociente TV/TC se entrega aparte como `tv_tc`.
"""

from __future__ import annotations

import math
import statistics

G = 9.81

# Limites de plausibilidad fisiológica / técnica
MIN_FLIGHT_MS = 150.0                 # vuelos menores: rebote mecánico, paso o saltito
MAX_HEIGHT_CM = 110.0                 # por encima del record humano en salto vertical sin carrera
MAX_FLIGHT_MS = math.sqrt(8 * MAX_HEIGHT_CM / 100 / G) * 1000   # ~947 ms
MIN_CONTACT_MS = 80.0                 # contacto de rebote imposible por debajo
MAX_REACTIVE_CONTACT_MS = 1000.0      # más largo: no es un rebote (pausa / salto nuevo)
OUTLIER_MIN_PREVIOUS = 3              # saltos válidos previos necesarios para juzgar outliers
OUTLIER_MODZ = 3.5                    # z modificado (Iglewicz & Hoaglin 1993)
OUTLIER_MIN_REL_DEV = 0.25            # y desviación relativa mínima del TV respecto a la mediana
CONSISTENCY_MIN_N = 4
CONSISTENCY_CV_ZERO = 20.0            # CV (%) al que el índice de consistencia vale 0
FATIGUE_MIN_N = 6


# ---------------------------------------------------------------------------
# Métricas
# ---------------------------------------------------------------------------

METRICS: dict[str, dict] = {
    "flight_ms": {
        "label": "Tiempo de vuelo", "unit": "ms", "decimals": 0, "higher_is_better": True,
        "description": "TV medido por la alfombra (despegue a aterrizaje). Medición directa.",
    },
    "contact_ms": {
        "label": "Tiempo de contacto", "unit": "ms", "decimals": 0, "higher_is_better": False,
        "description": "TC medido por la alfombra entre un aterrizaje y el despegue siguiente "
                       "(solo saltos con rebote: DJ, reactivos). Medición directa.",
    },
    "height_cm": {
        "label": "Altura", "unit": "cm", "decimals": 2, "higher_is_better": True,
        "description": "Elevación del centro de masa por tiempo de vuelo: h = g*TV^2/8 "
                       "(Asmussen & Bonde-Petersen 1974; Bosco et al. 1983). Supone misma postura "
                       "al despegar y al aterrizar; caer con rodillas flexionadas la sobreestima.",
    },
    "v0_ms": {
        "label": "Velocidad de despegue", "unit": "m/s", "decimals": 2, "higher_is_better": True,
        "description": "V0 = g*TV/2 = raíz(2*g*h). Derivada del TV (mismos supuestos que la altura).",
    },
    "impulse_ns": {
        "label": "Impulso neto", "unit": "N·s", "decimals": 1, "higher_is_better": True,
        "description": "Impulso neto de despegue = m_tot*V0 (cambio de cantidad de movimiento "
                       "desde el reposo). No incluye el impulso para sostener el peso.",
    },
    "power_w": {
        "label": "Potencia pico (est.)", "unit": "W", "decimals": 0, "higher_is_better": True,
        "description": "ESTIMACIÓN por regresión de Sayers et al. (1999): "
                       "P = 60.7*h(cm) + 45.3*m_tot(kg) - 2055 (error estándar de estimación 355 W con SJ; Sayers et al. 1999). "
                       "Validada en SJ/CMJ sin carga; en ABK y con carga es extrapolación.",
    },
    "power_wkg": {
        "label": "Potencia pico relativa (est.)", "unit": "W/kg", "decimals": 1, "higher_is_better": True,
        "description": "ESTIMACIÓN: potencia de Sayers / masa corporal.",
    },
    "rsi": {
        "label": "RSI", "unit": "m/s", "decimals": 2, "higher_is_better": True,
        "description": "Índice de fuerza reactiva = altura (m) / TC (s) (Young 1995; "
                       "Flanagan & Comyns 2008). Solo saltos con rebote.",
    },
    "tv_tc": {
        "label": "Cociente TV/TC", "unit": "", "decimals": 2, "higher_is_better": True,
        "description": "TV/TC (flight-time:contact-time ratio; Flanagan & Comyns 2008). "
                       "Solo saltos con rebote.",
    },
    "bosco_power_w": {
        "label": "Potencia mecánica Bosco (est.)", "unit": "W", "decimals": 0, "higher_is_better": True,
        "description": "ESTIMACIÓN de potencia media en saltos continuos (Bosco et al. 1983): "
                       "P = g^2*TV*(TV+TC)/(4*TC) * m_tot. Supone rebotes estables, sin pausas.",
    },
    "bosco_power_wkg": {
        "label": "Potencia Bosco relativa (est.)", "unit": "W/kg", "decimals": 1, "higher_is_better": True,
        "description": "ESTIMACIÓN: g^2*TV*(TV+TC)/(4*TC) * m_tot / masa corporal (Bosco et al. 1983).",
    },
    "peak_force_n": {
        "label": "Fuerza máxima (est.)", "unit": "N", "decimals": 0, "higher_is_better": True,
        "description": "ESTIMACIÓN por modelo sinusoidal de la fuerza de reacción durante el "
                       "contacto (Dalleau et al. 2004; Morin et al. 2005): "
                       "Fmax = pi/(2*TC) * m_tot*(v_in + v_out + g*TC). En rebotes estables "
                       "v_in = v_out => Fmax = m_tot*g*pi/2*(TV/TC + 1). En DJ v_in = raíz(2*g*h_caida).",
    },
    "rel_force_nkg": {
        "label": "Fuerza máxima relativa (est.)", "unit": "N/kg", "decimals": 1, "higher_is_better": True,
        "description": "ESTIMACIÓN: Fmax (modelo sinusoidal) / masa corporal.",
    },
    "k_vert_knm": {
        "label": "Rigidez vertical (est.)", "unit": "kN/m", "decimals": 1, "higher_is_better": None,
        "description": "ESTIMACIÓN por modelo masa-resorte (Morin et al. 2005; Dalleau et al. 2004): "
                       "k = Fmax/dy, dy = Fmax*TC^2/(m_tot*pi^2) - g*TC^2/8. Solo valida en rebotes "
                       "estables (RJ, saltos de 15 s); no se calcula en DJ. Mas no siempre es mejor.",
    },
    "impact_velocity_ms": {
        "label": "Velocidad de impacto (est.)", "unit": "m/s", "decimals": 2, "higher_is_better": None,
        "description": "ESTIMACIÓN en DJ: raíz(2*g*h_caida), suponiendo caída libre desde la altura "
                       "nominal del cajón (sin impulsarse ni bajarse agachado).",
    },
    # --- Opcionales: solo si se entrega push_off_cm (Samozino et al. 2008) ---
    "mean_force_n": {
        "label": "Fuerza media de impulso (est.)", "unit": "N", "decimals": 0, "higher_is_better": True,
        "description": "ESTIMACIÓN (Samozino et al. 2008): F = m_tot*g*(h/hpo + 1). Requiere la "
                       "distancia de impulso hpo medida en el atleta. Solo SJ/CMJ/ABK.",
    },
    "mean_velocity_ms": {
        "label": "Velocidad media de impulso (est.)", "unit": "m/s", "decimals": 2, "higher_is_better": True,
        "description": "ESTIMACIÓN (Samozino et al. 2008): v = raíz(g*h/2).",
    },
    "mean_power_w": {
        "label": "Potencia media de impulso (est.)", "unit": "W", "decimals": 0, "higher_is_better": True,
        "description": "ESTIMACIÓN (Samozino et al. 2008): P = F*v. Requiere hpo.",
    },
}

_FLIGHT_METRICS = ["height_cm", "flight_ms", "v0_ms", "impulse_ns", "power_w", "power_wkg"]
_REACTIVE_METRICS = ["rsi", "tv_tc", "contact_ms", "height_cm", "flight_ms", "v0_ms",
                     "bosco_power_w", "bosco_power_wkg", "peak_force_n", "rel_force_nkg",
                     "k_vert_knm"]
_SAMOZINO = ["mean_force_n", "mean_velocity_ms", "mean_power_w"]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

TESTS: dict[str, dict] = {
    "sj": {
        "name": "Squat Jump (SJ)",
        "short": "SJ",
        "description": "Salto vertical desde semisentadilla estática, sin contramovimiento y sin "
                       "brazos. Evalúa la fuerza explosiva concéntrica.",
        "protocol": [
            "Atleta sobre la alfombra, pies a la anchura de caderas, manos en la cintura durante todo el salto.",
            "Bajar a semisentadilla (rodillas a ~90°) y mantener la posición inmóvil 2-3 s.",
            "A la señal, saltar lo más alto posible SIN bajar antes (ningún contramovimiento).",
            "En el aire mantener piernas extendidas y tobillos en flexión plantar.",
            "Aterrizar con las piernas extendidas y amortiguar recién después del contacto.",
            "Realizar 3-5 intentos con 30-60 s de pausa; anular intentos con contramovimiento visible.",
        ],
        "mode": "single",
        "needs_drop_height": False,
        "uses_contact": False,
        "primary_metric": "height_cm",
        "metrics": list(_FLIGHT_METRICS),
        "optional_metrics": list(_SAMOZINO),
    },
    "cmj": {
        "name": "Countermovement Jump (CMJ)",
        "short": "CMJ",
        "description": "Salto vertical con contramovimiento rápido y manos en la cintura. Evalúa la "
                       "fuerza explosiva con ciclo estiramiento-acortamiento lento.",
        "protocol": [
            "Atleta de pie y quieto sobre la alfombra, manos en la cintura durante todo el salto.",
            "A la señal, flexionar rápido rodillas y caderas (hasta ~90°) e inmediatamente saltar lo más alto posible.",
            "En el aire mantener piernas extendidas; no encoger las rodillas.",
            "Aterrizar con las piernas extendidas y amortiguar recién después del contacto.",
            "Realizar 3-5 intentos con 30-60 s de pausa.",
        ],
        "mode": "single",
        "needs_drop_height": False,
        "uses_contact": False,
        "primary_metric": "height_cm",
        "metrics": list(_FLIGHT_METRICS),
        "optional_metrics": list(_SAMOZINO),
    },
    "abk": {
        "name": "Abalakov (CMJ con brazos)",
        "short": "ABK",
        "description": "CMJ con balanceo libre de brazos. Evalúa la coordinación brazos-piernas; "
                       "se compara con el CMJ (índice de utilización de brazos).",
        "protocol": [
            "Atleta de pie y quieto sobre la alfombra, brazos libres.",
            "A la señal, contramovimiento rápido llevando los brazos atrás y saltar lo más alto posible "
            "impulsando los brazos hacia arriba.",
            "En el aire mantener piernas extendidas; no encoger las rodillas.",
            "Aterrizar con las piernas extendidas y amortiguar recién después del contacto.",
            "Realizar 3-5 intentos con 30-60 s de pausa.",
        ],
        "mode": "single",
        "needs_drop_height": False,
        "uses_contact": False,
        "primary_metric": "height_cm",
        "metrics": list(_FLIGHT_METRICS),
        "optional_metrics": list(_SAMOZINO),
    },
    "dj": {
        "name": "Drop Jump (DJ)",
        "short": "DJ",
        "description": "Caída desde un cajón y rebote inmediato buscando máxima altura con mínimo "
                       "contacto. Evalúa la fuerza reactiva (ciclo estiramiento-acortamiento rápido).",
        "protocol": [
            "Registrar la altura del cajón (habitual 20-60 cm; empezar con 30 cm).",
            "Atleta de pie en el borde del cajón, manos en la cintura.",
            "Dar un paso al frente y DEJARSE CAER (no saltar hacia arriba ni bajar agachado), cayendo con ambos pies a la vez.",
            "Al tocar la alfombra, rebotar de inmediato lo más alto posible con el MENOR contacto posible.",
            "En el aire piernas extendidas; aterrizar con piernas extendidas.",
            "Realizar 3-5 intentos con 60 s de pausa. Si el contacto supera ~250 ms el rebote es lento: "
            "considerar bajar la altura de caída.",
        ],
        "mode": "single",
        "needs_drop_height": True,
        "uses_contact": True,
        "primary_metric": "rsi",
        "metrics": ["rsi", "height_cm", "contact_ms", "flight_ms", "tv_tc", "v0_ms",
                    "bosco_power_w", "bosco_power_wkg", "peak_force_n", "rel_force_nkg",
                    "impact_velocity_ms"],
    },
    "rj": {
        "name": "Saltos reactivos continuos (RJ)",
        "short": "RJ",
        "description": "Serie de 10 rebotes continuos buscando máxima altura con mínimo contacto. "
                       "Evalúa fuerza reactiva, rigidez y su mantenimiento.",
        "protocol": [
            "Atleta de pie sobre la alfombra, manos en la cintura durante toda la serie.",
            "Iniciar con un salto con contramovimiento (ese primer salto no cuenta como reactivo).",
            "Encadenar ~10 rebotes: contacto mínimo, rodillas casi extendidas, trabajo de tobillos, máxima altura.",
            "Caer siempre en el mismo punto de la alfombra y con ambos pies a la vez.",
            "Detener la captura al terminar. Si el atleta se detiene o pierde el ritmo, repetir la serie.",
        ],
        "mode": "continuous",
        "needs_drop_height": False,
        "uses_contact": True,
        "primary_metric": "rsi",
        "metrics": list(_REACTIVE_METRICS),
    },
    "rj15": {
        "name": "Saltos continuos 15 s (Bosco)",
        "short": "RJ15",
        "description": "Test de Bosco: saltos continuos máximos durante 15 s. Estima potencia "
                       "mecánica media y su caída (resistencia a la potencia).",
        "protocol": [
            "Atleta de pie sobre la alfombra, manos en la cintura durante todo el test.",
            "A la señal, saltar de forma continua y máxima durante 15 s (cronometrados por el evaluador).",
            "Cada salto con contramovimiento hasta ~90° de rodillas, piernas extendidas en el aire.",
            "No hacer pausas ni saltitos intermedios; caer siempre en la alfombra.",
            "Detener la captura a los 15 s. El primer salto (desde parado) no se usa para la potencia.",
        ],
        "mode": "continuous",
        "needs_drop_height": False,
        "uses_contact": True,
        "primary_metric": "bosco_power_wkg",
        "duration_s": 15,
        "metrics": ["bosco_power_wkg", "bosco_power_w", "height_cm", "contact_ms", "flight_ms",
                    "rsi", "tv_tc", "v0_ms", "peak_force_n", "rel_force_nkg", "k_vert_knm"],
    },
    "free": {
        "name": "Modo libre",
        "short": "Libre",
        "description": "Registro de cualquier salto. Calcula todas las métricas posibles: las de "
                       "vuelo siempre, y las reactivas cuando hay contacto de rebote (< 1 s).",
        "protocol": [
            "Definir con el atleta el tipo de salto y anotarlo en las notas de la sesión.",
            "Mantener la misma técnica en todos los intentos.",
            "Aterrizar siempre con las piernas extendidas para no inflar el tiempo de vuelo.",
        ],
        "mode": "continuous",
        "needs_drop_height": False,
        "uses_contact": True,
        "primary_metric": "height_cm",
        "metrics": ["height_cm", "flight_ms", "contact_ms", "v0_ms", "impulse_ns", "power_w",
                    "power_wkg", "rsi", "tv_tc", "bosco_power_wkg", "peak_force_n",
                    "rel_force_nkg", "k_vert_knm"],
    },
}

_SAYERS_TESTS = {"sj", "cmj", "abk", "free"}
_REBOUND_TESTS = {"dj", "rj", "rj15"}


# ---------------------------------------------------------------------------
# Cálculo por salto
# ---------------------------------------------------------------------------

def height_from_flight(flight_s: float) -> float:
    """Altura (m) por tiempo de vuelo: h = g*t^2/8."""
    return G * flight_s * flight_s / 8.0


def sayers_peak_power(height_cm: float, mass_kg: float) -> float:
    """Potencia pico (W), Sayers et al. 1999."""
    return 60.7 * height_cm + 45.3 * mass_kg - 2055.0


def bosco_power_wkg(flight_s: float, contact_s: float) -> float:
    """Potencia mecánica media por kg de masa movida (W/kg), Bosco et al. 1983.

    P = g^2 * Tf * Ttot / (4 * n * Tc); con sumas de TV y TC sirve para una serie.
    """
    return G * G * flight_s * (flight_s + contact_s) / (4.0 * contact_s)


def sine_wave_peak_force(mass_kg: float, flight_s: float, contact_s: float,
                         v_in: float | None = None) -> float:
    """Fuerza máxima (N) del modelo sinusoidal (Morin et al. 2005 / Dalleau et al. 2004).

    Impulso total en el contacto = m*(v_in + v_out) + m*g*tc = área de media sinusoide
    = 2*Fmax*tc/pi. Si v_in es None se asume rebote estable (v_in = v_out = g*tf/2),
    que da la forma clásica Fmax = m*g*pi/2*(tf/tc + 1).
    """
    v_out = G * flight_s / 2.0
    if v_in is None:
        v_in = v_out
    return math.pi / (2.0 * contact_s) * mass_kg * (v_in + v_out + G * contact_s)


def vertical_stiffness(mass_kg: float, flight_s: float, contact_s: float) -> float:
    """Rigidez vertical (N/m), Morin et al. 2005: k = Fmax / dy."""
    fmax = sine_wave_peak_force(mass_kg, flight_s, contact_s)
    dy = fmax * contact_s ** 2 / (mass_kg * math.pi ** 2) - G * contact_s ** 2 / 8.0
    return fmax / dy


def _r(value, key):
    if value is None:
        return None
    return round(value, METRICS[key]["decimals"])


def _is_reactive_contact(contact_ms) -> bool:
    return (contact_ms is not None and MIN_CONTACT_MS <= contact_ms <= MAX_REACTIVE_CONTACT_MS)


def compute_jump(test_id, flight_ms, contact_ms, body_mass_kg, extra_mass_kg=0.0,
                 drop_height_cm=None, *, push_off_cm=None) -> dict:
    """Métricas de un salto. Devuelve {key: valor|None} para las métricas del test.

    contact_ms solo se usa si el test usa contacto y es un contacto de rebote
    plausible (80-1000 ms); de lo contrario (p.ej. el primer salto de una serie,
    que parte desde parado) las métricas reactivas quedan en None. Si el
    contacto no empezó con un aterrizaje, el llamador debería pasar None.
    push_off_cm (opcional): distancia de impulso hpo para el método de Samozino.
    """
    if test_id not in TESTS:
        raise ValueError(f"Test desconocido: {test_id}")
    test = TESTS[test_id]
    if body_mass_kg is None or body_mass_kg <= 0:
        raise ValueError("La masa corporal debe ser mayor que 0")
    extra = extra_mass_kg or 0.0
    m_tot = body_mass_kg + extra
    keys = list(test["metrics"]) + list(test.get("optional_metrics", []))
    out: dict = {k: None for k in keys}

    if flight_ms is None or flight_ms <= 0:
        return out
    tf = flight_ms / 1000.0
    h_m = height_from_flight(tf)
    h_cm = h_m * 100.0
    v0 = G * tf / 2.0

    vals: dict = {
        "flight_ms": flight_ms,
        "height_cm": h_cm,
        "v0_ms": v0,
        "impulse_ns": m_tot * v0,
    }

    if test_id in _SAYERS_TESTS:
        p = sayers_peak_power(h_cm, m_tot)
        if p > 0:
            vals["power_w"] = p
            vals["power_wkg"] = p / body_mass_kg

    if push_off_cm and push_off_cm > 0 and test_id in {"sj", "cmj", "abk"}:
        hpo = push_off_cm / 100.0
        f = m_tot * G * (h_m / hpo + 1.0)
        v = math.sqrt(G * h_m / 2.0)
        vals["mean_force_n"] = f
        vals["mean_velocity_ms"] = v
        vals["mean_power_w"] = f * v

    if test["uses_contact"] and _is_reactive_contact(contact_ms):
        tc = contact_ms / 1000.0
        vals["contact_ms"] = contact_ms
        vals["rsi"] = h_m / tc
        vals["tv_tc"] = tf / tc
        pb = bosco_power_wkg(tf, tc)
        vals["bosco_power_wkg"] = pb * m_tot / body_mass_kg
        vals["bosco_power_w"] = pb * m_tot
        v_in = None
        if test_id == "dj" and drop_height_cm:
            v_in = math.sqrt(2.0 * G * drop_height_cm / 100.0)
        fmax = sine_wave_peak_force(m_tot, tf, tc, v_in)
        vals["peak_force_n"] = fmax
        vals["rel_force_nkg"] = fmax / body_mass_kg
        if test_id != "dj":
            vals["k_vert_knm"] = vertical_stiffness(m_tot, tf, tc) / 1000.0
    if test_id == "dj" and drop_height_cm:
        vals["impact_velocity_ms"] = math.sqrt(2.0 * G * drop_height_cm / 100.0)

    for k in keys:
        if k in vals:
            out[k] = _r(vals[k], k)
    return out


# ---------------------------------------------------------------------------
# Validacion
# ---------------------------------------------------------------------------

def _valid(jumps):
    return [j for j in (jumps or []) if not j.get("excluded")]


def _median_mad(values):
    med = statistics.median(values)
    mad = statistics.median([abs(v - med) for v in values])
    return med, mad


def validate_jump(test_id, flight_ms, contact_ms, previous_jumps) -> tuple[bool, str | None]:
    """Plausibilidad fisiológica + outliers. Devuelve (ok, motivo_en_espanol|None).

    1. TV < 150 ms -> no es un salto (rebote mecánico, paso, saltito).
    2. TV > ~947 ms (altura > 110 cm) -> imposible (bajo de la alfombra, pisada fuera).
    3. Tests de rebote: TC < 80 ms imposible; en DJ el contacto es obligatorio y <= 1000 ms.
    4. Outlier (solo con >= 3 saltos válidos previos): TV con z modificado
       |0.6745*(x - mediana)/MAD| > 3.5 (Iglewicz & Hoaglin 1993) Y desviación > 25 %
       de la mediana. En tests continuos solo se rechazan outliers por arriba
       (la caída por fatiga es esperable).
    """
    if test_id not in TESTS:
        return False, "Test desconocido"
    if flight_ms is None or flight_ms < MIN_FLIGHT_MS:
        return False, (f"Tiempo de vuelo demasiado corto ({flight_ms or 0:.0f} ms < "
                       f"{MIN_FLIGHT_MS:.0f} ms): rebote de la alfombra, paso o saltito, no un salto.")
    if flight_ms > MAX_FLIGHT_MS:
        h = height_from_flight(flight_ms / 1000.0) * 100
        return False, (f"Tiempo de vuelo imposible ({flight_ms:.0f} ms = {h:.0f} cm > "
                       f"{MAX_HEIGHT_CM:.0f} cm): el atleta probablemente salio de la alfombra.")

    test = TESTS[test_id]
    prev = _valid(previous_jumps)
    if test_id == "dj":
        if contact_ms is None:
            return False, "Drop jump sin tiempo de contacto: la caída desde el cajón no se registro."
        if contact_ms > MAX_REACTIVE_CONTACT_MS:
            return False, (f"Contacto de {contact_ms:.0f} ms: el atleta se detuvo tras la caída; "
                           "no es un drop jump.")
    if test["uses_contact"] and contact_ms is not None and contact_ms < MIN_CONTACT_MS:
        # En tests continuos el primer salto parte desde parado: su "contacto" no es rebote,
        # pero un contacto < 80 ms nunca es fisiológico.
        return False, (f"Tiempo de contacto imposible ({contact_ms:.0f} ms < {MIN_CONTACT_MS:.0f} ms): "
                       "probable rebote eléctrico de la alfombra.")

    flights = [j["flight_ms"] for j in prev if j.get("flight_ms")]
    if len(flights) >= OUTLIER_MIN_PREVIOUS:
        med, mad = _median_mad(flights)
        dev = flight_ms - med
        rel = abs(dev) / med if med else 0.0
        modz = math.inf if mad == 0 else 0.6745 * abs(dev) / mad
        upward_only = test["mode"] == "continuous"
        if rel > OUTLIER_MIN_REL_DEV and modz > OUTLIER_MODZ and (dev > 0 or not upward_only):
            sentido = "mayor" if dev > 0 else "menor"
            return False, (f"Salto atípico: tiempo de vuelo {flight_ms:.0f} ms es {rel*100:.0f} % "
                           f"{sentido} que la mediana de la serie ({med:.0f} ms). "
                           + ("Revisar técnica de aterrizaje (piernas flexionadas) o pisada fuera."
                              if dev > 0 else "Intento fallido o técnica distinta."))
    return True, None


def detect_outliers(values, k: float = OUTLIER_MODZ) -> list[int]:
    """Índices de valores atípicos por z modificado (mediana/MAD). Requiere n >= 4."""
    vals = [v for v in values if v is not None]
    if len(vals) < OUTLIER_MIN_PREVIOUS + 1:
        return []
    med, mad = _median_mad(vals)
    if mad == 0:
        return []
    return [i for i, v in enumerate(values) if v is not None and 0.6745 * abs(v - med) / mad > k]


# ---------------------------------------------------------------------------
# Estadística de sesión
# ---------------------------------------------------------------------------

def _stats(values, higher_is_better, decimals):
    n = len(values)
    if n == 0:
        return None
    mean = statistics.fmean(values)
    sd = statistics.stdev(values) if n >= 2 else None
    cv = (sd / mean * 100.0) if (sd is not None and mean) else None
    if higher_is_better is True:
        best = max(values)
    elif higher_is_better is False:
        best = min(values)
    else:
        best = None
    d = decimals + 1
    return {
        "mean": round(mean, d),
        "sd": round(sd, d) if sd is not None else None,
        "cv": round(cv, 1) if cv is not None else None,
        "n": n,
        "min": min(values),
        "max": max(values),
        "best": best,
    }


def _metric_values(jumps, key):
    return [j["metrics"][key] for j in jumps
            if j.get("metrics") and j["metrics"].get(key) is not None]


def session_stats(jumps, test_id) -> dict:
    """metric -> {mean, sd (muestral), cv %, n, min, max, best}, ignorando excluidos."""
    test = TESTS[test_id]
    valid = _valid(jumps)
    out = {}
    for key in test["metrics"] + test.get("optional_metrics", []):
        vals = _metric_values(valid, key)
        st = _stats(vals, METRICS[key]["higher_is_better"], METRICS[key]["decimals"])
        if st is not None:
            out[key] = st
    return out


def _linear_slope(ys):
    n = len(ys)
    xs = range(n)
    mx = (n - 1) / 2.0
    my = statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    slope = sxy / sxx
    return slope, my - slope * mx


def consistency_index(values, detrend: bool = False) -> dict | None:
    """Índice de consistencia 0-100 = 100 * max(0, 1 - CV/20).

    CV = DE muestral / media * 100. Con detrend=True (series continuas) se usa la DE de
    los residuos de una recta (n-2 g.l.), para no castigar la caída por fatiga.
    Definición propia de JUMP-CYBERSUTRO (transformación lineal del CV; no es un índice
    publicado). Requiere n >= 4. Bandas (propias; CV de 2-5 % es el rango de fiabilidad
    intra-sesión típico del CMJ, Markovic et al. 2004): >= 90 excelente (CV <= 2 %), 75-90 bueno (CV 2-5 %),
    50-75 normal (CV 5-10 %), < 50 bajo (CV > 10 %).
    """
    vals = [v for v in values if v is not None]
    n = len(vals)
    if n < CONSISTENCY_MIN_N:
        return None
    mean = statistics.fmean(vals)
    if mean <= 0:
        return None
    if detrend:
        slope, icpt = _linear_slope(vals)
        res = [y - (icpt + slope * x) for x, y in enumerate(vals)]
        sd = math.sqrt(sum(r * r for r in res) / (n - 2))
    else:
        sd = statistics.stdev(vals)
    cv = sd / mean * 100.0
    idx = 100.0 * max(0.0, 1.0 - cv / CONSISTENCY_CV_ZERO)
    if idx >= 90:
        rating = "excelente"
    elif idx >= 75:
        rating = "bueno"
    elif idx >= 50:
        rating = "normal"
    else:
        rating = "bajo"
    return {"value": round(idx, 1), "cv": round(cv, 2), "n": n, "detrended": detrend,
            "rating": rating}


def session_summary(jumps, test_id) -> dict:
    """Resumen: mejor salto y, en continuos, fatiga, RSI/altura media, potencia Bosco, etc.

    best_jump_index es el índice dentro de la lista `jumps` recibida (o None).
    """
    test = TESTS[test_id]
    pm = test["primary_metric"]
    hib = METRICS[pm]["higher_is_better"]
    valid_idx = [i for i, j in enumerate(jumps or []) if not j.get("excluded")]
    summary: dict = {
        "primary_metric": pm,
        "n_total": len(jumps or []),
        "n_valid": len(valid_idx),
        "n_excluded": len(jumps or []) - len(valid_idx),
        "best_jump_index": None,
        "best_value": None,
    }
    cands = [(i, jumps[i]["metrics"].get(pm)) for i in valid_idx
             if jumps[i].get("metrics") and jumps[i]["metrics"].get(pm) is not None]
    if cands:
        sel = max if hib is not False else min
        bi, bv = sel(cands, key=lambda t: t[1])
        summary["best_jump_index"] = bi
        summary["best_value"] = bv
        if "height_cm" in jumps[bi]["metrics"]:
            summary["best_height_cm"] = jumps[bi]["metrics"]["height_cm"]

    valid = [jumps[i] for i in valid_idx]
    if test["mode"] == "single":
        heights = _metric_values(valid, "height_cm")
        ci = consistency_index(_metric_values(valid, pm))
        summary["consistency"] = ci
        if heights:
            summary["mean_height_cm"] = round(statistics.fmean(heights), 2)
            # Promedio de los 2 mejores: más estable que el máximo para seguimiento (Claudino 2017)
            top2 = sorted(heights, reverse=True)[:2]
            summary["mean_best2_height_cm"] = round(statistics.fmean(top2), 2)
        return summary

    # --- Continuos: solo rebotes (con métricas reactivas). Libre sin rebotes usa todos. ---
    reb = [j for j in valid if j.get("metrics") and j["metrics"].get("rsi") is not None]
    series = reb if (reb or test_id != "free") else valid
    summary["n_rebounds"] = len(reb)
    heights = _metric_values(series, "height_cm")
    contacts = _metric_values(series, "contact_ms")
    rsis = _metric_values(series, "rsi")
    if heights:
        summary["mean_height_cm"] = round(statistics.fmean(heights), 2)
    if contacts:
        summary["mean_contact_ms"] = round(statistics.fmean(contacts), 0)
    if rsis:
        summary["mean_rsi"] = round(statistics.fmean(rsis), 2)
        summary["best_rsi"] = max(rsis)

    # Potencia de Bosco de la serie con sumas de TV y TC (Bosco et al. 1983)
    pairs = [(j["flight_ms"] / 1000.0, j["contact_ms"] / 1000.0) for j in reb
             if j.get("flight_ms") and j.get("contact_ms")]
    if pairs:
        tf = sum(p[0] for p in pairs)
        tc = sum(p[1] for p in pairs)
        summary["series_time_s"] = round(tf + tc, 2)
        summary["bosco_mean_power_wkg_mass"] = round(G * G * tf * (tf + tc) / (4 * len(pairs) * tc), 2)
        # Relativa a masa corporal si las métricas por salto la trajeron (con carga extra difiere)
        bp = _metric_values(reb, "bosco_power_wkg")
        if bp:
            summary["mean_bosco_power_wkg"] = round(statistics.fmean(bp), 2)

    # Fatiga: tercio inicial vs tercio final (altura y RSI)
    if len(heights) >= FATIGUE_MIN_N:
        third = len(heights) // 3
        first, last = statistics.fmean(heights[:third]), statistics.fmean(heights[-third:])
        summary["fatigue_index_pct"] = round((first - last) / first * 100.0, 1)
        slope, _ = _linear_slope(heights)
        summary["height_slope_pct_per_jump"] = round(slope / statistics.fmean(heights) * 100, 2)
        if len(rsis) == len(heights):
            f_r, l_r = statistics.fmean(rsis[:third]), statistics.fmean(rsis[-third:])
            summary["rsi_fatigue_pct"] = round((f_r - l_r) / f_r * 100.0, 1)
    summary["consistency"] = consistency_index(rsis if rsis else heights, detrend=True)
    return summary


# ---------------------------------------------------------------------------
# Índices comparativos entre tests
# ---------------------------------------------------------------------------

def _height_of(entry):
    if entry is None:
        return None
    m = entry.get("metrics", entry) if isinstance(entry, dict) else None
    if not m:
        return None
    return m.get("height_cm")


def _rate(value, bands):
    """bands: lista de (limite_superior, rating) ascendente; el último con limite None."""
    for upper, rating in bands:
        if upper is None or value < upper:
            return rating
    return bands[-1][1]


def comparative_indices(best_by_test: dict) -> list[dict]:
    """Índices entre tests a partir del mejor salto de cada test.

    best_by_test: {test_id: jump dict (con 'metrics') o dict de métricas}.
    Los índices cuyos tests faltan se omiten. Los rangos son orientativos.
    """
    h = {t: _height_of(v) for t, v in (best_by_test or {}).items()}
    out = []

    def add(id_, name, fórmula, value, unit, rating, interp, ref):
        out.append({"id": id_, "name": name, "fórmula": fórmula, "value": round(value, 1),
                    "unit": unit, "rating": rating, "interpretation": interp, "reference": ref})

    sj, cmj, abk, dj = h.get("sj"), h.get("cmj"), h.get("abk"), h.get("dj")

    if cmj and abk:
        v = (abk - cmj) / cmj * 100
        r = _rate(v, [(5, "bajo"), (10, "normal"), (None, "bueno")])
        txt = {
            "bajo": "Los brazos aportan poco (< 5 %): mejorar la coordinación del balanceo de brazos.",
            "normal": "Aporte de brazos moderado (5-10 %), algo menor al promedio de la literatura.",
            "bueno": "Aporte de brazos igual o superior al promedio descrito en la literatura (>= 10 %).",
        }[r]
        if v > 15:
            txt += " Valores > 15 % pueden reflejar un CMJ relativamente bajo (técnica o fatiga)."
        add("iub", "Índice de utilización de brazos (IUB)", "(ABK - CMJ) / CMJ × 100", v, "%", r, txt,
            "Mejora media con brazos del orden de 10 % (Harman et al. 1990; Lees et al. 2004). "
            "Bandas (< 5 / 5-10 / >= 10 %): definición propia de JUMP-CYBERSUTRO, orientativas.")

    if sj and cmj:
        v = (cmj - sj) / sj * 100
        if v < 0:
            r, txt = "bajo", ("CMJ menor que SJ: probable error de técnica (SJ con contramovimiento "
                              "o CMJ mal ejecutado). Repetir ambos tests.")
        else:
            r = _rate(v, [(5, "bajo"), (10, "normal"), (None, "bueno")])
            txt = {
                "bajo": "Poca ganancia por el contramovimiento (< 5 %): baja utilización del ciclo "
                        "estiramiento-acortamiento lento.",
                "normal": "Ganancia por contramovimiento en rango habitual (5-10 %).",
                "bueno": "Buena utilización del contramovimiento (> 10 %).",
            }[r]
            if v > 20:
                txt += " Diferencias > 20 % pueden indicar un SJ (fuerza concéntrica) relativamente débil."
        txt += f" Cociente CMJ/SJ (EUR) = {cmj / sj:.2f}."
        add("ie", "Índice de elasticidad (IE)", "(CMJ - SJ) / SJ × 100", v, "%", r, txt,
            "Índice: Bosco & Komi 1979; EUR: McGuigan et al. 2006. Van Hooren & Zolotarjova 2017: la "
            "diferencia no se debe solo a energía elástica (mayor tiempo y nivel de activación). "
            "Bandas (< 5 / 5-10 / > 10 %): definición propia de JUMP-CYBERSUTRO, orientativas.")

    if cmj and dj:
        v = (dj - cmj) / cmj * 100
        r = _rate(v, [(-10, "bajo"), (0, "normal"), (10, "bueno"), (None, "excelente")])
        txt = {
            "bajo": "El DJ queda muy por debajo del CMJ: altura de caída excesiva o baja tolerancia "
                    "a la carga excéntrica rápida. Probar una caída menor.",
            "normal": "El DJ no supera al CMJ: fuerza reactiva por desarrollar o caída algo alta.",
            "bueno": "El DJ supera al CMJ: buen aprovechamiento del ciclo estiramiento-acortamiento rápido.",
            "excelente": "El DJ supera claramente al CMJ (> 10 %): perfil reactivo marcado.",
        }[r]
        add("dj_cmj", "Índice de reactividad DJ/CMJ", "(DJ - CMJ) / CMJ × 100", v, "%", r, txt,
            "Índice y bandas: definición propia de JUMP-CYBERSUTRO (la comparación DJ vs CMJ como "
            "medida de fuerza reactiva se discute en Young 1995). Depende de la altura de caída; "
            "sin normas publicadas.")

    rj = best_by_test.get("rj15") or best_by_test.get("rj") if best_by_test else None
    rjh = _height_of(rj)
    if cmj and rjh:
        v = rjh / cmj * 100
        r = _rate(v, [(70, "bajo"), (85, "normal"), (100, "bueno"), (None, "excelente")])
        txt = {
            "bajo": "Los rebotes alcanzan < 70 % del CMJ: baja capacidad reactiva o técnica de rebote deficiente.",
            "normal": "Los rebotes alcanzan 70-85 % del CMJ.",
            "bueno": "Los rebotes alcanzan 85-100 % del CMJ: buena capacidad reactiva.",
            "excelente": "Los rebotes superan al CMJ: capacidad reactiva muy alta.",
        }[r]
        add("rj_cmj", "Índice de rebote RJ/CMJ", "Altura mejor rebote / CMJ × 100", v, "%", r, txt,
            "Índice y bandas: definición propia de JUMP-CYBERSUTRO (sin normas publicadas).")
    return out


# percentile_hint: deliberadamente NO implementado. No se dispone de normas poblacionales
# para alfombra de contacto con la calidad suficiente (muestras, edad, sexo, deporte y el
# mismo instrumento). Ver docs/sport_science.md.


# ---------------------------------------------------------------------------
# Estadística grupal (comparación entre atletas)
# ---------------------------------------------------------------------------

# Menor cambio/diferencia importante = 0,2 × DE entre sujetos (efecto "pequeño" de Cohen aplicado al
# rendimiento deportivo): Hopkins WG, Marshall SW, Batterham AM, Hanin J. Med Sci Sports Exerc 2009;41(1):3-13.
SWC_FACTOR = 0.2


def group_stats(values, higher_is_better=True):
    """Descriptivos de un grupo de atletas (un valor por atleta) y posición de cada uno.

    Devuelve None si no hay valores. 'z' y 'pct_of_mean' van en el mismo orden que values (None se respeta).
    """
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    n = len(vals)
    mean = statistics.fmean(vals)
    sd = statistics.stdev(vals) if n >= 2 else None
    srt = sorted(vals)
    z = [None if v is None or not sd else (v - mean) / sd * (1 if higher_is_better is not False else -1) for v in values]
    return {
        "n": n, "mean": mean, "sd": sd, "cv": (sd / mean * 100.0) if sd is not None and mean else None,
        "median": statistics.median(vals), "min": srt[0], "max": srt[-1],
        "q1": statistics.quantiles(vals, n=4)[0] if n >= 4 else None,
        "q3": statistics.quantiles(vals, n=4)[2] if n >= 4 else None,
        "swc": SWC_FACTOR * sd if sd is not None else None,
        "z": z,
        "pct_of_mean": [None if v is None or not mean else v / mean * 100.0 for v in values],
    }

"""Zahlen und Texte wie in Gely (kappe.js: fmt, m, mm, zahlVon, String) und die
Eigenheiten von JavaScript, die die Rechnung braucht, ohne Allplan."""
from __future__ import annotations

import math
import re
from decimal import ROUND_HALF_UP, Decimal

NAN = math.nan
NB = " "        # schmales geschütztes Leerzeichen, wie Gely es vor Einheiten setzt
EPS = 1e-9


def endlich(v) -> bool:
    """isFinite für Zahlen (bool und None zählen nicht)"""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def fmt(v, nk: int = 2) -> str:
    """fmt in Gely: Intl.NumberFormat("de-DE") mit nk Stellen – Tausenderpunkt, Dezimalkomma, gerundet
    „halb weg von null“ auf dem genauen Wert der Gleitkommazahl; das Minus als echtes Minus"""
    if not endlich(v):
        return "–"
    d = Decimal(float(v)).quantize(Decimal(1).scaleb(-nk), rounding=ROUND_HALF_UP)
    neg = d.is_signed()
    s = format(abs(d), "f")
    ganz, _, rest = s.partition(".")
    gruppen = []
    while len(ganz) > 3:
        gruppen.insert(0, ganz[-3:])
        ganz = ganz[:-3]
    gruppen.insert(0, ganz)
    t = ".".join(gruppen) + ("," + rest if nk else "")
    return ("−" if neg else "") + t


def js_round(x: float) -> float:
    """Math.round: halbe nach oben"""
    return float(math.floor(x + 0.5))


def m(v, nk: int = 2) -> str:
    return fmt(v, nk) + NB + "m"


def mm(v) -> str:
    """mm() in Gely: ganze mm ohne Stelle, sonst eine"""
    ganz = endlich(v) and float(js_round(v * 10) / 10).is_integer()
    return fmt(v, 0 if ganz else 1) + NB + "mm"


def js_str(v) -> str:
    """String(v) in JavaScript"""
    if isinstance(v, bool):
        return "true" if v else "false"
    if v is None:
        return "null"
    if isinstance(v, (int, float)):
        v = float(v)
        if math.isnan(v):
            return "NaN"
        if math.isinf(v):
            return "Infinity" if v > 0 else "-Infinity"
        if v.is_integer() and abs(v) < 1e21:
            return str(int(v))
        r = repr(v)
        if "e" in r:
            mant, ex = r.split("e")
            ex = int(ex)
            if -7 < ex < 21:
                return format(Decimal(r), "f")
            return f"{mant}e{'+' if ex > 0 else '-'}{abs(ex)}"
        return r
    return str(v)


def fixiert(v: float, nk: int = 6) -> float:
    """+v.toFixed(nk)"""
    return float(Decimal(float(v)).quantize(Decimal(1).scaleb(-nk), rounding=ROUND_HALF_UP))


def zahl_von(s) -> float:
    """zahlVon in Gely: Text → Zahl (parseFloat nach Komma → Punkt), leer oder unlesbar NaN"""
    s = "" if s is None else str(s).strip()
    if s == "":
        return NAN
    t = re.match(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", s.replace(",", ".", 1))
    if not t:
        return NAN
    v = float(t.group(0))
    return v if math.isfinite(v) else NAN


def hypot(*w: float) -> float:
    """Math.hypot aus V8: auf das Größte normiert, Kahan-Summe"""
    werte = [abs(float(v)) for v in w]
    if not werte:
        return 0.0
    if any(math.isinf(v) for v in werte):
        return math.inf
    if any(math.isnan(v) for v in werte):
        return math.nan
    groesst = max(werte)
    if groesst == 0:
        return 0.0
    summe = ausgleich = 0.0
    for v in werte:
        n = v / groesst
        summand = n * n - ausgleich
        vorlaeufig = summe + summand
        ausgleich = (vorlaeufig - summe) - summand
        summe = vorlaeufig
    return math.sqrt(summe) * groesst


def teilen(a: float, b: float) -> float:
    """a / b wie in JavaScript (durch null: ±Infinity bzw. NaN)"""
    if b == 0:
        if a == 0 or math.isnan(a):
            return NAN
        return math.copysign(math.inf, a) * math.copysign(1.0, b)
    return a / b


def js_min(werte) -> float:
    werte = list(werte)
    if any(math.isnan(v) for v in werte):
        return NAN
    return min(werte) if werte else math.inf


def js_max(werte) -> float:
    werte = list(werte)
    if any(math.isnan(v) for v in werte):
        return NAN
    return max(werte) if werte else -math.inf

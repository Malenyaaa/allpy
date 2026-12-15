"""Die Standlinie des Geländers als Punktliste, ohne Allplan.

Drei Herkünfte, eine Form: eine gezeichnete Linie (zwei Punkte), eine
Polylinie (Knicke an jedem Punkt) oder eine abgetastete Kurve (Bogen,
Spline – glatt, Knicke nur, wo die Kurve selbst knickt). Hier wird geprüft,
ob sich die Punkte als Geländer eignen, die Bahn für regeln/abbilden gebaut
und die Länge geändert.
"""
from __future__ import annotations

import math

from .regeln.bahn import GRENZE_HOEHE, GRENZE_LAENGE, SCHRITT, bahn_aus_polylinie, bahn_aus_stuetzpunkten

Vek = tuple[float, float, float]

NEIGUNG_MAX = 1.0                 # steilere Abschnitte (über 100 %) werden nicht gebaut
ABTAST = SCHRITT * 1000           # mm, Abstand der Stützpunkte auf einer Kurve wie in Gely
KNICK_WINKEL = math.radians(15)   # Richtungswechsel einer Kurve darüber gilt als Knick
DOPPELT = 0.5                     # mm, näher beieinander gilt als derselbe Punkt


def bereinigt(punkte: list[Vek]) -> list[Vek]:
    """Punkte ohne direkte Doppelte (im Grundriss und in der Höhe)"""

    aus: list[Vek] = []
    for p in punkte:
        if not aus or math.dist(aus[-1], p) > DOPPELT:
            aus.append((float(p[0]), float(p[1]), float(p[2])))
    return aus


def mangel(punkte: list[Vek]) -> str:
    """Warum sich die Punkte nicht als Standlinie eignen – leer, wenn sie es tun"""

    if len(punkte) < 2:
        return "Die Linie braucht mindestens zwei verschiedene Punkte."

    summe = 0.0
    for i in range(1, len(punkte)):
        a, b = punkte[i - 1], punkte[i]
        lh = math.hypot(b[0] - a[0], b[1] - a[1])
        dz = abs(b[2] - a[2])
        if lh < DOPPELT:
            return f"Abschnitt {i} steht lotrecht – ein Geländer braucht eine Länge im Grundriss."
        if dz > NEIGUNG_MAX * lh:
            return f"Abschnitt {i} ist steiler als 100 % ({dz / lh * 100:.0f} %)."
        summe += lh
    dz = max(p[2] for p in punkte) - min(p[2] for p in punkte)
    if summe > GRENZE_LAENGE * 1000:
        return f"Die Linie ist {summe / 1e6:.1f} km lang, mehr als {GRENZE_LAENGE / 1000:.0f} km geht nicht."
    if dz > GRENZE_HOEHE * 1000:
        return f"Die Linie überwindet {dz / 1000:.0f} m Höhe, mehr als {GRENZE_HOEHE} m geht nicht."
    return ""


def vereinfacht(punkte: list[Vek], toleranz: float = 1.0) -> list[Vek]:
    """Punkte weglassen, solange die Linie um höchstens toleranz mm abweicht
    (Douglas-Peucker). Eine fein abgetastete Kurve wird so klein genug zum
    Speichern; verdichtet() macht sie beim Bauen wieder dicht."""

    if len(punkte) < 3:
        return list(punkte)

    def abstand(p, a, b):
        d = [b[i] - a[i] for i in range(3)]
        dd = sum(c * c for c in d)
        if dd == 0:
            return math.dist(p, a)
        t = max(0.0, min(1.0, sum((p[i] - a[i]) * d[i] for i in range(3)) / dd))
        return math.dist(p, tuple(a[i] + d[i] * t for i in range(3)))

    behalten = [False] * len(punkte)
    behalten[0] = behalten[-1] = True
    stapel = [(0, len(punkte) - 1)]
    while stapel:
        i, j = stapel.pop()
        bester, k = 0.0, -1
        for m in range(i + 1, j):
            d = abstand(punkte[m], punkte[i], punkte[j])
            if d > bester:
                bester, k = d, m
        if k >= 0 and bester > toleranz:
            behalten[k] = True
            stapel += [(i, k), (k, j)]
    return [p for p, b in zip(punkte, behalten) if b]


def verdichtet(punkte: list[Vek], abstand: float = ABTAST) -> list[Vek]:
    """Jeden Abschnitt so teilen, dass kein Stück länger als abstand ist"""

    aus = [punkte[0]]
    for a, b in zip(punkte, punkte[1:]):
        n = max(1, math.ceil(math.dist(a, b) / abstand - 1e-9))
        for j in range(1, n + 1):
            f = j / n
            aus.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f))
    return aus


def knicke(punkte: list[Vek]) -> list[int]:
    """Stützpunkte, an denen die Kurve im Grundriss um mehr als KNICK_WINKEL dreht"""

    aus = []
    for i in range(1, len(punkte) - 1):
        a, b, c = punkte[i - 1], punkte[i], punkte[i + 1]
        r1 = math.atan2(b[1] - a[1], b[0] - a[0])
        r2 = math.atan2(c[1] - b[1], c[0] - b[0])
        if abs((r2 - r1 + math.pi) % (2 * math.pi) - math.pi) > KNICK_WINKEL:
            aus.append(i)
    return aus


MESSTOLERANZ = 15.0               # mm, Vorgabe für das Ausdünnen einer Polylinie (Aufmaß)


def ausgeduennt(punkte: list[Vek], glatt: bool, toleranz: float) -> list[Vek]:
    """Eine Polylinie vor dem Bauen ausdünnen (Entscheidung des Nutzers, 09.12.2026):
    Aus einem Aufmaß wird sonst jeder Messpunkt eine Ecke mit Pfosten, und das
    Messrauschen bläht die Pfostenzahl auf. Douglas-Peucker mit der Messtoleranz
    (mm, 3D-Abstand): ein Punkt bleibt, wenn die Linie ohne ihn um mehr als die
    Toleranz daneben läge. Glatte Kurven (Bogen, Spline) bleiben bei der
    Knickregel (KNICK_WINKEL), Toleranz 0 lässt alles, wie es ist."""

    if glatt or not toleranz or toleranz <= 0 or len(punkte) < 3:
        return list(punkte)
    return vereinfacht(punkte, toleranz)


def ausduenn_hinweis(vorher: int, nachher: int, toleranz: float) -> str:
    """Satz für die Prüfung, wenn ausgedünnt wurde; sonst leer"""

    if nachher >= vorher:
        return ""
    tol = f"{toleranz:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    ecken = nachher - 2
    return (f"Polylinie ausgedünnt: {vorher} Punkte → {ecken} Ecke{'' if ecken == 1 else 'n'} "
            f"(Messtoleranz {tol} mm). An jeder Ecke steht ein Pfosten; Punkte, die weniger als die "
            f"Messtoleranz von der Linie abweichen, gelten als Messrauschen.")


def bahn(punkte: list[Vek], glatt: bool, toleranz: float = 0.0) -> dict:
    """Bahn für regeln/abbilden. Eine Polylinie knickt an jedem Punkt, der nach
    dem Ausdünnen mit toleranz (mm) übrig bleibt; eine glatte Kurve wird alle
    ABTAST mm abgetastet. Gebaut wird relativ zum ersten Punkt (Nullpunkt),
    damit Landeskoordinaten nicht stören.
    Wirft ValueError, wenn die Punkte nicht taugen (vorher mangel() fragen)."""

    if not glatt:
        return bahn_aus_polylinie(ausgeduennt(punkte, glatt, toleranz))

    dicht = verdichtet(punkte)
    x0, y0 = dicht[0][0], dicht[0][1]
    rel = [(p[0] - x0, p[1] - y0, p[2]) for p in dicht]
    return bahn_aus_stuetzpunkten(rel, knick_indizes=knicke(rel), nullpunkt={"x": x0, "y": y0})


def laenge_aendern(punkte: list[Vek], delta: float) -> list[Vek]:
    """Am Ende um delta mm verlängern (in Richtung des letzten Abschnitts) oder
    kürzen (entlang der Linie zurück, auch über Punkte hinweg)"""

    p = list(punkte)
    if delta >= 0:
        a, b = p[-2], p[-1]
        d = math.dist(a, b)
        f = delta / d
        p[-1] = (b[0] + (b[0] - a[0]) * f, b[1] + (b[1] - a[1]) * f, b[2] + (b[2] - a[2]) * f)
        return p

    rest = -delta
    while len(p) > 2 and math.dist(p[-2], p[-1]) <= rest:
        rest -= math.dist(p[-2], p[-1])
        p.pop()
    a, b = p[-2], p[-1]
    d = math.dist(a, b)
    f = (d - rest) / d if d > rest else 0.0
    p[-1] = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f)
    return p

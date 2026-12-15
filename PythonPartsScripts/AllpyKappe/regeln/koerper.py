"""Der Körper der Kappe als Folge von Querschnitten (Ringen), ohne Allplan.

Gely schreibt je Abschnitt einen Körper in die IFC; an einem Knick liegt der Schnitt
in der Gehrung, und die Abschnitte davor und danach sind Körper aus Flächen zwischen
zwei Ringen. Welche Schnitte der Körper hat und ob eine Gehrung über den Nachbarschnitt
reicht, rechnet schon regeln/rechnung.py (koerper_schnitte, wie Gely).

Im PythonPart wird die Kappe ein Körper aus einem Stück, wie sie betoniert wird
(RiZ-ING Kap 1–8 fugenlos): an jedem Schnitt der Querschnitt als Ring in Weltpunkten
(Gelys weltPunkt), am Knick der Ring in der Gehrung. Zwischen zwei Ringen sind die
Seitenflächen Dreiecke (steigt die Linie, liegen die vier Ecken eines Feldes an der
Gehrung nicht genau in einer Ebene) – dieselben wie in Gelys IFC am Knick, daher hat der
Körper Gelys Volumen. Koordinaten in mm ab dem ersten Punkt der Linie.
"""
from __future__ import annotations

from .rechnung import welt_punkt
from .zahlen import endlich

Vek = tuple[float, float, float]


def _aufbau(r: dict, i: int) -> tuple[list, list, float | None]:
    """(Stationen [(s, p)], Ringe, Station einer Gehrung, die über den Nachbarschnitt reicht, sonst None)"""
    if not r.get("gueltig") or i >= len(r.get("teile") or []):
        return [], [], None
    tl = r["teile"][i]
    segs = tl["segs"]
    if not segs or "pa" not in segs[0]:
        return [], [], None
    st = [(segs[0]["sa"], segs[0]["pa"])] + [(s["sb"], s["pb"]) for s in segs]
    q, x, E = tl["q"], tl["x"], r["E"]
    rs = [[tuple(welt_punkt(E, p, q, y, z)) for y, z in x["pts"]] for _, p in st]
    return st, rs, tl.get("ueber")


def stationen(r: dict, i: int) -> list[dict]:
    """Die Schnitte (Gelys Achspunkte p mit Richtung und Gehrungsfaktor), an denen das Teil i einen Ring hat"""
    return [p for _, p in _aufbau(r, i)[0]]


def ringe(r: dict, i: int) -> list[list[Vek]]:
    """Die Ringe des Teils i (Mittelkappe: 0 links, 1 rechts der Fuge); leer ohne Lage"""
    return _aufbau(r, i)[1]


def ueberschlag(r: dict, i: int) -> float | None:
    """Station (m) eines Knicks, dessen Gehrung über den Nachbarschnitt reicht (Knick zu spitz, Schenkel zu kurz oder
    Bogen zu eng für die Breite der Kappe); None, wenn der Körper sich nirgends durchdringt"""
    return _aufbau(r, i)[2]


def volumen(rs: list[list[Vek]]) -> float:
    """Rauminhalt (mm³) des Körpers aus den Ringen – mit denselben Dreiecken wie das Flächennetz (netz.ringe_netz)"""
    if len(rs) < 2:
        return 0.0
    o = rs[0][0]

    def tet(a, b, c):
        a = (a[0] - o[0], a[1] - o[1], a[2] - o[2])
        b = (b[0] - o[0], b[1] - o[1], b[2] - o[2])
        c = (c[0] - o[0], c[1] - o[1], c[2] - o[2])
        return (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6

    n = len(rs[0])
    v = 0.0
    for a, b in zip(rs, rs[1:]):
        for j in range(n):
            k = (j + 1) % n
            v += tet(a[j], a[k], b[k]) + tet(a[j], b[k], b[j])
    for i in range(1, n - 1):
        v += tet(rs[0][0], rs[0][i + 1], rs[0][i]) + tet(rs[-1][0], rs[-1][i], rs[-1][i + 1])
    return abs(v)


def endlich_ringe(rs: list[list[Vek]]) -> bool:
    return all(endlich(c) for ring in rs for p in ring for c in p)


def teil_name(r: dict, i: int) -> str:
    """Name des Bauteils wie in Gelys IFC: Bezeichnung (sonst „Kappe“), bei der Mittelkappe die Seite der Fuge"""
    nm = r["E"].get("name") or "Kappe"
    tl = r["teile"][i]
    if len(r["teile"]) > 1:
        nm += " links der Fuge" if tl["x"].get("seite") == "L" else " rechts der Fuge"
    return nm

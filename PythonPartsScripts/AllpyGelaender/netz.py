"""Geschlossene Flächennetze aus Querschnittsringen, ohne Allplan.

Ein Netz ist (punkte, flaechen): punkte als (x, y, z), jede Fläche eine Liste
von Punktnummern. Die Flächen sind so umlaufen, dass ihre Normale nach innen
zeigt (von außen gesehen im Uhrzeigersinn) – wie im Polyhedron-Beispiel von
Allplan. Gebraucht für Körper, die keine gerade Extrusion sind: Teile mit
schräg geschnittenen Enden (Gehrung) und die Rohrbögen.
"""
from __future__ import annotations

Vek = tuple[float, float, float]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _kreuz(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def volumen(punkte: list[Vek], flaechen: list[list[int]]) -> float:
    """Vorzeichenbehaftetes Volumen; negativ bei nach innen zeigenden Normalen"""
    v = 0.0
    for f in flaechen:
        p0 = punkte[f[0]]
        for i in range(1, len(f) - 1):
            a, b = punkte[f[i]], punkte[f[i + 1]]
            v += (p0[0] * (a[1] * b[2] - a[2] * b[1]) - p0[1] * (a[0] * b[2] - a[2] * b[0])
                  + p0[2] * (a[0] * b[1] - a[1] * b[0])) / 6
    return v


def geschlossen(flaechen: list[list[int]]) -> bool:
    """Jede Kante kommt genau einmal in jeder Richtung vor"""
    kanten: dict[tuple[int, int], int] = {}
    for f in flaechen:
        for i in range(len(f)):
            k = (f[i], f[(i + 1) % len(f)])
            kanten[k] = kanten.get(k, 0) + 1
    return all(n == 1 and kanten.get((b, a)) == 1 for (a, b), n in kanten.items())


def _nach_innen(punkte, flaechen):
    if volumen(punkte, flaechen) > 0:
        flaechen = [f[::-1] for f in flaechen]
    return punkte, flaechen


def ringe_netz(stufen: list[list[Vek]], eben: bool) -> tuple[list[Vek], list[list[int]]]:
    """Ein Ring je Stufe (gleich viele Punkte, Punkt j gehört zu Punkt j), die
    erste und die letzte Stufe als Deckel. eben: die Seitenvierecke sind eben
    (gerades Prisma) – sonst werden sie in zwei Dreiecke geteilt (Bogen)."""
    n = len(stufen[0])
    punkte = [p for ring in stufen for p in ring]
    flaechen = []
    for s in range(len(stufen) - 1):
        a, b = s * n, (s + 1) * n
        for j in range(n):
            k = (j + 1) % n
            if eben:
                flaechen.append([a + j, a + k, b + k, b + j])
            else:
                flaechen.append([a + j, a + k, b + k])
                flaechen.append([a + j, b + k, b + j])
    flaechen.append(list(range(n))[::-1])
    letzte = (len(stufen) - 1) * n
    flaechen.append([letzte + j for j in range(n)])
    return _nach_innen(punkte, flaechen)


def rohr_netz(aussen: list[list[Vek]], innen: list[list[Vek]], eben: bool) -> tuple[list[Vek], list[list[int]]]:
    """Wie ringe_netz, aber mit Loch: Außen- und Innenring je Stufe mit gleich
    vielen Punkten (Rundrohr). Die Deckel sind Ringflächen aus Vierecken."""
    n, m = len(aussen[0]), len(aussen)
    punkte = [p for ring in aussen for p in ring] + [p for ring in innen for p in ring]
    ia = lambda s, j: s * n + j % n                       # noqa: E731
    ii = lambda s, j: m * n + s * n + j % n              # noqa: E731
    flaechen = []
    for s in range(m - 1):
        for j in range(n):
            for idx, umkehr in ((ia, False), (ii, True)):
                q = [idx(s, j), idx(s, j + 1), idx(s + 1, j + 1), idx(s + 1, j)]
                if umkehr:
                    q = q[::-1]
                if eben:
                    flaechen.append(q)
                else:
                    flaechen.append([q[0], q[1], q[2]])
                    flaechen.append([q[0], q[2], q[3]])
    for j in range(n):
        flaechen.append([ia(0, j + 1), ia(0, j), ii(0, j), ii(0, j + 1)])
        flaechen.append([ia(m - 1, j), ia(m - 1, j + 1), ii(m - 1, j + 1), ii(m - 1, j)])
    return _nach_innen(punkte, flaechen)


def verschoben(ring: list[Vek], d: Vek, f: float) -> list[Vek]:
    return [(p[0] + d[0] * f, p[1] + d[1] * f, p[2] + d[2] * f) for p in ring]


def parallel(a: list[Vek], e: list[Vek], tol: float = 1e-6) -> Vek | None:
    """Ist Ring e nur der verschobene Ring a? Dann der Verschiebevektor"""
    d = _sub(e[0], a[0])
    for p, q in zip(a, e):
        w = _sub(q, p)
        if abs(w[0] - d[0]) > tol or abs(w[1] - d[1]) > tol or abs(w[2] - d[2]) > tol:
            return None
    return d


def halbraum_ring(s: dict, k: dict) -> tuple[list[Vek], Vek]:
    """Ein Quader, der vom Körper k genau das wegnimmt, was der Schnitt s
    entfernt: ein Quadrat in der Schnittebene und der Vektor, um den es zu
    extrudieren ist (Richtung weg·n). Groß genug für den ganzen Körper."""
    n = s["normale"]
    w = (n[0] * s["weg"], n[1] * s["weg"], n[2] * s["weg"])
    pr = k["profil"]
    breite = max(pr.get("bx") or 0, pr.get("by") or 0, 2 * (pr.get("r") or 0),
                 *(2 * max(abs(c) for c in p) for p in pr.get("aussen") or [[0, 0]]))
    g = k["tiefe"] + 2 * breite + 100
    h = (1.0, 0.0, 0.0) if abs(n[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = _kreuz(h, n)
    lu = (u[0] ** 2 + u[1] ** 2 + u[2] ** 2) ** 0.5
    u = (u[0] / lu, u[1] / lu, u[2] / lu)
    v = _kreuz(n, u)
    p = s["punkt"]
    ring = [tuple(p[i] + a * u[i] * g + b * v[i] * g for i in range(3))
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return ring, (w[0] * g, w[1] * g, w[2] * g)

"""Körper aus regeln.abbilden als Allplan-Polyeder.

Eine Extrusion, deren Enden gleich liegen (gerades Geländer), wird wie bisher
als ExtrudedAreaSolid3D gebaut; Enden mit Gehrung und die Rohrbögen als
Flächennetz (netz.py). Hohlprofile verlieren ihren Kern nur, wenn hohl gilt
(nicht in der Vorschau, damit sie flüssig bleibt).
"""
from __future__ import annotations

import math

import NemAll_Python_Geometry as AllplanGeo

from TypeCollections.PolyhedronTypesList import PolyhedronTypesList

from .netz import halbraum_ring, parallel, ringe_netz, rohr_netz, verschoben
from .regeln.abbilden import drehung_ringe, prisma_flaechen
from .regeln.bahn import GRENZE_HOEHE, GRENZE_LAENGE

Vek = tuple[float, float, float]

NEIGUNG_MAX = 1.0     # steilere Linien (über 100 %) werden nicht gebaut


class Linie:
    """Die geklickte Linie P1 → P2: Länge und ob sie sich als Geländer eignet"""

    def __init__(self, p1, p2):
        self.p1: Vek = (p1.X, p1.Y, p1.Z)
        self.d: Vek = (p2.X - p1.X, p2.Y - p1.Y, p2.Z - p1.Z)
        self.laenge = math.sqrt(self.d[0] ** 2 + self.d[1] ** 2 + self.d[2] ** 2)
        lh = math.hypot(self.d[0], self.d[1])
        # Grenzen der Bahn (m) mit eingerechnet, sonst bräche sie mit einem Fehler ab
        self.gueltig = (1.0 < lh <= GRENZE_LAENGE * 1000 and abs(self.d[2]) <= NEIGUNG_MAX * lh
                        and abs(self.d[2]) <= GRENZE_HOEHE * 1000)

    def punkt(self, s: float) -> Vek:
        """Punkt auf der Linie im Abstand s vom Anfang"""
        f = s / self.laenge
        return (self.p1[0] + self.d[0] * f, self.p1[1] + self.d[1] * f, self.p1[2] + self.d[2] * f)


def _p(v) -> AllplanGeo.Point3D:
    return AllplanGeo.Point3D(v[0], v[1], v[2])


def _extrudieren(ring: list, richtung: Vek) -> AllplanGeo.Polyhedron3D | None:
    poly = AllplanGeo.Polygon3D()
    for p in ring:
        poly += _p(p)
    poly += _p(ring[0])                                    # schließen
    area = AllplanGeo.PolygonalArea3D()
    area += poly
    ext = AllplanGeo.ExtrudedAreaSolid3D()
    ext.SetDirection(AllplanGeo.Vector3D(richtung[0], richtung[1], richtung[2]))
    # Im Test mit Allplan 2027 lag die Fläche um den Bezugspunkt versetzt; die Punkte stehen
    # schon in Weltkoordinaten, also Nullpunkt (sonst doppelte Koordinaten)
    ext.SetRefPoint(AllplanGeo.Point3D(0, 0, 0))
    ext.SetExtrudedArea(area)
    err, polyeder = AllplanGeo.CreatePolyhedron(ext)
    return polyeder if err == AllplanGeo.eOK else None


def _polyeder(punkte: list, flaechen: list[list[int]]) -> AllplanGeo.Polyhedron3D | None:
    """Polyeder aus einem geschlossenen Flächennetz (wie das Allplan-Beispiel PolyhedronBuilder)"""
    poly = AllplanGeo.Polyhedron3D()
    poly.SetType(AllplanGeo.PolyhedronType.tVolume)
    bau = AllplanGeo.Polyhedron3DBuilder(poly)
    for p in punkte:
        bau.AppendVertex(_p(p))
    kanten: dict[tuple[int, int], int] = {}
    for f in flaechen:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            if (b, a) not in kanten and (a, b) not in kanten:
                kanten[(a, b)] = len(kanten)
                poly.AppendEdge(AllplanGeo.GeometryEdge(a, b))
    for f in flaechen:
        flaeche = poly.CreateFace(len(f))
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            if (a, b) in kanten:
                flaeche.AppendEdge(AllplanGeo.OrientedEdge(kanten[(a, b)], True))
            else:
                flaeche.AppendEdge(AllplanGeo.OrientedEdge(kanten[(b, a)], False))
    bau.Complete()
    return poly if poly.IsValid() else None


def _prisma(a: list, e: list) -> AllplanGeo.Polyhedron3D | None:
    d = parallel(a, e)
    if d is not None:
        return _extrudieren(a, d)
    return _polyeder(*ringe_netz([a, e], True))


def _abziehen(voll, kerne: list):
    """Alle Kerne in einem Durchgang abziehen"""
    kerne = [k for k in kerne if k is not None]
    if voll is None or not kerne:
        return voll
    liste = PolyhedronTypesList()
    liste += kerne
    err, rest = AllplanGeo.MakeSubtraction(voll, liste)
    return rest if err == AllplanGeo.eOK else voll


def _halbraum_quader(s: dict, k: dict) -> AllplanGeo.Polyhedron3D | None:
    """Ein Quader auf der entfernten Seite der Schnittebene, groß genug für den
    ganzen Körper: Quadrat in der Ebene, extrudiert in Richtung weg·n."""
    ring, d = halbraum_ring(s, k)
    return _extrudieren(ring, d)


def _kreis_teile(profil: dict) -> int:
    """Sehnen je Kreis: dünne Drähte grob, Rohre fein genug für die Ansicht"""
    r = profil.get("r") or 0
    return 8 if r < 5 else (16 if r < 20 else 24)


def _richtung(a: list, e: list) -> Vek:
    d = (e[0][0] - a[0][0], e[0][1] - a[0][1], e[0][2] - a[0][2])
    n = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2) or 1.0
    return (d[0] / n, d[1] / n, d[2] / n)


def koerper(k: dict, hohl: bool) -> AllplanGeo.Polyhedron3D | None:
    """Ein Körper aus abbilden(): Extrusion oder Drehung (Rohrbogen)"""
    profil = k["profil"]
    if k["art"] == "drehung":
        stufen = drehung_ringe(k, 12, _kreis_teile(profil))
        if hohl and len(stufen[0]) > 1 and len(stufen[0][0]) == len(stufen[0][1]):
            return _polyeder(*rohr_netz([s[0] for s in stufen], [s[1][::-1] for s in stufen], False))
        return _polyeder(*ringe_netz([s[0] for s in stufen], False))

    f = prisma_flaechen(k, _kreis_teile(profil), 4)
    geo = _prisma(f["anfang"][0], f["ende"][0])
    # Teilschnitte (Innengehrung am geraden Holmende einer Ecke) als Quader abziehen
    if f["rest"]:
        geo = _abziehen(geo, [_halbraum_quader(s, k) for s in f["rest"]])
    if not hohl:
        return geo
    # Kern 1 mm über beide Enden hinaus, damit keine Fläche mit dem Mantel zusammenfällt
    kerne = []
    for a, e in zip(f["anfang"][1:], f["ende"][1:]):
        d = _richtung(a, e)
        kerne.append(_prisma(verschoben(a, d, -1.0), verschoben(e, d, 1.0)))
    # Verschweißte Rundrohre: der volle Zylinder des anderen Rohrs kommt heraus
    for z in k.get("abzug") or []:
        fz = prisma_flaechen(z, _kreis_teile(z["profil"]), 4)
        kerne.append(_prisma(fz["anfang"][0], fz["ende"][0]))
    return _abziehen(geo, kerne)


def verschieben(geo, x: float, y: float):
    """Vom Nullpunkt der Bahn an die geklickte Stelle. Gebaut wird nahe 0,
    damit Extrusion und Abzug nicht mit Landeskoordinaten rechnen."""
    if geo is None or (x == 0 and y == 0):
        return geo
    return AllplanGeo.Move(geo, AllplanGeo.Vector3D(x, y, 0))

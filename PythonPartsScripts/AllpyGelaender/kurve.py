"""Punkte aus der Geometrie eines angeklickten Elements (2D oder 3D).

Linie und Polylinie geben ihre Punkte (die Polylinie knickt dort); Bogen,
Kreis, Spline, Klothoide und zusammengesetzte Pfade werden fein in Sehnen
zerlegt, auf 1 mm Abweichung ausgedünnt (zum Speichern) und gelten als glatte
Kurve. 2D-Elemente liegen auf Höhe 0.
"""
from __future__ import annotations

import math

import NemAll_Python_Geometry as AllplanGeo

from .pfad import Vek, vereinfacht

PASSEND = "eine Linie, Polylinie, einen Bogen, Kreis oder Spline (2D oder 3D)"

FEIN = 50.0          # mm, Sehnenlänge beim Abtasten – fein genug, dass auch enge Bögen keine Knicke werden

# Geometrieart → wie sie in Allplan heißt (für Meldungen)
NAMEN = {"Polygon": "Fläche bzw. geschlossenes Polygon", "Polyhedron": "3D-Körper", "BRep": "3D-Körper",
         "Cylinder": "3D-Körper", "Cuboid": "3D-Körper", "Sphere": "3D-Körper", "Point": "Punkt"}


def _name(art: str) -> str:
    kern = art[:-2] if art.endswith(("2D", "3D")) else art
    return NAMEN.get(kern, "ein Element dieser Art")


def _vek(p) -> Vek:
    return (float(p.X), float(p.Y), float(getattr(p, "Z", 0.0)))


def _polylinie(erg) -> list[Vek] | None:
    """Ergebnis von Polygonize – je nach Form Polylinie oder (Erfolg, Polylinie)"""

    if isinstance(erg, tuple):
        if not erg[0]:
            return None
        erg = erg[-1]
    return [_vek(p) for p in erg.Points]


def _anzahl(geo) -> int:
    """Sehnen für eine Kurve: etwa alle FEIN mm, mindestens 64"""

    try:
        laenge = float(AllplanGeo.CalcLength(geo))
    except Exception:
        laenge = 0.0
    return max(64, min(100000, math.ceil(laenge / FEIN)))


def _zerlegen(geo, art: str) -> list[Vek] | None:
    """Eine 3D-Kurve in feine Sehnen zerlegen; None, wenn die Art keine Kurve ist"""

    n = _anzahl(geo)
    if art in ("Arc3D", "Path3D"):
        return _polylinie(AllplanGeo.Polygonize(geo, n))
    if art == "Spline3D":
        # Polygonize zählt hier Sehnen je Splineabschnitt (zwischen zwei Stützpunkten)
        abschnitte = max(1, len(getattr(geo, "Points", None) or []) - 1)
        return _polylinie(AllplanGeo.Polygonize(geo, max(8, math.ceil(n / abschnitte))))
    if art == "BSpline3D":
        # Segmentzahl n; 0 heißt: nach Anzahl teilen, nicht nach Stichmaß
        return _polylinie(AllplanGeo.Polygonize(geo, n, 0, 0.0, 0.0))
    return None


def _ersatz_2d(geo) -> list[Vek] | None:
    """Wege für eine 2D-Kurve, wenn die Umrechnung nach 3D nicht geht: erst die
    allgemeine Zerlegung, dann die 2D-Zerlegung von Anfang bis Ende"""

    n = _anzahl(geo)
    try:
        punkte = _polylinie(AllplanGeo.Polygonize(geo, n, 0, 0.0, 0.0))
        if punkte and len(punkte) >= 2:
            return punkte
    except Exception:
        pass
    try:
        stuetz = list(geo.Points)
        a, e = stuetz[0], stuetz[-1]
        punkte = _polylinie(AllplanGeo.Polygonize(geo, AllplanGeo.Point3D(a.X, a.Y, 0), AllplanGeo.Point3D(e.X, e.Y, 0),
                                                  n, 0, 0.0, 0.0, 1e-6))
        if punkte and len(punkte) >= 2:
            return punkte
    except Exception:
        pass
    return None


def punkte_aus_geometrie(geo) -> tuple[list[Vek], bool, bool] | str:
    """(Punkte, glatt, ist_2d) – oder ein Satz, warum das Element nicht taugt"""

    art = type(geo).__name__
    ist_2d = art.endswith("2D")
    # Der Name der Geometrie in Klammern hilft, wenn ein passendes Element trotzdem nicht geht
    nicht = f"Angeklickt wurde {_name(art)} ({art}). Gesucht ist {PASSEND}."

    if art.startswith("Polygon"):
        return nicht

    # 2D-Linie und 2D-Polylinie direkt aus ihren Punkten (z = 0) – sie behalten ihre Ecken
    try:
        if art == "Line2D":
            return [_vek(geo.StartPoint), _vek(geo.EndPoint)], False, True
        if art == "Polyline2D":
            return [_vek(p) for p in geo.Points], False, True
    except Exception:
        pass

    if ist_2d:
        original = geo
        try:
            erg = AllplanGeo.ConvertTo3D(geo)
            if isinstance(erg, tuple):
                erg = erg[-1] if erg[0] else None
        except Exception:
            erg = None
        if erg is not None:
            geo = erg
            art = type(geo).__name__
            # Linie und Polylinie behalten ihre Punkte; Kurven unten zerlegen
            if art not in ("Line3D", "Polyline3D"):
                punkte = None
                try:
                    punkte = _zerlegen(geo, art)
                except Exception:
                    pass
                if not punkte:
                    punkte = _ersatz_2d(original)
                if punkte:
                    return vereinfacht(punkte), True, True
                return "Die Kurve ließ sich nicht in Punkte zerlegen. Bitte als Polylinie zeichnen."
        else:
            punkte = _ersatz_2d(original)
            if punkte:
                return vereinfacht(punkte), True, True
            return nicht

    try:
        if art == "Line3D":
            return [_vek(geo.StartPoint), _vek(geo.EndPoint)], False, ist_2d

        if art == "Polyline3D":
            return [_vek(p) for p in geo.Points], False, ist_2d

        punkte = _zerlegen(geo, art)
        if punkte is None:
            return nicht
    except Exception:
        return "Die Kurve ließ sich nicht in Punkte zerlegen. Bitte als Polylinie zeichnen."

    if not punkte:
        return "Die Kurve ließ sich nicht in Punkte zerlegen. Bitte als Polylinie zeichnen."

    return vereinfacht(punkte), True, ist_2d

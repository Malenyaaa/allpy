"""Die gespeicherte Linie der Kappe – dieselbe Form wie beim Geländer und der
Lärmschutzwand (Punkte, StartPunkt, EndPunkt, Glatt, Ist2D in der .pyp).

Die Linie ist die Achse der Kappe: an ihr liegt der Bezugspunkt quer (Bezugslinie
bzw. Innenkante, Außenkante oder Fugenmitte), ihre Höhe ist die Gradiente.
„Umkehren“ dreht die Richtung und damit links und rechts.
"""
from __future__ import annotations

import NemAll_Python_Geometry as AllplanGeo

from ScriptObjectInteractors.BaseFilterObject import BaseFilterObject

from .gel import modul

_pfad = modul("pfad")

Vek = tuple[float, float, float]


def vek(p) -> Vek:
    return (float(p.X), float(p.Y), float(p.Z))


def punkt(v: Vek) -> AllplanGeo.Point3D:
    return AllplanGeo.Point3D(v[0], v[1], v[2])


def gespeichert(be) -> list[Vek]:
    """Die gespeicherten Punkte (nur StartPunkt/EndPunkt, wenn die Liste leer ist)"""
    punkte = _pfad.bereinigt([vek(p) for p in (be.Punkte.value or [])])
    if len(punkte) < 2:
        punkte = _pfad.bereinigt([vek(be.StartPunkt.value), vek(be.EndPunkt.value)])
    return punkte


def wirksam(be, punkte: list[Vek]) -> list[Vek]:
    """Gespeicherte Punkte → Linie der Kappe, auf Wunsch umgedreht"""
    return punkte[::-1] if be.Umkehren.value else punkte


def speichern(be, punkte: list[Vek], glatt: bool, ist_2d: bool):
    be.Punkte.value = [punkt(p) for p in punkte]
    be.StartPunkt.value = punkt(punkte[0])
    be.EndPunkt.value = punkt(punkte[-1])
    be.Glatt.value = int(glatt)
    be.Ist2D.value = int(ist_2d)


class JedesElement(BaseFilterObject):
    """Rückfall ohne Kurvenfilter: nimmt jedes Element, kurve.py sagt dann, ob es taugt"""

    def __call__(self, _element) -> bool:
        return True


def auswahl_filter() -> BaseFilterObject:
    """Ausdrücklicher Filter für „Element anklicken“ (wie bei der Lärmschutzwand)"""
    try:
        from Utils.ElementFilter.CurvedGeometryElementFilter import CurvedGeometryElementFilter
        return CurvedGeometryElementFilter(True, True)
    except Exception:
        return JedesElement()

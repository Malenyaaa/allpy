"""Der Körper der Kappe als Allplan-Polyeder.

Die Ringe (regeln/koerper.py) werden zu einem geschlossenen Flächennetz (netz.py des
Geländers, Seitenflächen als Dreiecke) und daraus ein Polyeder (geometrie.py des
Geländers, in Allplan erprobt). Gebaut wird nahe 0 und dann an den ersten Punkt
der Linie geschoben. Taugt das ganze Netz in Allplan nicht, wird je Feld zwischen
zwei Ringen ein eigener Körper versucht; scheitert auch das, sagt der Grund warum.
Reicht eine Gehrung über den Nachbarschnitt (regeln/koerper.py: ueberschlag), wird
das Teil nicht gebaut.
"""
from __future__ import annotations

from .gel import modul
from .regeln.koerper import endlich_ringe, ringe, ueberschlag

_geo = modul("geometrie")
_netz = modul("netz")


def koerper(r: dict, i: int, x0: float, y0: float) -> tuple[list, str | None]:
    """(Körper, "") oder ([], Grund) für Teil i der Kappe. Reicht eine Gehrung über den Nachbarschnitt, wird das
    Teil nicht gebaut – es durchdränge sich selbst; das meldet schon die Prüfung (Grund None, nichts zu ergänzen)."""
    if ueberschlag(r, i) is not None:
        return [], None
    rs = ringe(r, i)
    if len(rs) < 2:
        return [], "Die Kappe hat keine Abschnitte"
    if not endlich_ringe(rs):
        return [], "Ein Punkt des Querschnitts ist keine Zahl"
    geo = _geo._polyeder(*_netz.ringe_netz(rs, False))
    if geo is not None:
        return [_geo.verschieben(geo, x0, y0)], ""
    teile = []
    for a, e in zip(rs, rs[1:]):
        g = _geo._polyeder(*_netz.ringe_netz([a, e], False))
        if g is None:
            return [], "Allplan konnte aus dem Querschnitt keinen gültigen Körper bilden"
        teile.append(_geo.verschieben(g, x0, y0))
    return teile, ""

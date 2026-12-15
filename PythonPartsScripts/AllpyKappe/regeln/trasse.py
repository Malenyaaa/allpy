"""Die Achse unter der Kappe – Gelys Achse „aus Messpunkten“ und gelyTrasse.punkt,
ohne Allplan (wie bei der Lärmschutzwand).

Die Rechnung der Achse (achse_aus_punkten, achspunkt, gradiente) ist dieselbe wie
beim Geländer und wird aus dessen regeln/bahn.py geladen – direkt aus der Datei,
damit das Paket des Geländers (mit Allplan-Importen) dafür nicht geladen wird.
"""
from __future__ import annotations

import importlib.util
import math
import os
import sys
from pathlib import Path


def _bahn():
    name = "allpy_kappe_bahn"
    if name in sys.modules:
        return sys.modules[name]
    pfad = Path(os.path.abspath(__file__)).parents[2] / "AllpyGelaender" / "regeln" / "bahn.py"
    spec = importlib.util.spec_from_file_location(name, pfad)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_B = _bahn()
achse_aus_punkten = _B.achse_aus_punkten
achspunkt = _B.achspunkt
gradiente = _B.gradiente


def punkt(T: dict, st: float) -> dict:
    """gelyTrasse.punkt: Punkt bei Station st (m ab Anfang). Auf einem Knick (zwangsStationen) ist t die
    Winkelhalbierende und f = 1/cos(halber Knickwinkel) – so trifft ein Querversatz die Gehrung."""
    s = st - (T.get("sbegin") or 0)
    p = achspunkt(T, s)
    t, f = p["t"], 1
    zw = T.get("zwangsStationen")
    if zw and any(abs(z - s) < 1e-6 for z in zw) and s < T["sEnde"] - 1e-6:
        t2 = achspunkt(T, s + 1e-4)["t"]
        d = t2 - t
        while d > math.pi:
            d -= 2 * math.pi
        while d < -math.pi:
            d += 2 * math.pi
        if abs(d) > 1e-9:
            t = t + d / 2
            f = 1 / math.cos(d / 2)
    return {"x": p["x"], "y": p["y"], "t": t, "f": f, "z": gradiente(T, s)}

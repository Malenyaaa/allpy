"""Teile des Geländer-PythonParts, die die Kappe mitbenutzt: die
Standlinie (pfad.py), das Anklicken von Kurven (kurve.py) und die Allplan-Körper
(geometrie.py, netz.py).

Geladen wird der Ordner AllpyGelaender als eigenes Paket unter anderem Namen,
ohne sein __init__.py – das legt das Geländer selbst an und gehört nicht
hierher. Beide Ordner liegen nebeneinander unter PythonPartsScripts.
"""
from __future__ import annotations

import importlib
import os
import sys
import types

NAME = "allpy_kappe_gel"


def _paket():
    if NAME not in sys.modules:
        paket = types.ModuleType(NAME)
        paket.__path__ = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "AllpyGelaender")]
        sys.modules[NAME] = paket
    return sys.modules[NAME]


def modul(name: str):
    """Ein Modul des Geländers, z. B. modul("pfad")"""

    _paket()
    return importlib.import_module(f"{NAME}.{name}")

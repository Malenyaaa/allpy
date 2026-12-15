"""Allpy-Kappe als PythonPart: Einstieg für Allplan.

Hier stehen nur die Funktionen, die Allplan aufruft; die Kappe selbst steht in
kappe.py. Schlägt schon das Laden fehl, erscheint der Fehler als Meldung.
"""
from __future__ import annotations

from BaseScriptObject import BaseScriptObject, BaseScriptObjectData
from BuildingElement import BuildingElement
from CreateElementResult import CreateElementResult

from .fehler import melden, neuer_versuch

neuer_versuch()

try:
    from .kappe import Kappe, bibliotheksbild
except Exception:
    melden()
    raise


def check_allplan_version(_build_ele: BuildingElement,
                          _version  : float) -> bool:
    """Alle Versionen ab 2027"""

    return True


def create_preview(build_ele: BuildingElement,
                   _doc) -> CreateElementResult:
    """Vorschaubild in der Bibliothek"""

    return bibliotheksbild(build_ele)


def create_script_object(build_ele         : BuildingElement,
                         script_object_data: BaseScriptObjectData) -> BaseScriptObject:
    """Skriptobjekt anlegen"""

    return Kappe(build_ele, script_object_data)

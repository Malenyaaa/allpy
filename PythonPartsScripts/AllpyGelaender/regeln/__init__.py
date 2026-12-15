"""Regeln der Geländer aus Gely, ohne Allplan.

Alle elf Typen (RiZ-ING Gel 3–7, DB A-GEL 1–6) mit Teilung, Holmhöhen,
Handlaufprofilen, Füllung, Gitterrahmen, Geländerohr, Eckbögen, Verankerung
und Sonderfeldern – dieselben Zahlen wie Gely, Körper für Körper.

    e = typ_wechsel(Eingabe(werk=0, L=12000), 1)    # Gel 4 mit den Vorgaben des Typs
    r = rechnen(e)
    teile = bauteile(r)                             # Liste von Wörterbüchern, siehe bauteile.py

Nicht enthalten: Trasse/Kappe/Gefälle, Lärmschutzwand, IFC/DXF/Zeichnung,
die Prüfungen (pruefen) und die Landeszuschläge (sie setzen keine Werte).
"""
from __future__ import annotations

from .bauteile import bauteile
from .grundlagen import handlauf_hoehe, holm_hoehen, ohr_masse, stab_teilung
from .profile import HA85, HANDLAUF
from .rechnung import (Eingabe, hoehe_bereich, moertel_setzen, rechnen, teilung_waehlen, typ_wechsel,
                       verank_waehlen, werk_wechsel)
from .sonder import SONDER_ARTEN, felder_lesen, sonder_befunde, sonder_konflikt_gruppen
from .typen import REGELWERKE, TYPEN_DB, TYPEN_RIZ, VERANK_DB, VERANK_RIZ, typ_index, verank_liste

__all__ = ["Eingabe", "rechnen", "bauteile", "typ_wechsel", "werk_wechsel", "verank_waehlen", "moertel_setzen",
           "teilung_waehlen", "hoehe_bereich", "holm_hoehen", "handlauf_hoehe", "ohr_masse", "stab_teilung",
           "felder_lesen", "sonder_befunde", "sonder_konflikt_gruppen", "SONDER_ARTEN",
           "REGELWERKE", "TYPEN_RIZ", "TYPEN_DB", "VERANK_RIZ", "VERANK_DB", "typ_index", "verank_liste",
           "HANDLAUF", "HA85"]

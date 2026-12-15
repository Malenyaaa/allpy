"""Der Katalog der Kappe – genau der Auszug, den Gely als KAPPE_KATALOG einbettet
(kappe\\einbauen.ps1 aus bauteile\\katalog-kappe.json und katalog-kappe-bahn.json).
Er liegt als katalog.json neben dieser Datei; pyp_erzeugen_kappe.py schreibt ihn
aus der HTML von Gely, damit beide dieselben Zahlen lesen.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DATEI = Path(__file__).with_name("katalog.json")


def aus_html(text: str) -> dict:
    """KAPPE_KATALOG = {...}; aus der HTML von Gely"""
    t = re.search(r"KAPPE_KATALOG\s*=\s*(\{.*?\});\r?\n", text, re.S)
    if not t:
        raise ValueError("KAPPE_KATALOG steht nicht in der HTML")
    return json.loads(t.group(1))


_KAT: dict | None = None


def kat() -> dict:
    """Der Katalog, einmal gelesen"""
    global _KAT
    if _KAT is None:
        _KAT = json.loads(DATEI.read_text(encoding="utf-8"))
    return _KAT

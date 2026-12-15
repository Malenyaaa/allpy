"""Python-Fehler als Allplan-Meldung zeigen.

Allplan schreibt Fehler eines PythonParts sonst nur ins Trace-Fenster; ohne
das passiert sichtbar einfach nichts. Jede Fehlerstelle erscheint einmal pro
Versuch, damit Vorschau und Neuberechnung keine Meldungsflut auslösen. Der
Fehler wird danach weitergereicht, das Verhalten bleibt sonst gleich.
"""
from __future__ import annotations

import functools
import os
import sys
import tempfile
import traceback

import NemAll_Python_Utility as AllplanUtil

_gezeigt: set[tuple[str, str, int | None]] = set()


def neuer_versuch():
    """Neuer Start des PythonParts: schon gezeigte Fehler wieder zeigen"""

    _gezeigt.clear()


def melden():
    """Den gerade behandelten Fehler einmal je Stelle als Meldung zeigen"""

    art, _, tb = sys.exc_info()
    stellen = traceback.extract_tb(tb)
    letzte = stellen[-1] if stellen else None
    schluessel = (art.__name__ if art else "",
                  letzte.filename if letzte else "",
                  letzte.lineno if letzte else None)

    if schluessel in _gezeigt:
        return

    _gezeigt.add(schluessel)
    # Die Meldung ist schmal und schneidet ab: Ursache zuerst, dann die letzten
    # Stellen kurz; der volle Text steht in einer Datei im Temp-Ordner. Was
    # hier selbst scheitert, darf den eigentlichen Fehler nicht verdecken.
    try:
        voll = traceback.format_exc()
        try:
            datei = os.path.join(tempfile.gettempdir(), "allpy_gelaender_fehler.txt")
            with open(datei, "w", encoding="utf-8") as f:
                f.write(voll)
        except Exception:
            datei = "(nicht geschrieben)"
        kurz = [f"{os.path.basename(s.filename)} Zeile {s.lineno}, {s.name}: {(s.line or '').strip()[:70]}"
                for s in stellen[-4:]]
        try:
            ursache = str(sys.exc_info()[1])
        except Exception:
            ursache = "(ohne Text)"
        text = (f"{art.__name__ if art else 'Fehler'}: {ursache}\n\n" + "\n".join(kurz)
                + f"\n\nVoller Text: {datei}")
        AllplanUtil.ShowMessageBox("Geländer – Python-Fehler:\n\n" + text, AllplanUtil.MB_OK)
    except Exception:
        pass


def mit_meldung(funktion):
    """Fehler in der Funktion melden und weiterreichen"""

    @functools.wraps(funktion)
    def huelle(*args, **kwargs):
        try:
            return funktion(*args, **kwargs)
        except Exception:
            melden()
            raise

    return huelle

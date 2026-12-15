"""Die Prüfung in der Palette, ohne Allplan.

Oben in der Palette steht eine Zeile „Prüfung“ (wie viele Meldungen rot und
gelb sind) und darunter, nur wenn es welche gibt, die Meldungen selbst in
kurzen Zeilen – die Palette bricht nicht um und hat keine Tooltips. Gezeigt
wird, was in Gely rot oder gelb ist (regeln/pruefungen.py) und was nur das
PythonPart meldet (das Ausdünnen einer Polylinie, pfad.py). Was nicht mehr in
die Zeilen passt, endet mit „…“; leere Zeilen sind unsichtbar.
"""
from __future__ import annotations

ZEILEN = 64                    # schlimmster Fall (A-GEL 1, alles rot/gelb, dazu Polylinie und „Nichts gebaut“): 59
BREITE = 40
PRUEF_ZEILEN = [f"Pruef{i + 1}" for i in range(ZEILEN)]
WORT = {"fehler": "Rot", "hinweis": "Gelb"}


def _umbrechen(text: str, breite: int) -> list[str]:
    aus, zeile = [], ""
    for w in str(text or "").split():
        while len(w) > breite:                 # ein Wort länger als die Zeile
            if zeile:
                aus.append(zeile)
                zeile = ""
            aus.append(w[:breite])
            w = w[breite:]
        neu = f"{zeile} {w}" if zeile else w
        if len(neu) <= breite:
            zeile = neu
        else:
            aus.append(zeile)
            zeile = w
    if zeile:
        aus.append(zeile)
    return aus


GEPRUEFT = "geprüft: Eckradius, Ausfachung, Polylinie"
UEBRIGE = "Übrige Prüfungen nur in Gely"


def kopf(liste: list[dict], kappe: bool = False) -> str:
    """Kopfzeile: was geprüft ist und wie viele Meldungen rot und gelb sind – ehrlich, denn
    die übrigen Prüfungen von Gely stehen hier (noch) nicht. kappe: eine Kappe ist gewählt"""
    rot = sum(1 for m in liste if m["art"] == "fehler")
    gelb = sum(1 for m in liste if m["art"] == "hinweis")
    geprueft = GEPRUEFT + (", Kappe" if kappe else "")
    # Die Zahl zuerst: die Palette bricht nicht um, ein abgeschnittenes Ende darf nur das Geprüfte kosten
    if not rot and not gelb:
        return f"Keine Meldungen – {geprueft}"
    teile = ([f"{rot} rot"] if rot else []) + ([f"{gelb} gelb"] if gelb else [])
    return ", ".join(teile) + f" – {geprueft}"


def palette_werte(liste: list[dict] | None, kappe: bool = False) -> dict:
    """Name → Text für PruefKopf und die Zeilen; liste None: ohne Linie keine Prüfung"""
    aus = {n: "" for n in PRUEF_ZEILEN}
    if liste is None:
        aus["PruefKopf"] = ""
        return aus
    wichtig = [m for m in liste if m["art"] in WORT]
    aus["PruefKopf"] = kopf(liste, kappe)
    zeilen: list[str] = []
    for m in wichtig:
        zeilen += _umbrechen(f"{WORT[m['art']]}: {m['kopf']}", BREITE)
        zeilen += ["  " + z for z in _umbrechen(m["text"], BREITE - 2)]
    zeilen.append(UEBRIGE)
    if len(zeilen) > ZEILEN:
        zeilen = zeilen[:ZEILEN - 1] + ["… (weitere Meldungen gekürzt)"]
    for n, z in zip(PRUEF_ZEILEN, zeilen):
        aus[n] = z.replace("|", "/")           # kein „|“ in einem Parameterwert: Allplan stürzt sonst ab
    return aus

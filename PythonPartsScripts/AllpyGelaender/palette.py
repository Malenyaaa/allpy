"""Palette ↔ Regeln, ohne Allplan.

Die Palette hält die Werte unter eigenen Namen (siehe .pyp); die Regeln
rechnen mit einer Eingabe wie Gely. Hier wird in beide Richtungen übersetzt,
und hier steht, was beim Umschalten (Regelwerk, Typ, Verankerung, Teilung)
in die Felder zurückgeschrieben wird – dasselbe wie die Bedienung in Gely.
"""
from __future__ import annotations

from dataclasses import replace

from .regeln import (Eingabe, REGELWERKE, moertel_setzen, teilung_waehlen, typ_wechsel, verank_waehlen,
                     werk_wechsel)
from .regeln.grundlagen import sonder_typ_grund

SONDER_ZEILEN = 6

# Palettenname → Feld der Eingabe; Zahlen 1:1
ZAHLEN = {"RandAnfang": "e1", "RandEnde": "e2", "Hoehe": "h", "Absturz": "absturz",
          "RahmenUnten": "rahmenUnten", "Fuellstab": "b", "OhrLinks": "ohrL", "OhrRechts": "ohrR",
          "RadiusLinks": "radiusL", "RadiusRechts": "radiusR", "Moertel": "moertel",
          "AnzahlFelder": "nHand", "StaebeJeFeld": "mHand", "RadiusMin": "radiusMin"}

# A-GEL 1 mit Ausfachung (A-LSW 12): Schalter und Felder. 0 heißt leer (die Prüfung sagt, was
# fehlt); Höhen in der Palette in mm, in der Eingabe wie in Gely in m.
AUSFACH_SCHALTER = {"Ausfach": "ausfach", "AusDick": "ausDick"}
AUSFACH_ZAHLEN = {"AusVe": ("ausVe", 1.0), "AusHGel": ("ausHGel", 1000.0), "AusHoehe": ("ausHoehe", 1000.0),
                  "AusKante": ("ausKante", 1.0)}

# Rohrmaße (Gel 7): 0 heißt leer, dann gilt das Maß des Regelblatts
ROHRE = {"RohrPfosten": "rohrP", "RohrPfostenWand": "rohrPw", "RohrHolm": "rohrHo",
         "RohrHolmWand": "rohrHow", "RohrHandlauf": "rohrHl", "RohrHandlaufWand": "rohrHlw"}

TYP_FELD = ("TypRiz", "TypDb")

# Eingabearten der Standlinie (Klartext, wie Allplan ihn in der Liste zeigt)
EINGABEN = ("Linie zeichnen", "Polylinie zeichnen", "Element anklicken")

# Fläche für das Mörtelbett (Gel 14): Knöpfe der Zeile (EventId) und Status
FLAECHE_WAEHLEN, FLAECHE_ENTFERNEN = 1001, 1002
FLAECHE_STATUS = ("keine", "gewählt")

# Steht auf einer Kappe (PythonPart Kappe): Knöpfe der Zeile (EventId); Status wie bei der Fläche
KAPPE_WAEHLEN, KAPPE_ENTFERNEN = 1003, 1004
KAPPE_STATUS = ("keine", "gewählt", "gelöscht")


def _verank_gruppen() -> list[tuple[str, int, list[int], list[dict]]]:
    """Je Gruppe von Typen mit derselben Auswahl an Verankerungen eine Liste
    in der Palette – wie in Gely bietet jeder Typ nur, was zu ihm passt (Gel 7
    nur sein Einzelfundament, GFK nur A-GEL 35 …).
    [(Palettenname, Regelwerk, Typindizes, Verankerungen)]"""
    from .regeln import verank_liste
    aus = []
    for werk in (0, 1):
        gruppen: dict[tuple, tuple[list, list]] = {}
        for i, t in enumerate(REGELWERKE[werk]["typen"]):
            liste = verank_liste(werk, t)
            gruppen.setdefault(tuple(v["id"] for v in liste), (liste, []))[1].append(i)
        for liste, typen in gruppen.values():
            # Name nach dem ersten Typ der Gruppe (VerankGel3, VerankAGEL5): bleibt
            # stehen, wenn später Typen dazukommen, und damit der gespeicherte Wert
            erster = REGELWERKE[werk]["typen"][typen[0]]["kurz"]
            aus.append(("Verank" + "".join(c for c in erster if c.isalnum()), werk, typen, liste))
    return aus


VERANK_GRUPPEN = _verank_gruppen()
VERANK_FELD = tuple(g[0] for g in VERANK_GRUPPEN)


def verank_feld(werk: int, typ: int) -> str:
    """Die Verankerungsliste der Palette für Regelwerk und Typ"""
    for n, w, typen, _ in VERANK_GRUPPEN:
        if w == werk and typ in typen:
            return n
    raise ValueError(f"Kein Typ {typ} im Regelwerk {werk}")


def _sonder_typ_gruppen() -> list[tuple[str, int, list[int], list[int]]]:
    """Typen für Sonderfelder „anderer Typ“: je Gruppe von Haupttypen mit
    derselben Auswahl eine Liste – angeboten wird nur, was zum Haupttyp passt
    (kein GFK an Stahl und umgekehrt, kein Rechteckholm an Rundrohrpfosten).
    [(Namensteil, Regelwerk, Haupttypen, erlaubte Typen)]"""
    aus = []
    for werk in (0, 1):
        typen = REGELWERKE[werk]["typen"]
        gruppen: dict[tuple, list[int]] = {}
        for i, t in enumerate(typen):
            erlaubt = tuple(j for j, tf in enumerate(typen) if not sonder_typ_grund(t, tf))
            gruppen.setdefault(erlaubt, []).append(i)
        for erlaubt, haupt in gruppen.items():
            erster = typen[haupt[0]]["kurz"]
            aus.append(("".join(c for c in erster if c.isalnum()), werk, haupt, list(erlaubt)))
    return aus


SONDER_TYP_GRUPPEN = _sonder_typ_gruppen()


def sonder_typ_feld(werk: int, typ: int, zeile: int) -> str:
    """Die Typliste der Sonderfeld-Zeile für Regelwerk und Haupttyp, z. B. Sonder2TypGel7"""
    for n, w, haupt, _ in SONDER_TYP_GRUPPEN:
        if w == werk and typ in haupt:
            return f"Sonder{zeile}Typ{n}"
    raise ValueError(f"Kein Typ {typ} im Regelwerk {werk}")


def eingabe_lesen(w: dict, L: float, ecken: list | None = None) -> Eingabe:
    """Die Werte der Palette (Name → Wert) als Eingabe; L ist die Länge der Linie,
    ecken die Ecken der Bahn (mm ab Anfang), an denen ein Pfosten steht"""
    werk = int(w["Werk"])
    typ = int(w[TYP_FELD[werk]])
    e = Eingabe(werk=werk, typ=typ, L=float(L),
                verank=str(w[verank_feld(werk, typ)]), teilung=str(w["Teilung"]),
                holme=int(w["HolmZahl"]) or None,
                handlauf=str(w["HandlaufArt"]) if w["HandlaufArt"] != "auto" else None)
    e = replace(e, **{feld: float(w[name]) for name, feld in ZAHLEN.items()})
    e = replace(e, **{feld: (float(w[name]) or None) for name, feld in ROHRE.items()})
    e = replace(e, **{feld: bool(w[name]) for name, feld in AUSFACH_SCHALTER.items()})
    e = replace(e, **{feld: (float(w[name]) / teiler if float(w[name]) > 0 else None)
                      for name, (feld, teiler) in AUSFACH_ZAHLEN.items()})
    return replace(e, sonder=sonder_lesen(w, werk), ecken=list(ecken or []))


def sonder_lesen(w: dict, werk: int) -> list[dict]:
    """Die Zeilen der Sonderfelder; „keine“ und leere Feldangaben zählen nicht"""
    aus = []
    for i in range(1, min(int(w["AnzahlSonder"]), SONDER_ZEILEN) + 1):
        art, felder = str(w[f"SonderArt{i}"]), str(w[f"SonderFelder{i}"]).strip()
        if art == "keine" or not felder:
            continue
        if art == "typ":
            wert = int(w[sonder_typ_feld(werk, int(w[TYP_FELD[werk]]), i)])
        elif art == "leer":
            wert = 0
        else:
            wert = float(w[f"SonderWert{i}"])
        aus.append({"felder": felder, "art": art, "wert": wert})
    return aus


def werte_schreiben(e: Eingabe, sonder_leeren: bool) -> dict:
    """Was die Bedienung zurück in die Palette schreibt (Name → Wert)"""
    aus = {"Werk": e.werk, TYP_FELD[e.werk]: e.typ, verank_feld(e.werk, e.typ): e.verank, "Teilung": e.teilung}
    aus.update({name: float(getattr(e, feld) or 0) for name, feld in ZAHLEN.items()})
    aus["AnzahlFelder"] = int(round(aus["AnzahlFelder"]))
    aus["StaebeJeFeld"] = int(round(aus["StaebeJeFeld"]))
    aus.update({name: getattr(e, feld) or 0.0 for name, feld in ROHRE.items()})
    if sonder_leeren:
        aus["AnzahlSonder"] = 0
        for i in range(1, SONDER_ZEILEN + 1):
            aus[f"SonderArt{i}"] = "keine"
            aus[f"SonderFelder{i}"] = ""
    return aus


def umschalten(name: str, w: dict, werk_vorher: int, typ_vorher: int, L: float) -> dict:
    """Palette geändert: die Folgen wie in Gely. name ist das geänderte Feld,
    w enthält schon den neuen Wert. Gibt die zu schreibenden Werte zurück
    (leer, wenn nichts folgt)."""
    if name == "Werk":
        alt = dict(w, Werk=werk_vorher)
        alt[TYP_FELD[werk_vorher]] = typ_vorher
        e = werk_wechsel(eingabe_lesen(alt, L), int(w["Werk"]))
        aus = werte_schreiben(e, True)
        # werkWechsel endet in typWechsel: Holme nach der Regel, Handlauf nach dem Typ
        aus["HolmZahl"] = 0
        aus["HandlaufArt"] = "auto"
        return aus

    if name in TYP_FELD:
        alt = dict(w)
        alt[name] = typ_vorher
        neu = int(w[name])
        e = typ_wechsel(eingabe_lesen(alt, L), neu)
        aus = werte_schreiben(e, neu != typ_vorher)
        aus["HolmZahl"] = 0
        aus["HandlaufArt"] = "auto"
        return aus

    if name in VERANK_FELD:
        e = eingabe_lesen(w, L)
        return werte_schreiben(verank_waehlen(e, e.verank), False)

    if name == "Moertel":
        e = eingabe_lesen(w, L)
        return werte_schreiben(moertel_setzen(e, e.moertel), False)

    if name == "Teilung":
        e = eingabe_lesen(w, L)
        return werte_schreiben(teilung_waehlen(e, e.teilung), False)

    return {}


def namen() -> list[str]:
    """Alle Paletten-Werte, die die Rechnung liest"""
    aus = ["Werk", *TYP_FELD, *VERANK_FELD, "Teilung", "HolmZahl", "HandlaufArt", "AnzahlSonder",
           *ZAHLEN, *ROHRE, *AUSFACH_SCHALTER, *AUSFACH_ZAHLEN]
    for i in range(1, SONDER_ZEILEN + 1):
        aus += [f"SonderFelder{i}", f"SonderArt{i}", f"SonderWert{i}"]
        aus += [f"Sonder{i}Typ{n}" for n, *_ in SONDER_TYP_GRUPPEN]
    return aus


def typ_namen(werk: int) -> list[str]:
    return [f"{t['kurz']} – {t['name']}" for t in REGELWERKE[werk]["typen"]]


# ---------------------------------------------------------------- Klartext
# Allplan zeigt in den Auswahllisten den gespeicherten Wert, nicht den
# Anzeigetext (im Test mit Allplan 2027). Die Listen speichern deshalb den
# Klartext; hier wird er in die Werte der Regeln übersetzt und zurück.

def _verank_text(v: dict) -> str:
    return "keine dargestellt" if v["id"] == "keine" else f"{v['kurz']} – {v['name']}"


def auswahl() -> dict[str, list[tuple[object, str]]]:
    """Palettenname → [(Wert der Regeln, Klartext), ...]"""
    aus: dict[str, list[tuple[object, str]]] = {
        "Werk": [(0, "RiZ-ING"), (1, "DB Ril 804.9060")],
        "TypRiz": list(enumerate(typ_namen(0))),
        "TypDb": list(enumerate(typ_namen(1))),
        **{name: [(v["id"], _verank_text(v)) for v in liste] for name, _, _, liste in VERANK_GRUPPEN},
        "Teilung": [("auto", "aus L rechnen"), ("hand", "Anzahl vorgeben")],
        "HolmZahl": [(0, "nach der Höhe"), (1, "1 Holm"), (2, "2 Holme")],
        "HandlaufArt": [("auto", "Vorgabe des Typs"), ("ungeteilt", "120 mm"), ("ungeteiltKlein", "80 mm")],
    }
    for i in range(1, SONDER_ZEILEN + 1):
        aus[f"SonderArt{i}"] = [("keine", "–"), ("laenge", "eigene Länge"), ("leer", "ohne Füllung"),
                                ("fuge", "Dehnfuge"), ("typ", "anderer Typ")]
        for n, werk, _, erlaubt in SONDER_TYP_GRUPPEN:
            liste = aus[TYP_FELD[werk]]
            aus[f"Sonder{i}Typ{n}"] = [liste[j] for j in erlaubt]
    return aus


_AUSWAHL = auswahl()


def text(name: str, wert) -> str:
    """Klartext für einen Wert der Regeln"""
    for v, t in _AUSWAHL[name]:
        if v == wert:
            return t
    raise ValueError(f"{name}: {wert!r} steht nicht in der Auswahlliste")


def nach_regeln(w: dict) -> dict:
    """Palettenwerte (Klartext) → Werte der Regeln. Ein Geländer aus einer
    früheren Fassung speichert noch den Wert selbst (0, "auto", "gel14") –
    der wird auch erkannt; erst Unbekanntes wird der erste Eintrag."""
    aus = dict(w)
    for name, paare in _AUSWAHL.items():
        if name in aus:
            x = aus[name]
            aus[name] = next((v for v, t in paare if t == x),
                             next((v for v, t in paare if v == x or str(v) == str(x)), paare[0][0]))
    return aus


def nach_palette(w: dict) -> dict:
    """Werte der Regeln → Palettenwerte (Klartext)"""
    return {name: (text(name, wert) if name in _AUSWAHL else wert) for name, wert in w.items()}
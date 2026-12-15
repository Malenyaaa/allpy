"""Palette ↔ Felder der Kappe, ohne Allplan.

Jedes Feld aus Gely (regeln/felder.py) steht in der Palette als F_<id>, jedes Maß
des Blatts (in Gely „p_<Name>“, je Typ andere) als M_<Name>; welche zu sehen sind,
rechnet sichtbar() wie in Gely. Nicht in der Palette sind die Felder der Lage, die
Allplan aus der Linie nimmt (OHNE). Zahlen sind Text wie in Gely: leer ist nicht 0,
Komma oder Punkt gehen. Auswahllisten speichern den Klartext, hier wird er in den
Wert der Regeln übersetzt und zurück.

Wie in Gely setzt jede Regel ihren Wert ein, solange das Feld nicht eigen ist;
welche Felder eigen sind, steht versteckt in Eigen. Die .pyp fragt für die
Sichtbarkeit Sicht ab (Felder als ;id;, Gruppen als ;G:name;).
"""
from __future__ import annotations

import re

from .regeln.felder import (F, STATISCH, eigen_nach_eingabe, feld, masse_jetzt, regeln_anwenden, sichtbar as sichtbar_gely)
from .regeln.rechnung import kopplung
from .regeln.typen import kurz_name, masse_von, typen, typ_von
from .regeln.zahlen import NB, endlich, fmt, m, mm

# Eingabearten der Linie (wie beim Geländer, der Lärmschutzwand und der Treppe)
EINGABEN = ("Linie zeichnen", "Polylinie zeichnen", "Element anklicken")

# Kein „|“ in einem Parameterwert: Allplan stürzt sonst beim Aufbau der Palette ab (ohne Meldung). Sicht und
# Eigen trennen mit „;“, die Listen der Auswahlen (Meldungen, TypListe) mit „¦“ (die .pyp macht daraus Allplans
# „|“); Texte, die in einen Wert gehen, tragen keins von beiden.
TRENNER = ";"
LISTE = "\u00a6"


def ohne_strich(text) -> str:
    """Ein Text für einen Parameterwert: „|“ und „¦“ werden „/“"""
    return str(text).replace("|", "/").replace(LISTE, "/")

# Felder der Lage, die Allplan aus der Linie nimmt: die Linie ist die Achse, Station 0 bis zu ihrem Ende,
# Abstand 0, die Höhe aus der Linie (kein Quergefälle)
OHNE = {"achse", "von", "bis", "abstand", "qg"}


def _alle_masse() -> list[str]:
    """Jedes Maß, das bei irgendeinem Typ (mit oder ohne Aufkantung) ein Feld ist, in der Reihenfolge der Typen"""
    aus: list[str] = []
    for t in typen():
        for v in ("", "aufkantung"):
            for x in masse_von(t, v):
                if x["name"] not in aus:
                    aus.append(x["name"])
    return aus


MASSE = _alle_masse()
STATISCH_P = [fid for fid in STATISCH if fid not in OHNE]
i_belag = STATISCH_P.index("belag")
FELDER = STATISCH_P[:i_belag] + ["p_" + n for n in MASSE] + STATISCH_P[i_belag:]

# Bezeichnungen in der Palette: kurz und für sich verständlich (die Palette hat keine Tooltips), höchstens
# LAENGE Zeichen mit Einheit. Die Maße des Blatts mit ihrem Zeichen wie am Blatt.
LAENGE = 30
TEXT = {
    "welt": "Regelwerk", "typ": "Richtzeichnung", "name": "Bezeichnung", "variante": "Ausführung",
    "tausch": "Anordnung der Teile", "hoch": "Höhere Kappe", "belag": "Belagdicke", "pfGel": "Gel.-Pfosten ab Außenk.",
    "pfLsw": "LSW-Pfosten ab Außenk.", "seite": "Außenseite (Gesims)", "bezug": "Die Linie ist", "hv": "Höhe ±0 über der Linie",
    "feld": "Abschnitt höchstens", "stich": "Stich im Bogen höchstens",
}
TEXT_M = {
    "B": "B Kappenbreite", "bg": "bg Gesimsbreite", "hsb": "hsb Bordhöhe über Belag", "dR": "dR Dicke am Rand",
    "hgu": "hgu Gesims unter Kappe", "hue": "hü Anschlusshöhe Überbau", "ue": "ü Gesims unter Kragarm",
    "hoehenversatz": "Höhenversatz der Kappen", "hoehenversatz_gesimse": "Höhenversatz der Kappen", "deckel_dicke": "Deckeldicke",
    "qo": "qo Neigung oben", "qu": "qu Neigung unten", "qo2": "qo2 Neigung oben 2. Kappe", "qu2": "qu2 Neigung unten 2. Kappe",
    "b": "b Mittelstreifenbreite", "s": "s Fugenspalt", "Bh": "Bh Breite je Kappe", "BL": "BL Breite linke Kappe",
    "BR": "BR Breite rechte Kappe", "bn": "b nutzbare Breite", "b_aussen_gelaender": "Außenkante bis Geländer",
    "W": "W Breite des Wegs", "bSE": "Breite Schutzeinrichtung", "b_SE_bis_bezugslinie": "Schutzeinr. bis Bezugsl.",
    "dK": "dK Dicke an Innenkante", "bA": "Breite der Aufkantung", "hA": "Höhe der Aufkantung", "zK": "Kote OK Kappe",
    "hBr": "Brüstungshöhe", "bBr": "Brüstungsbreite", "ok_aussenkante": "OK Außenkante", "uk_gesims": "UK Gesims",
    "uk_kappe_kragarmende": "UK Kappe am Kragarmende", "uk_kappe_innen": "UK Kappe innen", "ok_sbb": "OK Schotterbegr.balken",
    "ok_kappe_innen": "OK Kappe innen", "trogsohle": "Trogsohle", "gesims_breite": "Gesimsbreite", "ok_deckel": "OK Deckel",
}
# Klartexte der Auswahl, wo Gelys Text in Allplan nicht stimmt oder zu lang ist
OPTIONEN = {
    "welt": {"strasse": "Straße (RiZ-ING)", "bahn": "Bahn (Ril 804)"},
    "seite": {"links": "links der Linie", "rechts": "rechts der Linie"},
    "bezug": {"innen": "Bezugslinie bzw. Innenkante", "aussen": "Außenkante des Gesimses"},
}


def name(fid: str) -> str:
    """Name des Parameters: F_<id>, die Maße M_<Name> (mit Großbuchstaben _G, damit b und B verschieden bleiben,
    auch wo Allplan Groß und klein nicht trennt)"""
    if fid.startswith("p_"):
        n = fid[2:]
        return "M_" + n + ("_G" if any(c.isupper() for c in n) else "")
    return "F_" + fid


_VON_NAME = {name(fid): fid for fid in FELDER}


def fid_von(pname: str) -> str | None:
    return _VON_NAME.get(pname)


def beschriftung(fid: str) -> str:
    d = feld(fid)
    t = TEXT_M.get(fid[2:], d["label"]) if fid.startswith("p_") else TEXT.get(fid, d["label"])
    return f"{t} [{d['einheit']}]" if d["einheit"] and d["art"] == "zahl" else t


# Was eine Meldung betrifft, wenn das Feld in Allplan die Linie ist
FELD_LINIE = {"achse": "die Linie", "von": "die Linie", "bis": "die Linie (Länge)", "abstand": "die Linie", "qg": "die Linie"}


def betrifft(fid: str) -> str:
    if fid in FELDER:
        return beschriftung(fid)
    return FELD_LINIE.get(fid, "")


def ist_auswahl(fid: str) -> bool:
    return feld(fid)["art"] in ("wahl", "liste")


def auswahl(fid: str) -> list[tuple[str, str]]:
    """[(Wert der Regeln, Klartext), ...]; Wahlfelder können wie in Gely ungewählt sein"""
    if fid == "typ":
        return [(t["id"], kurz_name(t)) for t in typen()]
    eigene = OPTIONEN.get(fid, {})
    paare = [(str(w), eigene.get(w, str(t))) for w, t in F[fid]["optionen"]]
    if fid != "welt":
        paare.insert(0, ("", "– wählen –"))
    return paare


def typ_liste(werte: dict) -> list[str]:
    """Die Richtzeichnungen der gewählten Welt (Klartexte)"""
    welt = werte.get("welt") or "strasse"
    return [kurz_name(t) for t in typen() if t["welt"] == welt]


# ---------------------------------------------------------------- Werte

def nach_werten(palette: dict) -> dict:
    """Palettenwerte (Name → Wert) → Feldwerte wie in Gely (Text, Zahlen mit Punkt)"""
    aus = {fid: "" for fid in STATISCH}
    for fid in FELDER:
        v = palette.get(name(fid))
        v = "" if v is None else str(v)
        if ist_auswahl(fid):
            paare = auswahl(fid)
            aus[fid] = next((w for w, t in paare if t == v), next((w for w, _ in paare if w == v), paare[0][0]))
        elif feld(fid)["art"] == "zahl":
            aus[fid] = v.strip().replace(",", ".", 1)
        else:
            aus[fid] = v.strip()
    return aus


def nach_palette(werte: dict) -> dict:
    aus = {}
    for fid in FELDER:
        w = werte.get(fid, "")
        if ist_auswahl(fid):
            aus[name(fid)] = next((t for v, t in auswahl(fid) if v == w), auswahl(fid)[0][1])
        elif feld(fid)["art"] == "zahl":
            aus[name(fid)] = str(w).replace(".", ",")
        else:
            aus[name(fid)] = ohne_strich(w)            # auch eine Eingabe nie mit „|“ (siehe TRENNER)
    return aus


def eigen_lesen(text: str) -> set:
    """Eigen lesen; ältere Kappen trennen noch mit „|“"""
    return {x for x in str(text or "").replace("|", TRENNER).split(TRENNER) if x in F or x.startswith("p_")}


def eigen_text(eigen: set) -> str:
    return TRENNER.join(sorted(eigen))


def eingabe(fid: str, werte: dict, eigen: set, ctx: dict):
    """Ein Feld wurde geändert (der neue Wert steht schon in werte): eigen nach der Eingabe wie in Gely, dann
    alle Regeln einmal"""
    reg = regeln_anwenden(dict(werte), set(eigen), ctx)
    eigen_nach_eingabe(fid, werte, eigen, reg)
    regeln_anwenden(werte, eigen, ctx)


def anfang(werte: dict, eigen: set, ctx: dict):
    regeln_anwenden(werte, eigen, ctx)


# ---------------------------------------------------------------- Sichtbarkeit und Gruppen

def sichtbar(fid: str, werte: dict) -> bool:
    """Wie sichtbar() in Gely; ein Maß nur, wenn der gewählte Typ es hat"""
    if fid not in FELDER:
        return False
    if fid.startswith("p_"):
        return any(x["name"] == fid[2:] for x in masse_jetzt(werte))
    if fid == "seite":                         # an der Mittelkappe liegt die Fuge auf der Linie: keine Seite
        t = typ_von(werte.get("typ", ""))
        return bool(t and t["teile"] and t["lage"] == "aussen")
    if fid in ("hv", "feld", "stich"):
        t = typ_von(werte.get("typ", ""))
        return bool(t and t["teile"])
    return sichtbar_gely(fid, werte)


GRUPPEN = [
    ("kappe", "Kappe", ["welt", "typ", "variante", "tausch", "hoch", "name"], False),
    ("linie", "Linie und Höhe", ["bezug", "seite", "hv"], False),
    ("masse", "Maße des Blatts", ["p_" + n for n in MASSE], False),
    ("pfosten", "Belag und Pfostenachsen", ["belag", "pfGel", "pfLsw"], False),
    ("teilung", "Teilung des Körpers", ["feld", "stich"], True),
]

# Text-Zeilen mit Werten aus der Rechnung: (Parameter, Beschriftung)
INFO_LINIE = [("InfoLinie", "Die Linie liegt an"), ("InfoHoehe", "Höhe Linie + ±0 ist")]
INFO_KOPPLUNG = [("InfoGelY", "Geländerpfosten ab Außenk."), ("InfoGelW", "Geländerpfosten ab Linie"),
                 ("InfoGelZ", "OK Kappe dort über Linie"), ("InfoLswY", "LSW-Pfosten ab Außenk."),
                 ("InfoLswW", "LSW-Pfosten ab Linie"), ("InfoLswZ", "OK Kappe dort über Linie"), ("InfoHue", "hü für LSW (LS 1 Blatt 4)")]
INFO_MENGEN = [("InfoQ", "Querschnittsfläche"), ("InfoL", "Länge an der Linie"), ("InfoLa", "Länge an der Außenkante"),
               ("InfoV", "Betonvolumen"), ("InfoS", "Schalungsfläche"), ("InfoN", "Abschnitte des Körpers")]
INFO = INFO_LINIE + INFO_KOPPLUNG + INFO_MENGEN


def sicht_text(werte: dict) -> str:
    """Die sichtbaren Felder und Gruppen als ;id;…;G:gruppe;… für die Bedingungen der .pyp"""
    felder = [fid for fid in FELDER if sichtbar(fid, werte)]
    gruppen = ["G:" + g for g, _, liste, _ in GRUPPEN if any(f in felder for f in liste)]
    return TRENNER + TRENNER.join(felder + gruppen) + TRENNER


def sicht_bedingung(fid: str) -> str:
    """Bedingung der .pyp für ein Feld (fid) oder eine Gruppe („G:name“)"""
    return f"'{TRENNER}{fid}{TRENNER}' in Sicht"


def _linie_ist(t: dict | None, werte: dict) -> tuple[str, str]:
    if not t or not t["teile"]:
        return "", ""
    if t["lage"] == "mitte":
        an = "der Fugenmitte"
    elif werte.get("bezug") == "aussen":
        an = "der Außenkante (Gesims)"
    elif t["welt"] == "bahn":
        an = "der Innenkante des SBB"
    elif t["zBezug"] == "okKappe":
        an = "der Innenkante der Kappe"
    elif any("hsb/5" in str(c) for x in t["teile"] for p in x["punkte"] for c in p):
        an = "der Bezugslinie (Fuß Bord)"
    else:
        an = "der Bezugslinie (Kappenrand)"
    hoehe = ("SO (Schienenoberkante)" if t["zBezug"] == "so" else "OK Kappe an der Innenkante" if t["zBezug"] == "okKappe"
             else "OK Belag am Kappenrand")
    return an, hoehe


def _vorzeichen(v: float, nk: int = 3) -> str:
    return ("+" if v >= 0 else "") + fmt(v, nk) + NB + "m"


def info_texte(r: dict | None, werte: dict) -> dict:
    """Die Text-Zeilen der Palette: was die Linie ist, die Werte für ein Geländer bzw. eine LSW auf der Kappe,
    die Mengen. Leer, wo es nichts zu sagen gibt (die Zeile ist dann unsichtbar)."""
    aus = {n: "" for n, _ in INFO}
    t = typ_von(werte.get("typ", ""))
    an, hoehe = _linie_ist(t, werte)
    aus["InfoLinie"], aus["InfoHoehe"] = ohne_strich(an), ohne_strich(hoehe)
    if not r or not r.get("gueltig") or not r.get("teile"):
        return aus
    for art, k in (("gel", "Gel"), ("lsw", "Lsw")):
        if not sichtbar("pfGel" if art == "gel" else "pfLsw", werte):
            continue
        kp = kopplung(r, art)
        if not kp:
            continue
        aus[f"Info{k}Y"] = mm(kp["y"])
        aus[f"Info{k}W"] = f"{fmt(abs(kp['w']), 3)}{NB}m {kp['seite']}" if kp["w"] else "auf der Linie"
        aus[f"Info{k}Z"] = _vorzeichen(kp["dz"]) if kp["auf"] else "nicht auf der Kappe"
    hue = r["E"]["p"].get("hue")
    if t and "lsw" in t["traegt"] and endlich(hue):
        aus["InfoHue"] = mm(hue)
    aus["InfoQ"] = fmt(r["A"], 4) + NB + "m²"
    aus["InfoL"] = m(r["L"], 3)
    aus["InfoLa"] = m(r["teile"][0]["Laussen"], 3)
    # Reicht eine Gehrung über den Nachbarschnitt, steht kein Volumen da (wie in Gely)
    ng = r.get("nichtGebaut")
    aus["InfoV"] = "nicht gebaut (Gehrung zu weit)" if ng else fmt(r["V"], 3) + NB + "m³"
    aus["InfoS"] = ("nicht gebaut (Gehrung zu weit)" if ng and t and t["welt"] == "strasse" else
                    fmt(r["schalung"], 2) + NB + "m²" if endlich(r["schalung"]) else "")
    aus["InfoN"] = str(len(r["abschnitte"]))
    return {n: ohne_strich(z) for n, z in aus.items()}


# ---------------------------------------------------------------- Prüfung (wie bei der Lärmschutzwand)

MELDUNG_BREITE = 52
ZEILE_BREITE = 34
TITEL_ZEILEN, TEXT_ZEILEN, QUELLE_ZEILEN = 5, 24, 6
TITEL = [f"PruefK{i + 1}" for i in range(TITEL_ZEILEN)]
TEXTE = [f"PruefT{i + 1}" for i in range(TEXT_ZEILEN)]
QUELLEN = [f"PruefQ{i + 1}" for i in range(QUELLE_ZEILEN)]
PRUEF_TEXTE = TITEL + TEXTE + QUELLEN + ["PruefFeld"]
_FEHLT = re.compile(r"(fehlt|fehlen|noch nicht gewählt|eintragen)$")


def kuerzen(text: str, breite: int) -> str:
    """Auf breite Zeichen, mit „…“; das schmale geschützte Leerzeichen vor Einheiten bleibt"""
    text = " ".join(w for w in re.split(r"[ \t\n]+", str(text)) if w)
    return text if len(text) <= breite else text[:breite - 1].rstrip() + "…"


def umbrechen(text: str, breite: int, zeilen: int) -> list[str]:
    """Text in höchstens zeilen Zeilen zu höchstens breite Zeichen, an Leerzeichen (das schmale geschützte Leerzeichen
    vor Einheiten bricht nicht); was nicht mehr passt, endet mit „…“. Immer genau zeilen Einträge."""
    aus, zeile = [], ""
    for w in re.split(r"[ \t\n]+", str(text or "").strip()):
        if not w:
            continue
        if len(w) > breite:
            w = w[:breite - 1] + "…"
        neu = f"{zeile} {w}" if zeile else w
        if len(neu) <= breite:
            zeile = neu
        else:
            aus.append(zeile)
            zeile = w
    if zeile:
        aus.append(zeile)
    if len(aus) > zeilen:
        aus = aus[:zeilen]
        letzte = aus[-1]
        aus[-1] = letzte + " …" if len(letzte) + 2 <= breite else letzte[:breite - 1].rstrip() + "…"
    return aus + [""] * (zeilen - len(aus))


def gekuerzt(text: str, breite: int, zeilen: int) -> bool:
    return " ".join(z for z in umbrechen(text, breite, zeilen) if z) != " ".join(re.split(r"[ \t\n]+", str(text or "").strip()))


def pruef_kopf(liste: list[dict] | None) -> str:
    if liste is None:
        return "Die Linie fehlt."
    if not liste:
        return "keine Meldungen"
    n = len(liste)
    k = sum(1 for q in liste if _FEHLT.search(q["titel"]))
    rot = sum(1 for q in liste if q["stufe"] == "rot")
    kopf = f"{n} Meldung" + ("en" if n != 1 else "")
    if rot:
        kopf += f", {rot} rot"
    if k:
        kopf += f", {k} Angabe" + ("n fehlen" if k != 1 else " fehlt")
    return kopf


def meldung_eintraege(liste: list[dict]) -> list[str]:
    stufe = {"rot": "Rot: ", "gelb": "", "hinweis": "Hinweis: "}
    return [kuerzen(f"{i + 1} · " + stufe.get(q["stufe"], "") + ohne_strich(q["titel"]), MELDUNG_BREITE) for i, q in enumerate(liste)]


def meldung_nr(eintrag: str) -> int:
    t = re.match(r"^(\d+) · ", str(eintrag or ""))
    return int(t.group(1)) - 1 if t else -1


def meldung_gekuerzt(q: dict) -> bool:
    return (gekuerzt(q["titel"], ZEILE_BREITE, TITEL_ZEILEN) or gekuerzt(q["text"], ZEILE_BREITE, TEXT_ZEILEN)
            or gekuerzt(q["quelle"], ZEILE_BREITE, QUELLE_ZEILEN))


def meldung_zeilen(q: dict | None) -> dict:
    if not q:
        return {n: "" for n in PRUEF_TEXTE}
    titel = q["titel"] if meldung_eintraege([q])[0].endswith("…") else ""
    text = q["text"] or ("" if q["quelle"] else "ohne weiteren Text")
    aus = dict(zip(TITEL, umbrechen(titel, ZEILE_BREITE, TITEL_ZEILEN)))
    aus.update(zip(TEXTE, umbrechen(text, ZEILE_BREITE, TEXT_ZEILEN)))
    aus.update(zip(QUELLEN, umbrechen(q["quelle"], ZEILE_BREITE, QUELLE_ZEILEN)))
    aus["PruefFeld"] = betrifft(q.get("feld") or "")
    return {n: ohne_strich(z) for n, z in aus.items()}


def pruef_palette(roh: list[dict] | None, gewaehlt: str = "") -> dict:
    liste = roh or []
    eintraege = meldung_eintraege(liste)
    i = meldung_nr(gewaehlt)
    alt = gewaehlt.split(" · ", 1)[1] if " · " in str(gewaehlt) else ""
    if not (0 <= i < len(liste) and eintraege[i] == gewaehlt):
        i = next((j for j, e in enumerate(eintraege) if alt and e.split(" · ", 1)[1] == alt), 0)
    aus = {"PruefKopf": pruef_kopf(roh), "MeldungN": len(liste), "Meldungen": LISTE.join(eintraege), "Meldung": eintraege[i] if eintraege else ""}
    aus.update(meldung_zeilen(liste[i] if liste else None))
    return aus

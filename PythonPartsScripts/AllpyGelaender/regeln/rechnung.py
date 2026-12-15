"""Eingabe und Rechnung – 1:1 aus Gely (rohreWirksam, rechnen, hoeheBereich)
und dem, was die Bedienung beim Umschalten setzt (typWechsel, verankZeigen,
Teilung „Anzahl vorgeben“).

Eingabe trägt dieselben Werte wie das Formular in Gely. Die Feldnamen sind die
IDs der Eingabefelder (L, e1, h, nHand, …), damit sich beides 1:1 zuordnen
lässt; dazu die Werte, die Gely in globalen Variablen hält (werk, typ, holme,
handlauf, teilung, verank, sonder). Gerechnet wird mit dem, was eingetragen
ist – wie in Gely klemmt rechnen() h NICHT in den zulässigen Bereich; das tut
die Bedienung beim Typwechsel (typ_wechsel) und meldet sonst die Prüfung.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field, replace

from .grundlagen import js_round, ohr_masse, stab_teilung, verank_fuss, zahl
from .sonder import felder_lesen, sonder_fuer
from .typen import REGELWERKE, VERANK_KEINE, verank_liste

# Pfosten, Holme, Handlauf der Rohrgeländer: Feld Durchmesser, Feld Wand, Querschnitt, Wort
ROHR_FELDER = [["rohrP", "rohrPw", "qPfosten", "Pfosten"],
               ["rohrHo", "rohrHow", "qHolm", "Holme"],
               ["rohrHl", "rohrHlw", "qHandlauf", "Handlauf"]]


@dataclass
class Eingabe:
    """Alle Eingaben eines Geländers. Vorgabewerte wie im Formular von Gely.
    None bei e1/e2 heißt leer (gerechnet wie 0), bei den Rohrfeldern leer
    (gerechnet mit dem Blattwert)."""
    werk     : int = 0                 # 0 RiZ-ING, 1 DB Ril 804.9060A01
    typ      : int = 0                 # Index in REGELWERKE[werk]["typen"]
    L        : float = 0.0             # Gesamtlänge
    e1       : float | None = 250.0    # Randabstand Anfang bis Pfostenachse
    e2       : float | None = 250.0    # Randabstand Ende
    h        : float = 1000.0          # Geländerhöhe bis Oberkante Handlauf, über der Kappe
    absturz  : float = 0.0             # Absturzhöhe (nur DB: Mindesthöhe)
    holme    : int | None = None       # Anzahl Holme; None: Regel des Typs aus h
    handlauf : str | None = None       # "geteilt", "ungeteilt", "ungeteiltKlein"; None: Vorgabe des Typs
    rahmenUnten: float = 100.0         # Rahmenunterkante über dem Pfostenfuß (Gel 6)
    rohrP    : float | None = 60.3     # Gel 7: Durchmesser/Wand Pfosten, Holme, Handlauf
    rohrPw   : float | None = 2.9
    rohrHo   : float | None = 60.3
    rohrHow  : float | None = 2.9
    rohrHl   : float | None = 60.3
    rohrHlw  : float | None = 2.9
    b        : float = 15.0            # Füllstabbreite in der Ansicht
    ohrL     : float = 0.0             # Geländerohr links, Endpfostenachse bis Außenkante
    ohrR     : float = 0.0
    radiusL  : float = 0.0             # Gel 7: Eckradius innen am Rohr
    radiusR  : float = 0.0
    radiusMin: float | None = 1.5      # Gel 7: Mindestradius als Faktor × Rohr-D (Annahme); None leer
    verank   : str = "keine"           # Kennung der Verankerung (gel12, gel13, gel14, gel7fund, agel30, agel35)
    moertel  : float = 15.0            # Mörtelfuge
    teilung  : str = "auto"            # "auto" aus L rechnen, "hand" Anzahl vorgeben
    nHand    : float = 0.0             # Anzahl Felder bei "hand"
    mHand    : float = 0.0             # Füllstäbe je Feld bei "hand" (0: aus der lichten Weite)
    sonder   : list[dict] = field(default_factory=list)   # Sonderfelder {felder, art, wert}, siehe sonder.py
    ecken    : list[float] = field(default_factory=list)  # Ecken der Bahn (mm ab Anfang), siehe bahn.ecken_aus_bahn
    # A-GEL 1 mit Ausfachung (A-LSW 12): Schalter, dicker Pfosten 70×70×6,3, Ve km/h, Höhe über
    # Gelände m (None: aus der Absturzhöhe), Ausfachungshöhe über OK Fußplatte m, Pfostenachse bis
    # Vorderkante Randkappe mm (None: unbekannt)
    ausfach  : bool = False
    ausDick  : bool = False
    ausVe    : float | None = None
    ausHGel  : float | None = None
    ausHoehe : float | None = None
    ausKante : float | None = None


def typen(e: Eingabe) -> list[dict]:
    return REGELWERKE[e.werk]["typen"]


def typ_von(e: Eingabe) -> dict:
    return typen(e)[e.typ]


def hoehe_bereich(t: dict, absturz: float) -> dict:
    """Zulässige Höhe: hMin (bei der DB aus der Absturzhöhe) und hMax (None: offen)"""
    h_min = t["hRegel"](absturz) if t.get("hRegel") else t["hMin"]
    return {"hMin": h_min, "hMax": t.get("hMax")}


def rohre_wirksam(b: dict, e: Eingabe) -> dict:
    """Gel 7: Kopie des Typs mit den eingetragenen Rohren. Ein Rohr ohne Wand oder
    nicht dicker als zweimal seine Wand gibt es nicht – dann gilt der Blattwert
    für Durchmesser UND Wand, und es steht in fehler."""
    aus = {"t": b, "fehler": [], "abweichend": []}
    if not b.get("rohr"):
        return aus
    t = dict(b)
    for id_d, id_w, q, wort in ROHR_FELDER:
        blatt = b[q]
        ein_d, ein_w = getattr(e, id_d), getattr(e, id_w)
        d = blatt["d"] if ein_d is None else zahl(ein_d)
        wand = blatt["wand"] if ein_w is None else zahl(ein_w)
        wirk = {"d": d, "wand": wand}
        if not (wand > 0) or not (d > 2 * wand):
            aus["fehler"].append({"wort": wort, "d": d, "wand": wand, "blatt": blatt})
            wirk = {"d": blatt["d"], "wand": blatt["wand"]}
        elif abs(d - blatt["d"]) > 1e-9 or abs(wand - blatt["wand"]) > 1e-9:
            aus["abweichend"].append({"wort": wort, "d": d, "wand": wand, "blatt": blatt})
        t[q] = {**blatt, **wirk}
    t["pfosten"] = t["qPfosten"]["d"]
    t["rohr"] = t["qHandlauf"]["d"]
    aus["t"] = t
    return aus


def verank_aktuell(e: Eingabe) -> dict:
    """Die gewählte Verankerung; führt das Regelwerk sie nicht, gilt „keine“"""
    liste = REGELWERKE[e.werk]["verank"] or [VERANK_KEINE]
    return next((v for v in liste if v["id"] == e.verank), liste[0])


def ausfach_lesen(t: dict, e: Eingabe) -> dict:
    """ausfachLesen in Gely: Schalter und Felder der Ausfachung (A-GEL 1); None heißt nicht
    eingetragen (die Prüfung sagt dann, was fehlt) – leer und 0 gleich, wie in der Palette,
    wo ein Feld nicht leer sein kann (Ve 0, Abstand 0 oder Höhe 0 gibt es nicht). Die Höhe über
    Gelände nimmt ohne eigenen Wert die Absturzhöhe."""
    an = bool(t.get("ausfachung")) and bool(e.ausfach)
    absturz = zahl(e.absturz)
    wert = lambda v: None if v is None or not zahl(v) > 0 else zahl(v)   # noqa: E731
    h_gel = wert(e.ausHGel)
    return {"an": an, "dick": an and bool(e.ausDick), "ve": wert(e.ausVe), "hGel": h_gel,
            "hAus": wert(e.ausHoehe), "kante": wert(e.ausKante),
            "hGelAusAbsturz": h_gel is None and absturz > 0,
            "hGelWirk": h_gel if h_gel is not None else (absturz / 1000 if absturz > 0 else None)}



def rechnen(e: Eingabe) -> dict:
    """Teilung, Felder, Füllstäbe, Verankerung und Geländerohr – rechnen() in Gely"""
    t_blatt = typ_von(e)
    rw = rohre_wirksam(t_blatt, e)
    t = rw["t"]
    ausfach = ausfach_lesen(t, e)
    if ausfach["dick"]:
        t = {**t, "qPfosten": {**t["qPfosten"], **t["ausfachung"]["dick"]}}
    L, e1, e2, h, b = zahl(e.L), zahl(e.e1), zahl(e.e2), zahl(e.h), zahl(e.b)
    netto = L - e1 - e2
    r = {"t": t, "tBlatt": t_blatt, "rohrFehler": rw["fehler"], "rohrAbweichend": rw["abweichend"],
         "L": L, "e1": e1, "e2": e2, "h": h, "b": b, "netto": netto,
         "e1Leer": e.e1 is None, "e2Leer": e.e2 is None,
         "absturz": zahl(e.absturz),
         "ohrL": max(0, zahl(e.ohrL)), "ohrR": max(0, zahl(e.ohrR)),
         "radiusL": max(0, zahl(e.radiusL)), "radiusR": max(0, zahl(e.radiusR)),
         "gueltig": L > 0 and netto > 0,
         # in Gely globale Variablen, hier am Ergebnis
         "typen": typen(e), "hlArt": _hl_wirksam(e, t),
         "rahmenUnten": zahl(e.rahmenUnten)}

    # Eckradius innen eingegeben, gerechnet auf der Rohrachse
    def achs_r(ein: float) -> float:
        return ein + t["rohr"] / 2 if ein > 0 and t.get("rohr") else 0

    r["radiusAchseL"] = achs_r(r["radiusL"])
    r["radiusAchseR"] = achs_r(r["radiusR"])
    # Mindestradius: Faktor × Rohr-D auf der Rohrachse (Annahme, Vorgabe 1,5); 0 prüft nicht
    r["radiusMinFaktor"] = max(0, zahl(e.radiusMin)) if t.get("bogen") else 0
    r["ausfach"] = ausfach

    # Verankerung: hebt nur den Pfostenfuß
    r["verank"] = verank_aktuell(e)
    m = r["verank"].get("moertel")
    r["moertel"] = max(m["min"], js_round(zahl(e.moertel))) if m else 0
    r["fuss"] = verank_fuss(r["verank"], r["moertel"])

    # Sonderfelder lesen – Kopien, die Eingabe bleibt unberührt
    sonder = [{"felder": s.get("felder"), "art": s.get("art"), "wert": s.get("wert")} for s in e.sonder]
    for s in sonder:
        s["gelesen"] = felder_lesen(s["felder"])
        s["wirksam"] = []
        s["ausserhalb"] = []
    r["sonder"] = sonder

    if r["gueltig"]:
        # 1. Anzahl der Felder – gerechnet oder vorgegeben. An jeder Ecke der Bahn
        # steht ein Pfosten, jeder gerade Lauf wird für sich geteilt; eine
        # vorgegebene Feldzahl verteilt sich auf die Läufe (je mindestens 1)
        r["handTeilung"] = e.teilung == "hand"
        n_wunsch = js_round(zahl(e.nHand))
        # Eine Ecke näher als eine Pfostenbreite am Endpfosten oder an der vorigen Ecke zählt nicht
        abst = max(1, t.get("pfosten") or 0)
        r["ecken"] = []
        for k in e.ecken or []:
            if k - (r["ecken"][-1] if r["ecken"] else e1) >= abst and L - e2 - k >= abst:
                r["ecken"].append(k)
        r["laeufe"] = None
        if r["ecken"]:
            g = [e1, *r["ecken"], L - e2]
            lauf = [{"von": g[j], "bis": g[j + 1], "l": g[j + 1] - g[j]} for j in range(len(g) - 1)]
            for x in lauf:
                x["n"] = max(1, math.ceil(x["l"] / t["aMax"]))
            r["nAuto"] = sum(x["n"] for x in lauf)
            if r["handTeilung"] and n_wunsch >= 1:
                for x in lauf:
                    x["n"] = 1
                for _ in range(n_wunsch - len(lauf)):
                    w = 0
                    for j in range(1, len(lauf)):
                        if lauf[j]["l"] / lauf[j]["n"] > lauf[w]["l"] / lauf[w]["n"]:
                            w = j
                    lauf[w]["n"] += 1
            r["laeufe"] = lauf
            r["nWunsch"] = n_wunsch
            r["n"] = sum(x["n"] for x in lauf)
        else:
            r["nAuto"] = max(1, math.ceil(netto / t["aMax"]))
            r["n"] = n_wunsch if r["handTeilung"] and n_wunsch >= 1 else r["nAuto"]
        r["pfosten"] = r["n"] + 1

        # 1b. Welche Felder ein Eintrag trifft; Nummern jenseits der Feldzahl wirken nicht
        for s in sonder:
            s["wirksam"] = [n for n in s["gelesen"]["nummern"] if n <= r["n"]]
            s["ausserhalb"] = [n for n in s["gelesen"]["nummern"] if n > r["n"]]
        r["sonderKonflikte"] = []

        # 2. Felder eigener Länge vorweg, der Rest teilt sich gleichmäßig (erster Eintrag je Feld)
        eigen, gesehen = {}, set()
        for s in sonder:
            if s["art"] != "laenge":
                continue
            for n in s["wirksam"]:
                if n in gesehen:
                    continue
                gesehen.add(n)
                if _num(s["wert"]) > 0:
                    eigen[n] = _num(s["wert"])
        eigen_summe = 0
        for v in eigen.values():
            eigen_summe += v
        frei = r["n"] - len(eigen)
        r["aRest"] = (netto - eigen_summe) / frei if frei > 0 else 0
        r["a"] = r["aRest"] if frei > 0 else netto / r["n"]
        r["eigenZahl"] = len(eigen)

        # 3. Achsen und Felder; ohne eigene Längen e1 + i·a (bitgleich wie in Gely)
        r["achsen"] = [e1]
        r["felder"] = []
        if r["laeufe"]:
            # Je Lauf: eigene Längen vorweg, der Rest teilt sich; das letzte Feld endet an der Ecke
            # aRest: engster Lauf (≤ 0, wenn eigene Längen ihn füllen); schlussLauf: der Lauf,
            # dessen eigene Längen am weitesten an seiner Ecke vorbeigehen
            i, a_groesst, a_eng = 0, 0.0, None
            r["schlussLauf"] = None
            for x in r["laeufe"]:
                eigen_l, eigen_n = 0, 0
                for k in range(i + 1, i + x["n"] + 1):
                    if k in eigen:
                        eigen_l += eigen[k]
                        eigen_n += 1
                x["a"] = (x["l"] - eigen_l) / (x["n"] - eigen_n) if x["n"] > eigen_n else 0
                if x["n"] > eigen_n:
                    a_groesst = max(a_groesst, x["a"])
                    a_eng = x["a"] if a_eng is None else min(a_eng, x["a"])
                elif abs(x["von"] + eigen_l - x["bis"]) > abs(r["schlussLauf"]["d"] if r["schlussLauf"] else 0):
                    r["schlussLauf"] = {"d": x["von"] + eigen_l - x["bis"], "ecke": x["bis"], "soll": x["l"]}
                for k in range(1, x["n"] + 1):
                    i += 1
                    von = r["achsen"][i - 1]
                    bis = (x["bis"] if k == x["n"] else x["von"] + k * x["a"] if eigen_n == 0
                           else von + (eigen[i] if i in eigen else x["a"]))
                    r["achsen"].append(bis)
                    r["felder"].append({"i": i, "von": von, "bis": bis, "laenge": bis - von,
                                        "sonder": sonder_fuer(sonder, i, r["sonderKonflikte"])})
            r["a"] = a_groesst if a_groesst > 0 else netto / r["n"]
            r["aRest"] = 0 if a_eng is None else a_eng
        for i in (range(1, r["n"] + 1) if not r["laeufe"] else ()):
            von = r["achsen"][i - 1]
            bis = e1 + i * r["a"] if not eigen else von + (eigen[i] if i in eigen else r["aRest"])
            r["achsen"].append(bis)
            r["felder"].append({"i": i, "von": von, "bis": bis, "laenge": bis - von,
                                "sonder": sonder_fuer(sonder, i, r["sonderKonflikte"])})
        r["aKleinst"] = min(f["laenge"] for f in r["felder"])
        r["aGroesst"] = max(f["laenge"] for f in r["felder"])
        r["schluss"] = (r["schlussLauf"]["d"] if r.get("schlussLauf")
                        else r["achsen"][r["n"]] - (L - e2))
        r["lFW"] = r["a"] - t["pfosten"]
        r["holme"] = _holm_zahl(e, t) if t.get("holme") else 0

        # 4. Füllstäbe
        if t.get("fuell") and b > 0:
            r["durchlaufend"] = t.get("stabModus") == "durch"
            m_fest = js_round(zahl(e.mHand)) if r["handTeilung"] else 0
            if r["durchlaufend"]:
                # Gel 5: an beiden Enden ein Randstab aus Holmprofil, Stäbe laufen durch
                r["feldAnfang"] = t["randstab"] + t["randstabBreite"]
                r["stabFeld"] = r["L"] - 2 * r["feldAnfang"]
                s = stab_teilung(t, r["stabFeld"], b, m_fest)
                if s:
                    r["m"], r["w"], r["achs"], r["mGes"] = s["m"], s["w"], s["achs"], s["m"]
            else:
                ges = 0
                for f in r["felder"]:
                    if f["sonder"] and f["sonder"].get("leer") is not None:
                        f["stab"] = None
                        continue
                    f["stab"] = stab_teilung(t, f["laenge"] - t["pfosten"], b, m_fest)
                    if f["stab"]:
                        ges += f["stab"]["m"]
                regel = next((f for f in r["felder"] if f.get("stab") and not (f["sonder"] and f["sonder"].get("laenge"))),
                             None) or next((f for f in r["felder"] if f.get("stab")), None)
                if regel:
                    r["m"], r["w"], r["achs"] = regel["stab"]["m"], regel["stab"]["w"], regel["stab"]["achs"]
                r["stabFeld"] = r["lFW"]
                r["mGes"] = ges
                r["wGroesst"] = max([f["stab"]["w"] for f in r["felder"] if f.get("stab")] + [0])

        # 5. Geländerohr
        r["ohrM"] = ohr_masse(r)
    return r


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return math.nan


def _hl_vorgabe(t: dict) -> str | None:
    return t["handlauf"]["art"] if t.get("handlauf") else None


def handlauf_erlaubt(t: dict, art: str | None) -> bool:
    """Wie die Handlaufknöpfe in Gely: nur, was der Typ anbietet; bei Typen mit
    geteiltem Handlauf (Gel 3, 4, 6) sind die ungeteilten gesperrt."""
    hl = t.get("handlauf")
    if not hl or not any(w[0] == art for w in hl["wahl"]):
        return False
    return hl["art"] != "geteilt" or art == "geteilt"


def holme_erlaubt(t: dict, k: int | None) -> bool:
    """Wie die Holmknöpfe in Gely: nur die Zahlen, die der Typ anbietet"""
    return bool(t.get("holme")) and k in t["holme"]["wahl"]


def _hl_wirksam(e: Eingabe, t: dict) -> str | None:
    return e.handlauf if handlauf_erlaubt(t, e.handlauf) else _hl_vorgabe(t)


def _holm_zahl(e: Eingabe, t: dict) -> int:
    return e.holme if holme_erlaubt(t, e.holme) else t["holme"]["regel"](zahl(e.h))


# ---------------------------------------------------------------- Bedienung
# Was Gely beim Umschalten in die Felder schreibt. Für eine Palette, die sich wie
# Gely verhalten soll, und für die Vergleichsprüfung.

def verank_zeigen(e: Eingabe) -> Eingabe:
    """verankZeigen: unpassende Verankerung auf „keine“, zu dünne Mörtelfuge auf die Vorgabe"""
    t = typ_von(e)
    liste = verank_liste(e.werk, t)
    if not any(v["id"] == e.verank for v in liste):
        e = replace(e, verank="keine")
    v = verank_aktuell(e)
    if v.get("moertel") and zahl(e.moertel) < v["moertel"]["min"]:
        e = replace(e, moertel=v["moertel"]["vorgabe"])
    return e


def typ_wechsel(e: Eingabe, typ: int | None = None) -> Eingabe:
    """typWechsel: b auf den Regelwert, h in den zulässigen Bereich (Mindesthöhe
    aus der Absturzhöhe), Holmzahl nach der Regel, Handlauf, Rahmenunterkante,
    Eckradien und Rohre auf die Vorgaben. Bei einem echten Wechsel (anderer
    Index als e.typ oder typ=None) außerdem Sonderfelder leer, Eckradien und
    Rohre auf das Blatt und der eigene Fuß vorgewählt."""
    wechsel = typ is None or typ != e.typ
    if typ is not None:
        e = replace(e, typ=typ)
    if wechsel:
        e = replace(e, sonder=[])
    t = typ_von(e)
    if t.get("bStd"):
        e = replace(e, b=t["bStd"])
    hb = hoehe_bereich(t, zahl(e.absturz))
    h_ist = max(zahl(e.h), hb["hMin"])
    e = replace(e, h=h_ist if hb["hMax"] is None else min(h_ist, hb["hMax"]))
    e = replace(e, holme=t["holme"]["regel"](zahl(e.h)) if t.get("holme") else 0, handlauf=_hl_vorgabe(t))
    g = t.get("gitter")
    if g:
        frei = g["untenMin"] != g["untenMax"]
        ist = zahl(e.rahmenUnten)
        if not frei or ist < g["untenMin"] or ist > g["untenMax"]:
            e = replace(e, rahmenUnten=g["unten"])
    if t.get("bogen"):
        if wechsel or not (zahl(e.radiusL) > 0):
            e = replace(e, radiusL=t["bogen"])
        if wechsel or not (zahl(e.radiusR) > 0):
            e = replace(e, radiusR=t["bogen"])
    if t.get("radiusMin") and (wechsel or e.radiusMin is None):
        e = replace(e, radiusMin=t["radiusMin"])
    if t.get("rohr"):
        for id_d, id_w, q, _ in ROHR_FELDER:
            if wechsel or getattr(e, id_d) is None:
                e = replace(e, **{id_d: t[q]["d"]})
            if wechsel or getattr(e, id_w) is None:
                e = replace(e, **{id_w: t[q]["wand"]})
    if wechsel and t.get("eigenerFuss"):
        e = replace(e, verank=t["eigenerFuss"])
    return verank_zeigen(e)


def werk_wechsel(e: Eingabe, werk: int) -> Eingabe:
    """werkWechsel: Verankerung zurück, Typindex bleibt (höchstens der letzte),
    Sonderfelder leer, dann typWechsel auf denselben Index (kein Wechsel)"""
    if werk == e.werk:
        return e
    e = replace(e, werk=werk, verank="keine", sonder=[], typ=min(e.typ, len(REGELWERKE[werk]["typen"]) - 1))
    t = typ_von(e)
    if t.get("eigenerFuss"):
        e = replace(e, verank=t["eigenerFuss"])
    return typ_wechsel(e, e.typ)

def verank_waehlen(e: Eingabe, verank: str) -> Eingabe:
    """Auswahl der Verankerung, wie die Liste in Gely"""
    return verank_zeigen(replace(e, verank=verank))


def moertel_setzen(e: Eingabe, moertel: float) -> Eingabe:
    return verank_zeigen(replace(e, moertel=moertel))


def teilung_waehlen(e: Eingabe, modus: str) -> Eingabe:
    """Umschalten auf „Anzahl vorgeben“ startet mit der gerechneten Feldzahl"""
    e = replace(e, teilung=modus)
    if modus == "hand" and not (zahl(e.nHand) >= 1):
        r = rechnen(replace(e, teilung="auto"))
        if r.get("nAuto"):
            e = replace(e, nHand=r["nAuto"])
    return e


def kopie(e: Eingabe) -> Eingabe:
    return copy.deepcopy(e)

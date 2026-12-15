"""Die Felder der Kappe und ihre Regelwerte – aus Gely (kappe.js: F, REGELN,
regelMass, pfostenRegel, regelnAnwenden, eigenSetzen, abweichungen, sichtbar),
ohne Allplan.

Werte stehen wie in Gely als Text (Zahlen mit Punkt, Neigungen in %); eingaben()
macht daraus die Eingabe E (Zahlen als float, leer = nan, die Maße des Blatts unter
E["p"], Neigungen als m/m). Grundsatz wie in Gely: jede Zahl ist ein Feld. Nennt das
Blatt einen Wert, wird er eingesetzt, solange das Feld nicht eigen ist; wer genau den
Regelwert eingibt, bleibt bei der Regel. Die Maße des gewählten Typs heißen wie in
Gely „p_<Name>“.

Die Lage kommt im PythonPart aus der Linie in Allplan: die Felder Achse, Station
von/bis, Abstand und Quergefälle stehen hier, damit die Reihenfolge der Regeln
dieselbe bleibt; gesetzt werden sie aus der Linie (lage_setzen). Die Palette zeigt
sie nicht. „Bezugshöhe“ heißt in Allplan „±0 über der Linie“ und hat die Vorgabe 0.
"""
from __future__ import annotations

from .typen import (deutsch, formel_text, formel_von, fundstelle, ist_gefaelle, mass_label, masse_von, typ_von,
                    versatz_name)
from .zahlen import NAN, NB, endlich, fixiert, fmt, js_str, zahl_von

EPS = 1e-9


def _f(art, label, einheit="", optionen=None, **mehr):
    d = {"art": art, "label": label, "einheit": einheit, "optionen": optionen or []}
    d.update(mehr)
    return d


# Die festen Felder in Gelys Reihenfolge (STATISCH)
F = {
    "welt": _f("wahl", "Welt", optionen=[("strasse", "Straße"), ("bahn", "Bahn")]),
    "typ": _f("liste", "Typ"),
    "name": _f("text", "Bezeichnung"),
    "variante": _f("wahl", "Ausführung", optionen=[("regel", "Regel"), ("aufkantung", "mit Aufkantung")]),
    "tausch": _f("wahl", "Anordnung der Teile", optionen=[("blatt", "wie im Katalog"), ("getauscht", "getauscht")]),
    "hoch": _f("wahl", "Höhere Kappe", optionen=[("links", "links der Fuge"), ("rechts", "rechts der Fuge")]),
    "belag": _f("zahl", "Belagdicke", "mm"),
    "pfGel": _f("zahl", "Pfostenachse Geländer ab Außenkante", "mm"),
    "pfLsw": _f("zahl", "Pfostenachse Lärmschutzwand ab Außenkante", "mm"),
    "achse": _f("liste", "Achse", frei=True),
    "seite": _f("wahl", "Seite der Achse", optionen=[("links", "links"), ("rechts", "rechts")]),
    "von": _f("zahl", "Station von", "m", frei=True),
    "bis": _f("zahl", "Station bis", "m", frei=True),
    "bezug": _f("wahl", "Bezugspunkt quer", optionen=[("innen", "Bezugslinie"), ("aussen", "Außenkante")]),
    "abstand": _f("zahl", "Abstand zur Achse", "m"),
    # Im PythonPart die Höhe von ±0 über der Linie; Vorgabe 0, darum frei (keine Abweichung vom Regelwert)
    "hv": _f("zahl", "Bezugshöhe über der Gradiente", "m", frei=True),
    "qg": _f("wahl", "Quergefälle", optionen=[("nein", "ohne"), ("ja", "aus der Trasse")]),
    "feld": _f("zahl", "Abschnitt höchstens", "m", frei=True),
    "stich": _f("zahl", "Stichmaß im Bogen höchstens", "mm", frei=True),
}
STATISCH = list(F)
WAHL_FREI = ["welt", "typ", "variante", "tausch", "hoch", "achse", "seite", "bezug", "qg"]
ACHSE = "Linie"          # die Achse im PythonPart: die Linie in Allplan


def feld(fid: str) -> dict:
    """F[fid]; die Maße des Blatts (p_<Name>) wie masseFelder in Gely"""
    if fid in F:
        return F[fid]
    if fid.startswith("p_"):
        name = fid[2:]
        gef = _gefaelle_name(name)
        return _f("zahl", mass_label(name), "%" if gef else "mm", param=name, faktor=100 if gef else 1)
    return _f("text", fid)


_GEF: dict = {}


def _gefaelle_name(name: str) -> bool:
    """Ob ein Maß des Blatts eine Neigung ist (in irgendeinem Typ des Katalogs)"""
    if not _GEF:
        from .typen import typen
        for t in typen():
            for n, d in list((t.get("masse") or {}).items()) + list(((t.get("variante") or {}).get("masse") or {}).items()):
                _GEF[n] = _GEF.get(n, False) or ist_gefaelle(d)
    return _GEF.get(name, False)


def masse_jetzt(werte: dict) -> list[dict]:
    """MASSE in Gely: die Maße des gewählten Typs (mit seiner Ausführung)"""
    return masse_von(typ_von(werte.get("typ", "")), werte.get("variante", ""))


def ordnung(werte: dict) -> list[str]:
    """ordnung() in Gely: die festen Felder bis „belag“, dann die Maße, dann der Rest"""
    p = ["p_" + x["name"] for x in masse_jetzt(werte)]
    i = STATISCH.index("belag")
    return STATISCH[:i] + p + STATISCH[i:]


# ---------------------------------------------------------------------------
# Eingaben
# ---------------------------------------------------------------------------

def eingaben(werte: dict) -> dict:
    """eingaben() in Gely: E aus den Feldtexten"""
    E: dict = {"p": {}}
    for fid in STATISCH:
        w = werte.get(fid, "")
        E[fid] = zahl_von(w) if F[fid]["art"] == "zahl" else ("" if w is None else str(w))
    t = typ_von(E["typ"])
    for x in masse_von(t, E["variante"]):
        v = zahl_von(werte.get("p_" + x["name"], ""))
        E["p"][x["name"]] = v / 100 if ist_gefaelle(x["def"]) else v
    E["welt"] = E["welt"] or "strasse"
    return E


# ---------------------------------------------------------------------------
# Regelwerte
# ---------------------------------------------------------------------------

def _zahl(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def sicher_text(d) -> str:
    s = d and d.get("sicherheit")
    return ("unsicher abgelesen" if s == "unsicher" else "abgeleitet, steht so nicht am Blatt" if s == "abgeleitet"
            else "aus einem anderen Schnitt übertragen" if s == "uebertragen" else "")


def regel_mass(n: str, d: dict, t: dict, werte: dict, masse: dict) -> dict | None:
    """regelMass in Gely: der Wert des Blatts, oder abgeleitet, wenn die Formel des Katalogs rechenbar ist"""
    faktor = 100 if ist_gefaelle(d) else 1
    if n.startswith("hoehenversatz") and d.get("grenze") == "max" and _zahl(d.get("wert")):
        return {"wert": 0, "grenze": "max", "limit": d["wert"],
                "text": fundstelle(d.get("fundstelle"), t) + " — Regelausführung ohne Versatz, als Variante höchstens " + fmt(d["wert"], 0) + NB + "mm"}
    f = formel_von(d, masse or {})
    if f:
        v = f.f(werte)
        if endlich(v):
            return {"wert": fixiert(v * faktor), "text": f"aus {formel_text(d['formel'])} abgeleitet"
                    + (f"; das Blatt zeigt {fmt(d['wert'] * faktor, 0)} als Beispiel" if _zahl(d.get("wert")) else " — steht so nicht am Blatt"),
                    "sicherheit": "abgeleitet", "offen": deutsch(d.get("offen") or ""), "grenze": None}
    if not _zahl(d.get("wert")):
        return None
    st = sicher_text(d)
    return {"wert": fixiert(d["wert"] * faktor), "grenze": d.get("grenze") if d.get("grenze") in ("min", "max") else None,
            "text": fundstelle(d.get("fundstelle") or t["quelle"], t) + (" — " + st if st else ""),
            "sicherheit": d.get("sicherheit") or "", "offen": deutsch(d.get("offen") or "")}


def pfosten_regel(t, art: str, E: dict) -> dict | None:
    """pfostenRegel in Gely: die Pfostenachse des Geländers bzw. der Lärmschutzwand ab Außenkante"""
    if not t:
        return None
    if art == "gel":
        if t["welt"] == "bahn":
            g = (t.get("gelLage") or {}).get("pfostenachse_von_aussenkante")
            return {"wert": g["wert"], "grenze": g.get("grenze") or None, "text": fundstelle(g.get("fundstelle"), t)} if g and _zahl(g.get("wert")) else None
        p = t.get("pfGel")
        if not p or t["lage"] != "aussen":
            return None
        v = p["variante_aufkantung"] if E["variante"] == "aufkantung" and _zahl(p.get("variante_aufkantung")) else p.get("abstand_aussenkante")
        if not _zahl(v):
            return None
        return {"wert": v, "grenze": None, "text": f"{t['quelle']}: Außenkante bis Geländer {fmt(v / 10, 1)}{NB}cm"
                + (" — unsicher: " + deutsch(p["offen"]) if p.get("offen") else ""), "sicherheit": "unsicher" if p.get("offen") else ""}
    p = t.get("pfLsw")
    if t["welt"] == "strasse" and p and _zahl(p.get("achse_ab_aussenkante_min")):
        return {"wert": p["achse_ab_aussenkante_min"], "grenze": "min",
                "text": f"RiZ-ING LS 1 Blatt 1: Pfostenachse mindestens 23,5{NB}cm von der Kappenaußenkante"}
    return None


def _r(wert, text, grenze=None) -> dict:
    return {"wert": wert, "text": text, "grenze": grenze}


def _tausch(E, ctx):
    t = typ_von(E["typ"])
    return _r("blatt", "Vorgabe: Reihenfolge wie im Katalog") if t and t["lage"] == "mitte" and t["teile"] and not t["symmetrisch"] else None


def _hoch(E, ctx):
    t = typ_von(E["typ"])
    if not t or not versatz_name(t):
        return None
    tausch = E["tausch"] == "getauscht"
    if t["id"] == "kap4":
        return _r("rechts" if tausch else "links", "RiZ-ING Kap 4: die hohe Kappe trägt das Geländer (im Katalog der erste Teil)")
    if t["id"] == "kap3-bl3":
        return _r("links" if tausch else "rechts", f"RiZ-ING Kap 3 Blatt 3, Variante mit Höhenversatz: die Kappe mit 4{NB}% liegt höher")
    if t["id"] == "kap3-bl1":
        return _r("rechts" if tausch else "links", f"RiZ-ING Kap 3 Blatt 1, Variante mit Höhenversatz: die Kappe mit 4{NB}% (im Katalog der erste Teil) liegt höher")
    return None


def _bezug(E, ctx):
    t = typ_von(E["typ"])
    return None if t and t["lage"] == "mitte" else _r("innen", "Vorgabe des Werkzeugs: an der Bezugslinie setzen Fahrbahnbreite und Gleisabstand an")


def _bis(E, ctx):
    L = ctx.get("L")
    return _r(L, "Vorgabe: Ende der Linie") if endlich(L) else None


REGELN = {
    "welt": lambda E, ctx: _r("strasse", "Vorgabe: Straße nach RiZ-ING"),
    "typ": lambda E, ctx: _r("bahn-rkp1602-dienstweg", "Vorgabe: Ril 804.9030 M-RKP 1602") if E["welt"] == "bahn"
    else _r("kap1-bl1", "Vorgabe: RiZ-ING Kap 1 Blatt 1, die Regelausführung"),
    "variante": lambda E, ctx: _r("regel", "Vorgabe: Regelausführung") if E["typ"] == "kap7" else None,
    "tausch": _tausch,
    "hoch": _hoch,
    "pfGel": lambda E, ctx: pfosten_regel(typ_von(E["typ"]), "gel", E),
    "pfLsw": lambda E, ctx: pfosten_regel(typ_von(E["typ"]), "lsw", E),
    # Im PythonPart ist die Linie die Achse: Station 0 bis Ende der Linie, Abstand 0, ohne Quergefälle
    "achse": lambda E, ctx: _r(ACHSE, "Vorgabe im PythonPart: die Linie ist die Achse"),
    "von": lambda E, ctx: _r(0, "Vorgabe: Anfang der Linie"),
    "bis": _bis,
    "bezug": _bezug,
    "abstand": lambda E, ctx: _r(0, "Vorgabe im PythonPart: der Bezugspunkt liegt auf der Linie"),
    "hv": lambda E, ctx: _r(0, "Vorgabe im PythonPart: ±0 des Blatts liegt auf der Höhe der Linie"),
    "qg": lambda E, ctx: _r("nein", "Vorgabe im PythonPart: die Höhe kommt aus der Linie, ohne Quergefälle"),
    "feld": lambda E, ctx: _r(5, "Vorgabe des Werkzeugs"),
    "stich": lambda E, ctx: _r(5, f"Vorgabe des Werkzeugs: Stichmaß höchstens 5{NB}mm"),
}
# Felder, die im PythonPart aus der Linie kommen: immer die Regel, nie eigen
AUS_LINIE = ("achse", "von", "bis", "abstand", "qg")


def _text(w) -> str:
    return js_str(fixiert(w)) if _zahl(w) else str(w)


def regeln_anwenden(werte: dict, eigen: set, ctx: dict | None = None) -> dict:
    """regelnAnwenden in Gely: Welt, Typ und Ausführung zuerst (sie bestimmen die Maße), dann die Maße
    (Eingänge vor den abgeleiteten, jede Regel sieht die Werte davor), dann die übrigen Felder.
    Gibt die gültigen Regeln je Feld zurück (None: keine)."""
    ctx = ctx or {}
    reg: dict = {}
    for fid in AUS_LINIE:
        eigen.discard(fid)
    for fid in ("welt", "typ", "variante"):
        r = REGELN[fid](eingaben(werte), ctx)
        reg[fid] = r
        if fid not in eigen:
            werte[fid] = js_str(r["wert"]) if r else ""
    t0 = typ_von(werte.get("typ", ""))
    if not t0 or t0["welt"] != (werte.get("welt") or "strasse"):
        eigen.discard("typ")
        werte["typ"] = REGELN["typ"](eingaben(werte), ctx)["wert"]
    t = typ_von(werte["typ"])
    if not (t and t["id"] == "kap7") and werte.get("variante"):
        werte["variante"] = ""
        eigen.discard("variante")
    masse = masse_von(t, werte.get("variante", ""))
    w: dict = {}
    alle = dict(t["masse"] if t else {})
    if t and werte.get("variante") == "aufkantung" and t.get("variante"):
        alle.update(t["variante"].get("masse") or {})
    for x in masse:
        fid = "p_" + x["name"]
        r = regel_mass(x["name"], x["def"], t, w, alle)
        reg[fid] = r
        if fid not in eigen:
            werte[fid] = js_str(r["wert"]) if r else ""
        v = zahl_von(werte.get(fid, ""))
        w[x["name"]] = v / 100 if ist_gefaelle(x["def"]) else v
    for fid in STATISCH:
        if fid in ("welt", "typ", "variante"):
            continue
        fn = REGELN.get(fid)
        if not fn:
            reg[fid] = None
            continue
        r = fn(eingaben(werte), ctx)
        reg[fid] = r
        if fid not in eigen:
            # Das Ende der Linie ungerundet: sonst reichte die Kappe bis zu 0,5 µm über die Linie hinaus
            werte[fid] = (js_str(r["wert"]) if fid in AUS_LINIE else _text(r["wert"])) if r else ""
    return reg


def gleich(a, b) -> bool:
    if _zahl(a):
        return abs(a - zahl_von(b)) < 1e-9
    return js_str(a) == str(b)


def eigen_nach_eingabe(fid: str, werte: dict, eigen: set, reg: dict):
    """eigenSetzen in Gely: wer genau den Regelwert eingibt, bleibt bei der Regel"""
    r = reg.get(fid)
    w = werte.get(fid, "")
    if r and w != "" and gleich(r["wert"], w):
        eigen.discard(fid)
    else:
        eigen.add(fid)


def lage_setzen(werte: dict, L: float):
    """Die Felder der Lage aus der Linie: sie ist die Achse, Station 0 bis zu ihrem Ende, Abstand 0, ohne Quergefälle"""
    werte.update({"achse": ACHSE, "von": "0", "bis": js_str(L) if endlich(L) else "", "abstand": "0", "qg": "nein"})


def vorgaben(ctx: dict | None = None) -> tuple[dict, set]:
    werte = {fid: "" for fid in STATISCH}
    eigen: set = set()
    regeln_anwenden(werte, eigen, ctx)
    return werte, eigen


# ---------------------------------------------------------------------------
# Sichtbarkeit und Abweichungen
# ---------------------------------------------------------------------------

def sichtbar(fid: str, werte: dict) -> bool:
    """sichtbar() in Gely"""
    t = typ_von(werte.get("typ", ""))
    welt = werte.get("welt") or "strasse"
    if fid == "variante":
        return bool(t and t["id"] == "kap7")
    if fid == "tausch":
        return bool(t and t["lage"] == "mitte" and t["teile"] and not t["symmetrisch"])
    if fid == "hoch":
        return bool(t and t["teile"] and versatz_name(t))
    if fid == "belag":
        return welt == "strasse" and bool(t and t["teile"]) and t["zBezug"] == "belag"
    if fid == "pfGel":
        return bool(t and t["teile"] and t["lage"] == "aussen" and (t["welt"] == "bahn" or "gelaender" in t["traegt"]))
    if fid == "pfLsw":
        return bool(t and t["teile"] and t["lage"] == "aussen" and "lsw" in t["traegt"])
    if fid == "qg":
        return werte.get("achse", "") != ""
    if fid == "bezug":
        return not (t and t["lage"] == "mitte")
    return True


def regel_anzeige(fid: str, r: dict) -> str:
    """regelAnzeige in Gely"""
    d = feld(fid)
    if d["art"] == "zahl":
        e = d["einheit"]
        nk = (0 if float(r["wert"]).is_integer() else 1) if e == "mm" else 1 if e == "%" else 3 if e == "m" else 2
        return fmt(r["wert"], nk) + (" " + e if e else "")
    o = next((x for x in d["optionen"] if x[0] == r["wert"]), None)
    return o[1] if o else str(r["wert"])


def abweichungen(werte: dict, eigen: set, reg: dict, sichtbar_fn=None) -> list[dict]:
    """abweichungen() in Gely: was eigen ist und vom Regelwert abweicht (bei Grenzen nur die Überschreitung),
    und was eigen geleert wurde, obwohl das Blatt einen Wert nennt"""
    sb = sichtbar_fn or sichtbar
    liste = []
    for fid in ordnung(werte):
        r = reg.get(fid)
        d = feld(fid)
        if not r or sb(fid, werte) is False or fid in WAHL_FREI or d.get("frei"):
            continue
        w = werte.get(fid, "")
        leer = w == ""
        weicht = fid in eigen and not leer and not gleich(r["wert"], w)
        grenzwert = r["limit"] if "limit" in r else r["wert"]
        if weicht and r.get("grenze"):
            v = zahl_von(w)
            weicht = v > grenzwert + 1e-9 if r["grenze"] == "max" else v < grenzwert - 1e-9
        anzeige = regel_anzeige(fid, dict(r, wert=r["limit"]) if weicht and "limit" in r else r)
        if weicht:
            liste.append({"id": fid, "anzeige": anzeige, "text": r["text"], "grenze": r.get("grenze")})
        if leer and fid in eigen:
            liste.append({"id": fid, "anzeige": anzeige, "text": r["text"], "leer": True})
    return liste


__all__ = ["NAN"]

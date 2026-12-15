"""Die Typen der Kappe aus dem Katalog – typenBauen, masseVon, formel, deutsch und
fundstelle aus Gely (kappe.js), ohne Allplan.

Straße: RiZ-ING Kap 1–8, LS 1, LS 2 (dazu Kap 12 und Kap 20 ohne Körper); Bahn: Ril
804.9030 M-RKP 1602/1604 und Ril 804.9020 M-RKP 2. Der Querschnitt steht im
Kappensystem des Katalogs: y = 0 an der Außenkante (Mittelkappe: an der
Gesimsfläche zur Fuge), y positiv zur Fahrbahn bzw. zum Gleis; z = 0 = OK Belag am
Kappenrand (Straße), OK Kappe an der Innenkante (Kap 8) oder SO (Bahn). Die Punkte
sind Formeln über die Maße des Blatts; ausgewertet wird ohne eval.
"""
from __future__ import annotations

import math
import re

from .katalog import kat
from .zahlen import NAN, endlich, teilen

# ---------------------------------------------------------------------------
# Texte des Katalogs (ohne Umlaute geschrieben) für die Anzeige
# ---------------------------------------------------------------------------
_A = re.ASCII


def deutsch(s) -> str:
    """deutsch() in Gely: ae, oe, ue, ss zurück, wo es sicher ist; '…' → „…“, >= → ≥"""
    if not s:
        return ""
    s = str(s)
    s = s.replace("Ae", "Ä").replace("Oe", "Ö")
    s = re.sub(r"(^|[^qQeaiA])Ue", r"\1Ü", s)
    s = s.replace("ae", "ä").replace("oe", "ö")
    s = re.sub(r"([^qQeaiA])ue", r"\1ü", s)
    s = re.sub(r"\b(A|a)ussen", r"\1ußen", s, flags=_A)
    s = re.sub(r"\bFuss\b", "Fuß", s, flags=_A)
    s = re.sub(r"\bMass(kette|zahl|ketten|zahlen)", r"Maß\1", s, flags=_A)
    s = re.sub(r"\bbemasst", "bemaßt", s, flags=_A)
    s = re.sub(r"\bMasse sind", "Maße sind", s, flags=_A)
    s = re.sub(r"\bStrasse", "Straße", s, flags=_A)
    s = re.sub(r"\bgross", "groß", s, flags=_A)
    s = re.sub(r"\bgemäss", "gemäß", s, flags=_A)
    s = re.sub(r"\bMass\b", "Maß", s, flags=_A)
    s = re.sub(r"'([^']{1,40})'", "„\\1“", s)
    s = re.sub(r">=\s?", "≥ ", s)
    s = re.sub(r"<=\s?", "≤ ", s)
    return s


def fundstelle(text, typ: dict | None) -> str:
    """„RiZ-ING Kap 1 Blatt 1, Seite 84, …“"""
    if not text:
        return ""
    t = deutsch(text)
    t = re.sub(r"\bBl\.\s?", "Blatt ", t, flags=_A)
    t = re.sub(r"\bS\. (\d)", r"Seite \1", t, flags=_A)
    if typ and typ["welt"] == "strasse" and not re.match(r"^(RiZ|ZTV|RE-ING|Ril)", t):
        t = "RiZ-ING " + t
    if typ and typ["welt"] == "bahn" and re.match(r"^M-RKP", t):
        t = (typ.get("ril") or "Ril 804.9030") + " " + t
    return t


# ---------------------------------------------------------------------------
# Formeln des Katalogs: Zahlen, Namen, + − * / und Klammern. Ein fehlender Name ergibt NaN.
# ---------------------------------------------------------------------------
_FORMELN: dict = {}
_TOK = re.compile(r"\d+(?:\.\d+)?|[A-Za-z_][A-Za-z0-9_]*|[-+*/()]")


class _Formel:
    def __init__(self, f, namen):
        self.f, self.namen = f, namen


def formel(s) -> _Formel:
    if isinstance(s, (int, float)) and not isinstance(s, bool):
        z = float(s)
        return _Formel(lambda v: z, [])
    if s in _FORMELN:
        return _FORMELN[s]
    tok = _TOK.findall(str(s))
    i = [0]
    namen: list[str] = []

    def nimm():
        t = tok[i[0]] if i[0] < len(tok) else None
        i[0] += 1
        return t

    def schau():
        return tok[i[0]] if i[0] < len(tok) else None

    def ausdruck():
        a = term()
        while schau() in ("+", "-"):
            o, b, x = nimm(), term(), a
            a = (lambda x, b: lambda v: x(v) + b(v))(x, b) if o == "+" else (lambda x, b: lambda v: x(v) - b(v))(x, b)
        return a

    def term():
        a = faktor()
        while schau() in ("*", "/"):
            o, b, x = nimm(), faktor(), a
            a = (lambda x, b: lambda v: x(v) * b(v))(x, b) if o == "*" else (lambda x, b: lambda v: teilen(x(v), b(v)))(x, b)
        return a

    def faktor():
        t = nimm()
        if t == "-":
            a = faktor()
            return lambda v: -a(v)
        if t == "(":
            a = ausdruck()
            if nimm() != ")":
                raise ValueError("Klammer fehlt in " + str(s))
            return a
        if t is not None and t[0].isdigit():
            z = float(t)
            return lambda v: z
        if t is not None and re.match(r"^[A-Za-z_]", t):
            if t not in namen:
                namen.append(t)
            return lambda v: v[t] if endlich(v.get(t)) else NAN
        raise ValueError("Formel nicht lesbar: " + str(s))

    try:
        f = ausdruck()
        if i[0] < len(tok):
            raise ValueError("Rest in " + str(s))
    except (ValueError, IndexError):
        def f(v):
            return NAN
    o = _Formel(f, namen)
    _FORMELN[s] = o
    return o


def formel_text(s) -> str:
    t = str(s).replace("*", " · ").replace("/", " / ").replace("+", " + ").replace("-", " − ")
    return re.sub(r"\s+", " ", t).strip()


def formel_von(d, masse: dict):
    """Eine „formel“ des Katalogs gilt nur, wenn sie lesbar ist und nur Namen des Blatts enthält"""
    if not d or not isinstance(d.get("formel"), str) or not re.match(r"^[A-Za-z0-9_+\-*/(). ]+$", d["formel"]):
        return None
    f = formel(d["formel"])
    return f if f.namen and all(n in masse for n in f.namen) else None


# ---------------------------------------------------------------------------
# Typen aus dem Katalog
# ---------------------------------------------------------------------------
NAME = {
    "B": "Kappenbreite", "bg": "Gesimsbreite", "hsb": "Schrammbordhöhe über OK Belag", "dR": "Kappendicke am Rand",
    "hgu": "Gesimstiefe unter Kappenunterseite", "hue": "Anschlusshöhe Überbau (Stirnhöhe Kragarm)",
    "ue": "Gesims unter Kragarmunterseite", "hoehenversatz": "Höhenversatz der beiden Kappen",
    "hoehenversatz_gesimse": "Höhenversatz der beiden Kappen", "deckel_dicke": "Deckeldicke",
    "qo": "Neigung der Oberseite", "qu": "Neigung der Unterseite", "qo2": "Neigung der Oberseite, zweite Kappe",
    "qu2": "Neigung der Unterseite, zweite Kappe", "b": "Mittelstreifenbreite", "s": "Fugenspalt", "Bh": "Breite je Kappe",
    "BL": "Breite der linken Kappe", "BR": "Breite der rechten Kappe", "bn": "nutzbare Kappenbreite",
    "b_aussen_gelaender": "Außenkante bis Geländer", "W": "Breite des Wegs", "bSE": "Breite der Schutzeinrichtung",
    "b_SE_bis_bezugslinie": "Schutzeinrichtung bis Bezugslinie", "dK": "Kappendicke an der Innenkante",
    "bA": "Breite der Aufkantung", "hA": "Höhe der Aufkantung", "qA": "Neigung der Aufkantung", "zK": "Kote OK Kappe",
    "hBr": "Brüstungshöhe", "bBr": "Brüstungsbreite", "ok_aussenkante": "OK Außenkante", "uk_gesims": "UK Gesims",
    "uk_kappe_kragarmende": "UK Kappe am Kragarmende", "uk_kappe_innen": "UK Kappe innen",
    "ok_sbb": "OK Schotterbegrenzungsbalken", "ok_kappe_innen": "OK Kappe innen", "trogsohle": "Trogsohle",
    "gesims_breite": "Gesimsbreite", "ok_deckel": "OK Deckel",
}


def _bahn_ril(tid: str) -> str:
    return "Ril 804.9020" if "rkp2" in tid else "Ril 804.9030"


def _typen_bauen() -> list[dict]:
    K = kat()
    L = []
    for t in (K.get("strasse") or {}).get("typen") or []:
        q = t.get("querschnitt") or {}
        if q.get("teile"):
            teile = [{"name": x.get("name"), "punkte": x.get("punkte")} for x in q["teile"]]
        elif q.get("punkte"):
            teile = [{"name": "", "punkte": q["punkte"]}]
        else:
            teile = None
        grund = None
        if not teile or any(not x["punkte"] or any(p[0] is None or p[1] is None for p in x["punkte"]) for x in teile):
            grund = ("Der Querschnitt ist am Blatt nicht vollständig bemaßt (" + deutsch(t.get("offen") or q.get("_annahmen") or "Höhen fehlen")
                     + ") — so lässt er sich nicht extrudieren.")
        if t.get("lage") == "mitte" and teile and len(teile) == 1:
            teile = [teile[0], teile[0]]
        L.append({"id": t["id"], "welt": "strasse", "blatt": t.get("blatt"), "titel": deutsch(t.get("titel")), "stand": t.get("stand"),
                  "lage": "mitte" if t.get("lage") == "mitte" else "aussen", "teile": None if grund else teile, "grund": grund,
                  "masse": q.get("masse") or {}, "variante": q.get("variante_aufkantung"), "annahmen": deutsch(q.get("_annahmen") or ""),
                  "zBezug": "okKappe" if q.get("_bezug_z") else "belag", "traegt": t.get("traegt") or [], "quelle": deutsch(t.get("quelle")),
                  "offen": deutsch(t.get("offen") or ""), "pfGel": t.get("pfostenlage_gelaender"), "pfLsw": t.get("pfostenlage_lsw"),
                  "belag": t.get("belag"), "symmetrisch": bool(q.get("teile") and len(q["teile"]) == 1)})
    st = K.get("strasse") or {}
    k12, k20 = st.get("kap12"), st.get("kap20")
    if k12:
        L.append({"id": "kap12", "welt": "strasse", "blatt": "Kap 12", "titel": "Schrammbord aus Granit", "lage": "aussen", "teile": None,
                  "masse": {}, "traegt": [], "variante": None, "zBezug": "belag", "annahmen": "", "symmetrisch": False,
                  "grund": "Kap 12 ist kein eigener Querschnitt: der Granitbord ersetzt die Betonkante von Kap 1 (Bordhöhe 7,5 cm) oder Kap 7 "
                           "(15 cm). Die Lage des Steins in der Kappe ist am Blatt nicht bemaßt — dafür Kap 1 oder Kap 7 wählen.",
                  "quelle": "RiZ-ING Kap 12", "offen": deutsch(k12.get("offen") or "")})
    if k20:
        L.append({"id": "kap20", "welt": "strasse", "blatt": "Kap 20", "titel": "Mittelstreifenanschluss", "lage": "mitte", "teile": None,
                  "masse": {}, "traegt": [], "variante": None, "zBezug": "belag", "annahmen": "", "symmetrisch": False,
                  "grund": "Kap 20 regelt den Übergang der Mittelkappe vom Bauwerk zur Strecke: " + deutsch(k20.get("regel") or "")
                           + " Ein Querschnitt zum Extrudieren ist das nicht — dafür Kap 2 bis Kap 4 wählen.",
                  "quelle": "RiZ-ING Kap 20", "offen": ""})
    for t in (K.get("bahn") or {}).get("typen") or []:
        q = t.get("querschnitt") or {}
        masse = dict(q.get("parameter") or {})
        masse.update(t.get("masse") or {})
        grund, punkte = None, q.get("punkte")
        if not punkte:
            grund = "Der Querschnitt ist am Blatt nicht vollständig bemaßt: " + deutsch(q.get("offen") or "Höhen fehlen") + " So lässt er sich nicht extrudieren."
        M = t.get("masse") or {}

        def zahl(v):
            return isinstance(v, (int, float)) and not isinstance(v, bool)

        def name_y(v):
            if not zahl(v) or v == 0:
                return None
            return next((k for k in M if k == "gesims_breite" and M[k] and M[k].get("wert") == v), None)

        if punkte:
            neu = []
            for y, z in punkte:
                zn = z
                if zahl(z):
                    k = next((k for k in M if re.match(r"^(ok_|uk_|trogsohle)", k) and M[k] and M[k].get("wert") == z), None)
                    if k:
                        zn = k
                if (zahl(zn) and M.get("ok_deckel") and M.get("deckel_dicke") and zahl(M["ok_deckel"].get("wert"))
                        and abs(M["ok_deckel"]["wert"] - M["deckel_dicke"]["wert"] - zn) < 0.6):
                    zn = "ok_deckel-deckel_dicke"
                neu.append([name_y(y) or y, zn])
            punkte = neu
        tid = t["id"]
        art = "Dienstgehweg" if "dienstgehweg" in tid else "Verkehrsweg" if "verkehrsweg" in tid else "Dienstweg" if "dienstweg" in tid else "Talbrücke"
        tit = re.sub(r",? Schnitt .*$", "", deutsch(t.get("titel")), count=1)
        tit = re.sub(r", .Randkappe als .*$", "", tit, count=1) + f" — Randkappe als {art}"
        L.append({"id": tid, "welt": "bahn", "blatt": t.get("blatt"), "titel": tit, "stand": t.get("stand"), "lage": "aussen",
                  "teile": None if grund else [{"name": "", "punkte": punkte}], "grund": grund, "masse": masse, "variante": None,
                  "zBezug": "so", "traegt": ["gelaender"], "quelle": deutsch(t.get("quelle")), "offen": deutsch(t.get("offen") or ""),
                  "ril": _bahn_ril(tid), "uebertragen": t.get("sicherheit") == "uebertragen", "symmetrisch": False,
                  "gelLage": t.get("gelaender_lage"), "lswLage": t.get("lsw_lage"), "annahmen": deutsch(q.get("sicherheit") or "")})
    return L


_TYPEN: list | None = None


def typen() -> list[dict]:
    global _TYPEN
    if _TYPEN is None:
        _TYPEN = _typen_bauen()
    return _TYPEN


def typ_von(tid) -> dict | None:
    return next((t for t in typen() if t["id"] == tid), None)


def ist_gefaelle(d) -> bool:
    return bool(d) and d.get("einheit") in ("m/m", "%")


def versatz_name(t) -> str | None:
    if t and t["lage"] == "mitte" and t["masse"]:
        return next((n for n in ("hoehenversatz", "hoehenversatz_gesimse") if t["masse"].get(n)), None)
    return None


def masse_von(t, variante) -> list[dict]:
    """masseVon in Gely: jeder Name, den ein Punkt des Querschnitts benutzt, und jeder, aus dem ein solcher
    abgeleitet wird; Eingänge zuerst. Die Maße der Variante gelten nur „mit Aufkantung“ (Kap 7); „regel“ ist die
    Ausführung des Blatts. Sie gehen vor: Kap 7 mit Aufkantung hat B = bg + b (b beginnt hinter 15 + 15 + 5 = 35,
    RiZ-ING Kap 7 S. 92)."""
    if not t or not t["teile"]:
        return []
    mit = variante == "aufkantung" and bool(t.get("variante"))
    masse = dict(t["masse"])
    if mit:
        masse.update(t["variante"].get("masse") or {})
    punkte = [p for pts in ([t["variante"]["punkte"]] if mit else [x["punkte"] for x in t["teile"]]) for p in pts]
    form: list[str] = []
    for p in punkte:
        for c in p:
            if isinstance(c, str):
                for n in formel(c).namen:
                    if n not in form:
                        form.append(n)
    ein: list[str] = []
    for n in form:
        f = formel_von(masse.get(n), masse)
        if f:
            for x in f.namen:
                if x not in form and x not in ein:
                    ein.append(x)
    if t["lage"] == "mitte":
        for n in ("s", "hoehenversatz", "hoehenversatz_gesimse"):
            if masse.get(n) and n not in form and n not in ein:
                ein.append(n)
    reihe = [n for n in masse if n in form or n in ein]
    for n in form + ein:
        if n not in reihe:
            reihe.append(n)
    reihe.sort(key=lambda n: 0 if n in ein else 1)          # stabil wie Array.sort in V8
    return [{"name": n, "def": masse.get(n) or {"wert": None, "offen": "steht nicht im Katalog"}, "form": n in form} for n in reihe]


def mass_label(name: str) -> str:
    """F[p_name].label in Gely"""
    return NAME.get(name) or deutsch(name.replace("_", " "))


# Kurzname der Typen in der Palette (Gelys Liste ist zu breit): Blatt und was es ist
KURZ = {
    "kap1-bl1": "Kap 1 Bl. 1 · Außenkappe", "kap1-bl3": "Kap 1 Bl. 3 · Außenkappe mit Weg",
    "kap2-bl1": "Kap 2 Bl. 1 · Mittelkappe Dachform", "kap2-bl3": "Kap 2 Bl. 3 · Mittelk. Dachform 2,50 m",
    "kap3-bl1": "Kap 3 Bl. 1 · Mittelkappe Sägeform", "kap3-bl3": "Kap 3 Bl. 3 · Mittelk. Sägeform 2,50 m",
    "kap4": "Kap 4 · Mittelkappe mit Versatz", "kap6": "Kap 6 · Wirtschaftswegbrücke",
    "kap7": "Kap 7 · Außenkappe mit Schrammbord", "kap8": "Kap 8 · überschüttetes Bauwerk",
    "ls1-kappe": "LS 1 · Kappe mit Lärmschutzwand", "ls2-bruestung": "LS 2 · Brüstung – kein Körper",
    "kap12": "Kap 12 · Granitbord – kein Körper", "kap20": "Kap 20 · Mittelstreifen – kein Körper",
    "bahn-rkp1602-dienstweg": "M-RKP 1602 · Dienstweg", "bahn-rkp1604-dienstgehweg": "M-RKP 1604 · Dienstgehweg",
    "bahn-rkp1604-verkehrsweg": "M-RKP 1604 · Verkehrsweg", "bahn-rkp2-talbruecke": "M-RKP 2 · Talbrücke – kein Körper",
}


def kurz_name(t: dict) -> str:
    return KURZ.get(t["id"], t["blatt"])


__all__ = ["math"]

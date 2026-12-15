"""Typdaten, Verankerungen und Regelwerke – 1:1 aus Gely (Gelaender-Helper.html).

Die Einträge sind Wörterbücher mit denselben Schlüsseln wie die Objekte in
Gely (TYPEN_RIZ, TYPEN_DB, VERANK_RIZ, VERANK_DB, REGELWERKE). Was dort eine
Funktion ist (holme.regel, hRegel, holmFest), ist hier eine Python-Funktion.
Fehlt ein Schlüssel, fehlt er auch in Gely – gelesen wird mit .get().
Alle Maße in mm.
"""
from __future__ import annotations


# Handlaufvarianten für Gel 3, 4 und 6 (Gel 5 hat eine eigene Liste)
HL_WAHL = [["geteilt", "geteilt"], ["ungeteilt", "ungeteilt 120"], ["ungeteiltKlein", "ungeteilt 80"]]


def _holm_db_2(h: float):
    """Feste Holmhöhen der Ril (A-GEL 3 und 6), nur für h = 1000 und 1100"""
    if h == 1000:
        return [350, 660]
    if h == 1100:
        return [380, 725]
    return None


HOLM_DB_2 = _holm_db_2


def _h_regel_db(a: float) -> float:
    """Ril 804.9060A01 Abschn. 1(14): ab 12,0 m Absturzhöhe h ≥ 1100"""
    return 1100 if a > 12000 else 1000


# ---------------------------------------------------------------- RiZ-ING 12/2023

TYPEN_RIZ = [
    {"kurz": "Gel 3", "name": "Holmgeländer", "aMin": 2000, "aMax": 2500, "randMin": 250, "pfosten": 70,
     "hMin": 1000, "hMax": 1300, "fuell": False, "wMax": None, "bStd": None,
     "holme": {"wahl": [1, 2], "regel": lambda h: 1 if h < 1100 else 2, "grenze": 1100},
     "qPfosten": {"typ": "rechteckhohl", "wand": 5, "ri": 7, "ra": 12},
     "qHolm": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "handlauf": {"art": "geteilt", "wahl": HL_WAHL},
     "blatt": "Gel 3"},

    {"kurz": "Gel 4", "name": "Füllstabgeländer", "aMin": 2000, "aMax": 2500, "randMin": 250, "pfosten": 70,
     "hMin": 1000, "hMax": 1300, "fuell": True, "wMax": 120, "bStd": 15, "stabRand": 120, "stabModus": "feld",
     "holme": {"wahl": [1, 2], "regel": lambda h: 1 if h < 1200 else 2, "grenze": 1200},
     "qPfosten": {"typ": "rechteckhohl", "wand": 5, "ri": 7, "ra": 12},
     "qHolm": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "qStab": {"typ": "rechteck"}, "handlauf": {"art": "geteilt", "wahl": HL_WAHL},
     "blatt": "Gel 4"},

    {"kurz": "Gel 5", "name": "Füllstabgeländer mit Kurzpfosten", "aMin": 0, "aMax": 2000, "randMin": 250, "pfosten": 60,
     "hMin": 1000, "hMax": 1100, "fuell": True, "wMax": 120, "bStd": 15, "kurzpfosten": 80, "stabModus": "durch",
     "randstab": 50, "randstabBreite": 40,
     "holme": {"wahl": [1], "regel": lambda h: 1, "fest": True},
     "qPfosten": {"typ": "rechteck"}, "qHolm": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "qStab": {"typ": "rechteck"},
     "handlauf": {"art": "ungeteilt", "wahl": [["ungeteilt", "120 mm"], ["ungeteiltKlein", "80 mm"]]},
     "blatt": "Gel 5"},

    {"kurz": "Gel 6", "name": "Geländer mit Drahtgitterfüllung", "aMin": 2000, "aMax": 2500, "randMin": 250, "pfosten": 70,
     "hMin": 1000, "hMax": 1300, "fuell": False, "wMax": None, "bStd": None,
     "gitter": {"oben": 50, "unten": 100, "untenMin": 50, "untenMax": 120, "masche": 40, "draht": 4,
                "schenkel": 60, "dicke": 6, "luft": 50,
                "lasche": 40, "lascheDicke": 8, "bolzen": 12, "bolzenRand": 100},
     "holme": None,
     "qPfosten": {"typ": "rechteckhohl", "wand": 5, "ri": 7, "ra": 12},
     "qHolm": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "handlauf": {"art": "geteilt", "wahl": HL_WAHL},
     "blatt": "Gel 6"},

    # bogen: Vorgabewert des Werkzeugs für den Eckradius, innen am Rohr gemessen.
    # rohr: Handlaufrohr; Pfosten, Holme und Handlauf sind je für sich einstellbar.
    {"kurz": "Gel 7", "name": "Rohrgeländer in Böschungen", "aMin": 1500, "aMax": 2000, "randMin": 0, "pfosten": 60,
     # radiusMin: Vorgabe für den Faktor des Mindestradius (Achsradius ≥ Faktor × Rohr-D),
     # eine Annahme des Werkzeugs – das Blatt bemaßt keinen Radius.
     "hMin": 1400, "hMax": 1400, "fuell": False, "wMax": None, "bStd": None, "rohr": 60.3, "bogen": 300, "radiusMin": 1.5,
     "eigenerFuss": "gel7fund",
     "holme": {"wahl": [2], "regel": lambda h: 2, "fest": True},
     "qPfosten": {"typ": "kreishohl", "d": 60.3, "wand": 2.9}, "qHolm": {"typ": "kreishohl", "d": 60.3, "wand": 2.9},
     "qHandlauf": {"typ": "kreishohl", "d": 60.3, "wand": 2.9},
     "blatt": "Gel 7"},
]

# ---------------------------------------------------------------- DB Ril 804.9060A01

TYPEN_DB = [
    {"kurz": "A-GEL 1", "name": "Füllstabgeländer aus Stahl", "aMin": 0, "aMax": 2700, "randMin": 250, "pfosten": 70,
     "hMin": 1000, "hMax": None, "hRegel": _h_regel_db,
     "fuell": True, "wMax": 120, "bStd": 12, "stabTiefe": 40, "stabRand": 100, "stabModus": "feld",
     "holme": {"wahl": [1], "regel": lambda h: 1, "fest": True},
     "qPfosten": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "qHolm": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "qStab": {"typ": "rechteck"},
     "hlHohl": {"quer": 90, "hoch": 50, "wand": 3.2, "ri": 3.2, "ra": 6.4},
     "fussleiste": {"hoehe": 100, "spalt": 10},
     # Mit Ausfachung (Ril 804.9060A05, A-LSW 12; Ril 804.9060A01 Abschn. 7): nur Prüfungen.
     # Anwendungsgrenzen und Ausfachungshöhe aus den Noten von A-LSW 12, Abstand zur Randkappe aus
     # dessen Schnitt, Wand und Werkstoff der Pfosten aus A01 Abschn. 7. Der dickere Pfosten 70×70×6,3:
     # Eckradien nach der Regel des Werkzeugs (innen t, außen 2t), Vorgabewerte, keine Blattzahlen.
     "ausfachung": {"veMax": 200, "hGelMax": 12.5, "hMax": 1.25, "kanteMin": 175, "wandMin": 6.3,
                    "werkstoff": "S235J0", "dick": {"typ": "rechteckhohl", "wand": 6.3, "ri": 6.3, "ra": 12.6}},
     "blatt": "A-GEL 1"},

    {"kurz": "A-GEL 2", "name": "Holmgeländer aus Stahl, ein Zwischenholm", "aMin": 0, "aMax": 2700, "randMin": 250,
     "pfosten": 70, "hMin": 1000, "hMax": None, "hRegel": _h_regel_db,
     "fuell": False, "wMax": None, "bStd": None, "holmAbstand": 500,
     "holme": {"wahl": [1], "regel": lambda h: 1, "fest": True},
     "qPfosten": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "qHolm": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "hlHohl": {"quer": 90, "hoch": 50, "wand": 3.2, "ri": 3.2, "ra": 6.4},
     "fussleiste": {"hoehe": 100, "spalt": 10},
     "blatt": "A-GEL 2"},

    {"kurz": "A-GEL 3", "name": "Holmgeländer aus Stahl, zwei Zwischenholme", "aMin": 0, "aMax": 2700, "randMin": 250,
     "pfosten": 70, "hMin": 1000, "hMax": None, "hRegel": _h_regel_db,
     "fuell": False, "wMax": None, "bStd": None, "holmAbstand": 500, "holmFest": HOLM_DB_2,
     "holme": {"wahl": [2], "regel": lambda h: 2, "fest": True},
     "qPfosten": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "qHolm": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "hlHohl": {"quer": 90, "hoch": 50, "wand": 3.2, "ri": 3.2, "ra": 6.4},
     "fussleiste": {"hoehe": 100, "spalt": 10},
     "blatt": "A-GEL 3"},

    {"kurz": "A-GEL 4", "name": "Geländer mit Welldrahtrahmen", "aMin": 0, "aMax": 2700, "randMin": 250, "pfosten": 70,
     "hMin": 1000, "hMax": None, "hRegel": _h_regel_db,
     "fuell": False, "wMax": None, "bStd": None,
     # Verschraubung M12×35, Mutter M12, Randabstand 20 aus dem Blattdetail
     "gitter": {"oben": 150, "unten": 150, "untenMin": 150, "untenMax": 150, "masche": 30, "draht": 4,
                "schenkel": 50, "dicke": 4, "luft": 10, "randfl": {"breite": 40, "dicke": 5},
                "bolzen": 12, "bolzenRand": 20, "sw": 19,
                "verbinder": {"hoehe": 40, "dicke": 4}},
     "holme": None,
     "qPfosten": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "qHolm": {"typ": "rechteckhohl", "wand": 4, "ri": 4, "ra": 8},
     "hlHohl": {"quer": 90, "hoch": 50, "wand": 3.2, "ri": 3.2, "ra": 6.4},
     "fussleiste": {"hoehe": 100, "spalt": 10},
     "blatt": "A-GEL 4"},

    {"kurz": "A-GEL 5", "name": "Füllstabgeländer aus GFK", "gfk": True, "aMin": 0, "aMax": 1350, "randMin": 250,
     "pfosten": 75, "hMin": 1000, "hMax": None, "hRegel": _h_regel_db,
     "fuell": True, "wMax": 120, "bStd": 40, "stabRand": 120, "stabModus": "feld",
     "holmQuer": 60, "holmHoch": 60,
     "holme": {"wahl": [1], "regel": lambda h: 1, "fest": True},
     "qPfosten": {"typ": "rechteckhohl", "wand": 6, "ri": 2, "ra": 5},
     "qHolm": {"typ": "rechteckhohl", "wand": 4.5, "ri": 2, "ra": 5},
     "qStab": {"typ": "kreishohl", "d": 40, "wand": 3},
     "hlHohl": {"quer": 75, "hoch": 75, "wand": 6, "ri": 2, "ra": 5}, "hlAufsatz": "HA 85",
     "fussleiste": {"hoehe": 100, "spalt": 10},
     "blatt": "A-GEL 5"},

    {"kurz": "A-GEL 6", "name": "Holmgeländer aus GFK", "gfk": True, "aMin": 0, "aMax": 1350, "randMin": 250,
     "pfosten": 75, "hMin": 1000, "hMax": None, "hRegel": _h_regel_db,
     "fuell": False, "wMax": None, "bStd": None, "holmAbstand": 500, "holmFest": HOLM_DB_2,
     "holmQuer": 60, "holmHoch": 60,
     "holme": {"wahl": [2], "regel": lambda h: 2, "fest": True},
     "qPfosten": {"typ": "rechteckhohl", "wand": 6, "ri": 2, "ra": 5},
     "qHolm": {"typ": "rechteckhohl", "wand": 4.5, "ri": 2, "ra": 5},
     "hlHohl": {"quer": 75, "hoch": 75, "wand": 6, "ri": 2, "ra": 5}, "hlAufsatz": "HA 85",
     "fussleiste": {"hoehe": 100, "spalt": 10},
     "blatt": "A-GEL 6"},
]

# ---------------------------------------------------------------- Verankerungen
# fuss: Höhe des Pfostenfußes über der Kappe (z = 0 ist Oberkante Kappe).
# Die Geländerhöhe h bleibt unberührt, der Pfosten wird um den Fuß kürzer.

VERANK_KEINE = {"id": "keine", "kurz": "keine", "name": "keine dargestellt", "fuss": 0}

VERANK_RIZ = [
    VERANK_KEINE,
    {"id": "gel12", "kurz": "Gel 12", "name": "einbetoniert", "blatt": "Gel 12", "fuss": 0, "neubau": True,
     "einbeton": {"tiefe": 200, "dOben": 170, "dUnten": 150, "sicker": 50}},
    {"id": "gel13", "kurz": "Gel 13", "name": "Pfostenschuh", "blatt": "Gel 13", "fuss": 30, "hMax": 1300, "neubau": True,
     "platte": {"b": 160, "t": 20, "oben": -20},
     "schuh": {"b": 90, "wand": 8, "gel5": {"b": 70, "wand": 4}},
     "anker": {"d": 16, "laenge": 200, "abstand": 140}},
    {"id": "gel14", "kurz": "Gel 14", "name": "Fußplatte, gedübelt", "blatt": "Gel 14", "hMax": 1300,
     "moertel": {"vorgabe": 15, "min": 15},
     "platte": {"b": 230, "t": 12},
     "duebel": {"d": 12, "abstand": 180, "sw": 19, "scheibe": 24, "mutter": 10, "dick": 2.5}},
    # Gel 7: je Pfosten ein Einzelfundament, nur für Typen mit eigenerFuss
    {"id": "gel7fund", "kurz": "Gel 7", "name": "Einzelfundament", "blatt": "Gel 7", "fuss": 0,
     "fundament": {"b": 400, "tiefe": 1200}},
]

VERANK_DB = [
    VERANK_KEINE,
    {"id": "agel30", "kurz": "A-GEL 30", "name": "Fußplatte auf Randkappe", "blatt": "A-GEL 30", "stahl": True,
     "moertel": {"vorgabe": 20, "min": 20}, "platte": {"b": 200, "t": 20}},
    {"id": "agel35", "kurz": "A-GEL 35", "name": "Verankerung GFK-Pfosten", "blatt": "A-GEL 35", "gfk": True,
     "moertel": {"vorgabe": 20, "min": 20}, "platte": {"b": 200, "t": 20}},
]

REGELWERKE = [
    {"id": "riz", "kurz": "RiZ-ING", "verank": VERANK_RIZ, "typen": TYPEN_RIZ},
    {"id": "db", "kurz": "DB Ril", "verank": VERANK_DB, "typen": TYPEN_DB},
]


def typ_index(werk: int, kurz: str) -> int:
    """Index eines Typs im Regelwerk über seinen Kurznamen ("Gel 4", "A-GEL 2")"""
    for i, t in enumerate(REGELWERKE[werk]["typen"]):
        if t["kurz"] == kurz:
            return i
    raise ValueError(f"Typ {kurz!r} gibt es im Regelwerk {REGELWERKE[werk]['kurz']} nicht")


def verank_passt(v: dict, t: dict) -> bool:
    """Ob eine Verankerung unter diesem Typ wählbar ist (verankPasst in Gely)"""
    if v["id"] == "keine":
        return True
    if t.get("eigenerFuss"):
        return v["id"] == t["eigenerFuss"]
    if v.get("fundament"):
        return False
    if v.get("gfk"):
        return bool(t.get("gfk"))
    if v.get("stahl"):
        return not t.get("gfk")
    return True


def verank_liste(werk: int, t: dict) -> list[dict]:
    """Die wählbaren Verankerungen für Regelwerk und Typ"""
    return [v for v in (REGELWERKE[werk]["verank"] or [VERANK_KEINE]) if verank_passt(v, t)]

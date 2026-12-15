"""Mörtelbett (Gel 14) bis auf eine gewählte Fläche, ohne Allplan.

Ohne Fläche endet das Bett nach einer Mörtelfuge (wie in Gely). Ist in der
Palette eine Fläche gewählt (Gelände, Kappe, Körper), läuft es unter jedem
Pfosten mit denselben 45°-Flanken weiter nach unten und wird an der Fläche
abgeschnitten. Oberseite, Fußplatte, Dübel und Pfosten bleiben, wo sie sind.

Die Fläche kommt als Objekt mit zwei Methoden (in Allplan: flaeche.py):
  hoehe(x, y)          → z der Fläche lotrecht unter/über (x, y) oder None
  schneiden(geo, oben) → der Körper oberhalb der Fläche, der den Punkt oben
                         (Mitte der Oberseite) enthält, oder None
So lässt sich der Ablauf auch ohne Allplan prüfen.
"""
from __future__ import annotations

from .regeln.abbilden import prisma_flaechen

Vek = tuple[float, float, float]

# Unter dieser Höhe über der Fläche (mm) gilt die Fläche als „nicht unter OK Mörtel“
MIN_HOEHE = 1.0


def mitte_oben(k: dict) -> Vek:
    """Mitte der Oberseite des Betts (Schwerpunkt der Eckpunkte)"""
    ring = prisma_flaechen(k, 4, 4)["ende"][0]
    n = len(ring)
    return (sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n, sum(p[2] for p in ring) / n)


def tiefer(k: dict, mehr: float) -> dict:
    """Dasselbe Bett, um mehr (mm, entlang seiner Achse) nach unten verlängert.
    Die Oberseite bleibt; die Unterseite wird je Seite um mehr breiter, die
    Flanken bleiben also unter 45°."""
    if mehr <= 0:
        return k
    z = k["z"]
    neu = dict(k)
    neu["o"] = [k["o"][i] - mehr * z[i] for i in range(3)]
    neu["tiefe"] = k["tiefe"] + mehr
    neu["fase"] = (k.get("fase") or 0.0) + mehr
    return neu


# Liegt die Fläche unter dem Bett tiefer als das unter OK Mörtel (mm), wird
# nicht verlängert, sondern gemeldet – meist ist dann die falsche Fläche gewählt
GRENZE_TIEFE = 300.0


def _mit_mitten(ring: list) -> list:
    """Ecken und Kantenmitten eines Rings"""
    return list(ring) + [[(a[i] + b[i]) / 2 for i in range(3)] for a, b in zip(ring, ring[1:] + ring[:1])]


def stellen(k: dict, oben: Vek) -> list:
    """Wo die Fläche abgefragt wird: Mitte, Ecken und Kantenmitten der Oberseite
    (OK Mörtel) und der Unterseite des normalen Betts – je mit der Höhe von
    OK Mörtel darüber"""
    f = prisma_flaechen(k, 4, 4)
    top = _mit_mitten(f["ende"][0])
    unten = _mit_mitten(f["anfang"][0])
    # Unter jedem Punkt der Unterseite gilt OK Mörtel des Punkts darüber (gleiche Stelle im Ring)
    return [(p[0], p[1], p[2]) for p in [oben] + top] + \
           [(u[0], u[1], t[2]) for u, t in zip(unten, top)]


def tiefste_stelle(k: dict, flaeche, oben: Vek) -> float:
    """Wie weit die Fläche unter dem normalen Bett höchstens unter OK Mörtel liegt (mm)"""
    tiefe = 0.0
    for x, y, zo in stellen(k, oben):
        z = flaeche.hoehe(x, y)
        if z is not None:
            tiefe = max(tiefe, zo - z)
    return tiefe


def unter_flaeche(k: dict, flaeche) -> bool:
    """Liegt die Unterseite des Betts (Ecken und Kantenmitten) überall unter der
    Fläche? Wo die Fläche fehlt, zählt der Punkt nicht."""
    ring = prisma_flaechen(k, 4, 4)["anfang"][0]
    punkte = list(ring) + [[(a[i] + b[i]) / 2 for i in range(3)] for a, b in zip(ring, ring[1:] + ring[:1])]
    for p in punkte:
        z = flaeche.hoehe(p[0], p[1])
        if z is not None and p[2] >= z:
            return False
    return True


def noetige_tiefe(k: dict, flaeche, ab: float | None = None) -> float | None:
    """Wie tief das Bett unter seine Oberseite reichen muss (mm, entlang seiner
    Achse), damit seine Unterseite ganz unter der Fläche liegt – an einem Hang
    trifft die 45°-Flanke abfallendes Gelände erst weiter außen. Bis 1 mm genau;
    None, wenn auch GRENZE_TIEFE + 1 mm nicht reicht (tiefer wird nie gebaut).
    Gesucht wird ab der tiefsten Stelle der Fläche unter dem normalen Bett
    (ab, sonst tiefste_stelle), schrittweise doppelt so weit, dann halbiert."""
    if unter_flaeche(k, flaeche):
        return k["tiefe"]
    deckel = GRENZE_TIEFE + 1.0
    lo = k["tiefe"]
    if ab is None:
        ab = tiefste_stelle(k, flaeche, mitte_oben(k))
    # Reicht schon die tiefste Stelle, liegt die Lösung darüber: dann von der Mörtelfuge aus
    if lo < ab < deckel and not unter_flaeche(tiefer(k, ab - k["tiefe"]), flaeche):
        lo = ab
    schritt = 4.0
    hi = min(lo + schritt, deckel)
    while not unter_flaeche(tiefer(k, hi - k["tiefe"]), flaeche):
        if hi >= deckel:
            return None
        schritt *= 2
        lo, hi = hi, min(hi + schritt, deckel)
    while hi - lo > 1.0:
        m = (lo + hi) / 2
        if unter_flaeche(tiefer(k, m - k["tiefe"]), flaeche):
            hi = m
        else:
            lo = m
    # Knapp über der Grenze: reicht genau GRENZE_TIEFE, gilt das (sonst entschiede die Halbierung)
    if lo < GRENZE_TIEFE < hi and unter_flaeche(tiefer(k, GRENZE_TIEFE - k["tiefe"]), flaeche):
        return GRENZE_TIEFE
    return hi


def auf_flaeche(k: dict, flaeche, bauen):
    """Ein Mörtelbett auf die Fläche. bauen(k) macht aus dem Bett einen Körper
    relativ zum Nullpunkt der Bahn; die Fläche steht in denselben Koordinaten.
    Gibt (Körper, Grund) zurück; Grund ist None, wenn es geklappt hat, sonst
    "fehlt", "darueber", "duenn", "zutief" oder "schnitt" – dann ist der Körper das normale Bett –
    (scheitert die Höhenabfrage der Fläche mit einem Fehler, setzt der Aufrufer "hoehe") –
    oder "ebene": geschnitten, aber nur mit der Ersatzebene unter der Mitte (flaeche.ebene),
    weil der Schnitt mit der Fläche selbst nicht ging."""
    oben = mitte_oben(k)
    # Die Fläche muss unter dem ganzen Bett da sein (auch am Rand eines DGM) …
    abstaende = []
    for x, y, zo in stellen(k, oben):
        z = flaeche.hoehe(x, y)
        if z is None:
            return bauen(k), "fehlt"
        abstaende.append(zo - z)
    # … überall unter OK Mörtel (sonst steckt die Fußplatte darin) …
    if min(abstaende[:9]) < MIN_HOEHE:
        return bauen(k), "darueber"
    # … mindestens so tief wie die Mörtelfuge (sonst würde das Bett dünner) …
    if min(abstaende) < k["tiefe"] - MIN_HOEHE:
        return bauen(k), "duenn"
    # … und höchstens GRENZE_TIEFE darunter
    if max(abstaende) > GRENZE_TIEFE:
        return bauen(k), "zutief"
    # Die Flanken treffen die Fläche am Hang erst weiter außen: auch dort höchstens GRENZE_TIEFE
    t = noetige_tiefe(k, flaeche, max(0.0, max(abstaende)))
    if t is None or t > GRENZE_TIEFE:
        return bauen(k), "zutief"
    geo = bauen(tiefer(k, t + 1.0 - k["tiefe"]))
    teil = flaeche.schneiden(geo, oben) if geo is not None else None
    if teil is None:
        return bauen(k), "schnitt"
    return teil, ("ebene" if getattr(flaeche, "ebene", False) else None)


GRUENDE = {"fehlt": "Fläche fehlt unter Pfosten",
           "darueber": "Fläche liegt über OK Mörtel bei Pfosten",
           "duenn": "Fläche näher an OK Mörtel als die Mörtelfuge bei Pfosten",
           "zutief": f"Fläche mehr als {GRENZE_TIEFE / 10:.0f} cm unter OK Mörtel bei Pfosten",
           "schnitt": "Schnitt mit der Fläche ging nicht bei Pfosten",
           # Ein Fehler beim Abfragen der Höhe (flaeche.HoeheFehler, gesetzt in gelaender.py)
           "hoehe": "Höhe auf der Fläche ging nicht bei Pfosten",
           # Eine Fläche des Netzes ist nicht in Dreiecke zerlegbar (flaeche.FlaecheUnbrauchbar)
           "unbrauchbar": "Fläche unbrauchbar (entartete Teilfläche) bei Pfosten"}

# Kein normales Bett: geschnitten, aber nur mit einer Ebene
EBENE = "Nur mit Ersatzebene geschnitten bei Pfosten"


def meldung(gruende: list[tuple[str, int]]) -> str:
    """Kurze Meldung, je Grund eine Zeile mit den Pfostennummern; leer, wenn
    alles geklappt hat. ("ungueltig", 0): die Fläche taugt als Ganzes nicht,
    ("geloescht", 0): das gewählte Element gibt es nicht mehr."""
    if any(g == "geloescht" for g, _ in gruende):
        return "Die Fläche für das Mörtelbett gibt es nicht mehr.\nDas Mörtelbett ist normal gebaut."
    if any(g == "ungueltig" for g, _ in gruende):
        return "Die Fläche für das Mörtelbett lässt sich nicht nutzen.\nDas Mörtelbett ist normal gebaut."
    zeilen = []
    for grund, text in GRUENDE.items():
        nr = [n for g, n in gruende if g == grund]
        if nr:
            zeilen.append(f"{text} {', '.join(str(n) for n in nr)}.")
    if zeilen:
        zeilen.append("Dort ist das Mörtelbett normal gebaut.")
    nr = [n for g, n in gruende if g == "ebene"]
    if nr:
        zeilen.append(f"{EBENE} {', '.join(str(n) for n in nr)}.")
    return "\n".join(zeilen)

"""Bauteile auf die Bahn legen – 1:1 aus Gely (segmentiere, ifcErzeugen), ohne Allplan.

    teile = bauteile(r)                          # gestreckt: x längs, y quer, z hoch
    koerper = abbilden(teile, r["achsen"], r["h"], bahn)

bahn kommt aus bahn.py. Jeder Körper ist ein Wörterbuch in Weltkoordinaten
(mm, ab dem Nullpunkt der Bahn) – genau das, was Gely ins IFC schreibt, nur
ohne IFC:

  Extrusion (gerades Prisma, auch Rohr):
    {"art": "extrusion", "nr": Index des Teils nach segmentiere(), "name": ...,
     "profil": Profil (siehe unten), in der Ebene durch "o" mit den Achsen x, y,
     "o": Ursprung, "x": Profilachse X, "y": Profilachse Y (= z × x),
     "z": Extrusionsrichtung, alle Einheitsvektoren,
     "tiefe": Länge der Extrusion längs z,
     "schnitte": [{"punkt": p, "normale": n, "weg": -1 | 1, "ende": "anfang" | "ende",
                   "teil": True (nur, wenn er nicht den ganzen Querschnitt trifft)}],
     "abzug": [Extrusion, ...]}
    Der Körper ist das Prisma {o + a·x + b·y + t·z | (a, b) im Profil, 0 ≤ t ≤ tiefe},
    minus jeder Halbraum aus "schnitte", minus jeder Körper aus "abzug".
    weg = -1 entfernt die Seite entgegen der Normalen ((q − p)·n < 0), weg = 1
    die Seite, in die sie zeigt. "ende" sagt, welche Stirnfläche der Schnitt
    ersetzt (Gehrung am Stoß, Fuß auf der Kappe, Kopf unter dem Handlauf).
    "abzug" sind volle Zylinder geschweißter Rundrohre (Rohrstoß).

  Drehung (Viertelbogen, Gel 7 und Rohrschlaufe):
    {"art": "drehung", "nr", "name", "profil": Kreis mit "mitte",
     "o", "x", "y", "z", "drehpunkt": Punkt der Drehachse (= o),
     "drehachse": Richtung, "winkel": 1.5707963 rad (so schreibt Gely ihn),
     geneigt 1.5707963 ∓ neig (Endbogen auf einer Böschung)}
    Das Kreisprofil liegt in der Ebene (o; x, y) und wird rechtsdrehend um die
    Drehachse gedreht.

  Profile (2D in x/y des Körpers):
    {"typ": "rechteck", "bx", "by"}            Mitte im Ursprung, bx längs x
    {"typ": "rechteckhohl", "bx", "by", "wand", "ri", "ra"}   Eckradien innen/außen
    {"typ": "kreis", "r"}  /  {"typ": "kreishohl", "r", "wand"}   optional "mitte": [a, b]
    {"typ": "polygon", "aussen": [[a, b], ...], "innen": [[[a, b], ...]]}
                                               ohne wiederholten Schlusspunkt

Für ein Polyhedron in Allplan: prisma_flaechen() rechnet daraus die beiden
Stirnflächen als 3D-Punktringe (Außenring, dann Löcher), Punkt i des
Anfangs gehört zu Punkt i des Endes – die Mantelflächen sind die Vierecke
dazwischen. Kreise und Eckradien werden dafür in Sehnen zerlegt.
"""
from __future__ import annotations

import math

from .bahn import js_hypot

# Überlänge über den Stoß hinaus; die Gehrungsebene schneidet sie wieder ab
UEBERLAENGE = 60
# Der Drehwinkel der Viertelbögen, wie Gely ihn ins IFC schreibt (nicht genau π/2)
VIERTEL = 1.5707963


# ---------------------------------------------------------------------------
# Vektoren und Rahmen
# ---------------------------------------------------------------------------

def v_sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def v_len(a):
    return js_hypot(a[0], a[1], a[2])


def v_norm(a):
    ln = v_len(a) or 1
    return [a[0] / ln, a[1] / ln, a[2] / ln]


def v_kreuz(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def tr_punkt(tab: list, u: float) -> list:
    """Punkt bei Bogenlänge u, linear; außerhalb tangential verlängert"""
    n = len(tab)

    def weiter(a, b, u):
        f = (u - a[0]) / (b[0] - a[0])
        return [a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2]), a[3] + f * (b[3] - a[3])]

    if u <= tab[0][0]:
        return weiter(tab[0], tab[1], u) if n > 1 else [tab[0][1], tab[0][2], tab[0][3]]
    if u >= tab[n - 1][0]:
        return weiter(tab[n - 1], tab[n - 2], u) if n > 1 else [tab[n - 1][1], tab[n - 1][2], tab[n - 1][3]]
    lo, hi = 0, n - 1
    while hi - lo > 1:
        m = (lo + hi) >> 1
        if tab[m][0] <= u:
            lo = m
        else:
            hi = m
    a, b = tab[lo], tab[hi]
    f = (u - a[0]) / (b[0] - a[0])
    return [a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2]), a[3] + f * (b[3] - a[3])]


def tr_normale(tab: list, u: float) -> list:
    """Flächennormale der Kappe bei u; Tabellen ohne Normalen liefern senkrecht"""
    if not tab or len(tab[0]) < 7:
        return [0, 0, 1]
    n = len(tab)
    if u <= tab[0][0]:
        return [tab[0][4], tab[0][5], tab[0][6]]
    if u >= tab[n - 1][0]:
        return [tab[n - 1][4], tab[n - 1][5], tab[n - 1][6]]
    lo, hi = 0, n - 1
    while hi - lo > 1:
        m = (lo + hi) >> 1
        if tab[m][0] <= u:
            lo = m
        else:
            hi = m
    a, b = tab[lo], tab[hi]
    f = (u - a[0]) / (b[0] - a[0])
    roh = [a[4] + f * (b[4] - a[4]), a[5] + f * (b[5] - a[5]), a[6] + f * (b[6] - a[6])]
    ln = js_hypot(*roh) or 1
    return [roh[0] / ln, roh[1] / ln, roh[2] / ln]


def _rahmen(o, ex, ez, laenge=None):
    return {"o": o, "ex": ex, "ey": v_kreuz(ez, ex), "ez": ez, "laenge": laenge}


def eck_tangente(tab: list, u: float, d: float) -> tuple[list, bool]:
    """Tangente für Pfosten und Fuß, an einer Ecke um 45° gedreht, wenn beide
    Holme so gerader auf Flächen des Pfostens treffen (höchstens 22,5° schräg)
    statt auf seine Kante – wie eckTangente in Gely. Gibt (v, gedreht); gedreht
    ist v waagerecht, rahmen_kappe hebt es lotrecht in die Kappenebene."""
    a, p, b = tr_punkt(tab, u - d), tr_punkt(tab, u), tr_punkt(tab, u + d)
    v = v_sub(b, a)
    l_a = js_hypot(p[0] - a[0], p[1] - a[1])
    l_b = js_hypot(b[0] - p[0], b[1] - p[1])
    if l_a < 1e-9 or l_b < 1e-9:
        return v, False
    c = max(-1, min(1, ((p[0] - a[0]) * (b[0] - p[0]) + (p[1] - a[1]) * (b[1] - p[1])) / (l_a * l_b)))
    h = math.acos(c) / 2
    f = math.fmod(h, math.pi / 2)
    if min(f, math.pi / 2 - f) <= math.pi / 8 + 1e-9:
        return v, False
    w = math.sqrt(0.5)
    return [v[0] * w - v[1] * w, v[0] * w + v[1] * w, 0], True


def rahmen_lot(tab: list, u: float, richtung: list | None = None) -> dict:
    """Lotrechter Rahmen: X waagerechte Tangente, Z senkrecht (Pfosten, Querteile).
    richtung (waagerecht): statt der Tangente – Kurzpfosten von Gel 5 (halb_richtung)"""
    d = 50
    p = tr_punkt(tab, u)
    v = richtung if richtung else eck_tangente(tab, u, d)[0]
    ex = v_norm([v[0], v[1], 0])
    return _rahmen(p, ex, [0, 0, 1])


def rahmen_kappe(tab: list, u: float, richtung: list | None = None) -> dict:
    """Rahmen in der Kappenebene: Z Flächennormale (Mörtel, Fußplatte, Dübel …)"""
    d = 50
    p = tr_punkt(tab, u)
    ez = v_norm(tr_normale(tab, u))
    # an der Ecke wie der Pfosten gedreht; eine vorgegebene Richtung ist waagerecht wie eine gedrehte
    v, gedreht = (richtung, True) if richtung else eck_tangente(tab, u, d)
    # Gedreht (waagerecht): lotrecht in die Kappenebene heben, Fuß und Pfosten im Grundriss gleich
    if gedreht and abs(ez[2]) > 1e-9:
        v = [v[0], v[1], -(ez[0] * v[0] + ez[1] * v[1]) / ez[2]]
    s = v[0] * ez[0] + v[1] * ez[1] + v[2] * ez[2]
    ex = v_norm(v_sub(v, [ez[0] * s, ez[1] * s, ez[2] * s]))
    return _rahmen(p, ex, ez)


def rahmen_bahn(tab: list, u1: float, u2: float) -> dict:
    """Rahmen längs der Sehne u1 → u2, Z so senkrecht wie möglich"""
    p = tr_punkt(tab, u1)
    q = tr_punkt(tab, u2)
    s = v_sub(q, p)
    ln = v_len(s)
    ex = v_norm(s)
    ez = v_norm(v_sub([0, 0, 1], [c * ex[2] for c in ex]))
    return _rahmen(p, ex, ez, ln)


def feld_grenzen(achsen: list, knicke: list | None, teile: list | None = None) -> list:
    """Pfostenachsen, Knicke und die Enden der tragenden Längsteile (ab 100 mm,
    also ohne Laschen) – dort endet die Sehne, an der stehende Teile hängen.
    Zusammenfallendes einmal."""
    enden = []
    for q in teile or []:
        art = q.get("art")
        laengs = art == "profil" or (art == "quader" and q["dx"] > q["dz"]
                                     and q.get("achse") != "y" and q.get("achse") != "z")
        ln = q["laenge"] if art == "profil" else q.get("dx", 0)
        if laengs and ln >= 100:
            enden += [q["x"], q["x"] + ln]
    sortiert = sorted(list(achsen) + list(knicke or []) + enden)
    return [g for i, g in enumerate(sortiert) if i == 0 or g - sortiert[i - 1] > 1]


def feld_bei(grenzen: list | None, u: float) -> tuple | None:
    """Das Feld (a, b), in dem u liegt – None außerhalb und auf einer Grenze"""
    if not grenzen or len(grenzen) < 2:
        return None
    lo, hi = 0, len(grenzen) - 1
    if u <= grenzen[0] + 1 or u >= grenzen[hi] - 1:
        return None
    while hi - lo > 1:
        m = (lo + hi) >> 1
        if grenzen[m] <= u:
            lo = m
        else:
            hi = m
    a, b = grenzen[lo], grenzen[hi]
    return (a, b) if a + 1 < u < b - 1 else None


def rahmen_sehne(tab: list, u: float, grenzen: list | None, richtung: list | None = None) -> dict:
    """Lotrechter Rahmen bei u auf der Sehne des Feldes – stehende Teile im Feld
    gehören zu Holm und Handlauf, und die laufen als Sehne. Außerhalb der Felder
    und auf einer Grenze der lotrechte Rahmen auf der Kurve."""
    F = feld_bei(grenzen, u)
    if not F:
        return rahmen_lot(tab, u, richtung)
    A = tr_punkt(tab, F[0])
    B = tr_punkt(tab, F[1])
    s = v_sub(B, A)
    if math.hypot(s[0], s[1]) < 1e-9:
        return rahmen_lot(tab, u, richtung)
    f = (u - F[0]) / (F[1] - F[0])
    ex = v_norm([s[0], s[1], 0])
    return _rahmen([A[0] + f * s[0], A[1] + f * s[1], A[2] + f * s[2]], ex, [0, 0, 1])


def halb_richtung(tab: list, achsen: list, knicke: list | None, u: float) -> list | None:
    """Gel 5: Richtung des Kurzpfostens in der Winkelhalbierenden der beiden Holmsehnen – halbRichtung
    in Gely (Entscheidung des Nutzers, 09.12.2026). Der Holm ist auf die Kurzpfosten geschweißt
    (RiZ Gel 5, a4) und gehrt am Pfosten in dieser Ebene. Endpfosten: Sehne ihres einen Feldes.
    Nachbarn: nächste Pfostenachse oder ein Knick dazwischen. Am Knick selbst (Ecke) None – dort gilt
    eck_tangente, sonst würde doppelt gedreht. Waagerecht."""
    k_liste = list(knicke or [])
    if any(abs(k - u) <= 1 for k in k_liste):
        return None
    a = b = None
    for g in list(achsen) + k_liste:
        if g < u - 1 and (a is None or g > a):
            a = g
        if g > u + 1 and (b is None or g < b):
            b = g
    p = tr_punkt(tab, u)

    def richt(x, y):
        dx, dy = y[0] - x[0], y[1] - x[1]
        ln = js_hypot(dx, dy)
        return None if ln < 1e-9 else [dx / ln, dy / ln]

    t1 = None if a is None else richt(tr_punkt(tab, a), p)
    t2 = None if b is None else richt(p, tr_punkt(tab, b))
    if not t1 and not t2:
        return None
    v = [t1[0] + t2[0], t1[1] + t2[1]] if t1 and t2 else (t1 or t2)
    ln = js_hypot(v[0], v[1])
    return None if ln < 1e-9 else [v[0] / ln, v[1] / ln, 0]


def end_neigung(tab: list | None, achsen: list) -> dict | None:
    """Neigung an beiden Enden, je vom Endpfosten zum nächsten Pfosten (rad,
    positiv = steigt nach innen) – für bauteile() auf einer Bahn (endNeigung)"""
    n = len(achsen) - 1
    if not tab or n < 1:
        return None

    def w(u1, u2):
        a, b = tr_punkt(tab, u1), tr_punkt(tab, u2)
        return math.atan2(b[2] - a[2], js_hypot(b[0] - a[0], b[1] - a[1]))

    return {"L": w(achsen[0], achsen[1]), "R": w(achsen[n], achsen[n - 1])}


def dreh_von(dA, dB, v):
    """v um dieselbe Achse und denselben Winkel drehen, die dA in dB überführen"""
    achse = v_kreuz(dA, dB)
    ln = v_len(achse)
    if ln < 1e-12:
        return v
    k = [achse[0] / ln, achse[1] / ln, achse[2] / ln]
    c = max(-1, min(1, dA[0] * dB[0] + dA[1] * dB[1] + dA[2] * dB[2]))
    w = math.acos(c)
    s = math.sin(w)
    cc = math.cos(w)
    kv = v_kreuz(k, v)
    kp = k[0] * v[0] + k[1] * v[1] + k[2] * v[2]
    return [v[0] * cc + kv[0] * s + k[0] * kp * (1 - cc),
            v[1] * cc + kv[1] * s + k[1] * kp * (1 - cc),
            v[2] * cc + kv[2] * s + k[2] * kp * (1 - cc)]


def bahn_laeufe(tab: list, knicke: list | None) -> list:
    """Die Abschnitte zwischen den Knicken, die Hochrichtung durchgereicht"""
    ende = tab[-1][0]
    g = [0] + [k for k in (knicke or []) if 1 < k < ende - 1] + [ende]
    aus = []
    for i in range(len(g) - 1):
        if g[i + 1] - g[i] < 1:
            continue
        B = rahmen_bahn(tab, g[i], g[i + 1])
        ez = dreh_von(aus[-1]["ex"], B["ex"], aus[-1]["ez"]) if aus else B["ez"]
        aus.append({"von": g[i], "bis": g[i + 1], "ex": B["ex"], "ez": ez})
    return aus


def abb(R: dict, x: float, y: float, z: float) -> list:
    """Punkt aus dem Rahmen in die Welt"""
    return [R["o"][0] + R["ex"][0] * x + R["ey"][0] * y + R["ez"][0] * z,
            R["o"][1] + R["ex"][1] * x + R["ey"][1] * y + R["ez"][1] * z,
            R["o"][2] + R["ex"][2] * x + R["ey"][2] * y + R["ez"][2] * z]


def dreh(R: dict, d) -> list:
    """Richtung aus dem Rahmen in die Welt"""
    return [R["ex"][0] * d[0] + R["ey"][0] * d[1] + R["ez"][0] * d[2],
            R["ex"][1] * d[0] + R["ey"][1] * d[1] + R["ez"][1] * d[2],
            R["ex"][2] * d[0] + R["ey"][2] * d[1] + R["ez"][2] * d[2]]


# ---------------------------------------------------------------------------
# Zerlegen
# ---------------------------------------------------------------------------

def _an_knick(knicke, achsen, x) -> bool:
    """Nur an einer Ecke: Knick mit Pfosten auf beiden Seiten (nicht am Endpfosten)"""
    return (any(abs(k - x) <= 1 for k in knicke or []) and any(g < x - 1 for g in achsen)
            and any(g > x + 1 for g in achsen))


def segmentiere(teile: list, achsen: list, knicke: list | None) -> list:
    """Längs laufende Teile an jeder Pfostenachse und jedem Knick der Bahn
    zerlegen. Jedes Stück merkt sich seine Nachbarn (sVorVon, sNachBis) –
    daraus wird die Gehrung am Stoß."""
    sortiert = sorted(list(achsen) + list(knicke or []))
    grenzen = [g for i, g in enumerate(sortiert) if i == 0 or g - sortiert[i - 1] > 1]
    aus = []
    for q in teile:
        art = q.get("art")
        if art == "profil":
            laengs = True
        elif art == "quader":
            laengs = q["dx"] > q["dz"] and q.get("achse") != "y" and q.get("achse") != "z"
        else:
            laengs = False
        if not laengs:
            aus.append(q)
            continue
        x1 = q["x"]
        x2 = x1 + (q["laenge"] if art == "profil" else q["dx"])
        if x2 - x1 <= 1:
            aus.append(q)
            continue
        schnitte = [x1] + [g for g in grenzen if x1 + 1 < g < x2 - 1] + [x2]
        # Endet das Teil genau an einer Ecke (Holme), merkt es sich den Nachbarlauf:
        # gerades Ende an der Pfostenachse, die Gehrung schneidet nur innen weg
        vor = [g for g in grenzen if g < x1 - 1] if _an_knick(knicke, achsen, x1) else []
        nach = [g for g in grenzen if g > x2 + 1] if _an_knick(knicke, achsen, x2) else []
        for i in range(len(schnitte) - 1):
            a, b = schnitte[i], schnitte[i + 1]
            s = dict(q)
            s.update({"x": a, "sVon": a, "sBis": b,
                      "sVorVon": schnitte[i - 1] if i > 0 else None,
                      "sNachBis": schnitte[i + 2] if i < len(schnitte) - 2 else None,
                      "sEckeVor": vor[-1] if i == 0 and vor else None,
                      "sEckeNach": nach[0] if i == len(schnitte) - 2 and nach else None})
            if art == "profil":
                s["laenge"] = b - a
            else:
                s["dx"] = b - a
            aus.append(s)
    return aus


# ---------------------------------------------------------------------------
# Rohrstöße (rohrStoesse in Gely)
# ---------------------------------------------------------------------------

def rohr_stoesse(teile: list) -> dict:
    """Gerade Rundrohre und ihre Stöße. rohre: je Rohr {"i": Index in teile,
    steht, rad, ym, x1, x2, z1, z2, ax, az} (an einer Flanke endende bis zur
    Achse verlängert); paare: {"v", "h", "zu", "von"} als Indizes in rohre –
    zu ist das Rohr, das am Stoß geschnitten wird."""
    EPS = 1e-6
    rohre = []
    for i, q in enumerate(teile):
        p = q.get("profil")
        if not (q.get("art") == "quader" and p and p.get("typ") == "kreishohl"
                and q["dx"] > 0 and q["dz"] > 0 and abs(q["dx"] - q["dz"]) > EPS):
            continue
        steht = q["dz"] > q["dx"]
        rohre.append({"i": i, "steht": steht, "rad": (q["dx"] if steht else q["dz"]) / 2,
                      "ym": q["y"] + q["dy"] / 2, "x1": q["x"], "x2": q["x"] + q["dx"],
                      "z1": q["z"], "z2": q["z"] + q["dz"],
                      "ax": q["x"] + q["dx"] / 2, "az": q["z"] + q["dz"] / 2})
    if len(rohre) < 2:
        return {"rohre": rohre, "paare": []}
    for p in rohre:
        for o in rohre:
            if p["steht"] == o["steht"] or abs(o["ym"] - p["ym"]) > 1 or p["rad"] > o["rad"] + EPS:
                continue
            if not p["steht"] and p["z1"] >= o["z1"] - EPS and p["z2"] <= o["z2"] + EPS:
                if abs(p["x1"] - o["x2"]) < 0.01:
                    p["x1"] = o["ax"]
                if abs(p["x2"] - o["x1"]) < 0.01:
                    p["x2"] = o["ax"]
            if p["steht"] and p["x1"] >= o["x1"] - EPS and p["x2"] <= o["x2"] + EPS:
                if abs(p["z1"] - o["z2"]) < 0.01:
                    p["z1"] = o["az"]
                if abs(p["z2"] - o["z1"]) < 0.01:
                    p["z2"] = o["az"]

    def weiter(p, s, an):
        for o in rohre:
            if o is p or o["steht"] != p["steht"] or abs(o["ym"] - p["ym"]) > 1 or not abs(o["rad"] - p["rad"]) < 0.01:
                continue
            if p["steht"]:
                if abs(o["ax"] - p["ax"]) < 0.01 and abs((o["z2"] if s < 0 else o["z1"]) - an) < 0.01:
                    return True
            elif abs(o["az"] - p["az"]) < 0.01 and abs((o["x2"] if s < 0 else o["x1"]) - an) < 0.01:
                return True
        return False

    def endet_in(p, lo, hi):
        e1, e2 = (p["z1"], p["z2"]) if p["steht"] else (p["x1"], p["x2"])
        return ((lo + EPS < e1 < hi - EPS and not weiter(p, -1, e1)) or
                (lo + EPS < e2 < hi - EPS and not weiter(p, 1, e2)))

    paare = []
    for iv, v in enumerate(rohre):
        for ih, h in enumerate(rohre):
            if not v["steht"] or h["steht"] or abs(v["ym"] - h["ym"]) > 1:
                continue
            if not (h["x1"] < v["x2"] - EPS and h["x2"] > v["x1"] + EPS and
                    v["z1"] < h["z2"] - EPS and v["z2"] > h["z1"] + EPS):
                continue
            h_endet = endet_in(h, v["x1"], v["x2"])
            v_endet = endet_in(v, h["z1"], h["z2"])
            if h_endet and not v_endet:
                zu = ih
            elif v_endet and not h_endet:
                zu = iv
            else:
                zu = iv if v["rad"] < h["rad"] - EPS else ih
            paare.append({"v": iv, "h": ih, "zu": zu, "von": ih if zu == iv else iv})
    return {"rohre": rohre, "paare": paare}


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def profil_bauen(profil: dict | None, bx: float, by: float) -> dict:
    """profilBauen() in Gely: Hohlprofile, wo die RiZ eine Wanddicke angibt"""
    q = profil or {}
    typ = q.get("typ")
    if typ == "kreishohl":
        return {"typ": "kreishohl", "r": q["d"] / 2, "wand": q["wand"]}
    if typ == "kreis":
        return {"typ": "kreis", "r": q["d"] / 2}
    if typ == "sechskant":
        R = q["sw"] / math.sqrt(3)
        pkt = []
        for k in range(6):
            w = math.pi / 6 + k * math.pi / 3
            pkt.append([R * math.cos(w), R * math.sin(w)])
        return {"typ": "polygon", "aussen": pkt, "innen": []}
    if typ == "rechteckhohl" and min(bx, by) > 2 * q["wand"]:
        ra = min(q.get("ra") or 0, min(bx, by) / 2)
        ri = min(q.get("ri") or 0, (min(bx, by) - 2 * q["wand"]) / 2)
        return {"typ": "rechteckhohl", "bx": bx, "by": by, "wand": q["wand"], "ri": ri, "ra": ra}
    return {"typ": "rechteck", "bx": bx, "by": by}


def _kontur_ring(punkte):
    # Gely: Punkt [y, zr] wird (zr, −y) in der Profilebene
    return [[p[1], -p[0]] for p in punkte]


def kontur_profil(kontur) -> dict:
    """Kantprofil des Handlaufs (art "profil")"""
    if isinstance(kontur, dict) and kontur.get("aussen"):
        return {"typ": "polygon", "aussen": _kontur_ring(kontur["aussen"]), "innen": [_kontur_ring(kontur["innen"])]}
    return {"typ": "polygon", "aussen": _kontur_ring(kontur), "innen": []}


# ---------------------------------------------------------------------------
# Abbilden (ifcErzeugen in Gely, ohne IFC)
# ---------------------------------------------------------------------------

def abbilden(teile: list, achsen: list, h: float | None, bahn: dict, halbierende: bool = True) -> list:
    """Alle Bauteile auf die Bahn legen. teile wie bauteile(r) sie liefert,
    achsen = r["achsen"], h = r["h"] (bestimmt die Überlänge am Knick).
    halbierende: Kurzpfosten von Gel 5 in der Winkelhalbierenden (wie Gely); False
    für ein Geländer aus der Zeit davor, das beim Neurechnen bleiben soll, wie es war.
    Gibt eine Liste von Körpern zurück, siehe oben, in derselben Reihenfolge
    wie die Körper in Gelys IFC."""
    TR = bahn["punkte"]
    knicke = bahn.get("knicke")
    GRENZEN = feld_grenzen(achsen, knicke, teile)
    teile = segmentiere(teile, achsen, knicke)
    if not teile:
        return []
    LAEUFE = bahn_laeufe(TR, knicke)

    def halb(q, u):
        """Gel 5: Kurzpfosten und was zu ihm gehört in der Winkelhalbierenden (halb_richtung)"""
        return halb_richtung(TR, achsen, knicke, u) if halbierende and q.get("halbierende") else None

    def bahn_r(u1, u2):
        B = rahmen_bahn(TR, u1, u2)
        if len(LAEUFE) < 2:
            return B
        m = (u1 + u2) / 2
        L = next((x for x in LAEUFE if x["von"] - 1 <= m <= x["bis"] + 1), LAEUFE[-1])
        p = L["ez"][0] * B["ex"][0] + L["ez"][1] * B["ex"][1] + L["ez"][2] * B["ex"][2]
        ez = v_norm([L["ez"][0] - p * B["ex"][0], L["ez"][1] - p * B["ex"][1], L["ez"][2] - p * B["ex"][2]])
        return {"o": B["o"], "ex": B["ex"], "ey": v_kreuz(ez, B["ex"]), "ez": ez, "laenge": B["laenge"]}

    def setz_platz(o, axv, rfv, u, opt=None):
        ln = None
        if opt and opt.get("bis") is not None:          # längs laufendes Teil
            R = bahn_r(u, opt["bis"])
            mv = opt.get("mVor") or 0
            mn = opt.get("mNach") or 0
            # Höhe lotrecht abgesetzt, Querversatz im Rahmen der Sehne
            p = abb(R, -mv, o[1], 0)
            p = [p[0], p[1], p[2] + o[2]]
            ln = R["laenge"] + mv + mn
        elif opt and opt.get("kappe"):                  # liegt auf der Kappe
            R = rahmen_kappe(TR, u, opt.get("richtung"))
            p = abb(R, o[0] - u, o[1], o[2])
        else:                                           # steht lotrecht oder liegt quer
            R = rahmen_sehne(TR, u, GRENZEN, opt.get("richtung") if opt else None)   # im Feld auf der Sehne
            p = abb(R, o[0] - u, o[1], o[2])
        return {"o": p, "z": dreh(R, axv), "x": dreh(R, rfv), "len": ln}

    def richt(ua, ub):
        return v_norm(v_sub(tr_punkt(TR, ub), tr_punkt(TR, ua)))

    def teil_hoehe(q):
        return (q.get("zOben") or 0) if q.get("art") == "profil" else ((q.get("z") or 0) + (q.get("dz") or 0) / 2)

    def stoss_punkt(q, s):
        p = tr_punkt(TR, s)
        return [p[0], p[1], p[2] + teil_hoehe(q)]

    def schnitt(k, punkt, normale, flag_unten, teil=False):
        s = {"punkt": punkt, "normale": normale, "weg": -1 if flag_unten else 1}
        if teil:
            s["teil"] = True                            # trifft nur einen Teil des Querschnitts
        k["schnitte"].append(s)
        return k

    def gehren(k, q):
        if q.get("sVon") is None:
            return k
        d_selbst = richt(q["sVon"], q["sBis"])
        if q.get("sVorVon") is not None:
            d_vor = richt(q["sVorVon"], q["sVon"])
            n = v_norm([d_vor[0] + d_selbst[0], d_vor[1] + d_selbst[1], d_vor[2] + d_selbst[2]])
            schnitt(k, stoss_punkt(q, q["sVon"]), n, True)
        if q.get("sNachBis") is not None:
            d_nach = richt(q["sBis"], q["sNachBis"])
            n = v_norm([d_selbst[0] + d_nach[0], d_selbst[1] + d_nach[1], d_selbst[2] + d_nach[2]])
            schnitt(k, stoss_punkt(q, q["sBis"]), n, False)
        # Gerades Ende an einer Ecke: ohne Überlänge, die Gehrung nimmt nur die Innenseite.
        # Unter 0,5 mm Tiefe (fast gerader Knick) bliebe nur ein Splitter.
        def tief(d):
            c = max(-1, min(1, d[0] * d_selbst[0] + d[1] * d_selbst[1] + d[2] * d_selbst[2]))
            return (q.get("dy") or 0) / 2 * math.tan(math.acos(c) / 2) > 0.5

        if q.get("sEckeVor") is not None and tief(richt(q["sEckeVor"], q["sVon"])):
            d_vor = richt(q["sEckeVor"], q["sVon"])
            n = v_norm([d_vor[0] + d_selbst[0], d_vor[1] + d_selbst[1], d_vor[2] + d_selbst[2]])
            schnitt(k, stoss_punkt(q, q["sVon"]), n, True, True)
        if q.get("sEckeNach") is not None and tief(richt(q["sBis"], q["sEckeNach"])):
            d_nach = richt(q["sBis"], q["sEckeNach"])
            n = v_norm([d_selbst[0] + d_nach[0], d_selbst[1] + d_nach[1], d_selbst[2] + d_nach[2]])
            schnitt(k, stoss_punkt(q, q["sBis"]), n, False, True)
        return k

    ABSTAND_MAX = (h or 1100) + 200

    def ueber_mass(dA, dB):
        c = max(-1, min(1, dA[0] * dB[0] + dA[1] * dB[1] + dA[2] * dB[2]))
        dw = min(math.acos(c), 2.8)
        return UEBERLAENGE + ABSTAND_MAX * math.tan(dw / 2)

    def masse(q):
        if q.get("sVon") is None:
            return {}
        return {"mVor": ueber_mass(richt(q["sVorVon"], q["sVon"]), richt(q["sVon"], q["sBis"]))
                if q.get("sVorVon") is not None else 0,
                "mNach": ueber_mass(richt(q["sVon"], q["sBis"]), richt(q["sBis"], q["sNachBis"]))
                if q.get("sNachBis") is not None else 0}

    def fuss_und_kopf(k, u, my, mz, hoehe, auf_fuss, lot_fuss=False, lot_kopf=False, richtung=None):
        # Im Feld: Rahmen auf der Sehne, Kopf unter dem Holm desselben Feldes
        R = rahmen_sehne(TR, u, GRENZEN, richtung)
        F = feld_bei(GRENZEN, u)
        d = 100
        B = bahn_r(F[0], F[1]) if F else bahn_r(max(0, u - d), u + d)
        K = rahmen_kappe(TR, u, richtung) if auf_fuss else None
        p_fuss = abb(K, 0, my, mz) if K else abb(R, 0, my, mz)
        n_fuss = K["ez"] if K else (tr_normale(TR, u) if abs(mz) < 1 else B["ez"])
        # An einen Bogen (Gel 7, Marken lotFuss/lotKopf) schließt das Rohr waagerecht an,
        # wie der Bogen beginnt – sonst klafft auf Gefälle ein Keil
        if lot_fuss:
            n_fuss = [0, 0, 1]
        schnitt(k, p_fuss, n_fuss, True)
        schnitt(k, abb(R, 0, my, mz + hoehe), [0, 0, 1] if lot_kopf else B["ez"], False)
        return k

    def fundament_schnitt(k, u, my, mz):
        R = rahmen_lot(TR, u)
        K = rahmen_kappe(TR, u)
        schnitt(k, abb(R, 0, my, mz), [0, 0, 1], True)
        schnitt(k, abb(K, 0, my, 0), K["ez"], False)
        return k

    def extrusion(nr, name, profil, P, tiefe):
        z = P["z"]
        x = P["x"]
        return {"art": "extrusion", "nr": nr, "name": name, "profil": profil,
                "o": P["o"], "x": x, "y": v_kreuz(z, x), "z": z, "tiefe": tiefe,
                "schnitte": [], "abzug": []}

    def quader_roh(nr, q, prof_ersatz=None):
        laengs = False if q.get("achse") == "z" else q["dx"] >= q["dz"]
        if laengs:
            g = {"ax": [1, 0, 0], "ref": [0, 0, 1], "tiefe": q["dx"], "bx": q["dz"], "by": q["dy"],
                 "mx": q["x"], "my": q["y"] + q["dy"] / 2, "mz": q["z"] + q["dz"] / 2}
        else:
            g = {"ax": [0, 0, 1], "ref": [1, 0, 0], "tiefe": q["dz"], "bx": q["dx"], "by": q["dy"],
                 "mx": q["x"] + q["dx"] / 2, "my": q["y"] + q["dy"] / 2, "mz": q["z"]}
        prof = prof_ersatz or profil_bauen(q.get("profil"), g["bx"], g["by"])
        m = masse(q) if laengs else {}
        auf_kappe = (not laengs) and bool(q.get("kappe"))
        steht = (not laengs) and not auf_kappe
        U = (max(UEBERLAENGE, q["dx"] + q["dy"]) if q.get("lot") else UEBERLAENGE) if steht else 0
        if laengs:
            opt = {"bis": g["mx"] + q["dx"], "mVor": m.get("mVor"), "mNach": m.get("mNach")}
        elif auf_kappe:
            opt = {"kappe": True}
        else:
            opt = None
        # Teile der Verankerung im Rahmen ihrer Pfostenachse (an Ecken sonst verdreht)
        u = q["pfostenAchse"] if q.get("pfostenAchse") is not None else g["mx"]
        if not laengs:
            opt = dict(opt or {}, richtung=halb(q, u))
        P = setz_platz([g["mx"], g["my"], g["mz"] - U], g["ax"], g["ref"], u, opt)
        tiefe = P["len"] if P["len"] is not None else g["tiefe"] + 2 * U
        return {"k": extrusion(nr, q.get("name"), prof, P, tiefe), "laengs": laengs, "steht": steht, "g": g}

    # Rohrstöße: verlängerte Maße und wer wen schneidet
    STOSS = rohr_stoesse(teile)
    stoss_mass = {}
    for e in STOSS["rohre"]:
        q = teile[e["i"]]
        if (abs(e["x1"] - q["x"]) > 1e-6 or abs(e["x2"] - q["x"] - q["dx"]) > 1e-6 or
                abs(e["z1"] - q["z"]) > 1e-6 or abs(e["z2"] - q["z"] - q["dz"]) > 1e-6):
            stoss_mass[e["i"]] = dict(q, x=e["x1"], dx=e["x2"] - e["x1"], z=e["z1"], dz=e["z2"] - e["z1"])
    stoss_schnitt = {}
    for s in STOSS["paare"]:
        zu = STOSS["rohre"][s["zu"]]
        stoss_schnitt.setdefault(zu["i"], []).append(STOSS["rohre"][s["von"]])

    aus = []
    for nr, q in enumerate(teile):
        art = q.get("art")
        if art == "profil":
            m = masse(q)
            P = setz_platz([q["x"], 0, q["zOben"]], [1, 0, 0], [0, 0, 1], q["x"],
                           {"bis": q["x"] + q["laenge"], "mVor": m.get("mVor"), "mNach": m.get("mNach")})
            k = extrusion(nr, q.get("name"), kontur_profil(q["kontur"]), P,
                          P["len"] if P["len"] is not None else q["laenge"])
            aus.append(_enden(gehren(k, q)))
            continue
        if art == "bogen":
            pr = q.get("profil") or {}
            P = setz_platz([q["cx"], 0, q["cz"]], [0, 0, 1], [1, 0, 0], q["cx"])
            dr = 1 if ((q["seite"] < 0) == bool(q.get("oben"))) else -1
            if pr.get("typ") == "kreishohl":
                prof = {"typ": "kreishohl", "r": pr["d"] / 2, "wand": pr["wand"]}
            else:
                prof = {"typ": "kreis", "r": (pr.get("d") or 60) / 2}
            prof["mitte"] = [q["seite"] * q["R"], 0]
            y = v_kreuz(P["z"], P["x"])
            aus.append({"art": "drehung", "nr": nr, "name": q.get("name"), "profil": prof,
                        "o": P["o"], "x": P["x"], "y": y, "z": P["z"],
                        "drehpunkt": P["o"], "drehachse": [dr * y[0], dr * y[1], dr * y[2]],
                        # geneigt kein Viertelkreis: 90° − Neigung oben, 90° + Neigung unten
                        "winkel": VIERTEL - (1 if q.get("oben") else -1) * q["neig"] if q.get("neig") else VIERTEL})
            continue
        if q.get("achse") == "y":
            prof = profil_bauen(q.get("profil"), q["dx"], q["dz"])
            P = setz_platz([q["x"] + q["dx"] / 2, q["y"], q["z"] + q["dz"] / 2], [0, 1, 0], [1, 0, 0],
                           q["x"] + q["dx"] / 2)
            aus.append(extrusion(nr, q.get("name"), prof, P, q["dy"]))
            continue
        q2 = stoss_mass.get(nr, q)
        r = quader_roh(nr, q2)
        k = r["k"]
        g = r["g"]
        if (q.get("profil") or {}).get("fase"):
            # Mörtelbett Gel 14: Pyramidenstumpf, unten je Seite um fase breiter
            k["fase"] = q["profil"]["fase"]
        if r["laengs"]:
            gehren(k, q2)
        elif r["steht"] and q.get("lot"):
            fundament_schnitt(k, g["mx"], g["my"], g["mz"])
        elif r["steht"]:
            fuss_und_kopf(k, g["mx"], g["my"], g["mz"], g["tiefe"], q.get("name") == "Pfosten",
                          bool(q.get("lotFuss")), bool(q.get("lotKopf")), halb(q, g["mx"]))
        for o in stoss_schnitt.get(nr, []):
            voll = {"typ": "kreis", "r": o["rad"]}
            zyl = quader_roh(o["i"], stoss_mass.get(o["i"], teile[o["i"]]), voll)["k"]
            k["abzug"].append(zyl)
        aus.append(_enden(k))
    return aus


def _enden(k: dict) -> dict:
    """Welche Stirnfläche ersetzt jeder Schnitt? Die entfernte Seite liegt in
    Richtung weg·n; zeigt sie gegen die Extrusion, ist es der Anfang."""
    z = k["z"]
    for s in k["schnitte"]:
        n = s["normale"]
        d = s["weg"] * (n[0] * z[0] + n[1] * z[1] + n[2] * z[2])
        s["ende"] = "anfang" if d < 0 else "ende"
    return k


def verschieben(koerper: list, nullpunkt: dict | None) -> list:
    """Körper um den Nullpunkt der Bahn verschieben (mm), in Landeskoordinaten.
    Gely lässt ihn in der IFC im Placement der Site; hier kommt er auf jeden Punkt."""
    if not nullpunkt or not (nullpunkt.get("x") or nullpunkt.get("y")):
        return koerper
    d = [nullpunkt["x"], nullpunkt["y"], 0]

    def p(v):
        return [v[0] + d[0], v[1] + d[1], v[2] + d[2]]

    aus = []
    for k in koerper:
        k2 = dict(k)
        k2["o"] = p(k["o"])
        if "drehpunkt" in k:
            k2["drehpunkt"] = p(k["drehpunkt"])
        if "schnitte" in k:
            k2["schnitte"] = [dict(s, punkt=p(s["punkt"])) for s in k["schnitte"]]
        if "abzug" in k:
            k2["abzug"] = verschieben(k["abzug"], nullpunkt)
        aus.append(k2)
    return aus


# ---------------------------------------------------------------------------
# Für ein Polyhedron: Profile als Polygone, Stirnflächen als 3D-Ringe
# ---------------------------------------------------------------------------

def _bogen(cx, cy, r, w0, w1, teile):
    return [[cx + r * math.cos(w0 + (w1 - w0) * i / teile), cy + r * math.sin(w0 + (w1 - w0) * i / teile)]
            for i in range(teile + 1)]


def _rundrechteck(bx, by, r, teile):
    a, b = bx / 2, by / 2
    if r <= 0:
        return [[-a, -b], [a, -b], [a, b], [-a, b]]
    pkt = []
    for cx, cy, w0 in ((a - r, -b + r, -math.pi / 2), (a - r, b - r, 0.0),
                       (-a + r, b - r, math.pi / 2), (-a + r, -b + r, math.pi)):
        pkt += _bogen(cx, cy, r, w0, w0 + math.pi / 2, teile)
    return pkt


def _flaeche(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1] - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring))) / 2


def _richten(ring, links):
    """Außenring linksdrehend, Lochring rechtsdrehend (von +z aus gesehen)"""
    return ring if (_flaeche(ring) > 0) == links else ring[::-1]


def profil_polygone(profil: dict, kreis_teile: int = 32, eck_teile: int = 4) -> list:
    """Profil als Ringe in der Profilebene: [Außenring, Loch, ...]. Kreise mit
    kreis_teile Sehnen (Eckpunkte auf dem Kreis), Eckradien mit eck_teile je Ecke."""
    typ = profil["typ"]
    mx, my = profil.get("mitte", [0, 0])
    if typ == "rechteck":
        ringe = [_rundrechteck(profil["bx"], profil["by"], 0, 0)]
    elif typ == "rechteckhohl":
        w = profil["wand"]
        ringe = [_rundrechteck(profil["bx"], profil["by"], profil["ra"], eck_teile),
                 _rundrechteck(profil["bx"] - 2 * w, profil["by"] - 2 * w, profil["ri"], eck_teile)]
    elif typ in ("kreis", "kreishohl"):
        r = profil["r"]
        ringe = [_bogen(0, 0, r, 0, 2 * math.pi, kreis_teile)[:-1]]
        if typ == "kreishohl":
            ringe.append(_bogen(0, 0, r - profil["wand"], 0, 2 * math.pi, kreis_teile)[:-1])
    elif typ == "polygon":
        ringe = [profil["aussen"]] + list(profil.get("innen") or [])
    else:
        raise ValueError(f"Unbekanntes Profil {typ}")
    ringe = [[[p[0] + mx, p[1] + my] for p in ring] for ring in ringe]
    return [_richten(ring, i == 0) for i, ring in enumerate(ringe)]


def prisma_flaechen(k: dict, kreis_teile: int = 32, eck_teile: int = 4) -> dict:
    """Stirnflächen einer Extrusion nach den Schnitten, als 3D-Ringe.
    {"anfang": [Ring, ...], "ende": [Ring, ...], "exakt": bool, "rest": [...]}. Ring i Punkt j
    am Anfang gehört zu Ring i Punkt j am Ende. exakt ist falsch, wenn ein
    Schnitt nicht über den ganzen Querschnitt innerhalb der Extrusion liegt
    oder an einem Ende mehr als ein Schnitt sitzt – dann ist das Prisma aus
    den Ringen nicht der Körper. "abzug" bleibt außen vor (Boolesch abziehen).
    "rest": Schnitte, die nur einen Teil des Querschnitts treffen (die
    Innengehrung am geraden Holmende einer Ecke). Sie stecken nicht in den
    Ringen; abgezogen werden sie als Halbraum (geometrie.py)."""
    o, x, y, z, T = k["o"], k["x"], k["y"], k["z"], k["tiefe"]
    ringe2d = profil_polygone(k["profil"], kreis_teile, eck_teile)

    def t_schnitt(basis, s):
        n = s["normale"]
        nz = n[0] * z[0] + n[1] * z[1] + n[2] * z[2]
        d = v_sub(s["punkt"], basis)
        return (d[0] * n[0] + d[1] * n[1] + d[2] * n[2]) / nz

    rest = [s for s in k["schnitte"] if s.get("teil")]
    an = [s for s in k["schnitte"] if s["ende"] == "anfang" and not s.get("teil")]
    en = [s for s in k["schnitte"] if s["ende"] == "ende" and not s.get("teil")]
    exakt = len(an) <= 1 and len(en) <= 1

    # Pyramidenstumpf (Mörtelbett Gel 14): der Anfang je Seite um fase breiter
    fase = k.get("fase") or 0.0

    anfang, ende = [], []
    for ring in ringe2d:
        ra, re = [], []
        for a, b in ring:
            basis = [o[i] + a * x[i] + b * y[i] for i in range(3)]
            unten = [basis[i] + fase * (math.copysign(1, a) * x[i] + math.copysign(1, b) * y[i])
                     for i in range(3)] if fase else basis
            t0 = max([0.0] + [t_schnitt(basis, s) for s in an])
            t1 = min([T] + [t_schnitt(basis, s) for s in en])
            if an and not (0 <= t_schnitt(basis, an[0]) <= T):
                exakt = False
            if en and not (0 <= t_schnitt(basis, en[0]) <= T):
                exakt = False
            if t1 <= t0:
                exakt = False
            ra.append([unten[i] + t0 * z[i] for i in range(3)])
            re.append([basis[i] + t1 * z[i] for i in range(3)])
        anfang.append(ra)
        ende.append(re)
    return {"anfang": anfang, "ende": ende, "exakt": exakt, "rest": rest}


def fase_ecken(k: dict) -> list:
    """faseEcken() in Gely: die acht Ecken des Pyramidenstumpfs (Mörtelbett
    Gel 14), erst die vier unteren, dann die vier oberen, je (−,−) (+,−) (+,+) (−,+)"""
    o, x, y, z = k["o"], k["x"], k["y"], k["z"]
    bx, by, f, h = k["profil"]["bx"], k["profil"]["by"], k["fase"], k["tiefe"]

    def ring(d, c):
        return [[o[i] + sa * (bx / 2 + d) * x[i] + sb * (by / 2 + d) * y[i] + c * z[i] for i in range(3)]
                for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return ring(f, 0.0) + ring(0.0, h)


def drehung_ringe(k: dict, bogen_teile: int = 12, kreis_teile: int = 32) -> list:
    """Ein Viertelbogen als Folge von 3D-Ringen (Außenring, ggf. Loch) entlang
    der Drehung – Ring j und j+1 begrenzen ein Stück des Polyhedrons."""
    ringe2d = profil_polygone(k["profil"], kreis_teile)
    o, x, y = k["o"], k["x"], k["y"]
    a = v_norm(k["drehachse"])
    aus = []
    for j in range(bogen_teile + 1):
        w = k["winkel"] * j / bogen_teile
        c, s = math.cos(w), math.sin(w)
        stufe = []
        for ring in ringe2d:
            neu = []
            for pa, pb in ring:
                v = [pa * x[i] + pb * y[i] for i in range(3)]
                kv = v_kreuz(a, v)
                kp = a[0] * v[0] + a[1] * v[1] + a[2] * v[2]
                neu.append([o[i] + v[i] * c + kv[i] * s + a[i] * kp * (1 - c) for i in range(3)])
            stufe.append(neu)
        aus.append(stufe)
    return aus

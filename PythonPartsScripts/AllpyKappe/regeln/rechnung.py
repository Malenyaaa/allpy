"""Die Rechnung der Kappe – querschnitt, querVon, stuetzStationen, abschnitteVon,
rechnen und okKappe aus Gely (kappe.js), ohne Allplan.

Die Lage: in Gely liegt die Kappe an einer Achse der Trasse. Im PythonPart ist die
Linie in Allplan die Achse (Gelys Achse „aus Messpunkten“, regeln/trasse.py):
Station 0 am Anfang, die Höhe aus der Linie als Gradiente, Abstand 0, ohne
Quergefälle. Der Bezugspunkt quer (Bezugslinie bzw. Innenkante, Außenkante oder
Fugenmitte) liegt also auf der Linie, ±0 des Blatts „hv“ über ihr.

KÖRPER wie in Gely: an jeder Station ein Schnitt quer zur Achse; je Abschnitt wird
der Querschnitt vom Schnitt am Anfang längs der Sehne bis zum Schnitt am Ende
geführt. An einem Knick liegt der Schnitt in der Gehrung (koerper_schnitte); die
Abschnitte, die dort enden oder beginnen, sind Körper aus Flächen zwischen den beiden
Ringen, mit deren Volumen (ring_volumen) – eben genau Querschnitt × Länge der
Schwerlinie, und gleich dem Körper aus einem Stück. Der Querschnitt bleibt lotrecht.
Koordinaten in m (Achse) bzw. mm (Querschnitt, Weltpunkte) wie in Gely; die
Weltpunkte zählen ab dem ersten Punkt der Linie.
"""
from __future__ import annotations

import math

from . import trasse
from .felder import F, eingaben, feld
from .typen import deutsch, formel, masse_von, versatz_name
from .zahlen import NAN, endlich, fixiert, hypot, js_max, js_min, teilen


# ---------------------------------------------------------------------------
# Querschnitt
# ---------------------------------------------------------------------------

def _selbst_schnitt(P) -> bool:
    n = len(P)

    def o(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return (v > 0) - (v < 0)

    def kreuzt(a, b, c, d):
        return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0

    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if kreuzt(P[i], P[(i + 1) % n], P[j], P[(j + 1) % n]):
                return True
    return False


def querschnitt(E: dict) -> dict:
    """Die Teile des gewählten Typs als Polygone in mm (Kappensystem)"""
    from .typen import typ_von
    t = typ_von(E["typ"])
    aus = {"t": t, "teile": [], "fehlt": [], "grund": None, "offen": []}
    if not t:
        aus["grund"] = "Kein Typ gewählt."
        return aus
    if not t["teile"]:
        aus["grund"] = t["grund"]
        return aus
    werte = E["p"]
    variante = E["variante"] == "aufkantung" and t.get("variante")
    polys = [t["variante"]["punkte"]] if variante else [x["punkte"] for x in t["teile"]]
    for x in masse_von(t, E["variante"]):
        n = x["name"]
        if x["form"] and not endlich(werte.get(n)):
            aus["fehlt"].append({"id": "p_" + n, "name": n, "def": x["def"]})
        if not x["form"] and not endlich(werte.get(n)):
            aus["offen"].append({"id": "p_" + n, "name": n, "def": x["def"]})
    if aus["fehlt"]:
        return aus
    teile = []
    for i, pts in enumerate(polys):
        P = [[formel(y).f(werte), formel(z).f(werte)] for y, z in pts]
        teile.append({"nr": i, "name": deutsch(t["teile"][i]["name"]) if i < len(t["teile"]) else "", "pts": P})
    if t["lage"] == "mitte":
        if E["tausch"] == "getauscht" and len(teile) == 2:
            teile = [teile[1], teile[0]]
        for i, x in enumerate(teile):
            x["seite"] = "L" if i == 0 else "R"
    bg = werte.get("bg") if endlich(werte.get("bg")) else NAN
    for x in teile:
        if any(not (endlich(p[0]) and endlich(p[1])) for p in x["pts"]):
            aus["grund"] = "Ein Punkt des Querschnitts lässt sich mit diesen Maßen nicht rechnen."
            return aus
        A = cy = cz = 0.0
        n = len(x["pts"])
        for i in range(n):
            y1, z1 = x["pts"][i]
            y2, z2 = x["pts"][(i + 1) % n]
            k = y1 * z2 - y2 * z1
            A += k
            cy += (y1 + y2) * k
            cz += (z1 + z2) * k
        A /= 2
        cy = teilen(cy, 6 * A)
        cz = teilen(cz, 6 * A)
        x["idx"] = list(range(n))
        if A < 0:
            x["pts"].reverse()
            x["idx"].reverse()
            A = -A
        x["A"], x["cy"], x["cz"] = A, cy, cz
        x["y0"] = min(p[0] for p in x["pts"])
        x["y1"] = max(p[0] for p in x["pts"])
        if not (A > 1):
            aus["grund"] = "Der Querschnitt hat mit diesen Maßen keine Fläche."
            return aus
        if _selbst_schnitt(x["pts"]):
            aus["grund"] = "Der Querschnitt überschneidet sich mit diesen Maßen selbst."
            return aus
        # Umfang ohne Oberseite und Auflager (Schalung)
        x["umfang"] = x["schalung"] = 0.0
        for i in range(n):
            y1, z1 = x["pts"][i]
            y2, z2 = x["pts"][(i + 1) % n]
            ll = hypot(y2 - y1, z2 - z1)
            x["umfang"] += ll
            nz = -(y2 - y1) / (ll or 1)
            ym = (y1 + y2) / 2
            ob = nz > 0.5
            auflager = nz < -0.5 and endlich(bg) and ym > bg + 1e-6
            if not ob and not auflager:
                x["schalung"] += ll
    aus["teile"] = teile
    return aus


def oben(teil: dict, y: float) -> float:
    """Oberkante bei y (größtes z der Schnittpunkte), mm"""
    best = -math.inf
    P = teil["pts"]
    n = len(P)
    for i in range(n):
        y1, z1 = P[i]
        y2, z2 = P[(i + 1) % n]
        if (y - y1) * (y - y2) > 1e-9:
            continue
        if abs(y2 - y1) < 1e-9:
            best = max(best, z1, z2)
        else:
            best = max(best, z1 + (z2 - z1) * (y - y1) / (y2 - y1))
    return best


# ---------------------------------------------------------------------------
# Lage quer: signierter Abstand w (m, links positiv) eines Punkts y (mm) des Teils
# ---------------------------------------------------------------------------

def quer_von(E: dict, Q: dict, t: dict) -> list[dict]:
    aus = []
    sg = -1 if E["seite"] == "rechts" else 1
    D = E["abstand"]
    for x in Q["teile"]:
        yRef = None
        if t["lage"] == "mitte":
            F0 = sg * D
            s2 = (E["p"]["s"] if endlich(E["p"].get("s")) else 0) / 2000
            r = 1 if x["seite"] == "L" else -1

            def w(y, F0=F0, s2=s2, r=r):
                return F0 + r * (s2 + (y or 0) / 1000)
            w0 = F0
        else:
            yRef = 0 if E["bezug"] == "aussen" else E["p"].get("B", NAN)

            def w(y, yRef=yRef):
                return sg * (D + (yRef - y) / 1000)
            w0 = w(yRef)
        yHb = x["y1"] if t["zBezug"] == "belag" else (E["p"]["B"] if endlich(E["p"].get("B")) else x["y1"])
        vn = versatz_name(t)
        dz = (E["p"][vn] if vn and endlich(E["p"].get(vn)) and E["hoch"] and x.get("seite") == ("L" if E["hoch"] == "links" else "R")
              else 0)
        aus.append({"teil": x, "w": w, "w0": w0, "wHb": w(yHb), "yHb": yHb, "yRef": yRef, "sg": sg, "dz": dz})
    return aus


# ---------------------------------------------------------------------------
# Lage längs: die Linie als Achse
# ---------------------------------------------------------------------------

def achse_von(punkte_m: list) -> dict:
    """Die Achse aus den Punkten der Linie (m, ab dem ersten Punkt)"""
    return trasse.achse_aus_punkten(punkte_m, 1.0)


def lage_von(E: dict, T: dict | None) -> dict | None:
    """lageVon in Gely für die Linie: Seite (bei Außenkappen) und Höhe ±0 müssen stehen"""
    if T is None:
        return None
    a = {"name": "Linie", "von": 0.0, "bis": T["sEnde"], "gradVon": 0.0, "gradBis": T["sEnde"]}

    def nein(grund, fld, text=""):
        return {"ok": False, "grund": grund, "feld": fld, "text": text}

    from .typen import typ_von
    typ = typ_von(E["typ"])
    if E["seite"] not in ("links", "rechts") and not (typ and typ["lage"] == "mitte"):
        return nein("Seite fehlt", "seite", "Welche Seite der Linie außen liegt (Gesims), sagt die Linie nicht. Bis dahin wird nichts gebaut.")
    if not endlich(E["hv"]):
        return nein("Höhe ±0 über der Linie fehlt", "hv", "0 eintragen, wenn ±0 des Blatts auf der Höhe der Linie liegt.")
    return {"ok": True, "T": T, "a": a, "achse": "Linie", "gerade": False, "seite": E["seite"] or "links", "np": {"x": 0, "y": 0},
            "qVz": 1, "qName": ""}


def stuetz_stationen(E: dict, T: dict) -> list[float]:
    """stuetzStationen in Gely: Anfang, Ende, Elementgrenzen der Achse, Gradientenpunkte, Knicke"""
    S = [E["von"], E["bis"]]

    def rein(s):
        if E["von"] + 1e-6 < s < E["bis"] - 1e-6:
            v = fixiert(s, 9)
            if v not in S:
                S.append(v)

    s0 = T.get("sbegin") or 0
    s = 0.0
    for e in T["plan"][1:]:
        s += e["len"]
        rein(s0 + s)
    for g in T["grad"]:
        rein(s0 + g["s"])
    for z in T.get("zwangsStationen") or []:
        rein(s0 + z)
    return sorted(S)


def z_ref(E: dict, p: dict, q: dict) -> float:
    return p["z"] + E["hv"] + (q["dz"] or 0) / 1000


def welt_punkt(E: dict, p: dict, q: dict, y, z) -> list[float]:
    """Weltpunkt (mm, ab dem ersten Punkt der Linie) eines Punkts (y, z) des Teils im Schnitt p"""
    w = q["w"](y) * (p["f"] or 1)
    return [(p["x"] - w * math.sin(p["t"])) * 1000, (p["y"] + w * math.cos(p["t"])) * 1000, (z_ref(E, p, q) * 1000) + z]


def abschnitte_von(E: dict, lg: dict, Qs: list) -> dict:
    stich = (E["stich"] if endlich(E["stich"]) and E["stich"] > 0.1 else 5) / 1000
    fld = E["feld"] if endlich(E["feld"]) and E["feld"] > 0.05 else 5
    T = lg["T"]
    stuetz = stuetz_stationen(E, T)
    rand = [(q, y) for q in Qs for y in (q["teil"]["y0"], q["teil"]["y1"])]
    pk: dict = {}

    def P(st):
        k = f"{fixiert(st, 9):.9f}"
        if k not in pk:
            pk[k] = trasse.punkt(T, st)
        return pk[k]

    def hor(st, r):
        p = P(st)
        w = r[0]["w"](r[1]) * (p["f"] or 1)
        return [p["x"] - w * math.sin(p["t"]), p["y"] + w * math.cos(p["t"])]

    def stich_von(a, b):
        mx = 0.0
        sm = (a + b) / 2
        for r in rand:
            A, B, M = hor(a, r), hor(b, r), hor(sm, r)
            dx, dy = B[0] - A[0], B[1] - A[1]
            ll = hypot(dx, dy) or 1
            mx = max(mx, abs((M[0] - A[0]) * dy - (M[1] - A[1]) * dx) / ll)
        return mx

    S = [stuetz[0]]
    grenze = False
    for i in range(1, len(stuetz)):
        a, b = stuetz[i - 1], stuetz[i]
        n = max(1, math.ceil((b - a) / fld - 1e-9))
        for _ in range(12):
            h = (b - a) / n
            ok = True
            j = 0
            while j < n and ok:
                if stich_von(a + j * h, a + (j + 1) * h) > stich:
                    ok = False
                j += 1
            if ok:
                break
            n *= 2
            if n > 4000:
                grenze = True
                break
        for j in range(1, n + 1):
            S.append(b if j == n else a + j * (b - a) / n)
    stich_max = 0.0
    for i in range(1, len(S)):
        stich_max = max(stich_max, stich_von(S[i - 1], S[i]))
    return {"S": S, "stichMax": stich_max, "zuViele": grenze, "P": P}


KURZ = 1e-6          # m: kürzere Abschnitte sind der Bogen am Knick
VOR = 1e-3           # mm: so weit muss jede Ecke von einem Schnitt zum nächsten mindestens vorankommen


def koerper_schnitte(E: dict, lg: dict, A: dict, q: dict) -> tuple[list[float], float | None]:
    """koerperSchnitte in Gely: (Stationen, an denen der Körper des Teils einen Ring hat; Station einer Gehrung, die
    über den Nachbarschnitt reicht, sonst None).

    Am Knick stellt die Achse den Knick als Bogen von gut 1e-9 m dar; davon bleibt nur der Schnitt in der Gehrung.
    Je spitzer der Knick und je breiter die Kappe, desto weiter reicht die Gehrung an der Innenseite zurück bzw. an
    der Außenseite voraus. Läge sie hinter dem Nachbarschnitt, durchdränge sich der Körper: ein Nachbarschnitt, der
    nur teilt (gerade Strecke ohne Neigungswechsel), entfällt dann; ist der Nachbar selbst ein Knick (Schenkel zu
    kurz, Bogen zu eng), bleibt die Station des Knicks als Grund, nicht zu bauen."""
    S = A["S"]
    st = [S[0]]
    for k in range(1, len(S)):
        if S[k] - S[k - 1] < KURZ and k < len(S) - 1:
            continue
        st.append(S[k])
    T = lg["T"]
    grad = [g["s"] + (T.get("sbegin") or 0) for g in T.get("grad") or []]
    P = A["P"]
    rs = [[welt_punkt(E, P(s), q, y, z) for y, z in q["teil"]["pts"]] for s in st]

    def richtung(a: int, b: int) -> tuple[float, float]:
        pa, pb = P(st[a]), P(st[b])
        dx, dy = pb["x"] - pa["x"], pb["y"] - pa["y"]
        lu = hypot(dx, dy) or 1
        return dx / lu, dy / lu

    def knick(k: int) -> bool:
        """Ändert die Achse am Schnitt k die Richtung (mit oder ohne Gehrung)?"""
        if abs((P(st[k])["f"] or 1) - 1) > 1e-12:
            return True
        if k <= 0 or k >= len(st) - 1:
            return False
        a, b = richtung(k - 1, k), richtung(k, k + 1)
        return abs(a[0] * b[1] - a[1] * b[0]) > 1e-6 or a[0] * b[0] + a[1] * b[1] < 0

    def schlicht(k: int) -> bool:
        """Ein Schnitt, der nur teilt: kein Ende, kein Knick, kein Punkt der Gradiente"""
        return 0 < k < len(st) - 1 and not knick(k) and not any(abs(st[k] - g) < 1e-6 for g in grad)

    def rueckwaerts(k: int) -> bool:
        """Kommt eine Ecke vom Ring k zum Ring k+1 nicht voran (längs der Achse zwischen beiden gemessen)?"""
        pa, pb = P(st[k]), P(st[k + 1])
        ux, uy = pb["x"] - pa["x"], pb["y"] - pa["y"]
        lu = hypot(ux, uy)
        if lu <= 0:
            return True
        ux, uy = ux / lu, uy / lu
        return any((b[0] - a[0]) * ux + (b[1] - a[1]) * uy < VOR for a, b in zip(rs[k], rs[k + 1]))

    k = 0
    while k < len(st) - 1:
        if not rueckwaerts(k):
            k += 1
            continue
        weg = k + 1 if schlicht(k + 1) else k if schlicht(k) else -1
        if weg < 0:
            return st, st[k + 1 if knick(k + 1) or k == 0 else k]
        del st[weg]
        del rs[weg]
        k = max(0, k - 1)
    return st, None


def ring_volumen(a: list, b: list) -> float:
    """ringVolumen in Gely: Rauminhalt (mm³, mit Vorzeichen des Umlaufs) des Körpers zwischen zwei Ringen –
    Seitenflächen als Dreiecke (a[j], a[k], b[k]) und (a[j], b[k], b[j]), dazu die beiden Stirnflächen"""
    o = a[0]

    def tet(p, q, r):
        A = (p[0] - o[0], p[1] - o[1], p[2] - o[2])
        B = (q[0] - o[0], q[1] - o[1], q[2] - o[2])
        C = (r[0] - o[0], r[1] - o[1], r[2] - o[2])
        return (A[0] * (B[1] * C[2] - B[2] * C[1]) - A[1] * (B[0] * C[2] - B[2] * C[0]) + A[2] * (B[0] * C[1] - B[1] * C[0])) / 6

    n = len(a)
    v = 0.0
    for j in range(n):
        k = (j + 1) % n
        v += tet(a[j], a[k], b[k]) + tet(a[j], b[k], b[j])
    for i in range(1, n - 1):
        v += tet(a[0], a[i + 1], a[i]) + tet(b[0], b[i], b[i + 1])
    return v


# ---------------------------------------------------------------------------
# rechnen
# ---------------------------------------------------------------------------

def rechnen(E: dict, T: dict | None) -> dict:
    """rechnen in Gely. T: die Achse aus der Linie (oder None ohne Linie)"""
    r: dict = {"E": E, "gueltig": False, "fehlt": [], "Q": None, "lage": None, "teile": [], "abschnitte": [], "grund": None}
    Q = r["Q"] = querschnitt(E)
    t = r["typ"] = Q["t"]
    if not t or Q["grund"]:
        r["grund"] = Q["grund"]
        return r
    if Q["fehlt"]:
        r["fehlt"] = [{"id": f["id"], "text": f"{feld(f['id'])['label']} fehlt"} for f in Q["fehlt"]]
        return r
    r["A"] = sum(x["A"] for x in Q["teile"]) / 1e6
    if not endlich(E["von"]) or not endlich(E["bis"]) or not (E["bis"] - E["von"] > 1e-3):
        r["fehlt"].append({"id": "von" if not endlich(E["von"]) else "bis",
                           "text": "Station von fehlt" if not endlich(E["von"]) else "Station bis fehlt" if not endlich(E["bis"])
                           else "Station bis liegt nicht hinter Station von"})
        r["querOk"] = True
        return r
    lg = r["lage"] = lage_von(E, T)
    Eq = dict(E, abstand=E["abstand"] if endlich(E["abstand"]) else 0, seite=E["seite"] or "links", hv=E["hv"] if endlich(E["hv"]) else 0)
    Qs = r["quer"] = quer_von(Eq, Q, t)
    r["gueltig"] = True
    r["L"] = E["bis"] - E["von"]
    if lg and lg["ok"]:
        A = r["ab"] = abschnitte_von(E, lg, Qs)
        r["stichMax"], r["zuViele"] = A["stichMax"], A["zuViele"]
        for q in Qs:
            x = q["teil"]
            segs = []
            KS, ueber = koerper_schnitte(E, lg, A, q)
            V = Lref = Laussen = 0.0
            for i in range(1, len(KS)):
                sa, sb = KS[i - 1], KS[i]
                pa, pb = A["P"](sa), A["P"](sb)
                yo = q["yRef"] if q["yRef"] is not None and endlich(q["yRef"]) else 0
                Oa, Ob = welt_punkt(E, pa, q, yo, 0), welt_punkt(E, pb, q, yo, 0)
                c = [Ob[0] - Oa[0], Ob[1] - Oa[1], Ob[2] - Oa[2]]
                cl = hypot(*c)
                d = [teilen(v, cl) for v in c]
                ta = [math.cos(pa["t"]), math.sin(pa["t"]), 0]
                tb = [math.cos(pb["t"]), math.sin(pb["t"]), 0]
                Ab = [pb["x"] * 1000, pb["y"] * 1000, 0]

                def l_von(B, tb=tb, Ab=Ab, d=d):
                    return teilen(tb[0] * (Ab[0] - B[0]) + tb[1] * (Ab[1] - B[1]), tb[0] * d[0] + tb[1] * d[1])

                ecken = [welt_punkt(E, pa, q, y, z) for y, z in x["pts"]]
                ls = [l_von(e) for e in ecken]
                lc = l_von(welt_punkt(E, pa, q, x["cy"], x["cz"]))
                fA = pa["f"] or 1
                Aeben = x["A"] * fA
                # Liegt ein Ende in der Gehrung, ist der Abschnitt ein Körper aus Flächen zwischen den beiden Ringen
                netz = fA != 1 or (pb["f"] or 1) != 1
                ring_b = [welt_punkt(E, pb, q, y, z) for y, z in x["pts"]] if netz else None
                vol = abs(ring_volumen(ecken, ring_b)) / 1e9 if netz else Aeben * lc * (d[0] * ta[0] + d[1] * ta[1]) / 1e9
                V += vol
                Lref += hypot(Ob[0] - Oa[0], Ob[1] - Oa[1]) / 1000
                a0, b0 = welt_punkt(E, pa, q, 0, 0), welt_punkt(E, pb, q, 0, 0)
                Laussen += hypot(b0[0] - a0[0], b0[1] - a0[1]) / 1000
                segs.append({"nr": i, "sa": sa, "sb": sb, "Oa": Oa, "Ob": Ob, "d": d, "cl": cl, "ta": ta, "tb": tb, "Ab": Ab,
                             "lMin": js_min(ls), "lMax": js_max(ls), "lc": lc, "fA": fA, "vol": vol, "pa": pa, "pb": pb, "netz": netz,
                             "gerade": abs(pa["t"] - pb["t"]) < 1e-10 and fA == 1 and (pb["f"] or 1) == 1})
            r["teile"].append({"q": q, "x": x, "segs": segs, "V": V, "Lref": Lref, "Laussen": Laussen, "Vpruef": x["A"] / 1e6 * Lref,
                               "ueber": ueber})
        r["abschnitte"] = r["teile"][0]["segs"] if r["teile"] else []
    else:
        for q in Qs:
            x, L = q["teil"], r["L"]
            r["teile"].append({"q": q, "x": x, "segs": [{"nr": 1, "sa": E["von"], "sb": E["bis"], "gerade": True, "vol": x["A"] * L / 1e6}],
                               "V": x["A"] * L / 1e6, "Lref": L, "Laussen": L, "Vpruef": x["A"] * L / 1e6})
        r["abschnitte"] = r["teile"][0]["segs"]
    # Reicht eine Gehrung über den Nachbarschnitt, wird das Teil nicht gebaut: kein Volumen, keine Schalung
    for x in r["teile"]:
        if x.get("ueber") is not None:
            x["V"] = NAN
    r["nichtGebaut"] = any(x.get("ueber") is not None for x in r["teile"])
    r["V"] = sum(x["V"] for x in r["teile"])
    r["Vpruef"] = sum(x["Vpruef"] for x in r["teile"])
    r["schalung"] = (sum(x["x"]["schalung"] / 1000 * x["Lref"] for x in r["teile"]) if t["welt"] == "strasse" and not r["nichtGebaut"]
                     else NAN)
    return r


def ok_kappe(r: dict, st: float, y: float) -> float:
    """okKappe in Gely: OK Kappe (m) bei Station st an einem Punkt y (mm, Kappensystem) des ersten Teils"""
    lg, q = r["lage"], r["quer"][0]
    p = trasse.punkt(lg["T"], st)
    zo = oben(q["teil"], y)
    return z_ref(r["E"], p, q) + zo / 1000 if endlich(zo) else NAN


# ---------------------------------------------------------------------------
# Die Werte, die ein Geländer oder eine Lärmschutzwand auf dieser Kappe bräuchte
# ---------------------------------------------------------------------------

def kopplung(r: dict, art: str) -> dict | None:
    """Für „steht auf“ (art "gel" oder "lsw"): die Pfostenachse ab Außenkante (mm), ihr Abstand zur Linie (m,
    links positiv) und OK Kappe an der Pfostenachse über der Linie (m) – wie gelRechnen in Gely mit Abstand 0
    und ohne Quergefälle: OK Kappe = Höhe der Linie + ±0 + Versatz + Oberkante des Querschnitts dort."""
    E = r["E"]
    y = E["pfGel"] if art == "gel" else E["pfLsw"]
    if not r.get("gueltig") or not r.get("quer") or not endlich(y):
        return None
    q = r["quer"][0]
    zo = oben(q["teil"], y)
    w = q["w"](y)
    return {"y": y, "w": w, "auf": endlich(zo), "dz": (E["hv"] + (q["dz"] or 0) / 1000 + zo / 1000) if endlich(zo) else NAN,
            "seite": "links" if w > 0 else "rechts" if w < 0 else "auf der Linie"}


__all__ = ["F", "eingaben"]

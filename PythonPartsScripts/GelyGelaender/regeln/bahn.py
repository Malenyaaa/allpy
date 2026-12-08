"""Die Bahn, auf die Gely ein Geländer legt – 1:1 aus Gely, ohne Allplan.

Gely baut jedes Geländer zuerst gestreckt (x Station längs, y quer, z Höhe über
der Kappe) und legt es dann auf eine Punkttabelle, die Bahn. Diese Datei baut
die Tabelle; abbilden.py legt die Bauteile darauf.

Eine Bahn ist ein Wörterbuch mit denselben Schlüsseln wie ein Rand der Trasse
in Gely (TRASSE.seiten.links):

    {"laenge":    Bogenlänge des Randes in mm,
     "punkte":    [[u, x, y, z, nx, ny, nz], ...]   u Bogenlänge in mm (3D),
                  x/y/z in mm ab dem Nullpunkt, n Flächennormale der Kappe,
     "knicke":    [u, ...]   nur wenn es Knicke gibt (Bogenlänge in mm),
     "nullpunkt": {"x": mm, "y": mm}   nur wenn ungleich null}

Die Koordinaten der Tabelle zählen ab dem Nullpunkt – wie in Gely, wo der
Nullpunkt (PORIGIN bzw. der erste Messpunkt) erst in die Ausgabe wandert.

Drei Wege zur Bahn:
  bahn_aus_polylinie(punkte)        Messpunkte mit Knicken – Gelys „aus Messpunkten“
  bahn_aus_achse(achse)             Achse aus Elementen (Gerade, Kreisbogen,
                                    Klothoide) und Gradiente – wie eine TCL-Achse
  bahn_aus_stuetzpunkten(punkte)    eine schon dicht abgetastete Kurve
                                    (Bogen, Spline), Knicke optional

Quergefälle: in Allplan gibt es keine Eingabe dafür, Vorgabe ist deshalb 0 %
(Gelys Modus „direkt“). Mit 0 % steht die Kappennormale senkrecht auf der
Tangente und hat keine Querneigung.
"""
from __future__ import annotations

import math

# Der Bogen, der in Gely einen Knick darstellt (Messpunkte): klein genug, dass
# er die Achse nicht verschiebt, groß genug, dass t/R nicht auf 0/0 läuft.
KNICK_R = 1e-9
# Abtastung der Achse in m, wie trasseBauen()
SCHRITT = 0.25
GRENZE_LAENGE = 10000    # m, waagerecht
GRENZE_HOEHE = 1000      # m


def js_hypot(*w: float) -> float:
    """Math.hypot aus V8, Zahl für Zahl: auf das Größte normiert, Kahan-Summe.
    math.hypot rundet anders – um ein Bit, aber genau das soll hier nicht sein."""
    werte = [abs(float(v)) for v in w]
    if not werte:
        return 0.0
    if any(math.isinf(v) for v in werte):
        return math.inf
    if any(math.isnan(v) for v in werte):
        return math.nan
    groesst = max(werte)
    if groesst == 0:
        return 0.0
    summe = 0.0
    ausgleich = 0.0
    for v in werte:
        n = v / groesst
        summand = n * n - ausgleich
        vorlaeufig = summe + summand
        ausgleich = (vorlaeufig - summe) - summand
        summe = vorlaeufig
    return math.sqrt(summe) * groesst


# ---------------------------------------------------------------------------
# Achse aus Elementen: achspunkt, gradiente, quergefaelle (Gely 1:1)
# ---------------------------------------------------------------------------

def klotho_stueck(th: float, k0: float, c: float, t: float) -> dict:
    """Klothoide: Krümmung linear von k0, Richtung th + k0·u + c·u²/2. Potenzreihe
    der Fresnel-Integrale, Stücke von höchstens 0,5 rad Drehung."""
    dreh = (abs(k0) + abs(c) * t) * t
    m = max(1, math.ceil(dreh / 0.5))
    h = t / m
    x = 0.0
    y = 0.0
    for j in range(m):
        u0 = j * h
        phi = th + k0 * u0 + c * u0 * u0 / 2
        a = (k0 + c * u0) * h
        b = c / 2 * h * h
        dr0, di0, dr1, di1, sr, si = 1.0, 0.0, 0.0, a, 1.0, a / 2
        klein = False
        for n in range(1, 80):
            qr = a * dr1 + 2 * b * dr0
            qi = a * di1 + 2 * b * di0
            nr = -qi / (n + 1)
            ni = qr / (n + 1)
            dr0, di0, dr1, di1 = dr1, di1, nr, ni
            tr = dr1 / (n + 2)
            ti = di1 / (n + 2)
            sr += tr
            si += ti
            jetzt = abs(tr) + abs(ti) < 1e-18
            if jetzt and klein:
                break
            klein = jetzt
        sr *= h
        si *= h
        cp = math.cos(phi)
        sp = math.sin(phi)
        x += cp * sr - sp * si
        y += sp * sr + cp * si
    return {"dx": x, "dy": y, "th": th + k0 * t + c * t * t / 2}


def achspunkt(T: dict, s: float) -> dict:
    """Punkt und Richtung der Achse bei Station s (m, ab Achsanfang)"""
    st = T["plan"][0]
    x = st["x"]
    y = st["y"]
    th = st["ri"] * T.get("faktor", 1)
    rest = s
    for e in T["plan"][1:]:
        t = min(rest, e["len"])
        if e["typ"] == "LINE":
            x += t * math.cos(th)
            y += t * math.sin(th)
        elif e["typ"] == "CLOTHOID":
            sg = 1 if T.get("radiusLinks", True) else -1
            k0 = sg * e["k0"]
            c = sg * (e["k1"] - e["k0"]) / e["len"]
            k = klotho_stueck(th, k0, c, t)
            x += k["dx"]
            y += k["dy"]
            th = k["th"]
        else:
            R = e["r"] if T.get("radiusLinks", True) else -e["r"]
            th2 = th + t / R
            x += R * (math.sin(th2) - math.sin(th))
            y -= R * (math.cos(th2) - math.cos(th))
            th = th2
        rest -= t
        if rest <= 1e-12:
            break
    return {"x": x, "y": y, "t": th}


def gradiente(T: dict, s: float) -> float:
    """Höhe der Gradiente bei s, geradlinig zwischen den Punkten (wie eine TCL)"""
    g = T["grad"]
    if s <= g[0]["s"]:
        return g[0]["h"]
    for i in range(1, len(g)):
        if s <= g[i]["s"]:
            return g[i - 1]["h"] + (s - g[i - 1]["s"]) / (g[i]["s"] - g[i - 1]["s"]) * (g[i]["h"] - g[i - 1]["h"])
    return g[-1]["h"]


def _uebergang(u: float) -> float:
    return 1.5 * u - 0.5 * u * u * u


def quergefaelle(T: dict, s: float) -> float:
    """Quergefälle in % bei s: konstant (gefKonst) oder aus einer Kurve (gef)"""
    if T.get("gefKonst") is not None:
        return T["gefKonst"]
    q = T["gef"]
    n = len(q)
    if s <= q[0]["s"]:
        return q[0]["g"]
    if s >= q[n - 1]["s"]:
        return q[n - 1]["g"]
    for i in range(1, n):
        if s <= q[i]["s"]:
            a = q[i - 1]
            b = q[i]
            if a["g"] == b["g"]:
                return a["g"]
            f = (s - a["s"]) / (b["s"] - a["s"])
            if a.get("art") != "SPLINE" and b.get("art") != "SPLINE":
                return a["g"] + f * (b["g"] - a["g"])
            if i == 1:
                return a["g"] + _uebergang(f) * (b["g"] - a["g"])
            if i == n - 1:
                return b["g"] + _uebergang(1 - f) * (a["g"] - b["g"])
            return a["g"] + f * (b["g"] - a["g"])
    return q[n - 1]["g"]


def stationsliste(s_von: float, s_bis: float, schritt: float, zwang: list | None = None) -> list:
    """Stützstellen; das Ende wird genau getroffen. Zwangsstationen (Knicke)
    kommen dazu – in Gely die Hülle um stationsliste()."""
    st = []
    s = s_von
    while s <= s_bis + 1e-9:
        st.append(s)
        s += schritt
    if not st or s_bis - st[-1] > 1e-6:
        st.append(s_bis)
    if not zwang:
        return st
    dazu = [z for z in zwang if s_von + 1e-9 < z < s_bis - 1e-9 and not any(abs(v - z) < 1e-9 for v in st)]
    if not dazu:
        return st
    return sorted(st + dazu)


# ---------------------------------------------------------------------------
# Die Tabelle
# ---------------------------------------------------------------------------

def _tabelle(roh: list, gef_vz: float, knick: list) -> tuple[list, list, float]:
    """roh: je Stützstelle [x, y, z, s, t, qg] in m (t Richtung im Grundriss,
    qg Quergefälle in %); knick[i] wahr, wo die Stelle ein Knick ist.
    Gibt (punkte, knicke, u in m) zurück – trasseBauen() Zeile für Zeile."""
    knicke = []
    punkte = []
    u = 0.0
    n = len(roh)
    for i in range(n):
        if i > 0:
            u += js_hypot(roh[i][0] - roh[i - 1][0], roh[i][1] - roh[i - 1][1], roh[i][2] - roh[i - 1][2])
        if knick[i]:
            knicke.append(u * 1000)
        ia = max(0, i - 1)
        ib = min(n - 1, i + 1)
        L = [roh[ib][0] - roh[ia][0], roh[ib][1] - roh[ia][1], roh[ib][2] - roh[ia][2]]
        ll = js_hypot(*L) or 1
        L = [c / ll for c in L]
        Q = [-math.sin(roh[i][4]), math.cos(roh[i][4]), gef_vz * roh[i][5] / 100]
        ql = js_hypot(*Q) or 1
        Q = [c / ql for c in Q]
        N = [L[1] * Q[2] - L[2] * Q[1], L[2] * Q[0] - L[0] * Q[2], L[0] * Q[1] - L[1] * Q[0]]
        nl = js_hypot(*N) or 1
        N = [c / nl for c in N]
        if N[2] < 0:
            N = [-c for c in N]
        punkte.append([u * 1000, roh[i][0] * 1000, roh[i][1] * 1000, roh[i][2] * 1000, N[0], N[1], N[2]])
    return punkte, knicke, u


def _rand(punkte: list, knicke: list, u: float, nullpunkt: dict) -> dict:
    aus = {"laenge": u * 1000, "punkte": punkte}
    if knicke:
        aus["knicke"] = knicke
    if nullpunkt["x"] or nullpunkt["y"]:
        aus["nullpunkt"] = dict(nullpunkt)
    return aus


def trasse_bauen(T: dict, o: dict, schritt: float = SCHRITT) -> dict:
    """Beide Ränder einer Achse, wie trasseBauen() in Gely.
    o = {vLinks, vRechts, hVersatz, gefVz, sVon, sBis, nullpunkt} – alles in m.
    Gibt {"links": Bahn, "rechts": Bahn} zurück."""
    np_ = o.get("nullpunkt") or {"x": 0, "y": 0}
    NP = {"x": np_["x"] * 1000, "y": np_["y"] * 1000}
    zwang = T.get("zwangsStationen") or []
    stationen = stationsliste(o["sVon"], o["sBis"], schritt, zwang)
    seiten = {}
    for name, v in (("links", o["vLinks"]), ("rechts", -o["vRechts"])):
        roh = []
        for s in stationen:
            a = achspunkt(T, s)
            nx = -math.sin(a["t"])
            ny = math.cos(a["t"])
            qg = quergefaelle(T, s)
            roh.append([a["x"] + v * nx, a["y"] + v * ny,
                        gradiente(T, s) + o["gefVz"] * v * qg / 100 + o["hVersatz"], s, a["t"], qg])
        knick = [any(abs(z - r[3]) < 1e-9 for z in zwang) for r in roh]
        punkte, knicke, u = _tabelle(roh, o["gefVz"], knick)
        seiten[name] = _rand(punkte, knicke, u, NP)
    return seiten


# ---------------------------------------------------------------------------
# Achse aus Messpunkten (Polylinie mit Knicken)
# ---------------------------------------------------------------------------

def achse_aus_punkten(punkte: list, einheit: float = 1.0) -> dict:
    """Gelys Achse „aus Messpunkten“: punkte = [(x, y, z), ...] der Reihe nach,
    geteilt durch einheit ergibt Meter (1000 für Millimeter). Jeder Knick im
    Grundriss wird ein Bogen mit KNICK_R, jeder Zwischenpunkt eine
    Zwangsstation. Gibt die Achse T zurück, wie trasseWaehlen() sie liefert
    (mit Quergefälle 0)."""
    P = [{"x": p[0] / einheit, "y": p[1] / einheit, "z": p[2] / einheit} for p in punkte]
    n = len(P)
    if n < 2:
        raise ValueError("Es braucht mindestens zwei Punkte – Anfang und Ende.")
    ab = []
    for i in range(1, n):
        d = js_hypot(P[i]["x"] - P[i - 1]["x"], P[i]["y"] - P[i - 1]["y"])
        if d < 1e-4:
            raise ValueError(f"Punkt {i} und {i + 1} liegen im Grundriss übereinander – "
                             "ein lotrechter Abschnitt lässt sich nicht abbilden.")
        if d > GRENZE_LAENGE:
            raise ValueError(f"Punkt {i} und {i + 1} liegen {d:.0f} m auseinander.")
        if abs(P[i]["z"] - P[i - 1]["z"]) > GRENZE_HOEHE:
            raise ValueError(f"Punkt {i} und {i + 1} liegen zu weit in der Höhe auseinander.")
        ab.append({"d": d, "th": math.atan2(P[i]["y"] - P[i - 1]["y"], P[i]["x"] - P[i - 1]["x"]),
                   "dz": P[i]["z"] - P[i - 1]["z"], "l": js_hypot(d, P[i]["z"] - P[i - 1]["z"])})
    plan = [{"typ": "START", "x": 0, "y": 0, "ri": ab[0]["th"]}]
    grad = [{"s": 0, "h": P[0]["z"]}]
    s = 0.0
    for i in range(len(ab)):
        if i > 0:
            dth = ab[i]["th"] - ab[i - 1]["th"]
            while dth <= -math.pi:
                dth += 2 * math.pi
            while dth > math.pi:
                dth -= 2 * math.pi
            if abs(dth) > 2.96:
                raise ValueError(f"Bei Punkt {i + 1} knickt die Achse um {abs(dth) * 200 / math.pi:.1f} gon "
                                 "und läuft fast in sich zurück.")
            if abs(dth) > 1e-9:
                ln = KNICK_R * abs(dth)
                plan.append({"typ": "ARC", "len": ln, "r": math.copysign(1, dth) * KNICK_R, "knick": dth})
                s += ln
        plan.append({"typ": "LINE", "len": ab[i]["d"], "r": 0})
        s += ab[i]["d"]
        grad.append({"s": s, "h": P[i + 1]["z"]})
    for i in range(1, len(grad)):
        if abs(grad[i]["s"] - grad[i - 1]["s"]) < 1e-9:
            raise ValueError("Zwei Gradientenpunkte fallen auf dieselbe Station.")
    zwang = [p["s"] for p in grad[1:-1]]
    return {"plan": plan, "grad": grad, "sEnde": s, "faktor": 1, "radiusLinks": True,
            "gefKonst": 0, "gef": None, "porigin": {"x": P[0]["x"], "y": P[0]["y"]},
            "zwangsStationen": zwang or None}


def bahn_aus_achse(T: dict, querversatz: float = 0.0, hoehenversatz: float = 0.0,
                   quergefaelle_vz: int = 1, s_von: float | None = None, s_bis: float | None = None,
                   schritt: float = SCHRITT, nullpunkt: dict | None = None) -> dict:
    """Bahn eines Randes aus einer Achse T (plan, grad, gefKonst/gef, sEnde).
    querversatz/hoehenversatz in m, positiv links bzw. nach oben; ohne Versatz
    ist das Gelys Modus „direkt“. Nullpunkt in m, Vorgabe T["porigin"]."""
    v = querversatz
    o = {"vLinks": v if v >= 0 else 0, "vRechts": -v if v < 0 else 0, "hVersatz": hoehenversatz,
         "gefVz": quergefaelle_vz, "sVon": 0 if s_von is None else s_von,
         "sBis": T["sEnde"] if s_bis is None else s_bis,
         "nullpunkt": nullpunkt if nullpunkt is not None else (T.get("porigin") or {"x": 0, "y": 0})}
    seiten = trasse_bauen(T, o, schritt)
    return seiten["rechts"] if v < 0 else seiten["links"]


def bahn_aus_polylinie(punkte: list, einheit: float = 1000.0, quergefaelle_prozent: float = 0.0,
                       schritt: float = SCHRITT) -> dict:
    """Bahn aus einer 3D-Polylinie (Knicke erlaubt), Punkte in mm (einheit 1000)
    oder m (einheit 1). Die Polylinie ist die Standlinie selbst: kein Versatz."""
    T = achse_aus_punkten(punkte, einheit)
    T["gefKonst"] = quergefaelle_prozent
    return bahn_aus_achse(T, schritt=schritt)


def ecken_aus_bahn(bahn: dict) -> list[float]:
    """Ecken der Bahn – eckenAusBahn() in Gely: die Knicke, an denen die
    Richtung wirklich wechselt (Grundriss oder Neigung), verglichen mit den
    nächsten Stützpunkten mindestens 1 mm daneben; Ecke ab cos < 1 − 1e-6."""
    tab, kn = bahn.get("punkte"), bahn.get("knicke")
    if not tab or not kn:
        return []
    aus: list[float] = []
    for k in kn:
        lo, hi = 0, len(tab) - 1
        while lo < hi:
            m = (lo + hi) >> 1
            if tab[m][0] < k - 1e-6:
                lo = m + 1
            else:
                hi = m
        i = lo if abs(tab[lo][0] - k) < 1e-6 else -1
        if i < 1 or i > len(tab) - 2:
            continue
        a, b = i - 1, i + 1
        while a > 0 and k - tab[a][0] < 1:
            a -= 1
        while b < len(tab) - 1 and tab[b][0] - k < 1:
            b += 1
        if k - tab[a][0] < 1 or tab[b][0] - k < 1:
            continue
        d1 = [tab[i][1] - tab[a][1], tab[i][2] - tab[a][2], tab[i][3] - tab[a][3]]
        d2 = [tab[b][1] - tab[i][1], tab[b][2] - tab[i][2], tab[b][3] - tab[i][3]]
        cos = (d1[0] * d2[0] + d1[1] * d2[1] + d1[2] * d2[2]) / (js_hypot(*d1) * js_hypot(*d2))
        if cos < 1 - 1e-6 and (not aus or k - aus[-1] > 1):
            aus.append(k)
    return aus


# ---------------------------------------------------------------------------
# Schon abgetastete Kurve
# ---------------------------------------------------------------------------

def bahn_aus_stuetzpunkten(punkte: list, einheit: float = 1000.0, richtungen: list | None = None,
                           knick_indizes: list | None = None, quergefaelle_prozent: float = 0.0,
                           nullpunkt: dict | None = None) -> dict:
    """Bahn aus einer dicht abgetasteten Kurve: punkte = [(x, y, z), ...] ab dem
    Nullpunkt, geteilt durch einheit ergibt Meter. Abtastung wie in Gely etwa
    alle 0,25 m; ein Knick muss als Stützstelle vorkommen und steht dann in
    knick_indizes (Index in punkte).

    richtungen: Richtung der Kurve im Grundriss je Punkt (rad gegen die
    x-Achse, linksdrehend), wenn bekannt – dann wird die Kappennormale genau
    wie in Gely aus ihr gerechnet. Fehlt sie, kommt sie aus den Nachbarpunkten:
    Sehne über beide Nachbarn, an den Enden auf die Tangente des Kreises durch
    drei Punkte gedreht, an einem Knick die einlaufende Richtung (wie
    achspunkt() sie dort liefert). Auf einem gleichmäßig abgetasteten
    Kreisbogen ist das die Tangente; sonst weicht die Normale um Bruchteile
    eines Promilles ab."""
    P = [(p[0] / einheit, p[1] / einheit, p[2] / einheit) for p in punkte]
    n = len(P)
    if n < 2:
        raise ValueError("Es braucht mindestens zwei Stützpunkte.")
    knick_menge = set(knick_indizes or [])

    def sehne(i, j):
        return math.atan2(P[j][1] - P[i][1], P[j][0] - P[i][0])

    def drehung(a, b):
        return (b - a + math.pi) % (2 * math.pi) - math.pi

    roh = []
    for i in range(n):
        if richtungen is not None:
            t = richtungen[i]
        elif i in knick_menge and i > 0:
            t = sehne(i - 1, i)
        elif n > 2 and i == 0 and 1 not in knick_menge:
            # Am Ende die Sehne um den halben Knick der nächsten zurückdrehen:
            # auf einem Kreisbogen ist das genau die Tangente
            a = sehne(0, 1)
            t = a - drehung(a, sehne(1, 2)) / 2
        elif n > 2 and i == n - 1 and n - 2 not in knick_menge:
            a = sehne(n - 2, n - 1)
            t = a + drehung(sehne(n - 3, n - 2), a) / 2
        else:
            t = sehne(max(0, i - 1), min(n - 1, i + 1))
        roh.append([P[i][0], P[i][1], P[i][2], None, t, quergefaelle_prozent])
    punkte_, knicke, u = _tabelle(roh, 1, [i in knick_menge for i in range(n)])
    # Nullpunkt in derselben Einheit wie die Punkte; die Bahn führt ihn in mm
    np_ = nullpunkt or {"x": 0, "y": 0}
    return _rand(punkte_, knicke, u, {"x": np_["x"] / einheit * 1000, "y": np_["y"] / einheit * 1000})

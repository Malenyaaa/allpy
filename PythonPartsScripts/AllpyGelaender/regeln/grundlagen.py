"""Gemeinsame Regeln für Rechnung und Bauteile – 1:1 aus Gely.

stabTeilung, verankFuss, handlaufHoehe, holmQuer/holmHoch, holmHoehen,
ohrMasse, ohrLaengsEnde, feldTyp. Das Rechenergebnis r ist ein Wörterbuch mit
denselben Schlüsseln wie in Gely; dazu kommen r["hlArt"] und r["rahmenUnten"],
die in Gely globale Variablen sind.
"""
from __future__ import annotations

import math

from .profile import HA85, HANDLAUF
from .sonder import typ_aus_wert

# Holm 60×40×4 liegt flach: 60 quer zum Geländer, 40 hoch
HOLM_QUER, HOLM_HOCH = 60, 40


def js_round(x: float) -> int:
    """Math.round aus JavaScript: .5 rundet immer nach oben (Python rundet zur geraden Zahl)"""
    return math.floor(x + 0.5)


def zahl(v) -> float:
    """Wie zahl() in Gely: ein leeres oder ungültiges Feld liest sich als 0"""
    if v is None:
        return 0.0
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return f if math.isfinite(f) else 0.0


def stab_teilung(t: dict, lichte: float, b: float, m_fest: float) -> dict | None:
    """Stabteilung in einer lichten Weite. m_fest > 0 gibt die Anzahl vor."""
    if not (lichte > 0) or not (b > 0):
        return None
    m = js_round(m_fest) if m_fest > 0 else max(0, math.ceil((lichte - t["wMax"]) / (t["wMax"] + b)))
    w = (lichte - m * b) / (m + 1)
    return {"m": m, "w": w, "achs": w + b}


def verank_fuss(v: dict | None, moertel: float) -> float:
    """Höhe des Pfostenfußes über der Kappe"""
    if not v or v["id"] == "keine" or v.get("einbeton"):
        return 0
    if v.get("moertel"):
        return moertel + v["platte"]["t"]
    return v.get("fuss") or 0


def handlauf_hoehe(t: dict, hl_art: str | None) -> float:
    """Bauhöhe des Handlaufs (bei Gel 7 der Rohrdurchmesser)"""
    if t.get("rohr"):
        return t["rohr"]
    if t.get("hlHohl"):
        return t["hlHohl"]["hoch"] + (HA85["ueber"] if t.get("hlAufsatz") == "HA 85" else 0)
    return HANDLAUF[hl_art or t["handlauf"]["art"]]["hoehe"] if t.get("handlauf") else 40


def holm_quer(t: dict) -> float:
    return t.get("holmQuer") or HOLM_QUER


def holm_hoch(t: dict) -> float:
    return t.get("holmHoch") or HOLM_HOCH


def holm_hoehen(r: dict) -> list[float]:
    """Achshöhen der Holme über der Kappe. Gesamthöhe = Fuß + Pfosten + Handlauf;
    was am Pfosten sitzt, zählt vom Pfostenfuß und wird mit ihm angehoben."""
    t, aus = r["t"], []
    if not r["gueltig"] or not r.get("holme"):
        return aus
    hh = holm_hoch(t)
    F = r.get("fuss") or 0
    H = r["h"] - F
    # Feste Holmhöhen des Regelwerks gehen vor; sie gelten für h ohne Fuß
    if t.get("holmFest"):
        feste = t["holmFest"](H)
        if feste:
            return [F + z for z in feste[:r["holme"]]]
    if t.get("rohr"):
        # Gel 7: gleiche lichte Abstände Fuß – Holm – Holm – Handlauf
        dHo, dHl = t["qHolm"]["d"], t["qHandlauf"]["d"]
        a = (H - r["holme"] * dHo - dHl) / (r["holme"] + 1)
        for i in range(1, r["holme"] + 1):
            aus.append(F + i * a + (i - 1) * dHo + dHo / 2)
    elif t.get("fuell"):
        # Gel 5: Holm auf den Kurzpfosten. Gel 4: 120 licht zur Kappe bzw. zum Handlauf.
        aus.append(F + (t.get("kurzpfosten") or t.get("stabRand")) + hh / 2)
        if t.get("stabRand") and r["holme"] >= 2:
            aus.append(r["h"] - handlauf_hoehe(t, r.get("hlArt")) - t["stabRand"] - hh / 2)
    else:
        for i in range(1, r["holme"] + 1):
            aus.append(F + H * i / (r["holme"] + 1))
    return aus


def ohr_masse(r: dict) -> dict | None:
    """Maße des Geländerohrs an beiden Enden, oder None (siehe ohrMasse in Gely).
    oL/oR Ohrlänge ab Endpfostenachse bis Außenkante, kL/kR Außenkanten, bauL/bauR
    ob gebaut wird, rohr Rohrschlaufe (Gel 7), RL/RR Eckradius auf der Rohrachse,
    dq/dh Profil, zOben/zUnten Gurtachsen (Gitter-Ohr: Rahmenober-/unterkante),
    riegel Zwischenriegel, aL/aR Anschluss, fL/fR Pfostenflanken, xL/xR Achsen der
    äußeren Stäbe (Gitter-Ohr: Außenkante)."""
    t = r["t"]
    if not r["gueltig"] or not (r["ohrL"] > 0 or r["ohrR"] > 0):
        return None

    hh = t.get("rohr") or holm_hoch(t)
    dq = t.get("rohr") or holm_quer(t)
    hlH = handlauf_hoehe(t, r.get("hlArt"))
    hoehen = holm_hoehen(r)
    q_pf = t.get("qPfosten")

    if t.get("gitter"):
        # Gittergeländer: das Ohr ist ein weiterer Gitterrahmen ohne Gurte und äußeren Stab
        g = t["gitter"]
        z1 = r["fuss"] + r["rahmenUnten"]
        z2 = r["h"] - hlH - g["oben"]
        if z2 - z1 < 3 * g["schenkel"]:
            return None
        aL, aR = r["achsen"][0], r["achsen"][r["n"]]
        halb = ((q_pf and q_pf.get("d")) or t["pfosten"]) / 2
        oMin = halb + g["luft"] + 2 * g["schenkel"] + g["masche"]

        def bau_g(o: float) -> bool:
            return o > 0 and o >= oMin - 1e-9

        return {"oL": r["ohrL"], "oR": r["ohrR"], "zOben": z2, "zUnten": z1, "riegel": [],
                "bauL": bau_g(r["ohrL"]), "bauR": bau_g(r["ohrR"]), "rohr": False, "gitterOhr": True,
                "RL": 0, "RR": 0, "dq": dq, "dh": hh,
                "aL": aL, "aR": aR, "fL": aL - halb, "fR": aR + halb, "halb": halb, "oMin": oMin,
                "xL": aL - r["ohrL"], "xR": aR + r["ohrR"],
                "kL": aL - r["ohrL"] if bau_g(r["ohrL"]) else aL,
                "kR": aR + r["ohrR"] if bau_g(r["ohrR"]) else aR}

    if t.get("bogen"):
        zOben = r["h"] - t["rohr"] / 2
    elif t.get("gitter"):
        zOben = r["h"] - hlH - t["gitter"]["oben"] - hh / 2
    elif t.get("fuell") and len(hoehen) >= 2:
        zOben = hoehen[-1]
    else:
        zOben = r["h"] - hlH - hh / 2
    if hoehen:
        zUnten = hoehen[0]
    else:
        zUnten = r["fuss"] + r["rahmenUnten"] + hh / 2 if t.get("gitter") else r["fuss"] + hh / 2
    D = zOben - zUnten
    if D < 2 * hh:
        return None

    # Holmgeländer: die Zwischenholme laufen als Riegel durch den Rahmen
    riegel = [z for z in hoehen if zUnten + hh < z < zOben - hh] \
        if (not t.get("fuell") and not t.get("gitter") and not t.get("bogen")) else []

    durch = r.get("durchlaufend")
    aL = t["randstab"] if durch else r["achsen"][0]
    aR = r["L"] - t["randstab"] if durch else r["achsen"][r["n"]]
    halb = 0 if durch else ((q_pf and q_pf.get("d")) or t["pfosten"]) / 2

    def achs(o: float) -> float:
        return o - dq / 2

    def bau(o: float) -> bool:
        return o > 0 and achs(o) - halb - dq / 2 >= dq

    def rund(o: float, ein: float) -> float:
        if t.get("bogen") and bau(o):
            return max(0, min(ein or 0, D / 2, achs(o) - halb - dq / 2))
        return 0

    return {"oL": r["ohrL"], "oR": r["ohrR"], "zOben": zOben, "zUnten": zUnten, "riegel": riegel,
            "bauL": bau(r["ohrL"]), "bauR": bau(r["ohrR"]), "rohr": bool(t.get("bogen")),
            "RL": rund(r["ohrL"], r["radiusAchseL"]), "RR": rund(r["ohrR"], r["radiusAchseR"]), "dq": dq, "dh": hh,
            "aL": aL, "aR": aR, "fL": aL - halb, "fR": aR + halb, "halb": halb,
            "oMin": halb + 2 * dq,
            "xL": aL - achs(r["ohrL"]) if r["ohrL"] > 0 else aL,
            "xR": aR + achs(r["ohrR"]) if r["ohrR"] > 0 else aR,
            "kL": aL - r["ohrL"] if bau(r["ohrL"]) else aL,
            "kR": aR + r["ohrR"] if bau(r["ohrR"]) else aR}


def bogen_an_lot(xv: float, zl: float, R: float, seite: int, oben: bool, b: float = 0.0) -> dict:
    """Bogen zwischen einem lotrechten Rohr (Endpfosten, senkrechtes Rohr der
    Schlaufe) bei xv und einem Längsrohr auf Höhe zl, das der Neigung b folgt
    (rad, positiv = steigt vom Ende nach innen) – bogenAnLot in Gely. Gestreckt
    gerechnet: x längs der geneigten Kappe, z lotrecht darüber. oben: das
    Längsrohr liegt über dem Mittelpunkt (Handlauf), sonst darunter (unterster
    Holm). Der Bogen trifft das Längsrohr tangential und endet lotrecht auf xv;
    sein Winkel ist 90° − b oben, 90° + b unten. Liefert cx, cz (Mittelpunkt),
    zv (Höhe des Bogenendes über xv), xr (Ende des Längsrohrs) und neig
    (für den Bauteil, nur wenn geneigt)."""
    b = 0.0 if abs(b or 0.0) < 1e-9 else b
    sg = 1 if oben else -1
    c, s = math.cos(b), math.sin(b)
    return {"cx": xv - seite * R / c, "cz": zl - sg * R / c, "zv": zl + R * math.tan(b) - sg * R / c,
            "xr": xv - seite * R * (1 - sg * s) / c, "neig": {"neig": b} if b else {}}


def ohr_laengs_ende(r: dict, seite: int, art: str, b: float = 0.0) -> float | None:
    """Wo ein Längsteil an einem Ende mit Ohr aufhört; None heißt wie ohne Ohr.
    art: "handlauf", "unten" (unterster Holm) oder "holm"."""
    o = r.get("ohrM")
    if not o or not (o["bauL"] if seite < 0 else o["bauR"]):
        return None
    x_aus = o["xL"] if seite < 0 else o["xR"]
    R = o["RL"] if seite < 0 else o["RR"]
    if o.get("gitterOhr"):
        return x_aus if art == "handlauf" else None
    if not o["rohr"]:
        return x_aus + seite * o["dq"] / 2 if art == "handlauf" else None
    if art in ("handlauf", "unten") and R > 0:
        return bogen_an_lot(x_aus, 0.0, R, seite, art == "handlauf", b)["xr"]
    return x_aus - seite * o["dq"] / 2


def feld_typ(r: dict, fd: dict) -> dict:
    """Der wirksame Typ eines Feldes: der Haupttyp, sofern kein Sonderfeld „anderer Typ“ etwas anderes sagt"""
    s = fd.get("sonder")
    if s and s.get("typ") is not None:
        tf = typ_aus_wert(s["typ"], r["typen"])
        if tf and not sonder_typ_grund(r["t"], tf):
            return tf
    return r["t"]


def sonder_typ_grund(t: dict | None, tf: dict | None) -> str:
    """Passt ein Typ als Sonderfeld „anderer Typ“ zum Haupttyp? Leer, wenn ja,
    sonst der Grund: GFK und Stahl sind getrennte Systeme (beide
    Richtungen), Rechteckholme an Rundrohrpfosten haben kaum Schweißfläche"""
    if not t or not tf or tf["kurz"] == t["kurz"]:
        return ""
    if bool(t.get("gfk")) != bool(tf.get("gfk")):
        return (f"{tf['kurz']} ist aus {'GFK' if tf.get('gfk') else 'Stahl'}, {t['kurz']} aus "
                f"{'GFK' if t.get('gfk') else 'Stahl'} — zwei getrennte Systeme, ein Stoß zwischen beiden ist nicht vorgesehen.")
    if t.get("rohr") and not tf.get("rohr") and tf.get("holme") and not tf.get("fuell") and not tf.get("gitter"):
        return (f"{tf['kurz']} hat Rechteckholme, {t['kurz']} Rundrohrpfosten — am Rohr bleibt für den Holm "
                f"kaum Schweißfläche.")
    return ""

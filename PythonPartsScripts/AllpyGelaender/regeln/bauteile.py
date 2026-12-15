"""Bauteilliste aus dem Rechenergebnis – 1:1 aus Gely (bauteile, verankBauen,
rahmenFeld, rahmenOhr, abschnitteOhne, fugenLuecken, laengsAbschnitte,
holmAbschnitte).

Nullpunkt am Geländeranfang, x längs, y quer, z Höhe über der Kappe. Jedes
Teil ist ein Wörterbuch mit denselben Schlüsseln wie in Gely:

  art "quader"  Hüllquader x, y, z, dx, dy, dz und Querschnitt profil.
                achse "z": lotrecht extrudiert (Querschnitt dx × dy, Länge dz),
                achse "y": quer extrudiert (Querschnitt dx × dz, Länge dy),
                ohne achse: längs, wenn dx ≥ dz (Querschnitt dz hoch × dy breit,
                Länge dx), sonst lotrecht.
  art "profil"  Handlauf mit eigener Kontur [y, z] (z = 0 ist zOben), längs
                extrudiert von x über laenge; y, z, dx, dy, dz sind der Hüllquader.
  art "bogen"   Bogen aus dem Rohr profil um den Mittelpunkt (cx, 0, cz)
                mit Achsradius R in der x-z-Ebene: beginnt lotrecht bei
                x = cx + seite·R, z = cz und endet eben waagerecht bei x = cx,
                z = cz + R (oben) bzw. cz − R (nicht oben). Mit neig (Neigung
                an diesem Ende, bauteile(r, neig) auf einer Bahn) endet er
                tangential am geneigten Längsrohr, Winkel 90° ∓ neig
                (grundlagen.bogen_an_lot).
Marken: verank (gehört zur Verankerung), kappe (liegt auf der Kappe), lot
(steht lotrecht, Fundament), ohr (gehört zum Geländerohr).
"""
from __future__ import annotations

from .grundlagen import (bogen_an_lot, feld_typ, handlauf_hoehe, holm_hoch, holm_hoehen, holm_quer, ohr_laengs_ende,
                         stab_teilung, zahl)
from .profile import HA85, HANDLAUF


def _hat(sd: dict | None, art: str) -> bool:
    """fd.sonder.art !== undefined aus JavaScript"""
    return bool(sd) and sd.get(art) is not None


def abschnitte_ohne(x1: float, x2: float, luecken: list[list[float]]) -> list[list[float]]:
    """Bricht die Strecke [x1, x2] an einer Liste von Lücken auf"""
    if not luecken:
        return [[x1, x2]]
    luecken.sort(key=lambda p: p[0])
    aus, cur = [], x1
    for a, b in luecken:
        if a > cur:
            aus.append([cur, min(a, x2)])
        cur = max(cur, b)
    if x2 > cur:
        aus.append([cur, x2])
    return [[a, b] for a, b in aus if b - a > 0.01]


def fugen_luecken(r: dict, x1: float, x2: float) -> list[list[float]]:
    """Dehnfugen: in der Feldmitte bleibt das Einstellmaß Δc frei"""
    luecken = []
    for f in r.get("felder") or []:
        if not _hat(f["sonder"], "fuge"):
            continue
        dc = max(_oder0(f["sonder"]["fuge"]), 0)
        mitte = (f["von"] + f["bis"]) / 2
        if x1 < mitte < x2:
            luecken.append([max(x1, mitte - dc / 2), min(x2, mitte + dc / 2)])
    return luecken


def _oder0(v) -> float:
    """v || 0 aus JavaScript"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0
    return f if f == f and f != 0 else 0


def laengs_abschnitte(r: dict, x1: float, x2: float) -> list[list[float]]:
    """Handlauf: läuft über alles hinweg, nur an Dehnfugen getrennt"""
    return abschnitte_ohne(x1, x2, fugen_luecken(r, x1, x2))


def holm_feld_typ(r: dict, fd: dict) -> dict | None:
    """Feld „anderer Typ“ mit einem Holmgeländer (keine Füllung, die Holme sind
    die Füllung): dessen Typ, sonst None. Das Feld bekommt die Holme dieses
    Typs, die Holme des Haupttyps sind dort unterbrochen."""
    if r.get("durchlaufend") or _hat(fd["sonder"], "leer"):
        return None
    tf = feld_typ(r, fd)
    if tf["kurz"] != r["t"]["kurz"] and tf.get("holme") and not tf.get("fuell") and not tf.get("gitter"):
        return tf
    return None


def holm_feld_hoehen(r: dict, tf: dict) -> list[float]:
    """Achshöhen der Holme in einem solchen Feld – nach der Regel seines Typs"""
    return holm_hoehen({**r, "t": tf, "holme": tf["holme"]["regel"](zahl(r["h"]))})


def holm_abschnitte(r: dict, x1: float, x2: float) -> list[list[float]]:
    """Holme: zusätzlich an Feldern ohne Füllung, an Feldern eines Typs ohne Holme
    und an Feldern eines Holmgeländers (eigene Holme) unterbrochen. An einer
    Ecke endet der Holm am Eckpfosten, gerade geschnitten, statt auf Gehrung
    weiterzulaufen – die Spitze stand in spitzen Ecken hinten heraus. Nicht bei
    durchlaufender Teilung (Gel 5): der Holm liegt über dem Kurzpfosten und
    bleibt auf Gehrung."""
    luecken = fugen_luecken(r, x1, x2)
    for k in ([] if r.get("durchlaufend") else (r.get("ecken") or [])):
        if x1 < k < x2:
            luecken.append([k, k])
    for fd in r.get("felder") or []:
        frei = _hat(fd["sonder"], "leer")
        if not frei and feld_typ(r, fd).get("holme") and not holm_feld_typ(r, fd):
            continue
        a, b = max(x1, fd["von"]), min(x2, fd["bis"])
        if b > a:
            luecken.append([a, b])
    return abschnitte_ohne(x1, x2, luecken)


def verank_bauen(r: dict, achse: float, quader) -> None:
    """Die Körper der Verankerung unter einem Pfosten, alle lotrecht ("z")"""
    V, t = r["verank"], r["t"]
    if not V or V["id"] == "keine" or V.get("einbeton"):
        return
    flach = {"typ": "rechteck"}

    if V.get("fundament"):                              # Gel 7: Betonblock unter z = 0
        F = V["fundament"]
        quader("Fundament", flach, achse - F["b"] / 2, -F["b"] / 2, -F["tiefe"], F["b"], F["b"], F["tiefe"], "z")
        return

    if V.get("moertel"):                                # Gel 14, A-GEL 30, A-GEL 35
        m, b = r["moertel"], V["platte"]["b"]
        zP = m + V["platte"]["t"]
        # Gel 14: das Mörtelbett läuft von seiner Oberkante unter 45° nach außen bis
        # auf die Kappe (RiZ Gel 14), unten je Seite um seine Dicke breiter. x, dx, dy
        # bleiben die Oberseite; fase am Profil sagt, wie weit die Unterseite übersteht.
        bett = {"typ": "rechteck", "fase": m} if V.get("id") == "gel14" else flach
        if m > 0:
            quader("Mörtelbett", bett, achse - b / 2, -b / 2, 0, b, b, m, "z")
        quader("Fußplatte", flach, achse - b / 2, -b / 2, m, b, b, V["platte"]["t"], "z")
        D = V.get("duebel")
        if D:
            a = D["abstand"] / 2
            for sx in (-1, 1):
                for sy in (-1, 1):
                    xm, ym = achse + sx * a, sy * a
                    quader("Dübel", {"typ": "kreis", "d": D["d"]}, xm - D["d"] / 2, ym - D["d"] / 2, 0,
                           D["d"], D["d"], zP + D["dick"] + D["mutter"] + 4, "z")
                    quader("Scheibe", {"typ": "kreis", "d": D["scheibe"]}, xm - D["scheibe"] / 2, ym - D["scheibe"] / 2,
                           zP, D["scheibe"], D["scheibe"], D["dick"], "z")
                    quader("Mutter", {"typ": "sechskant", "sw": D["sw"]}, xm - D["sw"] / 2, ym - D["sw"] / 2,
                           zP + D["dick"], D["sw"], D["sw"], D["mutter"], "z")
        return

    if V.get("schuh"):                                  # Gel 13
        P = V["platte"]
        S = V["schuh"]["gel5"] if (t.get("kurzpfosten") and V["schuh"].get("gel5")) else V["schuh"]
        quader("Fußplatte", flach, achse - P["b"] / 2, -P["b"] / 2, P["oben"] - P["t"], P["b"], P["b"], P["t"], "z")
        quader("Pfostenschuh", {"typ": "rechteckhohl", "wand": S["wand"], "ri": S["wand"], "ra": 2 * S["wand"]},
               achse - S["b"] / 2, -S["b"] / 2, P["oben"], S["b"], S["b"], V["fuss"] - P["oben"], "z")
        A = V.get("anker")
        if A:
            a = A["abstand"] / 2
            zA = P["oben"] - P["t"] - A["laenge"]
            for sx in (-1, 1):
                for sy in (-1, 1):
                    quader("Anker", {"typ": "kreis", "d": A["d"]},
                           achse + sx * a - A["d"] / 2, sy * a - A["d"] / 2, zA, A["d"], A["d"], A["laenge"], "z")


def bauteile(r: dict, neig: dict | None = None) -> list[dict]:
    """Alle Körper des Geländers (bauteile in Gely). neig: Neigung an den
    Enden ({"L", "R"} in rad, end_neigung in abbilden.py) – nur auf einer Bahn,
    sonst bleibt alles waagerecht."""
    if not r["gueltig"]:
        return []
    t, aus = r["t"], []

    def n_e(seite: int) -> float:
        return ((neig or {}).get("L" if seite < 0 else "R")) or 0.0

    def quader(name, profil, x, y, z, dx, dy, dz, achse=None):
        q = {"art": "quader", "name": name, "profil": profil, "x": x, "y": y, "z": z, "dx": dx, "dy": dy, "dz": dz}
        if achse is not None:
            q["achse"] = achse
        aus.append(q)

    durch = r.get("durchlaufend")
    xA, xE = r["achsen"][0], r["achsen"][r["n"]]
    # bei Rohrgeländern zählt die Höhe bis Oberkante Handlauf
    achs_hoehe = r["h"] - t["rohr"] / 2 if t.get("rohr") else r["h"]

    # Eckradien der Enden (Gel 7), je Ende begrenzt an Höhe und halber Länge
    def eck_r(eingetragen: float) -> float:
        return max(0, min(eingetragen, achs_hoehe - 100, (xE - xA) / 2 - 100)) if t.get("bogen") else 0

    ohr = r.get("ohrM")
    RL = 0 if ohr and ohr["bauL"] else eck_r(r["radiusAchseL"])
    RR = 0 if ohr and ohr["bauR"] else eck_r(r["radiusAchseR"])
    hlH = handlauf_hoehe(t, r.get("hlArt"))
    if t.get("kurzpfosten"):
        pfosten_hoehe = r["fuss"] + t["kurzpfosten"]
    else:
        pfosten_hoehe = achs_hoehe if t.get("rohr") else r["h"] - hlH
    hq, hh = holm_quer(t), holm_hoch(t)

    # Pfosten – bei Gel 7 enden die Endpfosten unter dem Bogen
    for i in range(r["n"] + 1):
        achse = r["achsen"][i]
        if durch:
            grenze_l, grenze_r = t["randstab"] + t["pfosten"] / 2, r["L"] - t["randstab"] - t["pfosten"] / 2
            achse = min(max(achse, grenze_l), grenze_r)
        r_ende = RL if i == 0 else (RR if i == r["n"] else 0)
        hoehe = (bogen_an_lot(achse, achs_hoehe, r_ende, -1 if i == 0 else 1, True, n_e(-1 if i == 0 else 1))["zv"]
                 if r_ende > 0 else pfosten_hoehe)
        q_pf = t.get("qPfosten")
        d = q_pf["d"] if q_pf and q_pf.get("d") else t["pfosten"]
        z_fuss = -r["verank"]["einbeton"]["tiefe"] if r["verank"].get("einbeton") else r["fuss"]
        if hoehe - z_fuss > 1:
            quader("Pfosten", t["qPfosten"], achse - d / 2, -d / 2, z_fuss, d, d, hoehe - z_fuss)
            # Gel 7: der Endpfosten geht oben in den Bogen über – Kopf waagerecht wie
            # dessen Anfang, sonst klafft auf Gefälle ein Keil (Marke lotKopf)
            if r_ende > 0:
                aus[-1]["lotKopf"] = True
            # Gel 5: der Kurzpfosten steht auf der Bahn in der Winkelhalbierenden der Holmsehnen
            # (abbilden.halb_richtung), mit ihm alles, was zu ihm gehört (unten)
            if t.get("kurzpfosten"):
                aus[-1]["halbierende"] = True
        marke = len(aus)
        verank_bauen(r, achse, quader)
        for k in range(marke, len(aus)):
            aus[k]["verank"] = True
            aus[k]["pfostenAchse"] = achse      # nach ihr richten sich die Teile auf der Bahn
            if t.get("kurzpfosten"):
                aus[k]["halbierende"] = True
            aus[k]["kappe"] = aus[k]["name"] != "Pfostenschuh" and aus[k]["name"] != "Fundament"
            if aus[k]["name"] == "Fundament":
                aus[k]["lot"] = True

    # Bögen an den Enden (Gel 7)
    for seite, R, xv in ((-1, RL, xA), (1, RR, xE)):
        if R > 0:
            B = bogen_an_lot(xv, achs_hoehe, R, seite, True, n_e(seite))
            aus.append({"art": "bogen", "name": "Bogen", "profil": t["qHandlauf"], "cx": B["cx"], "cz": B["cz"],
                        "R": R, "seite": seite, "oben": True, **B["neig"]})

    # Geländerohr an beiden Enden
    ohr_marke = len(aus)
    if ohr:
        for seite in (-1, 1):
            if not (ohr["bauL"] if seite < 0 else ohr["bauR"]):
                continue
            if ohr.get("gitterOhr"):
                rahmen_ohr(r, t, seite, quader)
                continue
            dq, dh = ohr["dq"], ohr["dh"]
            x_aus = ohr["xL"] if seite < 0 else ohr["xR"]
            x_fl = ohr["fL"] if seite < 0 else ohr["fR"]
            if ohr["rohr"]:
                # Rohrschlaufe: zwei Bögen und das senkrechte Rohr dazwischen
                R = ohr["RL"] if seite < 0 else ohr["RR"]
                Bo = bogen_an_lot(x_aus, ohr["zOben"], R, seite, True, n_e(seite))
                Bu = bogen_an_lot(x_aus, ohr["zUnten"], R, seite, False, n_e(seite))
                z1 = Bu["zv"] if R > 0 else ohr["zUnten"] - t["qHolm"]["d"] / 2
                z2 = Bo["zv"] if R > 0 else ohr["zOben"] + dh / 2
                if z2 - z1 > 1:
                    quader("Ohr", t["qHandlauf"], x_aus - dq / 2, -dq / 2, z1, dq, dq, z2 - z1, "z")
                    # oben und unten schließt ein Bogen an: beide Enden waagerecht wie dessen Anfang
                    if R > 0:
                        aus[-1].update(lotKopf=True, lotFuss=True)
                if R > 0:
                    aus.append({"art": "bogen", "name": "Ohr", "profil": t["qHandlauf"], "cx": Bo["cx"],
                                "cz": Bo["cz"], "R": R, "seite": seite, "oben": True, **Bo["neig"]})
                    aus.append({"art": "bogen", "name": "Ohr", "profil": t["qHandlauf"], "cx": Bu["cx"],
                                "cz": Bu["cz"], "R": R, "seite": seite, "oben": False, **Bu["neig"]})
                continue
            # Gurte stoßen stumpf an Pfostenflanke und äußeren Stab
            x_stoss = x_aus - seite * dq / 2
            a1, a2 = min(x_fl, x_stoss), max(x_fl, x_stoss)
            for z in [ohr["zUnten"], *ohr["riegel"], ohr["zOben"]]:
                quader("Ohr", t["qHolm"], a1, -dq / 2, z - dh / 2, a2 - a1, dq, dh)
            zs1, zs2 = ohr["zUnten"] - dh / 2, ohr["zOben"] + dh / 2
            quader("Ohr", t["qHolm"], x_aus - dq / 2, -dq / 2, zs1, dq, dq, zs2 - zs1, "z")
    for i in range(ohr_marke, len(aus)):
        aus[i]["ohr"] = True

    # Handlauf: 50 über die Endpfosten, bei Gel 7 zwischen den Bögen, bei Gel 5
    # über die volle Länge, mit Ohr bis an dessen Außenkante bzw. den Bogen
    ox_l, ox_r = ohr_laengs_ende(r, -1, "handlauf", n_e(-1)), ohr_laengs_ende(r, 1, "handlauf", n_e(1))
    hx1 = (bogen_an_lot(xA, achs_hoehe, RL, -1, True, n_e(-1))["xr"] if RL > 0
           else (ox_l if ox_l is not None else (0 if durch else xA - 50)))
    hx2 = (bogen_an_lot(xE, achs_hoehe, RR, 1, True, n_e(1))["xr"] if RR > 0
           else (ox_r if ox_r is not None else (r["L"] if durch else xE + 50)))
    for a1, a2 in laengs_abschnitte(r, hx1, hx2):
        if a2 - a1 < 1:
            continue
        if t.get("rohr"):
            quader("Handlauf", t["qHandlauf"], a1, -t["rohr"] / 2, r["h"] - t["rohr"], a2 - a1, t["rohr"], t["rohr"])
        elif t.get("hlHohl"):
            q = t["hlHohl"]
            ha = HA85 if t.get("hlAufsatz") == "HA 85" else None
            ue = ha["ueber"] if ha else 0
            quader("Handlauf", {"typ": "rechteckhohl", "wand": q["wand"], "ri": q["ri"], "ra": q["ra"]},
                   a1, -q["quer"] / 2, r["h"] - ue - q["hoch"], a2 - a1, q["quer"], q["hoch"])
            if ha:
                ys, zs = [p[0] for p in ha["kontur"]], [p[1] for p in ha["kontur"]]
                aus.append({"art": "profil", "name": "Handlauf HA 85", "kontur": ha["kontur"], "x": a1, "laenge": a2 - a1,
                            "zOben": r["h"], "y": min(ys), "z": r["h"] + min(zs),
                            "dx": a2 - a1, "dy": max(ys) - min(ys), "dz": max(zs) - min(zs)})
        else:
            hl = HANDLAUF[r.get("hlArt") or t["handlauf"]["art"]]
            for teil in hl["teile"]:
                k = teil["kontur"]
                pts = k["aussen"] if isinstance(k, dict) else k
                ys, zs = [p[0] for p in pts], [p[1] for p in pts]
                aus.append({"art": "profil", "name": teil["name"], "kontur": k, "x": a1, "laenge": a2 - a1,
                            "zOben": r["h"] + teil["oben"],
                            "y": min(ys), "z": r["h"] + teil["oben"] + min(zs),
                            "dx": a2 - a1, "dy": max(ys) - min(ys), "dz": max(zs) - min(zs)})

    # Holme – an Rahmen- und Freifeldern unterbrochen
    hox1 = t["randstab"] if durch else xA
    hox2 = r["L"] - t["randstab"] if durch else xE
    for z in holm_hoehen(r):
        art = "unten" if ohr and abs(z - ohr["zUnten"]) < 1e-6 else "holm"
        e_l, e_r = ohr_laengs_ende(r, -1, art, n_e(-1)), ohr_laengs_ende(r, 1, art, n_e(1))
        for a1, a2 in holm_abschnitte(r, e_l if e_l is not None else hox1, e_r if e_r is not None else hox2):
            if a2 - a1 < 1:
                continue
            if t.get("rohr"):
                # Ein Holmrohr dicker als das Pfostenrohr stößt stumpf an die Pfostenflanke
                b1, b2 = a1, a2
                dP, dH = t["qPfosten"]["d"], t["qHolm"]["d"]
                if dH > dP + 1e-6:
                    if any(abs(x - a1) < 1e-6 for x in r["achsen"]):
                        b1 = a1 + dP / 2
                    if any(abs(x - a2) < 1e-6 for x in r["achsen"]):
                        b2 = a2 - dP / 2
                if b2 - b1 >= 1:
                    quader("Holm", t["qHolm"], b1, -dH / 2, z - dH / 2, b2 - b1, dH, dH)
            else:
                quader("Holm", t["qHolm"], a1, -hq / 2, z - hh / 2, a2 - a1, hq, hh)

    # Felder eines Holmgeländers: dessen Holme, von Pfostenachse zu Pfostenachse
    if not durch:
        for fd in r["felder"]:
            tf = holm_feld_typ(r, fd)
            if not tf:
                continue
            hq_f, hh_f = holm_quer(tf), holm_hoch(tf)
            for z in holm_feld_hoehen(r, tf):
                for a1, a2 in laengs_abschnitte(r, fd["von"], fd["bis"]):
                    if a2 - a1 < 1:
                        continue
                    if tf.get("rohr"):
                        b1, b2 = a1, a2
                        dP = (t.get("qPfosten") or {}).get("d")
                        dH = tf["qHolm"]["d"]
                        if dP and dH > dP + 1e-6:
                            if any(abs(x - a1) < 1e-6 for x in r["achsen"]):
                                b1 = a1 + dP / 2
                            if any(abs(x - a2) < 1e-6 for x in r["achsen"]):
                                b2 = a2 - dP / 2
                        if b2 - b1 >= 1:
                            quader("Holm", tf["qHolm"], b1, -dH / 2, z - dH / 2, b2 - b1, dH, dH)
                    else:
                        quader("Holm", tf["qHolm"], a1, -hq_f / 2, z - hh_f / 2, a2 - a1, hq_f, hh_f)

    # Füllung: Höhenlage für alle Felder gleich, Teilung je Feld
    hoehen = holm_hoehen(r)
    zU = hoehen[0] + hh / 2 if hoehen else 0
    zO = hoehen[1] - hh / 2 if len(hoehen) >= 2 else r["h"] - hlH

    # Gel 5: Stäbe über die ganze Länge, an den Enden Randstäbe
    if t.get("fuell") and durch and r.get("m") is not None and r["w"] >= 0:
        rb = t["randstabBreite"]
        for x in (t["randstab"], r["L"] - t["randstab"] - rb):
            quader("Randstab", t["qHolm"], x, -hq / 2, zU, rb, hq, zO - zU)
        for j in range(1, r["m"] + 1):
            quader("Füllstab", t["qStab"], r["feldAnfang"] + r["w"] + (j - 1) * r["achs"], -15, zU, r["b"], 30, zO - zU)

    # Feldweise Füllung – Füllstäbe oder Rahmen, je nach Typ des Feldes
    if not durch:
        for fd in r["felder"]:
            if _hat(fd["sonder"], "leer"):
                continue
            tf = feld_typ(r, fd)
            if tf.get("fuell"):
                b = r["b"] if tf is t else (tf.get("bStd") or r["b"])
                s = fd.get("stab") if (tf is t and fd.get("stab")) else stab_teilung(tf, fd["laenge"] - t["pfosten"], b, 0)
                if not s:
                    continue
                q_st = tf.get("qStab")
                tiefe = (q_st and q_st.get("d")) or tf.get("stabTiefe") or 30
                for j in range(1, s["m"] + 1):
                    pos = fd["von"] + t["pfosten"] / 2 + s["w"] + b / 2 + (j - 1) * s["achs"]
                    quader("Füllstab", tf.get("qStab"), pos - b / 2, -tiefe / 2, zU, b, tiefe, zO - zU)
            elif tf.get("gitter"):
                rahmen_feld(r, tf, fd, quader, hlH)

    # Füllung im Ohr (beim Gittergeländer ist das Ohr selbst der Rahmen)
    fuell_marke = len(aus)
    if ohr and not ohr.get("gitterOhr"):
        for seite in (-1, 1):
            laenge = ohr["oL"] if seite < 0 else ohr["oR"]
            if not (laenge > 0):
                continue
            x_aus = ohr["xL"] if seite < 0 else ohr["xR"]
            x_stoss = x_aus - seite * hq / 2
            x_fl = ohr["fL"] if seite < 0 else ohr["fR"]
            lichte = seite * (x_stoss - x_fl)
            if lichte < hq:
                continue
            links = min(x_fl, x_stoss)
            if t.get("fuell"):
                zu, zo = ohr["zUnten"] + hh / 2, ohr["zOben"] - hh / 2
                s = stab_teilung(t, lichte, r["b"], 0)
                if s:
                    for j in range(1, s["m"] + 1):
                        q_st = t.get("qStab")
                        tiefe = (q_st and q_st.get("d")) or t.get("stabTiefe") or 30
                        pos = links + s["w"] + r["b"] / 2 + (j - 1) * s["achs"]
                        quader("Füllstab", t.get("qStab"), pos - r["b"] / 2, -tiefe / 2, zu, r["b"], tiefe, zo - zu)
            elif t.get("gitter"):
                fd = {"von": links - t["pfosten"] / 2, "bis": links + lichte + t["pfosten"] / 2}
                rahmen_feld(r, t, fd, quader, hlH)
    for i in range(fuell_marke, len(aus)):
        aus[i]["ohr"] = True

    return aus


def _schrauben(quader, g: dict):
    """Eine Schraubstelle: Kopf, Schaft, Scheibe, Mutter quer durch die Ebene ("y")"""
    bo, sw = g["bolzen"], g.get("sw") or 19
    kopf, mutter, scheibe, ueber = 8, 10, 2.5, 4
    rund, sechs = {"typ": "kreis", "d": bo}, {"typ": "sechskant", "sw": sw}

    def schrauben(xm, zb, y1, y2):
        quader("Schraube", sechs, xm - sw / 2, y1 - kopf, zb - sw / 2, sw, kopf, sw, "y")
        quader("Schraube", rund, xm - bo / 2, y1, zb - bo / 2, bo, (y2 - y1) + scheibe + mutter + ueber, bo, "y")
        quader("Scheibe", {"typ": "kreis", "d": 2 * bo}, xm - bo, y2, zb - bo, 2 * bo, scheibe, 2 * bo, "y")
        quader("Mutter", sechs, xm - sw / 2, y2 + scheibe, zb - sw / 2, sw, mutter, sw, "y")
    return schrauben


def _gitter(quader, g: dict, xi1: float, xi2: float, z1: float, z2: float, sch: float):
    """Drahtgitter im lichten Rahmen"""
    teilung, dr = g["masche"] + g["draht"], g["draht"]
    draht = {"typ": "kreis", "d": dr}
    gz1, gz2 = z1 + sch, z2 - sch
    x = xi1 + teilung / 2
    while x < xi2 - dr:
        quader("Gitterdraht", draht, x - dr / 2, -dr / 2, gz1, dr, dr, gz2 - gz1)
        x += teilung
    z = gz1 + teilung / 2
    while z < gz2 - dr:
        quader("Gitterdraht", draht, xi1, -dr / 2, z - dr / 2, xi2 - xi1, dr, dr)
        z += teilung


def _winkel(quader, blech, xw1, xw2, xi1, xi2, z1, z2, sch, di):
    """Die acht Schenkel des Winkelrahmens"""
    quader("Rahmen", blech, xw1, -di / 2, z1, sch, di, z2 - z1)
    quader("Rahmen", blech, xi2, -di / 2, z1, sch, di, z2 - z1)
    quader("Rahmen", blech, xi1, -di / 2, z2 - sch, xi2 - xi1, di, sch)
    quader("Rahmen", blech, xi1, -di / 2, z1, xi2 - xi1, di, sch)
    quader("Rahmen", blech, xw1, di / 2, z1, di, sch, z2 - z1)
    quader("Rahmen", blech, xw2 - di, di / 2, z1, di, sch, z2 - z1)
    quader("Rahmen", blech, xw1, di / 2, z2 - di, xw2 - xw1, sch, di)
    quader("Rahmen", blech, xw1, di / 2, z1, xw2 - xw1, sch, di)


def rahmen_feld(r: dict, tf: dict, fd: dict, quader, hlH: float) -> None:
    """Rahmen mit Gitterfüllung in einem Feld – Gel 6 und A-GEL 4"""
    t = r["t"]
    g = tf["gitter"]
    sch, di, blech = g["schenkel"], g["dicke"], {"typ": "rechteck"}
    z1 = r["fuss"] + (r["rahmenUnten"] if tf is t else g["unten"])
    z2 = r["h"] - hlH - g["oben"]
    a1, a2 = fd["von"], fd["bis"]
    xw1 = a1 + t["pfosten"] / 2 + g["luft"]
    xw2 = a2 - t["pfosten"] / 2 - g["luft"]
    xi1, xi2 = xw1 + sch, xw2 - sch
    if xi2 - xi1 < 2 * sch or z2 - z1 < 3 * sch:
        return
    _winkel(quader, blech, xw1, xw2, xi1, xi2, z1, z2, sch, di)
    if g.get("randfl"):
        quader("Flachstahl", blech, xw1, -g["randfl"]["dicke"] / 2, z1 - g["randfl"]["breite"],
               xw2 - xw1, g["randfl"]["dicke"], g["randfl"]["breite"])
    if g.get("bolzen"):
        schrauben = _schrauben(quader, g)
        for zb in (z2 - g["bolzenRand"], z1 + g["bolzenRand"]):
            if g.get("lasche"):
                la, ld = g["lasche"], g["lascheDicke"]
                for xv, xb in ((a1 + t["pfosten"] / 2, xw1 + di), (xw2 - di, a2 - t["pfosten"] / 2)):
                    quader("Lasche", blech, xv, -ld / 2, zb - la / 2, xb - xv, ld, la)
                    schrauben((xv + xb) / 2, zb, -ld / 2, ld / 2)
            elif g.get("verbinder"):
                vd, vh = g["verbinder"]["dicke"], g["verbinder"]["hoehe"]
                for xv, xb, xm in ((a1 + t["pfosten"] / 2, xw1 + sch, xw1 + sch / 2),
                                   (xw2 - sch, a2 - t["pfosten"] / 2, xw2 - sch / 2)):
                    quader("Verbindungswinkel", blech, xv, di / 2, zb - vh / 2, xb - xv, vd, vh)
                    schrauben(xm, zb, -di / 2, di / 2 + vd)
    _gitter(quader, g, xi1, xi2, z1, z2, sch)


def rahmen_ohr(r: dict, t: dict, seite: int, quader) -> None:
    """Der Gitterrahmen im Ohr (Gel 6, A-GEL 4): außen bis an die Außenkante des
    Ohrs, Laschen bzw. Winkel nur an der Pfostenseite, innen genügt eine Masche."""
    o, g = r["ohrM"], t["gitter"]
    sch, di, blech = g["schenkel"], g["dicke"], {"typ": "rechteck"}
    z1, z2 = o["zUnten"], o["zOben"]
    xK = o["kL"] if seite < 0 else o["kR"]
    xF = o["fL"] if seite < 0 else o["fR"]
    xP = xF + seite * g["luft"]
    xw1, xw2 = min(xK, xP), max(xK, xP)
    xi1, xi2 = xw1 + sch, xw2 - sch
    if xi2 - xi1 < g["masche"] - 1e-9 or z2 - z1 < 3 * sch:
        return
    _winkel(quader, blech, xw1, xw2, xi1, xi2, z1, z2, sch, di)
    if g.get("randfl"):
        quader("Flachstahl", blech, xw1, -g["randfl"]["dicke"] / 2, z1 - g["randfl"]["breite"],
               xw2 - xw1, g["randfl"]["dicke"], g["randfl"]["breite"])
    if g.get("bolzen"):
        schrauben = _schrauben(quader, g)
        for zb in (z2 - g["bolzenRand"], z1 + g["bolzenRand"]):
            if g.get("lasche"):
                la, ld = g["lasche"], g["lascheDicke"]
                xv, xb = (xw2 - di, xF) if seite < 0 else (xF, xw1 + di)
                quader("Lasche", blech, xv, -ld / 2, zb - la / 2, xb - xv, ld, la)
                schrauben((xv + xb) / 2, zb, -ld / 2, ld / 2)
            elif g.get("verbinder"):
                vd, vh = g["verbinder"]["dicke"], g["verbinder"]["hoehe"]
                xv, xb, xm = (xw2 - sch, xF, xw2 - sch / 2) if seite < 0 else (xF, xw1 + sch, xw1 + sch / 2)
                quader("Verbindungswinkel", blech, xv, di / 2, zb - vh / 2, xb - xv, vd, vh)
                schrauben(xm, zb, -di / 2, di / 2 + vd)
    _gitter(quader, g, xi1, xi2, z1, z2, sch)

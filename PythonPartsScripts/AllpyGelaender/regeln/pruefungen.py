"""Prüfungen, die Gely und das PythonPart teilen – 1:1 aus Gely (pruefEckradius,
pruefAusfachung), Satz für Satz gleich; der Vergleichslauf prüft das.

Jede Funktion gibt eine Liste von Meldungen {"art", "kopf", "text"} zurück:
art "fehler" (rot), "hinweis" (gelb), "ok", "neutral". Maße in mm, wie Gely
sie bei der Anzeigeeinheit mm schreibt (eine Nachkommastelle, deutsch).
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def zahl_de(v: float, stellen: int) -> str:
    """toLocaleString("de-DE", {maximumFractionDigits: stellen}): Tausenderpunkt,
    Dezimalkomma, Nullen hinten weg"""
    d = Decimal(repr(float(v))).quantize(Decimal(1).scaleb(-stellen), rounding=ROUND_HALF_UP)
    zeichen = "-" if d < 0 else ""
    ganz, _, rest = f"{abs(d):f}".partition(".")
    ganz = f"{int(ganz):,}".replace(",", ".")
    rest = rest.rstrip("0")
    return zeichen + ganz + ("," + rest if rest else "")


def fmt(mm: float) -> str:
    """fmt in Gely bei der Einheit mm: genau eine Nachkommastelle"""
    d = Decimal(repr(float(mm))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    zeichen = "-" if d < 0 else ""
    ganz, _, rest = f"{abs(d):f}".partition(".")
    return zeichen + f"{int(ganz):,}".replace(",", ".") + "," + (rest or "0")


EINHEIT = "mm"


def pruef_eckradius(r: dict, teile: list) -> list[dict]:
    """Eckradius bei Gel 7 und Mindestradius. Gefragt wird der gebaute Bogen.
    Ist der gebaute Achsradius eines Endbogens oder der Schlaufe kleiner als
    Faktor × D des Handlaufrohrs, gelb – auch wenn ein kurzes Ohr ihn
    verkleinert hat; eckig (eingetragen 0) ohne Meldung; beides zusammen eine
    Meldung. Der Faktor ist eine Annahme (Vorgabe 1,5), kein Blattwert."""
    t, aus = r["t"], []

    def p(art, kopf, text):
        aus.append({"art": art, "kopf": kopf, "text": text})

    if not (r["gueltig"] and t.get("bogen")):
        return aus
    boegen = [q for q in teile or [] if q.get("art") == "bogen" and q.get("name") in ("Bogen", "Ohr")]

    def ist(s):
        b = next((q for q in boegen if q["seite"] == s), None)
        return b["R"] if b else 0

    i_l, i_r = ist(-1), ist(1)

    def innen(R):
        return R - t["rohr"] / 2 if R > 0 else 0

    o = r.get("ohrM")

    def wo(s):
        return "an der Schlaufe" if o and (o["bauL"] if s < 0 else o["bauR"]) else "über dem Endpfosten"

    def ende(R, s):
        if R > 0:
            return (f"{fmt(innen(R))} {EINHEIT} innen (Rohrachse {fmt(R)}, Außenkante {fmt(R + t['rohr'] / 2)} "
                    f"{EINHEIT}) {wo(s)}")
        return f"eckig {wo(s)}"

    p("ok", "Eckradius",
      f"Enden des Rohrs: links {ende(i_l, -1)}, rechts {ende(i_r, 1)}. "
      f"Der Radius zählt an der Innenseite des Rohrs. Die Richtzeichnung {t['kurz']} bemaßt "
      f"den Radius nicht; {fmt(t['bogen'])} {EINHEIT} ist der Vorgabewert des Werkzeugs.")
    kleiner = i_l < r["radiusAchseL"] - 1e-9 or i_r < r["radiusAchseR"] - 1e-9
    verkleinert = (f"Eingetragen links {fmt(r['radiusL'])}, rechts {fmt(r['radiusR'])} {EINHEIT} innen. "
                   f"Gebaut werden links {fmt(innen(i_l))}, rechts {fmt(innen(i_r))} {EINHEIT} innen — "
                   f"mehr lassen die Geländerhöhe und die Länge zwischen den Endpfosten bzw. die "
                   f"Höhe und Länge der Schlaufe nicht zu.")
    fak = r.get("radiusMinFaktor") or 0
    r_min = fak * t["rohr"]

    def unter(s):
        ein, R = (r["radiusL"], i_l) if s < 0 else (r["radiusR"], i_r)
        return fak > 0 and ein > 0 and R < r_min - 1e-9

    u_l, u_r = unter(-1), unter(1)
    if u_l or u_r:
        seiten = (f"links {fmt(i_l)}, rechts {fmt(i_r)} {EINHEIT}" if u_l and u_r
                  else f"links {fmt(i_l)} {EINHEIT}" if u_l else f"rechts {fmt(i_r)} {EINHEIT}")
        p("hinweis", "Eckradius verkleinert, unter dem Mindestradius" if kleiner else "Eckradius unter dem Mindestradius",
          (verkleinert + " " if kleiner else "") +
          f"Auf der Rohrachse gebaut: {seiten}. "
          f"Das ist weniger als {zahl_de(fak, 2)} × D = {fmt(r_min)} {EINHEIT} (D = {fmt(t['rohr'])} {EINHEIT}, "
          f"Handlaufrohr). "
          f"Der Faktor ist eine Annahme, kein Blattwert (RiZ {t['kurz']} bemaßt keinen Radius). "
          f"Ob sich das Rohr so eng biegen lässt, klärt die Werkstatt.")
    elif kleiner:
        p("hinweis", "Eckradius verkleinert", verkleinert)
    return aus


def pruef_ausfachung(r: dict) -> list[dict]:
    """A-GEL 1 mit Ausfachung: Anwendungsgrenzen und Ausfachungshöhe nach den
    Noten von A-LSW 12 (Ril 804.9060A05), Abstand zur Randkappe nach dessen
    Schnitt, Pfosten nach Ril 804.9060A01 Abschnitt 7. Überschritten rot, fehlt
    oder angenommen gelb. Nur Prüfungen, keine Körper."""
    aus: list[dict] = []

    def p(art, kopf, text):
        aus.append({"art": art, "kopf": kopf, "text": text})

    A, F = r["t"].get("ausfachung"), r.get("ausfach")
    if not A or not F or not F["an"]:
        return aus
    de = zahl_de

    if F["ve"] is None:
        p("hinweis", "Entwurfsgeschwindigkeit fehlt",
          f"A-LSW 12 lässt die Ausfachung bis Ve ≤ {de(A['veMax'], 1)} km/h zu (Anwendungsgrenzen). "
          f"Ve eintragen, dann wird geprüft.")
    elif F["ve"] > A["veMax"] + 1e-9:
        p("fehler", "Entwurfsgeschwindigkeit zu hoch",
          f"Ve = {de(F['ve'], 1)} km/h. A-LSW 12 lässt die Ausfachung nur bis {de(A['veMax'], 1)} km/h zu "
          f"(Anwendungsgrenzen).")
    else:
        p("ok", "Entwurfsgeschwindigkeit eingehalten",
          f"Ve = {de(F['ve'], 1)} km/h, zulässig bis {de(A['veMax'], 1)} km/h (A-LSW 12, Anwendungsgrenzen).")

    quelle = (" Übernommen aus der Absturzhöhe. Höhe über Geländeoberkante und Absturzhöhe müssen nicht dasselbe "
              "sein — weicht sie ab, die Höhe über Gelände eintragen." if F["hGelAusAbsturz"] else "")
    if F["hGelWirk"] is None:
        p("hinweis", "Höhe über Gelände fehlt",
          f"A-LSW 12 lässt die Ausfachung bis {de(A['hGelMax'], 1)} m über Geländeoberkante zu (Anwendungsgrenzen). "
          f"Höhe über Gelände oder Absturzhöhe eintragen, dann wird geprüft.")
    elif F["hGelWirk"] > A["hGelMax"] + 1e-9:
        p("fehler", "Zu hoch über Gelände",
          f"{de(F['hGelWirk'], 3)} m über Geländeoberkante. A-LSW 12 lässt die Ausfachung nur bis "
          f"{de(A['hGelMax'], 1)} m zu (Anwendungsgrenzen)." + quelle)
    else:
        p("hinweis" if F["hGelAusAbsturz"] else "ok",
          "Höhe über Gelände aus der Absturzhöhe" if F["hGelAusAbsturz"] else "Höhe über Gelände eingehalten",
          f"{de(F['hGelWirk'], 3)} m über Geländeoberkante, zulässig bis {de(A['hGelMax'], 1)} m "
          f"(A-LSW 12, Anwendungsgrenzen)." + quelle)

    if F["hAus"] is None:
        p("hinweis", "Ausfachungshöhe fehlt",
          f"A-LSW 12 begrenzt die Ausfachung auf h ≤ {de(A['hMax'], 2)} m über OK Fußplatte. "
          f"Höhe eintragen, dann wird geprüft.")
    elif F["hAus"] > A["hMax"] + 1e-9:
        p("fehler", "Ausfachung zu hoch",
          f"{de(F['hAus'], 3)} m über OK Fußplatte. A-LSW 12 lässt höchstens {de(A['hMax'], 2)} m zu.")
    else:
        p("ok", "Ausfachungshöhe eingehalten",
          f"{de(F['hAus'], 3)} m über OK Fußplatte, zulässig bis {de(A['hMax'], 2)} m (A-LSW 12).")

    if F["kante"] is None:
        p("hinweis", "Abstand zur Randkappe unbekannt",
          f"A-LSW 12 (Schnitt) verlangt von der Pfostenachse bis zur Vorderkante der Randkappe mindestens "
          f"{de(A['kanteMin'], 1)} mm. Das Werkzeug kennt die Randkappe nicht. Das Maß eintragen, dann wird geprüft.")
    elif F["kante"] < A["kanteMin"] - 1e-9:
        p("fehler", "Pfosten zu nah an der Kappenkante",
          f"Pfostenachse {fmt(F['kante'])} {EINHEIT} vor der Vorderkante der Randkappe. A-LSW 12 (Schnitt) verlangt "
          f"mindestens {de(A['kanteMin'], 1)} mm.")
    else:
        p("ok", "Abstand zur Randkappe eingehalten",
          f"Pfostenachse {fmt(F['kante'])} {EINHEIT} vor der Vorderkante der Randkappe, mindestens "
          f"{de(A['kanteMin'], 1)} mm (A-LSW 12, Schnitt).")

    t = r["t"]
    q = t["qPfosten"]
    pf = f"{de(t['pfosten'], 1)}×{de(t['pfosten'], 1)}×{de(q['wand'], 1)} mm"
    if q["wand"] < A["wandMin"] - 1e-9:
        p("fehler", "Pfostenwand zu dünn für die Ausfachung",
          f"Pfosten {pf}. Mit Ausfachung verlangt Ril 804.9060A01 Abschnitt 7 eine Wand von mindestens "
          f"{de(A['wandMin'], 1)} mm. Unter „Pfosten“ 70×70×6,3 wählen.")
    else:
        p("ok", "Pfostenwand für die Ausfachung",
          f"Pfosten {pf}, mindestens {de(A['wandMin'], 1)} mm (Ril 804.9060A01 Abschnitt 7). "
          f"Die Eckradien des Profils (innen {de(q['ri'], 1)}, außen {de(q['ra'], 1)} mm) sind Vorgabewerte "
          f"des Werkzeugs.")
    p("hinweis", "Werkstoff S235J0",
      f"Mit Ausfachung verlangt Ril 804.9060A01 Abschnitt 7 für die Pfosten {A['werkstoff']}. "
      f"Das Werkzeug führt keinen Werkstoff — in Stückliste und Ausschreibung angeben.")
    p("hinweis", "Geschlossenes Geländer: Nachweis nötig",
      "Mit Ausfachung ist das Geländer geschlossen. Für Pfosten, Verankerung und Befestigung ist ein Nachweis nötig "
      "(Ril 804.9060A01 Abschnitt 7, für die Befestigung der Ausfachung gesondert nach A-LSW 12). "
      "A-LSW 12 verweist auf die alte A-GEL-Nummerierung. Die Ausfachung selbst baut das Werkzeug nicht.")
    return aus

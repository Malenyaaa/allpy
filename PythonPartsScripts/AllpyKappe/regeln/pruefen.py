"""Die Prüfungen der Kappe – pruefen() aus Gely (kappe.js), ohne Allplan.

pruefen(r, abw, werte, eigen) liefert dieselben Meldungen wie Gely, in derselben
Reihenfolge und wortgleich, je {stufe, titel, text, quelle, feld}: rot, gelb und
hinweis. Die ok-Meldungen fehlen (wie bei der Lärmschutzwand).

Bewusst anders als in Gely, weil die Linie die Achse ist (Abstand 0):
- „Die Kappe reicht über die Achse“ und „Innenkante … von der Achse, Mindestabstand
  zur Gleisachse 2,20 m“ prüfen den Abstand zur Achse der Trasse. Im PythonPart ist
  die Linie der Bezugspunkt der Kappe selbst; beide entfallen. Für die Bahn steht
  dafür ein Hinweis da, dass der Abstand zur Gleisachse nicht geprüft ist.
- Die Lage ist immer die Linie; fehlen kann nur die Seite (bei Außenkappen) oder
  die Höhe ±0 über der Linie. Die Sätze dazu nennen die Linie statt der Trasse.
- Was es nur in Allplan gibt, kommt dazu (nur_allplan = True): die Linie taugt nicht,
  die 2D-Linie, ein Körper, den Allplan nicht bilden konnte, die gescheiterte Prüfung.
- „Steht auf“ (Geländer, Lärmschutzwand) gibt es nicht; die Werte dafür stehen in
  der Palette unter „Für Geländer und LSW“.
"""
from __future__ import annotations

from .felder import EPS, abweichungen, feld, masse_jetzt, regeln_anwenden, sichtbar
from .koerper import teil_name
from .typen import NAME, deutsch, fundstelle, versatz_name
from .zahlen import NB, endlich, fmt, mm


def pruefen(r: dict, abw: list[dict], werte: dict, eigen: set) -> list[dict]:
    P: list[dict] = []
    E, t = r["E"], r.get("typ")
    MASSE = masse_jetzt(werte)

    def p(stufe, titel, text="", quelle="", fld="", **mehr):
        P.append(dict({"stufe": stufe, "titel": titel, "text": text or "", "quelle": quelle or "", "feld": fld or ""}, **mehr))

    if not t:
        p("rot", "Typ fehlt", "", "", "typ")
        return P
    if r.get("grund"):
        p("gelb", "Kein Körper: " + t["blatt"], r["grund"], t["quelle"], "typ")
    for f in r["fehlt"]:
        x = next((q for q in MASSE if "p_" + q["name"] == f["id"]), None)
        text = ((("Das Blatt nennt keinen Wert: " + deutsch(x["def"]["offen"]) + ". ") if x["def"].get("offen") else "Das Blatt nennt keinen Wert. ")
                + "Ohne ihn entsteht kein Körper.") if x else "Ohne diesen Wert entsteht kein Körper."
        p("gelb", f["text"], text, t["quelle"], f["id"])
    if t["teile"] and not r.get("grund"):
        unsicher = [x for x in MASSE if x["def"] and x["def"].get("sicherheit") in ("unsicher", "abgeleitet", "uebertragen")
                    and "p_" + x["name"] not in eigen]
        if unsicher:
            def art(x):
                s = x["def"]["sicherheit"]
                return "(abgeleitet)" if s == "abgeleitet" else "(übertragen)" if s == "uebertragen" else "(unsicher)"
            texte = [f"{NAME.get(x['name']) or x['name']}: {deutsch(x['def']['offen'])}" if x["def"].get("offen") else "" for x in unsicher]
            p("hinweis", "Werte des Blatts nicht sicher abgelesen: " + ", ".join((NAME.get(x["name"]) or x["name"]) + " " + art(x) for x in unsicher),
              " · ".join(s for s in texte if s) or "Der Wert steht am Blatt, Bezug oder Lesung sind aber nicht eindeutig.", t["quelle"],
              "p_" + unsicher[0]["name"])
        if t.get("uebertragen"):
            p("hinweis", "Höhen des Querschnitts übertragen",
              "Die Koten stehen in diesem Schnitt nicht; sie sind aus dem Dienstgehweg-Schnitt desselben Blatts übernommen.", t["quelle"], "typ")
        if t.get("annahmen"):
            p("hinweis", "Angesetzt, wo das Blatt nichts sagt", t["annahmen"], t["quelle"], "typ")
        if t["welt"] == "strasse":
            p("hinweis", "Gesimsunterseite waagerecht gebaut",
              "Das Blatt zeichnet die Unterseite des Gesimses nach außen fallend, nennt aber kein Gefälle. Der Körper hat sie deshalb waagerecht.",
              t["quelle"], "")
            p("hinweis", "Fasen nicht im Körper",
              f"Gesims- und Tropfkanten sind mit 1,5/1,5{NB}cm auszubilden (Schriftfeld des Blatts); der Körper hat scharfe Kanten.", t["quelle"], "")
        vn = versatz_name(t)
        v = E["p"].get(vn) if vn else None
        if vn and endlich(v) and v > 0 and not E["hoch"]:
            p("gelb", "Höhere Kappe nicht gewählt",
              f"Der Höhenversatz von {mm(v)} wird erst angewendet, wenn feststeht, welche Kappe höher liegt.", t["quelle"], "hoch")
        if t["id"] == "kap4":
            p("hinweis", "Gesims der tiefen Kappe wie ein Regelgesims", "Das Blatt zeichnet es höher geführt, bemaßt es aber nicht.", t["quelle"], "")
        for x in MASSE:
            b = x["def"].get("bereich")
            w = E["p"].get(x["name"])
            if b and endlich(w) and (w < b[0] - EPS or w > b[1] + EPS):
                p("gelb", f"{NAME.get(x['name']) or x['name']} außerhalb {fmt(b[0] * 100, 1)} bis {fmt(b[1] * 100, 1)}{NB}%", "",
                  fundstelle(x["def"].get("fundstelle"), t), "p_" + x["name"])
        if sichtbar("belag", werte):
            if not (endlich(E["belag"]) and E["belag"] > 0):
                p("gelb", "Belagdicke fehlt", "Das Blatt nennt sie nicht. Sie wird nur für die Zeichnung und die Prüfung am Kappenrand gebraucht; "
                  "der Körper entsteht auch ohne sie.", t["quelle"], "belag")
            elif endlich(E["p"].get("dR")) and endlich(E["p"].get("hsb")):
                unter = E["p"]["dR"] - E["p"]["hsb"]
                if E["belag"] > unter + 0.5:
                    p("hinweis", f"Belag {mm(E['belag'])} dicker als die Kappe unter OK Belag ({mm(unter)})",
                      "Am Kappenrand reicht die Kappe dR − hsb unter OK Belag; ein dickerer Belag liegt dort tiefer als die Kappenunterseite.", "", "belag")
    # Lage (die Linie)
    lg = r.get("lage")
    if lg and not lg["ok"]:
        p("gelb", "Lage: " + lg["grund"], lg["text"], "", lg["feld"])
    elif lg and lg["ok"] and r["gueltig"]:
        if r.get("zuViele"):
            p("gelb", "Stichmaß nicht überall erreicht", "Mehr als 4000 Abschnitte wären nötig. Stichmaß größer oder Abschnitt kürzer wählen.", "", "stich")
        for i, tl in enumerate(r["teile"]):
            if tl.get("ueber") is not None:
                P.append(ueberschlag_meldung(teil_name(r, i), tl["ueber"]))
        if t["welt"] == "bahn":
            p("hinweis", "Überhöhung nicht eingerechnet", "Die Koten der Richtzeichnung gelten für das nicht überhöhte Gleis; bei überhöhten Gleisen "
              "richtet sich die Höhe des Schotterbegrenzungsbalkens nach eigenen Regeln.", t["quelle"], "")
    if r["gueltig"] and t["lage"] == "aussen" and t["welt"] == "bahn":
        p("hinweis", "Abstand zur Gleisachse nicht geprüft",
          f"Die Innenkante liegt mindestens 2,20{NB}m neben der Gleisachse. Die Linie ist hier die Kappe selbst, die Gleisachse kennt das "
          "PythonPart nicht.", "Ril 804.9030 Kapitel 3, Seite 1 und 3", "", nur_allplan=True)
    if r["gueltig"] and sichtbar("pfGel", werte) and not (endlich(E["pfGel"]) and E["pfGel"] >= 0):
        p("gelb", "Pfostenachse des Geländers fehlt", "Ohne sie kann kein Geländer auf dieser Kappe stehen.", "", "pfGel")
    if r["gueltig"] and sichtbar("pfLsw", werte) and not (endlich(E["pfLsw"]) and E["pfLsw"] >= 0):
        p("gelb", "Pfostenachse der Lärmschutzwand fehlt", "", "RiZ-ING LS 1 Blatt 1", "pfLsw")
    Q = r.get("Q") or {}
    if (r["gueltig"] and endlich(E["pfGel"]) and sichtbar("pfGel", werte) and Q.get("teile")
            and (E["pfGel"] < Q["teile"][0]["y0"] or E["pfGel"] > Q["teile"][0]["y1"])):
        p("gelb", "Pfostenachse des Geländers liegt nicht auf der Kappe", "", "", "pfGel")
    if t["welt"] == "bahn" and endlich(E["pfGel"]) and E["pfGel"] < 175 - EPS:
        p("gelb", f"Pfostenachse {mm(E['pfGel'])} von der Außenkante, mindestens 175{NB}mm", "", "Ril 804.9060 A-GEL 30, 31 und 35", "pfGel")
    for f in Q.get("offen") or []:
        p("hinweis", f"{feld(f['id'])['label']} fehlt", ((deutsch(f["def"]["offen"]) + ". ") if f["def"].get("offen") else "")
          + "Die abgeleiteten Maße bleiben beim Wert des Blatts.", t["quelle"], f["id"])
    for a in abw:
        if any(x["feld"] == a["id"] and x["stufe"] not in ("ok", "hinweis") for x in P):
            continue
        lab = feld(a["id"])["label"]
        if a.get("leer"):
            p("gelb", f"{lab} fehlt", f"Regelwert {a['anzeige']}.", a["text"], a["id"])
            continue
        g = a.get("grenze")
        p("gelb", f"{lab}: {'über dem Höchstwert' if g == 'max' else 'unter dem Mindestwert' if g == 'min' else 'abweichend vom Regelwert'} "
          f"{a['anzeige']}", "", a["text"], a["id"])
    return P


def meldungen(r: dict | None, werte: dict, eigen: set, ctx: dict | None = None, ist_2d: bool = False) -> list[dict] | None:
    """Die Meldungen der Kappe für die Palette; None, wenn es keine Rechnung gibt (die Linie fehlt)"""
    if r is None:
        return None
    reg = regeln_anwenden(dict(werte), set(eigen), ctx)
    P = pruefen(r, abweichungen(werte, eigen, reg), werte, eigen)
    if ist_2d and r.get("gueltig"):
        P.append({"stufe": "hinweis", "titel": "Die Linie ist 2D", "text": "Sie liegt auf Höhe 0; ±0 des Blatts liegt also auf „Höhe ±0 über "
                  "der Linie“. Für die Höhe der Gradiente eine 3D-Linie zeichnen oder anklicken.", "quelle": "", "feld": "hv", "nur_allplan": True})
    return P


def linie_meldung(grund: str) -> dict:
    """Die Linie taugt nicht als Achse der Kappe: rot, nichts wird gerechnet"""
    return {"stufe": "rot", "titel": "Die Linie taugt nicht", "text": grund, "quelle": "", "feld": "", "nur_allplan": True}


def pruef_fehler() -> dict:
    """Die Prüfung selbst ist mit einem Fehler abgebrochen (die Fehlermeldung nennt die Stelle)"""
    return {"stufe": "rot", "titel": "Prüfung gescheitert",
            "text": "Ein Fehler im Skript hat die Prüfung abgebrochen; die Meldung dazu nennt die Stelle. Gebaut wird trotzdem.",
            "quelle": "", "feld": "", "nur_allplan": True}


def koerper_meldungen(fehl: list[tuple[str, str]], alle: int) -> list[dict]:
    """Körper, die Allplan nicht bilden konnte (Name, Grund), als rote Meldungen. Scheitern alle, eine einzige:
    „Nichts gebaut, weil …“ – dann steht nur die Linie da."""
    if not fehl:
        return []
    if len(fehl) >= alle:
        gruende = "; ".join(dict.fromkeys(g for _, g in fehl))
        return [{"stufe": "rot", "titel": "Nichts gebaut, weil kein Körper entstand",
                 "text": f"{gruende}. Statt der Kappe steht die Linie da; Doppelklick ändert sie.", "quelle": "", "feld": "", "nur_allplan": True}]
    return [{"stufe": "rot", "titel": f"{nm} nicht gebaut", "text": f"{g}. Die übrigen Teile der Kappe stehen.", "quelle": "", "feld": "",
             "nur_allplan": True} for nm, g in fehl]


def ueberschlag_meldung(name: str, station: float) -> dict:
    """Eine Gehrung reicht über den Nachbarschnitt: der Körper dieses Teils durchdränge sich, er wird nicht gebaut
    (wortgleich mit Gely, das dann keine IFC schreibt)"""
    return {"stufe": "rot", "titel": f"{name}: Gehrung bei Station {fmt(station, 3)} zu weit",
            "text": f"Am Knick bei Station {fmt(station, 3)}{NB}m reicht der Querschnitt in der Gehrung über den "
                    "nächsten Schnitt hinaus: der Knick ist zu spitz, ein Schenkel zu kurz oder der Bogen zu eng für die "
                    "Breite der Kappe. Der Körper würde sich selbst durchdringen und wird nicht gebaut. Den Knick "
                    "flacher führen oder die Kappe am Knick in zwei teilen.",
            "quelle": "", "feld": ""}


def volumen_meldung(v_koerper: float, v_gely: float) -> dict | None:
    """Der Körper aus einem Stück hat dieselben Flächen wie Gelys Abschnitte und damit Gelys Betonvolumen. Abweichen
    kann er nur, wo die Linie ohne Gehrung abknickt (kleine Winkel, etwa an einer abgetasteten Kurve): dort führt Gely
    den Querschnitt längs der Sehne, der Körper verbindet die Ringe geradlinig. Mehr als 0,05 % kommt als Hinweis; ein
    Volumen der Mengen von 0 oder darunter steht nie kommentarlos da."""
    if not (endlich(v_koerper) and endlich(v_gely)):
        return None
    if v_gely > 0 and abs(v_koerper - v_gely) <= 5e-4 * v_gely:
        return None
    return {"stufe": "hinweis", "titel": "Körper weicht von den Mengen ab" if v_gely > 0 else "Betonvolumen der Mengen nicht über 0",
            "text": f"Körper {fmt(v_koerper, 3)}{NB}m³, Mengen {fmt(v_gely, 3)}{NB}m³. Wo die Linie ohne Gehrung abknickt "
                    "(kleine Winkel, etwa an einer abgetasteten Kurve), führt Gely den Querschnitt längs der Sehne; der "
                    "Körper hier verbindet die Querschnitte geradlinig. Die Mengen in der Palette sind Gelys.",
            "quelle": "", "feld": "", "nur_allplan": True}

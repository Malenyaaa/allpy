"""Sonderfelder – 1:1 aus Gely (felderLesen, feldListe, sonderFuer,
sonderWertText, sonderKonfliktGruppen, sonderBefunde).

Ein Eintrag ist ein Wörterbuch wie in Gely:
  felder  Feldnummern als Text "1-3, 5, 7-9" (Feld 1 ist das erste hinter dem
          Anfangspfosten) oder als Liste von Nummern
  art     "laenge" eigene Feldlänge · "leer" ohne Füllung · "fuge" Dehnfugenfeld
          · "typ" Füllung eines anderen Typs desselben Regelwerks
  wert    bei "laenge" die Länge in mm, bei "fuge" das Einstellmaß Δc in mm,
          bei "typ" der Index des Typs im Regelwerk, bei "leer" 0
Je Feld und Art gilt der ERSTE Eintrag, der das Feld nennt; jeder weitere
derselben Art ist ein Widerspruch und wirkt dort nicht.
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

SONDER_ARTEN = [["laenge", "eigene Länge"], ["leer", "ohne Füllung"], ["fuge", "Dehnfuge"], ["typ", "anderer Typ"]]
FELD_HOECHST = 9999          # mehr Felder hat kein Geländer


def felder_lesen(text) -> dict:
    """Liest "1-3, 5, 7-9" zu {nummern, fehler, gedreht}. Trenner Komma oder
    Semikolon, Bereich mit - oder –. Ein Bereich "9-4" wirkt als 4-9, steht aber
    in gedreht. Eine Liste von Zahlen wird wie die einzelnen Nummern gelesen."""
    if isinstance(text, (list, tuple)):
        text = ",".join(str(int(n)) if float(n).is_integer() else str(n) for n in text)
    nummern, fehler, gedreht = set(), [], []
    for roh in re.split(r"[,;]", "" if text is None else str(text)):
        st = roh.strip()
        if not st:
            continue
        m = re.fullmatch(r"([0-9]+)", st)
        if m:
            von = bis = int(m.group(1))
        else:
            m = re.fullmatch(r"([0-9]+)\s*[-–]\s*([0-9]+)", st)
            if m:
                von, bis = int(m.group(1)), int(m.group(2))
                if von > bis:
                    von, bis = bis, von
                    gedreht.append({"stueck": st, "von": von, "bis": bis})
            elif re.fullmatch(r"[-–]\s*[0-9]+", st):
                fehler.append({"stueck": st, "grund": "null"})
                continue
            else:
                fehler.append({"stueck": st, "grund": "lesbar"})
                continue
        if von < 1:
            fehler.append({"stueck": st, "grund": "null"})
            continue
        if bis > FELD_HOECHST:
            fehler.append({"stueck": st, "grund": "gross"})
            continue
        nummern.update(range(von, bis + 1))
    return {"nummern": sorted(nummern), "fehler": fehler, "gedreht": gedreht}


def feld_liste(nums: list[int]) -> str:
    """[1,2,3,5,7,8,9] → "1–3, 5 und 7–9" """
    t, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        if j - i >= 2:
            t.append(f"{nums[i]}–{nums[j]}")
        else:
            t.extend(str(nums[k]) for k in range(i, j + 1))
        i = j + 1
    return ", ".join(t[:-1]) + " und " + t[-1] if len(t) > 1 else (t[0] if t else "")


def feld_wort(nums: list[int]) -> str:
    return ("Feld " if len(nums) == 1 else "Felder ") + feld_liste(nums)


def sonder_fuer(sonder: list[dict], i: int, konflikte: list | None) -> dict | None:
    """Sonderregelungen zu Feld i, zusammengefasst {laenge, leer, fuge, typ} oder None"""
    aus, von = {}, {}
    for k, s in enumerate(sonder):
        if not s.get("wirksam") or i not in s["wirksam"]:
            continue
        if s["art"] in von:
            if konflikte is not None:
                konflikte.append({"feld": i, "art": s["art"], "erster": von[s["art"]], "zweiter": k})
            continue
        von[s["art"]] = k
        aus[s["art"]] = s["wert"]
    return aus if aus else None


def _zahl_de(v, stellen: int = 1) -> str:
    """toLocaleString("de-DE", {maximumFractionDigits: stellen})"""
    x = Decimal(repr(abs(float(v)))).quantize(Decimal(1).scaleb(-stellen), rounding=ROUND_HALF_UP)
    ganz, _, rest = f"{x:.{stellen}f}".partition(".")
    ganz = f"{int(ganz):,}".replace(",", ".")
    rest = rest.rstrip("0")
    return ("-" if v < 0 and x != 0 else "") + ganz + ("," + rest if rest else "")


def _plus(v) -> float:
    """+v || 0 aus JavaScript"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return f if f == f and f != 0 else 0.0


def sonder_wert_text(s: dict, typen: list[dict]) -> str:
    """Der Wert eines Eintrags als Text: „2.000 mm", „Δc 20 mm", „Gel 6"."""
    if s["art"] == "laenge":
        return f"{_zahl_de(_plus(s['wert']))}\u202fmm"
    if s["art"] == "fuge":
        return f"Δc {_zahl_de(_plus(s['wert']))}\u202fmm"
    if s["art"] == "typ":
        t = typ_aus_wert(s["wert"], typen)
        return t["kurz"] if t else ""
    return ""


def typ_aus_wert(wert, typen: list[dict]) -> dict | None:
    """TYPEN[wert] aus JavaScript: nur eine ganze Zahl im Bereich trifft einen Typ"""
    try:
        f = float(wert)
    except (TypeError, ValueError):
        return None
    if f.is_integer() and 0 <= f < len(typen):
        return typen[int(f)]
    return None


def sonder_konflikt_gruppen(r: dict | None) -> list[dict]:
    """Je Paar von Einträgen und Art eine Gruppe mit allen betroffenen Feldern"""
    g: dict[str, dict] = {}
    for c in (r and r.get("sonderKonflikte")) or []:
        key = f"{c['erster']}|{c['zweiter']}|{c['art']}"
        if key not in g:
            g[key] = {"art": c["art"], "erster": c["erster"], "zweiter": c["zweiter"], "felder": []}
        g[key]["felder"].append(c["feld"])
    return list(g.values())


def _esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


ARTNAME = {"laenge": "eine eigene Länge", "leer": "den Eintrag „ohne Füllung“", "fuge": "eine Dehnfuge",
           "typ": "einen anderen Typ"}


def sonder_befunde(r: dict) -> list[list[str]]:
    """Was an jedem Eintrag nicht stimmt, als Sätze (HTML) – je Eintrag eine Liste.
    Nichts davon wird still korrigiert."""
    from .grundlagen import sonder_typ_grund     # hier, weil grundlagen dieses Modul einbindet
    sonder = r.get("sonder") or []
    typen = r.get("typen") or []
    aus: list[list[str]] = [[] for _ in sonder]
    for k, s in enumerate(sonder):
        g = s.get("gelesen") or {"fehler": [], "gedreht": []}
        for f in g["fehler"]:
            if f["grund"] == "null":
                aus[k].append(f"„{_esc(f['stueck'])}“: Feldnummern beginnen bei 1 — Feld 1 ist das erste hinter dem "
                              f"Anfangspfosten. Dieses Stück wirkt nicht.")
            elif f["grund"] == "gross":
                aus[k].append(f"„{_esc(f['stueck'])}“: so viele Felder hat kein Geländer. Dieses Stück wirkt nicht.")
            else:
                aus[k].append(f"Nicht lesbar: „{_esc(f['stueck'])}“. Erlaubt sind Zahlen und Bereiche, durch Komma "
                              f"getrennt, zum Beispiel 1-3, 5, 7-9. Dieses Stück wirkt nicht.")
        for d in g["gedreht"]:
            aus[k].append(f"Bereich „{_esc(d['stueck'])}“ als {d['von']}-{d['bis']} gelesen: von war größer als bis. "
                          f"So wirkt er jetzt — war etwas anderes gemeint, den Bereich ändern.")
        if r and r.get("t") and s["art"] == "typ":
            tf = typ_aus_wert(s["wert"], typen)
            grund = sonder_typ_grund(r["t"], tf) if tf else ""
            if grund:
                aus[k].append(f"{tf['kurz']} passt nicht zu {r['t']['kurz']}: {grund} Der Eintrag wirkt nicht. "
                              f"Möglich sind ein passender Typ oder ein Feld ohne Füllung.")
        if r and r.get("gueltig") and s.get("ausserhalb"):
            a = s["ausserhalb"]
            satz = f"{feld_wort(a)} gibt es nicht — das Geländer hat {r['n']} Feld{'er' if r['n'] > 1 else ''}. "
            if s["wirksam"]:
                satz += (f"Der Eintrag wirkt auf {feld_wort(s['wirksam'])}; {feld_wort(a)} "
                         f"{'bleiben' if len(a) > 1 else 'bleibt'} ohne Wirkung, bis die Nummer stimmt oder das "
                         f"Geländer länger wird.")
            else:
                satz += "Der Eintrag wirkt auf kein Feld, bis die Nummer stimmt oder das Geländer länger wird."
            aus[k].append(satz)
    for c in sonder_konflikt_gruppen(r):
        if not (0 <= c["erster"] < len(sonder)) or not (0 <= c["zweiter"] < len(sonder)):
            continue
        s1, s2 = sonder[c["erster"]], sonder[c["zweiter"]]
        w1 = sonder_wert_text(s1, typen)
        doppelt = set(c["felder"])
        rest = [n for n in s2["wirksam"] if n not in doppelt and
                not any(x["zweiter"] == c["zweiter"] and x["feld"] == n for x in (r.get("sonderKonflikte") or []))]
        viele = len(c["felder"]) > 1
        aus[c["zweiter"]].append(
            f"{feld_wort(c['felder'])} {'haben' if viele else 'hat'} schon {ARTNAME[c['art']]} aus Eintrag "
            f"{c['erster'] + 1}{f' ({w1})' if w1 else ''}. "
            f"Es gilt der frühere Eintrag; dieser hier wirkt "
            f"{'nur auf ' + feld_wort(rest) if rest else 'dort nicht und auf kein anderes Feld'}. "
            f"Soll dieser Eintrag dort gelten, in Eintrag {c['erster'] + 1} die {feld_liste(c['felder'])} herausnehmen.")
    return aus

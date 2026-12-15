"""Geländer und Lärmschutzwand auf einer Kappe aus dem PythonPart AllpyKappe, ohne Allplan.

In Gely steht ein Geländer oder eine Wand „auf“ einer Kappe (Feld „Steht auf“): Querversatz,
Höhenversatz und Rand kommen aus ihr. In Allplan sind es getrennte PythonParts. Angeklickt wird
die Kappe; ihre gespeicherten Werte (Allplans Parameterliste „Name=Wert“) gehen hier durch
dieselbe Rechnung wie in der Kappe selbst (Ordner AllpyKappe, als eigenes Paket geladen). Dann
ist für jeden Punkt im Grundriss bekannt, wo er quer auf der Kappe liegt (Abstand von der
Außenkante, wie Gelys yVonW) und wie hoch dort die Oberseite ihres Körpers ist – gerechnet wie
die Kappe den Körper baut (Ringe an den Schnitten, am Knick in der Gehrung, dazwischen gerade).
Auf der Linie der Kappe ist das Gelys okKappe; neben einem Knick streckt bzw. staucht die Gehrung
die Kappe, dort folgt die Höhe dem Körper.

Die Linie des Geländers bzw. der Wand bleibt, wo sie gezeichnet ist; nur ihre Höhen kommen aus
der Kappe: an jedem Punkt OK Kappe (bei einer Kurve an jedem Stützpunkt alle 0,25 m). Zwischen
zwei Punkten einer Polylinie läuft sie gerade – knickt die Oberseite dazwischen, sagt eine
Meldung, wie weit der Pfostenfuß neben OK Kappe liegt (wie Gely: „bis … mm neben OK Kappe“).

Die Prüfungen sind Gelys (gelRechnen, lswPruefen), an die Linie angepasst: Gely setzt die
Pfostenachse aus der Kappe, hier wird geprüft, wo die gezeichnete Linie liegt.
"""
from __future__ import annotations

import importlib
import math
import os
import re
import sys
import types

from .pfad import verdichtet

Vek = tuple[float, float, float]

PAKET = "allpy_auf_kappe"
TOL_HOEHE = 0.5          # mm: so weit darf der Pfostenfuß neben OK Kappe liegen (Gely: o.abw > 0,5)
TOL_LAGE = 0.5           # mm: Abweichung der Linie von der Pfostenachse der Kappe
TOL_ENDE = 1.0           # mm: so weit über das Ende der Kappe zählt noch als auf ihr
ABTAST = 250.0           # mm: Abstand der Stichproben für die Abweichung längs

# Parameter, an denen eine Kappe aus AllpyKappe zu erkennen ist
KENNUNG = ("F_typ", "F_hv", "F_pfGel", "F_pfLsw", "Punkte")


# ---------------------------------------------------------------------------
# Die Rechnung der Kappe (Ordner AllpyKappe neben diesem)
# ---------------------------------------------------------------------------

def kappe_modul(name: str):
    """Ein Modul der Kappe, z. B. kappe_modul("regeln.rechnung"); wirft ImportError, wenn der Ordner fehlt"""
    if PAKET not in sys.modules:
        ordner = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "AllpyKappe")
        if not os.path.isdir(ordner):
            raise ImportError("Der Ordner AllpyKappe fehlt neben AllpyGelaender.")
        paket = types.ModuleType(PAKET)
        paket.__path__ = [ordner]
        sys.modules[PAKET] = paket
    return importlib.import_module(f"{PAKET}.{name}")


def _z():
    return kappe_modul("regeln.zahlen")


def fmt(v, nk: int = 2) -> str:
    return _z().fmt(v, nk)


def mm(v) -> str:
    return _z().mm(v)


def m(v, nk: int = 2) -> str:
    return _z().m(v, nk)


# ---------------------------------------------------------------------------
# Allplans Parameterliste einer Kappe lesen
# ---------------------------------------------------------------------------

def parameter(liste) -> dict[str, str]:
    """Die Parameterliste eines PythonParts („Name=Wert“, wie PythonPartService.GetParameter sie gibt und
    BuildingElementParameterListUtil.get_value sie liest) als Name → Text. Ein Name in <…> zählt auch."""
    aus: dict[str, str] = {}
    for e in liste or []:
        n, gl, v = str(e).partition("=")
        if not gl:
            continue
        n = n.strip().lstrip("<").rstrip(">")
        aus.setdefault(n, v.rstrip("\r\n"))
    return aus


def ist_kappe(par: dict) -> bool:
    """Eine Kappe aus AllpyKappe: versteckter Parameter AllpyArt = Kappe (Kappen aus der Zeit vor dem Namen
    Allpy tragen GelyArt); ältere Kappen ohne beide an ihren Feldern"""
    art = str(par.get("AllpyArt", "") or par.get("GelyArt", "")).strip().strip('"')
    if art:
        return art == "Kappe"
    return all(k in par for k in KENNUNG)


_ZAHL = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def punkte_text(text: str) -> list[Vek]:
    """Die Punktliste aus dem Text eines Point3D-Parameters („[Point3D(x,y,z);…]“); was kein Punkt ist, fällt weg"""
    aus = []
    for inhalt in re.findall(r"Point3D\s*\(([^)]*)\)", str(text or "")):
        z = re.findall(_ZAHL, inhalt)
        if len(z) >= 3:
            aus.append((float(z[0]), float(z[1]), float(z[2])))
    if aus:
        return aus
    z = [float(x) for x in re.findall(_ZAHL, str(text or ""))]
    return [tuple(z[i:i + 3]) for i in range(0, len(z) - 2, 3)] if len(z) % 3 == 0 else []


def schalter(text) -> bool:
    return str(text).strip().lower() in ("1", "true", "wahr", "yes")


class _Wert:
    def __init__(self, v):
        self.value = v


class _Pkt:
    """Ein Punkt mit X, Y, Z, wie die Linie der Kappe ihn liest"""

    def __init__(self, p):
        self.X, self.Y, self.Z = float(p[0]), float(p[1]), float(p[2])


class KappeOhne:
    """Eine gewählte Kappe, auf der nichts stehen kann (grund sagt warum)"""

    nur_hoehe = False

    def __init__(self, grund: str):
        self.grund = grund


class NurHoehe:
    """Ersatzweg, wenn sich die Werte der Kappe nicht lesen lassen: die Höhe aus ihrem Körper (ein Objekt mit
    hoehe(x, y) → z oder None, in Allplan flaeche.Flaeche). Die Lage quer bleibt dann ungeprüft."""

    nur_hoehe = True
    grund = ""

    def __init__(self, koerper):
        self.koerper = koerper

    def stelle(self, x: float, y: float) -> dict:
        z = self.koerper.hoehe(x, y)
        return {"s": 0.0, "y": None, "z": z if z is not None else math.nan, "auf": z is not None, "laengs": True}


# ---------------------------------------------------------------------------
# Die Kappe: Lage quer und OK Kappe an jedem Punkt
# ---------------------------------------------------------------------------

class Kappe:
    """Eine Kappe aus AllpyKappe, in Allplans Koordinaten (mm). grund ist leer, wenn auf ihr etwas stehen kann,
    sonst der Satz, warum nicht. Die Werte sind die gespeicherten der Palette (F_…, M_…)."""

    nur_hoehe = False

    def __init__(self, par: dict, linie: dict | None = None):
        """par: die Parameter der Kappe (Name → Text). linie: {"Punkte", "StartPunkt", "EndPunkt"} als Punktlisten in
        Allplans Koordinaten (mit der Matrix der Platzierung); fehlt sie, gelten die Punkte aus par."""
        P = kappe_modul("palette")
        rech = kappe_modul("regeln.rechnung")
        km = kappe_modul("kappe")                  # achse() und kappe() der Kappe selbst
        ln = kappe_modul("linie")                  # gespeichert() und wirksam() der Kappe selbst
        self._oben = rech.oben
        self.grund = ""
        self.r = None
        werte = P.nach_werten({P.name(fid): par.get(P.name(fid), "") for fid in P.FELDER})
        if linie is None:
            linie = {n: punkte_text(par.get(n, "")) for n in ("Punkte", "StartPunkt", "EndPunkt")}
        self.glatt = schalter(par.get("Glatt", "0"))
        # Die Linie wie in der Kappe: gespeichert (bereinigt, sonst Start- und Endpunkt), wirksam (umgekehrt)
        be = types.SimpleNamespace(
            Punkte=_Wert([_Pkt(p) for p in linie.get("Punkte") or []]),
            StartPunkt=_Wert(_Pkt((linie.get("StartPunkt") or [(0.0, 0.0, 0.0)])[0])),
            EndPunkt=_Wert(_Pkt((linie.get("EndPunkt") or [(0.0, 0.0, 0.0)])[0])),
            Umkehren=_Wert(schalter(par.get("Umkehren", "False"))))
        punkte = ln.wirksam(be, ln.gespeichert(be))
        self.linie = punkte
        T, grund = km.achse(punkte, self.glatt)
        if T is None:
            self.grund = f"Die Linie der Kappe taugt nicht: {grund}"
            return
        pts = verdichtet(punkte) if self.glatt else list(punkte)
        r = self.r = km.kappe(punkte, self.glatt, werte)
        t = r.get("typ")
        lg = r.get("lage") or {}
        if not t or not (r.get("Q") or {}).get("teile"):
            self.grund = f"Die Kappe hat keinen Körper ({r.get('grund') or 'kein Typ gewählt'})."
        elif r.get("fehlt"):
            self.grund = "Bei der Kappe fehlt: " + ", ".join(f["text"] for f in r["fehlt"]) + "."
        elif not lg.get("ok"):
            self.grund = f"Bei der Kappe: {lg.get('grund') or 'Lage fehlt'}."
        elif t["lage"] != "aussen":
            self.grund = "Auf einer Mittelkappe steht in Gely weder Geländer noch Wand, nur auf einer Außenkappe."
        elif not r.get("teile") or not r["teile"][0].get("segs") or r["teile"][0].get("ueber") is not None:
            # Reicht eine Gehrung über den Nachbarschnitt, baut die Kappe keinen Körper (regeln/koerper.ueberschlag)
            self.grund = "Die Kappe hat keinen Körper (Gehrung an einem Knick zu weit)."
        if self.grund:
            return
        self.typ, self.E, self.q = t, r["E"], r["quer"][0]
        self.teil = self.q["teil"]
        self.welt = t["welt"]
        self.y1 = float(self.teil["y1"])
        self.laenge = float(T["sEnde"]) * 1000
        self._merk: dict = {}
        self._schnitte(rech, pts[0][0], pts[0][1])

    def _schnitte(self, rech, x0: float, y0: float):
        """Die Schnitte des Körpers wie in der Kappe (regeln/koerper.py: die Stationen der Abschnitte des ersten Teils,
        je Schnitt ein Ring): je Schnitt der Punkt der Linie, die Richtung quer (an einem Knick die Gehrung, mal f)
        und die Höhe der Bezugslinie. Der Bogen am Knick (gut 1e-9 m) fällt weg, es bleibt der Schnitt in der
        Gehrung."""
        segs = self.r["teile"][0]["segs"]
        st = [(segs[0]["sa"], segs[0]["pa"])] + [(s["sb"], s["pb"]) for s in segs]
        self.sek = []
        for s, p in st:
            f = p["f"] or 1
            sek = {"s": s * 1000, "x": x0 + p["x"] * 1000, "y": y0 + p["y"] * 1000,
                   "u": (-math.sin(p["t"]) * f * 1000, math.cos(p["t"]) * f * 1000),
                   "z": rech.z_ref(self.E, p, self.q) * 1000}
            if self.sek and math.hypot(sek["x"] - self.sek[-1]["x"], sek["y"] - self.sek[-1]["y"]) < 1e-3:
                continue
            self.sek.append(sek)
        # Wie weit der Querschnitt quer reicht (ω in m): für den Grobfilter je Abschnitt
        sg, yr = self.q["sg"], self.q["yRef"]
        om = [sg * (yr - y) / 1000 for y, _ in self.teil["pts"]]
        self._om = (min(om), max(om))
        self.abschnitte = []
        for a, b in zip(self.sek, self.sek[1:]):
            if math.hypot(b["x"] - a["x"], b["y"] - a["y"]) < 1e-6:
                continue
            ecken = [(a["x"] + o * a["u"][0], a["y"] + o * a["u"][1]) for o in self._om] + \
                    [(b["x"] + o * b["u"][0], b["y"] + o * b["u"][1]) for o in self._om]
            self.abschnitte.append((a, b, None, min(e[0] for e in ecken) - 1, max(e[0] for e in ecken) + 1,
                                    min(e[1] for e in ecken) - 1, max(e[1] for e in ecken) + 1))
        # Das Flächennetz des Körpers: die Ringe der Kappe (regeln/koerper.ringe), je Feld zwei Dreiecke mit derselben
        # Diagonale wie netz.ringe_netz (a_j, a_k, b_k) und (a_j, b_k, b_j). Die Höhe kommt aus diesen Dreiecken.
        rs = [[(p[0] + x0, p[1] + y0, p[2]) for p in ring] for ring in kappe_modul("regeln.koerper").ringe(self.r, 0)]
        self.netz = []
        n = len(rs[0]) if rs else 0
        for ra, rb in zip(rs, rs[1:]):
            dreiecke = []
            for j in range(n):
                k = (j + 1) % n
                for a, b, c in ((ra[j], ra[k], rb[k]), (ra[j], rb[k], rb[j])):
                    det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
                    if abs(det) > 1e-9:          # lotrecht stehende Flächen tragen nichts
                        dreiecke.append((a, b, c, det))
            if dreiecke:
                xs = [p[0] for t in dreiecke for p in t[:3]]
                ys = [p[1] for t in dreiecke for p in t[:3]]
                self.netz.append((min(xs) - 1e-6, max(xs) + 1e-6, min(ys) - 1e-6, max(ys) + 1e-6, dreiecke))

    def _netz_z(self, x: float, y: float) -> float | None:
        """Die oberste Fläche des Körpers lotrecht bei (x, y): z im Dreieck (baryzentrisch), sonst None"""
        best = None
        for x0, x1, y0, y1, dreiecke in self.netz:
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            for a, b, c, det in dreiecke:
                l1 = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / det
                l2 = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / det
                if l1 < -1e-9 or l2 < -1e-9 or l1 + l2 > 1 + 1e-9:
                    continue
                z = a[2] + l1 * (b[2] - a[2]) + l2 * (c[2] - a[2])
                best = z if best is None else max(best, z)
        return best

    # ------------------------------------------------------------ Lage
    @property
    def titel(self) -> str:
        """Kurz, für die Palette: Blatt und Seite"""
        blatt = str(self.typ.get("blatt", "")).replace(" und Blatt 4", "")
        return f"{blatt}, außen {self.E['seite']}"

    @staticmethod
    def _im_abschnitt(ab, x: float, y: float, frei: bool = False):
        """(ω in m, λ 0…1 vom Schnitt a zum Schnitt b) des Punkts (x, y) im Abschnitt ab, oder None, wenn er nicht
        zwischen den beiden Schnitten liegt (frei: auch davor oder dahinter). Der Punkt ω des Querschnitts liegt im
        Schnitt a bei A = Pa + ω·ua, im Schnitt b bei B = Pb + ω·ub (am Knick die Gehrung); dazwischen gerade.
        Gesucht sind ω und λ mit (x, y) = A + λ·(B − A) – quadratisch in λ."""
        a, b = ab[0], ab[1]
        ua, ub = a["u"], b["u"]
        Dx, Dy = b["x"] - a["x"], b["y"] - a["y"]
        Ex, Ey = ub[0] - ua[0], ub[1] - ua[1]
        Qx, Qy = x - a["x"], y - a["y"]

        def kreuz(px, py, qx, qy):
            return px * qy - py * qx

        k2 = -kreuz(Dx, Dy, Ex, Ey)
        k1 = kreuz(Qx, Qy, Ex, Ey) - kreuz(Dx, Dy, ua[0], ua[1])
        k0 = kreuz(Qx, Qy, ua[0], ua[1])
        if abs(k2) < 1e-9 * max(1.0, abs(k1)):
            if abs(k1) < 1e-12:
                return None
            wurzeln = [-k0 / k1]
        else:
            disk = k1 * k1 - 4 * k2 * k0
            if disk < 0:
                return None
            r = math.sqrt(disk)
            wurzeln = [(-k1 + r) / (2 * k2), (-k1 - r) / (2 * k2)]
        # Die Wurzel im Abschnitt (bzw. die ihm nächste), dazu ω
        lam = min(wurzeln, key=lambda v: max(0.0, -v, v - 1.0))
        if not frei and not (-1e-9 <= lam <= 1 + 1e-9):
            return None
        vx, vy = ua[0] + lam * Ex, ua[1] + lam * Ey
        vv = vx * vx + vy * vy
        if vv < 1e-12:
            return None
        om = ((Qx - lam * Dx) * vx + (Qy - lam * Dy) * vy) / vv
        return om, lam

    def stelle(self, x: float, y: float) -> dict:
        """Wo (x, y) auf dem Körper der Kappe liegt: s (Station mm), y (mm ab Außenkante, Kappensystem), z (Oberseite
        des Körpers dort, mm), auf (quer auf der Kappe), laengs (zwischen Anfang und Ende der Kappe). Gerechnet wie die
        Kappe ihren Körper baut (regeln/koerper.py): an jedem Schnitt der Querschnitt als Ring, dazwischen gerade
        Kanten von Ring zu Ring. Lage quer (ω, y) und Station aus den Ringen, die Höhe aus den Dreiecken des Netzes.
        Vor dem Anfang und hinter dem Ende gilt der erste bzw. letzte Abschnitt verlängert."""
        schl = (round(x, 6), round(y, 6))
        if schl in self._merk:
            return self._merk[schl]
        treffer = None
        for ab in self.abschnitte:
            if not (ab[3] <= x <= ab[4] and ab[5] <= y <= ab[6]):
                continue
            t = self._im_abschnitt(ab, x, y)
            if t is None:
                continue
            treffer = (ab, t)
            if self._om[0] - 1e-9 <= t[0] <= self._om[1] + 1e-9:
                break
        laengs = treffer is not None
        if treffer is None and self.abschnitte:
            # Vor dem Anfang oder hinter dem Ende: der nähere Endabschnitt, verlängert
            ka, ke = self.abschnitte[0], self.abschnitte[-1]
            da = math.hypot(x - ka[0]["x"], y - ka[0]["y"])
            de = math.hypot(x - ke[1]["x"], y - ke[1]["y"])
            ab = ka if da <= de else ke
            t = self._im_abschnitt(ab, x, y, frei=True)
            treffer = (ab, t) if t is not None else None
        if treffer is None:
            aus = {"s": math.nan, "y": math.nan, "z": math.nan, "auf": False, "laengs": False}
        else:
            ab, (om, lam) = treffer
            a, b = ab[0], ab[1]
            yk = self.q["yRef"] - self.q["sg"] * om * 1000
            zo = self._oben(self.teil, yk)
            auf = math.isfinite(zo)
            s = a["s"] + lam * (b["s"] - a["s"])
            z = math.nan
            if auf:
                # Auf dem Körper: die Dreiecke des Netzes; davor bzw. dahinter der Endabschnitt verlängert
                zn = self._netz_z(x, y) if laengs else None
                z = zn if zn is not None else a["z"] + lam * (b["z"] - a["z"]) + zo
            aus = {"s": s, "y": yk, "z": z, "auf": auf,
                   "laengs": laengs or -TOL_ENDE <= s <= self.laenge + TOL_ENDE}
        self._merk[schl] = aus
        return aus

    def pfosten_kappe(self, art: str) -> float:
        """Pfostenachse ab Außenkante (mm) aus der Kappe: art "gel" oder "lsw" (nan, wenn leer)"""
        v = self.E["pfGel" if art == "gel" else "pfLsw"]
        return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else math.nan


# ---------------------------------------------------------------------------
# Die Linie auf die Kappe legen
# ---------------------------------------------------------------------------

def auflegen(punkte: list[Vek], glatt: bool, kappe) -> tuple[list[Vek], dict]:
    """Die Linie mit den Höhen von OK Kappe: (Punkte, Info). Bei einer Kurve (glatt) an jedem Stützpunkt alle
    0,25 m, sonst an jedem Punkt. Liegt ein Punkt quer nicht auf der Kappe, bleibt die Linie, wie sie ist
    (info["auf"] False). Info: y_min, y_max (mm ab Außenkante), abw (mm neben OK Kappe zwischen den Punkten),
    raus (Punkte vor dem Anfang oder hinter dem Ende der Kappe), s_min, s_max (Station auf der Kappe, mm)."""
    basis = verdichtet(punkte) if glatt else list(punkte)
    st = [kappe.stelle(p[0], p[1]) for p in basis]
    info = {"auf": all(x["auf"] for x in st), "raus": sum(1 for x in st if not x["laengs"]),
            "y_min": math.nan, "y_max": math.nan, "abw": 0.0, "s_min": math.nan, "s_max": math.nan,
            "nicht_auf": [i + 1 for i, x in enumerate(st) if not x["auf"]]}
    ys = [x["y"] for x in st if x["y"] is not None and math.isfinite(x["y"])]
    if ys:
        info["y_min"], info["y_max"] = min(ys), max(ys)
    if not info["auf"]:
        return list(punkte), info
    neu = [(p[0], p[1], x["z"]) for p, x in zip(basis, st)]
    # Zwischen den Punkten: wie weit läuft die gerade Linie neben OK Kappe? Und wo liegt sie quer?
    abw, yl, sl = 0.0, list(ys), [x["s"] for x in st]
    for a, b in zip(neu, neu[1:]):
        lh = math.hypot(b[0] - a[0], b[1] - a[1])
        k = max(1, math.ceil(lh / ABTAST))
        for j in range(1, k):
            f = j / k
            x, y = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
            q = kappe.stelle(x, y)
            if not q["auf"]:
                continue
            abw = max(abw, abs(a[2] + (b[2] - a[2]) * f - q["z"]))
            if q["y"] is not None:
                yl.append(q["y"])
            sl.append(q["s"])
    info["abw"] = abw
    if yl and not kappe.nur_hoehe:
        info["y_min"], info["y_max"] = min(yl), max(yl)
    info["s_min"], info["s_max"] = min(sl), max(sl)
    return neu, info


# ---------------------------------------------------------------------------
# Meldungen (stufe, titel, text, quelle, feld) – stufe "rot", "gelb" oder "hinweis"
# ---------------------------------------------------------------------------

def _y_text(info: dict) -> str:
    a, b = info["y_min"], info["y_max"]
    if not math.isfinite(a):
        return "–"
    return mm(a) if abs(b - a) < TOL_LAGE else f"{mm(a)} bis {mm(b)}"


def meldungen_gemeinsam(kappe, info: dict | None, was: str) -> list[tuple]:
    """Was für Geländer und Wand gleich gilt: die Kappe taugt nicht, die Linie liegt nicht auf ihr, reicht über
    sie hinaus, folgt ihr nicht genau. was: "Das Geländer" bzw. "Die Wand". Leer heißt: auf der Kappe."""
    aus = []
    if getattr(kappe, "grund", ""):
        return [("gelb", "Kappe nicht genutzt", f"{kappe.grund} Die Höhen kommen aus der Linie.", "", "")]
    if info is None:
        return aus
    if not info["auf"]:
        if kappe.nur_hoehe:
            text = f"Unter Punkt {', '.join(str(n) for n in info['nicht_auf'][:6])} der Linie trifft sie den Körper der Kappe nicht."
        else:
            text = (f"Die Linie liegt {_y_text(info)} von der Außenkante, die Kappe reicht von {mm(0)} bis "
                    f"{mm(kappe.y1)}.")
        return [("gelb", "Die Linie liegt nicht auf der Kappe", text + " Die Höhen kommen aus der Linie.", "", "")]
    if info["raus"]:
        aus.append(("gelb", f"{was} reicht über die Kappe hinaus",
                    "Vor dem Anfang bzw. hinter dem Ende der Kappe gilt OK Kappe ihres Endes.", "", ""))
    if info["abw"] > TOL_HOEHE:
        aus.append(("gelb", f"Der Pfostenfuß liegt bis {fmt(info['abw'], 1)} mm neben OK Kappe",
                    "Zwischen zwei Punkten der Linie läuft sie gerade; die Oberseite der Kappe knickt dazwischen "
                    "(Neigungswechsel, oder neben einem Knick, wo die Gehrung die Kappe streckt). Punkte der Linie an "
                    "diese Stellen setzen.", "", ""))
    return aus


def meldungen_gelaender(kappe, info: dict | None) -> list[tuple]:
    """Gelys gelRechnen für das Geländer auf der Kappe, an die Linie angepasst"""
    aus = meldungen_gemeinsam(kappe, info, "Das Geländer")
    if getattr(kappe, "grund", "") or info is None or not info["auf"] or kappe.nur_hoehe:
        if kappe.nur_hoehe and not getattr(kappe, "grund", ""):
            aus.append(("hinweis", "Nur die Höhe aus der Kappe",
                        "Die Werte der Kappe ließen sich nicht lesen; die Höhe kommt aus ihrem Körper. Die Lage zur "
                        "Außenkante ist nicht geprüft.", "", ""))
        return aus
    pf = kappe.pfosten_kappe("gel")
    if not math.isfinite(pf):
        aus.append(("gelb", "Bei der Kappe fehlt die Pfostenachse des Geländers",
                    "Geprüft wird nur, wo die Linie liegt.", "", ""))
    elif max(abs(info["y_min"] - pf), abs(info["y_max"] - pf)) > TOL_LAGE:
        aus.append(("gelb", f"Die Linie liegt {_y_text(info)} von der Außenkante, die Kappe sagt {mm(pf)}",
                    "Gely setzt das Geländer auf die Pfostenachse der Kappe; hier steht es, wo die Linie liegt. "
                    "Die Linie verschieben oder bei der Kappe die Pfostenachse ändern.", "", ""))
    if kappe.welt == "bahn" and info["y_min"] < 175 - 1e-9:
        aus.append(("gelb", f"Pfostenachse {mm(info['y_min'])} von der Außenkante",
                    "Die Ril 804.9060 (A-GEL 30, 31, 35) verlangt mindestens 175 mm.",
                    "Ril 804.9060 A-GEL 30, 31 und 35", ""))
    return aus


def _lsw_katalog(welt: str) -> dict:
    k = kappe_modul("regeln.katalog").kat()
    return (k.get("strasse") or {}).get("lsw_auf_kappe") or {} if welt == "strasse" else \
        (k.get("bahn") or {}).get("lsw_auf_randkappe") or {}


def meldungen_wand(kappe, info: dict | None, E: dict, pfosten_s: list[float]) -> list[tuple]:
    """Gelys lswPruefen für die Wand auf der Kappe, an die Linie angepasst. E: Eingaben der Wand (welt, lage, a, h),
    pfosten_s: Stationen der Pfosten auf der Kappe (mm)"""
    aus = meldungen_gemeinsam(kappe, info, "Die Wand")
    if getattr(kappe, "grund", "") or info is None or not info["auf"]:
        return aus
    if kappe.nur_hoehe:
        aus.append(("hinweis", "Nur die Höhe aus der Kappe",
                    "Die Werte der Kappe ließen sich nicht lesen; die Höhe kommt aus ihrem Körper. Lage zur Außenkante, "
                    "Randabstand und Kappentyp sind nicht geprüft.", "", ""))
        return aus
    t, wbahn = kappe.typ, E.get("welt") == "bahn"
    p = lambda *x: aus.append(x)                                   # noqa: E731
    if kappe.welt == "bahn" or wbahn:
        if kappe.welt != "bahn":
            p("gelb", "Bahnwand auf einer Straßenkappe",
              "Die Kappe ist nach RiZ-ING gezeichnet; für Lärmschutzwände der Bahn gelten die Regeln der Ril 804.", "", "")
        elif not wbahn:
            p("gelb", "Straßenwand auf einer Bahn-Randkappe", "", "", "welt")
        deutsch = kappe_modul("regeln.typen").deutsch
        for x in _lsw_katalog("bahn").get("eintraege") or []:
            if not re.search(r"Textschicht|Volltext", f"{x.get('text', '')} {x.get('fundstelle', '')}"):
                p("hinweis", "Lärmschutzwand auf der Randkappe", deutsch(x.get("text", "")), deutsch(x.get("fundstelle", "")), "")
        if pfosten_s and (min(pfosten_s) < -TOL_ENDE or max(pfosten_s) > kappe.laenge + TOL_ENDE):
            p("gelb", "Die Wand reicht über die Kappe hinaus", "", "", "")
        return aus
    LS = _lsw_katalog("strasse")
    if E.get("lage") != "bauwerk":
        p("gelb", "Auf einer Kappe steht die Wand nur auf einem Ingenieurbauwerk",
          "Unter „Lage der Wand“ „Bauwerk“ wählen – oder die Kappe entfernen.", "", "lage")
    if t.get("id") != "ls1-kappe":
        p("gelb", f"Die Kappe ist nach {t.get('blatt', '')} gezeichnet, nicht nach RiZ-ING LS 1",
          "Pfostenverankerung, Gesims und Anschlusshöhe für eine Lärmschutzwand auf der Kappe regelt RiZ-ING LS 1 "
          "(Kappe mit Lärmschutzwand).", "RiZ-ING LS 1 Blatt 1 bis 4", "")
    ymin = (LS.get("pfosten_achse_ab_kappenaussenkante") or {}).get("wert", 235)
    if info["y_min"] < ymin - 0.5:
        p("gelb", f"Pfostenachse {mm(info['y_min'])} von der Kappenaußenkante, mindestens {mm(ymin)}", "",
          "RiZ-ING LS 1 Blatt 1", "")
    if pfosten_s:
        a0, a1 = min(pfosten_s) / 1000, (kappe.laenge - max(pfosten_s)) / 1000
        rmin = (LS.get("randabstand_fluegelende") or {}).get("wert", 1000) / 1000
        if min(a0, a1) < -TOL_ENDE / 1000:
            p("gelb", "Die Wand reicht über die Kappe hinaus",
              f"Pfosten von Station {fmt(min(pfosten_s) / 1000, 3)} bis {fmt(max(pfosten_s) / 1000, 3)} der Kappe, "
              f"Kappe 0 bis {fmt(kappe.laenge / 1000, 3)}.", "", "")
        elif min(a0, a1) < rmin - 1e-6:
            p("gelb", f"Randabstand {m(min(a0, a1), 3)} am Ende, mindestens {m(rmin)}",
              "Der letzte Pfosten auf der Kappe steht mindestens 1,00 m vor dem Flügelende; als Flügelende gilt hier das "
              "Ende der Kappe.", "RiZ-ING LS 1 Blatt 4", "")
    amax = (LS.get("pfostenabstand") or {}).get("wert", 2000) / 1000
    a = E.get("a")
    if isinstance(a, (int, float)) and math.isfinite(a) and a > amax + 1e-9:
        p("gelb", f"Pfostenabstand {m(a)} über {m(amax)}",
          "Die Bemessung der Pfostenverankerung auf der Kappe setzt 2,00 m Pfostenabstand an.",
          "RiZ-ING LS 1 Blatt 2 und Blatt 4", "a")
    h = E.get("h")
    if (LS.get("hue_tabelle") or {}).get("zeilen") and isinstance(h, (int, float)) and math.isfinite(h) and h > 0:
        hue = kappe.E["p"].get("hue")
        if h > 5.0 + 1e-9:
            p("gelb", f"Wandhöhe {m(h)} über 5,00 m", "RiZ-ING LS 1 gilt für Gesamthöhen bis 5,00 m.", "RiZ-ING LS 1 Blatt 4", "h")
        elif isinstance(hue, (int, float)) and math.isfinite(hue):
            p("hinweis", f"Anschlusshöhe hü {mm(hue)} nicht geprüft",
              "Die Tabelle RiZ-ING LS 1 Blatt 4 wählt die nötige Anschlusshöhe nach Wandhöhe und Windlast wk; die "
              "Windlast gibt es nur in Gely.", "RiZ-ING LS 1 Blatt 4", "")
    return aus


# ---------------------------------------------------------------------------
# Zeilen für die Palette
# ---------------------------------------------------------------------------

def info_zeilen(kappe, info: dict | None) -> dict:
    """Die Textzeilen unter „Kappe“: KappeIst (Blatt und Seite), KappeLage (Linie ab Außenkante), KappeHoehe
    (Pfostenfuß auf OK Kappe). Leer, wo es nichts zu sagen gibt. KappeHoehen: 1, wenn die Höhen wirklich aus der
    Kappe kommen (dann blendet die Palette „Höhe der Linie“ aus)."""
    aus = {"KappeIst": "", "KappeLage": "", "KappeHoehe": "",
           "KappeHoehen": int(kappe is not None and not getattr(kappe, "grund", "") and bool(info) and info["auf"])}
    if kappe is None:
        return aus
    if getattr(kappe, "grund", ""):
        aus["KappeIst"] = "nicht nutzbar (siehe Prüfung)"
        return aus
    # Kein „|“ in einem Parameterwert (Allplan stürzt sonst beim Aufbau der Palette ab)
    aus["KappeIst"] = "nur Körper (Werte nicht lesbar)" if kappe.nur_hoehe else str(kappe.titel).replace("|", "/")
    if info is None:
        return aus
    if not kappe.nur_hoehe:
        aus["KappeLage"] = _y_text(info) if info["auf"] or math.isfinite(info["y_min"]) else "–"
    if not info["auf"]:
        aus["KappeHoehe"] = "nicht auf der Kappe"
    else:
        aus["KappeHoehe"] = ("auf OK Kappe" if info["abw"] <= TOL_HOEHE
                             else f"bis {fmt(info['abw'], 1)} mm neben OK Kappe")
    return aus

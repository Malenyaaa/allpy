"""Die Fläche für das Mörtelbett (Gel 14) in Allplan.

Gewählt wird ein 3D-Körper oder eine 3D-Fläche (Volumenkörper, BRep-Körper
oder -Fläche, 3D-Fläche, auch aus der Architektur). Ein DGM wird vorher mit
„DGM-Elemente in 3D umwandeln“ zu einer solchen Fläche. Hier steht, wie
bett.py die Fläche fragt: wie hoch sie unter einem Punkt liegt (Strahl
lotrecht nach unten) und welcher Teil eines Körpers über ihr liegt
(MakeSectionWithSurfaces, ersatzweise ein Schnitt mit der Ebene, die die
Fläche unter dem Pfosten berührt; dann steht ebene auf True).

Die Fläche bleibt, wo sie ist (Landeskoordinaten); verschoben werden nur die
Abfragepunkte. Ein großes Netz (ab AB_FLAECHEN Flächen, etwa ein DGM) wird
einmal in ein Gitter einsortiert: jeder Strahl prüft dann nur die Flächen
seiner Zelle, und geschnitten wird nur mit einem Ausschnitt unter dem Bett,
schon in den Koordinaten der Bahn. Eine kleine Fläche wird fürs Schneiden
einmal zum Nullpunkt der Bahn verschoben. Das Gitter bleibt beim Geländer
gemerkt (merker), solange Element und Kennwert der Geometrie gleich sind.
"""
from __future__ import annotations

import math

import NemAll_Python_Geometry as AllplanGeo
import NemAll_Python_IFW_ElementAdapter as AllplanEleAdapter
import NemAll_Python_Utility as AllplanUtil

# Elementtypen, die sich wählen lassen (Namen der *_TypeUUID in Allplan)
TYPEN = ("Volume3D", "BRep3D_Volume", "BRep3D_Surface", "Area3D",
         "ArchitectureVolume3D", "ArchitectureBRep3D_Volume", "ArchitectureBRep3D_Surface", "ArchitectureArea3D")

TOLERANZ = 1.0     # mm

# Trifft ein Strahl genau eine Kante oder Ecke, findet Allplan manchmal nichts:
# dann noch einmal so weit (mm) daneben, in x und y zugleich (schräg), weil ein
# Versatz nur in x oder y an der Ecke eines rechtwinkligen Netzes wieder auf einer Kante läge
VERSATZ = 0.05
VERSAETZE = ((VERSATZ, VERSATZ), (-VERSATZ, VERSATZ), (VERSATZ, -VERSATZ), (-VERSATZ, -VERSATZ))

AB_FLAECHEN = 2000                 # ab so vielen Flächen ein Suchgitter
ZELLE_MIN, ZELLE_MAX = 1000.0, 2000.0
RAND = 1.0                         # mm an der Zellgrenze: die Nachbarzelle zählt mit
RAND_SCHNITT = 200.0               # mm: so weit reicht der Ausschnitt fürs Schneiden über das Bett hinaus
EPS_DREIECK = 1e-6                 # Rand eines Dreiecks zählt mit (Anteil der Dreiecksgröße)
GROSS_ZELLEN = 64                  # Flächen über mehr Zellen stehen in einer Liste, die immer mitzählt
STICHPROBE = 64                    # so viele Flächen gehen mit ihren Punktnummern in den Kennwert


def typ_filter() -> list:
    """Die Typ-GUIDs für die Auswahl; was diese Allplan-Fassung nicht kennt, fällt weg"""
    return [getattr(AllplanEleAdapter, f"{n}_TypeUUID") for n in TYPEN
            if hasattr(AllplanEleAdapter, f"{n}_TypeUUID")]


def _ok(err) -> bool:
    return err == AllplanGeo.eOK


def _ring(poly, i: int, kanten: list) -> list[int]:
    """Punktnummern der Fläche i der Reihe nach (Anfang jeder gerichteten Kante)"""
    f = poly.GetFace(i)
    ring = []
    for j in range(f.GetEdgesCount()):
        oe = f[j]
        a, b = kanten[oe.GetEdgeHandle()]
        ring.append(a if oe.HasPositiveOrientation() else b)
    return ring


class HoeheFehler(Exception):
    """Die Höhenabfrage auf der Fläche (Gitter.strahl) ist mit einem Fehler gescheitert.
    gelaender.py meldet dafür einen eigenen Grund („hoehe“, bett.GRUENDE), nicht „schnitt“."""


class FlaecheUnbrauchbar(Exception):
    """Eine Fläche des Netzes ließ sich nicht ganz in Dreiecke zerlegen (entartet, sich kreuzend).
    Der Strahl dort ist unsicher – eigener Grund „unbrauchbar“ (bett.GRUENDE), nicht „fehlt“."""


def _gitter_strahl(g, poly, x: float, y: float):
    """Gitter.strahl; ein Fehler darin wird HoeheFehler (eine unbrauchbare Fläche bleibt, was sie ist)"""
    try:
        return g.strahl(poly, x, y)
    except FlaecheUnbrauchbar:
        raise
    except Exception as f:                 # noqa: BLE001 – jeder Fehler hier ist eine gescheiterte Höhe
        raise HoeheFehler(f"{type(f).__name__}: {f}") from f


class Gitter:
    """Die Flächen eines Polyeders nach Zellen im Grundriss (Koordinaten des
    Polyeders). Gemerkt werden nur Grundriss und Aufbau; die Höhen kommen bei
    jeder Abfrage aus dem aktuellen Polyeder.

    Den Strahl rechnet Allplan (IntersectRayPolyhedron mit der Flächenliste der
    Zelle). Lehnt Allplan die Flächenliste einmal ab, steht liste_geht auf False,
    und ab dann rechnet strahl() in reinem Python."""

    def __init__(self, poly, xy: list, kanten: list):
        self.liste_geht = True
        self.ringe = [_ring(poly, i, kanten) for i in range(poly.GetFacesCount())]
        self.boxen = []
        for ring in self.ringe:
            xs = [xy[i][0] for i in ring]
            ys = [xy[i][1] for i in ring]
            self.boxen.append((min(xs), min(ys), max(xs), max(ys)))
        # Zelle etwa doppelt so groß wie eine Fläche, 1–2 m; bei einem groben Netz so groß
        # wie eine Fläche, sonst stünde jede Fläche in sehr vielen Zellen
        mittel = sum(max(b[2] - b[0], b[3] - b[1]) for b in self.boxen) / max(len(self.boxen), 1)
        self.zelle = mittel if mittel > ZELLE_MAX else min(ZELLE_MAX, max(ZELLE_MIN, 2 * mittel))
        z = self.zelle
        self.zellen: dict[tuple[int, int], list[int]] = {}
        self.gross: list[int] = []         # über mehr als GROSS_ZELLEN Zellen: immer mitprüfen
        for i, (x0, y0, x1, y1) in enumerate(self.boxen):
            gx0, gx1 = math.floor(x0 / z), math.floor(x1 / z)
            gy0, gy1 = math.floor(y0 / z), math.floor(y1 / z)
            if (gx1 - gx0 + 1) * (gy1 - gy0 + 1) > GROSS_ZELLEN:
                self.gross.append(i)
                continue
            for gx in range(gx0, gx1 + 1):
                for gy in range(gy0, gy1 + 1):
                    self.zellen.setdefault((gx, gy), []).append(i)

    def kandidaten(self, x: float, y: float) -> list[int]:
        """Die Flächen der Zelle bei (x, y), nahe einer Zellgrenze auch die der Nachbarzelle,
        und die großen Flächen"""
        z = self.zelle
        gx = {math.floor((x - RAND) / z), math.floor((x + RAND) / z)}
        gy = {math.floor((y - RAND) / z), math.floor((y + RAND) / z)}
        if len(gx) == 1 and len(gy) == 1 and not self.gross:
            return list(self.zellen.get((gx.pop(), gy.pop()), ()))
        aus: set[int] = set(self.gross)
        for a in gx:
            for b in gy:
                aus.update(self.zellen.get((a, b), ()))
        return sorted(aus)

    def im_bereich(self, x0: float, y0: float, x1: float, y1: float) -> list[int]:
        """Die Flächen, deren Grundriss das Rechteck berührt"""
        z = self.zelle
        aus: set[int] = set(self.gross)
        for gx in range(math.floor(x0 / z), math.floor(x1 / z) + 1):
            for gy in range(math.floor(y0 / z), math.floor(y1 / z) + 1):
                aus.update(self.zellen.get((gx, gy), ()))
        return sorted(i for i in aus if self.boxen[i][0] <= x1 and self.boxen[i][2] >= x0
                      and self.boxen[i][1] <= y1 and self.boxen[i][3] >= y0)

    def strahl(self, poly, x: float, y: float):
        """Lotrechter Strahl in reinem Python gegen die Flächen der Zelle (in Dreiecke
        zerlegt, der Rand zählt mit): (Punkt, Normale) des höchsten Treffers oder None"""
        best = None
        for i in self.kandidaten(x, y):
            x0, y0, x1, y1 = self.boxen[i]
            if not (x0 - RAND <= x <= x1 + RAND and y0 - RAND <= y <= y1 + RAND):
                continue
            pkt = [poly.GetVertex(n)[1] for n in self.ringe[i]]
            dreiecke = _dreiecke(pkt)
            if dreiecke is None:
                # Diese Fläche ließ sich nicht ganz zerlegen: was übrig bliebe, könnte genau die
                # Stelle sein – der ganze Strahl gilt als unsicher (eigener Grund, kein „fehlt“),
                # sonst gäbe es still einen Fehltreffer auf einer anderen Fläche
                raise FlaecheUnbrauchbar(f"Fläche {i} nicht in Dreiecke zerlegbar")
            for a, b, c in dreiecke:
                t = _dreieck(a, b, c, x, y)
                if t is not None and (best is None or t[0] > best[0]):
                    best = t
        if best is None:
            return None
        z, n = best
        return AllplanGeo.Point3D(x, y, z), AllplanGeo.Vector3D(n[0], n[1], n[2])


def _dreiecke(pkt: list) -> list | None:
    """Eine ebene Fläche in Dreiecke: konvex als Fächer, sonst durch Abschneiden von
    Ohren im Grundriss (Ear Clipping); eine lotrechte Fläche gibt nichts. Findet das
    Abschneiden keine Ohrenspitze mehr (entartete oder sich schneidende Fläche), None –
    ein Teil der Fläche fehlte sonst still."""
    n = len(pkt)
    if n < 3:
        return []
    if n == 3:
        return [tuple(pkt)]
    xy = [(p.X - pkt[0].X, p.Y - pkt[0].Y) for p in pkt]
    flaeche2 = sum(xy[i][0] * xy[(i + 1) % n][1] - xy[(i + 1) % n][0] * xy[i][1] for i in range(n))
    if abs(flaeche2) < 1e-9:
        return []
    s = 1.0 if flaeche2 > 0 else -1.0

    def kreuz(a, b, c):
        return s * ((xy[b][0] - xy[a][0]) * (xy[c][1] - xy[a][1]) - (xy[b][1] - xy[a][1]) * (xy[c][0] - xy[a][0]))

    if all(kreuz(i, (i + 1) % n, (i + 2) % n) >= 0 for i in range(n)):
        return [(pkt[0], pkt[i], pkt[i + 1]) for i in range(1, n - 1)]
    rest = list(range(n))
    aus = []
    while len(rest) > 3:
        for k in range(len(rest)):
            a, b, c = rest[k - 1], rest[k], rest[(k + 1) % len(rest)]
            if kreuz(a, b, c) <= 0:
                continue
            if any(kreuz(a, b, p) >= 0 and kreuz(b, c, p) >= 0 and kreuz(c, a, p) >= 0
                   for p in rest if p not in (a, b, c)):
                continue
            aus.append((pkt[a], pkt[b], pkt[c]))
            rest.pop(k)
            break
        else:
            return None                    # entartet: die Fläche ist nicht ganz zerlegt
    aus.append(tuple(pkt[i] for i in rest))
    return aus


def _dreieck(a, b, c, x: float, y: float):
    """(z, Normale nach oben, Länge 1) des lotrechten Strahls bei (x, y) im Dreieck abc,
    sonst None. Gerechnet relativ zu a, damit Landeskoordinaten nicht stören."""
    bx, by, bz = b.X - a.X, b.Y - a.Y, b.Z - a.Z
    cx, cy, cz = c.X - a.X, c.Y - a.Y, c.Z - a.Z
    px, py = x - a.X, y - a.Y
    det = bx * cy - by * cx
    if abs(det) < 1e-9:                       # lotrecht stehend oder entartet
        return None
    u = (px * cy - py * cx) / det
    v = (bx * py - by * px) / det
    if u < -EPS_DREIECK or v < -EPS_DREIECK or u + v > 1.0 + EPS_DREIECK:
        return None
    n = (by * cz - bz * cy, bz * cx - bx * cz, bx * cy - by * cx)
    lang = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
    n = (n[0] / lang, n[1] / lang, n[2] / lang)
    if n[2] < 0:
        n = (-n[0], -n[1], -n[2])
    return a.Z + u * bz + v * cz, n


def _kennwert(poly, mm, xy: list, kanten: list) -> tuple:
    """Kennwert der Geometrie: Anzahl Flächen, Kanten, Punkte, Boundingbox und eine
    Prüfsumme über den Grundriss aller Punkte, alle Kanten und die Punktnummern einer
    Stichprobe von Flächen – ein verschobener Punkt oder eine gedrehte Kante baut neu"""
    nf = poly.GetFacesCount()
    probe = tuple(tuple(_ring(poly, i, kanten)) for i in range(0, nf, max(1, nf // STICHPROBE)))
    return (nf, len(kanten), len(xy),
            tuple(round(float(v), 3) for v in (mm.Min.X, mm.Min.Y, mm.Min.Z, mm.Max.X, mm.Max.Y, mm.Max.Z)),
            hash((tuple(xy), tuple(kanten), probe)))


class Flaeche:
    """Fläche, abgefragt in den Koordinaten der Bahn: (x, y) der Bahn liegt in der
    Fläche bei (x + dx, y + dy)"""

    def __init__(self, poly, brep, dx: float = 0.0, dy: float = 0.0, gitter: Gitter | None = None,
                 mm=None, brep_bahn=None):
        self.poly = poly
        self.brep = brep                   # in den Koordinaten der Fläche (für den Strahl)
        self.brep_bahn = brep_bahn         # zum Nullpunkt der Bahn verschoben (für den Schnitt)
        self.dx, self.dy = dx, dy
        self.gitter = gitter
        if mm is None:
            mm, _ = AllplanGeo.CalcMinMax(poly if poly is not None else brep)
        self.z_oben = float(mm.Max.Z)
        self.z_unten = float(mm.Min.Z)
        self.ebene = False                 # hat der letzte Schnitt nur die Ersatzebene genommen?
        self._merk: dict = {}

    @staticmethod
    def aus(geo, x: float = 0.0, y: float = 0.0, merker: dict | None = None,
            kennung=None) -> "Flaeche | None":
        """Aus der Geometrie des gewählten Elements; None, wenn sie keine
        Fläche oder kein Körper ist. x, y: Nullpunkt der Bahn. merker: ein dict,
        in dem das Suchgitter von Aufruf zu Aufruf bleibt (Schlüssel aus kennung,
        etwa der UUID des Elements, und dem Kennwert der Geometrie)."""
        poly = brep = None
        if isinstance(geo, AllplanGeo.Polyhedron3D):
            poly = geo
        elif isinstance(geo, AllplanGeo.BRep3D):
            brep = geo
        elif isinstance(geo, AllplanGeo.Polygon3D):
            err, p = AllplanGeo.CreatePolyhedron(geo)
            poly = p if _ok(err) else None
        if poly is not None and not poly.IsValid():
            poly = None
        if brep is not None and not brep.IsValid():
            brep = None
        if poly is None and brep is None:
            return None
        mm, _ = AllplanGeo.CalcMinMax(poly if poly is not None else brep)
        gitter = None
        if poly is not None:
            gitter = _gitter(poly, mm, merker, kennung)
            if gitter is None:
                # Für den Schnitt als BRep; geht das nicht, bleibt der Ersatzweg
                err, b = AllplanGeo.CreateBRep3D(poly)
                brep = b if _ok(err) and b.IsValid() else None
        # Eine kleine Fläche einmal zum Nullpunkt der Bahn, damit nicht in Landeskoordinaten geschnitten wird
        brep_bahn = brep
        if brep is not None and (x or y):
            brep_bahn = AllplanGeo.Move(brep, AllplanGeo.Vector3D(-x, -y, 0))
        return Flaeche(poly, brep, x, y, gitter, mm, brep_bahn)

    # ------------------------------------------------------------ Höhe
    def _strahl(self, xw: float, yw: float):
        """Ein Strahl lotrecht nach unten bei (xw, yw) in den Koordinaten der Fläche:
        (Punkt, Normale) oder None. Erst das Polyeder (mit Gitter nur die Flächen der
        Zelle; nimmt Allplan die Flächenliste nicht, ab dann in Python), dann das BRep."""
        start = AllplanGeo.Point3D(xw, yw, self.z_oben + 1000.0)
        unten = AllplanGeo.Vector3D(0, 0, -1)
        g = self.gitter
        if g is not None and not g.liste_geht:
            return _gitter_strahl(g, self.poly, xw, yw)
        if self.poly is not None:
            flaechen = g.kandidaten(xw, yw) if g is not None else None
            if flaechen is None or flaechen:
                try:
                    if flaechen is None:
                        err, res = AllplanGeo.IntersectRayPolyhedron(
                            start, unten, self.poly, AllplanGeo.IntersectRayPolyhedronFlag.ePositiveOnly)
                    else:
                        err, res = AllplanGeo.IntersectRayPolyhedron(
                            start, unten, self.poly, AllplanGeo.IntersectRayPolyhedronFlag.ePositiveOnly,
                            AllplanUtil.VecIntList(flaechen))
                    if not err and res.RetCode and self._echt(res.IntersectionPoint, xw, yw, start.Z):
                        return res.IntersectionPoint, res.FaceNv
                except Exception:
                    if g is not None:
                        g.liste_geht = False
                        return _gitter_strahl(g, self.poly, xw, yw)
        if self.brep is not None:
            # Welche Richtung der Schalter bevorzugt, ist in Allplan ungeprüft: beide versuchen;
            # es gilt der höchste Treffer lotrecht unter dem Startpunkt (die Oberseite)
            treffer = []
            for schalter in (True, False):
                try:
                    err, res = AllplanGeo.IntersectRayBRep(start, unten, self.brep, schalter)
                except Exception:
                    continue
                if not err and self._echt(res.IntersectionPoint, xw, yw, start.Z):
                    treffer.append((res.IntersectionPoint, res.FaceNv))
            if treffer:
                return max(treffer, key=lambda t: t[0].Z)
        return None

    def _treffer(self, x: float, y: float):
        """(Punkt, Normale) der obersten Stelle der Fläche lotrecht bei (x, y) der Bahn,
        der Punkt in den Koordinaten der Bahn; sonst None"""
        schl = (x, y)
        if schl in self._merk:
            return self._merk[schl]
        xw, yw = x + self.dx, y + self.dy
        t = self._strahl(xw, yw)
        if t is None:
            # Genau auf einer Kante oder Ecke: knapp daneben, der höchste gültige Treffer
            daneben = [s for ox, oy in VERSAETZE if (s := self._strahl(xw + ox, yw + oy)) is not None]
            t = max(daneben, key=lambda s: s[0].Z) if daneben else None
        if t is None and self.gitter is not None and self.gitter.liste_geht:
            t = _gitter_strahl(self.gitter, self.poly, xw, yw)
        if t is not None:
            p, nv = t
            t = AllplanGeo.Point3D(float(p.X) - self.dx, float(p.Y) - self.dy, float(p.Z)), nv
        self._merk[schl] = t
        return t

    def _echt(self, p, x: float, y: float, z_start: float) -> bool:
        """Liegt der Treffer lotrecht unter dem Startpunkt und in der Höhe der Fläche
        (nicht der Nullpunkt eines leeren Ergebnisses)?"""
        return (p is not None and abs(p.X - x) <= TOLERANZ and abs(p.Y - y) <= TOLERANZ
                and self.z_unten - TOLERANZ <= p.Z <= self.z_oben + TOLERANZ and p.Z < z_start - TOLERANZ)

    def hoehe(self, x: float, y: float) -> float | None:
        t = self._treffer(x, y)
        return float(t[0].Z) if t else None

    # ------------------------------------------------------------ Schnitt
    def _ausschnitt(self, mm):
        """Die Flächen des Gitters unter dem Bett (Grundriss mm der Bahn, plus
        RAND_SCHNITT) als BRep in den Koordinaten der Bahn, sonst None"""
        g = self.gitter
        nr = g.im_bereich(mm.Min.X - RAND_SCHNITT + self.dx, mm.Min.Y - RAND_SCHNITT + self.dy,
                          mm.Max.X + RAND_SCHNITT + self.dx, mm.Max.Y + RAND_SCHNITT + self.dy)
        if not nr:
            return None
        neu: dict[int, int] = {}
        punkte, flaechen = [], []
        for i in nr:
            ring = []
            for n in g.ringe[i]:
                if n not in neu:
                    neu[n] = len(punkte)
                    err, p = self.poly.GetVertex(n)
                    if not _ok(err):
                        return None
                    punkte.append((float(p.X) - self.dx, float(p.Y) - self.dy, float(p.Z)))
                ring.append(neu[n])
            flaechen.append(ring)
        teil = _netz(punkte, flaechen)
        if teil is None:
            return None
        err, brep = AllplanGeo.CreateBRep3D(teil)
        return brep if _ok(err) and brep.IsValid() else None

    def schneiden(self, geo, oben):
        """Der Teil von geo über der Fläche, der die Mitte der Oberseite oben enthält.
        None, wenn nicht wirklich geschnitten wurde (der Teil reicht bis ganz unten).
        Ging das nur mit der Ersatzebene, steht danach ebene auf True."""
        self.ebene = False
        mm, _ = AllplanGeo.CalcMinMax(geo)
        boden = float(mm.Min.Z)
        # Beide Flächen stehen in den Koordinaten der Bahn: der Ausschnitt aus dem Gitter
        # oder das einmal verschobene BRep einer kleinen Fläche
        flaeche = self._ausschnitt(mm) if self.gitter is not None else self.brep_bahn
        if flaeche is not None:
            err, bett = AllplanGeo.CreateBRep3D(geo)
            if _ok(err) and bett.IsValid():
                err, teile = AllplanGeo.MakeSectionWithSurfaces(bett, flaeche)
                if _ok(err):
                    passend = [t for t in teile if t.IsValid() and _enthaelt_oben(t, oben)]
                    # Mehrere Teile: der oberste ist das Bett
                    passend.sort(key=lambda t: -AllplanGeo.CalcMinMax(t)[0].Min.Z)
                    if passend and _geschnitten(passend[0], boden):
                        return passend[0]
        # Ersatz: die Ebene, die die Fläche lotrecht unter der Mitte berührt
        t = self._treffer(oben[0], oben[1])
        if t is None:
            return None
        p, nv = t
        n = AllplanGeo.Vector3D(nv.X, nv.Y, nv.Z) if nv is not None else AllplanGeo.Vector3D(0, 0, 1)
        if n.Z < 0:
            n = AllplanGeo.Vector3D(-n.X, -n.Y, -n.Z)
        if n.Z < 1e-3:                       # lotrechte Fläche: taugt nicht als Ebene
            return None
        _, ueber, _ = AllplanGeo.CutPolyhedronWithPlane(geo, AllplanGeo.Plane3D(p, n))
        if ueber.IsValid() and _enthaelt_oben(ueber, oben) and _geschnitten(ueber, boden):
            self.ebene = True
            return ueber
        return None


def _gitter(poly, mm, merker: dict | None, kennung) -> Gitter | None:
    """Das Suchgitter für ein großes Polyeder – aus dem merker, wenn Element und
    Kennwert gleich sind; None für kleine Flächen oder wenn es nicht geht"""
    try:
        if poly.GetFacesCount() < AB_FLAECHEN:
            return None
        xy = [(float(p.X), float(p.Y)) for p in poly.GetVertices()]
        err, ke = poly.GetEdges()
        if not _ok(err):
            return None
        kanten = [(e.GetStartIndex(), e.GetEndIndex()) for e in ke]
        schl = (kennung, _kennwert(poly, mm, xy, kanten))
        if merker is not None and merker.get("schluessel") == schl:
            return merker["gitter"]
        g = Gitter(poly, xy, kanten)
    except Exception:
        return None
    if merker is not None:
        merker.clear()
        merker.update(schluessel=schl, gitter=g)
    return g


def _netz(punkte: list, flaechen: list[list[int]]):
    """Offenes Flächennetz als Polyeder (wie geometrie._polyeder, aber als Fläche)"""
    poly = AllplanGeo.Polyhedron3D()
    poly.SetType(AllplanGeo.PolyhedronType.tFaces)
    bau = AllplanGeo.Polyhedron3DBuilder(poly)
    for p in punkte:
        bau.AppendVertex(AllplanGeo.Point3D(p[0], p[1], p[2]))
    kanten: dict[tuple[int, int], int] = {}
    for f in flaechen:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            if (b, a) not in kanten and (a, b) not in kanten:
                kanten[(a, b)] = len(kanten)
                poly.AppendEdge(AllplanGeo.GeometryEdge(a, b))
    for f in flaechen:
        flaeche = poly.CreateFace(len(f))
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            if (a, b) in kanten:
                flaeche.AppendEdge(AllplanGeo.OrientedEdge(kanten[(a, b)], True))
            else:
                flaeche.AppendEdge(AllplanGeo.OrientedEdge(kanten[(b, a)], False))
    bau.Complete()
    return poly if poly.IsValid() else None


def _geschnitten(geo, boden: float) -> bool:
    """Endet der Teil über der Unterseite des verlängerten Betts (wurde also geschnitten)?"""
    mm, _ = AllplanGeo.CalcMinMax(geo)
    return float(mm.Min.Z) > boden + TOLERANZ


def _enthaelt_oben(geo, oben) -> bool:
    """Reicht der Körper bis zur Oberseite des Betts, genau über ihrer Mitte?"""
    mm, _ = AllplanGeo.CalcMinMax(geo)
    lo, hi = mm.Min, mm.Max
    return (abs(hi.Z - oben[2]) <= TOLERANZ
            and lo.X - TOLERANZ <= oben[0] <= hi.X + TOLERANZ
            and lo.Y - TOLERANZ <= oben[1] <= hi.Y + TOLERANZ)

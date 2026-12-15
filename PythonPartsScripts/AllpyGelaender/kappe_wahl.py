"""Eine Kappe anklicken und verknüpft halten – für das Geländer und die Lärmschutzwand, mit Allplan.

Angeklickt wird ein PythonPart aus AllpyKappe (Filter: PythonPartService.IsPythonPartElement, dann der
versteckte Parameter AllpyArt = Kappe, früher GelyArt; ältere Kappen ohne ihn an ihren Feldern). Gemerkt wird es wie
die Fläche für das Mörtelbett (Gel 14) als ElementGeometryConnection. Gelesen werden bei jeder Rechnung
ihre gespeicherten Werte (PythonPartService.GetParameter, „Name=Wert“) und ihre Lage
(GetPlacementMatrix – eine verschobene Kappe behält ihre Punkte, Allplan verschiebt nur die Matrix);
die Rechnung dazu steht in aufkappe.py. Lassen sich die Werte nicht lesen, kommt ersatzweise nur die
Höhe aus dem Körper der Verbindung (flaeche.py). Ist die Kappe gelöscht, steht der Status auf
„gelöscht“: die Höhen kommen aus der Linie, die Prüfung sagt es, bis „entfernen“ oder eine neue Kappe
gewählt wird, und einmal kommt eine Meldung (Merker KappeGemeldet).
"""
from __future__ import annotations

import NemAll_Python_Geometry as AllplanGeo

from ScriptObjectInteractors.BaseFilterObject import BaseFilterObject
from ScriptObjectInteractors.SingleElementSelectInteractor import (SingleElementSelectInteractor,
                                                                   SingleElementSelectResult)

from .aufkappe import Kappe, KappeOhne, NurHoehe, ist_kappe, parameter, punkte_text

try:
    import NemAll_Python_BaseElements as AllplanBaseEle
except ImportError:                                    # ohne Allplan
    AllplanBaseEle = None
try:
    import NemAll_Python_IFW_ElementAdapter as AllplanEleAdapter
except ImportError:
    AllplanEleAdapter = None
try:
    from ValueTypes.Data.ElementGeometryConnection import ElementGeometryConnection, GeometryType
except ImportError:
    ElementGeometryConnection = GeometryType = None

STATUS = ("keine", "gewählt", "gelöscht")
GELOESCHT = "geloescht"
TIEFE = 4                       # so viele Stufen hinauf wird nach dem PythonPart gesucht, wenn ein Teil angeklickt ist


def verbindungen(wert) -> list:
    """Wert eines ElementGeometryConnection-Parameters als Liste. Allplan liefert nach dem
    Speichern bzw. Doppelklick ein einzelnes Objekt statt der Liste, die das Skript gesetzt hat."""
    if wert is None or isinstance(wert, (str, bytes)):
        return []
    if isinstance(wert, (list, tuple)):
        return list(wert)
    if hasattr(wert, "element") or hasattr(wert, "geometry"):
        return [wert]
    try:
        return list(wert)
    except TypeError:
        return [wert]


def _vek(p) -> tuple[float, float, float]:
    return (float(p.X), float(p.Y), float(p.Z))


def _null(ele) -> bool:
    try:
        return ele is None or bool(ele.IsNull())
    except Exception:
        return True


def _ist_pythonpart(ele) -> bool:
    """Billige Vorprüfung; kennt diese Fassung die Frage nicht, entscheidet GetParameter"""
    svc = AllplanBaseEle.PythonPartService
    try:
        return bool(svc.IsPythonPartElement(ele)) or bool(svc.IsPythonPartGroupElement(ele))
    except AttributeError:
        return True
    except Exception:
        return False


def lesen(ele) -> tuple[dict, list] | None:
    """(Parameter als Name → Text, Rohliste) eines PythonParts aus AllpyKappe, sonst None"""
    if AllplanBaseEle is None or _null(ele) or not _ist_pythonpart(ele):
        return None
    try:
        erg = AllplanBaseEle.PythonPartService.GetParameter(ele)
        ok, liste = bool(erg[0]), list(erg[2] or [])
    except Exception:
        return None
    if not ok:
        return None
    par = parameter(liste)
    return (par, liste) if ist_kappe(par) else None


def kappen_element(ele):
    """Das PythonPart der Kappe zum angeklickten Element (es selbst oder ein Element darüber), sonst None"""
    for _ in range(TIEFE):
        if _null(ele):
            return None
        if lesen(ele) is not None:
            return ele
        try:
            ele = AllplanEleAdapter.BaseElementAdapterParentElementService.GetParentElement(ele)
        except Exception:
            return None
    return None


class KappenFilter(BaseFilterObject):
    """Nimmt nur eine Kappe aus AllpyKappe an (oder ein Teil von ihr)"""

    def __call__(self, element) -> bool:
        return kappen_element(element) is not None


def _punkte(ele, par: dict, liste: list) -> dict:
    """Die Linie der Kappe in Allplans Koordinaten: Punkte, StartPunkt, EndPunkt, wie gespeichert, mit der Matrix der
    Platzierung. Gelesen erst mit dem Framework, ersatzweise aus dem Text."""
    aus = {}
    for name in ("Punkte", "StartPunkt", "EndPunkt"):
        pkt = []
        try:
            from BuildingElementParameterListUtil import BuildingElementParameterListUtil
            wert = BuildingElementParameterListUtil.get_value(liste, name, "Point3D")
            wert = wert if isinstance(wert, list) else [wert]
            pkt = [_vek(p) for p in wert]
        except Exception:
            pkt = []
        aus[name] = pkt or punkte_text(par.get(name, ""))
    try:
        ok, matrix = AllplanBaseEle.PythonPartService.GetPlacementMatrix(ele)
    except Exception:
        return aus
    if not ok:
        return aus
    try:
        return {n: [_vek(AllplanGeo.Point3D(p[0], p[1], p[2]) * matrix) for p in pkt] for n, pkt in aus.items()}
    except Exception:
        return aus


class KappenWahl:
    """Der Auswahlschritt „Kappe wählen“ und die gemerkte Kappe eines Geländers bzw. einer Wand.
    Die Palette hat dafür KappeStatus (keine, gewählt, gelöscht), KappeVerbindung (ElementGeometryConnection) und
    KappeGemeldet (die gelöschte Kappe ist gemeldet)."""

    def __init__(self, titel: str):
        self.titel = titel
        self.auswahl = SingleElementSelectResult()
        self.laeuft = ""                   # "laeuft" während der Auswahl, "abbruch" nach ESC
        self.merker: dict = {}             # die zuletzt gerechnete Kappe (Schlüssel: Werte und Lage)

    @staticmethod
    def status(be) -> str:
        st = getattr(be, "KappeStatus", None)
        return st.value if st is not None and st.value in STATUS else STATUS[0]

    def starten(self, host) -> str:
        """Auswahlschritt starten; gibt einen Satz zurück, wenn es nicht geht"""
        if ElementGeometryConnection is None or AllplanBaseEle is None:
            return f"{self.titel}: Die Kappe braucht Allplan 2027."
        self.auswahl = SingleElementSelectResult()
        self.laeuft = "laeuft"
        host.script_object_interactor = SingleElementSelectInteractor(
            self.auswahl, KappenFilter(), f"{self.titel}: Kappe anklicken (PythonPart Kappe)")
        host.script_object_interactor.start_input(host.coord_input)
        return ""

    def uebernehmen(self, host) -> str:
        """Auswahl fertig (oder mit ESC abgebrochen): prüfen und merken; gibt einen Satz zurück, wenn das
        Element keine Kappe ist"""
        wahl, self.laeuft = self.laeuft, ""
        host.script_object_interactor = None
        ele = self.auswahl.sel_element
        if wahl != "laeuft" or _null(ele):
            return ""
        k = kappen_element(ele)
        if k is None:
            return (f"{self.titel}: Dieses Element ist keine Kappe.\n\nGesucht ist ein PythonPart „Kappe“ "
                    "(Allpy-Kappe).")
        self.setzen(host.build_ele, k)
        return ""

    def setzen(self, be, ele, status: str | None = None):
        """Kappe merken (Element) oder entfernen (None); status "gelöscht": das Element gibt es nicht mehr"""
        be.KappeVerbindung.value = ([ElementGeometryConnection(ele, GeometryType.BASE_GEOMETRY)]
                                    if ele is not None and ElementGeometryConnection is not None else [])
        be.KappeStatus.value = status or STATUS[ele is not None]
        if getattr(be, "KappeGemeldet", None) is not None:
            be.KappeGemeldet.value = 0
        self.merker.clear()

    def kappe(self, be):
        """(Kappe oder None, "geloescht" oder ""). Kappe ist aufkappe.Kappe, NurHoehe oder KappeOhne – nie eine
        Ausnahme: was beim Lesen scheitert, wird KappeOhne mit dem Grund. Ist das Element gelöscht, steht der Status
        auf „gelöscht“ und bleibt so, bis „entfernen“ oder eine neue Kappe gewählt wird."""
        st = self.status(be)
        if st == STATUS[0]:
            return None, ""
        if st == STATUS[2]:
            return None, GELOESCHT
        verbindung = verbindungen(getattr(getattr(be, "KappeVerbindung", None), "value", None))
        ele = getattr(verbindung[0], "element", None) if verbindung else None
        if _null(ele):
            self.setzen(be, None, STATUS[2])
            return None, GELOESCHT
        try:
            return self._lesen(ele, verbindung[0]), ""
        except Exception as f:                         # noqa: BLE001 – die Kappe darf nie das Bauen verhindern
            self.merker.clear()
            return KappeOhne(f"Die Kappe ließ sich nicht lesen ({type(f).__name__}: {f})."), ""

    def _lesen(self, ele, verbindung):
        gelesen = lesen(ele)
        if gelesen is not None:
            par, liste = gelesen
            linie = _punkte(ele, par, liste)
            schl = (tuple(sorted(par.items())), tuple((n, tuple(p)) for n, p in sorted(linie.items())))
            if self.merker.get("schluessel") != schl:
                self.merker = {"schluessel": schl, "kappe": Kappe(par, linie)}
            return self.merker["kappe"]
        # Ersatz: nur die Höhe aus dem Körper der Verbindung
        geo = getattr(verbindung, "geometry", None)
        if geo is not None:
            from .flaeche import Flaeche
            fl = Flaeche.aus(geo, 0.0, 0.0)
            if fl is not None:
                return NurHoehe(fl)
        return KappeOhne("Die Werte der Kappe lassen sich nicht lesen, und ihr Körper taugt nicht als Fläche.")

    def melden(self, host, grund: str, zeigen) -> None:
        """Die gelöschte Kappe einmal melden (zeigen(text)) – nicht, wenn Allplan nur nachrechnet; dann beim nächsten
        Öffnen. Danach steht es nur noch in der Prüfung."""
        if grund != GELOESCHT or getattr(host, "is_only_update", False):
            return
        be = host.build_ele
        gemeldet = getattr(be, "KappeGemeldet", None)
        if gemeldet is not None and int(gemeldet.value or 0):
            return
        zeigen(f"{self.titel}: Die Kappe gibt es nicht mehr.\nDie Höhen kommen wieder aus der Linie; „entfernen“ "
               f"oder eine neue Kappe wählen.")
        if gemeldet is not None:
            gemeldet.value = 1


def geloescht_meldung() -> tuple:
    """Die gelbe Zeile der Prüfung, solange die gewählte Kappe gelöscht ist"""
    return ("gelb", "Kappe gelöscht – Höhen aus der Linie",
            "Die gewählte Kappe gibt es nicht mehr. Unter „Kappe“ „entfernen“ oder eine neue Kappe wählen.", "", "")

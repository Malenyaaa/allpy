"""Gely-Geländer als PythonPart: alle Typen auf einer Linie, Polylinie oder Kurve.

Die Standlinie kommt aus einer von drei Eingaben (Linie zeichnen, Polylinie
zeichnen, Element anklicken – auch 2D, Bogen und Spline) und wird als
Punktliste in Punkte gespeichert. Die Geometrie entsteht nur aus diesen
Punkten und den Werten der Palette – beim Erzeugen wie beim Ändern per
Doppelklick: Regeln wie Gely (regeln/), auf die Linie gelegt wie Gelys IFC
(regeln/abbilden.py), als Allplan-Körper (geometrie.py).
"""
from __future__ import annotations

import uuid

import NemAll_Python_AllplanSettings as AllplanSettings
import NemAll_Python_BasisElements as AllplanBasisElements
import NemAll_Python_Geometry as AllplanGeo
import NemAll_Python_Utility as AllplanUtil

from BaseScriptObject import BaseScriptObject, BaseScriptObjectData
from BuildingElement import BuildingElement
from BuildingElementAttributeList import BuildingElementAttributeList
from CreateElementResult import CreateElementResult
from PythonPartUtil import PythonPartUtil
from ScriptObjectInteractors.BaseFilterObject import BaseFilterObject
from ScriptObjectInteractors.LineInteractor import LineInteractor, LineInteractorResult
from ScriptObjectInteractors.OnCancelFunctionResult import OnCancelFunctionResult
from ScriptObjectInteractors.PolylineInteractor import PolylineInteractor, PolylineInteractorResult
from ScriptObjectInteractors.SingleElementSelectInteractor import (SingleElementSelectInteractor,
                                                                   SingleElementSelectResult)

from .fehler import mit_meldung, neuer_versuch
from .geometrie import koerper, verschieben
from .kurve import PASSEND, punkte_aus_geometrie
from .palette import EINGABEN, TYP_FELD, eingabe_lesen, namen, nach_palette, nach_regeln, umschalten
from .pfad import Vek, bahn, bereinigt, laenge_aendern, mangel
from .regeln import bauteile, rechnen
from .regeln.abbilden import abbilden
from .regeln.bahn import ecken_aus_bahn

class JedesElement(BaseFilterObject):
    """Rückfall, wenn das Framework keinen Kurvenfilter hat: nimmt jedes
    Element an. Ob es taugt, sagt danach punkte_aus_geometrie mit Grund."""

    def __call__(self, _element) -> bool:
        return True


def auswahl_filter() -> BaseFilterObject:
    """Ausdrücklicher Filter für „Element anklicken“. Ohne Filter nimmt Allplans
    Auswahl den Elementfilter, der gerade in der Koordinateneingabe steht –
    vermutlich deshalb wurden 2D-Splines und 3D-Linien nicht markiert. Der Filter
    des Frameworks nimmt jede 2D- und 3D-Kurve nach ihrer Geometrie an."""
    try:
        from Utils.ElementFilter.CurvedGeometryElementFilter import CurvedGeometryElementFilter
        return CurvedGeometryElementFilter(True, True)
    except Exception:
        return JedesElement()


TYP_UUID = "5c0e7d2a-3b1f-4e8a-9d64-2f7a1c9b8e30"
TYP_NAME = "Geländer"


def _werte(be: BuildingElement) -> dict:
    """Die Werte der Palette, die die Rechnung liest, als Name → Wert der Regeln"""

    return nach_regeln({name: getattr(be, name).value for name in namen()})


def _schreiben(be: BuildingElement, werte: dict):
    """Werte der Regeln als Klartext zurück in die Palette"""

    for feld, wert in nach_palette(werte).items():
        getattr(be, feld).value = wert


def _vek(p) -> Vek:
    return (float(p.X), float(p.Y), float(p.Z))


def _p(v: Vek) -> AllplanGeo.Point3D:
    return AllplanGeo.Point3D(v[0], v[1], v[2])


# ---------------------------------------------------------------------------
# Standlinie: gespeichert, wie geklickt; wirksam mit Höhe (2D) und Richtung
# ---------------------------------------------------------------------------

def gespeichert(be: BuildingElement) -> list[Vek]:
    """Die gespeicherten Punkte. Geländer aus der Fassung mit zwei Punkten
    haben nur StartPunkt/EndPunkt – dann gelten die."""

    punkte = bereinigt([_vek(p) for p in (be.Punkte.value or [])])
    if len(punkte) < 2:
        punkte = bereinigt([_vek(be.StartPunkt.value), _vek(be.EndPunkt.value)])
    return punkte


def wirksam(be: BuildingElement, punkte: list[Vek]) -> list[Vek]:
    """Gespeicherte Punkte → Standlinie: ein 2D-Element auf die Höhe aus der
    Palette gehoben, auf Wunsch umgedreht (Geländer auf der anderen Seite)"""

    if be.Ist2D.value:
        z = float(be.Hoehe2D.value)
        punkte = [(p[0], p[1], p[2] + z) for p in punkte]
    if be.Umkehren.value:
        punkte = punkte[::-1]
    return punkte


def zurueck(be: BuildingElement, punkte: list[Vek]) -> list[Vek]:
    """Standlinie → gespeicherte Punkte (Umkehrung von wirksam)"""

    if be.Umkehren.value:
        punkte = punkte[::-1]
    if be.Ist2D.value:
        z = float(be.Hoehe2D.value)
        punkte = [(p[0], p[1], p[2] - z) for p in punkte]
    return punkte


def speichern(be: BuildingElement, punkte: list[Vek], glatt: bool, ist_2d: bool):
    be.Punkte.value     = [_p(p) for p in punkte]
    be.StartPunkt.value = _p(punkte[0])
    be.EndPunkt.value   = _p(punkte[-1])
    be.Glatt.value      = int(glatt)
    be.Ist2D.value      = int(ist_2d)


def bahn_oder_grund(punkte: list[Vek], glatt: bool) -> tuple[dict | None, str]:
    """(Bahn, "") oder (None, Grund), warum die Punkte kein Geländer tragen"""

    grund = mangel(punkte)
    if grund:
        return None, grund
    try:
        return bahn(punkte, glatt), ""
    except ValueError as f:
        return None, str(f)


def koerper_liste(be    : BuildingElement,
                  punkte: list[Vek],
                  glatt : bool,
                  hohl  : bool) -> list[tuple[str, AllplanGeo.Polyhedron3D]]:
    """Alle Bauteile auf der Standlinie als (Name, Körper), Werte aus der Palette"""

    b, _ = bahn_oder_grund(punkte, glatt)
    if b is None:
        return []

    r = rechnen(eingabe_lesen(_werte(be), b["laenge"], ecken_aus_bahn(b)))

    if not r["gueltig"]:
        return []

    # Gebaut wird relativ zum Nullpunkt der Bahn (dem Anfang), verschoben erst am Ende
    null  = b.get("nullpunkt") or {"x": 0.0, "y": 0.0}
    teile = abbilden(bauteile(r), r["achsen"], r["h"], b)
    aus   = []

    for k in teile:
        geo = verschieben(koerper(k, hohl), null["x"], null["y"])
        if geo is not None:
            aus.append((k["name"], geo))

    return aus


@mit_meldung
def bibliotheksbild(be: BuildingElement) -> CreateElementResult:
    """Vorschaubild für die Bibliothek: ein Geländer von 5,5 m mit den Werten der .pyp"""

    common = AllplanSettings.AllplanGlobalSettings.GetCurrentCommonProperties()
    teile  = koerper_liste(be, [(0.0, 0.0, 0.0), (5500.0, 0.0, 0.0)], False, False)

    return CreateElementResult([AllplanBasisElements.ModelElement3D(common, geo) for _, geo in teile])


class Gelaender(BaseScriptObject):
    """Geländer auf einer Standlinie"""

    @mit_meldung
    def __init__(self,
                 build_ele         : BuildingElement,
                 script_object_data: BaseScriptObjectData):
        neuer_versuch()
        super().__init__(script_object_data)

        self.build_ele     = build_ele
        self.linie_eingabe = LineInteractorResult()
        self.poly_eingabe  = PolylineInteractorResult()
        self.auswahl       = SingleElementSelectResult()
        self.fehlversuche  = 0


    @mit_meldung
    def start_input(self):
        """Beim Ändern sind die Punkte schon gespeichert – dann keine Eingabe"""

        self.aktiv_merken()

        if self.beim_aendern():
            self.laenge_anzeigen()
            return

        self.eingabe_starten()


    def eingabe_starten(self):
        """Den Eingabeschritt der gewählten Eingabeart anlegen (Allplan startet ihn)"""

        art = self.build_ele.Eingabe.value
        self.build_ele.EingabeLaeuft.value = 1

        if art == EINGABEN[1]:
            self.poly_eingabe = PolylineInteractorResult()
            self.script_object_interactor = PolylineInteractor(self.poly_eingabe,
                                                               z_coord_input    = True,
                                                               preview_function = self.vorschau_polylinie)
        elif art == EINGABEN[2]:
            self.auswahl = SingleElementSelectResult()
            self.script_object_interactor = SingleElementSelectInteractor(
                self.auswahl, auswahl_filter(), f"Geländer: {PASSEND} anklicken")
        else:
            self.linie_eingabe = LineInteractorResult()
            self.script_object_interactor = LineInteractor(self.linie_eingabe, True,
                                                           "Geländer: Anfang und Ende",
                                                           preview_function = self.vorschau_linie)


    def aktiv_merken(self):
        """Regelwerk und Typ, die gerade gelten – beim Umschalten ist der neue
        Wert schon in der Palette, der alte steht dann nur noch hier"""

        w = _werte(self.build_ele)
        self.build_ele.WerkAktiv.value = int(w["Werk"])
        self.build_ele.TypAktiv.value  = int(w[TYP_FELD[int(w["Werk"])]])


    def beim_aendern(self) -> bool:
        """Per Doppelklick gestartet? Zuerst die Änderungsliste fragen, dann
        is_modification_mode (nicht in jeder Allplan-Fassung), zuletzt die
        gespeicherten Punkte (neu: keine zwei verschiedenen)."""

        liste = getattr(self, "modification_ele_list", None)

        if (frage := getattr(liste, "is_modification_element", None)) is not None:
            return bool(frage())

        if (wert := getattr(self, "is_modification_mode", None)) is not None:
            return bool(wert)

        return len(gespeichert(self.build_ele)) >= 2


    def standlinie(self) -> list[Vek]:
        return wirksam(self.build_ele, gespeichert(self.build_ele))


    def bahnlaenge(self) -> float:
        b, _ = bahn_oder_grund(self.standlinie(), bool(self.build_ele.Glatt.value))
        return float(b["laenge"]) if b else 0.0


    def laenge_anzeigen(self):
        self.build_ele.Laenge.value = self.bahnlaenge()


    @mit_meldung
    def start_next_input(self):
        """Eingabe fertig: Punkte holen, prüfen, speichern. Taugen sie nicht,
        sagt eine Meldung warum, und dieselbe Eingabe beginnt neu."""

        art = self.build_ele.Eingabe.value
        ist_2d = False
        glatt  = False

        if art == EINGABEN[1]:
            linie  = self.poly_eingabe.input_polyline
            punkte = [_vek(p) for p in linie.Points] if linie is not None else []
        elif art == EINGABEN[2]:
            geo = self.auswahl.sel_geo_ele
            if geo is None:
                geo = self.auswahl.sel_element.GetGeometry()
            erg = punkte_aus_geometrie(geo) if geo is not None else f"Nichts angeklickt. Gesucht ist {PASSEND}."
            if isinstance(erg, str):
                return self.neu_eingeben(erg)
            punkte, glatt, ist_2d = erg
        else:
            if self.linie_eingabe == LineInteractorResult():
                return None
            punkte = [_vek(self.linie_eingabe.input_line.StartPoint), _vek(self.linie_eingabe.input_line.EndPoint)]

        punkte = bereinigt(punkte)
        # Geprüft wird die Standlinie, wie sie gebaut würde (2D mit der Höhe aus der Palette)
        self.build_ele.Ist2D.value = int(ist_2d)
        _, grund = bahn_oder_grund(wirksam(self.build_ele, punkte), glatt)
        if grund:
            return self.neu_eingeben(grund)

        speichern(self.build_ele, punkte, glatt, ist_2d)
        self.laenge_anzeigen()
        self.fehlversuche = 0
        # Die Eingabeart gilt nur beim Erzeugen – danach verschwindet die Auswahl
        self.build_ele.EingabeLaeuft.value = 0

        # „Anzahl vorgeben“ vor dem Klicken: jetzt gibt es eine Länge für den Vorschlag
        if _werte(self.build_ele)["Teilung"] == "hand" and int(self.build_ele.AnzahlFelder.value) < 1:
            _schreiben(self.build_ele, umschalten("Teilung", _werte(self.build_ele), 0, 0,
                                                  float(self.build_ele.Laenge.value)))

        self.script_object_interactor = None
        return None


    def neu_eingeben(self, grund: str):
        """Meldung zeigen und die Eingabe neu anlegen – Allplan startet sie dann.
        Scheitert das Anklicken zweimal hintereinander (etwa weil ein schon
        markiertes Element jedes Mal sofort wieder genommen wird), geht es mit
        „Linie zeichnen“ weiter, damit sich die Meldung nicht endlos wiederholt."""

        self.fehlversuche += 1
        anklicken = self.build_ele.Eingabe.value == EINGABEN[2]
        kopf = "Dieses Element geht nicht." if anklicken else "Diese Linie geht nicht."
        weiter = "Bitte neu eingeben."

        if anklicken and self.fehlversuche >= 2:
            self.build_ele.Eingabe.value = EINGABEN[0]
            weiter = "Weiter mit „Linie zeichnen“ – die Eingabeart lässt sich oben in der Palette wieder wechseln."

        AllplanUtil.ShowMessageBox(f"Geländer: {kopf}\n\n{grund}\n\n{weiter}", AllplanUtil.MB_OK)
        self.eingabe_starten()


    @mit_meldung
    def modify_element_property(self, *args) -> bool:
        """Palette geändert. Die Argumente werden von hinten gelesen (Name,
        Wert), weil nicht jede Allplan-Fassung dieselben übergibt; der Wert
        steht dann schon in build_ele. Gibt True zurück, wenn die Palette neu
        gezeichnet werden muss."""

        if len(args) < 2:
            return False

        name = str(args[-2]).split("___", 1)[0]
        be   = self.build_ele

        if name == "Laenge":
            return self.laenge_setzen()

        if name == "Eingabe":
            # Nur während der Eingabe von Bedeutung: dann die neue Eingabeart starten
            if self.script_object_interactor is not None:
                self.eingabe_starten()
                self.script_object_interactor.start_input(self.coord_input)
            return False

        if name in ("Umkehren", "Hoehe2D"):
            self.laenge_anzeigen()
            return True

        neu = umschalten(name, _werte(be), int(be.WerkAktiv.value), int(be.TypAktiv.value),
                         self.bahnlaenge())

        _schreiben(be, neu)

        self.aktiv_merken()

        return bool(neu)


    def laenge_setzen(self) -> bool:
        """Eine neue Länge verschiebt das Ende der Standlinie: länger in
        Richtung des letzten Abschnitts, kürzer entlang der Linie zurück"""

        be     = self.build_ele
        wert   = float(be.Laenge.value)
        punkte = self.standlinie()
        glatt  = bool(be.Glatt.value)
        alt    = self.bahnlaenge()

        # Nicht kürzer als beide Randabstände plus 1 mm – sonst verschwände das
        # Geländer, und die Linie ginge verloren. Dann bleibt die alte Länge.
        if alt <= 0 or wert <= be.RandAnfang.value + be.RandEnde.value + 1:
            be.Laenge.value = alt
            return True

        neu = bereinigt(laenge_aendern(punkte, wert - alt))
        if bahn_oder_grund(neu, glatt)[1]:
            be.Laenge.value = alt
            return True

        speichern(be, zurueck(be, neu), glatt, bool(be.Ist2D.value))
        self.laenge_anzeigen()

        return True


    @mit_meldung
    def on_cancel_function(self) -> OnCancelFunctionResult:
        """ESC: während der Eingabe die Eingabe entscheiden lassen, sonst erzeugen"""

        if self.script_object_interactor:
            return self.script_object_interactor.on_cancel_function()

        return OnCancelFunctionResult.CREATE_ELEMENTS


    def _vorschau(self, punkte: list[Vek]) -> list:
        """Vorschau während der Eingabe – ohne Hohlräume, damit sie flüssig bleibt"""

        common = self.build_ele.CommonProp.value
        punkte = bereinigt(punkte)

        # Gezeichnet wird in 3D, die Höhe für 2D-Elemente gilt hier nicht – nur die Richtung
        if self.build_ele.Umkehren.value:
            punkte = punkte[::-1]

        return [AllplanBasisElements.ModelElement3D(common, geo)
                for _, geo in koerper_liste(self.build_ele, punkte, False, False)]


    @mit_meldung
    def vorschau_linie(self, linie: AllplanGeo.Line3D) -> list:
        return self._vorschau([_vek(linie.StartPoint), _vek(linie.EndPoint)])


    @mit_meldung
    def vorschau_polylinie(self, linie: AllplanGeo.Polyline3D) -> list:
        return self._vorschau([_vek(p) for p in linie.Points])


    @mit_meldung
    def execute(self) -> CreateElementResult:
        """PythonPart aus den gespeicherten Punkten bauen"""

        punkte = self.standlinie()
        teile  = koerper_liste(self.build_ele, punkte, bool(self.build_ele.Glatt.value), True)

        common   = self.build_ele.CommonProp.value
        pyp_util = PythonPartUtil(common)
        knoten   = []
        zaehler: dict[str, int] = {}

        # Geht mit diesen Werten nichts (z. B. Randabstände länger als die Linie),
        # bleibt die Standlinie als Platzhalter – sonst verschwände das Geländer
        # samt seinen Punkten, und ein Doppelklick wäre nicht mehr möglich.
        if not teile:
            platz = AllplanGeo.Polyline3D()
            for p in (punkte if len(punkte) >= 2 else [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)]):
                platz += _p(p)
            pyp_util.add_pythonpart_view_2d3d([AllplanBasisElements.ModelElement3D(common, platz)])
            elemente = pyp_util.create_pythonpart(self.build_ele, type_uuid = TYP_UUID,
                                                  type_display_name = TYP_NAME)
            return CreateElementResult(elemente, placement_point = AllplanGeo.Point3D())

        for name, geo in teile:
            nr = zaehler[name] = zaehler.get(name, 0) + 1
            knoten_id = uuid.uuid5(uuid.NAMESPACE_OID, f"Gely_Gel3_{name}_{nr}")

            knoten.append(AllplanBasisElements.ElementNodeElement(common, knoten_id,                        # type: ignore
                                                                  [AllplanBasisElements.ModelElement3D(common, geo)]))

            attribute = BuildingElementAttributeList()
            attribute.add_attribute(507, f"{name} {nr}")
            pyp_util.add_attribute_list_to_sub_element_in_structured_container(attribute, knoten_id)

        pyp_util.add_pythonpart_view_2d3d(knoten)

        elemente = pyp_util.create_pythonpart(self.build_ele,
                                              type_uuid         = TYP_UUID,
                                              type_display_name = TYP_NAME)

        # Die Körper stehen schon in Weltkoordinaten
        return CreateElementResult(elemente, placement_point = AllplanGeo.Point3D())

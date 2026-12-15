"""Allpy-Kappe als PythonPart: der Querschnitt einer Richtzeichnung (RiZ-ING Kap,
LS 1; Ril 804 M-RKP) längs einer Linie, Polylinie oder Kurve.

Die Linie kommt wie beim Geländer aus einer von drei Eingaben und wird als
Punktliste gespeichert. Sie ist die Achse der Kappe: an ihr liegt der Bezugspunkt
quer (Bezugslinie bzw. Innenkante des Schotterbegrenzungsbalkens, Außenkante des
Gesimses oder bei Mittelkappen die Fugenmitte), ihre Höhe ist die Gradiente; ±0 des
Blatts liegt „Höhe ±0 über der Linie“ darüber. Gerechnet wird wie in Gely
(regeln/), der Körper aus einem Stück mit Gehrung an jedem Knick (geometrie.py).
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
from ScriptObjectInteractors.LineInteractor import LineInteractor, LineInteractorResult
from ScriptObjectInteractors.OnCancelFunctionResult import OnCancelFunctionResult
from ScriptObjectInteractors.PolylineInteractor import PolylineInteractor, PolylineInteractorResult
from ScriptObjectInteractors.SingleElementSelectInteractor import (SingleElementSelectInteractor,
                                                                   SingleElementSelectResult)

from .fehler import melden, mit_meldung, neuer_versuch
from .gel import modul
from .geometrie import koerper
from .linie import auswahl_filter, gespeichert, speichern, wirksam
from .palette import (EINGABEN, FELDER, LISTE, anfang, eigen_lesen, eigen_text, eingabe, fid_von, info_texte, meldung_nr, meldung_zeilen,
                      nach_palette, nach_werten, name, pruef_palette, sicht_text, typ_liste)
from .regeln import trasse
from .regeln.felder import eingaben, lage_setzen
from .regeln.koerper import ringe, teil_name, ueberschlag, volumen
from .regeln.pruefen import koerper_meldungen, linie_meldung, meldungen, pruef_fehler, volumen_meldung
from .regeln.rechnung import rechnen

_pfad = modul("pfad")
_kurve = modul("kurve")

Vek = tuple[float, float, float]

TYP_UUID = "5b8e2d47-1c3f-4a96-b0e2-7d4c9a1f6e58"
TYP_NAME = "Kappe"


def _vek(p) -> Vek:
    return (float(p.X), float(p.Y), float(p.Z))


def _p(v: Vek) -> AllplanGeo.Point3D:
    return AllplanGeo.Point3D(v[0], v[1], v[2])


# ---------------------------------------------------------------------------
# Werte der Palette
# ---------------------------------------------------------------------------

def werte_lesen(be: BuildingElement) -> tuple[dict, set]:
    return nach_werten({name(fid): getattr(be, name(fid)).value for fid in FELDER}), eigen_lesen(be.Eigen.value)


def werte_schreiben(be: BuildingElement, werte: dict, eigen: set):
    for feld, wert in nach_palette(werte).items():
        if getattr(be, feld).value != wert:
            getattr(be, feld).value = wert
    be.Eigen.value = eigen_text(eigen)
    be.Sicht.value = sicht_text(werte)
    be.TypListe.value = LISTE.join(typ_liste(werte))


# ---------------------------------------------------------------------------
# Linie → Achse → Kappe
# ---------------------------------------------------------------------------

def achse(punkte: list[Vek], glatt: bool) -> tuple[dict | None, str]:
    """(Achse T in m ab dem ersten Punkt, "") oder (None, Grund). Eine Kurve wird wie beim Geländer und der
    Lärmschutzwand alle 0,25 m abgetastet; jeder Stützpunkt ist dann ein Knick mit Gehrung."""
    grund = _pfad.mangel(punkte)
    if grund:
        return None, grund
    try:
        return trasse.achse_aus_punkten(_pfad.verdichtet(punkte) if glatt else punkte, 1000.0), ""
    except ValueError as f:
        return None, str(f)


def ctx_von(T: dict | None) -> dict:
    return {"L": T["sEnde"] if T else float("nan")}


def kappe(punkte: list[Vek], glatt: bool, werte: dict) -> dict | None:
    """Die Rechnung der Kappe an der Linie (Punkte schon in der wirksamen Richtung)"""
    T, _ = achse(punkte, glatt)
    if T is None:
        return None
    w = dict(werte)
    lage_setzen(w, T["sEnde"])
    return rechnen(eingaben(w), T)


def koerper_liste(r: dict | None, punkte: list[Vek], fehl: list | None = None) -> list[tuple[str, object]]:
    """Alle Körper als (Name, Körper) in Allplans Koordinaten. fehl bekommt je Teil, das Allplan nicht bilden
    konnte, (Name, Grund) – für die Prüfung"""
    if not r or not r.get("gueltig") or not (r.get("lage") or {}).get("ok"):
        return []
    aus = []
    for i in range(len(r["teile"])):
        nm = teil_name(r, i)
        geos, grund = koerper(r, i, punkte[0][0], punkte[0][1])
        if grund and fehl is not None:          # None: schon in der Prüfung (Gehrung zu weit)
            fehl.append((nm, grund))
        aus += [(nm, g) for g in geos]
    return aus


@mit_meldung
def bibliotheksbild(be: BuildingElement) -> CreateElementResult:
    """Vorschaubild für die Bibliothek: RiZ-ING Kap 1 Blatt 1 mit den Werten des Blatts, 6 m, Außenseite links"""
    from .regeln.felder import vorgaben
    werte, _ = vorgaben({"L": 6.0})
    werte["seite"] = "links"
    punkte = [(0.0, 0.0, 0.0), (6000.0, 0.0, 0.0)]
    common = AllplanSettings.AllplanGlobalSettings.GetCurrentCommonProperties()
    teile = koerper_liste(kappe(punkte, False, werte), punkte)
    return CreateElementResult([AllplanBasisElements.ModelElement3D(common, geo) for _, geo in teile])


class Kappe(BaseScriptObject):
    """Kappe an einer Linie"""

    @mit_meldung
    def __init__(self, build_ele: BuildingElement, script_object_data: BaseScriptObjectData):
        neuer_versuch()
        super().__init__(script_object_data)
        self.build_ele = build_ele
        self.linie_eingabe = LineInteractorResult()
        self.poly_eingabe = PolylineInteractorResult()
        self.auswahl = SingleElementSelectResult()
        self.fehlversuche = 0
        # Die Meldungen der letzten Rechnung (ohne die Körper, die Allplan nicht bilden konnte) und was gerade in
        # der Palette steht; None: noch nicht gerechnet
        self.meldungen_basis: list | None = None
        self.meldungen_palette: list | None = None

    # -------------------------------------------------------------- Linie

    def standlinie(self) -> list[Vek]:
        return wirksam(self.build_ele, gespeichert(self.build_ele))

    def glatt(self) -> bool:
        return bool(self.build_ele.Glatt.value)

    def ctx(self) -> dict:
        return ctx_von(achse(self.standlinie(), self.glatt())[0])

    def auffrischen(self):
        """Regeln, Sichtbarkeit, die Prüfung und die Zahlen nach dem Stand der Linie"""
        be = self.build_ele
        werte, eigen = werte_lesen(be)
        anfang(werte, eigen, self.ctx())
        werte_schreiben(be, werte, eigen)
        self.pruefung(werte, eigen)

    def pruefung(self, werte: dict, eigen: set):
        """Die Prüfung nach jeder Änderung: alle Meldungen wie in Gely (rot, gelb, Hinweis) und die Zahlen der Palette.
        Sie darf das Bauen nie verhindern: scheitert sie, steht „Prüfung gescheitert“ da und die Fehlermeldung nennt
        die Stelle."""
        be = self.build_ele
        punkte = self.standlinie()
        r = None
        if len(punkte) < 2:
            liste = None
        else:
            try:
                T, grund = achse(punkte, self.glatt())
                if grund:
                    liste = [linie_meldung(grund)]
                else:
                    w = dict(werte)
                    lage_setzen(w, T["sEnde"])
                    r = rechnen(eingaben(w), T)
                    liste = meldungen(r, werte, eigen, ctx_von(T), bool(be.Ist2D.value))
                    # Eine Gehrung zu weit meldet schon die Prüfung (wie Gely); sonst hat der Körper Gelys Volumen,
                    # und nur eine echte Abweichung kommt als Hinweis
                    if (r.get("gueltig") and (r.get("lage") or {}).get("ok")
                            and all(ueberschlag(r, i) is None for i in range(len(r["teile"])))):
                        vk = sum(volumen(ringe(r, i)) for i in range(len(r["teile"]))) / 1e9
                        q = volumen_meldung(vk, r["V"])
                        if q:
                            liste.append(q)
            except Exception:
                melden()
                liste = [pruef_fehler()]
        try:
            for feld, wert in info_texte(r, werte).items():
                if getattr(be, feld).value != wert:
                    getattr(be, feld).value = wert
        except Exception:
            melden()
        self.meldungen_basis = liste
        self.pruefung_schreiben(liste)

    def pruefung_schreiben(self, liste: list | None):
        be = self.build_ele
        self.meldungen_palette = liste
        for feld, wert in pruef_palette(liste, str(be.Meldung.value or "")).items():
            if getattr(be, feld).value != wert:
                getattr(be, feld).value = wert

    def meldung_gewaehlt(self):
        be = self.build_ele
        if self.meldungen_palette is None:
            werte, eigen = werte_lesen(be)
            self.pruefung(werte, eigen)
        liste = self.meldungen_palette or []
        i = meldung_nr(be.Meldung.value)
        for feld, wert in meldung_zeilen(liste[i] if 0 <= i < len(liste) else None).items():
            getattr(be, feld).value = wert

    # -------------------------------------------------------------- Eingabe

    @mit_meldung
    def start_input(self):
        if self.beim_aendern():
            self.auffrischen()
            return
        self.auffrischen()
        self.eingabe_starten()

    def beim_aendern(self) -> bool:
        liste = getattr(self, "modification_ele_list", None)
        if (frage := getattr(liste, "is_modification_element", None)) is not None:
            return bool(frage())
        if (wert := getattr(self, "is_modification_mode", None)) is not None:
            return bool(wert)
        return len(gespeichert(self.build_ele)) >= 2

    def eingabe_starten(self):
        art = self.build_ele.Eingabe.value
        self.build_ele.EingabeLaeuft.value = 1
        if art == EINGABEN[1]:
            self.poly_eingabe = PolylineInteractorResult()
            self.script_object_interactor = PolylineInteractor(self.poly_eingabe, z_coord_input=True,
                                                               preview_function=self.vorschau_polylinie)
        elif art == EINGABEN[2]:
            self.auswahl = SingleElementSelectResult()
            self.script_object_interactor = SingleElementSelectInteractor(
                self.auswahl, auswahl_filter(), f"Kappe: {_kurve.PASSEND} anklicken")
        else:
            self.linie_eingabe = LineInteractorResult()
            self.script_object_interactor = LineInteractor(self.linie_eingabe, True, "Kappe: Anfang und Ende der Linie",
                                                           preview_function=self.vorschau_linie)

    @mit_meldung
    def start_next_input(self):
        """Eingabe fertig: Punkte holen, prüfen, speichern"""
        be = self.build_ele
        art = be.Eingabe.value
        ist_2d = glatt = False
        if art == EINGABEN[1]:
            linie = self.poly_eingabe.input_polyline
            punkte = [_vek(p) for p in linie.Points] if linie is not None else []
        elif art == EINGABEN[2]:
            geo = self.auswahl.sel_geo_ele
            if geo is None:
                geo = self.auswahl.sel_element.GetGeometry()
            erg = _kurve.punkte_aus_geometrie(geo) if geo is not None else f"Nichts angeklickt. Gesucht ist {_kurve.PASSEND}."
            if isinstance(erg, str):
                return self.neu_eingeben(erg)
            punkte, glatt, ist_2d = erg
        else:
            if self.linie_eingabe == LineInteractorResult():
                return None
            punkte = [_vek(self.linie_eingabe.input_line.StartPoint), _vek(self.linie_eingabe.input_line.EndPoint)]
        punkte = _pfad.bereinigt(punkte)
        _, grund = achse(wirksam(be, punkte), glatt)
        if grund:
            return self.neu_eingeben(grund)
        speichern(be, punkte, glatt, ist_2d)
        self.fehlversuche = 0
        be.EingabeLaeuft.value = 0
        self.auffrischen()
        self.script_object_interactor = None
        return None

    def neu_eingeben(self, grund: str):
        self.fehlversuche += 1
        anklicken = self.build_ele.Eingabe.value == EINGABEN[2]
        kopf = "Dieses Element geht nicht." if anklicken else "Diese Linie geht nicht."
        weiter = "Bitte neu eingeben."
        if anklicken and self.fehlversuche >= 2:
            self.build_ele.Eingabe.value = EINGABEN[0]
            weiter = "Weiter mit „Linie zeichnen“ – die Eingabeart lässt sich oben in der Palette wieder wechseln."
        AllplanUtil.ShowMessageBox(f"Kappe: {kopf}\n\n{grund}\n\n{weiter}", AllplanUtil.MB_OK)
        self.eingabe_starten()

    # -------------------------------------------------------------- Palette

    @mit_meldung
    def modify_element_property(self, *args) -> bool:
        """Palette geändert (Name und Wert von hinten gelesen, wie beim Geländer)"""
        if len(args) < 2:
            return False
        pname = str(args[-2]).split("___", 1)[0]
        be = self.build_ele
        if pname == "Eingabe":
            if self.script_object_interactor is not None:
                self.eingabe_starten()
                self.script_object_interactor.start_input(self.coord_input)
            return False
        if pname == "Umkehren":
            self.auffrischen()
            return True
        if pname == "Meldung":
            self.meldung_gewaehlt()
            return True
        fid = fid_von(pname)
        if fid is None:
            return False
        werte, eigen = werte_lesen(be)
        eingabe(fid, werte, eigen, self.ctx())
        werte_schreiben(be, werte, eigen)
        self.pruefung(werte, eigen)
        return True

    @mit_meldung
    def on_cancel_function(self) -> OnCancelFunctionResult:
        if self.script_object_interactor:
            return self.script_object_interactor.on_cancel_function()
        return OnCancelFunctionResult.CREATE_ELEMENTS

    # -------------------------------------------------------------- Bauen

    def _vorschau(self, punkte: list[Vek]) -> list:
        punkte = _pfad.bereinigt(punkte)
        if self.build_ele.Umkehren.value:
            punkte = punkte[::-1]
        if len(punkte) < 2:
            return []
        werte, _ = werte_lesen(self.build_ele)
        r = kappe(punkte, False, werte)
        return [AllplanBasisElements.ModelElement3D(self.build_ele.FormatKappe.value, geo) for _, geo in koerper_liste(r, punkte)]

    @mit_meldung
    def vorschau_linie(self, linie: AllplanGeo.Line3D) -> list:
        return self._vorschau([_vek(linie.StartPoint), _vek(linie.EndPoint)])

    @mit_meldung
    def vorschau_polylinie(self, linie: AllplanGeo.Polyline3D) -> list:
        return self._vorschau([_vek(p) for p in linie.Points])

    @mit_meldung
    def execute(self) -> CreateElementResult:
        """PythonPart aus den gespeicherten Punkten bauen"""
        be = self.build_ele
        punkte = self.standlinie()
        werte, eigen = werte_lesen(be)
        r = kappe(punkte, self.glatt(), werte) if len(punkte) >= 2 else None
        fehl: list = []
        teile = koerper_liste(r, punkte, fehl)
        # Kann Allplan einen Körper nicht bilden: nie still – rot vorn in die Prüfung. Immer auf die Meldungen der
        # letzten Rechnung gesetzt, so doppelt nichts, wenn execute mehrmals läuft. Die Prüfung darf das Bauen nie
        # verhindern
        try:
            if self.meldungen_basis is None and len(punkte) >= 2:
                self.pruefung(werte, eigen)
            if self.meldungen_basis is not None:
                liste = koerper_meldungen(fehl, len(r["teile"]) if r and r.get("teile") else 0) + self.meldungen_basis
                if liste != self.meldungen_palette:
                    self.pruefung_schreiben(liste)
        except Exception:
            melden()

        common = be.CommonProp.value
        pyp_util = PythonPartUtil(common)
        # Geht mit diesen Werten nichts, bleibt die Linie als Platzhalter – sonst verschwände die Kappe samt ihren
        # Punkten, und ein Doppelklick ginge nicht mehr
        if not teile:
            platz = AllplanGeo.Polyline3D()
            for p in (punkte if len(punkte) >= 2 else [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)]):
                platz += _p(p)
            pyp_util.add_pythonpart_view_2d3d([AllplanBasisElements.ModelElement3D(common, platz)])
            elemente = pyp_util.create_pythonpart(be, type_uuid=TYP_UUID, type_display_name=TYP_NAME)
            return CreateElementResult(elemente, placement_point=AllplanGeo.Point3D())
        # Je Teil (Mittelkappe: links und rechts der Fuge) ein Knoten mit seinem Namen
        knoten, je_teil = [], {}
        for nm, geo in teile:
            je_teil.setdefault(nm, []).append(geo)
        darst = be.FormatKappe.value
        for nm, geos in je_teil.items():
            knoten_id = uuid.uuid5(uuid.NAMESPACE_OID, f"Allpy_Kappe_{nm}")
            knoten.append(AllplanBasisElements.ElementNodeElement(                                 # type: ignore
                common, knoten_id, [AllplanBasisElements.ModelElement3D(darst, g) for g in geos]))
            attribute = BuildingElementAttributeList()
            attribute.add_attribute(507, nm)
            pyp_util.add_attribute_list_to_sub_element_in_structured_container(attribute, knoten_id)
        pyp_util.add_pythonpart_view_2d3d(knoten)
        elemente = pyp_util.create_pythonpart(be, type_uuid=TYP_UUID, type_display_name=TYP_NAME)
        return CreateElementResult(elemente, placement_point=AllplanGeo.Point3D())


__all__ = ["Kappe", "bibliotheksbild"]

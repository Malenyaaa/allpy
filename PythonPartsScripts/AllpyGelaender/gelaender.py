"""Allpy-Geländer als PythonPart: alle Typen auf einer Linie, Polylinie oder Kurve.

Die Standlinie kommt aus einer von drei Eingaben (Linie zeichnen, Polylinie
zeichnen, Element anklicken – auch 2D, Bogen und Spline) und wird als
Punktliste in Punkte gespeichert. Die Geometrie entsteht nur aus diesen
Punkten und den Werten der Palette – beim Erzeugen wie beim Ändern per
Doppelklick: Regeln wie Gely (regeln/), auf die Linie gelegt wie Gelys IFC
(regeln/abbilden.py), als Allplan-Körper (geometrie.py). Bei Verankerung
Gel 14 lässt sich in der Palette eine Fläche wählen, auf der das Mörtelbett
endet (bett.py, flaeche.py); sie bleibt mit dem Geländer verknüpft. Unter „Kappe“ lässt sich
eine Kappe aus dem PythonPart Kappe anklicken: dann stehen die Pfosten auf OK Kappe
(kappe_wahl.py, aufkappe.py), ebenfalls verknüpft.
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

from .bett import auf_flaeche, meldung as bett_meldung
from .fehler import mit_meldung, neuer_versuch
from .flaeche import Flaeche, FlaecheUnbrauchbar, HoeheFehler, typ_filter
from .geometrie import koerper, verschieben
from .kurve import PASSEND, punkte_aus_geometrie
from .palette import (EINGABEN, FLAECHE_ENTFERNEN, FLAECHE_STATUS, FLAECHE_WAEHLEN, KAPPE_ENTFERNEN, KAPPE_WAEHLEN,
                      TYP_FELD, eingabe_lesen, namen, nach_palette, nach_regeln, umschalten)
from .aufkappe import KappeOhne, auflegen, info_zeilen, meldungen_gelaender
from .kappe_wahl import KappenWahl, geloescht_meldung, verbindungen
from .meldung import palette_werte
from .pfad import MESSTOLERANZ, Vek, ausduenn_hinweis, ausgeduennt, bahn, bereinigt, laenge_aendern, mangel
from .regeln import bauteile, rechnen
from .regeln.abbilden import abbilden, end_neigung
from .regeln.bahn import ecken_aus_bahn
from .regeln.pruefungen import fmt, pruef_ausfachung, pruef_eckradius

# Verknüpfung mit der Fläche für das Mörtelbett: der Parametertyp aus dem
# Allplan-Beispiel PythonPartElementConnection (merkt sich Element und Geometrie;
# ändert sich das Element, wird das Geländer neu gerechnet)
try:
    from ValueTypes.Data.ElementGeometryConnection import ElementGeometryConnection, GeometryType
except ImportError:
    ElementGeometryConnection = GeometryType = None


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


def _schalter(be: BuildingElement, name: str) -> bool:
    """Ein versteckter Merker (0/1); fehlt er, gilt 0"""
    feld = getattr(be, name, None)
    try:
        return feld is not None and int(feld.value) == 1
    except (TypeError, ValueError):
        return False


def toleranz(be: BuildingElement) -> float:
    """Messtoleranz für eine Polylinie (mm). Sie wirkt nur, wenn der Merker MesstolAktiv
    steht – gesetzt bei einer neuen Eingabe oder wenn das Feld geändert wird. Ein Geländer
    aus der Zeit davor bekommt beim Neurechnen den Vorgabewert der .pyp für das neue Feld
    (15), aber MesstolAktiv 0: es bleibt, wie es war, still geändert wird nichts."""

    if not _schalter(be, "MesstolAktiv"):
        return 0.0
    feld = getattr(be, "Messtoleranz", None)
    try:
        return max(0.0, float(feld.value)) if feld is not None else MESSTOLERANZ
    except (TypeError, ValueError):
        return MESSTOLERANZ


def gel5_halb(be: BuildingElement) -> bool:
    """Kurzpfosten von Gel 5 in der Winkelhalbierenden (abbilden.halb_richtung) – nur bei
    Geländern, die seit dieser Fassung eingegeben sind (Merker Gel5Halb). Ein älteres bleibt
    beim Neurechnen in Allplan ungedreht."""

    return _schalter(be, "Gel5Halb")


def bahn_oder_grund(punkte: list[Vek], glatt: bool, tol: float = 0.0) -> tuple[dict | None, str]:
    """(Bahn, "") oder (None, Grund), warum die Punkte kein Geländer tragen.
    tol: Messtoleranz, mit der eine Polylinie vor dem Bauen ausgedünnt wird (pfad.ausgeduennt)"""

    grund = mangel(punkte)
    if grund:
        return None, grund
    try:
        return bahn(punkte, glatt, tol), ""
    except ValueError as f:
        return None, str(f)


def pruef_liste(be: BuildingElement, punkte: list[Vek], glatt: bool) -> list[dict]:
    """Die Meldungen zur Standlinie und den Werten der Palette – dieselben wie in Gely
    (regeln/pruefungen.py), dazu das Ausdünnen einer Polylinie"""

    tol = toleranz(be)
    b, grund = bahn_oder_grund(punkte, glatt, tol)
    if b is None:
        return [{"art": "fehler", "kopf": "Nichts gebaut", "text": f"Die Linie trägt kein Geländer: {grund}"}]
    aus = []
    hinweis = "" if glatt else ausduenn_hinweis(len(punkte), len(ausgeduennt(punkte, glatt, tol)), tol)
    if hinweis:
        aus.append({"art": "hinweis", "kopf": "Polylinie ausgedünnt", "text": hinweis})
    r = rechnen(eingabe_lesen(_werte(be), b["laenge"], ecken_aus_bahn(b)))
    if r["gueltig"]:
        aus += pruef_eckradius(r, bauteile(r, end_neigung(b["punkte"], r["achsen"])))
    else:
        aus.append({"art": "fehler", "kopf": "Nichts gebaut",
                    "text": f"Die Linie ist {fmt(r['L'])} mm lang; nach den Randabständen e₁ {fmt(r['e1'])} und "
                            f"e₂ {fmt(r['e2'])} mm bleibt nichts für Felder (L − e₁ − e₂ muss größer als 0 sein). "
                            f"Stehen bleibt nur die Linie als Platzhalter."})
    return aus + pruef_ausfachung(r)


def kappe_pruef(kappe, info: dict | None) -> list[dict]:
    """Die Meldungen zur Kappe (aufkappe.meldungen_gelaender) in der Form der Prüfung: rot bleibt rot, alles
    andere ist gelb (die Palette des Geländers kennt nur diese beiden); die Quelle hinten in Klammern"""
    return [{"art": "fehler" if st == "rot" else "hinweis", "kopf": titel,
             "text": (text + (f" ({quelle})" if quelle else "")).strip()}
            for st, titel, text, quelle, _ in meldungen_gelaender(kappe, info)]


def koerper_liste(be     : BuildingElement,
                  punkte : list[Vek],
                  glatt  : bool,
                  hohl   : bool,
                  flaeche_geo = None,
                  gruende: list | None = None,
                  merker : dict | None = None,
                  kennung = None) -> list[tuple[str, AllplanGeo.Polyhedron3D]]:
    """Alle Bauteile auf der Standlinie als (Name, Körper), Werte aus der Palette.
    flaeche_geo: Geometrie der Fläche für das Mörtelbett (Gel 14) oder None;
    was dabei nicht ging, kommt als (Grund, Pfosten) nach gruende. merker und
    kennung: wo das Suchgitter einer großen Fläche bleibt und zu welchem Element
    es gehört (flaeche.py)."""

    b, _ = bahn_oder_grund(punkte, glatt, toleranz(be))
    if b is None:
        return []

    r = rechnen(eingabe_lesen(_werte(be), b["laenge"], ecken_aus_bahn(b)))

    if not r["gueltig"]:
        return []

    # Gebaut wird relativ zum Nullpunkt der Bahn (dem Anfang), verschoben erst am Ende
    null  = b.get("nullpunkt") or {"x": 0.0, "y": 0.0}
    teile = abbilden(bauteile(r, end_neigung(b["punkte"], r["achsen"])), r["achsen"], r["h"], b,
                     halbierende=gel5_halb(be))
    aus   = []

    # Die Fläche in dieselben Koordinaten (zurück um den Nullpunkt) – nur, wenn ein Bett sie braucht
    flaeche = None
    if flaeche_geo is not None and any(k.get("fase") for k in teile):
        # Eine Fläche, an der Allplan scheitert, darf das Geländer nie verhindern
        try:
            flaeche = Flaeche.aus(flaeche_geo, null["x"], null["y"], merker, kennung)
        except Exception:
            flaeche = None
        if flaeche is None and gruende is not None:
            gruende.append(("ungueltig", 0))
    bett_nr = 0

    for k in teile:
        if k.get("fase") and flaeche is not None:
            bett_nr += 1
            try:
                geo, grund = auf_flaeche(k, flaeche, lambda kk: koerper(kk, hohl))
            except FlaecheUnbrauchbar:
                # Eine Fläche des Netzes ist entartet: dort ist keine Höhe sicher
                geo, grund = koerper(k, hohl), "unbrauchbar"
            except HoeheFehler:
                # Die Höhe der Fläche ließ sich nicht abfragen – ein eigener Grund, kein „Schnitt“
                geo, grund = koerper(k, hohl), "hoehe"
            except Exception:
                geo, grund = koerper(k, hohl), "schnitt"
            if grund and gruende is not None:
                gruende.append((grund, bett_nr))
        else:
            geo = koerper(k, hohl)
        geo = verschieben(geo, null["x"], null["y"])
        if geo is not None:
            aus.append((k["name"], geo))

    return aus


@mit_meldung
def bibliotheksbild(be: BuildingElement) -> CreateElementResult:
    """Vorschaubild für die Bibliothek: ein Geländer von 5,5 m mit den Werten der .pyp"""

    common = AllplanSettings.AllplanGlobalSettings.GetCurrentCommonProperties()
    teile  = koerper_liste(be, [(0.0, 0.0, 0.0), (5500.0, 0.0, 0.0)], False, False)

    return CreateElementResult([AllplanBasisElements.ModelElement3D(common, geo) for _, geo in teile])


def _uuid(ele):
    """UUID eines Elements als Text, sonst None"""
    try:
        return str(ele.GetModelElementUUID()) if ele is not None else None
    except Exception:
        return None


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

        # Fläche für das Mörtelbett: eigener Auswahlschritt, unabhängig von der Standlinie
        self.flaeche_auswahl = SingleElementSelectResult()
        self.flaeche_wahl    = ""          # "laeuft" während der Auswahl, "abbruch" nach ESC
        self.letzte_meldung  = ""
        self.flaeche_merker: dict = {}     # Suchgitter einer großen Fläche (DGM), siehe flaeche.py

        # Steht auf einer Kappe: eigener Auswahlschritt, die gemerkte Kappe (kappe_wahl.py)
        self.kappe_wahl = KappenWahl("Geländer")


    @mit_meldung
    def start_input(self):
        """Beim Ändern sind die Punkte schon gespeichert – dann keine Eingabe"""

        self.aktiv_merken()

        if self.beim_aendern():
            self.laenge_anzeigen()
            self.pruefung_zeigen()
            return

        self.pruefung_zeigen()
        self.eingabe_starten()


    def eingabe_starten(self):
        """Den Eingabeschritt der gewählten Eingabeart anlegen (Allplan startet ihn)"""

        art = self.build_ele.Eingabe.value
        self.build_ele.EingabeLaeuft.value = 1
        # Ein neues Geländer: Messtoleranz und die Gel-5-Drehung gelten (ältere behalten ihren Stand)
        self.build_ele.MesstolAktiv.value = 1
        self.build_ele.Gel5Halb.value = 1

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


    def standlinie_roh(self) -> list[Vek]:
        """Die Standlinie, wie sie gespeichert ist (2D gehoben, gedreht) – ohne die Höhen einer Kappe"""
        return wirksam(self.build_ele, gespeichert(self.build_ele))


    def standlinie(self) -> list[Vek]:
        """Die Standlinie, auf der gebaut wird: steht das Geländer auf einer Kappe, mit OK Kappe als Höhe"""
        return self.auf_kappe(self.standlinie_roh())[0]


    def auf_kappe(self, punkte: list[Vek]) -> tuple[list[Vek], object, dict | None, str]:
        """(Punkte, Kappe, Info, Grund): die Linie mit den Höhen der gewählten Kappe (aufkappe.auflegen). Ohne
        Kappe – oder wenn sie nicht taugt – bleibt die Linie. Grund "geloescht": die Kappe gibt es nicht mehr.
        Scheitert das Auflegen, wird die Kappe KappeOhne mit dem Grund: gebaut wird mit den Höhen der Linie."""
        kappe, grund = self.kappe_wahl.kappe(self.build_ele)
        if kappe is None or getattr(kappe, "grund", "") or len(punkte) < 2:
            return punkte, kappe, None, grund
        try:
            neu, info = auflegen(punkte, bool(self.build_ele.Glatt.value), kappe)
        except Exception as f:                           # noqa: BLE001 – die Kappe darf nie das Bauen verhindern
            return punkte, KappeOhne(f"Die Höhe auf der Kappe ging nicht ({type(f).__name__}: {f})."), None, grund
        return neu, kappe, info, grund


    def bahnlaenge(self) -> float:
        b, _ = bahn_oder_grund(self.standlinie(), bool(self.build_ele.Glatt.value), toleranz(self.build_ele))
        return float(b["laenge"]) if b else 0.0


    def laenge_anzeigen(self):
        self.build_ele.Laenge.value = self.bahnlaenge()


    def pruefung_zeigen(self):
        """Die Prüfung oben in der Palette nach jeder Änderung: rote und gelbe Meldungen wie
        in Gely, dazu das Ausdünnen einer Polylinie. Ohne Linie bleibt sie leer. Die Prüfung
        darf das Bauen nie verhindern: scheitert sie, steht das dort."""

        be = self.build_ele
        liste = None
        kappe = info = None
        punkte, kappe, info, kappe_grund = self.auf_kappe(self.standlinie_roh())
        if len(punkte) >= 2:
            try:
                liste = pruef_liste(be, punkte, bool(be.Glatt.value))
                if kappe is not None:
                    liste = kappe_pruef(kappe, info) + liste
                elif kappe_grund:
                    # Die gewählte Kappe ist gelöscht: gelb, bis „entfernen“ oder eine neue Kappe
                    st, titel, text, _, _ = geloescht_meldung()
                    liste = [{"art": "hinweis", "kopf": titel, "text": text}] + liste
            except Exception as f:                       # noqa: BLE001 – nie still
                liste = [{"art": "hinweis", "kopf": "Prüfung gescheitert",
                          "text": f"Ein Fehler im Skript hat die Prüfung abgebrochen ({type(f).__name__}: {f}). "
                                  f"Gebaut wird trotzdem."}]
        werte = palette_werte(liste, kappe is not None or bool(kappe_grund))
        werte.update(info_zeilen(kappe, info))
        for feld, wert in werte.items():
            # Ein Geländer aus der Zeit vor der Kappe hat die Zeilen der Kappe nicht
            if getattr(be, feld, None) is not None and getattr(be, feld).value != wert:
                getattr(be, feld).value = wert


    @mit_meldung
    def start_next_input(self):
        """Eingabe fertig: Punkte holen, prüfen, speichern. Taugen sie nicht,
        sagt eine Meldung warum, und dieselbe Eingabe beginnt neu."""

        if self.flaeche_wahl:
            return self.flaeche_uebernehmen()

        if self.kappe_wahl.laeuft:
            return self.kappe_uebernehmen()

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
        _, grund = bahn_oder_grund(wirksam(self.build_ele, punkte), glatt, toleranz(self.build_ele))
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

        self.pruefung_zeigen()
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

        if name in ("Umkehren", "Hoehe2D", "Messtoleranz"):
            # Wer die Messtoleranz anfasst, will sie: ab jetzt wirkt sie auch an einem älteren Geländer
            if name == "Messtoleranz":
                be.MesstolAktiv.value = 1
            self.laenge_anzeigen()
            self.pruefung_zeigen()
            return True

        neu = umschalten(name, _werte(be), int(be.WerkAktiv.value), int(be.TypAktiv.value),
                         self.bahnlaenge())

        _schreiben(be, neu)

        self.aktiv_merken()
        self.pruefung_zeigen()

        # Die Zeilen der Prüfung können sich geändert haben: Palette neu zeichnen
        return True


    def laenge_setzen(self) -> bool:
        """Eine neue Länge verschiebt das Ende der Standlinie: länger in
        Richtung des letzten Abschnitts, kürzer entlang der Linie zurück"""

        be     = self.build_ele
        wert   = float(be.Laenge.value)
        # Gespeichert wird die Linie ohne die Höhen einer Kappe; die Länge zählt, wie gebaut wird
        punkte = self.standlinie_roh()
        glatt  = bool(be.Glatt.value)
        alt    = self.bahnlaenge()

        # Nicht kürzer als beide Randabstände plus 1 mm – sonst verschwände das
        # Geländer, und die Linie ginge verloren. Dann bleibt die alte Länge.
        if alt <= 0 or wert <= be.RandAnfang.value + be.RandEnde.value + 1:
            be.Laenge.value = alt
            return True

        # Mit Messtoleranz zählt die Länge der ausgedünnten Linie: das Ende wandert, bis sie
        # stimmt (höchstens ein paar Schritte, die Abweichung ist klein)
        tol = toleranz(be)
        delta = wert - alt
        for _ in range(8):
            neu = bereinigt(laenge_aendern(punkte, delta))
            b, grund = bahn_oder_grund(self.auf_kappe(neu)[0], glatt, tol)
            if grund:
                be.Laenge.value = alt
                return True
            fehlt = wert - float(b["laenge"])
            if abs(fehlt) < 1e-3:
                break
            delta += fehlt

        speichern(be, zurueck(be, neu), glatt, bool(be.Ist2D.value))
        self.laenge_anzeigen()
        self.pruefung_zeigen()

        return True


    # -----------------------------------------------------------------------
    # Fläche für das Mörtelbett (nur Gel 14): Knöpfe „anklicken“ / „entfernen“
    # -----------------------------------------------------------------------

    @mit_meldung
    def on_control_event(self, event_id: int) -> bool:
        """Knopf in der Palette. Gibt True zurück, wenn die Palette neu gezeichnet werden muss."""

        if event_id == FLAECHE_WAEHLEN:
            self.kappe_wahl.laeuft = ""
            self.flaeche_waehlen()
            return False

        if event_id == KAPPE_WAEHLEN:
            self.flaeche_wahl = ""
            text = self.kappe_wahl.starten(self)
            if text:
                AllplanUtil.ShowMessageBox(text, AllplanUtil.MB_OK)
            return False

        if event_id == KAPPE_ENTFERNEN:
            # Läuft gerade die Auswahl, endet sie – sonst setzte der nächste Klick die Kappe wieder
            if self.kappe_wahl.laeuft:
                self.kappe_wahl.laeuft = ""
                self.script_object_interactor = None
            self.kappe_wahl.setzen(self.build_ele, None)
            self.laenge_anzeigen()
            self.pruefung_zeigen()
            return True

        if event_id == FLAECHE_ENTFERNEN:
            # Läuft gerade die Auswahl, endet sie – sonst setzte der nächste Klick die Fläche wieder
            if self.flaeche_wahl:
                self.flaeche_wahl = ""
                self.script_object_interactor = None
            self.flaeche_setzen(None)
            return True

        return False


    def flaeche_waehlen(self):
        """Auswahlschritt für die Fläche starten (nach der Standlinie, auch beim Ändern)"""

        if ElementGeometryConnection is None:
            AllplanUtil.ShowMessageBox("Geländer: Die Fläche für das Mörtelbett braucht Allplan 2027.",
                                       AllplanUtil.MB_OK)
            return

        self.flaeche_auswahl = SingleElementSelectResult()
        self.flaeche_wahl    = "laeuft"
        self.script_object_interactor = SingleElementSelectInteractor(
            self.flaeche_auswahl, typ_filter(), "Geländer: Fläche für das Mörtelbett anklicken")
        self.script_object_interactor.start_input(self.coord_input)


    def flaeche_uebernehmen(self):
        """Auswahl der Fläche fertig (oder mit ESC abgebrochen): prüfen und merken"""

        wahl, self.flaeche_wahl = self.flaeche_wahl, ""
        self.script_object_interactor = None
        ele = self.flaeche_auswahl.sel_element

        if wahl != "laeuft" or ele is None or ele.IsNull():
            return None

        geo = self.flaeche_auswahl.sel_geo_ele
        if geo is None:
            geo = ele.GetGeometry()

        # Gleich mit dem Suchgitter einer großen Fläche, das execute dann nicht neu baut
        if Flaeche.aus(geo, 0.0, 0.0, self.flaeche_merker, _uuid(ele)) is None:
            AllplanUtil.ShowMessageBox("Geländer: Dieses Element geht nicht als Fläche.\n\n"
                                       "Gesucht ist eine 3D-Fläche oder ein Körper. Ein DGM vorher mit "
                                       "„DGM-Elemente in 3D umwandeln“ umwandeln.", AllplanUtil.MB_OK)
            return None

        self.flaeche_setzen(ele)
        return None


    def kappe_uebernehmen(self):
        """Auswahl der Kappe fertig (oder mit ESC abgebrochen): prüfen, merken, Länge und Prüfung neu"""

        text = self.kappe_wahl.uebernehmen(self)
        if text:
            AllplanUtil.ShowMessageBox(text, AllplanUtil.MB_OK)
        self.laenge_anzeigen()
        self.pruefung_zeigen()
        return None


    def flaeche_setzen(self, ele):
        """Fläche merken (Element) oder entfernen (None)"""

        be = self.build_ele
        be.FlaecheVerbindung.value = ([ElementGeometryConnection(ele, GeometryType.BASE_GEOMETRY)]
                                      if ele is not None and ElementGeometryConnection is not None else [])
        be.FlaecheStatus.value = FLAECHE_STATUS[ele is not None]
        self.letzte_meldung = ""


    def flaeche_geometrie(self) -> tuple:
        """(Geometrie der gewählten Fläche oder None, Gründe für die Meldung).
        Ist sie gewählt, aber ohne Geometrie (Element gelöscht), gilt sie als
        nicht gewählt."""

        be = self.build_ele
        if be.FlaecheStatus.value != FLAECHE_STATUS[1]:
            return None, []

        verbindung = verbindungen(be.FlaecheVerbindung.value)
        geo = getattr(verbindung[0], "geometry", None) if verbindung else None
        # Gelöscht: keine Geometrie mehr oder das Element ist leer (was Allplan dann liefert,
        # ist ungeprüft – beides gilt)
        ele = getattr(verbindung[0], "element", None) if verbindung else None
        try:
            weg = ele is not None and ele.IsNull()
        except Exception:
            weg = False
        if geo is None or weg:
            be.FlaecheVerbindung.value = []
            be.FlaecheStatus.value = FLAECHE_STATUS[0]
            return None, [("geloescht", 0)]

        return geo, []


    def flaeche_kennung(self):
        """UUID des gewählten Elements als Text (für das gemerkte Suchgitter), sonst None"""

        verbindung = verbindungen(self.build_ele.FlaecheVerbindung.value)
        return _uuid(getattr(verbindung[0], "element", None) if verbindung else None)


    def flaeche_melden(self, gruende: list):
        """Kurz melden, was mit der Fläche nicht ging – dieselbe Meldung nur einmal"""

        text = bett_meldung(gruende)
        # Rechnet Allplan das Geländer nur nach (die Fläche hat sich geändert), keine Meldung –
        # sonst käme bei jeder Änderung am Gelände je Geländer eine
        if getattr(self, "is_only_update", False):
            return
        if text and text != self.letzte_meldung:
            AllplanUtil.ShowMessageBox(f"Geländer: {text}", AllplanUtil.MB_OK)
        self.letzte_meldung = text


    @mit_meldung
    def on_cancel_function(self) -> OnCancelFunctionResult:
        """ESC: während der Eingabe die Eingabe entscheiden lassen, sonst erzeugen.
        Beim Wählen der Fläche bricht ESC nur die Auswahl ab."""

        if self.flaeche_wahl:
            self.flaeche_wahl = "abbruch"
            return OnCancelFunctionResult.CONTINUE_INPUT

        if self.kappe_wahl.laeuft:
            self.kappe_wahl.laeuft = "abbruch"
            return OnCancelFunctionResult.CONTINUE_INPUT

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

        # Steht das Geländer auf einer Kappe, kommen die Höhen von dort; ist sie gelöscht, einmal gemeldet
        status = self.kappe_wahl.status(self.build_ele)
        punkte, _, _, kappe_grund = self.auf_kappe(self.standlinie_roh())
        self.kappe_wahl.melden(self, kappe_grund, lambda text: AllplanUtil.ShowMessageBox(text, AllplanUtil.MB_OK))
        if self.kappe_wahl.status(self.build_ele) != status:
            self.pruefung_zeigen()                # die Kappe ist eben gelöscht: die Prüfung neu, ohne sie
        flaeche_geo, gruende = self.flaeche_geometrie()
        teile  = koerper_liste(self.build_ele, punkte, bool(self.build_ele.Glatt.value), True,
                               flaeche_geo, gruende, self.flaeche_merker, self.flaeche_kennung())
        self.flaeche_melden(gruende)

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
            knoten_id = uuid.uuid5(uuid.NAMESPACE_OID, f"Allpy_Gel3_{name}_{nr}")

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

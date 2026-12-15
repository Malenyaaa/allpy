# Allpy

Parametrische PythonParts für **ALLPLAN 2027** aus dem Ingenieurbau: Bauteile, die auf einer
Linie in ALLPLAN entstehen und sich per Doppelklick wieder ändern lassen. Inoffiziell, nicht von
der ALLPLAN GmbH und nicht mit ihr verbunden.

## Werkzeuge

| PythonPart | Stand | Im Paket | Inhalt |
|---|---|---|---|
| **Geländer** | 1.0 | ja | RiZ-ING Gel 3 bis Gel 7 und DB A-GEL 1 bis A-GEL 6 auf einer beliebigen Linie |
| Lärmschutzwand | 0.x, Vorschau | noch nicht | Wand für Straße und Bahn auf einer Linie, mit Pfosten, Elementen, Sockel und Gründung |
| Treppe | 0.x, Vorschau | noch nicht | Böschungstreppe, Treppe an einer LSW-Tür, Betontreppe, Bahnsteigtreppe, Leiter |
| Kappe | 0.x, Vorschau | nur die Rechnung | Querschnitt einer Richtzeichnung (RiZ-ING Kap) längs einer Linie |

Lärmschutzwand, Treppe und Kappe sind in Arbeit und kommen in einer späteren Version als eigene
Werkzeuge dazu. Die Skripte der Kappe liegen schon bei, weil das Geländer mit „Kappe wählen“
ihre Rechnung benutzt.

## Installieren

Am einfachsten über das Plugin-Paket `Allpy-<Version>.allep`, rechts unter *Releases*. Das Paket ist neu; die Installation
über die `.allep` ist in ALLPLAN noch nicht durchgespielt – geht etwas schief, hilft der Weg
„Ohne Paket“ weiter unten.

1. **Alte Kopien entfernen**, sonst nimmt ALLPLAN womöglich die alte Fassung. Im eigenen
   **Usr**-Ordner und im **Std**-Ordner des Büros (Std hat Vorrang) die Ordner
   `Library\Allpy`, `PythonPartsScripts\AllpyGelaender` und `PythonPartsScripts\AllpyKappe`
   löschen, falls sie von Hand dorthin kopiert wurden. Aus Versionen vor 2.0.0, als die
   PythonParts noch „Gely“ hießen, ebenso `Library\Gely` und `PythonPartsScripts\Gely…`;
   ein installiertes Plugin „Gely“ in ALLPLAN deinstallieren.
2. Die `.allep`-Datei in das offene ALLPLAN-2027-Fenster ziehen und die Installation bestätigen.
   Das Paket installiert in den Usr-Ordner, Adminrechte sind nicht nötig.
3. ALLPLAN neu starten. Oben in der Actionbar steht dann der Aufgabenbereich **Allpy** mit dem
   Werkzeug **Geländer** (englisch *Railing*).

Ein neueres Paket meldet der Installer als Update. Zeigt die Actionbar danach eine geänderte
Anordnung nicht, die Actionbar-Konfiguration zurücksetzen.

**Ohne Paket:** Das Repo ist so aufgebaut wie ein Usr-Ordner. Die Ordner `Library`,
`PythonPartsScripts` und `PythonPartsActionbar` in den eigenen Usr-Ordner kopieren und ALLPLAN
neu starten. Das Geländer steht dann in der Bibliothek im Ordner *Allpy* (aus Usr unter
*Privat*).

**Paket selbst bauen** (Python 3, ohne weitere Pakete):

```
python werkzeug/allep_bauen.py            # schreibt werkzeug/Allpy.allep
python werkzeug/allep_bauen.py --pruefen  # prüft nur
```

Das Skript prüft die Paletten (kein `|` in Werten, Skriptname und Version), die Symbole und dass
jeder Skriptordner, den ein Skript lädt, im Paket ist. Gleicher Inhalt ergibt dieselbe Datei.

## Geländer

Die Linie eingeben, Werte in der Palette, ESC.

- **Eingabe:** Linie zeichnen, Polylinie zeichnen (an jeder Ecke steht ein Pfosten) oder ein
  Element anklicken: Linie, Polylinie, Bogen, Kreis oder Spline, 2D oder 3D. Bögen und Splines
  werden alle 0,25 m abgetastet; ein 2D-Element liegt auf Höhe 0 und wird über „Höhe der Linie“
  gehoben. „Richtung umkehren“ setzt das Geländer auf die andere Seite der Linie. Eine
  Polylinie aus einem Aufmaß wird mit einer Messtoleranz (Vorgabe 15 mm) ausgedünnt, damit nicht
  jeder Messpunkt eine Ecke mit Pfosten wird.
- **Typen:** RiZ-ING Gel 3 bis 7 und DB A-GEL 1 bis 6, mit allen Teilen: Pfosten, Holme,
  Handlauf (auch HA 85), Füllstäbe, Gitterrahmen mit Schrauben, Geländerohr, Eckbögen von Gel 7,
  Verankerung, Ausfachung (A-GEL 1) und bis zu sechs Sonderfelder.
- **Palette:** Gesamtlänge *L* (ein neuer Wert verschiebt das Ende), *h*, Absturzhöhe (DB),
  e₁, e₂, Teilung aus *L* oder mit vorgegebener Feldzahl, Holme und Handlauf, Füllstabbreite,
  Rahmenunterkante, Rohrmaße und Eckradien, Geländerohr je Ende, Verankerung mit Mörtelfuge,
  Sonderfelder. Ein anderer Typ setzt seine Vorgaben ein.
- **Prüfung:** Oben in der Palette stehen die roten und gelben Meldungen zu Eckradius und
  Mindestradius (Gel 7), Ausfachung (A-GEL 1) und Ausdünnen der Polylinie. Die übrigen
  Prüfungen von Gely (siehe unten) macht das PythonPart nicht; gebaut wird, was eingetragen ist.
- **Ecken:** Holme außen gerade an der Pfostenachse, innen auf Gehrung; der Handlauf läuft auf
  Gehrung durch, bei Gel 5 auch die Holme. Eckpfosten stehen so gedreht, dass beide Holme auf
  eine Fläche treffen.
- **Fläche für das Mörtelbett** (Verankerung Gel 14): eine 3D-Fläche oder einen Körper anklicken,
  etwa Gelände oder Kappe; das Mörtelbett reicht dann mit seinen 45°-Flanken bis auf diese Fläche.
- **Auf der Kappe:** „Kappe wählen“ setzt die Pfostenfüße auf die Oberseite einer Kappe aus dem
  PythonPart Kappe. Das setzt eine solche Kappe in der Zeichnung voraus; die Kappe selbst ist
  noch nicht im Paket.
- **Ändern:** Doppelklick öffnet die Palette wieder und baut aus den gespeicherten Punkten neu.
- Taugt eine Linie nicht (lotrecht, steiler als 100 %), sagt eine Meldung warum. Bricht das
  Skript mit einem Fehler ab, erscheint der Fehlertext als ALLPLAN-Meldung.

**In ALLPLAN geprüft:** Gel 3 und das Anklicken von Elementen (auch 3D-Splines).
**Noch nicht in ALLPLAN geprüft:** die übrigen Typen, die Rohrbögen, die Ecken (Innengehrung,
gedrehter Eckpfosten), Verschieben mit anschließendem Doppelklick, die Fläche für das
Mörtelbett, „Kappe wählen“ und die Prüfzeilen. Rückmeldungen dazu bitte als Issue.

## Woher die Regeln kommen

Die PythonParts rechnen wie das Web-Werkzeug **Gely** (https://malenyaaa.github.io/gely/), aus
dem ihre Regeln stammen: dieselben Typdaten, Vorgaben und Meldungen, Bauteil für Bauteil und
Körper für Körper dagegen geprüft. Gely wird für Allpy nicht gebraucht; es ist nur der Ort, an dem
die Regeln entstehen und wo es mehr Prüfungen gibt.

## Hinweis zu Version 2.0.0

Bis 1.0.0 hießen die PythonParts „Gely“ (`Library\Gely`, `PythonPartsScripts\GelyGelaender`).
Seit 2.0.0 heißen Bibliotheksordner, Skriptordner und Plugin **Allpy**. Ein Geländer, das mit 1.0.0
gesetzt wurde, merkt sich das alte Skript und lässt sich nach dem Umstieg per Doppelklick nicht
mehr ändern; es bleibt als Körper in der Zeichnung stehen. Zum Ändern neu setzen.

## Keine Gewähr

Die PythonParts zeichnen nach den genannten Richtzeichnungen und Richtlinien. Sie ersetzen
weder die Statik noch die Prüfung der Planung. Jedes Maß vor der Verwendung prüfen.

## Lizenz

Ab 2.0.0 **PolyForm Noncommercial License 1.0.0**, siehe [LICENSE](LICENSE) und [NOTICE](NOTICE): nicht kommerzielle Nutzung (privat, Lernen, Forschung sowie gemeinnützige, Bildungs-, Forschungs- und Behördeneinrichtungen) ist frei; **kommerzielle Nutzung – auch in Firmen und Ingenieurbüros – nur mit Erlaubnis des Autors** (Anfrage über GitHub). Version 1.0.0 bleibt unter der Apache License 2.0. ALLPLAN ist eine Marke der
ALLPLAN GmbH; Allpy steht in keiner Verbindung zu ihr.

# Allpy

Parametrische PythonParts für **ALLPLAN 2027** aus dem Ingenieurbau, gerechnet wie
[Gely](https://malenyaaa.github.io/gely/). Inoffiziell, nicht von der ALLPLAN GmbH.

| PythonPart | Stand | Inhalt |
|---|---|---|
| **Gely Geländer** | 1.0 | RiZ-ING Gel 3 bis Gel 7 und DB A-GEL 1 bis A-GEL 6 auf einer beliebigen Linie |

## Einrichten

1. Den Release als Zip herunterladen (rechts unter *Releases*) oder dieses Repo klonen.
2. Die beiden Ordner `Library` und `PythonPartsScripts` in den eigenen **Usr**-Ordner von
   ALLPLAN kopieren (für alle Nutzer im Büro in den **Std**-Ordner). Meist liegt er unter
   `Nemetschek\ALLPLAN\2027\Usr\<Benutzer>` in den eigenen Dokumenten. Vorhandene Ordner gleichen
   Namens werden ergänzt, nichts anderes wird überschrieben.
3. ALLPLAN neu starten. Das Geländer steht danach in der Bibliothek im Ordner *Gely*, aus Usr
   unter *Privat*, aus Std unter *Büro*.

## Gely Geländer

Die Linie eingeben, Werte in der Palette, ESC.

- **Eingabe:** Linie zeichnen, Polylinie zeichnen (an jeder Ecke steht ein Pfosten,
  außer die Ecke liegt näher als eine Pfostenbreite am Ende oder an der vorigen Ecke) oder ein
  Element anklicken: Linie, Polylinie, Bogen, Kreis oder Spline, 2D oder 3D. Bögen und Splines
  werden alle 0,25 m abgetastet; ein 2D-Element liegt auf Höhe 0 und wird über „Höhe der Linie“
  gehoben. „Richtung umkehren“ setzt das Geländer auf die andere Seite der Linie.
- **Typen:** RiZ-ING Gel 3 bis 7 und DB A-GEL 1 bis 6, mit allen Teilen: Pfosten, Holme,
  Handlauf (auch HA 85), Füllstäbe, Gitterrahmen mit Schrauben, Geländerohr, Eckbögen von Gel 7,
  Verankerung und bis zu sechs Sonderfelder.
- **Palette:** Gesamtlänge *L* (ein neuer Wert verschiebt das Ende), *h*, Absturzhöhe (DB),
  e₁, e₂, Teilung aus *L* oder mit vorgegebener Feldzahl, Holme und Handlauf, Füllstabbreite,
  Rahmenunterkante, Rohrmaße und Eckradien, Geländerohr je Ende, Verankerung mit Mörtelfuge,
  Sonderfelder. Ein anderer Typ setzt seine Vorgaben ein.
- **Ecken:** Holme außen gerade an der Pfostenachse, innen auf Gehrung; der Handlauf läuft auf
  Gehrung durch, bei Gel 5 auch die Holme. Eckpfosten stehen so gedreht, dass beide Holme auf
  eine Fläche treffen.
- **Ändern:** Doppelklick öffnet die Palette wieder und baut aus den gespeicherten Punkten neu.
- Taugt eine Linie nicht (lotrecht, steiler als 100 %), sagt eine Meldung warum. Passt
  ein Palettenwert nicht (etwa e₁ + e₂ ≥ *L*), bleibt nur die Linie stehen; ein zu kleines *L*
  wird zurückgesetzt. Bricht das Skript mit einem Fehler ab, erscheint der Fehlertext als
  ALLPLAN-Meldung.

Die Rechnung ist dieselbe wie in Gely und wird Bauteil für Bauteil und Körper für Körper
gegen Gely geprüft. Prüfungen wie in Gely (gelb/rot mit Fundstelle) gibt es im PythonPart
nicht: gebaut wird, was eingetragen ist.

**In ALLPLAN geprüft:** Gel 3, das Anklicken von Elementen (auch 3D-Splines).
**Noch nicht in ALLPLAN angesehen:** die übrigen Typen, die Rohrbögen, die Ecken
(Innengehrung, gedrehter Eckpfosten) und Verschieben mit anschließendem Doppelklick.
Rückmeldungen dazu bitte als Issue.

## Keine Gewähr

Die PythonParts zeichnen nach den genannten Richtzeichnungen und Richtlinien. Sie ersetzen
weder die Statik noch die Prüfung der Planung. Jedes Maß vor der Verwendung prüfen.

## Lizenz

Apache License 2.0, siehe [LICENSE](LICENSE) und [NOTICE](NOTICE). ALLPLAN ist eine Marke der
ALLPLAN GmbH; Allpy steht in keiner Verbindung zu ihr.

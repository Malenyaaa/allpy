"""Baut das Allplan-Plugin-Paket Allpy.allep aus den Quelldateien.

Aufruf:  python -I -B allep_bauen.py          schreibt Allpy.allep neben dieses Skript
         python -I -B allep_bauen.py --pruefen   prueft nur, schreibt nichts

Das Paket ist ein ZIP mit install-config.yml im Wurzelordner und den Ordnern, wie sie in
Allplans Usr liegen (Library, PythonPartsScripts, PythonPartsActionbar). Ziel ist USR, damit
keine Adminrechte noetig sind. Allplan legt beim Installieren oben in der Actionbar den
Aufgabenbereich "Allpy" an.

Das Skript laeuft an zwei Stellen, ohne Aenderung:
- in der Entwicklung (konzepte/pythonpart/plugin/): Quellen eine Ebene hoeher, Symbole in symbole/;
- im Repo Allpy (werkzeug/): Quellen im Wurzelordner, Symbole schon dort, wo sie im Paket
  liegen (PythonPartsActionbar/Allpy).

Ein Werkzeug dazunehmen: Eintrag in WERKZEUGE ergaenzen, Symbole mit symbole_erzeugen.py
erzeugen, VERSION erhoehen. UUID nie aendern: gleiche UUID heisst beim Installieren "Update".
(Bis 1.0.0 hiess das Plugin "Gely" mit eigener UUID; Allpy ist fuer Allplan ein neues Plugin.)
"""
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
QUELLE = HIER.parent                      # konzepte/pythonpart bzw. Wurzel des Repos Allpy
SYMBOLE = HIER / "symbole"                # Entwicklung
if not SYMBOLE.is_dir():                  # Repo Allpy: Symbole liegen wie im Paket
    SYMBOLE = QUELLE / "PythonPartsActionbar" / "Allpy"
ZIEL = HIER / "Allpy.allep"

# ------------------------------------------------------------------ Kopfdaten des Plugins
NAME = "Allpy"
UUID = "7bfaeeab-4784-4842-9722-d33dccb5465f"     # einmal erzeugt, nie aendern
VERSION = "2.0.0"                                 # semver; steigt, sobald ein PythonPart steigt
DEVELOPER = "Malenya"
SPRACHE = "en"                                    # zweibuchstabig (ISO 639-1) laut Doku
MIN_ALLPLAN = 2027
BEREICH = {"en": "Allpy", "de": "Allpy"}          # Aufgabenbereich in der Actionbar
ORDNER_LIB = "Library/Allpy"                      # Bibliotheksordner der .pyp
ORDNER_SYM = "PythonPartsActionbar/Allpy"         # Symbole

# ------------------------------------------------------------------ Werkzeuge
# id        intern, nur fuer das Layout
# teil      Dateiname ohne Endung: Library/Allpy/<teil>.pyp und .png, Symbole <teil>_24/_128(_dark).png
# skripte   Ordner unter PythonPartsScripts, den die .pyp in <Script><Name> nennt
# pyp       Version in <Script><Version>; weicht die .pyp ab, bricht der Bau ab (VERSION erhoehen!)
# name      Anzeigename je Sprache
WERKZEUGE = [
    {"id": "Gelaender", "teil": "Gelaender", "skripte": "AllpyGelaender", "pyp": "1.0",
     "name": {"en": "Railing", "de": "Geländer"}},
    # {"id": "LSW", "teil": "Laermschutzwand", "skripte": "AllpyLSW", "pyp": "0.1",
    #  "name": {"en": "Noise barrier", "de": "Lärmschutzwand"}},
    # {"id": "Treppe", "teil": "Treppe", "skripte": "AllpyTreppe", "pyp": "0.1",
    #  "name": {"en": "Stairs", "de": "Treppe"}},
    # {"id": "Kappe", "teil": "Kappe", "skripte": "AllpyKappe", "pyp": "0.1",
    #  "name": {"en": "Bridge cap", "de": "Kappe"}},
]
# Reihenfolge in der Actionbar; "****" = sichtbarer Trenner, "----" = Flyout-Grenze
LAYOUT = [w["id"] for w in WERKZEUGE]

# Skriptordner ohne eigenes Werkzeug, die ein Werkzeug zur Laufzeit laedt (ganzer Ordner, ohne .pyp).
# AllpyKappe: das Gelaender rechnet "Kappe waehlen" mit der Kappe (aufkappe.py).
# Wird ein Ordner spaeter selbst Werkzeug, kommt er trotzdem nur einmal ins Paket.
MITLIEFERN = ["AllpyKappe"]

WEGLASSEN_ORDNER = {"__pycache__"}
WEGLASSEN_DATEI = {"thumbs.db", "desktop.ini"}
WEGLASSEN_ENDUNG = {".pyc", ".pyo"}

# Was nicht ins Paket darf (geht weiter): Laufwerks- und Netzpfade
SPERRE = [r"\b[A-Za-z]:[\\/]", r"\\\\[A-Za-z0-9_.-]+\\"]


class Fehler(Exception):
    pass


# ------------------------------------------------------------------ install-config.yml
def config():
    tools = []
    for w in WERKZEUGE:
        t = w["teil"]
        tools.append({
            "id": w["id"],
            "pyp": win("%s/%s.pyp" % (ORDNER_LIB, t)),
            "display-name": dict(w["name"]),
            "icons": {"small": win("%s/%s_24.png" % (ORDNER_SYM, t)),
                      "large": win("%s/%s_128.png" % (ORDNER_SYM, t))},
        })
    return {
        "plugin": {"name": NAME, "UUID": UUID, "version": VERSION, "developer": DEVELOPER,
                   "default-language": SPRACHE, "min-allplan-version": MIN_ALLPLAN},
        "installation": {"target-location": "USR"},
        "tools": tools,
        "task-area": {"display-name": dict(BEREICH), "layout": list(LAYOUT)},
    }


def win(p):
    return p.replace("/", "\\")


_PLAIN = re.compile(r"^[A-Za-z0-9ÄÖÜäöüß_.\\/ ()-]+$")


def skalar(v):
    if isinstance(v, int):
        return str(v)
    s = str(v)
    if _PLAIN.match(s) and not s.startswith(("-", " ")) and not s.endswith(" ") \
            and s.lower() not in ("true", "false", "yes", "no", "on", "off", "null", "~"):
        return s
    return "'" + s.replace("'", "''") + "'"


def yaml(d):
    """Kleiner Schreiber fuer genau diese Form: Abschnitte, Listen von Abbildungen, Skalare."""
    z = []

    def abb(m, ein):
        for k, v in m.items():
            if isinstance(v, dict):
                z.append(f"{ein}{k}:"); abb(v, ein + "  ")
            elif isinstance(v, list):
                z.append(f"{ein}{k}:"); liste(v, ein + "  ")
            else:
                z.append(f"{ein}{k}: {skalar(v)}")

    def liste(l, ein):
        for e in l:
            if isinstance(e, dict):
                erst = True
                for k, v in e.items():
                    vor = ein + ("- " if erst else "  ")
                    erst = False
                    if isinstance(v, dict):
                        z.append(f"{vor}{k}:"); abb(v, ein + "    ")
                    else:
                        z.append(f"{vor}{k}: {skalar(v)}")
            else:
                z.append("%s- %s" % (ein, skalar(e)))

    for i, (k, v) in enumerate(d.items()):
        if i:
            z.append("")
        z.append("%s:" % k)
        (abb if isinstance(v, dict) else liste)(v, "  ")
    return "\r\n".join(z) + "\r\n"


def yaml_lesen(text):
    """Liest die Form zurueck, die yaml() schreibt (Pruefung, dass die Datei so gemeint ist)."""
    zeilen = [(len(l) - len(l.lstrip(" ")), l.strip()) for l in text.splitlines() if l.strip()]
    for ein, l in zeilen:
        if "\t" in l or ein % 2:
            raise Fehler("YAML: Einrueckung %r" % l)

    def wert(s):
        if s.startswith("'"):
            if not s.endswith("'") or len(s) < 2:
                raise Fehler("YAML: Anfuehrung %r" % s)
            return s[1:-1].replace("''", "'")
        if s.startswith(('"', "*", "&", "!", "|", ">", "%", "@", "`", "{", "[")) or ": " in s or " #" in s:
            raise Fehler("YAML: unsicherer Wert %r" % s)
        return int(s) if s.isdigit() else s

    pos = 0

    def block(ein):
        nonlocal pos
        if pos < len(zeilen) and zeilen[pos][1].startswith("- "):
            out = []
            while pos < len(zeilen) and zeilen[pos][0] == ein and zeilen[pos][1].startswith("- "):
                rest = zeilen[pos][1][2:]
                if ":" in rest and not rest.startswith("'"):
                    zeilen[pos] = (ein + 2, rest)
                    out.append(abb(ein + 2))
                else:
                    out.append(wert(rest)); pos += 1
            return out
        return abb(ein)

    def abb(ein):
        nonlocal pos
        out = {}
        while pos < len(zeilen) and zeilen[pos][0] == ein and not zeilen[pos][1].startswith("- "):
            k, _, v = zeilen[pos][1].partition(":")
            if k in out:
                raise Fehler("YAML: Schluessel doppelt %r" % k)
            pos += 1
            if v.strip():
                out[k] = wert(v.strip())
            else:
                if pos >= len(zeilen) or zeilen[pos][0] <= ein:
                    raise Fehler("YAML: leerer Abschnitt %r" % k)
                out[k] = block(zeilen[pos][0])
        return out

    d = abb(0)
    if pos != len(zeilen):
        raise Fehler("YAML: Rest ab %r" % (zeilen[pos][1],))
    return d


def config_pruefen(c):
    """Pflichtfelder laut Doku (Plugin, Installation, Tools, Task area)."""
    p = c.get("plugin", {})
    for k in ("name", "UUID", "version", "developer", "default-language", "min-allplan-version"):
        if k not in p:
            raise Fehler("install-config: plugin.%s fehlt" % k)
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", p["UUID"]):
        raise Fehler("install-config: UUID ungueltig")
    if not re.fullmatch(r"\d+\.\d+\.\d+", p["version"]):
        raise Fehler("install-config: version ist kein semver")
    if not re.fullmatch(r"[a-z]{2}", p["default-language"]):
        raise Fehler("install-config: default-language nicht zweibuchstabig")
    if c.get("installation", {}).get("target-location") != "USR":
        raise Fehler("install-config: target-location muss USR sein")
    ids = set()
    for t in c.get("tools", []):
        for k in ("id", "pyp", "display-name", "icons"):
            if k not in t:
                raise Fehler("install-config: tools.%s fehlt" % k)
        if p["default-language"] not in t["display-name"]:
            raise Fehler("install-config: Name in der Standardsprache fehlt bei %s" % t["id"])
        if set(t["icons"]) != {"small", "large"}:
            raise Fehler("install-config: icons braucht small und large")
        if t["id"] in ids:
            raise Fehler("install-config: id doppelt %s" % t["id"])
        ids.add(t["id"])
    ta = c.get("task-area", {})
    if p["default-language"] not in ta.get("display-name", {}):
        raise Fehler("install-config: task-area ohne Name in der Standardsprache")
    for e in ta.get("layout", []):
        if e not in ids and e not in ("****", "----"):
            raise Fehler("install-config: layout nennt unbekanntes Werkzeug %s" % e)


# ------------------------------------------------------------------ Dateien sammeln
def png_groesse(daten):
    if daten[:8] != b"\x89PNG\r\n\x1a\n" or daten[12:16] != b"IHDR":
        raise Fehler("kein PNG")
    return struct.unpack(">II", daten[16:24])


def pyp_pruefen(pfad, w, inhalt):
    roh = pfad.read_bytes()
    if b"xs:schema" in roh:
        raise Fehler("%s: xs:schema-Rahmen (Allplan 2027 stuerzt ab)" % pfad.name)
    wurzel = ET.fromstring(roh)
    if wurzel.tag != "Element":
        raise Fehler("%s: Wurzel ist <%s>, nicht <Element>" % (pfad.name, wurzel.tag))
    for v in wurzel.iter("Value"):
        if v.text and "|" in v.text:
            raise Fehler("%s: '|' in <Value> (Allplan stuerzt ab): %r" % (pfad.name, v.text[:60]))
    name = wurzel.findtext("Script/Name") or ""
    version = wurzel.findtext("Script/Version") or ""
    if version != w["pyp"]:
        raise Fehler("%s: Version %s, in WERKZEUGE steht %s - VERSION des Plugins erhoehen und nachtragen"
                     % (pfad.name, version, w["pyp"]))
    # <Script><Name> ist relativ zu PythonPartsScripts; "X.py" laedt X.py oder das Paket X/
    modul = name.replace("\\", "/")
    modul = modul[:-3] if modul.endswith(".py") else modul
    kandidaten = ["PythonPartsScripts/%s.py" % modul, "PythonPartsScripts/%s/__init__.py" % modul]
    if not any(k in inhalt for k in kandidaten):
        raise Fehler("%s: <Script><Name> %s nicht im Paket (%s)" % (pfad.name, name, " oder ".join(kandidaten)))
    if not modul.split("/")[0] == w["skripte"]:
        raise Fehler("%s: <Script><Name> %s zeigt nicht auf %s" % (pfad.name, name, w["skripte"]))
    return name, version


def sammeln():
    """{Pfad im Paket: Quelldatei}"""
    inhalt = {}
    for w in WERKZEUGE:
        t = w["teil"]
        for end in (".pyp", ".png"):
            q = QUELLE / "Library" / "Allpy" / (t + end)
            if not q.is_file():
                raise Fehler("fehlt: %s" % q.relative_to(QUELLE))
            inhalt[f"{ORDNER_LIB}/{t}{end}"] = q
        for groesse in (24, 128):
            for suf in ("", "_dark"):
                q = SYMBOLE / f"{t}_{groesse}{suf}.png"
                if not q.is_file():
                    if suf:
                        continue          # dunkle Variante ist empfohlen, nicht Pflicht
                    raise Fehler("fehlt: symbole/%s (symbole_erzeugen.py laufen lassen)" % q.name)
                if png_groesse(q.read_bytes()) != (groesse, groesse):
                    raise Fehler("%s ist nicht %d x %d" % (q.name, groesse, groesse))
                inhalt["%s/%s" % (ORDNER_SYM, q.name)] = q
    for o in skriptordner():
        basis = QUELLE / "PythonPartsScripts" / o
        if not (basis / "__init__.py").is_file():
            raise Fehler("fehlt: PythonPartsScripts/%s/__init__.py" % o)
        for q in sorted(basis.rglob("*")):
            rel = q.relative_to(basis)
            if not q.is_file() or WEGLASSEN_ORDNER & set(rel.parts) \
                    or q.name.lower() in WEGLASSEN_DATEI or q.suffix.lower() in WEGLASSEN_ENDUNG:
                continue
            inhalt["PythonPartsScripts/%s/%s" % (o, rel.as_posix())] = q
    for w in WERKZEUGE:
        pyp_pruefen(QUELLE / "Library" / "Allpy" / (w["teil"] + ".pyp"), w, inhalt)
    nachbarn_pruefen(inhalt)
    return inhalt


def skriptordner():
    """Ordner der Werkzeuge, dann die mitgelieferten; jeder nur einmal"""
    out = []
    for o in [w["skripte"] for w in WERKZEUGE] + MITLIEFERN:
        if o not in out:
            out.append(o)
    return out


# Ein Skript laedt einen Nachbarordner ueber dessen Namen als Zeichenkette, etwa
# os.path.join(dirname(dirname(__file__)), "AllpyKappe") oder parents[2] / "AllpyGelaender" / ...
_NACHBAR = re.compile(r"""["']([A-Za-z_][A-Za-z0-9_]*)["']""")


def nachbarn_pruefen(inhalt):
    """Jeder Ordner unter PythonPartsScripts, den ein Skript im Paket mit Namen nennt, muss mit hinein."""
    vorhanden = {p.name for p in (QUELLE / "PythonPartsScripts").iterdir() if p.is_dir()}
    im_paket = {n.split("/")[1] for n in inhalt if n.startswith("PythonPartsScripts/")}
    for n in sorted(inhalt):
        if not (n.startswith("PythonPartsScripts/") and n.endswith(".py")):
            continue
        text = inhalt[n].read_text(encoding="utf-8")
        for m in _NACHBAR.finditer(text):
            o = m.group(1)
            if o in vorhanden and o not in im_paket:
                zeile = text.count("\n", 0, m.start()) + 1
                raise Fehler("%s:%d laedt den Ordner %s, der nicht im Paket ist (MITLIEFERN ergaenzen)"
                             % (n, zeile, o))


def sperre_pruefen(name, daten):
    try:
        text = daten.decode("utf-8")
    except UnicodeDecodeError:
        return
    for m in SPERRE:
        if re.search(m, text, re.IGNORECASE):
            raise Fehler("%s: gesperrtes Muster %s" % (name, m))


# ------------------------------------------------------------------ ZIP schreiben
DATUM = (2026, 1, 1, 0, 0, 0)            # fest, damit gleicher Inhalt gleiche Datei gibt


def schreiben(inhalt, text):
    ordner = set()
    for n in inhalt:
        teile = n.split("/")[:-1]
        for i in range(1, len(teile) + 1):
            ordner.add("/".join(teile[:i]) + "/")
    tmp = ZIEL.with_name(ZIEL.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        zi = zipfile.ZipInfo("install-config.yml", DATUM)
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o100666 << 16
        z.writestr(zi, text.encode("utf-8"))
        eintraege = sorted(list(ordner) + list(inhalt), key=lambda n: n.rstrip("/").lower().split("/"))
        for n in eintraege:
            zi = zipfile.ZipInfo(n, DATUM)
            if n.endswith("/"):
                zi.compress_type = zipfile.ZIP_STORED
                zi.external_attr = (0o40777 << 16) | 0x10
                z.writestr(zi, b"")
            else:
                zi.compress_type = zipfile.ZIP_DEFLATED
                zi.external_attr = 0o100666 << 16
                z.writestr(zi, inhalt[n].read_bytes())
    tmp.replace(ZIEL)


def main():
    nur_pruefen = "--pruefen" in sys.argv[1:]
    try:
        inhalt = sammeln()
        c = config()
        config_pruefen(c)
        text = yaml(c)
        if yaml_lesen(text) != c:
            raise Fehler("install-config: Rueckgelesen anders als geschrieben")
        for n, q in inhalt.items():
            sperre_pruefen(n, q.read_bytes())
        for t in c["tools"]:
            for p in (t["pyp"], t["icons"]["small"], t["icons"]["large"]):
                if p.replace("\\", "/") not in inhalt:
                    raise Fehler("install-config nennt %s, liegt nicht im Paket" % p)
    except Fehler as e:
        print("FEHLER:", e)
        return 1
    print(text, end="")
    print("%d Dateien, Werkzeuge: %s, Skriptordner: %s"
          % (len(inhalt), ", ".join(w["id"] for w in WERKZEUGE), ", ".join(skriptordner())))
    if nur_pruefen:
        return 0
    schreiben(inhalt, text)
    print("geschrieben: %s (%d Bytes)" % (ZIEL.name, ZIEL.stat().st_size))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

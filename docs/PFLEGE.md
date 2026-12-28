# Inhalte pflegen

Für alles hier reichen ein Texteditor und drei Befehle. Programmierkenntnisse sind nicht nötig.

> **Wichtig:** Nie in `web/` oder `dist/` ändern. Diese Ordner werden bei jedem Lauf neu erzeugt.
> Jede Datei dort beginnt mit dem Hinweis, aus welcher Quelle sie stammt.

## Wo steht was?

| Ich möchte … | Datei |
|---|---|
| Telefon, Adresse, E-Mail, Einsatzgebiet ändern | `data/firmendaten.env` |
| Orte im Einsatzgebiet, Radius, Karte | `data/einsatzgebiet.json` (siehe unten) |
| eine Tätigkeit des Auftraggebers erfassen und rechtlich prüfen (intern, nicht öffentlich) | `data/taetigkeiten.json` (siehe `docs/LEGAL-CHECKLIST.md`, Abschnitt 3) |
| einen Text auf einer Seite ändern | `src/seiten/<seite>.html` |
| eine häufige Frage ergänzen oder ändern | `data/faq.json` |
| ein Projekt veröffentlichen | `data/projekte.json` + Bilder in `src/assets/bilder/projekte/<slug>/` |
| ein eigenes Foto statt eines Fotobriefings einsetzen | `src/assets/bilder/fotos/<name>-640/-1280/-1920.webp` |
| ein Symbolbild austauschen | `src/assets/bilder/symbol/<name>-640/-1280/-1536.webp` + `HERKUNFT.md` |
| ein Kurzvideo einsetzen | `src/assets/videos/<name>.webm` und `<name>.mp4` (Namen und Vorgaben: `docs/MEDIENLISTE.md`) |
| Farben, Abstände, Schriftgrößen | `src/assets/css/site.css` (Abschnitt „Tokens“ am Anfang) |
| Animationen anpassen | `src/assets/js/bewegung.js` |
| Zeichnungen ändern | `scripts/zeichnungen.py` |
| 3D-Modell oder Visualisierungen ändern | `scripts/werkzeuge/3d/` (siehe unten) |

## Nach jeder Änderung

```
python3 scripts/build-site.py          # Seiten erzeugen
python3 tests/pruefen.py               # Links, Titel, Überschriften prüfen
python3 scripts/firmendaten.py         # Vorschau in dist/web/ ansehen
```
Für die Veröffentlichung statt der letzten Zeile `python3 scripts/firmendaten.py --produktion` – siehe `docs/DEPLOYMENT.md`.

## Einen Text ändern

Jede Seite in `src/seiten/` beginnt mit Kopfdaten:
```
<!--
titel: Trockenbau & Innenausbau in {{ORT}} | Gashini
beschreibung: Text für die Google-Ergebnisliste, höchstens 155 Zeichen.
pfad: leistungen/trockenbau/
-->
```
Darunter steht normales HTML. Links auf andere Seiten beginnen mit `@/`, z. B. `href="@/kontakt/"` – der Generator
macht daraus den richtigen relativen Pfad. Platzhalter in doppelten geschweiften Klammern (`{{TELEFON}}`) werden aus
`data/firmendaten.env` gefüllt.

Wiederkehrende Bausteine werden mit doppelten eckigen Klammern eingefügt:

| Baustein | Ergebnis |
|---|---|
| `[[abschluss]]` | Kontaktbereich am Seitenende |
| `[[abschluss titel="…" text="…"]]` | derselbe mit eigenem Text |
| `[[faq seite="trockenbau"]]` | Fragen, die in `faq.json` der Seite zugeordnet sind |
| `[[projekte-vorschau]]`, `[[projekte-galerie]]` | Projektkarten bzw. vollständige Galerie |
| `[[abschluss … knopf="…" leistung="reparatur" schnellwahl="ja"]]` | Abschluss mit eigenem Knopf, vorausgewählter Leistung oder Schnellwahl |
| `[[kontakt-link leistung="trockenbau" anliegen="…"]]` | Link ins Formular mit Vorauswahl (in `href="…"` verwendbar) |
| `[[wandaufbau]]` | interaktiver Wandaufbau (3D mit Zeichnung als Rückfall) |
| `[[bild datei="…" alt="…"]]` | ein Bild mit `srcset` |
| `[[loch datei="symbol/…-1280.webp" alt="…"]]` | Bühne der Startseite: Loch in der Wand mit Foto dahinter (Bild wechseln: auch `vorladen_datei` in den Kopfdaten anpassen) |
| `[[anliegen]]` | „Was ist bei Ihnen zu tun?“ – Sätze, Antworten und Bilder in `ANLIEGEN`, `scripts/build-site.py` |
| `[[leistungsband]]` | drei Leistungen auf dunklem Grund (Texte in `LEISTUNGSBAND`) |
| `[[projekte-start]]` | Projektabschnitt der Startseite; erscheint erst mit dem ersten freigegebenen Projekt |
| `[[einsatzkreis]]`, `[[kontaktliste]]`, `[[kurzformular]]` | Übersichtskarte, Kontaktliste und Kurzform der Anfrage (gleiche Felder und Prüfungen wie das große Formular) |
| `[[netzwerk-geschichte]]` | Netzwerk-Schema, das sich beim Scrollen in fünf Schritten aufbaut (Texte in `NETZ_SCHRITTE`, `scripts/build-site.py`) |
| `[[symbolbild datei="symbol/…" alt="…"]]` | fremdes Foto mit Marke „Symbolbild“ und Alt-Präfix (Herkunft in `src/assets/bilder/symbol/HERKUNFT.md` eintragen); mit `ki="ja"` als „Symbolbild · KI“ / „Symbolbild (KI-generiert): …“, mit `fokus="rechts"` oder `"links"` für den Bildausschnitt |
| `[[symbolbild … video="name"]]` | dazu ein stummer Kurzclip, sobald `src/assets/videos/name.webm` oder `.mp4` existiert; vorher in der Vorschau der Hinweis „Video geplant“ |
| `[[anwendungen]]`, `[[faelle]]`, `[[flicken]]`, `[[rundgang]]`, `[[netzwerk]]`, `[[zeichnung art="…"]]` | Zeichnungen und Tafeln der Leistungsseiten |
| `[[foto id="…" motiv="…" format="…" licht="…"]]` | eigenes Foto, sonst Ersatzbild plus Fotobriefing (nur Vorschau) |
| `[[faq-gruppen]]` | alle Fragen nach Thema (Seite „Fragen & Ablauf“) |
| `[[kontaktformular]]`, `[[kontaktwege]]`, `[[ablauf]]` | wie auf den bestehenden Seiten |
| `[[einsatzkarte]]`, `[[einsatzorte]]` | Karte und Ortslisten der Seite „Einsatzgebiet“ (aus `data/einsatzgebiet.json`); jeder Ort, jede PLZ und jeder Landkreis ist ein Link ins Anfrageformular |
| `[[kreis-filter]]`, `[[ort-auswahl]]` | Landkreis-Knöpfe und das Auswahlfeld neben der Karte („Projekt in … anfragen“) |
| `[[ort-suche]]`, `[[plz-pruefer]]` | Suchfeld über der Ortsliste (filtert beim Tippen) und PLZ-Prüfung mit Weiterleitung ins Formular; beide erscheinen erst mit JavaScript |
| `[[einsatzgebiet-band titel="…" text="…"]]` | Abschnitt „Einsatzgebiet“ mit größeren Orten und Link – je Seite mit eigener Überschrift und eigenem Satz |

Kopfdaten für Suchmaschinen: `dienst: Name | Leistungsart` erzeugt auf Leistungsseiten die strukturierten Daten
(`Service` mit Einsatzgebiet), `jsonld: firma` die Unternehmensdaten, `faq_jsonld: seite` die Fragen. Was wo steht und
warum, erklärt `docs/SEO-PLAN.md`.

Kopfdaten für Skripte: `bewegung: nein` lädt keine Animationsbibliothek (Rechtstexte, Danke, 404),
`skripte: flip` lädt zusätzlich den Flip-Filter (Projektübersicht), `vorladen: symbol/…`
lädt das Bild des Seitenkopfs vor, `vorladen_datei: symbol/….webp` genau eine Datei (Startseite).

Redaktionelle Hinweise stehen in `<p class="redaktion">[FREIGABE ERFORDERLICH: …]</p>`. Sie erscheinen in der Vorschau
als aufklappbarer „Offener Punkt“ und verhindern die Veröffentlichung. Wenn der Punkt geklärt ist: Text anpassen und den
Absatz löschen. Für Kundenpräsentationen blendet der Schalter **„Kundenansicht“** im Vorschau-Streifen alle Hinweise
und Fotobriefings aus.

Blöcke zwischen `<!--vorschau-->` und `<!--/vorschau-->` (z. B. Fotobriefings) erscheinen nur in der Vorschau und
entfallen im Produktions-Build automatisch.

## Logo, Website-Icon und Hausfarben

Das Logo-Paket liegt in `brand/` (Regeln im Markenblatt `brand/markenblatt.pdf`, Übersicht in `brand/styleguide.md`).
Die Website nutzt schlanke Kopien unter `assets/marke/`, die der Generator bei jedem Lauf aus `brand/svg/` und
`brand/png/` erzeugt (Liste `MARKE_WEB` in `scripts/build-site.py`). Ein neues Logo-Paket also nur in `brand/`
austauschen – Dateinamen beibehalten – und neu bauen. Die Hausfarben stehen als Tokens am Anfang von `site.css`;
Signalgelb nie als Textfarbe auf hellem Grund verwenden.

Das **Website-Icon** (Browser-Tab, Home-Bildschirm, `manifest.webmanifest`) besteht nur aus dem G des Signets – kalkweiß auf Anthrazit. Es liegt in
`src/assets/icon/` und wird mit `npm run icon` in `scripts/werkzeuge/3d/` aus `brand/svg/signet.svg` neu erzeugt –
etwa nach einem neuen Logo-Paket.

## Navigation ändern

Die Hauptpunkte stehen in `NAV`, die Einträge des Untermenüs „Leistungen“ in `UNTERMENUE` (beide in
`scripts/build-site.py`). Die Kopfdaten `nav: leistungen/` markieren den Bereich, zu dem eine Seite gehört. Verhalten:

- **ab 960 px:** volle Navigation mit Untermenü, das sich per Maus, Fokus oder Pfeil-Knopf öffnet und mit Escape schließt.
  Die Telefonnummer im Kopf erscheint erst ab 1240 px. Beim Scrollen verdichtet sich der Kopf: Kompakt-Logo statt
  Hauptvariante, 64 statt 92 px hoch – ein mitlaufender Abstand verhindert, dass der Inhalt springt.
- **unter 960 px:** Knopf „Menü“ öffnet ein Vollbild-Menü direkt unter dem Kopf. Es enthält zusätzlich „Fragen & Ablauf“,
  „Anfrage stellen“, den Anruf-Knopf und das Einsatzgebiet. Beim Herunterscrollen weicht der Kopf und kommt beim
  Hochscrollen zurück.
- **unter 760 px:** feste Schnellkontakt-Leiste („Anrufen“ / „Anfragen“) am unteren Rand. Auf den Kontaktseiten entfällt
  sie, weil dort das Formular steht.

## Ein Projekt veröffentlichen

1. Fotos aufnehmen (Regeln: `docs/ASSET-BRIEFS.md`, Gruppe A) und Freigabe des Auftraggebers **schriftlich** einholen.
2. Ordner anlegen: `src/assets/bilder/projekte/<kurzname>/` und Fotos hineinlegen (`titel.jpg`, `vorher.jpg`,
   `nachher.jpg`, `prozess-1.jpg` …). Dateien vorher auf höchstens ~2400 px Breite verkleinern.
   Der Bericht hat die Felder `ausgangssituation`, `aufgabenstellung`, `arbeiten` (Liste), optional `vorgehen`,
   und `ergebnis`; Bilder haben die Rollen `titel`, `vorher`, `nachher`, `prozess`.
3. In `data/projekte.json` den Beispieleintrag kopieren und ausfüllen. Pflicht für die Veröffentlichung:
   - `"status": "freigegeben"`
   - `"freigabe": {"kunde": true, "datum": "2026-…", …}`
   - bei **jedem** Bild: `"freigabe_kunde": true`, `"ki_generiert": false`, `fotograf` und `nutzungsrecht` ausgefüllt
   - `slug`: nur Kleinbuchstaben, Ziffern und Bindestriche – wird zur Adresse `/projekte/<slug>/`
4. Bauen. Fehlt eine Freigabe, meldet der Generator eine Warnung und lässt das Projekt weg.
5. Die vier Beispielprojekte können gelöscht werden, sobald das erste echte Projekt steht.

Ab vier veröffentlichten Projekten mit mindestens zwei Kategorien erscheint automatisch ein Filter (mit Flip-Animation).
Visualisierungen aus `bilder/visualisierung/` dürfen nie als Projektbilder eingetragen werden – die Tests prüfen das.

**Vorschau mit Beispielprojekten** (nur intern, nie veröffentlichen):
```
ENTWUERFE=1 AUSGABE=/tmp/vorschau python3 scripts/build-site.py
```

## Eine Frage ergänzen

In `data/faq.json` einen Eintrag kopieren:
```json
{"id": "kurzer-name", "seiten": ["kontakt"], "thema": "anfrage", "frage": "…?", "antwort": "…"}
```
`thema` ordnet die Frage auf der Seite „Fragen & Ablauf“ ein (`anfrage`, `kosten`, `leistungen`, `daten`).
`seiten` bestimmt, wo sie zusätzlich erscheint (`trockenbau`, `hausmeisterservice`, `reparatur`, `netzwerk`, `kontakt`,
`einsatzgebiet`).

## Einsatzgebiet ändern

`data/einsatzgebiet.json` enthält Mittelpunkt, Radius, die Stuttgarter Stadtbezirke und die Orte je Landkreis mit
Koordinaten (Ortsmitte, z. B. aus Wikipedia) und Postleitzahlen (`"plz"`). Daraus entstehen die Seite
`/einsatzgebiet/`, die Karte, die PLZ-Prüfung und die strukturierten Daten (`areaServed`).

Links ins Formular haben drei Formen: `kontakt/?ort=Kornwestheim#anfrage`, `kontakt/?ort=Kornwestheim&plz=70806#anfrage`
und `kontakt/?kreis=Landkreis%20Ludwigsburg#anfrage` (ein Landkreis bekommt nie eine PLZ). Das Feld „PLZ oder Ort“ ist
dann vorausgefüllt, mit dem Hinweis, dass die Angabe geändert werden kann. Ungültige Werte (keine fünfstellige PLZ,
Sonderzeichen, zu lang, unbekannte Kreisbezeichnung) übernimmt das Formular nicht.

**Postleitzahlen:** `"plz_geprueft": false` bedeutet, dass die PLZ noch nicht mit dem amtlichen Verzeichnis abgeglichen
sind. Solange das so ist, trägt ein Klick auf einen Ort **nur den Ortsnamen** ein; die PLZ wählt der Besucher selbst
(Knöpfe im Auswahlfeld, Links in der Ortsliste) oder er gibt sie in der PLZ-Prüfung ein. Nach dem Abgleich
`"plz_geprueft": true` setzen – dann übernimmt ein Klick bei Orten mit genau einer PLZ diese automatisch; bei mehreren
PLZ bleibt es bei der Auswahl. Ein Ort entfernen: Eintrag löschen. Ein Ort ergänzen: Eintrag kopieren, Name und
Koordinaten anpassen; `"karte": "r"` (bzw. `l`, `o`, `u`) beschriftet ihn auf der Karte, sonst erscheint nur ein Punkt.
Liegt ein Ort weiter als der Radius vom Mittelpunkt entfernt, bricht der Build mit einer Meldung ab.

Der Kurztext „Stuttgart und Umgebung (etwa 30 km Umkreis)“ für Menü, Kontaktseite und FAQ steht als `EINSATZGEBIET` in
`data/firmendaten.env`. „Stuttgart“ in Titeln und Überschriften steht direkt in den Seiten unter `src/seiten/`.

## 3D-Modell, Visualisierungen und GSAP aktualisieren

Nur nötig, wenn das Wandmodell, die Renderings oder die Bibliotheksversionen geändert werden sollen. Dafür braucht es
Node.js 20 oder neuer; die Website selbst baut weiterhin nur mit Python.

```
cd scripts/werkzeuge/3d
npm ci                      # three, gsap, esbuild, playwright in festen Versionen
npm run bauen               # → src/assets/js/wandaufbau.js und src/assets/js/vendor/*
npm run renderings          # → src/assets/bilder/visualisierung/*.webp und anker.json (Chromium nötig)
```
Danach wie gewohnt bauen und prüfen. Das 3D-Modell steht in `quelle/szene.js` (Maße in Metern); jede Änderung an der
Kamera der Ansicht „gesamt“ verändert auch die Standbilder – deshalb immer auch `renderings` laufen lassen.

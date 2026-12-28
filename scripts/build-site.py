#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gashini Dienstleistungen – Seitengenerator

Liest ausschließlich:
  src/seiten/*.html     Seiteninhalte (HTML-Fragmente mit Kopfdaten)
  src/assets/           Stylesheet, Skripte, Schriften, Bilder
  src/api/              Formular-Backend (PHP)
  src/server/           Serverkonfiguration (.htaccess)
  data/projekte.json    Projektgalerie
  data/faq.json         Häufige Fragen
  brand/                Logo-Paket (svg/, png/, favicon.ico, markenblatt.pdf) – Web-Kopien unter assets/marke/
  scripts/zeichnungen.py  technische Zeichnungen (SVG)

Schreibt ausschließlich nach web/ – das Verzeichnis wird bei jedem Lauf
vollständig neu erzeugt. Änderungen direkt in web/ gehen verloren.

Umgebungsvariablen:
  LINKSTIL=dateien   Links auf …/index.html statt …/  (für Vorschauumgebungen
                     ohne Verzeichnis-Index, z. B. die Artefakt-Vorschau)
  ENTWUERFE=1        Projekte im Status "entwurf" mit deutlicher Kennzeichnung
                     ausgeben – nur für interne Vorschauen, nie für Produktion
  AUSGABE=<pfad>     anderes Zielverzeichnis statt web/ (für Tests und Vorschauen)

Nur Python-Standardbibliothek. Ausgabe ist bei gleicher Eingabe byte-identisch.
"""
import html, io, json, os, re, shutil, struct, sys, urllib.parse

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zeichnungen as zg  # noqa: E402
import firmendaten as fd  # noqa: E402  (nur gebiet_ld: areaServed für die strukturierten Daten)

SRC = os.path.join(WURZEL, "src")
BILDER = os.path.join(SRC, "assets", "bilder")
VIDEOS = os.path.join(SRC, "assets", "videos")
OUT = os.path.abspath(os.environ.get("AUSGABE", os.path.join(WURZEL, "web")))
LINKSTIL = os.environ.get("LINKSTIL", "sauber")
ENTWUERFE = os.environ.get("ENTWUERFE") == "1"

KATEGORIEN = {
    "trockenbau": "Trockenbau & Innenausbau",
    "hausmeisterservice": "Hausmeisterservice",
    "reparatur": "Reparatur & Instandhaltung",
    "koordination": "Koordination",
}
AUSFUEHRUNG = {
    "eigener-betrieb": "Gashini Dienstleistungen",
    "partner": "Partnerbetrieb, koordiniert durch Gashini",
    "gemeinsam": "Gashini mit Partnerbetrieb",
}
# Leistungsauswahl im Formular – Schlüssel für ?leistung=… und die Werte, die das Backend erwartet
LEISTUNGEN = [("trockenbau", "Trockenbau & Innenausbau"), ("reparatur", "Reparatur & Instandhaltung"),
              ("hausmeister", "Hausmeisterservice"), ("mehrere", "Mehrere Arbeiten / noch unklar")]
NAV = [("leistungen/", "Leistungen"), ("projekte/", "Projekte"), ("netzwerk/", "Netzwerk"),
       ("ueber-uns/", "Über uns"), ("kontakt/", "Kontakt")]

warnungen = []

def lesen(pfad):
    with io.open(pfad, encoding="utf-8") as f:
        return f.read()

def schreiben(pfad, text):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with io.open(pfad, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

def esc(s):
    return html.escape(str(s), quote=True)

# ------------------------------------------------------------------ Pfade
def rel(von, ziel):
    """Relativer Link von Seite `von` (z. B. 'leistungen/trockenbau/') zu `ziel`."""
    anker = ""
    if "#" in ziel:
        ziel, anker = ziel.split("#", 1)
        anker = "#" + anker
    abfrage = ""
    if "?" in ziel:
        ziel, abfrage = ziel.split("?", 1)
        abfrage = "?" + abfrage
    praefix = "../" * von.count("/")
    ist_verzeichnis = ziel == "" or ziel.endswith("/")
    if LINKSTIL == "dateien" and ist_verzeichnis:
        ziel = ziel + "index.html"
    ergebnis = praefix + ziel
    if ergebnis == "":
        ergebnis = "./"
    return ergebnis + abfrage + anker

def links_aufloesen(text, von):
    return re.sub(r'(href|src|action|data-gross|data-modul|data-kontakt)="@/([^"]*)"',
                  lambda m: '%s="%s"' % (m.group(1), rel(von, m.group(2))), text)

def srcset_aufloesen(text, von):
    return re.sub(r'(srcset|imagesrcset)="([^"]*)"',
                  lambda m: '%s="%s"' % (m.group(1), re.sub(r"@/(\S+)", lambda n: rel(von, n.group(1)), m.group(2))), text)

def kontakt_link(leistung=None, anliegen=None):
    teile = []
    if leistung: teile.append("leistung=" + urllib.parse.quote_plus(leistung))
    if anliegen: teile.append("anliegen=" + urllib.parse.quote_plus(anliegen))
    return "@/kontakt/" + ("?" + "&amp;".join(teile) if teile else "") + "#anfrage"

# ------------------------------------------------------------------ Bildgröße (ohne Fremdbibliothek)
def bildmasse(pfad):
    with open(pfad, "rb") as f:
        kopf = f.read(64 * 1024)
    if pfad.endswith(".svg"):
        m = re.search(rb'viewBox="0 0 ([\d.]+) ([\d.]+)"', kopf)
        return (int(float(m.group(1))), int(float(m.group(2)))) if m else (1600, 1200)
    if kopf[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", kopf[16:24])
    if kopf[:4] == b"RIFF" and kopf[8:12] == b"WEBP":
        art = kopf[12:16]
        if art == b"VP8X":
            return 1 + int.from_bytes(kopf[24:27], "little"), 1 + int.from_bytes(kopf[27:30], "little")
        if art == b"VP8 ":
            w, h = struct.unpack("<HH", kopf[26:30]); return w & 0x3FFF, h & 0x3FFF
        if art == b"VP8L":
            b = kopf[21:25]
            return 1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
    if kopf[:2] == b"\xff\xd8":
        i = 2
        while i < len(kopf) - 9:
            if kopf[i] != 0xFF: i += 1; continue
            marker = kopf[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", kopf[i + 5:i + 9]); return w, h
            i += 2 + struct.unpack(">H", kopf[i + 2:i + 4])[0]
    raise ValueError("Bildformat nicht erkannt: " + pfad)

def bildvarianten(datei):
    """Vorhandene Breitenvarianten name-640/-1280/-1536/-1920.webp zu einem Bildnamen."""
    basis, _ = os.path.splitext(datei)
    return [(b, "%s-%d.webp" % (basis, b)) for b in (640, 1280, 1536, 1920)
            if os.path.exists(os.path.join(BILDER, "%s-%d.webp" % (basis, b)))]

def bild_vorhanden(datei):
    return os.path.exists(os.path.join(BILDER, datei)) or bool(bildvarianten(datei))

def bild_html(von, datei, alt, klasse="", laden="lazy", groessen="(min-width: 900px) 50vw, 100vw", prioritaet=False):
    """<img> mit festen Maßen und srcset. Gibt es nur Varianten (ohne Grunddatei), dient -1280 als src."""
    varianten = bildvarianten(datei)
    if os.path.exists(os.path.join(BILDER, datei)):
        src, w, h = datei, *bildmasse(os.path.join(BILDER, datei))
    elif varianten:
        mittel = dict(varianten).get(1280) or varianten[-1][1]
        src = mittel
        w, h = bildmasse(os.path.join(BILDER, mittel))
    else:
        raise SystemExit("Bild fehlt: " + datei)
    srcset = (' srcset="%s" sizes="%s"' % (", ".join("@/assets/bilder/%s %dw" % (v, b) for b, v in varianten), groessen)
              if varianten else "")
    return ('<img src="@/assets/bilder/%s"%s width="%d" height="%d" alt="%s" loading="%s" decoding="%s"%s%s>'
            % (esc(src), srcset, w, h, esc(alt), laden, "sync" if prioritaet else "async",
               ' fetchpriority="high"' if prioritaet else "", ' class="%s"' % klasse if klasse else ""))

def symbolbild_html(von, datei, alt, groessen="(min-width: 900px) 50vw, 100vw", laden="lazy", prioritaet=False, video=None,
                    ki=False, fokus=None):
    """Fremdes Foto (src/assets/bilder/symbol/): Alt-Text und sichtbare Marke weisen es als Symbolbild aus.
    Die Marke steht im Bild selbst, damit die Kennzeichnung auch ohne Bildunterschrift erhalten bleibt.
    ki=True: nachweislich KI-generiert – Alt-Text „Symbolbild (KI-generiert): …“, Marke „Symbolbild · KI“.
    fokus="rechts"/"links": Bildausschnitt bei engem Zuschnitt (z. B. Hochformat-Karten).
    Mit video="name" liegt darüber ein stummer Kurzclip, sobald src/assets/videos/name.webm/.mp4 existiert."""
    if not datei.startswith("symbol/"):
        raise SystemExit("Symbolbilder liegen in symbol/: " + datei)
    praefix, marke = ("Symbolbild (KI-generiert): ", "Symbolbild · KI") if ki else ("Symbolbild: ", "Symbolbild")
    return (bild_html(von, datei, praefix + alt, laden=laden, groessen=groessen, prioritaet=prioritaet,
                      klasse="bild-fokus-" + fokus if fokus else "")
            + '<span class="bild-marke" aria-hidden="true">%s</span>' % marke + (bewegtbild_html(video) if video else ""))

def bewegtbild_html(name):
    """Stummer Kurzclip über dem Standbild. Das Bild bleibt Inhalt (Alt-Text, LCP, Rückfall); das Video ist
    Dekoration: aria-hidden, ohne autoplay-Attribut – site.js startet es nur im Sichtbereich und nur, wenn
    weder reduzierte Bewegung noch Datensparen eingestellt ist. Fehlt die Datei, zeigt die Vorschau einen Hinweis."""
    formate = [(e, t) for e, t in (("webm", "video/webm"), ("mp4", "video/mp4"))
               if os.path.exists(os.path.join(VIDEOS, "%s.%s" % (name, e)))]
    if not formate:
        return '<!--vorschau--><span class="video-geplant" aria-hidden="true">Video geplant · %s</span><!--/vorschau-->' % esc(name)
    quellen = "".join('<source src="@/assets/videos/%s.%s" type="%s">' % (esc(name), e, t) for e, t in formate)
    return '<video class="bewegtbild" muted loop playsinline preload="none" aria-hidden="true" data-bewegtbild>%s</video>' % quellen

def vorlade_html(datei, groessen):
    varianten = bildvarianten(datei)
    return ('<link rel="preload" as="image" type="image/webp" imagesrcset="%s" imagesizes="%s" fetchpriority="high">\n'
            % (", ".join("@/assets/bilder/%s %dw" % (v, b) for b, v in varianten), groessen))

# ------------------------------------------------------------------ Daten
def projekte_laden():
    daten = json.loads(lesen(os.path.join(WURZEL, "data", "projekte.json")))
    ergebnis = []
    for p in daten.get("projekte", []):
        bilder = p.get("bilder", [])
        rechte_ok = all(b.get("rechte", {}).get("freigabe_kunde") is True and
                        b.get("rechte", {}).get("ki_generiert") is False for b in bilder)
        freigegeben = (p.get("status") == "freigegeben" and p.get("freigabe", {}).get("kunde") is True
                       and rechte_ok and len(bilder) > 0)
        if p.get("status") == "freigegeben" and not freigegeben:
            warnungen.append("Projekt %s ist als freigegeben markiert, aber Kunden- oder Bildfreigabe fehlt – nicht veröffentlicht." % p.get("id"))
        if freigegeben or (ENTWUERFE and p.get("status") == "entwurf"):
            p["_entwurf"] = not freigegeben
            ergebnis.append(p)
    ergebnis.sort(key=lambda p: (p.get("datum", ""), p.get("id", "")), reverse=True)
    return ergebnis

PROJEKTE = projekte_laden()
FAQ_DATEN = json.loads(lesen(os.path.join(WURZEL, "data", "faq.json")))
FAQ = FAQ_DATEN["fragen"]
EINSATZ = json.loads(lesen(os.path.join(WURZEL, "data", "einsatzgebiet.json")))
for _k in EINSATZ["kreise"]:
    for _o in _k["orte"]:
        _m = EINSATZ["mittelpunkt"]
        if zg.luftlinie_km((_m["breite"], _m["laenge"]), (_o["breite"], _o["laenge"])) > EINSATZ["radius_km"]:
            raise SystemExit("data/einsatzgebiet.json: %s liegt außerhalb von %d km" % (_o["name"], EINSATZ["radius_km"]))

# ------------------------------------------------------------------ Startseite
ANLIEGEN = [   # Satz, Antwort, Symbolbild, Alt-Text, KI-generiert, Schlüssel im Formular, Ziel, Linktext
    ("Da ist ein Loch in der Wand", "Die Stelle wird sauber vorbereitet, hinterlegt, geschlossen und geschliffen – damit man hinterher nichts mehr sieht.",
     "loch-in-der-wand", "Loch in einer hellen Innenwand knapp über der Sockelleiste.", True,
     "reparatur", "leistungen/reparatur-und-instandhaltung/", "Mehr zu Reparaturen"),
    ("Die Wohnung steht zwischen zwei Mietern", "Rundgang nach dem Auszug, Liste der offenen Punkte, dann Wände, Decken und kleinere Reparaturen. So kann der nächste Mieter einziehen.",
     "wand-ausbessern-spachteln", "Eine beschädigte Stelle in einer weißen Innenwand wird gespachtelt.", True,
     "hausmeister", "leistungen/hausmeisterservice/#mieterwechsel", "Mehr zum Mieterwechsel"),
    ("Aus einem Raum sollen zwei werden", "Nichttragende Trennwand aus Ständerwerk und Gipsplatten, auch mit Tür – ohne Mauern und lange Trocknungszeiten.",
     "innenausbau-altbau", "Altbauwohnung im Innenausbau: Wände mit Gipsplatten beplankt, Fugen gespachtelt.", False,
     "trockenbau", "leistungen/trockenbau/", "Mehr zum Trockenbau"),
    ("Die Decke soll tiefer", "Eine neue Deckenebene unter der Rohdecke, mit Raum für Leitungen und Leuchten.",
     "abgehaengte-decke-montage", "Abgehängte Decke im Bau: Metallprofile unter der Rohdecke, zur Hälfte mit Gipsplatten beplankt.", True,
     "trockenbau", "leistungen/trockenbau/", "Mehr zum Trockenbau"),
    ("Niemand sieht regelmäßig nach dem Haus", "Rundgänge nach Plan: Eingang, Treppenhaus, Beleuchtung, Keller. Danach bekommen Sie ein kurzes Protokoll.",
     "kontrollgang-kellerflur", "Kontrollgang im Kellerflur: Der Wandsockel wird mit der Taschenlampe geprüft.", True,
     "hausmeister", "leistungen/hausmeisterservice/", "Mehr zum Hausmeisterservice"),
    ("Es braucht mehr als ein Gewerk", "Wir stimmen die Arbeiten mit Fachbetrieben ab. Wer was macht und wer Ihr Vertragspartner ist, steht vorher im Angebot.",
     "abstimmung-grundriss", "Zwei Personen stimmen sich an einem Grundriss ab, daneben Zollstock und Bleistift.", True,
     "mehrere", "netzwerk/", "Mehr zum Netzwerk"),
]

def anliegen_html(von):
    """„Was ist bei Ihnen zu tun?“: sechs Sätze, immer einer offen (natives <details name>). Der Knopf führt mit
    Vorauswahl zur Kontaktseite; site.js übernimmt den Fall stattdessen in das Kurzformular derselben Seite."""
    teile = []
    for i, (satz, antwort, bild, alt, ki, schluessel, ziel, linktext) in enumerate(ANLIEGEN):
        teile.append('<details name="anliegen"%s><summary>%s</summary><div class="anliegen-tafel"><div class="anliegen-bild">%s</div><p>%s</p>'
                     '<div class="knopf-reihe"><a class="knopf knopf--primaer" href="%s" data-uebernehmen="%s" data-anliegen="%s">Dafür anfragen</a>'
                     '<a class="textlink" href="@/%s">%s</a></div></div></details>'
                     % (" open" if i == 0 else "", esc(satz),
                        symbolbild_html(von, "symbol/%s.webp" % bild, alt, ki=ki, groessen="(min-width: 821px) 45vw, 92vw"),
                        esc(antwort), kontakt_link(schluessel, satz), schluessel, esc(satz), ziel, esc(linktext)))
    return '<div class="anliegen" data-anliegen-liste>%s</div>' % "".join(teile)

LEISTUNGSBAND = [
    ("leistungen/trockenbau/", "Trockenbau & Innenausbau", "Räume neu aufteilen, Wände und Decken verkleiden, Beschädigtes ersetzen.",
     ["Nichttragende Trennwände, auch mit Tür", "Vorsatzschalen und Verkleidungen", "Abgehängte Decken", "Anpassungen im Bestand"]),
    ("leistungen/reparatur-und-instandhaltung/", "Reparatur & Instandhaltung", "Für Arbeiten, die zu klein für ein eigenes Projekt sind, aber nicht liegen bleiben sollten.",
     ["Wand- und Deckenschäden ausbessern", "Türen einstellen und instand setzen", "Montagen und Möbelaufbau", "Silikonfugen erneuern"]),
    ("leistungen/hausmeisterservice/", "Hausmeisterservice", "Jemand, der regelmäßig nach dem Objekt sieht und sich meldet, bevor ein Schaden groß wird.",
     ["Regelmäßige Objektkontrollen mit Protokoll", "Kleinere Instandhaltung", "Vorbereitung von Mieterwechseln", "Abstimmung mit Fachbetrieben"]),
]

def leistungsband_html():
    return '<div class="leistungsband">%s</div>' % "".join(
        '<article data-zeigen><h3><a href="@/%s">%s</a></h3><p>%s</p><ul>%s</ul></article>'
        % (ziel, esc(titel), esc(text), "".join("<li>%s</li>" % esc(x) for x in punkte)) for ziel, titel, text, punkte in LEISTUNGSBAND)

def loch_html(von, datei, alt):
    if not datei.startswith("symbol/") or not os.path.exists(os.path.join(BILDER, datei)):
        raise SystemExit("Bild für die Bühne fehlt: " + datei)
    return ('<figure class="loch">%s<figcaption>Symbolbild, kein Projektfoto</figcaption></figure>'
            % zg.loch("@/assets/bilder/" + datei, esc("Symbolbild: " + alt)))

def projekte_start(von):
    """Projekte erscheinen auf der Startseite, sobald freigegebene vorliegen – vorher kein leerer Abschnitt."""
    if not PROJEKTE:
        return ""
    return ('<section class="abschnitt" aria-labelledby="projekte-titel"><div class="rahmen"><div class="kopfzeile">'
            '<h2 id="projekte-titel" data-zeilen>Ausgewählte Arbeiten</h2><a class="textlink" href="@/projekte/">Alle Projekte</a></div>%s</div></section>'
            % projekte_vorschau(von))

# ------------------------------------------------------------------ Wandaufbau (Signature 2)
WAND_SCHRITTE = [
    ("Ständerwerk", "UW-Profile an Boden und Decke, dazwischen CW-Ständer im Achsabstand von 625 mm. Hier entscheidet sich, ob die Wand gerade wird."),
    ("Dämmung", "Eine Seite ist beplankt, in die Felder kommt Mineralwolle. Leitungen und Dosen werden vorher vom Fachbetrieb gesetzt."),
    ("Beplankung", "Gipsplatten werden an den Ständern verschraubt – mit versetzten Stößen und gleichmäßigen Schraubabständen."),
    ("Spachtel & Oberfläche", "Fugen und Schraubköpfe werden gespachtelt und geschliffen. Danach ist die Fläche bereit für Anstrich oder Tapete."),
]

def wandaufbau(von, titel="Wie eine Trockenbauwand entsteht", ebene="h2"):
    schritte = "".join(
        '<li><button class="wandaufbau-schritt" type="button" data-schritt="%d" aria-pressed="%s">'
        '<span class="nr">%02d</span><span class="titel">%s</span><span class="text">%s</span></button></li>'
        % (i, "true" if i == 4 else "false", i, esc(t), esc(x)) for i, (t, x) in enumerate(WAND_SCHRITTE, start=1))
    return ('<section class="wandaufbau" id="wandaufbau" data-wandaufbau data-schritt="4" aria-labelledby="wandaufbau-titel" data-modul="@/assets/js/wandaufbau.js">'
            '<div class="rahmen wandaufbau-innen">'
            '<div class="kopfzeile"><div><{e} id="wandaufbau-titel" data-zeilen>{titel}</{e}>'
            '<p class="einleitung">Vier Schritte vom Profil zur fertigen Fläche – an einem vereinfachten Beispiel. '
            'Wählen Sie einen Schritt oder scrollen Sie weiter.</p></div></div>'
            '<div class="wandaufbau-raster">'
            '<div class="wandaufbau-buehne" data-wand-buehne>'
            '<figure class="wandaufbau-rueckfall">{zeichnung}<figcaption class="nur-screenreader">Explosionsdarstellung des Wandaufbaus</figcaption></figure>'
            '<p class="wandaufbau-plakette" aria-hidden="true"><span>Beispielaufbau</span><span class="nur-3d">Ziehen zum Drehen</span></p>'
            '</div>'
            '<div class="wandaufbau-steuerung">'
            '<ol class="wandaufbau-schritte">{schritte}</ol>'
            '<div class="wandaufbau-werkzeuge"><button type="button" data-schnitt aria-pressed="false">Schichten im Schnitt zeigen</button></div>'
            '<p class="nur-screenreader" aria-live="polite" data-wand-ansage></p>'
            '</div></div>'
            '<p class="wandaufbau-vorbehalt">Vereinfachter Beispielaufbau zur Veranschaulichung. Welche Konstruktion bei Ihnen passt – '
            'Profilgröße, Plattentyp, Dämmung –, klären wir am Objekt. Aussagen zu Brand- oder Schallschutz sind mit dieser Darstellung nicht verbunden.</p>'
            '</div></section>').format(e=ebene, titel=esc(titel), zeichnung=zg.explosion(), schritte=schritte)

# ------------------------------------------------------------------ Tafeln
def tafel(svg, legende, unterschrift, klasse=""):
    li = "".join("<li>%s</li>" % esc(x) for x in legende)
    return ('<figure class="tafel %s"><div class="tafel-flaeche">%s</div>%s<figcaption>%s</figcaption></figure>'
            % (klasse, svg, '<ol class="legende">%s</ol>' % li if li else "", esc(unterschrift)))

ANWENDUNGEN = [
    ("trennwand", "Trennwände", "Einen Raum teilen, ein Arbeitszimmer abtrennen – nichttragend, mit oder ohne Tür."),
    ("vorsatzschale", "Vorsatzschalen", "Unruhige Wände begradigen und Leitungen verschwinden lassen."),
    ("decke", "Abgehängte Decken", "Neue Deckenebene unter der Rohdecke, Raum für Leitungen und Leuchten."),
    ("schacht", "Verkleidungen & Schächte", "Rohre, Steigleitungen und Ecken sauber umbauen."),
]

def anwendungen(von):
    return '<ul class="anwendungen">%s</ul>' % "".join(
        '<li class="anwendung" data-zeigen><div class="zeichen">%s</div><h3>%s</h3><p>%s</p></li>' % (zg.anwendung(a), esc(t), esc(x))
        for a, t, x in ANWENDUNGEN)

FAELLE = [
    ("tuer", "Tür schleift oder schließt nicht", "Bänder nachstellen, Schließblech anpassen, Zarge prüfen.", "Tür schleift"),
    ("wand", "Loch oder Riss in der Wand", "Dübellöcher, Stoßstellen, Risse – ausbessern, bis man nichts mehr sieht.", "Loch oder Riss in der Wand"),
    ("trockenbau", "Delle in der Trockenbauwand", "Beschädigtes Stück ausschneiden, neu einsetzen, spachteln.", "Trockenbauwand beschädigt"),
    ("silikon", "Silikonfuge erneuern", "Alte Fuge in Bad oder Küche entfernen und neu ziehen.", "Silikonfuge erneuern"),
    ("montage", "Regal, Spiegel oder Garderobe", "Fachgerecht befestigen – passend zum Untergrund.", "Montage an der Wand"),
    ("moebel", "Möbel aufbauen", "Schränke und Regale aufbauen, ausrichten, sichern.", "Möbel aufbauen"),
    ("sockel", "Sockelleiste lose oder fehlt", "Befestigen, ersetzen, Übergänge sauber schließen.", "Sockelleiste"),
    ("wasser", "Wand nach Wasserschaden", "Wenn die Ursache behoben ist: trocknen lassen, ausbessern, schließen.", "Wand nach Wasserschaden"),
]

def faelle(von):
    return '<ul class="faelle">%s</ul>' % "".join(
        '<li class="fall" data-zeigen>%s<h3>%s</h3><p>%s</p><a href="%s">Das ist mein Fall'
        '<span class="nur-screenreader">: %s anfragen</span></a></li>'
        % (zg.ikon(ik), esc(t), esc(x), kontakt_link("reparatur", anl), esc(t)) for ik, t, x, anl in FAELLE)

# ------------------------------------------------------------------ Leistungskarten
def leistungskarten(von, ebene="h3"):
    karten = [
        ("leistungen/trockenbau/", "Trockenbau & Innenausbau", "Trennwände, Vorsatzschalen, Decken und Anpassungen im Bestand.",
         symbolbild_html(von, "symbol/trockenbau-beplankung.webp", "Gipsplatten werden mit dem Akkuschrauber auf das Ständerwerk einer Trockenbauwand geschraubt.",
                         groessen="(min-width: 760px) 33vw, 100vw", fokus="rechts"), False),
        ("leistungen/reparatur-und-instandhaltung/", "Reparatur & Instandhaltung", "Die Tür, die klemmt. Das Loch in der Wand. Die Fuge im Bad. Auch einzeln.",
         symbolbild_html(von, "symbol/wand-ausbessern-spachteln.webp", "Ein Loch in der Innenwand wird mit Spachtel und Spachtelmasse ausgebessert.",
                         groessen="(min-width: 760px) 33vw, 100vw", ki=True, fokus="rechts"), False),
        ("leistungen/hausmeisterservice/", "Hausmeisterservice", "Regelmäßige Rundgänge, kleine Arbeiten sofort, Mieterwechsel vorbereitet.",
         symbolbild_html(von, "symbol/treppenhaus-mehrfamilienhaus.webp", "Helles, gepflegtes Treppenhaus eines Mehrfamilienhauses mit Steintreppe und Geländer.",
                         groessen="(min-width: 760px) 33vw, 100vw", ki=True, fokus="rechts"), False),
    ]
    return '<ul class="leistungskarten">%s</ul>' % "".join(
        '<li class="leistungskarte" data-zeigen><div class="leistungskarte-bild%s">%s<span class="karte-licht" aria-hidden="true"></span></div>'
        '<%s><a href="@/%s">%s</a></%s><p>%s</p><span class="mehr" aria-hidden="true">Mehr erfahren</span></li>'
        % (" leistungskarte-bild--zeichnung" if zeichnung else "", bild, ebene, ziel, esc(titel), ebene, esc(text))
        for ziel, titel, text, bild, zeichnung in karten)

# ------------------------------------------------------------------ Projekte
def projektkarte(p, von, ueberschrift="h3", laden="lazy"):
    titelbild = next((b for b in p["bilder"] if b.get("rolle") == "titel"), p["bilder"][0])
    meta = [KATEGORIEN.get(p["kategorie"], p["kategorie"])]
    if p.get("region"): meta.append(p["region"])
    abzeichen = '<span class="abzeichen">Beispieldaten – kein echtes Projekt</span>' if p["_entwurf"] else ""
    return ('<article class="projekt" data-kategorie="%s" data-projekt>'
            '<div class="projekt-bild" data-enthuellen>%s%s</div>'
            '<p class="projekt-meta">%s</p>'
            '<%s><a href="@/projekte/%s/">%s</a></%s>'
            '<p>%s</p></article>'
            % (esc(p["kategorie"]), abzeichen, bild_html(von, titelbild["datei"], titelbild["alt"], laden=laden,
                                                       groessen="(min-width: 1000px) 33vw, (min-width: 640px) 50vw, 100vw"),
               "".join("<span>%s</span>" % esc(m) for m in meta),
               ueberschrift, esc(p["slug"]), esc(p["titel"]), ueberschrift, esc(p["kurztext"])))

BERICHT_SCHEMA = [("Ausgangssituation", "Wie es vorher war"), ("Aufgabenstellung", "Was erreicht werden sollte"),
                  ("Ausgeführte Arbeiten", "Was wir gemacht haben"), ("Prozessbilder", "Zwischenstände, eigene Fotos"),
                  ("Ergebnis", "Wie es jetzt ist"), ("Vorher / Nachher", "Gleicher Standpunkt, gleiches Licht")]

def leerzustand(von, ebene="h3"):
    schema = "".join("<li><div><strong>%s</strong><span>%s</span></div></li>" % (esc(a), esc(b)) for a, b in BERICHT_SCHEMA)
    return ('<div class="leerzustand" data-zeigen><div>'
            '<{e}>Die ersten Projektberichte entstehen gerade.</{e}>'
            '<p>Wir zeigen hier nur Arbeiten, die wir selbst fotografiert haben und deren Veröffentlichung die Auftraggeber freigegeben haben – '
            'ohne Adressen, ohne private Details. Bis die ersten Berichte stehen, erzählen wir Ihnen gern am Telefon, woran wir zuletzt gearbeitet haben.</p>'
            '<p class="leerzustand-aktion"><a class="textlink" href="@/leistungen/">Leistungen ansehen</a></p></div>'
            '<div><p class="label">So ist jeder Bericht aufgebaut</p><ol class="bericht-schema">%s</ol></div></div>'
            ).format(e=ebene) % schema

def projekte_vorschau(von, anzahl=3):
    if not PROJEKTE:
        return leerzustand(von)
    return '<div class="projektraster">%s</div>' % "".join(projektkarte(p, von) for p in PROJEKTE[:anzahl])

def projekte_galerie(von):
    if not PROJEKTE:
        return leerzustand(von, "h2")
    teile = []
    kategorien = sorted({p["kategorie"] for p in PROJEKTE}, key=lambda k: list(KATEGORIEN).index(k) if k in KATEGORIEN else 99)
    if len(PROJEKTE) >= 4 and len(kategorien) > 1:
        optionen = ['<label><input type="radio" name="kategorie" value="alle" checked><span>Alle</span></label>']
        for k in kategorien:
            optionen.append('<label><input type="radio" name="kategorie" value="%s"><span>%s</span></label>' % (esc(k), esc(KATEGORIEN.get(k, k))))
        teile.append('<fieldset class="filter"><legend class="label">Nach Leistung filtern</legend>%s</fieldset>'
                     '<p id="filter-ansage" class="nur-screenreader" aria-live="polite"></p>' % "".join(optionen))
    teile.append('<div class="projektraster" data-projektraster>%s</div>' % "".join(projektkarte(p, von, ueberschrift="h2") for p in PROJEKTE))
    return "".join(teile)

# ------------------------------------------------------------------ Fragen
FAQ_THEMEN = [("anfrage", "Anfrage & Ablauf"), ("kosten", "Kosten & Abrechnung"),
              ("leistungen", "Leistungen & Partner"), ("daten", "Daten & Sicherheit")]

def faq_html(kategorie=None):
    fragen = [f for f in FAQ if kategorie is None or kategorie in f.get("seiten", [])]
    return '<div class="fragen">%s</div>' % "".join(
        '<details id="%s"><summary>%s</summary><div class="antwort"><p>%s</p></div></details>'
        % (esc(f["id"]), esc(f["frage"]), f["antwort"]) for f in fragen)

def faq_gruppen():
    themen = '<ul class="themen" aria-label="Themen">%s</ul>' % "".join(
        '<li><a href="#thema-%s">%s</a></li>' % (k, esc(t)) for k, t in FAQ_THEMEN)
    gruppen = []
    for k, t in FAQ_THEMEN:
        fragen = [f for f in FAQ if f.get("thema") == k]
        if not fragen: continue
        gruppen.append('<section class="fragen-gruppe raster" aria-labelledby="thema-%s"><div class="sp-kopf"><h2 id="thema-%s">%s</h2></div>'
                       '<div class="sp-inhalt"><div class="fragen">%s</div></div></section>'
                       % (k, k, esc(t), "".join('<details id="%s"><summary>%s</summary><div class="antwort"><p>%s</p></div></details>'
                                                 % (esc(f["id"]), esc(f["frage"]), f["antwort"]) for f in fragen)))
    return themen + "".join(gruppen)

def faq_jsonld(kategorie=None):
    fragen = [f for f in FAQ if kategorie is None or kategorie in f.get("seiten", [])]
    daten = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": f["frage"],
         "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"<[^>]+>", "", f["antwort"])}} for f in fragen]}
    return '<script type="application/ld+json">%s</script>' % json.dumps(daten, ensure_ascii=False)

# ------------------------------------------------------------------ Ablauf und Abschluss
ABLAUF = [
    ("Anfrage", "Per Formular, Telefon oder E-Mail. Ein paar Sätze und – wenn möglich – Fotos genügen."),
    ("Beratung", "Wir klären, was genau ansteht, und sehen uns die Situation bei Bedarf vor Ort an."),
    ("Planung & Angebot", "Sie erhalten ein schriftliches Angebot. Ist ein Partnerbetrieb beteiligt, steht das darin."),
    ("Umsetzung", "Wir führen die Arbeiten aus, stimmen Termine mit Ihnen ab und gehen das Ergebnis mit Ihnen durch."),
]

def ablauf_html():
    return ('<ol class="schritte" data-schritte>%s</ol>'
            % "".join('<li data-zeigen><h3>%s</h3><p>%s</p></li>' % (esc(t), esc(x)) for t, x in ABLAUF))

def kontaktliste():
    return ('<ul class="kontaktliste"><li><a href="tel:{{TELEFON_LINK}}">{{TELEFON}}</a></li><li><a href="mailto:{{EMAIL}}">{{EMAIL}}</a></li>'
            '<li><a href="@/kontakt/#anfrage">Mit Fotos anfragen</a></li></ul>')

def abschluss_html(titel="Was steht bei Ihnen an?", text="Erzählen Sie uns von Ihrem Vorhaben – auch wenn es nur eine kleine Arbeit ist.",
                   knopf="Unverbindlich anfragen", leistung="", schnellwahl="nein"):
    wahl = ""
    if schnellwahl == "ja":
        wahl = '<ul class="schnellwahl" aria-label="Direkt zur passenden Anfrage">%s</ul>' % "".join(
            '<li><a href="%s">%s</a></li>' % (kontakt_link(k), esc(t))
            for k, t in [("trockenbau", "Trockenbau"), ("reparatur", "Reparatur"), ("hausmeister", "Hausmeisterservice"), ("mehrere", "Noch unklar")])
    return ('<section class="abschnitt gelb abschluss" aria-labelledby="abschluss-titel"><div class="rahmen anfrageband">'
            '<div><h2 id="abschluss-titel" data-zeilen>%s</h2><p class="einleitung">%s</p>%s'
            '<div class="knopf-reihe"><a class="knopf knopf--primaer" href="%s">%s</a></div></div>%s'
            '</div></section>' % (esc(titel), esc(text), wahl, kontakt_link(leistung or None), esc(knopf), kontaktliste()))

# ------------------------------------------------------------------ Fotos und Fotobriefings
def foto(von, id, motiv, format="Querformat 3:2", licht="Tageslicht", ersatz="signet", alt=""):
    """Echtes Foto, falls vorhanden (src/assets/bilder/fotos/<id>-*.webp), sonst Ersatz + Briefing (nur Vorschau)."""
    datei = "fotos/%s.webp" % id
    if bild_vorhanden(datei):
        return '<figure class="portrait"><div class="portrait-flaeche">%s</div></figure>' % bild_html(von, datei, alt or motiv)
    if ersatz == "signet":
        flaeche = ('<div class="portrait-flaeche portrait-flaeche--signet">'
                   '<img src="@/assets/marke/signet.svg" width="72" height="72" alt="" loading="lazy"></div>')
    else:
        flaeche = '<div class="portrait-flaeche">%s</div>' % bild_html(von, ersatz, "")
    notiz = ('<!--vorschau--><p class="fotobriefing-notiz"><strong>Fotobriefing</strong>Motiv: %s · Format: %s · Licht: %s. '
             'Datei als <span class="mono">src/assets/bilder/fotos/%s-1280.webp</span> ablegen (zusätzlich -640 und -1920).</p><!--/vorschau-->'
             % (esc(motiv), esc(format), esc(licht), esc(id)))
    return '<figure class="portrait">%s%s</figure>' % (flaeche, notiz)

def einblick(von, id, motiv, format="Querformat 3:2", licht="Tageslicht"):
    datei = "fotos/%s.webp" % id
    if bild_vorhanden(datei):
        return '<li><figure class="tafel">%s<figcaption>%s</figcaption></figure></li>' % (bild_html(von, datei, motiv), esc(motiv))
    return ('<li class="fotobriefing-notiz"><strong>Fotobriefing</strong>Motiv: %s<br>Format: %s · Licht: %s<br>'
            'Datei: <span class="mono">fotos/%s-1280.webp</span></li>' % (esc(motiv), esc(format), esc(licht), esc(id)))

# ------------------------------------------------------------------ Formular
def kontaktformular():
    opt = "".join('<option value="%s" data-schluessel="%s">%s</option>' % (esc(t), k, esc(t)) for k, t in LEISTUNGEN)
    quellen = ["Google-Suche", "Google-Profil / Karte", "MyHammer", "Empfehlung", "Fahrzeug oder Flyer", "Sonstiges"]
    qopt = "".join('<option>%s</option>' % esc(x) for x in quellen)
    return ('''<form class="formular" id="anfrage" action="@/api/anfrage.php" method="post" enctype="multipart/form-data" data-anfrage novalidate>
  <div class="formular-status" role="alert" tabindex="-1"></div>
  <div class="feld">
    <label for="f-name">Name</label>
    <input id="f-name" name="name" type="text" autocomplete="name" maxlength="100" required aria-describedby="f-name-fehler">
    <p class="fehlertext" id="f-name-fehler" data-fehler-fuer="name"></p>
  </div>
  <fieldset class="feldgruppe">
    <legend>Wie erreichen wir Sie? <span class="gedaempft">Mindestens eine Angabe</span></legend>
    <div class="formular-reihe formular-reihe--zwei">
      <div class="feld">
        <label for="f-email">E-Mail</label>
        <input id="f-email" name="email" type="email" autocomplete="email" inputmode="email" maxlength="254" aria-describedby="f-email-fehler">
        <p class="fehlertext" id="f-email-fehler" data-fehler-fuer="email"></p>
      </div>
      <div class="feld">
        <label for="f-telefon">Telefon</label>
        <input id="f-telefon" name="telefon" type="tel" autocomplete="tel" inputmode="tel" maxlength="40" aria-describedby="f-telefon-fehler">
        <p class="fehlertext" id="f-telefon-fehler" data-fehler-fuer="telefon"></p>
      </div>
    </div>
    <label class="wahl" for="f-rueckruf"><input id="f-rueckruf" name="rueckruf" type="checkbox" value="ja" aria-describedby="f-rueckruf-fehler"><span>Bitte rufen Sie mich zurück<small>Dafür brauchen wir Ihre Telefonnummer.</small></span></label>
    <p class="fehlertext" id="f-rueckruf-fehler" data-fehler-fuer="rueckruf"></p>
    <div class="feld rueckruf-zeit" data-rueckruf-zeit>
      <label for="f-rueckrufzeit">Am besten erreichbar<span class="optional">optional</span></label>
      <select id="f-rueckrufzeit" name="rueckrufzeit"><option value="">Egal</option><option>Vormittags (8–12 Uhr)</option><option>Mittags (12–14 Uhr)</option><option>Nachmittags (14–18 Uhr)</option></select>
    </div>
  </fieldset>
  <div class="feld">
    <label for="f-leistung">Worum geht es?</label>
    <select id="f-leistung" name="leistung" required aria-describedby="f-leistung-fehler">
      <option value="">Bitte auswählen</option>%s
    </select>
    <p class="fehlertext" id="f-leistung-fehler" data-fehler-fuer="leistung"></p>
  </div>
  <div class="feld">
    <label for="f-nachricht">Ihr Vorhaben</label>
    <p class="hilfe" id="f-nachricht-hilfe">Was soll gemacht werden, wo, ungefähr in welchem Umfang? Stichworte reichen.</p>
    <textarea id="f-nachricht" name="nachricht" required minlength="10" maxlength="4000" aria-describedby="f-nachricht-hilfe f-nachricht-fehler"></textarea>
    <p class="fehlertext" id="f-nachricht-fehler" data-fehler-fuer="nachricht"></p>
  </div>
  <div class="feld">
    <label for="f-fotos">Fotos<span class="optional">optional</span></label>
    <p class="hilfe" id="f-fotos-hilfe">Bis zu 3 Bilder (JPEG, PNG oder WebP), zusammen höchstens 12 MB. Bitte keine Personen fotografieren. Ortsangaben in den Bilddaten können Sie vorher in der Galerie-App entfernen.</p>
    <input id="f-fotos" name="fotos[]" type="file" accept="image/jpeg,image/png,image/webp" multiple aria-describedby="f-fotos-hilfe f-fotos-fehler">
    <ul class="dateiliste" data-dateiliste aria-live="polite"></ul>
    <p class="fehlertext" id="f-fotos-fehler" data-fehler-fuer="fotos"></p>
  </div>
  <div class="formular-reihe formular-reihe--zwei">
    <div class="feld">
      <label for="f-ort">PLZ oder Ort<span class="optional">optional</span></label>
      <input id="f-ort" name="ort" type="text" autocomplete="postal-code" maxlength="100" aria-describedby="f-ort-hinweis f-ort-fehler">
      <p class="hilfe" id="f-ort-hinweis" hidden>Aus dem Einsatzgebiet übernommen – Sie können die Angabe jederzeit ändern.</p>
      <p class="fehlertext" id="f-ort-fehler" data-fehler-fuer="ort"></p>
    </div>
    <div class="feld">
      <label for="f-zeitraum">Gewünschter Zeitraum<span class="optional">optional</span></label>
      <input id="f-zeitraum" name="zeitraum" type="text" maxlength="100" placeholder="z. B. im März, flexibel" aria-describedby="f-zeitraum-fehler">
      <p class="fehlertext" id="f-zeitraum-fehler" data-fehler-fuer="zeitraum"></p>
    </div>
  </div>
  <div class="feld">
    <label for="f-quelle">Wie sind Sie auf uns aufmerksam geworden?<span class="optional">optional</span></label>
    <select id="f-quelle" name="quelle"><option value="">Keine Angabe</option>%s</select>
  </div>
  <div class="honig" aria-hidden="true">
    <label for="f-webseite">Bitte dieses Feld leer lassen</label>
    <input id="f-webseite" name="webseite" type="text" tabindex="-1" autocomplete="off">
  </div>
  <input type="hidden" name="ausfuellzeit" value="">
  <p class="datenschutz-hinweis">Wir verwenden Ihre Angaben und Fotos ausschließlich, um Ihre Anfrage zu beantworten. Details, Speicherdauer und Ihre Rechte stehen in der <a href="@/datenschutz/#anfragen">Datenschutzerklärung</a>.</p>
  <div><button class="knopf knopf--primaer" type="submit"><span class="laedt" aria-hidden="true"></span><span class="text">Anfrage senden</span></button></div>
</form>''' % (opt, qopt))

def kurzformular():
    """Kurzform der Anfrage auf der Startseite: dieselben Feldnamen, Prüfungen und dasselbe Ziel wie das große Formular
    (site.js, api/anfrage.php). Fotos, Rückrufwunsch und Zeitraum gibt es auf der Kontaktseite."""
    kurz = {"trockenbau": "Trockenbau", "reparatur": "Reparatur", "hausmeister": "Hausmeisterservice", "mehrere": "Noch unklar"}
    chips = "".join('<input type="radio" name="leistung" id="f-leistung-%s" value="%s" data-schluessel="%s"%s><label for="f-leistung-%s">%s</label>'
                    % (k, esc(t), k, " checked" if k == "mehrere" else "", k, esc(kurz[k])) for k, t in LEISTUNGEN)
    def feld(name, beschriftung, typ, auto, laenge, zusatz="", optional=False):
        return ('<div class="feld"><label for="f-%s">%s%s</label><input id="f-%s" name="%s" type="%s" autocomplete="%s" maxlength="%d"%s '
                'aria-describedby="f-%s-fehler"><p class="fehlertext" id="f-%s-fehler" data-fehler-fuer="%s"></p></div>'
                % (name, beschriftung, '<span class="optional">optional</span>' if optional else "", name, name, typ, auto, laenge, zusatz, name, name, name))
    return ('<form class="formular formular--kurz" action="@/api/anfrage.php" method="post" enctype="multipart/form-data" data-anfrage novalidate '
            'aria-labelledby="anfrage-titel"><div class="formular-status" role="alert" tabindex="-1"></div>'
            '<fieldset class="chips"><legend>Worum geht es?</legend><div>%s</div><p class="fehlertext" id="f-leistung-fehler" data-fehler-fuer="leistung"></p></fieldset>'
            '<div class="feld"><label for="f-nachricht">Ihr Vorhaben</label><textarea id="f-nachricht" name="nachricht" required minlength="10" maxlength="4000" '
            'placeholder="Was soll gemacht werden, wo, ungefähr in welchem Umfang?" aria-describedby="f-nachricht-fehler"></textarea>'
            '<p class="fehlertext" id="f-nachricht-fehler" data-fehler-fuer="nachricht"></p></div>'
            '<div class="formular-reihe formular-reihe--zwei">%s%s</div>'
            '<fieldset class="feldgruppe"><legend class="nur-screenreader">E-Mail oder Telefon, mindestens eine Angabe</legend>'
            '<div class="formular-reihe formular-reihe--zwei">%s%s</div></fieldset>'
            '<div class="honig" aria-hidden="true"><label for="f-webseite">Bitte dieses Feld leer lassen</label>'
            '<input id="f-webseite" name="webseite" type="text" tabindex="-1" autocomplete="off"></div>'
            '<input type="hidden" name="ausfuellzeit" value="">'
            '<p class="datenschutz-hinweis">E-Mail oder Telefon genügt. Wir verwenden Ihre Angaben ausschließlich, um Ihre Anfrage zu beantworten. '
            'Details stehen in der <a href="@/datenschutz/#anfragen">Datenschutzerklärung</a>.</p>'
            '<div><button class="knopf knopf--primaer" type="submit"><span class="laedt" aria-hidden="true"></span><span class="text">Anfrage senden</span></button></div></form>'
            % (chips, feld("name", "Name", "text", "name", 100, " required"), feld("ort", "PLZ oder Ort", "text", "postal-code", 100, optional=True),
               feld("email", "E-Mail", "email", "email", 254, ' inputmode="email"'), feld("telefon", "Telefon", "tel", "tel", 40, ' inputmode="tel"')))

def kontaktwege():
    return ('<ul class="kontaktwege">'
            '<li><span class="art">Telefon</span><a href="tel:{{TELEFON_LINK}}">{{TELEFON}}</a><br><span class="gedaempft mono">{{TELEFONZEITEN}}</span></li>'
            '<li><span class="art">E-Mail</span><a href="mailto:{{EMAIL}}">{{EMAIL}}</a></li>'
            '<!--opt:WHATSAPP--><li><span class="art">WhatsApp</span><a href="https://wa.me/{{WHATSAPP}}" rel="noopener">Nachricht schreiben</a>'
            '<br><span class="gedaempft mono">Ihre Nachricht wird über WhatsApp (Meta) übertragen.</span></li><!--/opt:WHATSAPP-->'
            '<li><span class="art">Einsatzgebiet</span><span>{{EINSATZGEBIET}}<br><a class="textlink" href="@/einsatzgebiet/">Alle Orte ansehen</a></span></li>'
            '<li><span class="art">Anschrift</span><span>{{STRASSE}}<br>{{PLZ_ORT}}</span></li>'
            '</ul>')

# ------------------------------------------------------------------ Einsatzgebiet (data/einsatzgebiet.json)
def ort_name(o):
    """Ortsname ohne Klammerzusatz („Metzingen (Landkreis Reutlingen)“ → „Metzingen“, „Wernau (Neckar)“ bleibt)."""
    return re.sub(r"\s*\(Landkreis [^)]*\)$", "", o["name"])

def such_text(*teile):
    """Suchschlüssel für die Ortssuche: klein, Umlaute ausgeschrieben (site.js normalisiert die Eingabe genauso)."""
    s = " ".join(teile).lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9 ]+", " ", s)

def anfrage_link(ort=None, plz=None, kreis=None):
    """Link ins Anfrageformular: ?ort=…&plz=…#anfrage bzw. ?kreis=…#anfrage. site.js prüft die Werte und füllt
    damit das Feld „PLZ oder Ort“; ohne JavaScript bleibt es ein normaler Link zur Kontaktseite."""
    teile = [("ort", ort), ("plz", plz), ("kreis", kreis)]
    abfrage = "&amp;".join("%s=%s" % (k, urllib.parse.quote(v)) for k, v in teile if v)
    return "@/kontakt/" + ("?" + abfrage if abfrage else "") + "#anfrage"

def plz_geprueft(o):
    """PLZ eines Orts gilt erst als geprüft, wenn data/einsatzgebiet.json es sagt (je Ort oder für die ganze Datei)."""
    return bool(o.get("plz_geprueft", EINSATZ.get("plz_geprueft", False)))

def plz_fest(o):
    """Die PLZ, die automatisch eingetragen werden darf: nur eine einzige, geprüfte."""
    plz = o.get("plz", [])
    return plz[0] if len(plz) == 1 and plz_geprueft(o) else None

def ort_ziel(o, kreis=None):
    return anfrage_link(ort=ort_name(o), plz=plz_fest(o))

def km_zum_mittelpunkt(o):
    m = EINSATZ["mittelpunkt"]
    return int(round(zg.luftlinie_km((m["breite"], m["laenge"]), (o["breite"], o["laenge"]))))

def einsatz_orte_html():
    """Ortsliste: Stadtbezirke, dann je Landkreis. Jeder Ort ist ein Link ins Formular („Projekt in … anfragen“), dazu
    seine Postleitzahlen als eigene Links – der Besucher wählt seine PLZ selbst; automatisch eingetragen wird sie nur,
    wenn sie eindeutig und geprüft ist. Ohne JavaScript und ohne Karte vollständig nutzbar."""
    def eintrag(anzeige, ort, plz_liste=(), fest=None, kreis_name=""):
        haupt = ('<a class="ort-link" href="%s" aria-label="Projekt in %s anfragen">%s</a>'
                 % (anfrage_link(ort=ort, plz=fest), esc(ort), esc(anzeige)))
        zusatz = ""
        if plz_liste and not fest:
            zusatz = '<span class="ort-plz">%s</span>' % "".join(
                '<a href="%s" aria-label="Projekt in %s anfragen, Postleitzahl %s">%s</a>' % (anfrage_link(ort=ort, plz=z), esc(ort), z, z)
                for z in plz_liste)
        elif fest:
            zusatz = '<span class="ort-plz ort-plz--fest">%s</span>' % fest
        return '<li class="ort-eintrag" data-suche="%s">%s%s</li>' % (esc(such_text(anzeige, ort, kreis_name, *plz_liste)), haupt, zusatz)
    bezirke = "".join(eintrag(b, b if b.startswith("Stuttgart") else "Stuttgart-" + b, kreis_name="Stuttgart") for b in EINSATZ["stadtbezirke"])
    bloecke = ['<div class="ortsgruppe" id="kreis-stuttgart"><h3>Stuttgart</h3><p class="gedaempft">Alle %d Stadtbezirke – '
               'die Postleitzahl ergänzen Sie im Formular.</p><ul class="ortsliste">%s</ul></div>' % (len(EINSATZ["stadtbezirke"]), bezirke)]
    for k in EINSATZ["kreise"]:
        punkte = "".join(eintrag(o["name"], ort_name(o), o.get("plz", []), plz_fest(o), k["name"]) for o in k["orte"])
        kreislink = ""
        if k["id"] != "rand":
            kreislink = ('<a class="textlink kreis-link" href="%s">Projekt im %s anfragen</a>'
                         % (anfrage_link(kreis=k["name"]), esc(k["name"])))
        bloecke.append('<div class="ortsgruppe" id="kreis-%s"><h3>%s</h3><ul class="ortsliste">%s</ul>%s</div>'
                       % (k["id"], esc(k["name"]), punkte, kreislink))
    return '<div class="ortsgruppen" data-ortsgruppen>%s</div>' % "".join(bloecke)

def ort_suche_html():
    """Suchfeld für die Ortsliste – nur mit JavaScript sichtbar (ohne ist die Liste vollständig ausgeklappt)."""
    return ('<div class="ort-suche" data-ort-suche hidden><label for="ort-suche-eingabe">Ort, Stadtbezirk oder PLZ suchen</label>'
            '<input id="ort-suche-eingabe" type="search" autocomplete="off" spellcheck="false" placeholder="z. B. Kornwestheim" '
            'aria-describedby="ort-suche-stand"><p class="ort-suche-stand" id="ort-suche-stand" aria-live="polite"></p>'
            '<p class="ort-suche-leer" hidden>Kein Ort gefunden. Gehört Ihr Ort trotzdem dazu? '
            '<a class="textlink" href="%s" data-ort-suche-anfrage>Fragen Sie einfach an</a></p></div>'
            % anfrage_link())

def einsatz_karte_html():
    return ('<figure class="tafel tafel--karte" data-einsatzkarte><div class="tafel-flaeche">%s</div><figcaption>%s</figcaption></figure>'
            % (zg.einsatzkarte(EINSATZ, ort_ziel, km_zum_mittelpunkt, plz_geprueft, anfrage_link(ort=EINSATZ["mittelpunkt"]["name"])),
               esc("Schematische Karte: Luftlinie ab %s-Mitte, Lage der Orte vereinfacht. Ort anklicken oder mit den Pfeiltasten "
                   "wählen – darunter erscheint die Anfrage für diesen Ort. Alle Orte stehen auch in der Liste." % EINSATZ["mittelpunkt"]["name"])))

def kreis_filter_html():
    knoepfe = ['<button type="button" aria-pressed="false" data-kreis="%s">%s</button>' % (k["id"], esc(k["name"].replace("Landkreis ", "Kreis ")))
               for k in EINSATZ["kreise"]]
    return ('<div class="kreis-filter" role="group" aria-label="Landkreis wählen" data-kreis-filter>%s</div>' % "".join(knoepfe))

def ort_auswahl_html():
    """Feld für die aktuelle Auswahl (Ort oder Landkreis) mit der passenden Anfrage. Ohne JavaScript ein Hinweis."""
    kreise = {k["id"]: {"name": k["name"], "kreis": k["id"] != "rand", "orte": [ort_name(o) for o in k["orte"]]} for k in EINSATZ["kreise"]}
    return ('<div class="ort-auswahl" data-ort-auswahl data-kontakt="@/kontakt/#anfrage" data-gebiet="%s" aria-live="polite">'
            '<p class="ort-auswahl-leer">Wählen Sie Ihren Ort – auf der Karte, über einen Landkreis oder in der Liste weiter unten. '
            'Die Anfrage öffnet sich dann mit Ihrem Ort.</p></div>'
            % esc(json.dumps({"kreise": kreise}, ensure_ascii=False, separators=(",", ":"), sort_keys=True)))

def plz_pruefer_html():
    """Postleitzahl prüfen: bekannte PLZ → Ort und Entfernung, dann weiter ins Formular (die eingegebene PLZ wird
    übernommen, der Ort nur, wenn die Zuordnung geprüft ist). Ohne JavaScript geht die Eingabe direkt ins Formular."""
    m = EINSATZ["mittelpunkt"]
    orte = {z: [m["name"], 0, 1 if EINSATZ.get("plz_geprueft") else 0] for z in m.get("plz", [])}
    for k in EINSATZ["kreise"]:
        for o in k["orte"]:
            for z in o.get("plz", []):
                orte[z] = [ort_name(o), km_zum_mittelpunkt(o), 1 if plz_geprueft(o) else 0]
    return ('<form class="plz-pruefer" action="@/kontakt/#anfrage" method="get" data-plz-pruefer data-orte="%s">'
            '<label for="plz-eingabe">Liegt Ihr Objekt im Einsatzgebiet?</label>'
            '<p class="hilfe" id="plz-hilfe">Postleitzahl eingeben – wir zeigen sofort, ob sie dazugehört, und tragen sie ins '
            'Anfrageformular ein.</p>'
            '<div class="plz-zeile"><input id="plz-eingabe" name="plz" type="text" inputmode="numeric" autocomplete="postal-code" '
            'maxlength="5" pattern="[0-9]{5}" placeholder="z. B. 70563" required aria-describedby="plz-hilfe plz-ergebnis">'
            '<button class="knopf knopf--primaer" type="submit">Prüfen</button></div>'
            '<div class="plz-ergebnis" id="plz-ergebnis" aria-live="polite" data-plz-ergebnis></div></form>'
            % esc(json.dumps(orte, ensure_ascii=False, separators=(",", ":"), sort_keys=True)))

# Kurzer Abschnitt für die Leistungsseiten: eigene Überschrift und eigener Satz je Seite (Attribute), dazu die
# größeren Orte und der Link zur Seite Einsatzgebiet. Kein austauschbarer Textbaustein mit Ortsnamen-Liste.
EINSATZ_KURZ = ["Esslingen", "Ludwigsburg", "Böblingen", "Sindelfingen", "Leonberg", "Fellbach", "Waiblingen", "Filderstadt"]

def einsatz_band_html(titel, text):
    return ('<section class="abschnitt abschnitt--linie einsatz-band" aria-labelledby="einsatz-titel"><div class="rahmen raster">'
            '<div class="sp-kopf"><h2 id="einsatz-titel">%s</h2></div>'
            '<div class="sp-inhalt"><p class="einleitung">%s</p><ul class="ortsliste ortsliste--kurz" aria-label="Größere Orte im Einsatzgebiet">%s</ul>'
            '<a class="textlink" href="@/einsatzgebiet/">Alle Orte im Einsatzgebiet</a></div>'
            '</div></section>' % (esc(titel), esc(text), "".join("<li>%s</li>" % o for o in ["Stuttgart"] + EINSATZ_KURZ)))

def dienst_jsonld(meta):
    """Service-Daten je Leistungsseite (Kopfdatum 'dienst: Name | Leistungsart'). Anbieter verweist auf das
    Unternehmen (@id wie in firmendaten.jsonld_firma), Gebiet aus data/einsatzgebiet.json."""
    name, _, art = meta["dienst"].partition("|")
    pfad = meta["pfad"]
    d = {"@context": "https://schema.org", "@type": "Service", "@id": "https://{{DOMAIN}}/%s#leistung" % pfad,
         "name": name.strip(), "serviceType": (art or name).strip(), "url": "https://{{DOMAIN}}/" + pfad,
         "description": meta["beschreibung"],
         "provider": {"@type": "HomeAndConstructionBusiness", "@id": "https://{{DOMAIN}}/#firma", "name": "Gashini Dienstleistungen"},
         "areaServed": fd.gebiet_ld()}
    return '<script type="application/ld+json">%s</script>' % json.dumps(d, ensure_ascii=False)

# ------------------------------------------------------------------ Netzwerk-Geschichte (Netzwerk-Seite)
# Das Schema baut sich beim Scrollen in fünf Stufen auf (bewegung.js). Ohne JavaScript oder bei reduzierter
# Bewegung steht es vollständig da, die Schritte bleiben eine gewöhnliche Liste. Die Texte nehmen nur Aussagen
# auf, die an anderer Stelle der Seite bereits stehen – keine neuen Zusagen.
NETZ_SCHRITTE = [
    ("Ihr Vorhaben", "Eine Wand, eine Reparatur, eine Wohnung zwischen zwei Mietern – oder ein Vorhaben, bei dem mehrere Gewerke ineinandergreifen."),
    ("Ein Ansprechpartner", "Sie wenden sich an uns. Wir sehen uns das Vorhaben an und klären, welche Arbeiten wir selbst übernehmen und wo ein Fachbetrieb gebraucht wird."),
    ("Was wir selbst ausführen", "Trockenbau, Reparatur und Instandhaltung sowie Hausmeisterservice übernehmen wir selbst. Wir führen aus, wir rechnen ab, wir haften."),
    ("Wo Fachbetriebe dazukommen", "Für Arbeiten außerhalb unseres Leistungsumfangs kommen Fachbetriebe dazu. Welche das sind, klären wir im Einzelfall – die Gewerke im Schema sind Beispiele."),
    ("Wer Ihr Vertragspartner ist", "Vor Beginn steht im Angebot, wer welche Arbeiten ausführt und wer Ihr Vertragspartner ist. Sie behalten einen Ansprechpartner."),
]

def netzwerk_geschichte(titel="Vom Vorhaben zum abgestimmten Netzwerk"):
    schritte = "".join('<li class="netzstory-schritt"><span class="nr">%02d</span><h3>%s</h3><p>%s</p></li>' % (i, esc(t), esc(x))
                       for i, (t, x) in enumerate(NETZ_SCHRITTE, 1))
    return ('<section class="netzstory dunkel" aria-labelledby="netzstory-titel" data-netzstory><div class="rahmen">'
            '<div class="kopfzeile"><div><h2 id="netzstory-titel" data-zeilen>%s</h2></div></div>'
            '<div class="netzstory-raster">'
            '<figure class="netzstory-buehne netzwerk-diagramm">%s%s'
            '<p class="netzstory-legende"><span class="durchgezogen">Eigene Leistung – Ihr Vertragspartner ist Gashini</span>'
            '<span class="gestrichelt">Fachbetrieb, koordiniert oder empfohlen – wer Vertragspartner ist, wissen Sie vorher</span></p></figure>'
            '<div class="netzstory-text"><ol class="netzstory-schritte">%s</ol><span class="netzstory-fortschritt" aria-hidden="true"></span></div>'
            '</div>'
            '<p class="netzstory-hinweis">Schema. Gestrichelt: Beispiele für Gewerke, die bei einem Vorhaben dazukommen können. Welche davon wir '
            'koordinieren, klären wir im Einzelfall – eine feste Partnerliste ist damit nicht gemeint.</p>'
            '</div></section>' % (esc(titel), zg.netzwerk("breit"), zg.netzwerk("schmal"), schritte))

BAUSTEINE = {
    "netzwerk-geschichte": lambda von, a: netzwerk_geschichte(**a),
    "loch": lambda von, a: loch_html(von, a["datei"], a["alt"]),
    "anliegen": lambda von, a: anliegen_html(von),
    "leistungsband": lambda von, a: leistungsband_html(),
    "projekte-start": lambda von, a: projekte_start(von),
    "einsatzkreis": lambda von, a: zg.einsatzkreis(EINSATZ),
    "kontaktliste": lambda von, a: kontaktliste(),
    "kurzformular": lambda von, a: kurzformular(),
    "wandaufbau": lambda von, a: wandaufbau(von, **a),
    "explosion": lambda von, a: tafel(zg.explosion("ex2"), [t for t, _ in WAND_SCHRITTE], "Explosionsdarstellung, schematisch. Beispielaufbau."),
    "anwendungen": lambda von, a: anwendungen(von),
    "flicken": lambda von, a: tafel(zg.flicken(), ["Beschädigte Stelle", "Sauber ausschneiden und hinterlegen", "Plattenstück einsetzen, verschrauben, spachteln", "Schleifen – fertig für den Anstrich"],
                                    "Ausbesserung einer Wandfläche, schematisch."),
    "rundgang": lambda von, a: tafel(zg.rundgang(), ["Eingang und Briefkästen", "Treppenhaus und Beleuchtung", "Technik- und Kellerraum (Sichtkontrolle)", "Müllplatz", "Außenanlagen"],
                                     "Beispielhafter Rundgang in einem Mehrfamilienhaus, danach ein kurzes Protokoll an Sie. Umfang und Takt legen wir mit Ihnen fest."),
    "netzwerk": lambda von, a: ('<figure class="netzwerk-diagramm" data-netzwerk>%s%s<figcaption>%s</figcaption></figure>'
                                % (zg.netzwerk("breit"), zg.netzwerk("schmal"),
                                   "Schema. Gestrichelt: Beispiele für Gewerke, die bei einem Vorhaben dazukommen können. Welche davon wir koordinieren, klären wir im Einzelfall – eine feste Partnerliste ist damit nicht gemeint.")),
    "faelle": lambda von, a: faelle(von),
    "einsatzkarte": lambda von, a: einsatz_karte_html(),
    "einsatzorte": lambda von, a: einsatz_orte_html(),
    "kreis-filter": lambda von, a: kreis_filter_html(),
    "plz-pruefer": lambda von, a: plz_pruefer_html(),
    "ort-auswahl": lambda von, a: ort_auswahl_html(),
    "ort-suche": lambda von, a: ort_suche_html(),
    "einsatzgebiet-band": lambda von, a: einsatz_band_html(a["titel"], a["text"]),
    "leistungskarten": lambda von, a: leistungskarten(von, **a),
    "projekte-vorschau": lambda von, a: projekte_vorschau(von),
    "projekte-galerie": lambda von, a: projekte_galerie(von),
    "faq": lambda von, a: faq_html(a.get("seite")),
    "faq-gruppen": lambda von, a: faq_gruppen(),
    "ablauf": lambda von, a: ablauf_html(),
    "abschluss": lambda von, a: abschluss_html(**a),
    "kontaktformular": lambda von, a: kontaktformular(),
    "kontaktwege": lambda von, a: kontaktwege(),
    "foto": lambda von, a: foto(von, **a),
    "einblick": lambda von, a: einblick(von, **a),
    "kontakt-link": lambda von, a: kontakt_link(a.get("leistung"), a.get("anliegen")),
    "zeichnung": lambda von, a: ZEICHNUNGEN[a["art"]](),
    "symbolbild": lambda von, a: symbolbild_html(von, a["datei"], a["alt"], groessen=a.get("groessen", "(min-width: 900px) 50vw, 100vw"),
                                                 laden=a.get("laden", "lazy"), prioritaet=a.get("prioritaet") == "ja",
                                                 video=a.get("video"), ki=a.get("ki") == "ja", fokus=a.get("fokus")),
    "bild": lambda von, a: bild_html(von, a["datei"], a.get("alt", ""), groessen=a.get("groessen", "(min-width: 900px) 50vw, 100vw"),
                                     laden=a.get("laden", "lazy"), prioritaet=a.get("prioritaet") == "ja"),
}
ZEICHNUNGEN = {"flicken-einzeln": zg.flicken_einzeln, "rundgang": zg.rundgang, "explosion": zg.explosion, "flicken": zg.flicken}

def bausteine_einsetzen(text, von):
    def ersetzen(m):
        name, rest = m.group(1), m.group(2) or ""
        args = dict(re.findall(r'(\w+)="([^"]*)"', rest))
        if name not in BAUSTEINE:
            raise SystemExit("Unbekannter Baustein [[%s]] in Seite %s" % (name, von))
        return BAUSTEINE[name](von, args)
    return re.sub(r"\[\[([\w-]+)((?:\s+\w+=\"[^\"]*\")*)\s*\]\]", ersetzen, text)

def redaktion_umformen(text):
    """<p class="redaktion">…</p> wird zur aufklappbaren Randnotiz. Text und Klasse bleiben für die Produktionssperre erhalten."""
    return re.sub(r'<p class="redaktion">(.*?)</p>',
                  r'<details class="redaktion"><summary>Offener Punkt</summary><p>\1</p></details>', text, flags=re.S)

# ------------------------------------------------------------------ Seitengerüst
UNTERMENUE = [("leistungen/trockenbau/", "Trockenbau &amp; Innenausbau", "Trennwände, Vorsatzschalen, Decken"),
              ("leistungen/reparatur-und-instandhaltung/", "Reparatur &amp; Instandhaltung", "Ausbessern, einstellen, montieren"),
              ("leistungen/hausmeisterservice/", "Hausmeisterservice", "Rundgänge, Pflege, Mieterwechsel")]

def kopfbereich(aktiv, pfad=""):
    """Kopf mit Hauptnavigation. Desktop: Leistungen mit Untermenü; mobil: Vollbild-Menü mit allen Zielen."""
    def oben(ziel, text):
        # "page" nur auf der Seite selbst, "true" für den Bereich (z. B. Leistungen auf einer Leistungsseite)
        strom = ' aria-current="page"' if ziel == pfad else ' aria-current="true"' if ziel == aktiv else ""
        return '<a href="@/%s"%s>%s</a>' % (ziel, strom, text)
    unter = "".join('<li><a href="@/%s"%s><strong>%s</strong><span>%s</span></a></li>'
                    % (z, ' aria-current="page"' if z == pfad else "", t, b) for z, t, b in UNTERMENUE)
    unter += '<li class="alle"><a href="@/leistungen/">Alle Leistungen im Überblick</a></li>'
    punkte = ('<li class="hat-unter">%s'
              '<button class="unter-knopf" type="button" aria-expanded="false" aria-controls="untermenue-leistungen">'
              '<span class="nur-screenreader">Untermenü Leistungen</span>'
              '<svg viewBox="0 0 10 10" aria-hidden="true" focusable="false"><path d="M1.5 3.5 5 7l3.5-3.5"/></svg></button>'
              '<ul class="untermenue" id="untermenue-leistungen">%s</ul></li>' % (oben("leistungen/", "Leistungen"), unter))
    for ziel, text in NAV[1:]:
        punkte += "<li>%s</li>" % oben(ziel, text)
    punkte = punkte.replace('<li><a href="@/kontakt/"', '<li class="nav-nur-mobil">%s</li><li><a href="@/kontakt/"' % oben("fragen/", "Fragen &amp; Ablauf"), 1)
    return '''<a class="sprunglink" href="#inhalt">Zum Inhalt springen</a>
<header class="kopf">
  <div class="rahmen kopf-innen">
    <a class="marke" href="@/" aria-label="Gashini Dienstleistungen – Startseite"><img class="marke-voll" src="@/assets/marke/logo-hauptvariante-klein.svg" width="329" height="100" alt=""><img class="marke-kompakt" src="@/assets/marke/logo-kompakt.svg" width="546" height="74" alt=""></a>
    <button class="menue-knopf" type="button" aria-expanded="false" aria-controls="hauptnav"><span class="striche" aria-hidden="true"></span><span class="text">Menü</span></button>
    <nav class="hauptnav" id="hauptnav" aria-label="Hauptnavigation">
      <ul>%s</ul>
      <div class="hauptnav-fuss">
        <a class="knopf knopf--primaer" href="@/kontakt/#anfrage">Anfrage stellen</a>
        <a class="knopf knopf--sekundaer" href="tel:{{TELEFON_LINK}}">{{TELEFON}}</a>
        <p class="einsatz"><a href="@/einsatzgebiet/">Einsatzgebiet: {{EINSATZGEBIET}}</a></p>
      </div>
    </nav>
    <div class="kopf-aktion">
      <a class="kopf-telefon" href="tel:{{TELEFON_LINK}}">{{TELEFON}}</a>
      <a class="knopf knopf--primaer" href="@/kontakt/#anfrage">Anfragen</a>
    </div>
  </div>
</header>''' % punkte

FUSS = '''<footer class="fuss">
  <div class="rahmen">
    <div class="fuss-raster">
      <div class="fuss-marke">
        <img src="@/assets/marke/logo-hauptvariante-negativ.svg" width="329" height="100" alt="Gashini Dienstleistungen – Trockenbau, Innenausbau, Renovierung">
        <p>Trockenbau, Hausmeisterservice und Arbeiten rund um Ihre Immobilie in Stuttgart und Umgebung – persönlich betreut, bei Bedarf mit Partnerbetrieben abgestimmt.</p>
      </div>
      <div>
        <h2>Leistungen</h2>
        <ul>
          <li><a href="@/leistungen/trockenbau/">Trockenbau &amp; Innenausbau</a></li>
          <li><a href="@/leistungen/reparatur-und-instandhaltung/">Reparatur &amp; Instandhaltung</a></li>
          <li><a href="@/leistungen/hausmeisterservice/">Hausmeisterservice</a></li>
          <li><a href="@/netzwerk/">Netzwerk &amp; Zusammenarbeit</a></li>
        </ul>
      </div>
      <div>
        <h2>Unternehmen</h2>
        <ul>
          <li><a href="@/projekte/">Projekte</a></li>
          <li><a href="@/ueber-uns/">Über uns</a></li>
          <li><a href="@/fragen/">Fragen &amp; Ablauf</a></li>
          <li><a href="@/einsatzgebiet/">Einsatzgebiet Stuttgart &amp; Umgebung</a></li>
          <!--opt:MYHAMMER_URL--><li><a href="{{MYHAMMER_URL}}" rel="noopener">Profil auf MyHammer</a></li><!--/opt:MYHAMMER_URL-->
          <!--opt:GOOGLE_PROFIL_URL--><li><a href="{{GOOGLE_PROFIL_URL}}" rel="noopener">Google-Unternehmensprofil</a></li><!--/opt:GOOGLE_PROFIL_URL-->
        </ul>
      </div>
      <div>
        <h2>Kontakt</h2>
        <ul>
          <li><a href="tel:{{TELEFON_LINK}}">{{TELEFON}}</a></li>
          <li><a href="mailto:{{EMAIL}}">{{EMAIL}}</a></li>
          <li>{{STRASSE}}<br>{{PLZ_ORT}}</li>
        </ul>
      </div>
    </div>
    <div class="fuss-unten">
      <span>© <span id="jahr">2026</span> Gashini Dienstleistungen · {{INHABER}}</span>
      <span><a href="@/impressum/">Impressum</a> · <a href="@/datenschutz/">Datenschutz</a></span>
    </div>
  </div>
</footer>'''

# Feste Schnellkontakt-Leiste am unteren Rand (nur schmale Bildschirme). Auf den
# Kontaktseiten entfällt sie: Dort steht das Formular bereits, und beim Tippen
# würde die Leiste Eingabefelder verdecken.
KONTAKTLEISTE = '''
<nav class="kontaktleiste" aria-label="Schnellkontakt">
  <a class="knopf knopf--sekundaer" href="tel:{{TELEFON_LINK}}">Anrufen</a>
  <a class="knopf knopf--primaer" href="@/kontakt/#anfrage">Anfragen</a>
</nav>'''

def brotkrumen_html(kette):
    if not kette:
        return "", ""
    punkte = ['<li><a href="@/">Start</a></li>']
    ld = [{"@type": "ListItem", "position": 1, "name": "Start", "item": "https://{{DOMAIN}}/"}]
    for i, (name, ziel) in enumerate(kette, start=2):
        if ziel:
            punkte.append('<li><a href="@/%s">%s</a></li>' % (ziel, esc(name)))
        else:
            punkte.append('<li aria-current="page">%s</li>' % esc(name))
        eintrag = {"@type": "ListItem", "position": i, "name": name}
        if ziel:
            eintrag["item"] = "https://{{DOMAIN}}/" + ziel
        ld.append(eintrag)
    nav = '<nav class="brotkrumen" aria-label="Brotkrumen"><ol>%s</ol></nav>' % "".join(punkte)
    jsonld = '<script type="application/ld+json">%s</script>' % json.dumps(
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": ld}, ensure_ascii=False)
    return nav, jsonld

# Tiefe im Seitenkopf: weiche Lichtflächen, Konstruktionslinien im Achsmaß und ein kurzes Band. Die Ebene liegt hinter
# dem Inhalt, ist für Hilfstechnik unsichtbar und rechts von der Textspalte; bewegung.js verschiebt die Ebenen nur bei
# Mausbewegung leicht gegeneinander (nie dauerhaft, nie bei reduzierter Bewegung, nie auf Touch-Geräten).
TIEFE = ('<div class="tiefe" aria-hidden="true" data-tiefe>'
         '<span class="tiefe-licht tiefe-licht--a" data-tiefe-ebene="1"></span>'
         '<span class="tiefe-licht tiefe-licht--b" data-tiefe-ebene="-0.6"></span>'
         '<svg class="tiefe-linien" data-tiefe-ebene="0.35" viewBox="0 0 600 400" preserveAspectRatio="none" focusable="false">'
         '<path d="M40 0V400M140 0V400M240 0V400M340 0V400M440 0V400M540 0V400M0 318H600"/>'
         '<path class="tiefe-schraeg" d="M-20 400L620 40"/></svg>'
         '</div>')

def tiefe_einsetzen(inhalt, meta):
    """Setzt die Tiefen-Ebene in den Seitenkopf (Startseite: Bühne). Nicht auf Seiten ohne Bewegung und nicht auf den
    Kontaktseiten – dort steht das Formular im Mittelpunkt."""
    if meta.get("bewegung", "ja") == "nein" or meta["pfad"].startswith("kontakt/"):
        return inhalt
    return re.sub(r'(<(?:header|section) class="(?:seitenkopf|buehne)\b[^"]*"[^>]*>)', lambda m: m.group(1) + TIEFE, inhalt, count=1)

def skripte(meta):
    """Skripte je Seite. GSAP nur dort, wo Bewegung vorgesehen ist; Flip nur für die Projektübersicht."""
    teile = ['<script src="@/assets/js/frueh.js"></script>', '<script src="@/assets/js/site.js" defer></script>']
    if meta.get("bewegung", "ja") != "nein":
        plugins = ["gsap", "ScrollTrigger", "SplitText", "DrawSVGPlugin"]
        if "flip" in meta.get("skripte", ""):
            plugins.append("Flip")
        teile += ['<script src="@/assets/js/vendor/%s.min.js" defer></script>' % p for p in plugins]
        teile.append('<script src="@/assets/js/bewegung.js" defer></script>')
    return "\n".join(teile)

def seite_rendern(meta, inhalt, quelle):
    pfad = meta["pfad"]
    indexieren = meta.get("indexieren", "ja") == "ja"
    krumen = []
    if meta.get("brotkrumen"):
        for teil in meta["brotkrumen"].split("|"):
            name, _, ziel = teil.strip().partition("=")
            krumen.append((name.strip(), ziel.strip()))
    krumen_nav, krumen_ld = brotkrumen_html(krumen)
    inhalt = inhalt.replace("[[brotkrumen]]", krumen_nav)
    inhalt = bausteine_einsetzen(inhalt, pfad)
    inhalt = redaktion_umformen(inhalt)
    inhalt = tiefe_einsetzen(inhalt, meta)
    zusatz_kopf = krumen_ld
    if "faq_jsonld" in meta:
        zusatz_kopf += faq_jsonld(meta["faq_jsonld"] or None)
    if meta.get("jsonld") == "firma":
        zusatz_kopf += "<!--@jsonld-firma-->"
    if meta.get("dienst"):
        zusatz_kopf += dienst_jsonld(meta)
    vorladen = vorlade_html(meta["vorladen"] + ".webp", "(min-width: 1000px) 50vw, 100vw") if meta.get("vorladen") else ""
    if meta.get("vorladen_datei"):   # Bild in einer Zeichnung (Bühne): genau eine Datei, kein srcset möglich
        vorladen = '<link rel="preload" as="image" type="image/webp" href="@/assets/bilder/%s" fetchpriority="high">\n' % meta["vorladen_datei"]
    kanonisch = "" if pfad == "404.html" else '<link rel="canonical" href="https://{{DOMAIN}}/%s">\n' % pfad
    robots = "" if indexieren else '<meta name="robots" content="noindex, follow">\n'
    leiste = not pfad.startswith("kontakt/")
    dokument = '''<!DOCTYPE html>
<!-- Generiert aus %s durch scripts/build-site.py. Änderungen in dieser Datei gehen beim nächsten Build verloren. -->
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s</title>
<meta name="description" content="%s">
%s%s<meta property="og:type" content="website">
<meta property="og:locale" content="de_DE">
<meta property="og:site_name" content="Gashini Dienstleistungen">
<meta property="og:title" content="%s">
<meta property="og:description" content="%s">
<meta property="og:url" content="https://{{DOMAIN}}/%s">
<meta name="theme-color" content="#FFFFFF">
<link rel="icon" href="@/favicon.ico" sizes="48x48">
<link rel="icon" href="@/assets/icon/icon-g.svg" type="image/svg+xml">
<link rel="icon" href="@/assets/icon/icon-g-32.png" type="image/png" sizes="32x32">
<link rel="apple-touch-icon" href="@/assets/icon/icon-g-180.png">
<link rel="manifest" href="@/manifest.webmanifest">
<link rel="preload" href="@/assets/fonts/archivo-var.woff2" as="font" type="font/woff2" crossorigin>
%s<link rel="stylesheet" href="@/assets/css/site.css">
%s
%s
</head>
<body%s>
%s
<main id="inhalt" tabindex="-1">
%s
</main>
%s
</body>
</html>
''' % (quelle, esc(meta["titel"]), esc(meta["beschreibung"]), kanonisch, robots,
       esc(meta.get("og_titel", meta["titel"])), esc(meta["beschreibung"]), "" if pfad == "404.html" else pfad,
       vorladen, skripte(meta), zusatz_kopf, "" if leiste else ' class="ohne-leiste"',
       kopfbereich(meta.get("nav", ""), pfad), inhalt.strip(), FUSS + (KONTAKTLEISTE if leiste else ""))
    von = pfad if pfad != "404.html" else ""
    dokument = srcset_aufloesen(links_aufloesen(dokument, von), von)
    ziel = os.path.join(OUT, pfad, "index.html") if not pfad.endswith(".html") else os.path.join(OUT, pfad)
    schreiben(ziel, dokument)
    return pfad, indexieren

# ------------------------------------------------------------------ Seiten aus Fragmenten
def fragment_lesen(datei):
    text = lesen(datei)
    m = re.match(r"\s*<!--(.*?)-->\s*", text, re.S)
    if not m:
        raise SystemExit("Kopfdaten fehlen in " + datei)
    meta = {}
    for zeile in m.group(1).strip().splitlines():
        if ":" in zeile:
            k, _, v = zeile.partition(":")
            meta[k.strip()] = v.strip()
    for pflicht in ("titel", "beschreibung", "pfad"):
        if pflicht not in meta:
            raise SystemExit("Kopfdatum '%s' fehlt in %s" % (pflicht, datei))
    if meta["pfad"] == "/":
        meta["pfad"] = ""
    return meta, text[m.end():]

def projektseite(p):
    pfad = "projekte/%s/" % p["slug"]
    bilder = p["bilder"]
    titelbild = next((b for b in bilder if b.get("rolle") == "titel"), bilder[0])
    vorher = next((b for b in bilder if b.get("rolle") == "vorher"), None)
    nachher = next((b for b in bilder if b.get("rolle") == "nachher"), None)
    prozess = [b for b in bilder if b.get("rolle") in ("prozess", "galerie")]
    hinweis = ('<p class="redaktion">Beispieldaten – dieses Projekt ist ein Entwurf zur Darstellung der Seite und kein '
               'tatsächlich ausgeführter Auftrag. Es erscheint nicht im Produktions-Build.</p>') if p["_entwurf"] else ""
    tabelle = [("Leistung", KATEGORIEN.get(p["kategorie"], p["kategorie"])),
               ("Region", p.get("region") or "—"),
               ("Ausgeführt durch", AUSFUEHRUNG.get(p.get("ausfuehrung"), "—")),
               ("Zeitraum", p.get("datum") or "—")]
    teile = ['<header class="seitenkopf"><div class="rahmen">[[brotkrumen]]<h1 data-zeilen>%s</h1>'
             '<p class="einleitung">%s</p>%s</div></header>'
             % (esc(p["titel"]), esc(p["kurztext"]), hinweis)]
    teile.append('<section class="abschnitt abschnitt--eng" aria-label="Titelbild"><div class="rahmen"><figure class="projekt-titelbild" data-enthuellen>%s<figcaption>%s</figcaption></figure></div></section>'
                 % (bild_html(pfad, titelbild["datei"], titelbild["alt"], laden="eager", groessen="100vw"), esc(titelbild.get("unterschrift", ""))))
    bericht = []
    def abschnitt(titel, inhalt):
        if inhalt: bericht.append('<section><h2>%s</h2><div>%s</div></section>' % (titel, inhalt))
    abschnitt("Ausgangssituation", "<p>%s</p>" % esc(p["ausgangssituation"]) if p.get("ausgangssituation") else "")
    abschnitt("Aufgabenstellung", "<p>%s</p>" % esc(p["aufgabenstellung"]) if p.get("aufgabenstellung") else "")
    arbeiten = p.get("arbeiten") or p.get("leistungsumfang") or []
    abschnitt("Ausgeführte Arbeiten", '<ul class="aufzaehlung">%s</ul>' % "".join("<li>%s</li>" % esc(x) for x in arbeiten) if arbeiten else "")
    abschnitt("Vorgehen", "<p>%s</p>" % esc(p["vorgehen"]) if p.get("vorgehen") else "")
    if prozess:
        eintraege = "".join('<li><a href="@/assets/bilder/%s" data-gross="@/assets/bilder/%s" data-alt="%s" data-text="%s">%s<span class="nur-screenreader">Bild vergrößern</span></a></li>'
                            % (esc(b["datei"]), esc(b["datei"]), esc(b["alt"]), esc(b.get("unterschrift", "")),
                               bild_html(pfad, b["datei"], b["alt"], groessen="(min-width: 900px) 20vw, 50vw")) for b in prozess)
        abschnitt("Prozessbilder", '<ul class="bilderreihe">%s</ul>' % eintraege)
    abschnitt("Ergebnis", "<p>%s</p>" % esc(p["ergebnis"]) if p.get("ergebnis") else "")
    daten = '<table class="datentabelle"><caption class="nur-screenreader">Projektdaten</caption>%s</table>' % "".join(
        '<tr><th scope="row">%s</th><td>%s</td></tr>' % (esc(k), esc(v)) for k, v in tabelle)
    teile.append('<section class="abschnitt abschnitt--eng" aria-label="Projektbericht"><div class="rahmen raster"><div class="sp-text projektbericht">%s</div>'
                 '<div class="sp-rand-r"><div class="projekt-daten"><p class="label">Projektdaten</p>%s</div></div></div></section>'
                 % ("".join(bericht), daten))
    if vorher and nachher:
        teile.append('''<section class="abschnitt abschnitt--eng abschnitt--linie" aria-labelledby="vergleich-titel"><div class="rahmen raster"><div class="sp-breit">
<h2 id="vergleich-titel">Vorher und nachher</h2>
<figure class="vergleich">
  <div class="vergleich-buehne">%s%s<span class="vergleich-linie" aria-hidden="true"></span>
    <span class="vergleich-etikett vergleich-etikett--vorher" aria-hidden="true">Vorher</span><span class="vergleich-etikett vergleich-etikett--nachher" aria-hidden="true">Nachher</span></div>
  <label class="nur-screenreader" for="vergleich-%s">Anteil des Vorher-Bildes</label>
  <input class="vergleich-regler" id="vergleich-%s" type="range" min="0" max="100" value="50">
  <figcaption>Regler verschieben, um Vorher- und Nachher-Zustand zu vergleichen. %s</figcaption>
</figure></div></div></section>''' % (bild_html(pfad, nachher["datei"], "Nachher: " + nachher["alt"], klasse="vergleich-nachher"),
                                  bild_html(pfad, vorher["datei"], "Vorher: " + vorher["alt"], klasse="vergleich-vorher"),
                                  esc(p["slug"]), esc(p["slug"]), esc(nachher.get("unterschrift", ""))))
    if prozess:
        teile.append('''<dialog class="bildansicht" aria-label="Bildansicht"><figure><img src="" alt=""><figcaption></figcaption></figure>
<div class="bildansicht-steuerung"><button type="button" data-zurueck>← Vorheriges</button><span class="zaehler mono" aria-live="polite"></span>
<button type="button" data-weiter>Nächstes →</button><button type="button" data-schliessen>Schließen</button></div></dialog>''')
    schluessel = {"trockenbau": "trockenbau", "reparatur": "reparatur", "hausmeisterservice": "hausmeister"}.get(p["kategorie"], "mehrere")
    teile.append('[[abschluss titel="Ein ähnliches Vorhaben?" text="Beschreiben Sie kurz, was bei Ihnen ansteht – gern mit Fotos. Wir melden uns mit einer ersten Einschätzung." knopf="Vorhaben beschreiben" leistung="%s"]]' % schluessel)
    meta = {"titel": "%s – %s | Gashini" % (p["titel"], KATEGORIEN.get(p["kategorie"], "")),
            "beschreibung": p["kurztext"][:155], "pfad": pfad, "nav": "projekte/",
            "brotkrumen": "Projekte=projekte/ | %s" % p["titel"],
            "indexieren": "nein" if p["_entwurf"] else "ja"}
    return seite_rendern(meta, "\n".join(teile), "data/projekte.json (%s)" % p["id"])

# ------------------------------------------------------------------ Marke
# Web-Kopien aus dem Logo-Paket (brand/, Regeln: brand/markenblatt.pdf). Kopf ab 960 px: Hauptvariante klein
# (für schmale Leisten vorgesehen, mindestens 220 px breit); schmaler und beim Scrollen: Kompakt (mindestens 180 px).
MARKE_WEB = {
    "logo-hauptvariante-klein.svg": "svg/logo-hauptvariante-klein.svg",
    "logo-hauptvariante-negativ.svg": "svg/logo-hauptvariante-negativ.svg",
    "logo-kompakt.svg": "svg/logo-kompakt.svg",
    "signet.svg": "svg/signet.svg",
    "signet-512.png": "png/signet-512.png",
    "logo-email.png": "png/logo-hauptvariante-1000.png",
}

def svg_verschlanken(text):
    """Rundet nur die Koordinaten in Pfaddaten (d="…") auf zwei Nachkommastellen. Bei 1000 px Logobreite weicht
    kein Punkt um mehr als 0,02 px ab; viewBox, Maße, Verschiebungen und Farben bleiben exakt. Die Datei wird
    etwa ein Drittel so groß, die Originale in brand/ bleiben unverändert."""
    runden = lambda m: ("%.2f" % float(m.group())).rstrip("0").rstrip(".")
    return re.sub(r'\bd="([^"]*)"', lambda m: 'd="%s"' % re.sub(r"-?\d+\.\d{3,}", runden, m.group(1)), text)

# ------------------------------------------------------------------ Lauf
def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    ignorieren = ["anker.json", "HERKUNFT.md"] + ([] if ENTWUERFE else ["platzhalter"])
    shutil.copytree(os.path.join(SRC, "assets"), os.path.join(OUT, "assets"), ignore=shutil.ignore_patterns(*ignorieren))
    os.makedirs(os.path.join(OUT, "assets", "marke"))
    for ziel, quelle in MARKE_WEB.items():
        von = os.path.join(WURZEL, "brand", quelle)
        if ziel.endswith(".svg"):
            schreiben(os.path.join(OUT, "assets", "marke", ziel), svg_verschlanken(lesen(von)))
        else:
            shutil.copy(von, os.path.join(OUT, "assets", "marke", ziel))
    # Website-Icon nur aus dem G (scripts/werkzeuge/3d/icon-g.mjs); das Signet-Favicon des Logo-Pakets bleibt für Druck & Co.
    shutil.copy(os.path.join(SRC, "assets", "icon", "favicon.ico"), os.path.join(OUT, "favicon.ico"))
    # Web-Manifest: Name und G-Icons (192/512) für Home-Bildschirm und Android; keine App-Funktionen
    schreiben(os.path.join(OUT, "manifest.webmanifest"), json.dumps({
        "name": "Gashini Dienstleistungen", "short_name": "Gashini", "start_url": "./", "display": "browser",
        "background_color": "#F4F2ED", "theme_color": "#1E2124",
        "icons": [{"src": "assets/icon/icon-g-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
                  {"src": "assets/icon/icon-g-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]},
        ensure_ascii=False, indent=1) + "\n")
    shutil.copytree(os.path.join(SRC, "api"), os.path.join(OUT, "api"),
                    ignore=shutil.ignore_patterns("konfiguration*.php", "*.log"))
    shutil.copy(os.path.join(SRC, "server", "htaccess"), os.path.join(OUT, ".htaccess"))

    sitemap = []
    for datei in sorted(os.listdir(os.path.join(SRC, "seiten"))):
        if not datei.endswith(".html"):
            continue
        meta, inhalt = fragment_lesen(os.path.join(SRC, "seiten", datei))
        pfad, idx = seite_rendern(meta, inhalt, "src/seiten/" + datei)
        if idx and pfad != "404.html":
            sitemap.append((pfad, meta.get("prioritaet", "0.6")))
    for p in PROJEKTE:
        pfad, idx = projektseite(p)
        if idx:
            sitemap.append((pfad, "0.5"))

    zeilen = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for pfad, prio in sorted(sitemap):
        zeilen.append("  <url><loc>https://{{DOMAIN}}/%s</loc><lastmod>{{STAND_ISO}}</lastmod><priority>%s</priority></url>" % (pfad, prio))
    zeilen.append("</urlset>")
    schreiben(os.path.join(OUT, "sitemap.xml"), "\n".join(zeilen) + "\n")
    schreiben(os.path.join(OUT, "robots.txt"), "User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: https://{{DOMAIN}}/sitemap.xml\n")

    for w in warnungen:
        print("WARNUNG:", w, file=sys.stderr)
    print("web/ erzeugt: %d Seiten, %d Projekte%s, Linkstil: %s"
          % (len(sitemap), len(PROJEKTE), " (inkl. Entwürfe)" if ENTWUERFE else "", LINKSTIL))

if __name__ == "__main__":
    main()

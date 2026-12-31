# Polestar MQTT (LoxBerry-Plugin)

Reine Protokollbrücke **Polestar-Cloud <-> MQTT**. Die Entscheidungslogik bleibt in Loxone.
Das Plugin nutzt die **inoffizielle**, per Reverse Engineering gewonnene Polestar-API
([kildahldev/unofficial-polestar-api](https://github.com/kildahldev/unofficial-polestar-api), MIT)
und kann deshalb jederzeit brechen. Die Bibliothek lässt sich im Reiter *Update* getrennt vom Plugin aktualisieren.

Privates Community-Plugin: Es steht in keiner Verbindung zu Polestar, Volvo oder Loxone. Das Polestar-Emblem im
Plugin-Icon dient nur der Kennzeichnung, siehe markenrechtlicher Hinweis in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

**Status:** noch nicht mit einem echten Fahrzeug getestet (Polestar 4 in Auslieferung). Bis dahin als Vorabversion
veröffentlicht.

## Einrichtung
1. Plugin installieren: in LoxBerry unter *Plugin-Verwaltung* die ZIP-URL des neuesten
   [Releases](https://github.com/Holzmusik/LoxBerry-Plugin-PolestarMQTT/releases) angeben (Python-Umgebung und Bibliothek werden automatisch angelegt; bei zu altem System-Python lädt das Plugin ein eigenes).
2. Reiter *Einstellungen* (SecurePIN): Polestar ID und Passwort eintragen, speichern.
3. Im Kopf der Seite **Starten**. Ohne Zugangsdaten startet die Bridge nicht.
4. Im MQTT Gateway V2 unter *Subscriptions* die Gruppe `polestar` suchen und die gewünschten Datenpunkte anhaken
   (der Gateway erkennt die Topics selbst, nichts von Hand eintragen). Der Reiter *Fahrzeug* hat dafür einen Direktlink.
5. Optional unter *Einstellungen → Fahrzeuge* je Fahrzeug eine **Kennung** (z. B. `p4`), einen **Anzeigenamen**
   (frei mit Groß-/Kleinschreibung, nur für die Plugin-Seite, die Topics behalten die Kennung), die **VIN** und ein
   **Fahrzeugbild** festlegen. Ohne Eintrag heißen die Fahrzeuge des Kontos `car1`, `car2` usw.; die Einstellungsseite
   zeigt, was die Bridge im Konto gefunden hat, und übernimmt die VIN per Knopf.
   Fahrzeugbild: auf polestar.com anmelden, Bestellung bzw. Fahrzeug öffnen, mit der rechten Maustaste auf das Auto
   klicken, *Bildadresse kopieren* und einfügen. Die Ansicht ist wählbar (Standard: schräg hinten; auch *von oben,
   hochkant* wie in der App). Das Bild lädt der Browser direkt vom Bilddienst von Polestar (`car-images.polestar.com`,
   ohne Anmeldung); im Plugin selbst ist kein Bild enthalten.

## Mehrere Fahrzeuge
Jedes Fahrzeug hat eine eigene Topic-Ebene `polestar/<kennung>/…`, auch wenn es nur eines gibt – ein zweites Auto
ändert so nie die Topics des ersten. Zuordnung der Fahrzeuge des Kontos:
1. Einträge **mit VIN** bekommen genau dieses Fahrzeug (fehlt es im Konto: `<kennung>/state = not_found`).
2. Einträge **ohne VIN** bekommen die übrigen Fahrzeuge in der Reihenfolge, in der Polestar sie liefert.
3. Fahrzeuge **ohne Eintrag** heißen `car1`, `car2`, … (erste freie Nummer).

Bei mehreren Fahrzeugen VINs eintragen, sonst hängt die Zuordnung an der Reihenfolge von Polestar.

**Gastzugang (z. B. Leihwagen, geteiltes Auto):** Ist die Polestar ID nur Gast des Fahrzeugs, steht es nicht in der
Fahrzeugliste des Kontos (`state = no_vehicle`). Dann einen Eintrag mit der **VIN** anlegen: Die Bridge fragt eine
eingetragene VIN, die nicht in der Liste steht, direkt als Gastfahrzeug ab (`vehicles` zeigt dann `"guest": true`).
Höchstens 5 Fahrzeuge. Einstellungen von Versionen vor 0.4.0 (eine VIN und ein Bild) werden automatisch zum
Fahrzeug `car1`; die alten Topics direkt unter `polestar/` löscht die Bridge beim Start.
Wird eine Kennung umbenannt oder entfernt (oder verschwindet ein automatisches `carN` aus dem Konto), löscht die Bridge
nach dem Neustart deren gespeicherte Topics (`<kennung>/state`, `mode`, `info/...`), sobald sie die Fahrzeuge des Kontos kennt.

## Betriebsarten (Loxone -> `polestar/<kennung>/set/mode`, oder `polestar/set/mode` für alle)
| Modus | Verhalten |
|---|---|
| `away` (0) | Streams (battery, exterior, location) + Rückfall-Abfrage alle `away_s` |
| `home` (1) | keine Streams, Abfrage alle `home_s` (Standard 1800 s) |
| `charging` (2) | keine Streams, nur battery + availability alle `charging_s` (Standard 300 s) |

Ein Moduswechsel löst sofort eine Abfrage aus. Alle `full_refresh_s` werden zusätzlich odometer, health, climate,
target_soc, amp_limit und weather gelesen. Intervalle unter 30 s werden abgelehnt (12-V-Batterie, Fahrzeug wachhalten);
auch eine von Hand bearbeitete `config.json` setzt die Bridge auf 30 s bis 1 Tag.

## Topics (Präfix `polestar/`)
**Konto** (direkt unter `polestar/`): `status` (online/offline, LWT), `state` (unconfigured/connecting/online/auth_error/
no_vehicle/error), `error`, `info/lib_version`, `vehicles` (JSON-Liste der gefundenen Fahrzeuge mit Kennung, VIN, Modell).

**Je Fahrzeug** (unter `polestar/<kennung>/`):
- Zustand: `battery/...`, `exterior/...`, `location/...`, `availability/...`, `odometer/...` usw. Die genauen Felder liefert die
  Bibliothek; Enums erscheinen als Zahl plus `<feld>_name`, bool als 0/1.
- `state` (online / offline / not_found), `mode`, `last_poll`, `last_update`, `info/vin`, `info/model`, `info/model_year`.
- Fahrzeugbild (nur wenn eingerichtet, retained): `info/image_url` (fertige Bild-URL mit gewählter Ansicht) und
  `info/image_rotate` (0, oder 90 = im Uhrzeigersinn drehen für die hochkant Draufsicht; der Bilddienst kann nicht drehen).
- Befehle (nur wenn in den Einstellungen erlaubt): `cmd/lock`, `cmd/unlock` (zusätzlich eigener Schalter), `cmd/climate_start`
  (Payload °C, 15-28, Standard 21), `cmd/climate_stop`, `cmd/target_soc` (20-100), `cmd/amp_limit` (6-32), `cmd/honk_flash`,
  `cmd/charge_now`, `cmd/charge_stop` (zusätzlich eigener Schalter, siehe unten), `cmd/refresh`.
  Ergebnis: `<kennung>/cmd_result` (JSON, z. B. `{"cmd":"lock","ok":false,"status":"CAR_OFFLINE","error":"..."}`).
  `ok` ist nur wahr, wenn das Fahrzeug bzw. die Cloud den Befehl angenommen hat (`SENT`, `DELIVERED`, `SUCCESS`);
  ein abgelehnter Befehl (Auto offline, Zeitüberschreitung, nicht erlaubt) ergibt `ok:false` mit dem Status.
  Befehle an ein Fahrzeug, das gerade nicht online ist, werden sofort abgewiesen (`vehicle not online`) und nicht
  aufgehoben – sonst liefe z. B. ein Entriegeln irgendwann später.
- Befehle **ohne Retain** senden. Retained Befehle führt die Bridge nicht aus, sonst würden sie nach jedem Neustart von
  Bridge oder Broker erneut ausgeführt. Stattdessen meldet sie einen Fehler im Log und `cmd_result` mit
  `{"cmd":"<name>","ok":false,"error":"retained ignored"}`. Ein versehentlich retained gesendetes Topic am Broker löschen.

### Laden sofort starten / stoppen (`charge_now`, `charge_stop`)
- Übersteuert nur einen **aktiven Ladeplan** des Fahrzeugs (Polestar-Dienste `StartOverrideChargeTimer` /
  `StopOverrideChargeTimer`). Ohne Ladeplan lädt das Auto beim Einstecken ohnehin; ob `charge_stop` dann ein
  laufendes Laden beendet, ist nicht getestet – zum Begrenzen ohne Ladeplan besser `target_soc` bzw. die Wallbox.
- `ok:true` nur bei `status: SUCCESS`, sonst `ERROR` bzw. `UNDEFINED`. Ein verlässliches Ergebnis braucht die
  Bibliothek ab 0.4.0 (Vorabversion, Reiter *Update*); 0.3.x meldet auch erfolgreiche Ladebefehle als fehlgeschlagen.
- Eigener Schalter *Laden sofort starten / stoppen erlauben* (Standard aus, nur zusammen mit den Befehlen).
- Zwischen zwei Ladebefehlen je Fahrzeug liegen mindestens **5 Minuten** (gezählt ab dem Senden, auch wenn das Auto
  ablehnt), damit z. B. eine PV-Überschusslogik bei Wolken nicht ständig startet und stoppt. Zu früh:
  `ok:false`, `error: "too soon after the last charge command, retry in N s"`.
- Danach liest die Bridge sofort `battery/...` neu und nach 45 s noch einmal, damit `battery/charging_status` den neuen
  Zustand schnell zeigt.
- `polestar/cmd/<befehl>` ohne Kennung ist nur erlaubt, solange genau ein Fahrzeug online ist; sonst kommt die Ablehnung
  auf `polestar/cmd_result`.

Nicht jedes Modell bietet jeden Dienst (beim Polestar 4 laut Bibliothek z. B. keine Stromgrenze `amp_limit`).
Ein Abschnitt der stündlichen Vollabfrage, der dreimal in Folge scheitert, wird danach nur noch einmal täglich
und ohne Warnung im Log versucht.

## MQTT über TLS
Die Bridge nutzt den Broker, den LoxBerry kennt (MQTT Gateway). Unter *Einstellungen -> MQTT* lässt sich die
Verbindung verschlüsseln:
1. „MQTT über TLS“ anhaken, TLS-Port eintragen (Standard 8883).
2. Das CA-Zertifikat hochladen (PEM oder DER). Bei einem selbst signierten Broker-Zertifikat ist das dieses Zertifikat selbst.
   Ohne Datei gelten die öffentlichen Zertifizierungsstellen des Systems.
3. „Broker-Adresse laut Zertifikat“: die Adresse, auf die das Broker-Zertifikat ausgestellt ist, z. B. `192.168.1.12`.
   Leer lassen, wenn LoxBerry den Broker schon unter dieser Adresse kennt. Beim Hochladen wird sie vorgeschlagen.
4. „Verbindung testen“ prüft die Werte aus dem Formular, auch vor dem Speichern. Danach speichern und die Bridge neu starten.

Das Zertifikat wird immer geprüft (kein „unsicher“-Schalter), Mindestversion TLS 1.2. Das CA-Zertifikat liegt als
`mqtt-ca.pem` im Konfigurationsordner und übersteht Plugin-Updates. Ohne TLS warnt die Bridge im Log, sobald der Broker
nicht auf demselben Gerät läuft.

## Technik
- Kein systemd: `bin/watchdog.pl` startet und überwacht die Bridge als User `loxberry` (Start/Stop/Restart/Check, Stopp-Marker
  in der Config überlebt Neustart und Update, Fehlerzähler max. 5). `daemon/daemon` prüft beim Boot, `cron/cron.05min` alle 5 Minuten.
- `bin/polestar_pkg.sh` baut die Python-Umgebung (`data/plugins/<plugin>/venv`) aus PyPI (`unofficial-polestar-api` plus
  `bin/requirements.txt`), mit Austausch erst nach erfolgreichem Aufbau; bei System-Python < 3.12 wird ein privates CPython
  (python-build-standalone) geladen. Update-Kanal: Release oder Vorabversionen.
- Die Bridge schreibt einen Schnappschuss nach `/var/run/shm/<plugin>/state.json` (RAM-Disk). Dashboard und Healthcheck lesen ihn,
  ohne selbst MQTT zu sprechen.
- Passwort: AES-256-GCM in `config.json`, Schlüssel `secret.key` daneben. Das Passwort wird nie an den Browser zurückgegeben.
  Konfiguration lesen/schreiben und der manuelle Moduswechsel verlangen serverseitig die SecurePIN.
- Healthcheck (`bin/healthcheck`): Prozess, Bibliotheksversion, Konfiguration, Anmeldestatus.
- Offline-Test: `python3 tests/demo_test.py` und `python3 tests/mqtttls_test.py`; manuell: `bin/polestar_bridge.py run --demo --print`.

## Sicherheit
Die Daten enthalten die Fahrzeugposition, die Polestar ID erlaubt Orten und Steuern. Topics nicht ins Internet freigeben,
Befehle nur aktivieren, wenn Loxone sie wirklich braucht, Entriegeln und Laden getrennt freigeben.
Nutzung auf eigene Gefahr.

## Lizenz und Herkunft
Aufbau von Watchdog, Paket-Skript, Lebenszyklus-Skripten, Healthcheck und Web-UI folgt dem LoxBerry-Plugin
[MG iSMART](https://github.com/mschlenstedt/LoxBerry-Plugin-MGiSMART) (Apache-2.0). Siehe `THIRD-PARTY-NOTICES.md`.
Eigener Code: MIT, siehe [LICENSE](LICENSE). Die abgeleiteten Dateien bleiben unter Apache-2.0
([LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt)).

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
5. Optional **Fahrzeugbild**: auf polestar.com anmelden, Bestellung bzw. Fahrzeug öffnen, mit der rechten Maustaste auf
   das Auto klicken, *Bildadresse kopieren* und unter *Einstellungen → Fahrzeugbild* einfügen. Die Fahrzeug-Seite zeigt dann
   dein Auto in deiner Konfiguration; die Ansicht ist wählbar (Standard: schräg hinten; auch *von oben, hochkant* wie in
   der App). Das Bild lädt der Browser direkt vom Bilddienst von Polestar (`car-images.polestar.com`, ohne Anmeldung);
   im Plugin selbst ist kein Bild enthalten.

## Betriebsarten (Loxone -> `polestar/set/mode`)
| Modus | Verhalten |
|---|---|
| `away` (0) | Streams (battery, exterior, location) + Rückfall-Abfrage alle `away_s` |
| `home` (1) | keine Streams, Abfrage alle `home_s` (Standard 1800 s) |
| `charging` (2) | keine Streams, nur battery + availability alle `charging_s` (Standard 300 s) |

Ein Moduswechsel löst sofort eine Abfrage aus. Alle `full_refresh_s` werden zusätzlich odometer, health, climate,
target_soc, amp_limit und weather gelesen. Intervalle unter 30 s werden abgelehnt (12-V-Batterie, Fahrzeug wachhalten).

## Topics (Präfix `polestar/`)
- Zustand: `battery/...`, `exterior/...`, `location/...`, `availability/...`, `odometer/...` usw. Die genauen Felder liefert die
  Bibliothek; Enums erscheinen als Zahl plus `<feld>_name`, bool als 0/1.
- Fahrzeugbild (nur wenn eingerichtet, retained): `info/image_url` (fertige Bild-URL mit gewählter Ansicht) und
  `info/image_rotate` (0, oder 90 = im Uhrzeigersinn drehen für die hochkant Draufsicht; der Bilddienst kann nicht drehen).
- Bridge: `status` (online/offline, LWT), `state` (unconfigured/connecting/online/auth_error/no_vehicle/error), `mode`,
  `last_poll`, `last_update`, `info/...`, `error`.
- Befehle (nur wenn in den Einstellungen erlaubt): `cmd/lock`, `cmd/unlock` (zusätzlich eigener Schalter), `cmd/climate_start`
  (Payload °C, 15-28, Standard 21), `cmd/climate_stop`, `cmd/target_soc` (20-100), `cmd/amp_limit` (6-32), `cmd/honk_flash`,
  `cmd/refresh`. Ergebnis: `cmd_result` (JSON, z. B. `{"cmd":"lock","ok":false,"status":"CAR_OFFLINE","error":"..."}`).
  `ok` ist nur wahr, wenn das Fahrzeug bzw. die Cloud den Befehl angenommen hat (`SENT`, `DELIVERED`, `SUCCESS`);
  ein abgelehnter Befehl (Auto offline, Zeitüberschreitung, nicht erlaubt) ergibt `ok:false` mit dem Status.

Nicht jedes Modell bietet jeden Dienst (beim Polestar 4 laut Bibliothek z. B. keine Stromgrenze `amp_limit`).
Ein Abschnitt der stündlichen Vollabfrage, der dreimal in Folge scheitert, wird danach nur noch einmal täglich
und ohne Warnung im Log versucht.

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
- Offline-Test: `python3 tests/demo_test.py`; manuell: `bin/polestar_bridge.py run --demo --print`.

## Sicherheit
Die Daten enthalten die Fahrzeugposition, die Polestar ID erlaubt Orten und Steuern. Topics nicht ins Internet freigeben,
Befehle nur aktivieren, wenn Loxone sie wirklich braucht, Entriegeln getrennt freigeben.
Nutzung auf eigene Gefahr.

## Lizenz und Herkunft
Aufbau von Watchdog, Paket-Skript, Lebenszyklus-Skripten, Healthcheck und Web-UI folgt dem LoxBerry-Plugin
[MG iSMART](https://github.com/mschlenstedt/LoxBerry-Plugin-MGiSMART) (Apache-2.0). Siehe `THIRD-PARTY-NOTICES.md`.
Eigener Code: MIT, siehe [LICENSE](LICENSE). Die abgeleiteten Dateien bleiben unter Apache-2.0
([LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt)).

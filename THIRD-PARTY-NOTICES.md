# Third-party notices

## LoxBerry-Plugin-MGiSMART
Parts of this plugin are derived from the LoxBerry MG iSMART plugin by Michael Schlenstedt and contributors,
https://github.com/mschlenstedt/LoxBerry-Plugin-MGiSMART, licensed under the Apache License, Version 2.0
(http://www.apache.org/licenses/LICENSE-2.0).

Derived and adapted files (changed for this plugin: names, paths, process handling, Polestar specifics; the structure
and many comments follow the original):

- `bin/watchdog.pl`
- `bin/PolestarMQTT.pm` (after `bin/MGiSMART.pm`)
- `bin/polestar_pkg.sh` (after `bin/gateway_pkg.sh`, Python provisioning)
- `bin/healthcheck`
- `preroot.sh`, `preupgrade.sh`, `postupgrade.sh`, `postroot.sh`, `uninstall/uninstall`, `daemon/daemon`, `cron/cron.05min`
- `webfrontend/htmlauth/index.cgi`, `webfrontend/htmlauth/ajax.cgi`
- `templates/javascript.js`, `templates/tab_*.html`

The full text of the Apache License 2.0 is available at the URL above and in the LICENSE file of that repository.

## unofficial-polestar-api
Installed from PyPI at setup time, not bundled. MIT License, https://github.com/kildahldev/unofficial-polestar-api.

## paho-mqtt, cryptography
Installed from PyPI at setup time, not bundled.

## Markenrechtlicher Hinweis: Polestar-Logo (`icons/`)
Die Plugin-Icons (`icons/icon_*.png`) zeigen das Polestar-Emblem, ausgeschnitten aus der Datei
[Polestar_logo_2020.svg](https://commons.wikimedia.org/wiki/File:Polestar_logo_2020.svg) auf Wikimedia Commons
(dort urheberrechtlich als gemeinfrei, markenrechtlich als geschützt gekennzeichnet). "Polestar" sowie das
Polestar-Logo sind Marken der **Polestar Performance AB** (Göteborg, Schweden). Die Verwendung hier dient
**ausschließlich der Produktkennzeichnung** (dieses Plugin verbindet sich mit einem Polestar-Fahrzeug) und stellt
**keine** Behauptung einer offiziellen Zusammenarbeit, Empfehlung oder Lizenzierung durch Polestar dar. Dieses
Projekt ist ein privates Community-Plugin, nicht von Polestar oder Volvo entwickelt, autorisiert oder unterstützt.
Alle Rechte am Logo verbleiben beim Markeninhaber. Bei Beanstandung durch den Markeninhaber wird das Icon umgehend
entfernt bzw. ersetzt.

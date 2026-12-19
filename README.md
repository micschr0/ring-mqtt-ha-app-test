# Ring-MQTT für Home Assistant

Veröffentlichte v6-App `2026.12.8` für **AMD64** und Supervisor ab `2026.12.0`. `stage: stable`; manueller Start. Eine separate Frischinstallation von `2026.12.8` und die Abnahme für Ring und Medien stehen aus. Das App-Repository `https://github.com/micschr0/ring-mqtt-ha-app-test` liefert diese Version.

## Quelle und Build

Supervisor baut beim Installieren aus dem Quellpaket. Der Dockerfile holt den gepinnten Commit aus [`micschr0/ring-mqtt`](https://github.com/micschr0/ring-mqtt), erzeugt daraus ein Git-Tar und prüft die eingebettete Commit-ID und SHA-256 vor dem Extrahieren. Anwendungscode und Lockdatei werden unverändert aus dem Fork übernommen. Die [Release-Dokumentation](docs/RELEASE.md) hält fest, welche Nachweise noch ausstehen.

Laufzeit auf AMD64: Node.js `24.23.0` auf Alpine `3.25`, `ringstream` aus dem Fork und Alpines FFmpeg `9.1-r0` unter `/usr/bin/ffmpeg`. Go `1.27.4` baut den Helper; das Rezept übernimmt die Go- und Modul-Notices. Der Build verlangt die FFmpeg-Encoder `libx264`, `libopus` und `aac`.

## Vor einem Update

Ab `2026.12.7` enthält `stream_Source` keine Zugangsdaten mehr. Bestehende [Live- und Aufnahmekameras](ring-mqtt/DOCS.md#kamera-und-aufnahmen) auf getrennte Anmeldefelder umstellen.

Die Repository-URL und der App-Slug bleiben gleich. Der Upgrade-Pfad von `2026.12.7` ist im isolierten Supervisor-Gast belegt; die Abnahme für Ring und Medien steht aus. Beim Wechsel von `2026.12.1` gelten die [Hinweise zu Kompatibilität, MQTT und Backup](ring-mqtt/DOCS.md#update-von-2026121). Für `aarch64`, `armhf` und `armv7` wird diese Version nicht angeboten.

Die [Betriebsnotiz](docs/RELEASE.md) beschreibt die Berechtigungen und den Prüfstand.

## Lizenz

[Ring-MQTT](https://github.com/tsightler/ring-mqtt) stammt von Tom Sightler und Mitwirkenden ([MIT](LICENSE)). Dieses Repository enthält keine Binärdateien. Vor einer Verteilung fertiger Images sind die Lizenz- und gegebenenfalls Quellpflichten ihrer Komponenten separat nachzuweisen.

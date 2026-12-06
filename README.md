# Ring-MQTT für Home Assistant

Experimentelle Home-Assistant-App `2026.12.7` für **AMD64** und einen stabilen Supervisor ab `2026.12.0`. In Home Assistant `https://github.com/micschr0/ring-mqtt-ha-app-test` als App-Repository hinzufügen und **Ring-MQTT (AMD64-Vorschau)** installieren. Der [App-Guide](ring-mqtt/DOCS.md) beschreibt den Erststart und den Test mit Klingel, Livebild und Aufnahme.

## Quelle und Build

Supervisor baut beim Installieren lokal. Der einstufige Dockerfile lädt den fest gepinnten Fork-Commit `f37a6b0a9e6d53f8119722ea1360bc9e8be10162` aus [`micschr0/ring-mqtt`](https://github.com/micschr0/ring-mqtt) (Git-Tree `369aabd5e7b2a4d261668f918f88316da6bcbf18`) und prüft Commit-ID und Archiv-SHA-256 vor dem Entpacken. Anwendungscode und Lockdatei werden unverändert aus dem Fork übernommen.

Laufzeit auf AMD64: Node.js `24.23.0` auf Alpine `3.25`, gehärtetes go2rtc und Alpines FFmpeg `9.1-r0` unter `/usr/bin/ffmpeg`. Go `1.27.4` baut go2rtc aus Upstream `v1.10.0` mit den Build-Dateien des gepinnten Forks. Das Image-Rezept übernimmt die exakte go2rtc-MIT-Lizenz und die Notices der eingebundenen Go-Module. Der Build übernimmt die unveränderten npm-Manifeste und `vendor/camera-utils` vor `npm ci` und verlangt die FFmpeg-Encoder `libx264`, `libopus` und `aac`.

## Vor einem Update

Ab `2026.12.7` enthält `stream_Source` keine Zugangsdaten mehr. Bestehende [Live- und Aufnahmekameras](ring-mqtt/DOCS.md#kamera-und-aufnahmen) auf getrennte Anmeldefelder umstellen.

Die Repository-URL und der App-Slug bleiben gleich. Der Upgrade-Pfad für bestehende AMD64-Installationen ist noch ungeprüft. Beim Wechsel von `2026.12.1` gelten die [Hinweise zu Kompatibilität, MQTT und Backup](ring-mqtt/DOCS.md#update-von-2026121). Für `aarch64`, `armhf` und `armv7` wird diese Version nicht angeboten.

Die [Betriebsnotiz](docs/RELEASE.md) beschreibt die Berechtigungen und den Prüfstand.

## Lizenz

[Ring-MQTT](https://github.com/tsightler/ring-mqtt) stammt von Tom Sightler und Mitwirkenden ([MIT](LICENSE)). Das vorgesehene [go2rtc](https://github.com/AlexxIT/go2rtc) stammt von Alexey Khit und Mitwirkenden ([MIT](https://github.com/AlexxIT/go2rtc/blob/e220416fd477324be6d4e85491b1b2903a8bf4ee/LICENSE)). Dieses Repository enthält keine Binärdateien. Vor einer Verteilung fertiger Images sind die Lizenz- und gegebenenfalls Quellpflichten ihrer Komponenten separat nachzuweisen.

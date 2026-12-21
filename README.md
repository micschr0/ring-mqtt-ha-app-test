# Ring-MQTT für Home Assistant

Veröffentlichte v6-App `2026.12.8` für **AMD64** und Supervisor ab `2026.12.0`. `stage: stable`; manueller Start. Eine separate Frischinstallation von `2026.12.8` und die Abnahme für Ring und Medien stehen aus. Das App-Repository `https://github.com/micschr0/ring-mqtt-ha-app-test` liefert diese Version.

## Quelle und Build

Supervisor baut beim Installieren aus dem Quellpaket. Der Dockerfile holt den gepinnten Commit aus [`micschr0/ring-mqtt`](https://github.com/micschr0/ring-mqtt), erzeugt daraus ein Git-Tar und prüft die eingebettete Commit-ID und SHA-256 vor dem Extrahieren. Anwendungscode und Lockdatei werden unverändert aus dem Fork übernommen. Die [Release-Dokumentation](docs/RELEASE.md) hält fest, welche Nachweise noch ausstehen.

Laufzeit auf AMD64: Node.js `24.23.0` auf Alpine `3.25` (`sha256:c20202e30389495313c0525dea9595a486ff2b09dda6bdf40bf95706e2498a54`), `ringstream` aus dem Fork und Alpines FFmpeg `9.1-r0`/`ffmpeg-libs=9.1-r0` unter `/usr/bin/ffmpeg`. Go `1.27.5` (`sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e`) baut den Helper, Git `2.56.1-r0` holt die Quelle; das Rezept übernimmt die Go- und Modul-Notices. Der [GitHub-AMD64-Build](.github/workflows/verify-amd64.yml) nutzt BuildKit `v0.35.2` (`sha256:806a47f64ca083ba5729962932a9a5221cce2caf09948e20e671161835091f0c`). Der Build verlangt die FFmpeg-Encoder `libx264`, `libopus` und `aac`. Die Pins prüft `python3 test/verify-pins.py`; den gepinnten Forkstand prüft `./test/fork-tests.sh`. Die [Versionstabelle und APK-Pin-Regel](docs/RELEASE.md#versionen-und-pins) sowie der [Fork-Audit](docs/FORK-AUDIT.md) halten Ergebnisse und offene Punkte fest.

## Vor einem Update

Ab `2026.12.7` enthält `stream_Source` keine Zugangsdaten mehr. Bestehende [Live- und Aufnahmekameras](ring-mqtt/DOCS.md#kamera-und-aufnahmen) auf getrennte Anmeldefelder umstellen.

Die Repository-URL und der App-Slug bleiben gleich. Der Upgrade-Pfad von `2026.12.7` ist im isolierten Supervisor-Gast belegt; die Abnahme für Ring und Medien steht aus. Beim Wechsel von `2026.12.1` gelten die [Hinweise zu Kompatibilität, MQTT und Backup](ring-mqtt/DOCS.md#update-von-2026121). Für `aarch64`, `armhf` und `armv7` wird diese Version nicht angeboten.

Die [Betriebsnotiz](docs/RELEASE.md) beschreibt die Berechtigungen und den Prüfstand.

## Lizenz

[Ring-MQTT](https://github.com/tsightler/ring-mqtt) stammt von Tom Sightler und Mitwirkenden ([MIT](LICENSE)). Dieses Repository enthält keine Binärdateien. Vor einer Verteilung fertiger Images sind die Lizenz- und gegebenenfalls Quellpflichten ihrer Komponenten separat nachzuweisen.

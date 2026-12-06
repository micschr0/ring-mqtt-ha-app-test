# Ring-MQTT für Home Assistant – Teststand

Ring-MQTT bindet Ring-Geräte über MQTT in Home Assistant ein und stellt unterstützte Kamera-Streams über RTSP bereit. Dieses Repository enthält die Home-Assistant-App **Ring-MQTT with Video Streaming (Test)**.

**Stand `2026.12.1`: lokale Prüfung.** Es gibt keinen freigegebenen öffentlichen Kanal. Image-, Supervisor- und Gerätetests haben getrennte Abnahmestände; siehe [Testbericht](docs/TEST-REPORT.md).

Dieses Repository basiert auf [Ring-MQTT Home Assistant](https://github.com/tsightler/ring-mqtt-ha-addon) und nutzt [Ring-MQTT](https://github.com/tsightler/ring-mqtt) von Tom Sightler sowie [go2rtc](https://github.com/AlexxIT/go2rtc) von Alexey Khit. Siehe [MIT-Lizenz](LICENSE) und [go2rtc-Lizenz](LICENSES/go2rtc-MIT.txt).

## Lokal testen

Auf dem Rechner mit dem Checkout aus einem geprüften Commit ein Archiv des App-Ordners erstellen: `git archive --format=tar COMMIT ring-mqtt > ring-mqtt.tar`. `COMMIT` durch den geprüften SHA ersetzen. Das Archiv auf dem vorgesehenen HA-OS-Testsystem in die Freigabe `share` übertragen, z. B. über eine vorhandene Samba-Freigabe.

In Home Assistant die App **Terminal & SSH** öffnen. Dort muss das Archiv unter `/share/ring-mqtt.tar` und der zur Supervisor-Version passende, schreibbare App-Mount verfügbar sein. Prüfen, dass der Zielordner noch nicht existiert, bevor das Archiv entpackt wird:

- **Supervisor `2026.12.0` mit `local_apps`-Mount:** `tar -xf /share/ring-mqtt.tar -C /local_apps`. Ziel: `/local_apps/ring-mqtt/config.yaml`.
- **Supervisor `2025.12.2` mit `addons`-Mount:** `tar -xf /share/ring-mqtt.tar -C /addons`. Ziel: `/addons/ring-mqtt/config.yaml`.

Die Pfade gelten **innerhalb der Terminal-App**. Der Supervisor selbst liest [`/data/apps/local`](https://github.com/home-assistant/supervisor/blob/8ee64eb99ba042c58a0321e11d3af9f88bce7599/supervisor/config.py#L43-L46) bzw. [`/data/addons/local`](https://github.com/home-assistant/supervisor/blob/382f0e8aef6f7ae8d58de6e91b62ffd9c246e580/supervisor/config.py#L38-L42). Fehlt der Mount, keinen gleichnamigen Ordner in der Terminal-App oder auf dem Host anlegen: Eine Terminal-Version mit passendem Mount verwenden.

Im App-Store **Nach Updates suchen** und Ring-MQTT unter **Lokale Apps** installieren. Das Manifest hat kein `image`-Feld. Supervisor baut aus dem Quellordner und benötigt Zugriff auf die gepinnten Basisimages, Quellen und Paketserver. [Supervisor `2026.12.0` unterstützt hier nur `amd64` und `aarch64`](docs/ARCHITECTURE.md#build-zuordnung); die erhaltenen 32-Bit-Buildziele sind keine Installationszusage. Ring-MQTT benötigt einen MQTT-Broker und öffnet die Anmeldung über **Weboberfläche öffnen**. Auf `2025.12.2` gilt außerdem der [Legacy-Ingress-Zugang](docs/MIGRATION.md#vor-der-umstellung). Store-Erkennung, Installation und Start wurden auf HA OS noch nicht bestätigt.

- [Ring-MQTT-Optionen](ring-mqtt/DOCS.md) · [Migration, Backup, Rollback und Doorbell-2-Prüfraster](docs/MIGRATION.md)
- [Sicherheitsbewertung](docs/SECURITY-ASSESSMENT.md) · [Threat Model](docs/THREAT-MODEL.md) · [Architektur](docs/ARCHITECTURE.md)
- [Wartungs- und Freigabeprozess](docs/UPSTREAM-STRATEGY.md) · [Sicherheitsmeldung](SECURITY.md) · [Änderungen](CHANGELOG.md)

Ring-MQTT verwendet die Ring-Cloud für Anmeldung und Medien. Die App macht aus einer Ring-Kamera keine dauerhaft streamende Überwachungskamera. Funktionen, unterstützte Geräte und Grenzen beschreibt die [Ring-MQTT-Dokumentation](https://github.com/tsightler/ring-mqtt/wiki).

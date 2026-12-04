# Ring-MQTT für Home Assistant – Teststand

Ring-MQTT bindet Ring-Geräte über MQTT in Home Assistant ein und stellt unterstützte Kamera-Streams über RTSP bereit. Dieses Repository enthält die Home-Assistant-App **Ring-MQTT with Video Streaming (Test)** und einen optionalen [go2rtc-Companion](go2rtc-hevc-fix/DOCS.md).

**Stand `2026.12.1`: Quellteststand.** Keine stabile Freigabe und keine vorgebauten Images. AMD64-Builds, Supervisor-Installation und echte Geräte sind getrennte Abnahmen; siehe [Wartung und Prüfung](docs/UPSTREAM-STRATEGY.md).

Dieses Repository basiert auf [Ring-MQTT Home Assistant](https://github.com/tsightler/ring-mqtt-ha-addon) und nutzt [Ring-MQTT](https://github.com/tsightler/ring-mqtt) von Tom Sightler sowie [go2rtc](https://github.com/AlexxIT/go2rtc) von Alexey Khit. Siehe [MIT-Lizenz](LICENSE) und [go2rtc-Lizenz](LICENSES/go2rtc-MIT.txt).

## Lokal testen

Auf dem Rechner mit dem Checkout aus einem geprüften Commit ein Archiv der **beiden App-Ordner** erstellen: `git archive --format=tar COMMIT ring-mqtt go2rtc-hevc-fix > ring-apps.tar`. `COMMIT` durch den geprüften SHA ersetzen. Das Archiv auf dem vorgesehenen HA-OS-Testsystem in die Freigabe `share` übertragen, z. B. über eine vorhandene Samba-Freigabe.

In Home Assistant die App **Terminal & SSH** öffnen. Dort muss das Archiv unter `/share/ring-apps.tar` und der zur Supervisor-Version passende, schreibbare App-Mount verfügbar sein. Prüfen, dass die beiden Zielordner noch nicht existieren, bevor das Archiv entpackt wird:

- **Supervisor `2026.12.0` mit `local_apps`-Mount:** `tar -xf /share/ring-apps.tar -C /local_apps`. Ziel: `/local_apps/ring-mqtt/config.yaml` und `/local_apps/go2rtc-hevc-fix/config.yaml`.
- **Supervisor `2025.12.2` mit `addons`-Mount:** `tar -xf /share/ring-apps.tar -C /addons`. Ziel: `/addons/ring-mqtt/config.yaml` und `/addons/go2rtc-hevc-fix/config.yaml`.

Die Pfade gelten **innerhalb der Terminal-App**. Der Supervisor selbst liest [`/data/apps/local`](https://github.com/home-assistant/supervisor/blob/8ee64eb99ba042c58a0321e11d3af9f88bce7599/supervisor/config.py#L43-L46) bzw. [`/data/addons/local`](https://github.com/home-assistant/supervisor/blob/382f0e8aef6f7ae8d58de6e91b62ffd9c246e580/supervisor/config.py#L38-L42). Fehlt der Mount, keinen gleichnamigen Ordner in der Terminal-App oder auf dem Host anlegen: Eine Terminal-Version mit passendem Mount verwenden.

Im App-Store **Nach Updates suchen** und die gewünschte App unter **Lokale Apps** installieren. Die beiden Manifeste haben kein `image`-Feld. Supervisor baut aus dem Quellordner und benötigt Zugriff auf die gepinnten Basisimages, Quellen und Paketserver. [Supervisor `2026.12.0` unterstützt hier nur `amd64` und `aarch64`](docs/ARCHITECTURE.md#build-zuordnung); die erhaltenen 32-Bit-Buildziele sind keine Installationszusage. Ring-MQTT benötigt einen MQTT-Broker und öffnet die Anmeldung über **Weboberfläche öffnen**. Auf `2025.12.2` gilt außerdem der [Legacy-Ingress-Zugang](docs/MIGRATION.md#vor-der-umstellung). Store-Erkennung, Installation und Start wurden auf HA OS noch nicht bestätigt.

- [Ring-MQTT-Optionen](ring-mqtt/DOCS.md) · [Migration, Backup, Rollback und Doorbell-2-Prüfraster](docs/MIGRATION.md)
- [Threat Model](docs/THREAT-MODEL.md) · [Architektur](docs/ARCHITECTURE.md)
- [Wartung und Prüfung](docs/UPSTREAM-STRATEGY.md) · [Sicherheitsmeldung](SECURITY.md) · [Änderungen](CHANGELOG.md)

Ring-MQTT verwendet die Ring-Cloud für Anmeldung und Medien. Die App macht aus einer Ring-Kamera keine dauerhaft streamende Überwachungskamera. Funktionen, unterstützte Geräte und Grenzen beschreibt die [Ring-MQTT-Dokumentation](https://github.com/tsightler/ring-mqtt/wiki).

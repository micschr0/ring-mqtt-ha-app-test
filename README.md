# Ring-MQTT für Home Assistant – Teststand

Ring-MQTT bindet Ring-Geräte über MQTT in Home Assistant ein und stellt unterstützte Kamera-Streams über RTSP bereit. Dieses Repository enthält die Home-Assistant-App **Ring-MQTT with Video Streaming (Test)** und einen optionalen [go2rtc-Companion](go2rtc-hevc-fix/DOCS.md).

**Stand `2026.12.1`: lokale Prüfung.** Es gibt keinen freigegebenen öffentlichen Kanal. Image-, Supervisor- und Gerätetests haben getrennte Abnahmestände; siehe [Testbericht](docs/TEST-REPORT.md).

## Lokal testen

Auf einem vorgesehenen HA-OS-Testsystem die App-Ordner aus einem geprüften Commit einzeln unter `local_apps` bereitstellen. Repository-Quellstand und vorhandenen MQTT-Broker prüfen. Im App-Store nach Änderungen suchen, dann die gewünschte **Test**-App installieren. Ring-MQTT braucht einen MQTT-Broker und startet die Ring-Anmeldung über **Weboberfläche öffnen** in Home Assistant.

- [Ring-MQTT-Optionen](ring-mqtt/DOCS.md) · [Migration, Backup, Rollback und Doorbell-2-Prüfraster](docs/MIGRATION.md)
- [Sicherheitsbewertung](docs/SECURITY-ASSESSMENT.md) · [Threat Model](docs/THREAT-MODEL.md) · [Architektur](docs/ARCHITECTURE.md)
- [Wartungs- und Freigabeprozess](docs/UPSTREAM-STRATEGY.md) · [Sicherheitsmeldung](SECURITY.md) · [Änderungen](CHANGELOG.md)

Ring-MQTT verwendet die Ring-Cloud für Anmeldung und Medien. Die App macht aus einer Ring-Kamera keine dauerhaft streamende Überwachungskamera. Funktionen, unterstützte Geräte und Grenzen beschreibt die [Ring-MQTT-Dokumentation](https://github.com/tsightler/ring-mqtt/wiki).

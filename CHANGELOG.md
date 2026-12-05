# Changelog

## 2026.12.1 – lokaler Teststand

- Ring-MQTT-Testidentität mit eigenem CalVer; Upstream Ring-MQTT bleibt `5.9.3`.
- Ring-Login auf den Supervisor-Peer begrenzt; RTSP standardmäßig authentifiziert; externer Port bleibt aus.
- Kein Videogerätezugriff für Ring-MQTT. MQTT-TLS und lesender Zertifikatmount bleiben erhalten; Klartext zu fremden Brokern erfordert Opt-in.
- Private Zustandsdateien restriktiver geschützt, Standard-Debug deaktiviert, Build-Quellen und npm-Graph fixiert. Der Start lädt keine beweglichen Branch-Stände.
- Separaten go2rtc-Companion samt historischem HEVC-Patch entfernt. Ring-MQTT behält seinen eigenen RTSP-Dienst; das integrierte Stable-go2rtc `1.10.0` enthält die veröffentlichte HEVC-Korrektur.
- [Migration und Nutzertests](docs/MIGRATION.md), [Evidenz und offene Abnahme](docs/TEST-REPORT.md).

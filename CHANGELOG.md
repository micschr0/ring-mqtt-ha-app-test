# Changelog

## 2026.12.1 – Quellteststand

- Separate Ring-MQTT- und Companion-Testidentitäten mit eigenem CalVer; Upstream Ring-MQTT bleibt `5.9.3`.
- Ring-Login auf den Supervisor-Peer begrenzt; RTSP standardmäßig authentifiziert; externer Port bleibt aus.
- Kein Videogerätezugriff für Ring-MQTT. MQTT-TLS und lesender Zertifikatmount bleiben erhalten; Klartext zu fremden Brokern erfordert Opt-in.
- Private Zustandsdateien restriktiver geschützt, Standard-Debug deaktiviert, Build-Quellen und npm-Graph fixiert. Der Start lädt keine beweglichen Branch-Stände.
- Optionaler Companion auf veröffentlichte go2rtc-HEVC-Korrektur in `1.10.0` umgestellt. Verwaltungs-API lokal, Ingress separat. Die Core-Konfiguration bleibt für den optionalen Import schreibgeschützt eingebunden.
- [Migration und Nutzertests](docs/MIGRATION.md), [offene Abnahme](docs/UPSTREAM-STRATEGY.md#abnahmegrenzen).

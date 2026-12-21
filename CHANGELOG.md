# Changelog

## 2026.12.8 – Ring-MQTT v6 (unveröffentlichter Kandidat)

- Das AMD64-Quellpaket baut `ringstream` aus dem gepinnten Fork und nutzt weiterhin System-FFmpeg. Repository-URL, App-Slug und Konfigurationsschema bleiben gleich.
- Die [Release-Dokumentation](docs/RELEASE.md) hält die offenen Nachweise für Build, Supervisor-Upgrade und Medien fest.

## 2026.12.7 – RTSP-Adresse ohne Zugangsdaten

- MQTT veröffentlicht in `stream_Source` nur noch die RTSP-Adresse. Die RTSP-Anmeldung bleibt erforderlich. Für bestehende Live- und Aufnahmekameras siehe [Kamera und Aufnahmen](ring-mqtt/DOCS.md#kamera-und-aufnahmen).

## 2026.12.6 – Optionale Diagnosemeldungen

- `debug` schaltet ausgewählte Start- und MQTT-Statusmeldungen im App-Protokoll ein. Standardmäßig bleibt die Diagnose aus.

## 2026.12.5 – Einstufiger AMD64-Build

- Ein Docker-Build-Schritt für den App- und go2rtc-Quellcode in einer einzigen Image-Stufe. Der Build ist auf den Fork-Stand `ef14c45` fest gepinnt und prüft das Quellarchiv und den RTSP-Härtungsmarker.
- App-Identität, Optionen und Laufzeitabhängigkeiten bleiben unverändert.

## 2026.12.4 – AMD64-Quellteststand

- Eine App mit unverändertem Slug; Supervisor ab `2026.12.0` baut den fest gepinnten Ring-MQTT-Fork.
- Die Ring-Anmeldung läuft über den HA-Admin-Ingress. Die Laufzeit nutzt System-FFmpeg und den gehärteten go2rtc-Build aus dem Fork.
- Neue Anforderungen an Supervisor und MQTT; vor einem bestehenden Update die [Kompatibilitätshinweise](ring-mqtt/DOCS.md#update-von-2026121) beachten.

## 2026.12.1 – Quellteststand

- Ring-MQTT-Testidentität mit eigenem CalVer; Upstream Ring-MQTT bleibt `5.9.3`.
- Ring-Login auf den Supervisor-Peer begrenzt; RTSP standardmäßig authentifiziert; externer Port bleibt aus.
- Kein Videogerätezugriff für Ring-MQTT. MQTT-TLS und lesender Zertifikatmount bleiben erhalten; Klartext zu fremden Brokern erfordert Opt-in.
- Private Zustandsdateien restriktiver geschützt, Standard-Debug deaktiviert, Build-Quellen und npm-Graph fixiert. Der Start lädt keine beweglichen Branch-Stände.
- Separaten go2rtc-Companion samt historischem HEVC-Patch entfernt. Das integrierte Stable-go2rtc `1.10.0` enthält die veröffentlichte HEVC-Korrektur.
- [Historische Migrations- und Abnahmehinweise](https://github.com/micschr0/ring-mqtt-ha-app-test/tree/d1ec8f80b17bd6b3a17930d9a8e15d985035b1ba/docs).

# Architekturentscheidung

Stand: 2026-12-04 (UTC). Die App verwendet einen **eigenen Image-Aufbau auf unveränderlichen Upstream-Images und Quellrevisionen**. Der separate Ring-MQTT-Anwendungsfork ist dafür nicht erforderlich.

| Variante | Schutzwirkung und Kompatibilität | Integrität, Lizenz und Aufwand | Entscheidung |
|---|---|---|---|
| App-Fork mit originalem Image | Supervisor-Optionen, Port-Mappings und Mounts änderbar. Internes HTTP, Schlüsseldateien, RTSP-Default, Laufzeit-Updater und npm bleiben im alten Image. Das Supervisor-`image`-Feld kann außerdem den eigenen CalVer-Tag nicht vom Upstream-Tag entkoppeln. | Geringster Aufwand; Kontrolle endet an der Image-Grenze. | Unzureichend für die Änderungen an Netzwerkzugriff, Startpfad und Abhängigkeiten. |
| App-Fork mit eigenem Image-Aufbau | Verwendet dieselbe Ring-Geräteimplementierung und den bestehenden S6/Bashio-Start. Baut Stable-go2rtc und `ringstream` aus festgelegten Quellständen. | Basis-Digests, Quell-Commits und Lockfiles sind prüfbar; Patch-Rebase und Regressionstest pro Upstream-Wechsel nötig. Upstream-Hinweise und Abhängigkeitslizenzen gelten weiter. | Gewählt. |
| Zusätzlicher Ring-MQTT-Fork | Direkte Änderungen an Ring-Protokoll und Gerätemodellen möglich. Das aktuelle Problem lässt sich am App-Image lösen. | Höchster Pflegeaufwand: eigenes vollständiges Image, Abgleich mit Ring-Protokoll und separater Code-Lebenszyklus. | Erst bei belegtem Bedarf. |

## Haupt-App

- Keine Host-Netzfreigabe. `8554/tcp` ist optional und standardmäßig nicht am Host veröffentlicht. Ingress bleibt auf `55123/tcp`. Der HTTP-Watchdog verwendet den Supervisor-Peer.
- S6/Bashio nutzen Supervisor für MQTT-Serviceinformationen sowie den HA-Hostnamen. Kein aktiviertes `hassio_api`, `homeassistant_api`, Docker-Socket, Host-PID oder zusätzliche `privileged`-Capabilities. Der Container kann wegen Basis und Mounts weiterhin als Root laufen; Supervisor-Wirkung und Standard-Capabilities sind vor Nutzung zu messen.
- Ring-MQTT benötigt kein lokales Videogerät zum Empfang von Ring-Clouddaten. Der Container behält seinen privaten Datenmount und read-only `/ssl` für optionales MQTT-TLS mit eigener CA, Clientzertifikat, Schlüssel oder PFX.
- Installierte Anwendungsabhängigkeiten liegen in `/opt/ring-mqtt`. Das alte Ring-Image liefert nur Anwendungsquellen sowie S6/Bashio-Dateien; seine Node-Module und sein nicht weiterverteilbares Homebridge-FFmpeg werden nicht in die Laufzeit übernommen. Kamera und Streaming nutzen Alpines `/usr/bin/ffmpeg` mit AAC, Opus und libx264.
- `latest` startet den gepinnten `5.9.3`-Stand: Upstream-`main` (`59aab41b4afd1692148b1180a6b0920591c86db1`) unterschied sich bei der Prüfung nur in `README.md`. `dev` wählt den separat gebauten Payload unter `/opt/ring-mqtt-dev` mit eigenem Patch, Lockfile und Go-Streamingdienst `ringstream` aus Revision `593a65025f6e30a1a5762e6f904c6305a1a422fb`. Beide Payloads teilen S6, App-Optionen und die Ingress-/MQTT-/RTSP-Sicherheitsregeln. `ringstream` authentifiziert seinen Loopback-Steuerkanal mit einem Starttoken und läuft ohne vollständige RTSP-Zugangsdaten nicht an. Es gibt keine Branch-Downloads beim Start.
- Stable-go2rtc (`addon`, `builtin`, `latest`) entsteht aus der gepinnten `v1.10.0`-Quellrevision mit `ring-mqtt/stable-go2rtc.patch`. Publishing und die `exec`-Übergabe bleiben auf den Loopback des Ring-Containers begrenzt.
- Die App liest die Supervisor-Version über `/info` und startet ohne Supervisor-Token nicht. Ab `2026.12` benötigt Ingress die von Supervisor erzeugte Gruppe `system-admin`. Ältere Stable-Stände benötigen unabhängig von Identitätsheadern ein eigenes `legacy_ingress_password` und den weiterhin geprüften Supervisor-Peer. Unbekannte Versionsformate sperren den Verwaltungszugang.

## WebRTC in Home Assistant

Für die Wiedergabe im Dashboard kann Home Assistant seinen eingebauten go2rtc-Dienst nutzen. Der separate Companion wurde entfernt; damit entfallen dessen Host-Netz-Zugriff, Core-API-Berechtigung und zusätzliche HomeKit- und Streaming-Funktionen. Die [HEVC-Korrektur](https://github.com/AlexxIT/go2rtc/releases/tag/v1.10.0) ist seit go2rtc `v1.10.0` Teil von Upstream. Home Assistant Core `2026.12.0` verwendet noch `1.9.15`; bei H.265 über FFmpeg zählt auch die Version des nachgeschalteten Wiedergabediensts. Siehe [Wechsel zum eingebauten go2rtc](MIGRATION.md#wechsel-zum-eingebauten-go2rtc).

## Build-Zuordnung

Quell- und S6/Bashio-Basis Ring-MQTT `5.9.3`: `docker.io/tsightler/ring-mqtt@sha256:4a4e0db460d7023aa5851ff25491401fd23b2fd153b7269af481f0953cd6f00a`. Laufzeit: `node:22.23.5-alpine3.24` Index `sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a`. Stable-go2rtc `1.10.0` wird aus Quellrevision [`e220416f`](https://github.com/AlexxIT/go2rtc/commit/e220416fd477324be6d4e85491b1b2903a8bf4ee) gebaut. Docker bindet die Basisimages an ihre Indizes; Supervisor wählt die Plattform. Alpine `ffmpeg` und `ffmpeg-libs` sind auf `8.1.4-r0`, die Ring-IPC-Clients auf `mosquitto-clients=2.1.2-r1` festgelegt. Bekannte veraltete Pakete der Basisimages werden auf die im Dockerfile ausgewiesenen Fix-Versionen gebracht; weitere Alpine-Pakete werden aus signierten Indizes aufgelöst.

| Supervisor | OCI | Ring-MQTT 5.9.3 Manifest unter dem Basisindex |
|---|---|---|
| `amd64` | `linux/amd64` | `sha256:1f07147436a1d44c9cf272c77128c823fca05c6bf0de073d52e35a6e3830731e` |
| `aarch64` | `linux/arm64` | `sha256:3235c03fa56eab8454a890872cd6e517ff9d633e75ab5c2a5f198a969feba43a` |
| `armhf` | `linux/arm/v6` | `sha256:c98d81a1f21994345aedbfe82bf07b135a3ab7731f735588e47bd4065b9c4f00` |
| `armv7` | `linux/arm/v7` | `sha256:14d6eea8067cd0d6cf61cca409ee47c3e3c018116eaf0427aaf5b542339c0c07` |

Die 32-Bit-Targets bleiben erhalten; die aktuelle Supervisor-/HA-OS-Unterstützung ist davon getrennt. [Supervisor `2025.12.2`](https://github.com/home-assistant/supervisor/blob/382f0e8aef6f7ae8d58de6e91b62ffd9c246e580/supervisor/docker/interface.py) enthält beide Targets im Image-Mapping; [`2026.12.0`](https://github.com/home-assistant/supervisor/blob/8ee64eb99ba042c58a0321e11d3af9f88bce7599/supervisor/docker/interface.py) bietet dort nur noch `amd64` und `aarch64`. Das aktuelle [HA-OS-Release ist `18.5`](https://github.com/home-assistant/operating-system/releases/tag/18.5). Ein Image-Build beweist keine Installation oder Hardwarekompatibilität.

## Lizenzen

Der App-Checkout und Ring-MQTT sind MIT-lizenziert. Die Ring-MQTT-Lizenz verbleibt im Image. Das Ring-Baseline-FFmpeg meldet nicht weiterverteilbare Bestandteile; auch das JavaScript-Registry-Paket `ffmpeg-for-homebridge@2.2.2` enthält keine Lizenz. Keines von beiden kommt in den neuen Laufzeitgraphen. Der gleichnamige lokale MIT-Adapter exportiert nur `/usr/bin/ffmpeg` für die unveränderten Importstellen. Lockfile und Laufzeitprüfung müssen auf `file:ffmpeg-path` auflösen.

Quellrevisionen der APK-Rezepte: [FFmpeg/FFplay `8.1.4-r0`](https://gitlab.alpinelinux.org/alpine/aports/-/blob/ef6414a7c503e2caa8afb933bc598b7861aea1db/community/ffmpeg/APKBUILD) GPL-2.0-or-later und LGPL-2.1-or-later (ohne `--enable-nonfree`); [BusyBox `1.37.0-r32`](https://gitlab.alpinelinux.org/alpine/aports/-/blob/b52cea3aa8201f39769a614bd1a3d422eafc8a1c/main/busybox/APKBUILD) GPL-2.0-only; [Mosquitto `2.1.2-r1`](https://gitlab.alpinelinux.org/alpine/aports/-/blob/63d56ef133da685913b6c0cfd6e44d9ba31fe537/main/mosquitto/APKBUILD) EPL-1.0 oder EPL-2.0; [OpenSSL `3.5.10-r0`](https://gitlab.alpinelinux.org/alpine/aports/-/blob/cfb6d6707229d0229667025f983ba271d3c02bec/main/openssl/APKBUILD) Apache-2.0; [zlib `1.4-r0`](https://gitlab.alpinelinux.org/alpine/aports/-/blob/bdf501c870a92a05c097857401f69c48c4810384/main/zlib/APKBUILD) Zlib. go2rtc ist MIT; für S6/Bashio und geerbte Pakete müssen Lizenztexte und Quellen anhand des tatsächlich gebauten Dateisystems ergänzt werden. Vor Distribution bleiben vollständige SBOM, Lizenztexte und korrespondierende Quellen je Plattform Pflicht.

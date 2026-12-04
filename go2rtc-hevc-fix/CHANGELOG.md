# Changelog

## 2026.12.1 – lokaler Teststand

- go2rtc `v1.10.0` enthält die HEVC-Korrektur; der historische Patch ist nicht mehr Teil des Builds.
- Neue Testidentität mit eigener App-Konfiguration, lokalem Management und begrenztem Ingress.
- HomeKit-Entkopplung beendet lokale Medienverbindungen. Parallele Konfigurationsänderungen bleiben erhalten, und dynamische `hass:`-Quellen funktionieren beim ersten Streamzugriff.
- Begrenzt Header von HomeKit-Folgeanfragen, meldet `405` für nicht unterstützte Konfigurationsmethoden und enthält den Gorilla-WebSocket-Fix.

## 1.9.15-hevcfix.1

- Update to go2rtc 1.9.15 with upstream PR #2296 applied.

## 1.9.14-hevcfix.1

- Initial release. go2rtc 1.9.14 built from source with upstream PR #2296
  (de-aggregate RFC 7798 HEVC aggregation packets in the H.265 depayloader), so
  HEVC cameras served through an ffmpeg-wrapped RTSP source play instead of
  freezing or showing a green screen. Identical to the official go2rtc add-on
  otherwise.

# Ring-MQTT – App-Optionen

Für gerätebezogene Einstellungen siehe [Ring-MQTT-Wiki](https://github.com/tsightler/ring-mqtt/wiki). Anmeldung und Token-Erneuerung erfolgen im Ingress der App.

| Einstellung | Standard und Wirkung |
|---|---|
| `mqtt_url` | `mqtt://auto_username:auto_password@auto_hostname`: automatische Mosquitto-/MQTT-Erkennung durch Supervisor. Externe Broker über `mqtts://[benutzer[:passwort]@]host[:port]` konfigurieren; Sonderzeichen in Zugangsdaten percent-kodieren. |
| `mqtt_options` | Leer. [MQTT-Optionen](https://github.com/tsightler/ring-mqtt/wiki/MQTT-Advanced-Options), unter anderem `ca`, `cert`, `key`, `pfx` aus `/ssl` (nur lesbar). TLS-Dateifehler verhindern den Verbindungsstart. |
| `allow_insecure_mqtt` | `false`. Klartext zu einem anderen Host als `core-mosquitto` oder deaktivierte TLS-Zertifikatsprüfung erfordern ein bewusstes Opt-in im isolierten Netz. |
| `livestream_user`, `livestream_pass` | Beide leer: dauerhaftes zufälliges App-RTSP-Passwort. Sonst beide Werte angeben. Für externe Clients beide selbst setzen und den RTSP-Port nur im geschützten LAN/VPN veröffentlichen. |
| `disarm_code` | Leer. Für den HA-Alarm-Control-Panel-Code bei Bedarf setzen. |
| `enable_cameras` | `true`: Stream-/Snapshot- und unterstützte Chime-Funktionen. |
| `enable_modes`, `enable_panic` | Beide `false`; bei Bedarf bewusst aktivieren. |
| `branch` | `addon`, `builtin` und `latest` starten den gepinnten `5.9.3`-Build. `dev` startet den getrennten, ebenfalls gepinnten `ringstream`-Payload. Beide werden beim Image-Build erstellt. |
| `legacy_ingress_password` | Auf älteren Stable-Supervisor-Ständen (z. B. `2025.12.2`) bleibt die Web-Verwaltung ohne eigenes zufälliges App-Kennwort geschlossen. Für den Zugang ein Kennwort mit mindestens 24 Zeichen setzen und bei der Ingress-Abfrage `app-admin` verwenden. Ab `2026.12` gilt die vom Supervisor bestätigte Admin-Gruppe. |
| `debug` | Leer. Nur für gezielte Diagnose vorübergehend setzen, siehe [Protokolle](GET-LOGS.md). |
| `location_ids` | Leer: alle für das Ring-Konto verfügbaren Standorte; sonst Liste der zu integrierenden Standort-IDs. |

Die Haupt-App läuft standardmäßig ohne RTSP-Host-Port. HA oder go2rtc im Home-Assistant-Netz verwenden den Hostnamen der aktuellen App und RTSP-Zugangsdaten. Die Discovery-Informationen sind daher sensibel und gehören in einen zugriffsbeschränkten MQTT-Broker. [Migration und Betriebsabläufe](../docs/MIGRATION.md).

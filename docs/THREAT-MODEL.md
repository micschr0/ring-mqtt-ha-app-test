# Threat Model

Stand: 2026-12-04 (UTC). Zielsystem: Home Assistant OS mit Supervisor in Schutzmodus. Die Test-Apps werden als separate Identitäten installiert. [Baseline und Maßnahmen](SECURITY-ASSESSMENT.md), [Tests](TEST-REPORT.md).

## Assets

- Ring-Login, MFA-Code, Refresh-Token, Geräte- und Standortzuordnung; das Token kann Zugriff auf Kameras und auf weitere Ring-Funktionen des Kontos erlauben.
- Livebild, Aufzeichnungen, Audio, Snapshots, Präsenz- und Alarmdaten.
- MQTT- und RTSP-Zugänge, TLS-Schlüssel und CA-Material, Alarmcode, App-Optionen und Sicherungen.
- Integrität des Containers, Home Assistant und des Hosts, vor allem gegenüber schreibbaren Bind-Mounts, Host-Netz und Supervisor/Core-API.
- Upstream- und App-Quellen, Abhängigkeiten, Registry-Images, Release-Referenzen und Build-Identität.

## Datenflüsse und Vertrauensgrenzen

| Fluss | Grenze | Kontrolle und Restrisiko |
|---|---|---|
| Browser → Home Assistant → Supervisor → Ring-UI | Benutzer- und Containergrenze | Home Assistant authentifiziert, Supervisor prüft die Sitzung, die App zusätzlich TCP-Peer `172.30.32.2` und Admin-Gruppe bzw. auf älteren Stable-Ständen ein separates App-Kennwort. Legacy-Identitätsheader tragen keine Berechtigung bei. Login-POSTs benötigen den UI-Header. Kompromittierter Supervisor/HA oder privilegierter Host sind außerhalb dieser Grenze. |
| Ring-MQTT → Ring-Dienste | Externe Cloud | HTTPS und Ring-Sitzung; reale Konten und Geräte sind kein Bestandteil der Agententests. Cloud-Ausfall, Drittcode, Kontosperren und legitime Ring-API-Änderungen bleiben möglich. |
| Supervisor → Bashio → Ring-MQTT → MQTT-Broker | Dienst-, Container- und ggf. LAN-Grenze | Supervisor-Dienst liefert Host/Zugangsdaten; Bashio-Token wird nach Abfrage aus der Node-Prozessumgebung entfernt. `mqtts://` für externe Broker; klare Ausnahme für `core-mosquitto` und bewusstes Opt-in für Altbetrieb. Broker und Zugriffsregeln bleiben vertrauenswürdig. |
| MQTT-Teilnehmer ↔ Broker ↔ Ring-MQTT | Gerätebefehle, Metadaten und Aufzeichnungszugang | Beschränke Lese-/Schreib-ACLs auf benötigte Topics; Publish auf Befehlstopics kann legitime Ring-Aktionen anstoßen. Discovery/Status können Zugangsdaten und Gerätekennungen enthalten. Das Ereignis-Attribut enthält weiterhin die signierte Aufnahme-URL, die Topic-Leser, Broker und HA bis zu ihrem Ablauf wie ein Geheimnis behandeln müssen. Interner Aedes-Broker bindet nur Loopback. |
| Kamera/Ring ↔ Ring-MQTT ↔ integriertes go2rtc oder `ringstream` → HA/RTSP-Client | Medien- und Containergrenze | Stable-go2rtc startet mit HTTP-, SRTP- und WebRTC-Listener aus. RTSP-Leser außerhalb des Ring-Loopbacks brauchen Zugangsdaten; Stable-Publishing bleibt lokal, `ringstream` verlangt zusätzlich ein Ereignis-Token. Kein HA-Host-Port per Default. RTSP verschlüsselt den Stream nicht. Bewusst konfigurierte RTSP-Eingänge des Companion behalten ihre eigenen Zugriffsregeln. |
| HA Core/Browser → optionaler Companion → gewünschte Quellen | Host-Netz, API, persistente App-Konfiguration | Die go2rtc-API lauscht auf einem privaten Unix-Socket. Getrennte Zugänge: administrativer Ingress mit Peer- und Origin-Prüfung sowie optionaler passwortgeschützter Loopback-Proxy für Core. Medienserver bleiben ohne Freigabe auf einem mit Host-Netz-Peers geteilten Loopback; HomeKit-Pairing und Tunnel benötigen explizit aktivierten Medienzugriff. HAP, RTMP und Wyoming verwenden ihre eigenen Protokolle, keine RTSP-Anmeldung. Aktive Quellen und `exec`-Befehle stammen aus vertrauenswürdiger Admin-Konfiguration. |
| Container ↔ `/data`, `/ssl`, Companion-`/config` ↔ Backup | Host-Dateisystem und Sicherungsmedium | App-eigenes `/data` bzw. `/config`; Zertifikate und Medien nur lesbar. Modus `0600` bei privaten Zustandsdateien; Ring-Token und API-Optionen liegen im Klartext innerhalb der App-Sandbox. Backup verschlüsseln, Zugriff beschränken, bei Verlust Zugangsdaten widerrufen/ersetzen. |
| Upstream/Registry → Build → Supervisor | Externe Lieferkette | Unveränderliche Basis-Digests und npm-Lockfile, keine npm-Install-Skripte, keine Laufzeit-Branch-Downloads. Quellcode des Testkanals und OCI-Images erst nach Freigabe. Digest-Integrität beweist keine Freiheit von Schwachstellen. |

## Priorität und Abnahme

1. **Hoch:** direkten Login-/Managementzugriff und aus dem Companion erreichbare sensible API einschränken, schreibbaren HA-Core-Konfigurationsmount entfernen, zugänglichen RTSP-Standard absichern, nachweislich verwendete hoch/kritisch bewertete Abhängigkeiten und veränderliche Laufzeit-Quellen behandeln.
2. **Mittel:** unnötige Videogeräte am Ring-Container entfernen, Diagnose- und Backup-Daten schützen, verschlüsselte MQTT-Verbindungen und restriktive ACLs einsetzen.
3. **Ergänzend:** AppArmor/effektive Rechte unter echtem Supervisor prüfen. Der Supervisor-Score ändert sich durch mehrere dieser Maßnahmen nicht.

Die Kontrolle über Host, Docker, Supervisor, HA-Admin, Brokerverwaltung oder Sicherungsschlüssel ist Teil der Vertrauensbasis. Direkte Angriffsreproduktion, echte Ring-Zugangsdaten und Tests auf fremden Systemen gehören nicht zum Prüfplan.

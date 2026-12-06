# Betriebs- und Release-Nachweis

## Identität und Umfang

Die App verwendet `YYYY.M.N`: UTC-Jahr, Monat und fortlaufende Paketnummer im Monat. Die Version in `ring-mqtt/config.yaml` und der Standardwert für `BUILD_VERSION` im Dockerfile bleiben synchron. Die Ring-MQTT-Version und der vollständige Fork-Commit sind davon unabhängig.

Die experimentelle App `2026.12.7` startet manuell. Mit dem Repository `https://github.com/micschr0/ring-mqtt-ha-app-test` behält sie den vollständigen Slug `0d33c41d_ring_mqtt_test`. Eine bereits über den Vorschau-Branch `#amd64-preview` installierte Instanz hat dagegen den Slug `dfa6ce54_ring_mqtt_test` und eigene Daten.

Diese Version deklariert nur AMD64. Die bisherige App deklarierte auch AArch64, armhf und armv7. Gespeicherte Einstellungen von Installationen mit unveränderter Repository-URL bleiben beim Update relevant; siehe [Update-Hinweise](../ring-mqtt/DOCS.md#update-von-2026121).

## Effektive Berechtigungen

- **Supervisor:** Der Starter liest `/info` und bei lokalem Klartext-MQTT `/services/mqtt` über den App-Socket. Bei stabilem Supervisor `2026.12.0` authentisiert der Server die App über diesen Socket. `supervisor_api_tcp: false` schaltet für die App die TCP-Tokenbereitstellung ab. Token- und Socket-Pfadvariablen werden vor dem Fork-Import entfernt. Der eingehängte Socket bleibt erreichbar; ein read-only Mount macht Socket-Aufrufe nicht schreibgeschützt. Supervisor-Basisrouten und die deklarierte MQTT-Dienstrolle bleiben wirksam. Die App fordert keine erweiterte Supervisor-Rolle, Core-API, Docker-API, Hostnetz- oder Gerätefreigabe an.
- **Prozess und Dateisystem:** Das Manifest verwendet die normalen Supervisor-Mechanismen. Das Image setzt keinen eigenen Prozessbenutzer. `/data` ist für App-Zustand beschreibbar, `/ssl` für MQTT-Zertifikate lesbar. Das effektive AppArmor-Profil, die Prozess-UID und die tatsächlich wirksamen Capabilities hängen vom Zielsystem ab. Dort Protection Mode, Profil, UID, `CapEff`, Mounts und Socket-Zugänglichkeit prüfen. Den Schutzmodus für den Test nicht abschalten.
- **Daten und Netzwerk:** MQTT-Topic-Rechte steuern, wer sensible Medienattribute lesen oder Gerätebefehle senden darf. Das gehärtete go2rtc beschränkt Publizieren auf Loopback; ohne lesbare Konfiguration bleiben seine Listener geschlossen. MQTT-Dienstzugangsdaten verbleiben im MQTT-Clientpfad. Die Tests verwenden synthetische Daten und ersetzen keinen Nachweis im Image. Der [App-Guide](../ring-mqtt/DOCS.md) beschreibt die Grenzen für Konto, Broker, Video und Rollback; ein Backup-Restore macht Cloud- oder Geräteaktionen nicht rückgängig.

Die Supervisor-Semantik ist an den offiziellen Quellen für `2026.12.0` nachvollziehbar: [Socket und Umgebungsvariablen](https://github.com/home-assistant/supervisor/blob/2026.12.0/supervisor/docker/app.py), [Berechtigungsprüfung](https://github.com/home-assistant/supervisor/blob/2026.12.0/supervisor/api/middleware/security.py), [Ingress-Identitätsheader](https://github.com/home-assistant/supervisor/blob/2026.12.0/supervisor/api/ingress.py). Das ersetzt keine Prüfung unter laufendem Supervisor.

## Quelle und Prüfung

Der Dockerfile bindet den Fork-Commit und das daraus erzeugte Git-Archiv. go2rtc baut aus Upstream-Commit `e220416fd477324be6d4e85491b1b2903a8bf4ee` über das durch die Go-Prüfsummendatenbank gebundene Modul `v1.10.0` und den Patch aus dem Fork. Das Rezept prüft die MIT-Lizenz und kopiert sie mit den Go-Notices ins lokal von Supervisor gebaute Image.

Für diese Version sind Store-Erkennung, Image-Build und Start auf dem AMD64-Zielsystem sowie Ring-Anmeldung, Klingelereignis, Livebild und eine vorhandene Aufnahme noch zu prüfen. Die [App-Anleitung](../ring-mqtt/DOCS.md) beschreibt den Ablauf. Ein Upgrade von `2026.12.1` wurde nicht geprüft.

### Manueller Kurztest auf Home Assistant (AMD64)

1. Die Zielversion aus dem Test-Repository installieren oder eine vorhandene Installation aktualisieren. Den getesteten Pfad und die installierte Version notieren.
2. Die App mit `debug: false` starten und prüfen, dass sie läuft.
3. Im Standardprotokoll bei ausgeschaltetem Debug mindestens eine Start- oder Statusmeldung der App bestätigen und auf Startfehler und Neustartschleifen prüfen. Ein leeres Protokoll gilt als fehlgeschlagene Prüfung.
4. Das Livebild in der [Generischen Kamera](../ring-mqtt/DOCS.md#kamera-und-aufnahmen) öffnen und mindestens zehn Sekunden lang auf durchgehend bewegtes Bild prüfen.

Fehlgeschlagene oder ausgelassene Schritte als **nicht in HA verifiziert** dokumentieren, bei Fehlern mit kurzer Ursache oder Beobachtung. Den tatsächlich geprüften Installationspfad angeben; eine Neuinstallation belegt kein Update und umgekehrt.

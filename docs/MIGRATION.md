# Migration, Sicherung und HA-OS-Abnahme

Der Nutzer führt die folgenden Prüfungen auf einer dafür vorgesehenen HA-OS-Instanz mit Supervisor und einer Ring Video Doorbell 2 durch. Lokale Quellprüfung, native Simulation und Go-Cross-Builds bestätigen keine Supervisor-Installation oder Hardwarekompatibilität. Die Zielarchitektur und für ARM auch die tatsächliche Unterstützung durch den eingesetzten Supervisor vorab prüfen.

## Vor der Umstellung

- Notiere HA OS, Supervisor, Core, vollständige App-Slugs, Versionen und Hardwarearchitektur. Notiere die **Struktur** der App-Einstellungen, ohne Secrets ins Prüfprotokoll zu kopieren: MQTT-Broker/Port/TLS, Topics, Optionen, Standortfilter, RTSP-Modus, referenzierende Automationen und Verbraucher.
- Erstelle ein verschlüsseltes Home-Assistant-Backup der betroffenen App und ggf. von HA Core. Prüfe, dass Wiederherstellungsschlüssel und wirklich gesicherter App-Slug bekannt sind. Schütze Kopien von `options.json`, `ring-state.json` und `rtsp-password`: Sie können Tokens, Passwörter und Zugangsdaten enthalten.
- Um Duplikate zu vermeiden, starte nur eine Ring-MQTT-Instanz pro MQTT-Topic-Baum/Ring-Konto. Test und Upstream auf derselben Instanz nacheinander betreiben. Während der Einrichtung „Start bei Systemstart“ am Teststand deaktiviert lassen.
- Bei einer `dev`-Installation `branch: dev` übernehmen: Der Teststand wählt damit den gepinnten `ringstream`-Payload. `latest` wählt den gepinnten Release-Payload. Vor regulärer Migration die Abnahme auf derselben Plattform und mit dem bisherigen Medienpfad abschließen. Auf älteren Stable-Supervisor-Ständen wie `2025.12.2` ein eigenes zufälliges `legacy_ingress_password` (mindestens 24 Zeichen) setzen. Die bisherige `legacy_ingress_admin_ids`-Option wird nicht mehr ausgewertet. Für Ingress den Benutzernamen `app-admin` verwenden.

## Wechsel der App-Identität

1. Alt-App stoppen, installiert lassen. Neue Test-App installieren und Einstellungen über den Supervisor übernehmen. Der Standard `branch: addon` verwendet den geprüften Build. MQTT/TLS, Standortfilter, Kamera-, Modus-, Panic- und Alarmoptionen einzeln vergleichen. Fehlendes MQTT-TLS zuvor einrichten oder bewusst `allow_insecure_mqtt` setzen.
2. Beide RTSP-Zugänge im Paar setzen, wenn bereits externe Clients oder manuell gestaltete URLs vorhanden sind. Andernfalls beide leer lassen; die Test-App erzeugt ein eigenes dauerhaftes Passwort. Manuell verwendete URLs müssen auf den neuen Hostnamen, Port und passende Credentials zeigen. Externes Port-Mapping erst im begrenzten LAN/VPN mit expliziten Credentials aktivieren.
3. Ring am neuen Ingress anmelden. Den Refresh-Token nicht zwischen Identitäten kopieren müssen; dessen erneute Ausstellung ist Teil der zulässigen Migration. Prüfen, ob über dieselben MQTT-Topics und HA-Registry-Zuordnungen die bestehenden Entitäten und Automationen wiederverwendet werden. Historische App-interne Gerätezustände können bei neuer Anmeldung neu initialisiert werden; alte Daten bleiben in der gesicherten Identität.

Ein Backup-Restore stellt die **gesicherte vollständige App-Identität** wieder her. Er ersetzt keine Migration auf einen anderen Slug mit eigenem Datenträger und Ingress-Pfad.

## Wechsel zum eingebauten go2rtc

Dieser Wechsel ist nur nötig, wenn Home Assistant den früheren Companion als externen go2rtc-Server verwendet. Sichere seine Konfiguration geschützt, entferne die externe Server-URL und die zugehörigen Zugangsdaten aus der [go2rtc-Integration](https://www.home-assistant.io/integrations/go2rtc/), und teste das Livebild bei gestopptem Companion. Seine eigenen HomeKit-Exporte und zusätzlichen Quellen werden nicht automatisch übernommen. Bei H.265 über FFmpeg kann der Wiedergabefehler mit go2rtc vor `1.10.0` bestehen bleiben. Die Quellcode-Entfernung deinstalliert keine bereits laufende App.

## Prüfraster und Soll

| Prüfung | Ablauf und Soll |
|---|---|
| Erstinstallation | Exakte App-Quelle laden, korrekten Test-Slug/CalVer und Zielarchitektur im Store prüfen. Installieren, Optionen mit einem Test-Broker setzen und starten. Ingress zeigt eine Login-Seite; Host-RTSP ist ohne Mapping geschlossen; fremde Peers sehen keine Login-API. |
| Update, gleiche Identität | Für `2026.12.1` synthetische Marker und Optionen notieren, verschlüsselt sichern. Auf ein **tatsächlich verfügbares** `2026.12.2` unter demselben vollständigen Slug aktualisieren. Nicht deinstallieren. Soll: Versionswechsel, identische Optionen und erwartete Marker, stabile RTSP-Default-Credentials, neue Image-Identität und erfolgreicher Neustart. |
| Identitätswechsel | Alt und Neu wie oben migrieren. Soll: Einstellungen vollständig übernommen, ggf. erneute Ring-Anmeldung, Geräte und Automationen weiterhin nutzbar; kein paralleles Publizieren alter und neuer Instanz. |
| Sicherung/Wiederherstellung | Verschlüsseltes App-Backup im disponiblen Ziel wiederherstellen. Soll: gespeicherter Slug und Version/Optionen/Zustandsmarker wiederhergestellt, kein Transfer in eine andere App. Nur bei gültigem Token soll Ring ohne Neuanmeldung verbinden. |
| Rollback | Neuen Stand stoppen. Freigegebenes Backup derselben Identität mit früherem Image wiederherstellen oder beim Identitätswechsel Alt-App starten und die ursprünglichen Verbraucher wieder verbinden. Soll: bekannte frühere Konfiguration und Funktion; falls Refresh-Token rotiert oder widerrufen, Anmeldung erneuern. |
| Anmeldung und Token-Erneuerung | Für den eingesetzten Payload (`addon`/`latest` oder `dev`) als HA-Admin Ingress öffnen, falschen Testcode und anschließend einen gültigen echten Code nur privat prüfen. Soll: generische Fehlermeldung, 2FA ohne Überkreuzung mit anderem Anmeldevorgang, danach „verbunden“. App nach beobachteter Ring-Tokenrotation neu starten: Verbindung ohne neue Anmeldung solange Token gültig. Direkter HTTP-Zugriff erhält weiterhin keine Login-Funktion. |
| Klingel und Bewegung | Doorbell 2 klingeln lassen und einen Bewegungsvorgang auslösen. Soll: passende Entitäten/Ereignisse und Automationen, keine Duplikate. Bei batteriegetriebenem Gerät und laufendem Stream gelten die Ring-Einschränkungen für Ereignisse. |
| Livebild/Audio | Von HA aus Livebild abrufen, unterstützten Audiopfad auf Ton und Synchronität prüfen, beenden und erneut öffnen. Wenn konfiguriert und abonniert, Ereignisaufnahme und Snapshot prüfen. Soll: kein Freeze oder dauerhaft grünes Bild; Zwei-Wege-Audio nur als bestätigt markieren, falls der konkrete Client/Stream es unterstützt und es praktisch geprüft wurde. |
| MQTT/Discovery | Automatische Mosquitto-Erkennung sowie separat gegebenenfalls manuell konfigurierten TLS-Broker testen. Soll: erwartete MQTT-Discovery, Entitäten und Zustandsupdates; demonstrierte erlaubte und nicht erlaubte Zugriffsrechte; TLS-Fehler dürfen keinen Klartext-Fallback auslösen. |
| RTSP/go2rtc | Gültige Credentials über App-Netz nutzen, bei bewusstem LAN-Opt-in einen externen Client prüfen. Soll: ungültige oder fehlende Credentials liefern keine Medien von außerhalb des Ring-Containers. Das Dashboard-Livebild mit dem eingebauten go2rtc prüfen; bei H.265/FFmpeg die Version des Wiedergabediensts erfassen. |
| Ingress/Autorisierung | Auf aktuellem Supervisor Admin und Nicht-Admin getrennt testen. Auf dem Altstand Ingress ohne/falsches/richtiges App-Kennwort prüfen. Direkte Nicht-Supervisor-Peers müssen abgewiesen werden. Verhalten nach Start/Stop und Browser-WebSockets notieren. |
| Neustart und Wiederverbindung | Ring-App neu starten, Test-Broker kurz aus-/einschalten und den vorgesehenen HA-Neustart testen. Soll: Neuverbindung, bestehende Gerätestatus und erneute Discovery ohne ungewollte Duplikate. |

Bericht: Datum, Slug, Version, Quelle/Image-Digest, OS, Supervisor, Core, Gerät, Soll/Ist und Status pro Zeile. Keine echten Tokens, Zugangsdaten, Standortnamen, Geräte-IDs oder vollständigen Stream-URLs weitergeben.

## Rotation und sichere Betriebsführung

- Ring bei verlorenem Backup oder verlorenem Token über den Ring-Zugangsbereich widerrufen und über HA-Ingress neu verbinden; danach Backup erneuern. Ein abgelaufenes/rotiertes Token ist nicht durch Rückspielen einer alten Datei garantiert nutzbar.
- MQTT-Passwort beim Broker und in den App-Optionen gemeinsam rotieren; Zertifikate erneuern und prüfen, dass TLS weiterhin eingesetzt wird. Schutzmodus beibehalten.
- RTSP-Paar im App-Dialog ändern und betroffene Verbraucher aktualisieren. Für generierte Zugangsdaten kann der Administrator bei gestoppter Test-App die private `rtsp-password`-Datei nach Sicherung entfernen; beim nächsten Start wird ein neues Paar erzeugt. Den alten Wert auf Broker/HA-Verbraucherseite aus gespeicherten URLs entfernen.

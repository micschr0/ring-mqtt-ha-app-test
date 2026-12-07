# Ring-MQTT 2026.12.8 – AMD64-Kandidat

Diese Anleitung beschreibt den unveröffentlichten v6-Kandidaten. Unter der öffentlichen Repository-URL bleibt `2026.12.7` bis zur Freigabe auf v5.

Erforderlich ist ein stabiler **Supervisor ab `2026.12.0`** mit App-Socket. Ein vollständiger isolierter AMD64-Image-Build, ein Start aus diesem Image und die Abnahme auf HA OS stehen aus.

## Erstinstallation

1. Im App-Store unter **⋮ → Repositories** `https://github.com/micschr0/ring-mqtt-ha-app-test` hinzufügen.
2. **Ring-MQTT (AMD64-Vorschau)** auswählen und **Installieren** anklicken. Supervisor baut vor Ort und benötigt Zugriff auf den öffentlichen Fork sowie Docker Hub, Alpine, npm und die Go-Moduldienste.
3. Die [MQTT-Voraussetzungen](#mqtt) erfüllen, frisch starten und die Weboberfläche über einen **HA-Administrator** öffnen. Der Starter prüft `/info` über den App-Socket und bricht bei fehlendem Socket oder einem zu alten, unbekannten oder vorläufigen Supervisor-Stand ab. Bei **HTTP 403 schon beim Öffnen** HA-Rolle und Ingress prüfen: Der Fork verlangt neben Supervisor-Quelladresse und Benutzer-ID den vom Supervisor gesetzten Gruppenheader `X-Remote-User-Groups` mit `system-admin`. Ingress-Schutz nicht umgehen und Port `55123` nicht freigeben.
4. Ring-Anmeldung und 2FA nur selbst im Admin-Ingress durchführen. Der Fork meldet Erfolg erst nach Profilprüfung und Speichern des Refresh-Tokens. Bei einem Speicherfehler den freien Platz und die Schreibbarkeit der App-Daten prüfen. Nach einem regulären App-Neustart muss sich die App ohne erneute Anmeldung verbinden.

**Vor einem echten Login:** Nach dem Verbindungsaufbau ruft die App `getLocations()` auf. Das SDK registriert Push, sendet ein Geräte-`PATCH` für das Push-Token und abonniert Klingel- und Bewegungsereignisse per `POST`. Das gehört zum normalen Ablauf, auch bei `enable_cameras: false`. `location_ids` ist ein Filter für die App, keine Schreibsperre. Der Host braucht funktionierende DNS- und ausgehende Verbindungen zu Ring sowie für Push; der SDK-Hinweis nennt `mtalk.google.com` über TCP `5228`. Der Refresh-Token liegt in privaten App-Daten und darf nicht in geteilte Backups oder Diagnosen gelangen.

## Update von 2026.12.1

Für eine bestehende Installation von der Repository-URL ohne `#amd64-preview` ist dies ein Update derselben App. Es ist nur für AMD64 mit stabilem Supervisor ab `2026.12.0` vorgesehen; der Upgrade-Pfad ist noch ungeprüft. Vor dem Update ein verschlüsseltes Backup von App und Konfiguration außerhalb des Hosts sichern.

- Wenn `mqtt_url` noch `auto_hostname` enthält, bei Verwendung des lokalen Mosquitto-Diensts den Host durch `core-mosquitto:1883` ersetzen. Die Standard-URL ist `mqtt://auto_username:auto_password@core-mosquitto:1883`. Für externe Broker gilt die unten beschriebene TLS-Konfiguration.
- Die alte `branch: dev`-Variante und der Legacy-Ingress-Zugang entfallen. Wer darauf angewiesen ist, sollte vorerst bei der vorhandenen Version bleiben. Die neuen Standardwerte ersetzen gespeicherte Einstellungen nicht automatisch.
- Eine bereits über `#amd64-preview` installierte Instanz hat weiterhin eigene App-Daten. Beide Einträge nicht gleichzeitig mit denselben Ring-Geräten am selben Broker betreiben.

## Diagnoseprotokoll

Der Launcher meldet den Startversuch im App-Protokoll, nachdem er Supervisor und MQTT-Optionen geprüft hat. Für zusätzliche Statusmeldungen unter **Konfiguration** `debug: true` setzen, speichern und die App neu starten. Standard ist `false`; fehlt die Option bei einer bestehenden Installation, bleibt sie aus.

Die Diagnose zeigt ausgewählte feste Meldungen zum Start der Weboberfläche und zur MQTT-Verbindung. Rohe Fehler, MQTT-Nutzdaten, Geräte- und Discovery-Daten sowie RTSP- und WebRTC-Debugmeldungen bleiben ausgeschlossen. Das gilt für die zusätzlichen Debugmeldungen; übrige App-Protokolle vor dem Teilen weiterhin auf sensible Angaben prüfen.

## MQTT

Für diese Erstinstallation genügt der vorhandene vertrauenswürdige **Mosquitto-Broker**. Die Mosquitto-App muss laufen und `core-mosquitto:1883` als MQTT-Dienst beim Supervisor registrieren. Die voreingestellte `mqtt_url` bezieht Benutzername und Passwort vom Supervisor; die Platzhalter stehenlassen, wenn dieser Weg genutzt wird. Die [MQTT-Integration von Home Assistant](https://www.home-assistant.io/integrations/mqtt/) muss mit **demselben Broker** verbunden sein und Discovery für `homeassistant` aktiviert haben. Bei fehlenden Entitäten zuerst Ring-Verbindung, Broker und Discovery prüfen.

Klartext ist nur als direkte Verbindung zum vom Supervisor gemeldeten Dienst `core-mosquitto:1883` zulässig, auch bei manuell eingetragenen MQTT-Daten. Ein weggelassener Port bedeutet `1883`. SOCKS, Unix-Socket- und WebSocket-Umleitungen gehören nicht zu dieser Ausnahme; `MQTTJS_SOCKS_PROXY` ist für die App nicht zulässig.

Für einen externen Broker `mqtts://` mit dessen Anmeldedaten statt Supervisor-Platzhaltern verwenden. `mqtt:need` bleibt im Manifest; die HA-MQTT-Integration muss auch dann denselben Broker nutzen. Eigene CA und Client-Zertifikate bleiben über `mqtt_options` möglich. Zertifikatsprüfung aktiv lassen. `/ssl` ist nur lesbar eingebunden, seine Inhalte sind für die App aber lesbar.

MQTT-Entitäten können reale Gerätebefehle senden. Vor dem Test auf passende Automationen und gespeicherte MQTT-Kommandos achten. Modi und Panik ausgeschaltet lassen und für diese Prüfung keine Alarm-, Schloss- oder Sirenenbefehle auslösen.

### Alarm-Discovery und MQTT-Befehle beim Wechsel auf v6

Falls ein zuvor eingesetzter Build den Alarmcode in einer Retain-Nachricht für die Alarm-Discovery gespeichert hat, vor der Migration den alten Sender stoppen und die betroffenen Alarmsteuerungen und Automationen außer Betrieb lassen. Die [Migrationsanleitung des gepinnten Forks](https://github.com/micschr0/ring-mqtt/blob/960b199afd02e36aa1d8c4badbde92807a92fe54/README.md#migrating-retained-alarm-discovery) beschreibt, wie sichere Discovery-Ersatzmeldungen geprüft, gegebenenfalls nur die betroffenen Topics geleert und zuvor gespeicherte Codes geändert werden. Der v5-Fork aus `2026.12.7` veröffentlichte Discovery ohne Retain.

Mit konfiguriertem `disarm_code` verlangt Home Assistant den Code weiterhin. Direkte MQTT-Clients müssen `{"action":"DISARM","code":"<konfigurierter Code>"}` **ohne Retain** senden. `code` ist eine Zeichenkette, auch bei führenden Nullen. Ohne konfigurierten Code funktioniert weiterhin die einfache Nachricht `DISARM`, ebenfalls ohne Retain. Der v6-Kandidat ignoriert alte Retain-Befehle; solche Nachrichten bleiben bis zur gezielten Bereinigung im Broker.

## Kamera und Aufnahmen

1. `enable_cameras` einschalten, eigene alphanumerische `livestream_user` und `livestream_pass` setzen und die App neu starten. Ohne vollständiges Zugangsdatenpaar bindet der v6-Helper `ringstream` RTSP an Loopback im App-Container. Die Hostfreigabe `8554/tcp` leer lassen. Den Klingeltaster drücken und die Änderung am MQTT-Klingelsensor prüfen.
2. Die entdeckte Snapshot-Kamera liefert Standbilder. Für ein Livebild in **HA Core** die [Generische Kamera](https://www.home-assistant.io/integrations/generic/) mit geladener `stream`-Integration einrichten. Als Stream-Quelle `stream_Source` aus den Attributen des Info-Sensors verwenden (`rtsp://<app-host>:8554/<deviceId>_live`). `livestream_user` und `livestream_pass` in die separaten Felder für Benutzername und Passwort eintragen. Das Standbildfeld leer lassen und **RTSP/TCP** wählen. Die bewegte Vorschau prüfen.
3. Für eine vorhandene Ring-Aufnahme zuerst im Ereignis-Selektor z. B. `Ding 1` wählen. Dann für eine zweite Streamquelle das letzte `_live` durch `_event` ersetzen und die Vorschau öffnen. Für den ersten Versuch keine Option mit `Transcoded` wählen: Sie kann einen zusätzlichen Ring-Auftrag auslösen. Ist der Clip nicht verfügbar, in Ring nachsehen, ob das Konto die Aufnahme abspielen darf, und ein verfügbares Ereignis wählen.

Ein echter Ring-Stream, Aufnahmen aus dem Konto und die Generische Kamera auf HA OS bleiben für v6 ungeprüft.

**Bestehende Kameras:** In den Optionen jeder Generischen Kamera für Livebild oder Aufnahme eine bisherige URL mit Zugangsdaten durch die Adresse ohne Zugangsdaten ersetzen. Auch URL-Vorlagen, die `stream_Source` lesen, brauchen die separaten Anmeldefelder. Bisher über MQTT veröffentlichte RTSP-Zugangsdaten in der App ändern, die App neu starten und die neuen Daten in den Kameras hinterlegen. Ein Update entfernt keine Kopien aus Verlauf, Backups oder anderen MQTT-Clients.

`2026.12.6` hat Kamera-Infos ohne Retain veröffentlicht. Nur falls ein früher genutzter Build solche Nachrichten im Broker gespeichert hat: den alten Build stoppen, auf jedes betroffene Kamera-Topic `…/info/state` einmal eine leere MQTT-Nachricht mit Retain senden und danach die aktualisierte App starten.

**Vertrauensgrenze:** `ringstream` verlangt beim Lesen über das Netzwerk RTSP-Zugangsdaten. Die interne FFmpeg-Publikation ist auf Loopback beschränkt. RTSP bleibt unverschlüsselt. MQTT überträgt Snapshots, die RTSP-Adresse und gegebenenfalls temporäre Aufnahme-URLs. Nur in einem vertrauenswürdigen Netz und mit vertrauenswürdigen Broker- und RTSP-Teilnehmern testen; keine Gäste, MQTT-Weiterleitung oder Host-Portfreigabe. HA-Attribute, Verlauf und Backups können sensible Daten enthalten.

**SDK-Befund der v5-Vorschau:** `ring-client-api@14.3.0` bringt über Werift `0.22.4` die Abhängigkeit `ip@2.0.1` mit ([High: GHSA-2p57-rm9w-gvfp](https://github.com/advisories/GHSA-2p57-rm9w-gvfp)). Im geprüften Werift-Pfad wurde kein Aufruf der betroffenen Funktion `isPublic` gefunden. Die v6-Quellprüfung und der Image-Nachweis sind getrennte Abnahmepunkte.

## Rückweg

Bei unerwartetem Verhalten zuerst die App stoppen. Nur die für den Test angelegten Kamera-Integrationen und Zugänge zurücknehmen; den gemeinsam genutzten MQTT-Broker und seine Topics nicht pauschal löschen. Nach einem echten Login kann der Kontoinhaber die Testsitzung bei Ring widerrufen. Bei einem fehlgeschlagenen Update das vorab gesicherte Backup der bisherigen App wiederherstellen. Ein wiederhergestelltes Ring-Token kann bereits abgelaufen oder rotiert sein.

Vor dem Start einer Version, die gespeicherte Befehle verarbeiten kann, alte gespeicherte Befehle löschen: Nur auf die betroffenen Befehls-Topics jeweils eine leere MQTT-Nachricht mit Retain senden. Falls die Zielversion Alarmcodes in der Retain-Discovery veröffentlicht, muss `disarm_code` vor dem ersten Start leer sein, auch nach Rücksicherung eines Backups. Betroffene Alarmsteuerungen und Automationen außer Betrieb lassen, solange die Codeabfrage fehlt.

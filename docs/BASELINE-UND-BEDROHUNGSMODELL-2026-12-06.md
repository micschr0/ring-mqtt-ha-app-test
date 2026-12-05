# Ring-MQTT: Baseline und Bedrohungsmodell vom 6. Dezember 2026

**Ergebnis:** Die dünne HA-Paketierung bindet den geprüften Fork eindeutig ein. Ein daraus gebautes, gestartetes oder unter Supervisor installiertes Image ist für den hier geprüften Stand nicht nachgewiesen. Vor einer Freigabe müssen insbesondere die Vertrauensprüfung für ältere Ingress-Proxys, die lokale MQTT-Ausnahme und der Wiederanlauf des Medienservers geklärt werden. Dieser Bericht hält die untersuchten Revisionen fest; spätere Korrekturen brauchen ihren eigenen Nachweis.

## Vergleichsstände und Beleggrenzen

| Stand | Eindeutige Referenz | Bedeutung |
|---|---|---|
| Upstream-Paketierung | [`tsightler/ring-mqtt-ha-addon@322340967d7c06dd8234ef522a795422fcc3e195`][addon], beim Abruf `HEAD` | Ring-App `5.9.3`, zusätzlich `go2rtc-hevc-fix` `1.9.15-hevcfix.1`. Die Ring-App referenziert das Image über den Versionstag. [Ring-Quelle `d28fdbd`][ring]; gegenüber dem öffentlich sichtbaren Fork-`main` `59aab41` ändert sich nur das README. |
| Overlay-Kandidat (dieses Repository) | `84611542ae73269abc0867cb6ad453af39999771`, `hardening/local-candidate` | `ring-mqtt/Dockerfile:1–70,92–104`: gepinntes Ring-Image für Stable, separater `dev`-Commit `593a650`, eigene Patches, npm-Manifeste, Go-Builds und S6. `ring-mqtt/config.yaml:1–41`: `2026.12.1`, Test-Slug, vier Architekturen, Kamera an, kein separater Companion. |
| Dünne Paketierung | `ring-mqtt-ha-app-greenfield@71a20834236cce15888d46e5e2ab615c5522f0ac` | Ebenfalls `2026.12.1`, aber andere Implementierung: `ring-mqtt/Dockerfile:1–57` übernimmt den unveränderten Fork aus einem privaten Archiv und ergänzt den HA-Starter. Node `24.23.0`/Alpine `3.25`, FFmpeg `9.1-r0`, go2rtc `1.10.0`; ausschließlich AMD64, keine `dev`-Auswahl, Kamera aus. Kein Archiv im normalen Git-Checkout und kein Netzwerk-Fallback. |
| Anwendung im dünnen Paket | `ring-mqtt@40ff32a2caee6055dd9e8cbac958571fff95cdfb`, Tree `5877d760fb0ed06c82c864083b6fa37158956614` | Im Folgenden **Fork**. Der öffentliche [Fork][fork] kündigte beim Abruf `main=59aab41b4afd1692148b1180a6b0920591c86db1` und `dev=593a65025f6e30a1a5762e6f904c6305a1a422fb` an, keinen Ref für diesen Kandidaten. |
| Zielplattform | [Supervisor `2026.12.0`][sv], [Core `2026.12.0`][core] | Release- und Quellstand, kein beobachteter HA-OS-Betrieb. Für den älteren Ingress-Vergleich: [Supervisor `2026.10.0`][old-ingress]. |

**Unabhängig nachgeprüft:** Git-Referenzen und Quelldateien, SHA-256 aller sechs Dateien der privaten Paketübergabe und Abgleich sämtlicher 88 Archivdateien einschließlich Ausführungsbits mit den Git-Blobs. Das Archiv hat SHA-256 `6683189bdfeccbf963ef1df9cb42fe6c34162cec643cc60a631058d275f227fa` und enthält die erwartete Commit-ID. Die sechs Prüfsummen stehen in `SHA256SUMS` der Übergabe. Das ist ein Identitätsnachweis, keine Signatur und kein Image-Digest.

**Vorliegende Prüfausgaben, nicht erneut ausgeführt:** Die folgenden Lognamen beziehen sich auf `ring-mqtt-ha-app-greenfield/.agent-work/ha-amd64-40ff32a/`. `PROVENANCE.txt:1–6` ordnet Paket, Fork und Archiv zu. `fork-tests.log:5–34` protokolliert 25 bestandene synthetische Tests, `startup-smoke.log:1–9` zwei positive und sieben negative Starterfälle, `camera-startup.log:1` einen gestarteten Kamera-Worker ohne Supervisor-Tokenvariablen. `media-and-ingress.log:1–3` betrifft lokale Medien und eine Ingress-Prüfung. `build.log:34–46,61` belegt den Abbruch des regulären Image-Builds am Session-Keyring der Sandbox. Die Rohprotokolle sind lokale Arbeitsdateien, keine versionierten oder allgemein verfügbaren Release-Artefakte.

**Nicht übertragbar:** Der historische private CI-Lauf für `b36881e73390643e51510fdce3d1fb338a29f007` im Overlay-Projekt endete mit `failure` und null hochgeladenen Artefakten (`.agent-work/private-ci.fl0xJD/{candidate-commit,final-run.json,artifacts.json}`). Weder seine Plattformjobs noch die npm-Audits des separaten Quellentwurfs `ring-mqtt-ha-app-source` prüfen den Fork `40ff32a`. Die [frühere Sicherheitsbewertung](SECURITY-ASSESSMENT.md) dokumentiert den Overlay-Stand.

## Schutzgüter, Datenflüsse und Vertrauensgrenzen

| Übergang | Schutzgüter und Angriffsfläche | Voraussetzung und mögliche Wirkung |
|---|---|---|
| Browser → HA → Supervisor → `55123/tcp` | HA-Identität, Ring-Kennwort, 2FA, Verbindungsstatus; Endpunkte für Kontoeingabe und Code | Direkter App-Netzzugriff oder nicht vertrauenswürdige Proxy-Identität betrifft die Kontoverwaltung. Die Sichtbarkeit des Sidebar-Panels ist keine Autorisierung der Endpunkte. |
| Starter → Supervisor; App ↔ private Daten und `/ssl` | App-Identität, MQTT-Dienstdaten, Optionen, Refresh-Token, Zertifikate, Schlüssel | Ein kompromittierter Prozess behält Zugriff auf lesbare Dateien und ggf. auf den app-eigenen Supervisor-Socket. Zugriffsmodus und API-Rolle sind getrennte Grenzen. |
| App ↔ Ring-Cloud/Push | Konto-/Geräte-/Standort-IDs, Zustände, Push-Registrierung, signierte Aufnahmen | Der Fork ruft `getLocations()` auf (`lib/ring.js:194–205`). Im installierten `ring-client-api@14.3.0` stehen Push-Registrierung und Geräte-`PATCH` in `lib/api.js:123–165,276`, bedingte Ding-/Motion-Abonnements in `lib/ring-camera.js:123–129,453–468`. `enable_cameras: false` und `location_ids` machen einen echten Login nicht schreibfrei. |
| App ↔ MQTT ↔ HA, Automationen und Teilnehmer | Discovery, Zustände, Bilder, RTSP-Credentials, temporäre Aufnahme-URLs; je nach Gerät Steuerbefehle | Topic-Leser können sensible Daten erhalten; Schreibberechtigte und bestehende Automationen können reale Funktionen auslösen. Der Fork trennt den Nutzerbroker von der lokalen IPC `127.0.0.1:51883` (`lib/mqtt.js:27–69,101–114`). Broker-ACLs, gespeicherte Befehle und HA-Verlauf bleiben eigene Grenzen. |
| Ring/Dateiquelle → FFmpeg/go2rtc → RTSP-Leser | Audio, Video, Integrität des Streams; Netzwerklistener, lokaler Publisher und CPU | Lesen von Medien und Einspeisen von Medien sind unterschiedliche Rechte. Ein nicht gemappter Hostport isoliert nicht automatisch andere App-Netzteilnehmer. |
| Quellen/Registries → Build → Installationshost; Host → Backup/Restore | Ausführbarer Code, Herkunft, Lizenzen, Zugangsdaten und Betriebszustand | Ein korrekter Quellhash beweist keine Sicherheit aller Abhängigkeiten. Zugriff auf ein entschlüsseltes Backup kann trotz privater Dateimodi Geheimnisse offenlegen; zurückgespielte Cloud-Tokens können bereits ersetzt sein. |

## Einzelbefunde

### F-01 · Lokale Videohardware — Härtungspotenzial

- **Beleg und Risiko:** [Baseline-Ring-Manifest][ring-manifest], Zeile 27: `video: true`. [Supervisor `docker/app.py:285–287`][docker-app] erweitert dafür die Video-cgroups. Ein kompromittierter Prozess könnte auf vorhandene lokale Geräte zugreifen. In `lib`, `devices` und `scripts` der geprüften Ring-Stände kein Hinweis auf `/dev/video`, `/dev/dri`, V4L2 oder VAAPI im Medienpfad.
- **Behandlung und Funktion:** Beide Kandidaten lassen `video` weg. Fork `devices/camera.js:837–874` verarbeitet Netzwerkmedien; die dünne Paketierung verlangt in `Dockerfile:37–44` Software-Encoder. Das Entfernen der Freigabe schaltet Ring-Kameras nicht ab; `enable_cameras` ist eine separate Option.
- **Validierung und offen:** `media-and-ingress.log:2–3`, `fork-tests.log:14–15,26–29`: synthetisches Video und Audio. Reale Gerätedaten, HEVC-Last und Latenz auf Zielhardware unbekannt.

### F-02 · SSL-Mount und MQTT-TLS — Schreibzugriffsbehauptung widerlegt; Härtungspotenzial

- **Beleg und Risiko:** `map: [ssl]` war in der Baseline bereits standardmäßig read-only ([HA-Konfiguration, Folders][cfg]). Beide Kandidaten machen das explizit. Lesbare private Schlüssel bleiben für einen kompromittierten Prozess lesbar. Die [Baseline `lib/mqtt.js:58–82`][ring-mqtt-js] behandelt TLS-Dateien über freie MQTT-Optionen.
- **Behandlung und Funktion:** Dünner Starter `ring-mqtt/supervisor.mjs:12–35`: extern nur `mqtts`, Klartext nur für `core-mosquitto`. Fork `lib/mqtt-options.js:15–37`: TLS-Dateien lesen, Zertifikatsprüfung erzwingen. **Offen im geprüften Stand:** Bei automatischen Zugangsdaten wird der gemeldete Dienstport, nicht die Übereinstimmung mit dem konfigurierten Zielport geprüft. Die Optionsprüfung sperrt nicht alle Transportumleitungen; das tatsächlich installierte `mqtt`, `build/lib/connect/index.js:96–113` und `tcp.js:13–14`, berücksichtigt auch Proxys. Dazu sind entsprechende Optionen/Umgebungswerte nötig; kein Abfluss beobachtet. Das Overlay verwendet eine andere Policy einschließlich bewusstem `allow_insecure_mqtt`.
- **Validierung und offen:** `fork-tests.log:12,26` und `startup-smoke.log:1–9` belegen Zertifikatsprüfung und ausgewählte Fehlstarts. Lokale Ausnahme an tatsächlichen Host, Port und Transportweg binden; externes TLS einschließlich privater CA/Client-Zertifikat erhalten. Effektiven Endpunkt, erneute Verbindung und echten Supervisor-Dienst getrennt prüfen.

### F-03 · AppArmor — Behauptung „deaktiviert“ widerlegt; Laufzeit unbekannt

- **Beleg und Risiko:** Weder Baseline noch Kandidaten setzen `apparmor: false`. [Supervisor `docker/app.py:323–336`][docker-app] unterscheidet deaktiviert/fehlende Host-Unterstützung, eigenes Profil und Standard. Das Fehlen einer `apparmor.txt` beweist kein unconfined und kein tatsächlich wirksames Standardprofil.
- **Behandlung und Funktion:** Standard beibehalten, bis ein engeres Profil einen belegbaren Schutzgewinn bei funktionierendem Worker, FFmpeg, DNS, MQTT und Dateizugriff bringt. Bei fehlender Hostunterstützung ist die Isolation schwächer.
- **Validierung und offen:** Statische Manifest- und Quellprüfung. Auf Zielhost Docker-Sicherheitsoption und tatsächliches Prozessprofil prüfen; ein Schema- oder Scoretest ersetzt das nicht.

### F-04 · RTSP-Authentifizierung und Netz — Baseline-Lücke bestätigt; Restbefunde im Fork

- **Beleg und Risiko:** Baseline-Hostport `8554/tcp: null`, aber [Ring `lib/go2rtc.js:38–45`][ring-go] bindet intern `:8554`, ohne Authentifizierung bei leerem Paar. Ein erreichbarer App-Netzteilnehmer mit Streamkenntnis konnte Video/Audio lesen. Fork `lib/go2rtc.js:11–26` bindet bei fehlendem vollständigem Paar nur auf Loopback, mit Paar auf allen Interfaces. Der Hostport bleibt optional und aus. Das Overlay erzeugt dagegen ein privates persistentes Paar und patcht den Stable-Publisher.
- **Verbleibende Risiken im dünnen Kandidaten:** Stock-[go2rtc `internal/rtsp/rtsp.go:69–76,230–256`][go-rtsp] trennt autorisierte Leser nicht von Publishern bestehender Streams. Fork `lib/go2rtc.js:59–75,82–89` startet nach Prozessende ohne Kamerasatz neu und schreibt die Konfiguration dann nicht erneut. [go2rtc `internal/app/config.go:71–83`][go-config] überspringt unlesbare Dateien; zu den integrierten Standardlistenern gehören [API `:1984`][go-api] und [RTSP `:8554`][go-rtsp]. Ohne gültige Datei kann der Neustart deshalb mehr öffnen als vorgesehen. Kein solcher Zugriff beobachtet.
- **Behandlung und Funktion:** Autorisierte Leser von internen Publishern trennen; bei fehlender Konfiguration ohne offene Listener bleiben. Normaler Wiederanlauf muss Kameras und Authentifizierung wiederherstellen. Zugangsdaten korrekt als URL-Userinfo und für die go2rtc-Interpolation serialisieren oder nicht unterstützte Eingaben explizit abweisen: Fork `devices/camera.js:399–401` setzt Werte direkt ein, [go2rtc ersetzt Variablen vor YAML-Verarbeitung][go-config]. Im geprüften Paket ist „alphanumerisch“ lediglich dokumentiert. Ohne Paar kann HA Core den Stream absichtlich nicht lesen.
- **Validierung und offen:** `media-and-ingress.log:2–3` belegt normale synthetische Wiedergabe. Fehlerhafter Wiederanlauf, Rollen, reservierte Zeichen, echter HA-Leser und Hostport-Isolation separat prüfen. RTSP bleibt ohne Transportverschlüsselung.

### F-05 · Ingress und sensible Endpunkte — Baseline-Lücke bestätigt; Versionsgrenze fehlt

- **Beleg und Risiko:** [Baseline-Webservice:63–110][ring-web] stellt Status, Kontoeingabe und 2FA ohne Peerprüfung bereit und teilt den Login-Client zwischen Anfragen. Der Fork prüft echten Socket-Peer, Benutzer-ID und Admin-Gruppe vor den Routen; POSTs verlangen einen zusätzlichen Header. Bis zu 16 zeitlich begrenzte Versuche sind benutzergebunden (`lib/web-service.js:12–16,40–62,97–108,117–156`).
- **Offene Grenze:** Dünner Starter `supervisor.mjs:37–42` nutzt vom `/info` nur den Hostnamen. [Supervisor `2026.10.0`:325–351][old-ingress] stellt keine vertrauenswürdige Gruppenidentität her; [Supervisor `2026.12.0`:405–419][new-ingress] filtert Identitätsheader und setzt sie selbst. Ein geeigneter Proxy-Peer macht eine vom alten Proxy weitergereichte Gruppenangabe nicht autoritativ. `panel_admin` steuert die Sidebar, nicht die Routenautorisierung ([Ingress-Leitfaden][ingress]). Das Overlay hat eine eigene Versions-/Legacy-Prüfung.
- **Behandlung und Funktion:** Vor dem Start den unterstützten Mindeststand anhand des [`supervisor`-Felds aus `/info`][sv-info] prüfen, unbekannte/zu alte Stände sicher abweisen oder eine separat nachgewiesene Legacy-Authentisierung vorsehen. Keine Freigabe von `55123` als Ersatz. Das kann den Verwaltungszugang auf Altständen bewusst ausschließen.
- **Validierung und offen:** `supervisor-ingress.log:1–2`, `media-and-ingress.log:1`, `fork-tests.log:6–7,30`: Versionsunterschied im Quellcode, Middleware und synthetischer Login. Kein kompletter HA-Proxy-/Browserlauf und kein beobachteter unberechtigter Login.

### F-06 · Logs und Redaction — Härtungspotenzial; Vollständigkeit unbekannt

- **Beleg und Risiko:** Baseline setzt `debug: ring-*`; [Webservice:29–59][ring-web] reicht rohe SDK-Fehler an Log und Browser weiter. Empfänger von Diagnosedaten können private Informationen sehen. Der dünne Starter setzt `DEBUG` leer und meldet generische Startfehler (`supervisor.mjs:42–45`).
- **Behandlung und Funktion:** Fork `devices/camera.js:646–649,694–703,837–878` maskiert RTSP-/Aufnahmeattribute für Logs und unterdrückt Ereignis-FFmpeg-Ausgaben. MQTT erhält die Originaldaten für bestehende Verbraucher. Fork `lib/main.js:15–25` leitet andere Warnungen weiter; im SDK `ring-client-api@14.3.0`, `lib/rest-client.js:384–406` existieren ausführliche Fehlerdiagnosen. Deren Ausgabe hängt vom Logger ab.
- **Validierung und offen:** `startup-smoke.log:3–9` belegt nur die geprüften Startfehler. SDK-, Broker- und Medienfehlermeldungen mit synthetischen Markern prüfen. HA-Verlauf, MQTT-Attribute, Backups und für lokale Prozesse sichtbare FFmpeg-Argumente sind keine App-Logs und bleiben sensibel.

### F-07 · Container- und API-Rechte — Überberechtigung des Baseline-Companion bestätigt

- **Beleg und Risiko:** [Companion `config.yaml:13–25`][companion] fordert Hostnetz, Core-API, Video, Audio, die gesamte Core-Konfiguration schreibbar, Media und SSL. Seine Startdatei legt `/config/go2rtc.yaml` an. Ein kompromittierter Prozess könnte damit auch fremde Core-Konfiguration verändern. Beide Kandidaten enthalten den Companion nicht und fordern für Ring keine erweiterten Core-, Supervisor- oder Docker-API-Rechte an.
- **Effektive Grenze:** Dünner Starter `supervisor.mjs:4–10,17–25,37–49` entfernt Tokenvariablen vor dem Fork-Import. Auf Supervisor `2026.12.0` bleibt bei passender Sluglänge ein **app-eigener API-Unix-Socket**: [Mount `docker/app.py:467–485`][docker-app], [App-Zuordnung ohne Token und Autorisierung `security.py:344–367,477–493`][sv-auth]. Ein read-only gemountetes Socket-Verzeichnis verhindert die Kommunikation nicht. Basisrouten wie `/info` und `/services` sind vorgesehen; das ist keine Core-Adminberechtigung. Der Dockerfile setzt keinen eigenen Prozessbenutzer. Default-Capabilities und optionale Drops sind vom Host abhängig ([Supervisor:384–416][docker-app]).
- **Behandlung, Funktion und Validierung:** Nur die für Start und Dienstauflösung benötigten Rechte vorsehen. `camera-startup.log:1` belegt fehlende Tokenvariablen im Worker, nicht den Entzug aller App-Rechte. UID/GID, CapEff, Protection Mode, AppArmor, Mounts und Socket-Zugänglichkeit am Ziel feststellen. Einen anderen Prozessbenutzer erst nach Nachweis für `/data`, TLS-Dateien, Neustart und Restore übernehmen.

### F-08 · Speicherung, Rotation und Backups — Härtungspotenzial

- **Beleg und Risiko:** [Baseline `state.js:64–90`][ring-state] persistiert den Refresh-Token in JSON. Kopie der App-Daten oder eines entschlüsselten Backups überschreitet die Vertraulichkeitsgrenze, auch wenn Unix-Modi stimmen. Fork `lib/state.js:30–69,78–96`: private App-Daten, No-follow-/Dateitypprüfung, Modus `0600`, serialisierter atomarer Austausch. Der Starter setzt Umask `0077`.
- **Behandlung und Funktion:** Fork `lib/ring.js:130–174,177–191` verifiziert Konto/Profil und behandelt Tokenupdates. Ein Schreibfehler bei laufender Rotation wird gemeldet; nach anschließendem Neustart können ältere Daten vorliegen. Für den Betrieb verschlüsselte Backups, eine aktive Instanz und getrennte Rotation von Ring-Sitzung, MQTT- und RTSP-Paar vorsehen. Konsumenten nach Rotation aktualisieren.
- **Validierung und offen:** `fork-tests.log:8–18`: Wiederanmeldung, Rennen, Dateirechte und ausgewählte Speicherfehler. Restore mit synthetischen Markern und Verhalten bei widerrufenem Token offen. Eine alte Sicherung garantiert keine gültige Cloud-Anmeldung.

### F-09 · Softwarelieferkette — Komponentenbefunde bestätigt; Erreichbarkeit getrennt

- **Beleg und Risiko:** [Upstream-Dockerfile:1–20,44–58][ring-docker] hat bewegliche Basis, Downloads ohne sichtbare Prüfsummen und `npm install`; `init/s6/cont-init.d/ring-mqtt.sh:31–34` startet für `latest/dev` den Updater. Wer einen veränderlichen Eingang kontrolliert, kann Build oder spätere Laufzeit beeinflussen.
- **Behandlung und Funktion:** Dünner Dockerfile `1–12,16–34,36–48`: Node-Index, Forkarchiv/-Commit, direkte APK-Versionen und go2rtc-Asset gepinnt; Installskripte aus, kein ausgeliefertes Update-Skript. Das AMD64-go2rtc-Asset stimmt mit dem [Publisher-Digest][go-release] `4446615151954aa0dd107f69f93cbc643058d891c685c02ac93c385c67c5b922` überein. Änderungen erfolgen durch neuen geprüften Pin und Build.
- **Restbefunde:** Fork `package-lock.json:2326–2330,3446–3499` enthält `ring-client-api@14.3.0 → werift@0.22.4 → ip@2.0.1`, betroffen von [GHSA-2p57-rm9w-gvfp][ip-advisory]. Kein Aufruf der betroffenen Funktion `isPublic` im geprüften Werift-JavaScript gefunden; das ist kein Freispruch für das gesamte Image. Stock-go2rtc [`go.mod:9`][go-mod] nennt Gorilla `1.5.3`, betroffen laut [GO-2026-6278][ws-advisory]. Der Overlay-Build patcht diese Abhängigkeit; sein Binärscan gilt nicht für das Stock-Asset.
- **Validierung und offen:** Archiv-/Blobabgleich und Publisher-Digest belegt; `source-gate.log:1–5` dokumentiert Negativprüfungen. Finales OCI-Image, APK/npm/Go-Inventar, Lizenztexte/korrespondierende Quellen, SBOM, Provenance und Risikoeinstufung erreichbarer Pfade fehlen. Keine Zero-Findings-Aussage aus anderen Lockfiles übernehmen.

### F-10 · HA-App-Standards — Standardabweichungen und Kompatibilitätsänderungen

- **Beleg und Risiko:** Baseline kombiniert `webui` für einen nicht gemappten HTTP-Port mit Ingress; Companion verwendet `build.yaml` und alte `config:rw`-Notation. Die [aktuelle Referenz][cfg] erklärt Source-Build ohne `image`, `init`, Mounts, Ports und deprecated `build.yaml`. Der dünne Kandidat nutzt `init:true`, einen Node-Einstieg, manuelles Booten und experimentellen Status. Sein Starter benötigt TCP-Token und HTTP zum Supervisor; [Supervisor `security.py:413–435`][sv-auth] kennzeichnet diesen Transport als künftig entfallend.
- **Behandlung und Funktion:** Socketbasierten Start prüfen. Gegenüber Upstream bietet die dünne Paketierung nur AMD64 statt vier Architekturen, keinen `dev`-Pfad, keine konfigurierbare Diagnose, keine Watchdog-Angabe; Kameras sind initial aus. Für app-übergreifendes RTSP ist ein eigenes Paar nötig. Die lokale Erstinstallation hat eine andere volle Store-Identität und beweist kein In-place-Upgrade. Vor Entfernen genutzter Funktionen oder Plattformen ist die Entscheidung des Betreibers nötig. Agentenanweisungen nicht aus dem Greenfield-Git-Archiv übernehmen; die dortige Revision trackt `AGENTS.md`, der App-Build-Kontext ist enger.
- **Validierung und offen:** `schema.log:1–2` bezieht sich auf die mit `2026.12.0` geprüften Manifeste. Echte Store-Erkennung, Bau/Start, Upgrade unter identischer vollständiger App-ID und Restore sind eigenständige Nachweise. Erst danach Reichweite der unterstützten Plattformen angeben.

### F-11 · Supervisor-Sicherheitsbewertung — Sicherheitsbeweis widerlegt; Livewert unbekannt

- **Beleg und Risiko:** [`rating_security`][score] beginnt bei 5, gibt für Ingress +2 und zieht für Hostnetz 1 ab. Unter Annahmen Default-AppArmor, unsigniert, ohne weitere Abzüge: Ring-Baseline, Overlay und dünnes Paket rechnerisch **7/8**, historischer Companion **6/8**. Im Overlay setzt `tests/supervisor-schema.py:70–87` diese Annahmen ausdrücklich.
- **Behandlung und Funktion:** Kein Scoregewinn durch entfernte Video-Freigabe, korrekte Ingress-Autorisierung, RTSP-Rollenprüfung oder Geheimnisbehandlung; diese Maßnahmen schützen unabhängig vom Score. Keine Funktionen entfernen, nur um die Kennzahl zu erhöhen.
- **Validierung und offen:** Rechenweg gegen den versionierten Supervisor-Code geprüft. Angezeigter Wert, tatsächlich angewandtes Profil und effektive Rechte müssen am Ziel separat erhoben werden.

### F-12 · `go2rtc-hevc-fix` — historische Lücke bestätigt; heutiger Bedarf pfadabhängig

- **Beleg und Risiko:** Baseline-Companion patcht in `go2rtc-hevc-ap.patch` die RFC-7798-Aggregation von HEVC-Paketen; ein betroffener Decoder kann sonst ein eingefrorenes Bild liefern. [PR 2296][hevc-pr] wurde geschlossen. [Commit `7c3afb7`][hevc-fix] korrigiert Aggregation und markierte SEI und ergänzt Tests. Der [Vergleich mit `v1.10.0`][hevc-compare] bestätigt ihn als Vorfahren.
- **Behandlung und Funktion:** Das integrierte go2rtc `1.10.0` im dünnen Kandidaten benötigt dafür keinen separaten identischen Patch. [HA Core `2026.12.0`, Dockerfile:28–35][core] kopiert dagegen noch `1.9.15`. Ein korrigierter Producer ersetzt keinen nachgeschalteten Decoder. Eine bestehende unabhängige Companion-/HomeKit-Verwendung wäre ebenfalls separat zu migrieren.
- **Validierung und offen:** Synthetisches Audio/Video im lokalen Forkpfad ist belegt; Doorbell 2, tatsächlicher HEVC-Paketpfad, Dashboard und ggf. HomeKit nicht. Den privilegierten Companion nicht allein aufgrund der historischen Versionsnummer wieder einführen; zuerst den konkret verwendeten Wiedergabepfad feststellen.

## Nachweise, die eine Freigabe noch braucht

1. **Ziel und Funktion:** Eine Paketierungsrevision, Forkrevision, App-Identität, Scope und unterstützte Architekturmenge festlegen. Vollständige Baseline-Kompatibilität nicht aus einem AMD64-Erstinstallationstest ableiten. Fork-Korrekturen im Fork halten und mit neuem Pin übernehmen.
2. **Grenzen am endgültigen Code:** Ingress-Mindestversion, MQTT-Zielbindung, Fehler beim Medienserver-Neustart, Rollen und Zugangsdatenserialisierung prüfen; synthetische Logmarker verwenden. Negative Ergebnisse, Funktionsfolgen und akzeptierte Restrisiken festhalten.
3. **Artefakt und Runtime:** Auf isoliertem, autorisiertem Runner den regulären Einstiegspunkt aus dem endgültigen Image testen. Image-/Plattformdigest, Revision, SBOM, Herkunft, Lizenzen und Scanbefunde an genau dieses Artefakt binden. Cross-Build oder Prozessstart im Hilfsdateisystem ersetzt den Image-Start nicht.
4. **Supervisor und Betreiberabnahme:** Store-Erkennung, Installation, Rechte, Ingress, MQTT, Neustart, Update unter derselben Identität, verschlüsseltes Backup und Restore getrennt nachweisen. Beim Wechsel der Identität Alt-App gesichert und gestoppt lassen; keine zwei Instanzen mit denselben produktiven Verbindungen. Reale Ring-/HA-/Geräteprüfungen sowie Veröffentlichung benötigen separate Autorisierung.

[addon]: https://github.com/tsightler/ring-mqtt-ha-addon/tree/322340967d7c06dd8234ef522a795422fcc3e195
[ring-manifest]: https://github.com/tsightler/ring-mqtt-ha-addon/blob/322340967d7c06dd8234ef522a795422fcc3e195/ring-mqtt/config.yaml
[companion]: https://github.com/tsightler/ring-mqtt-ha-addon/blob/322340967d7c06dd8234ef522a795422fcc3e195/go2rtc-hevc-fix/config.yaml
[ring]: https://github.com/tsightler/ring-mqtt/tree/d28fdbd56a850d57cce2fdf43a438033e78f1e6b
[ring-web]: https://github.com/tsightler/ring-mqtt/blob/d28fdbd56a850d57cce2fdf43a438033e78f1e6b/lib/web-service.js
[ring-state]: https://github.com/tsightler/ring-mqtt/blob/d28fdbd56a850d57cce2fdf43a438033e78f1e6b/lib/state.js
[ring-mqtt-js]: https://github.com/tsightler/ring-mqtt/blob/d28fdbd56a850d57cce2fdf43a438033e78f1e6b/lib/mqtt.js
[ring-go]: https://github.com/tsightler/ring-mqtt/blob/d28fdbd56a850d57cce2fdf43a438033e78f1e6b/lib/go2rtc.js
[ring-docker]: https://github.com/tsightler/ring-mqtt/blob/d28fdbd56a850d57cce2fdf43a438033e78f1e6b/Dockerfile
[fork]: https://github.com/micschr0/ring-mqtt
[cfg]: https://contributors.home-assistant.io/apps/reference/configuration/
[ingress]: https://contributors.home-assistant.io/apps/guides/ingress/
[sv]: https://github.com/home-assistant/supervisor/tree/8ee64eb99ba042c58a0321e11d3af9f88bce7599
[docker-app]: https://github.com/home-assistant/supervisor/blob/8ee64eb99ba042c58a0321e11d3af9f88bce7599/supervisor/docker/app.py
[old-ingress]: https://github.com/home-assistant/supervisor/blob/5e948a2545319e7031400666c6910fc172ebc954/supervisor/api/ingress.py
[new-ingress]: https://github.com/home-assistant/supervisor/blob/8ee64eb99ba042c58a0321e11d3af9f88bce7599/supervisor/api/ingress.py
[sv-info]: https://github.com/home-assistant/supervisor/blob/8ee64eb99ba042c58a0321e11d3af9f88bce7599/supervisor/api/root.py#L40-L49
[sv-auth]: https://github.com/home-assistant/supervisor/blob/8ee64eb99ba042c58a0321e11d3af9f88bce7599/supervisor/api/middleware/security.py
[score]: https://github.com/home-assistant/supervisor/blob/8ee64eb99ba042c58a0321e11d3af9f88bce7599/supervisor/apps/utils.py#L26-L98
[core]: https://github.com/home-assistant/core/blob/7574142344f54a1d052918c7ecb7c5172f2a7dcb/Dockerfile#L28-L35
[go-release]: https://api.github.com/repos/AlexxIT/go2rtc/releases/tags/v1.10.0
[go-config]: https://github.com/AlexxIT/go2rtc/blob/e220416fd477324be6d4e85491b1b2903a8bf4ee/internal/app/config.go#L71-L83
[go-rtsp]: https://github.com/AlexxIT/go2rtc/blob/e220416fd477324be6d4e85491b1b2903a8bf4ee/internal/rtsp/rtsp.go
[go-api]: https://github.com/AlexxIT/go2rtc/blob/e220416fd477324be6d4e85491b1b2903a8bf4ee/internal/api/api.go
[go-mod]: https://github.com/AlexxIT/go2rtc/blob/e220416fd477324be6d4e85491b1b2903a8bf4ee/go.mod#L9
[ip-advisory]: https://github.com/advisories/GHSA-2p57-rm9w-gvfp
[ws-advisory]: https://vuln.go.dev/ID/GO-2026-6278.json
[hevc-pr]: https://github.com/AlexxIT/go2rtc/pull/2296
[hevc-fix]: https://github.com/AlexxIT/go2rtc/commit/7c3afb7b41d948b6c74f7a2dadf49f192c223142
[hevc-compare]: https://api.github.com/repos/AlexxIT/go2rtc/compare/7c3afb7b41d948b6c74f7a2dadf49f192c223142...v1.10.0

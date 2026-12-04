# Wartung und Prüfung des Quellteststands

`2026.12.1` basiert auf der [Ring-MQTT-App](https://github.com/tsightler/ring-mqtt-ha-addon/tree/322340967d7c06dd8234ef522a795422fcc3e195). Die Dockerfiles binden die Basisimages und die Quellstände von Ring-MQTT und go2rtc an überprüfbare Digests bzw. Commits. Die [Architektur](ARCHITECTURE.md) dokumentiert die Zuordnung, die Vertrauensgrenzen und die Lizenzen. Upstream-Pins und Funktionsänderungen getrennt prüfen; bei neuen Pins die Patch-Anwendung, Abhängigkeiten, Plattformen und Lizenzhinweise erneut prüfen.

## AMD64 prüfen

Lokal aus dem vollständigen Git-Archiv auf einem isolierten AMD64-Linux-System mit Docker und Buildx:

```bash
revision=$(git rev-parse HEAD)
umask 077
out=$(mktemp -d "$HOME/ring-host-evidence.XXXXXXXX")
git archive --format=tar "$revision" > "$out/source.tar"
tar -xf "$out/source.tar" -C "$out" tests/host-images.sh
bash "$out/tests/host-images.sh" --isolated-host "$out/source.tar" "$out"
```

Der Test braucht einen lokalen Docker-Daemon am Standard-Socket, Git, Bash, Python 3, curl, iproute2 und GNU-Basiswerkzeuge. Docker legt das temporäre interne Netz `172.30.32.0/23` an. Für den Companion müssen `1984`, `1985`, `8443`, `8554` und `8555` frei sein. Verwende keine produktive Home-Assistant-Installation und keine echten Ring-Daten. Zwei `OK`-Zeilen in `ring-host.*/results.txt` belegen die beiden gestarteten AMD64-Tests.

Der Workflow `Verify AMD64 test apps` startet nur manuell auf `main` des öffentlichen Test-Repositorys. Ein Standard-Ubuntu-Runner prüft Regressionen und npm-Abhängigkeiten und führt denselben AMD64-Test für Ring-MQTT und den Companion aus. GitHub zeigt die Workflow- und Job-Logs. Die vollständigen Build-/Smoke-Logs und Image-Nachweise verbleiben auf dem temporären Runner; der Workflow lädt keine Artefakte hoch und veröffentlicht keine Images.

## Abnahmegrenzen

Die Deklarationen für ARM bleiben erhalten. Die vollständige Plattformmatrix und der OCI-/SBOM-/Provenance-Prüfer bleiben für einen separat eingerichteten, isolierten Runner verfügbar. Ein erfolgreicher AMD64-Lauf belegt weder ARM noch Store-Import, Supervisor-Installation, HomeKit oder echte Ring-Hardware. Die [Migration](MIGRATION.md) hält diese Abnahme separat. Vor einer Image-Verteilung sind die tatsächlichen Artefakte, ihre Lizenztexte und korrespondierenden Quellen zu prüfen.

# Wartung, Build und kontrollierte Freigabe

Stand: 2026-12-04 (UTC). Der Teststand `2026.12.1` liegt lokal auf `hardening/local-candidate`. `322340967d7c06dd8234ef522a795422fcc3e195` ist die Baseline. Der [private Prüf-Commit](TEST-REPORT.md#privater-github-actions-lauf-vom-4-dezember-2026) und der lokale Stand mit korrigierten Tests sind keine Freigabe-Commits.

## Upstream und Prüfungen

1. Bei jeder Kandidatenrunde [Supervisor-Releases](https://github.com/home-assistant/supervisor/releases), [Ring-MQTT-Releases und Issues](https://github.com/tsightler/ring-mqtt/releases), [App-Quellen](https://github.com/tsightler/ring-mqtt-ha-addon), [go2rtc-Releases](https://github.com/AlexxIT/go2rtc/releases) sowie GitHub-Advisories prüfen. Versions- und Funktionsänderungen getrennt reviewen. Bei einem neuen Upstream-Pin den Digest-Index, jede Plattform, die Asset-Checksummen bzw. Publisher-Attestierungen und die Lizenzlage neu erfassen.
2. `ring-mqtt/upstream.patch` mit `git apply --recount --check` gegen das gepinnte Image bzw. die zugehörigen Quellen prüfen. Unterschiede erklären; kein automatischer Fallback. `npm ci --omit=dev --ignore-scripts --no-audit --fund=false` und `npm audit --omit=dev --audit-level=high` im Verzeichnis `ring-mqtt/overlay` ausführen. Besonders Werift und das bestehende Ring-SDK nur bei nachgewiesener Kompatibilität aktualisieren.
3. Go- und Security-/Regressionstests, `actionlint`, Quellprüfung und Matrix-Builds aus [TEST-REPORT.md](TEST-REPORT.md) ausführen. `.github/workflows/check.yml` baut aus `git archive`, prüft Kontext und einzelne Layer und startet die regulären Entrypoints gegen einen synthetischen Supervisor. QEMU/Binfmt wird ausschließlich auf kurzlebigen GitHub-gehosteten Runnern für ARM eingerichtet. `contents: read`, keine produktiven Secrets, kein Registry-Login, keine Publish-Jobs und kein `pull_request_target`.
4. Vor Freigabe für jedes Image OCI-Konfig und Digest, Commit, Plattform, SBOM, Lizenzinformationen und verbleibende Advisories festhalten. Für jedes OCI-Bundle im Bundle-Verzeichnis `sha256sum -c SHA256SUMS` ausführen und `python3 <Checkout>/tests/verify-oci.py image.oci.tar <Plattform> | cmp - manifest.json` prüfen. SBOM und Lizenz-/Quellpaket mit dem realen Image abgleichen: Alpine-Installationsdatenbank, installierte npm-Module, Go-Build-Metadaten der ausgelieferten ELFs sowie kopierte Basisdateien (S6/Bashio). Hoch/kritisch nur bei belegter Behandlung oder nachweislich inaktiver betroffener Komponente schließen. Image-Tags als unveränderlich behandeln: vor Veröffentlichung auf Existenz prüfen, nie überschreiben, Digest bei Abruf mit der Freigabeliste vergleichen.

Für den Companion den im Dockerfile gepinnten go2rtc-Quellcommit und `go2rtc-hevc-fix/upstream.patch` gemeinsam prüfen. Die Signalisierung sowohl gegen das Core-Ereignisprotokoll als auch gegen den älteren Befehl testen. Bei Aktualisierungen alle Netzwerkserver, Tunneling-Module und HomeKit-HAP getrennt vom privaten Verwaltungs-Socket prüfen. Für manuelle Quellbuilds ist die Source-Revision extern mitzuprotokollieren, sofern `BUILD_REVISION` nicht gesetzt ist.

Für `branch: dev` den separat gepinnten Ring-Commit, `ring-mqtt/dev/upstream.patch` und den eigenen npm-Lockfile gemeinsam aktualisieren. Die Tests des Go-Diensts, seinen echten Steuerkanal und den autorisierten RTSP-Pfad sowie den Start mit `branch: addon` testen. Beide Payloads sind Teil desselben Ring-Images und müssen in dessen SBOM und Lizenzpaket erfasst werden.

`ringstream` wird im Dockerfile ohne Go-VCS-Stempel gebaut. Zum ELF-Abgleich denselben gepinnten Quellbaum und Patch, dieselbe Go-Version und dieselben plattformspezifischen Build-Flags verwenden. Vor Freigabe den Hash des tatsächlich aus dem OCI-Image extrahierten Binaries dem freigegebenen Quellstand, Patch und Plattformmanifest zuordnen.

Für das integrierte Stable-go2rtc `ring-mqtt/stable-go2rtc.patch` gegen dieselbe gepinnte go2rtc-Revision wie beim Companion prüfen. Bei Updates die drei Go-Modulgraphen und gelieferten Binaries getrennt scannen und die RTSP-Grenzen prüfen: Stable-Publisher auf Loopback, Companion-Eingang nach bewusster LAN-Freigabe.

## CalVer und Kanal

Die App-Version ist `YYYY.M.N`, Monate ohne führende Null und `N` ab `1`. `2026.12.1` verwendet Ring-MQTT `v5.9.3` bzw. den separat gepinnten `dev`-Payload und go2rtc `v1.10.0` mit lokalen Härtungsänderungen. Die nächste Version im Dezember ist `2026.12.2`; der Monatszähler beginnt im Januar bei `2027.1.1`. Die [Tests](TEST-REPORT.md) belegen den Versionsvergleich. Für Supervisor bleibt der Image-Tag exakt der App-CalVer; die Registry-Referenz im Feld `image` enthält allein den Repository-Namen. Beide lokalen Test-Manifeste haben derzeit kein `image`-Feld.

Lokale Identitäten: `local_ring_mqtt_test` und `local_go2rtc_hevc_fix_test`. Der öffentliche Testkanal hätte dieselben Kurz-Slugs unter seinem eigenen Repository-Präfix; die vollständigen Slugs unterscheiden sich von lokalem Test und Upstream.

### Vorgeschlagene Publikationsziele

| Inhalt | Ziel für `2026.12.1` | Plattformen bzw. Ref |
|---|---|---|
| App-Repository | `https://github.com/micschr0/ring-mqtt-ha-app-test` | `refs/heads/main` als Default; exakter öffentlicher Commit noch offen |
| Ring-MQTT mit Stable und `dev` | `ghcr.io/micschr0/ring-mqtt-ha-app-test:2026.12.1` | `linux/amd64`, `linux/arm64`, `linux/arm/v6`, `linux/arm/v7` |
| go2rtc-Companion | `ghcr.io/micschr0/ring-go2rtc-ha-app-test:2026.12.1` | `linux/amd64`, `linux/arm64`, `linux/arm/v7` |

Die Ziele sind nicht freigegeben. Anonyme Abfragen am 2026-12-04 UTC: GitHub-Repository und `main` `404`, GHCR-Pull-Token für beide Repository-Namen `403`. Damit sind weder die private Existenz noch Schreibrechte bestätigt. `2026.12.2` ist nur das Beispiel für einen späteren Update-Test, kein vorhandenes Tag und kein Teil einer Freigabe für `2026.12.1`.

1. Aus einem geprüften Commit beide App-Verzeichnisse für alle deklarierten Architekturen bauen. Git-Archiv und Build-Allowlist verwenden; lokale Agenten-Dateien, Arbeitsdateien, vorinstallierte `node_modules` und private Protokolle ausschließen.
2. Für die spätere Zustimmung genau benennen: Ziel-Repository, Ref, App-Version, Build-Commit und gegebenenfalls abweichenden öffentlichen App-Commit; freizugebende Dateiliste einschließlich Dokumentation; beide OCI-Index-Digests und alle sieben Plattform-Manifest-Digests; zugehörige SBOM, Lizenztexte/korrespondierende Quellen und Provenance samt Dateinamen und Prüfsummen. Attachments und Sichtbarkeit ausdrücklich benennen. Diese finalen Angaben liegen noch nicht vor.
3. Erst nach separater Zustimmung zu Ziel und Umfang die geprüften Image-Indizes veröffentlichen und die freigegebenen Test-Manifeste auf `main` mit GHCR-Repository-Namen ohne Tag im jeweiligen `image`-Feld bereitstellen. Vor Veröffentlichung Schreibrechte für genau diese Ziele und freie, unveränderliche Tags bestätigen. Der Publikationsstand muss dieselben nachgewiesenen Build-Eingaben verwenden.
4. Anonymen Git-Abruf und alle Plattform-Digests nach der Veröffentlichung prüfen. Das belegt nur Kanalverfügbarkeit. Store-Import, Installation/Start, Update und Restore sind getrennte Abnahmen auf HA OS ([Migration](MIGRATION.md)).

### Benötigter Prüfrunner

- Disponibler Linux-Host oder -VM mit Shell-Zugang und autorisiertem Docker-Daemon am selben Host. Docker Engine/Buildx/BuildKit müssen reguläre Dockerfile-`RUN`, `docker run`, `docker exec`, Bind-Mounts, Image- und OCI-Export ermöglichen. Die Runtime muss Session-Keyrings anlegen können; die Docker-Standard-Bridge und ein internes Testnetz `172.30.32.0/23` mit festen Container-IP-Adressen sowie `--network host` für den Companion müssen funktionieren. Das Subnetz darf sich nicht mit vorhandenen Netzen überschneiden; `1984/tcp` und `1985/tcp` müssen für den Companion-Smoke am Host verfügbar sein.
- Funktionsfähige Ausführung für `amd64`, `arm64`, `arm/v6` und `arm/v7`: nativ oder mit eingerichtetem QEMU/binfmt. Falls die Registrierung erforderlich ist, braucht der autorisierte Betreiber dafür auf dem disponiblen Runner die nötigen Host-Rechte. Ein erfolgreicher Cross-Build allein genügt nicht. Die beiden Host-Netz-Ports bei parallelen Companion-Smokes durch getrennte Runner isolieren.
- Git, Bash, Python 3, curl, tar und für den OCI-Import Skopeo und jq; ausgehender Zugriff auf die gepinnten Quellen und Basisimages sowie Alpine-, npm- und Go-Bezugsquellen inklusive Go-Checksum-Datenbank. Speicherplatz für die sieben Build-/Testartefakte und private Ablage für OCI-Layouts, SBOM, Provenance, Lizenzquellen und Protokolle. Der normale Workflow-Pfad mit `--load --provenance=false` prüft Start und Layer, liefert aber keine OCI-Bundles. Für die vollständige Abnahme auf einem anderen autorisierten Runner die Export-, Import- und Nachweiskommandos aus dem privaten Workflow-Pfad verwenden.
- Für die Matrix auf einem bereitgestellten Linux-Host genügt Zugriff auf den konkreten Quellstand und Runner; kein Ring-Zugang, kein GHCR-Login und keine GitHub-Schreibrechte nötig. GitHub-Schreibzugriff ist für die private Actions-Alternative separat zu genehmigen, GHCR-Schreibzugriff erst für eine Veröffentlichung. Der hier verfügbare Docker-Kontext zeigt ausschließlich auf den blockierten lokalen Daemon.

### Lokaler Test auf einem eigenen AMD64-Linux-Host

[`tests/host-images.sh`](../tests/host-images.sh) baut standardmäßig **nur die beiden AMD64-Images** aus einem Git-Archiv und führt die korrigierten synthetischen Starttests aus. Dafür sind weder QEMU noch Skopeo, jq oder der zusätzliche BuildKit-Container erforderlich. Der Weg ist für den persönlichen Starttest gedacht; er baut keine Release-Artefakte.

**Voraussetzungen:** Separate AMD64-Linux-Test-VM oder isolierter Testhost, lokaler Docker Engine am Standard-Socket, Docker Buildx, Git, Bash, Python 3, curl, iproute2 und GNU-Basiswerkzeuge. Richtwert: 4 vCPU, 8 GiB RAM und 20 GiB freier Docker-Speicher. Öffentliche Pulls der gepinnten Images und Zugriff auf Git-, Alpine-, npm- und Go-Bezugsquellen sind nötig. Ein echter AMD64-Containerstart mit Bind-Mount prüft früh, ob Docker die Datei des Testhosts sieht.

**Isolation:** Docker muss in der Test-VM die Standard-Bridge und das temporäre interne Netz `172.30.32.0/23` anlegen dürfen. Der Companion prüft im **Netz der Test-VM** seine echten Listener; `1984`, `1985`, `8443`, `8554` und `8555` müssen frei sein. Nicht auf einem Produktiv-/HA-System ausführen. Das Skript ändert keine Firewall-, Routen-, Daemon- oder binfmt-Konfiguration von Hand. Docker verwaltet das temporäre Testnetz innerhalb der Test-VM. Keine echten Konten, Tokens, Geräte oder produktiven Mounts verwenden.

Zuerst in der Host-Shell prüfen, ob der Checkout sichtbar und der Docker-Daemon ein anderer ist:

```bash
git -C /home/claude/projects/ring-mqtt-ha-app rev-parse --show-toplevel HEAD
docker info --format '{{.Name}} {{.ID}} {{.KernelVersion}}'
```

In der Agentenumgebung hat der Checkout einen 9p-Mount; das beweist nicht, dass die Host-Shell denselben Pfad sieht. Der blockierte Agent-Daemon meldet ID `1287c616-464b-4afe-af9f-bfdcce5f5114` und Kernel `4.19.0-gvisor`. Dieselbe ID ist kein neuer Runner.

Aus dem Checkout mit dem **geprüften lokalen Handoff-Commit** (Revision vor Verwendung mit `git rev-parse HEAD` bestätigen):

```bash
revision=$(git rev-parse HEAD)
umask 077
mkdir -p "$HOME/ring-host-evidence"
source_tar="$HOME/ring-host-evidence/source-$revision.tar"
git archive --format=tar "$revision" > "$source_tar"
sha256sum "$source_tar"
```

Wenn die Test-VM keinen Zugriff auf den Checkout hat, nur dieses Archiv über eine bereits vorhandene private VM-Freigabe kopieren. Auf dem Ziel die SHA-256 mit der angezeigten Summe vergleichen und `source_tar` auf den dortigen absoluten Pfad setzen. Das Archiv enthält das Skript; weder ein Git-Push noch ein Repo-Login ist nötig. Auf der Test-VM:

```bash
mkdir -p "$HOME/ring-host-evidence"
handoff=$(mktemp -d "$HOME/ring-host-evidence/handoff.XXXXXXXX")
tar -xf "$source_tar" -C "$handoff" tests/host-images.sh
bash "$handoff/tests/host-images.sh" --isolated-host "$source_tar" "$HOME/ring-host-evidence"
```

**Ergebnis:** `~/ring-host-evidence/ring-host.<ID>/` mit `revision`, `platform-probes.txt`, `results.txt` und je App `run.log`, `image-inspect.json`, Alpine-Paketinventar und `SHA256SUMS`. Ring enthält zusätzlich den Hash des tatsächlich gebauten `ringstream`. Erfolg sind zwei AMD64-`OK`-Zeilen in `results.txt`, jeweils erst nach dem Smoke. Der Lauf stoppt beim ersten Fehler; zur Auswertung genügen zunächst `revision`, `results.txt` (falls vorhanden) und das betroffene `run.log`.

Die Starttests lesen Logs und entfernen Container und das Testnetz nur anhand der beim Anlegen erfassten Docker-IDs. Fehlt bei einem Fehlschlag die ID, gibt es keinen Rückgriff auf Namen. Der Host-Runner bewahrt die Git-Archivmodi innerhalb des privaten Ergebnisverzeichnisses (`0700`).

Der Host-Runner vergibt und löscht keine Image-Tags im Docker-Daemon. Er startet Container mit der vom Build oder Import gemeldeten vollständigen Image-ID. Kann Docker diese ID nicht eindeutig bestätigen, bricht der Lauf ab. Auch wenn ein anderer Prozess das Image inzwischen getaggt hat, entfernt der Runner es nicht. Test-Images, Basisimage- und Build-Caches bleiben im Docker-Speicher. Temporäre Importdateien werden entfernt; im Vollmodus wird der BuildKit-Container nur anhand seiner verifizierten ID entfernt. Sein Cache-Volume bleibt erhalten.

Lokale Regressionstests mit simulierten Docker- und Skopeo-Aufrufen decken vorhandene Tags, Daemonfehler, Build- und Importfehler, Namenskollisionen und gleichzeitiges Retagging ab. Sie ersetzen keinen Lauf auf dem isolierten Testhost.

**Separate Sieben-Plattform-Prüfung und OCI-Nachweise:** Auf einem bereits dafür eingerichteten, isolierten Runner `--full-matrix` an denselben Aufruf anhängen. Zusätzlich nötig: ARM- und AArch64-QEMU/binfmt mit `F`-Flag, Python ≥ 3.11, Skopeo und jq; das Skript installiert oder registriert nichts. Rechenrichtwert: 4 vCPU, 8–16 GiB RAM, 30 GiB frei für Docker und 10 GiB für Ergebnisse (40 GiB auf gemeinsamer Partition); unter Emulation kann der Lauf länger als eine Stunde dauern. Der Modus baut mit dem gepinnten CI-Builder/Scanner, verifiziert und importiert sieben OCI-Archive und kennzeichnet erst nach bestandenem Smoke alle sieben Zeilen mit `OK`. Neben den AMD64-Nachweistypen entstehen je Plattform `image.oci.tar`, `manifest.json`, SPDX-SBOM und Provenance. Damit stehen überprüfbare Einzelarchive zur Verfügung. Kombinierte Release-Indizes sowie vollständige Lizenztexte und korrespondierende Quellen bleiben ein eigener Freigabeschritt. Ein persönlicher AMD64-Lauf belegt keine ARM-Laufzeit und keine echte Supervisor-Installation.

### Private GitHub-Actions-Alternative

Vor dem genehmigten Push am 2026-12-04 UTC geprüft: Die aktive `gh`-Identität `micschr0` hatte laut API Push-/Adminrechte auf `micschr0/agent-sandbox`. Das Repository war privat, kein Fork, nicht archiviert; `main` war der Default-Branch. Actions waren aktiviert, die Standard-Tokenrechte lesend. Die API zeigte einen Kollaborator (das Konto selbst), aktiviertes Forking, keine Repository-Actions-Secrets, Variablen oder Environments und keine registrierten Self-hosted Runner. Der Ziel-Ref war vor dem Push frei; `micschr0/ring-mqtt-ha-app-test` war auch authentifiziert nicht erreichbar (`404`).

- **Ein Versuch, abgeschlossen:** Der geprüfte Commit auf `refs/heads/ring-mqtt-ci/2026.12.1` in **`micschr0/agent-sandbox` (privat)** löste genau einen Lauf aus. [Prüfbericht](TEST-REPORT.md#privater-github-actions-lauf-vom-4-dezember-2026): sieben OCI-Builds und Importe bestanden, alle Smokes scheiterten am Test-Supervisor, keine Artefakte hochgeladen. Der private Ref bleibt bestehen. Ein weiterer Push und GitHub-Actions-Lauf wurden abgelehnt.
- **Datenumfang:** Der private Push überträgt den Kandidaten-Tree einschließlich der freigegebenen Projektdokumentation an GitHub. Der Hosted Runner verarbeitet ihn; GitHub und Repository-Leseberechtigte können Commit, Logs und die privaten Actions-Artefakte sehen. Die Artefakte enthalten ausführbare Images sowie Komponenten- und Build-Metadaten. Die eintägige Artefaktfrist löscht weder den Branch noch die Logs. Keine Produktivdaten, Ring-Zugangsdaten, weiteren Secrets oder lokalen Agenten-Dateien übertragen; kein GHCR-/Packages-Zugang oder öffentlicher Kanal für diesen Lauf.
- **Ein bestehender Workflow:** [`.github/workflows/check.yml`](../.github/workflows/check.yml) nutzt weiterhin sieben `ubuntu-24.04`-Jobs für Builds und Entrypoint-Smokes, mit QEMU/binfmt für `arm64`, `arm/v6` und `arm/v7`. Auf der privaten Prüf-Ref darf nur der Anlage-Push im ersten Run-Versuch Jobs ausführen. Jeder Plattformjob exportiert sein Image ohne Registry-Push als OCI-Tar mit SPDX-SBOM und BuildKit-Provenance (`mode=min`). [`tests/verify-oci.py`](../tests/verify-oci.py) prüft Digest, Layer-Ausschlüsse und die Attestation-Subjects. Skopeo konvertiert die geprüfte Plattform für denselben Smoke in ein lokales Docker-Archiv. Der Konfigurationsdigest vor dem Laden und die Layer-DiffIDs nach dem Laden müssen übereinstimmen. Erst nach Erfolg werden OCI-Tar, Manifest-Nachweis und Prüfsummen als Actions-Artefakt für **einen Tag** abgelegt. Das sind sieben Plattform-Kandidaten, keine zwei fertig zusammengesetzten Release-Indizes und keine signierte GitHub-Attestierung oder vollständigen Lizenzquellen.
- **Kostenrahmen für einen Versuch:** Die acht Standard-Linux-x64-Jobs haben 185 Runner-Minuten Zeitlimit (7 × 25 + 10). Mit einer zusätzlichen Abrechnungsminute je Job und `0,006 USD/min` sind das `1,158 USD` Compute vor Freikontingent. Der Workflow lässt je Plattform höchstens `1 GB` Artefaktdaten zu (sieben Bundles, eintägige Aufbewahrung). Selbst mit zwei Tagen zu `0,25 USD/GB-Monat` ohne Freibetrag und einem 28-Tage-Monat ergibt das rund `0,13 USD` Speicher. Der konservative Gesamtansatz von rund `1,29 USD` liegt unter `2 USD`. Plan, Restkontingent und Budget waren per aktivem Token nicht einsehbar. Private Free-/Pro-Konten haben laut GitHub monatlich `12`/`18 USD` Compute und `500 MB`/`1 GB` Artifact-Speicher. Kein größerer Runner, kein Cache-Upload, keine Budgeterhöhung und keine automatische Wiederholung.

Quellen für Konditionen: [GitHub Actions-Abrechnung](https://docs.github.com/billing/concepts/product-billing/github-actions), [Runner-Spezifikationen](https://docs.github.com/actions/reference/runners/github-hosted-runners), [Ubuntu-Runner-Software](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md). Für spätere Veröffentlichung gelten weiterhin die separate Freigabe und die davon getrennten GHCR-Ziele.

Rollback innerhalb einer Identität: vorherige verifizierte Images/Tags verfügbar lassen, ein verschlüsseltes Backup des alten Stands aufbewahren und es bei Bedarf gemäß [MIGRATION.md](MIGRATION.md) wiederherstellen. Einen fehlgeschlagenen oder kompromittierten Tag nicht neu belegen.

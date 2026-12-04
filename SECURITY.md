# Sicherheit und Meldung

Dieser Stand ist für eine separate Test-App vorgesehen. Die [Sicherheitsbewertung](docs/SECURITY-ASSESSMENT.md), das [Threat Model](docs/THREAT-MODEL.md) und der [Testbericht](docs/TEST-REPORT.md) beschreiben die belegten Grenzen.

Schutzmodus eingeschaltet lassen. Für Ring-Login Home Assistant über HTTPS und den vorgesehenen Ingress verwenden. MQTT-ACLs, TLS und RTSP-Portfreigaben sind Teil der Installation. RTSP und MQTT-Statusdaten können private Informationen transportieren. Backup und App-Protokolle wie Zugangsdaten behandeln.

Sicherheitsbefunde zuerst privat an die zuständige Repository-Verwaltung melden. Eine öffentliche Meldeadresse für diesen Teststand ist noch nicht freigegeben. Keine Tokens, Passwörter, Alarmcodes, privaten Schlüssel, echten Gerätekennungen, Stream-URLs oder Rohprotokolle weitergeben. Betrifft ein Befund eine Upstream-Komponente, die Koordination mit deren Betreiber vor externer Weitergabe abstimmen.

# Myodoo-Docker

(c) 2016 till now by Equitania Software GmbH

[🇩🇪 Deutsch](#deutsch) | [🇬🇧 English](#english)

<a name="deutsch"></a>
## Deutsch

### Über dieses Repository

Dieses Repository enthält eine Sammlung von Docker-Konfigurationen und Verwaltungsskripten für Odoo-Installationen. Es wird täglich in der professionellen Administration von Kundensystemen eingesetzt — vom Provisionieren eines frischen Servers über die Härtung bis zu Backup, SSL und Wartung.

### Schnellstart

➡️ **Kompletter Leitfaden vom frischen Server bis zum laufenden Odoo-live/test-System:** [docs/INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md)

Für einen **frisch installierten Debian-/Ubuntu-Server** ist `bootstrap.sh` der Einstiegspunkt. Es richtet die Grundausstattung (Docker, nginx, certbot, UFW, fail2ban, automatische Sicherheitsupdates) ein und ruft anschließend `getScripts.py` auf.

```bash
# Out-of-the-box-Initialisierung (als root):
curl -fsSL https://raw.githubusercontent.com/equitania/myodoo-docker/2026/scripts/bootstrap.sh \
  -o /opt/myodoo-bootstrap.sh && chmod +x /opt/myodoo-bootstrap.sh && /opt/myodoo-bootstrap.sh

# Klassische Installation der Skripte (falls bootstrap nicht genutzt wird).
# Fehlt Docker, bietet getScripts.py bootstrap.sh selbst an und startet es auf Wunsch.
apt install git python3-requests
git clone -b 2026 https://github.com/equitania/myodoo-docker.git
cp myodoo-docker/getScripts.py /root/
./getScripts.py && exec fish

# DNS-Optimierung (eigenständig)
./getScripts.py --dns-check
```

### Server-Lifecycle / Provisioning-Workflow

Die Tools sind auf einen klaren Ablauf abgestimmt:

1. **`bootstrap.sh`** — Grundausstattung auf frischem Server (idempotent, abschaltbar).
2. **`getScripts.py`** — Fish-Shell, Aliase/Funktionen und alle Verwaltungsskripte nach `/root`.
3. **`.env` pflegen** — `/root/.config/myodoo-docker/.env` (SSH-Port, erlaubte IPs) für die Härtung.
4. **`server_hardening.py`** — erst Audit (ohne `--apply`), dann `--apply` (UFW, fail2ban, SSH, sysctl, auditd, AIDE …).
5. **`setup-maintenance-cron.sh`** — Wartungs-Cron (Backup, Cert-Erneuerung, DSGVO-Weblog-Bereinigung); seit getScripts 9.35.0 legt `ups` ihn selbst an, sobald Docker da ist — das Skript bleibt für `--remove`.

### Hauptkomponenten

#### 1. Provisionierung & Härtung

- **bootstrap.sh** (v1.16.x)
  - Out-of-the-box-Initialisierung für frische **Debian 12/13** und **Ubuntu 20.04/22.04/24.04/26.04**
  - Installiert Docker CE (offizielles Repo), nginx (nginx.org), certbot, UFW (installiert, aber bewusst DEAKTIVIERT), fail2ban-Baseline, unattended-upgrades
  - Generiert `en_US.UTF-8`-Locale auf Minimal-Images (z. B. IONOS), bei denen SSH mit `LANG=en_US.UTF-8` verbindet, die Locale aber nicht installiert ist (perl/apt-Warnungen)
  - Self-Install nach `/opt`, idempotent, jede Stufe per Umgebungsvariable abschaltbar (`INSTALL_DOCKER`, `INSTALL_NGINX`, `INSTALL_CERTBOT`, `INSTALL_UFW`, `INSTALL_FAIL2BAN`, `INSTALL_UNATTENDED`)
  - Pinnt den Storage-Treiber `overlay2` — **wegen der Geschwindigkeit**, gemessen am 15.08.2026 an einem echten Odoo-Build: kalt 14 s gegen 37 s, warm 0–1 s gegen 35–36 s, weil der containerd-Store seinen Build-Cache an den Prune verliert, den `doup` nach jedem Update ausführt (bis `update_docker_odoo.py` v5.14.x ein `docker system prune -f`, seit v5.15.0 `docker image prune -f` + `docker builder prune -f` — der Build-Cache geht so oder so). `DOCKER_STORAGE_DRIVER=""` schaltet das ab
  - Baut nach der Installation ein zweizeiliges Image und startet es: Ein Daemon, der Images ohne Dateisystem exportiert, besteht jede andere Prüfung. `DOCKER_SMOKE_TEST=0` schaltet es ab

- **server_hardening.py** (v1.13.x)
  - Config-getriebenes Audit-/Apply-Tool (`hardening_config.yaml`); `--json` liefert das Audit als ein JSON-Dokument (genutzt von `chk` und `ups`)
  - Module: `ufw`, `fail2ban`, `ssh`, `sysctl`, `sysctl_persist`, `kernel_modules`, `docker`, `auto_updates`, `auditd`, `aide`, `nginx`, `ports`
  - Ohne `--apply` reiner Dry-Run; mit `--apply` werden Dateien geändert (jeweils mit Timestamp-Backup)
  - Lockout-sicher: SSH-Config wird erst nach `sshd -t` atomar getauscht; Docker wird nie automatisch neugestartet
  - `.env` füllt die Platzhalter (SSH-Port, erlaubte Quell-IPs); `--help` erklärt jedes Modul ausführlich
  - SSH-Portwechsel als Übergang (`--ssh-transition begin|finish|status`): alter und neuer Port bleiben offen, bis eine Anmeldung über den neuen Port von einer Admin-IP vorliegt; `ups` schließt den alten Port danach selbst

- **dist-upgrade-debian.sh** (v1.0.x)
  - Geführtes Debian-Major-Upgrade (z. B. bookworm → trixie), phasenweise nach den Release Notes
  - Sichert alle apt-Quellen vor dem Umschreiben; fragt vor Reboot nach; verweigert die Ausführung auf Ubuntu

#### 2. Verwaltungsskripte

- **getScripts.py** (Version 9.x)
  - Hauptinstallationsskript: Fish Shell mit Starship Prompt, alle Werkzeuge/Abhängigkeiten
  - Aktualisiert bestehende Installationen, verteilt die Verwaltungsskripte nach `/root`
  - DNS-Konfigurationsprüfung und -optimierung (erkennt u. a. Hetzner-DNS-Probleme mit DigitalOcean)
  - Schlanke Ausgabe: ohne `-v` erscheinen nur Status zu Serveroptimierungen, Warnungen und Fehler auf dem Schirm. Alles Übrige — jede INFO-Zeile und die gesamte Ausgabe der aufgerufenen Programme (apt, git, curl) — steht in `~/getscripts.log`; scheitert ein Befehl, kommt das Ende seiner Ausgabe zurück auf den Schirm. `ups -v` reicht das Flag durch

- **container2backup.py** (v4.15.x)
  - Automatisches Backup-System für Odoo-Datenbanken (SQL + Filestore + zusätzliche Pfade)
  - Konfiguration über YAML; Kompression 7z/zip/gzip/zstd; optional GPG-Verschlüsselung (`.7z.gpg`, Primär) mit Fallback auf 7z-internes AES (nur wenn `gnupg` fehlt); Streaming-Modus (`.tar.zst`) für sehr große Filestores
  - Automatische Bereinigung alter Backups; cron-sicher (bricht bei Pfadproblemen non-interaktiv sauber ab)
  - `--sql-only` sichert nur die Datenbanken, `--only-db NAME` (wiederholbar) nur die genannten — ohne Dienste, Off-Site-Sync und Bereinigung. Vor jedem Backup wird eine Platzreserve geprüft; ein zweiter gleichzeitiger Lauf wird per Sperrdatei abgewiesen. Standard-Cron: nachts voll, mittags nur SQL
  ```yaml
  # Beispiel container2backup.yaml
  defaults:
    retention_days: 14
    db_user: ownerp
    compression:
      format: "7z"  # 7z, zip, gzip, zstd
      level: 5      # Kompressionsgrad (0-9)
  ```
  → Ausführliche Doku: [scripts/README_BackUp.md](scripts/README_BackUp.md)

- **update_docker_odoo.py** (v5.31.x) — automatisierte Aktualisierung von Docker-Containern inkl. Neustart-Management; Option `db_password_via_env: true` pro Container in `docker2update.yaml` übergibt das DB-Passwort via `PGPASSWORD`-Umgebungsvariable statt als `--db_password=...` in argv (verhindert Sichtbarkeit in `ps aux`); Standard: `false` (Legacy-Modus für ältere Images). Ohne `-v` bleibt die Ausgabe knapp; Warnungen und Fehler des gesamten Laufs stehen gesammelt im Abschlussblock. Unabhängig davon schreibt jeder Lauf ein vollständiges Protokoll in den Build-Ordner der Instanz (`update_JJJJMMTT_HHMMSS.log`) — mit allen INFO-Zeilen, die die Konsole verschweigt; die Pfade werden zum Schluss genannt, auch nach Abbruch oder Fehler
  - Auswahl für einen einzelnen Lauf, ohne die YAML anzufassen: `-s` nimmt mehrere Namen (wiederholt oder kommagetrennt), `--type M|F|N` überschreibt den Modus dieses Laufs, `--comment "…"` hält fest, warum er stattfand. **`-s` sticht `active: false`** — ein ausdrücklich benannter Container läuft, auch wenn er in der Konfiguration geparkt ist; ein unbekannter Name bricht ab, statt stillschweigend nichts zu tun
  - Jeder Container-Lauf hinterlässt eine Zeile in `~/update-history.jsonl`: wann, welches System, welcher Modus, Ergebnis, Dauer, Protokollpfad und Kommentar. Geschrieben vom Skript selbst, also auch bei klassischen und Cron-Läufen. Aufbewahrung über `defaults.history_retention_days` (Standard 365 Tage, `0` = unbegrenzt)
  - Einzelne Module statt „alles aktualisieren“: `-s NAME --modules a,b` (Odoo `-u`) bzw. `--install x` (Odoo `-i`); vor dem Stopp prüft `doup` den Modulzustand in der Datenbank und bricht bei unpassenden Namen ab
  - Ein gescheiterter Build lässt die Instanz laufen: das Image entsteht als Kandidat und wird geprüft, bevor der alte Container stoppt. `--no-cache` baut ohne BuildKit-Cache
  - Wendet die Sizing-Werte aus `dosize` an (Worker, Speichergrenzen, PostgreSQL), aber nur für Instanzen mit `sizing:`-Block; ein Handwert gewinnt immer

- **ownerp_console.py** (v1.4.0) — die ownERP-Konsole, gestartet mit `konsole`: fünf Reiter (Übersicht, Instanzen, Backup, Wartung, System). Eine Zeile auswählen öffnet ein Aktionsmenü im ctop-Stil, `[e]` den ganzen Eintrag als **Formular** — alle Felder gleichzeitig, Booleans als Schalter, Hilfetext zum fokussierten Feld. **Besitzt keine eigenen Daten und keinen eigenen Schreibpfad**: Fakten aus `ownerp_state.py`, Konfigurationsänderungen über `ownerp_wizard.py`, Cron über `ownerp_cron.py`. **Startet nichts** — keine Updates, keine Backups, keine Container-Operationen; genau das erlaubt den Verzicht auf Prozessüberwachung und Log-Fenster. Fehlt Textual, nennt sie `dostat`, `wiz`, `docron` und `doval` als vollwertige Alternativen
- **ownerp_state.py** (v1.1.3) — der ganze Server auf einer Seite, gestartet mit `dostat`: Instanzen, Backup-Alter und -Größen, Wartungsjobs, Readiness-Prüfungen. Sind Backup- oder Build-Cache-Job per `docron` abgeschaltet, zeigt der Abschnitt „off“ statt eines Fehlers. Exitcode `0` sauber / `1` Aufmerksamkeit / `2` kaputt, dazu `--json` für Monitoring. **Schreibt nie.** Jede Quelle ist optional: Docker aus, PyYAML fehlt, YAML unlesbar — jedes kostet genau einen Abschnitt, der Rest der Seite steht weiter
- **docker_table.py** (v1.2.0) — `docker ps` und `docker images` als lesbare Tabelle, der Renderer hinter `dps`, `dpsall` und `dpi`. Ports werden gekürzt (`127.0.0.1:11600->8069/tcp` → `11600→8069`), **aber nie so, dass eine Erreichbarkeit von außen verschwindet**: jede Bindung außer Loopback behält eine sichtbare, farbige Markierung (`*:8080→80`). Ohne Terminal keine Farben, ohne UTF-8 ein ASCII-Rahmen, in einer Pipe keine Kürzung; Dockers eigene Fehlermeldung wird durchgereicht, nie ein Traceback
- **odoo_build_cache.py** (v1.8.x) — Host-Cache der Release-Archive unter `/opt/odoo-build-cache`, den sich alle Instanzen desselben Release teilen: ein Build lädt nur noch, was sich geändert hat. Blockiert nie einen Build — was der Cache nicht liefert, holt `build_odoo.py` wie zuvor selbst. Pflegt zusätzlich Dockerfile und `odoo.conf` des Build-Ordners, die sonst nichts aktualisiert: fehlende Image-Direktiven (`HEALTHCHECK`, `VOLUME`, `EXPOSE`) werden ergänzt, ein `ADD` an das `COPY` der Vorlage angeglichen, wo beides dasselbe tut, und ungesetzte verwaltete Konfigurationsschlüssel (`http_interface`) aus der Vorlage gefüllt — Passwörter bleiben unberührt, alles nur Abweichende wird gemeldet. `stats` zeigt die Belegung, `gc` räumt nach 30 Tagen auf (Wartungs-Cron)
- **ownerp_validate.py** (v1.4.0) — rein lesende Prüfung von `docker2update.yaml` und `container2backup.yaml` gegen ihr jeweiliges Schema, gestartet mit `doval`. Prüft Pflichtfelder, Typen, Portform (`11000`, `"11000"`, `"127.0.0.1:11000"`, `"[::1]:11000"`), doppelte Container-/Datenbanknamen und doppelte Host-Ports (**nur unter aktiven Einträgen**), ob konfigurierte Pfade existieren (Warnung), und unbekannte Schlüssel mit Vorschlag für den nächstliegenden bekannten Namen (ebenfalls Warnung). Ein Block mit `active: false` wird vollständig geprüft, seine Befunde werden aber zu Warnungen mit dem Präfix `(inactive)` herabgestuft — ein geparkter Block färbt den Exitcode nie rot. Schreibt nie, zeigt nie den Wert eines auf `password` endenden Schlüssels. **Exitcode**: `0` keine Fehler (Warnungen können vorhanden sein und wirken sich nie auf den Exitcode aus), `1` mindestens ein Fehler, `2` Datei fehlt/unlesbar/nicht parsebar oder PyYAML fehlt. `update_docker_odoo.py --validate` und `container2backup.py --validate` rufen es intern auf
- **ownerp_wizard.py** (v1.4.0) — geführtes Bearbeiten von `docker2update.yaml` (`wizup`) und `container2backup.yaml` (`wizbk`), gestartet mit `wiz`: einen Eintrag hinzufügen oder ein einzelnes Feld eines bestehenden Eintrags ändern. Liest die Konfiguration, bevor er etwas fragt, und schlägt aus ihr vor — den nächsten freien Host-Port (über **beide** Port-Felder **aller** Einträge, auch inaktiver), einen `db_user`/`db_host`, auf den sich alle Einträge einigen, das gemeinsame Muster des Build-Ordners mit eingesetztem neuem Namen, den gemeinsamen Präfix der Image-Namen. Der Vorschlag steht in Klammern und wird mit Enter übernommen; sind sich die Einträge uneinig, schlägt er nichts vor, statt zu raten. **Das einzige Werkzeug dieser Sammlung, das in eine Kundenkonfiguration schreibt** — deshalb ist der Schreibweg die Substanz: Sicherung nach `<Pfad>.bak-<JJJJmmtt_HHMMSS>` → Aufbau im Speicher → temporäre Datei **im selben Verzeichnis** → `ownerp_validate.py` prüft genau diese Datei → **Fehler: temporäre Datei *und* Sicherung werden entfernt, das Original bleibt Byte für Byte unverändert** → **sauber: `os.replace()`**, die Sicherung bleibt. Warnungen blockieren nie, denn ein noch nicht existierender Build-Ordner ist bei einer neuen Instanz der Normalfall. **Verweigert statt zu raten**: ohne Terminal (nennt `edup`), ohne `ownerp_validate.py` daneben (nennt `ups`), bei nicht parsebarer Konfiguration (verweist auf `doval`). Ein doppelter Container- oder Datenbankname wird schon am Prompt abgelehnt, nicht erst bei der Prüfung. Bearbeitet **nur Skalare** und zwei einzeilige Ausnahmen, den `sizing`-Block und die Liste `install_modules` (`pre_build_files` und `proxy` werden gezeigt, nie geändert) und **entfernt nie einen Eintrag**. `db_password` wird nie vorgeschlagen, nie angezeigt (`getpass`) und erscheint in jeder Zusammenfassung als `********`. Sein einziger Schreibzugriff außerhalb der YAML ist der leere Build-Ordner, den er anzulegen anbietet — hineinkopiert wird nichts, das Befüllen gehört zu `odoo_build_cache.py`
- **ownerp_cron.py** (v1.2.0) — Übersicht und geführte Bearbeitung von `/etc/cron.d/myodoo-maintenance`, gestartet mit `docron`: zeigt, wann die Wartungsjobs laufen und wann sie zuletzt gelaufen sind. Ohne Argumente im Terminal folgt ein Menü zum Ein- und Ausschalten; `docron --disable container2backup` schaltet beide Backup-Zeilen auf einmal ab. Sicherungen der Cron-Datei landen unter `/var/backups/myodoo-docker`. Schreibpfad wie `ownerp_wizard.py` (Sicherung → Aufbau im Speicher → temporäre Datei im selben Verzeichnis → erneutes Parsen/Validieren → `os.replace()`); nur die Zeile des benannten Jobs wird verändert, alle anderen bleiben Byte für Byte erhalten. Bearbeitung über `--set <job> --schedule '…'` sowie `--enable`/`--disable`; ein abgeschalteter Job bleibt als Zeile hinter `#OWNERP-DISABLED#` erhalten statt gelöscht zu werden, ein lokal geänderter Zeitplan wird markiert und von `server-readiness.py` als „lokal angepasst“ statt als Abweichung gemeldet
- **cleanup-weblogs.py** (v2.x) — DSGVO-konforme nginx-Log-Rotation: rotiert `/var/log/nginx/*.log` und löscht `.bak` älter als 7 Tage (Access-Logs enthalten personenbezogene IP-Adressen)
- **nightly-cleanup.sh** — speicherbasierter Container-Neustart bei Überschreiten einer Schwelle → [scripts/NIGHTLY_CLEANUP.md](scripts/NIGHTLY_CLEANUP.md)
- **setup-maintenance-cron.sh** — installiert die Wartungs-Cron-Jobs deklarativ als `/etc/cron.d/myodoo-maintenance` plus passende logrotate-Konfiguration (idempotent, `--remove` zum Entfernen)
- **server-readiness.py** (v1.19.0) — beantwortet „ist dieser Server auf Stand, und was fehlt noch?“ mit einer Ampel-Liste aus über 25 Prüfungen (Wartungs-Cron, logrotate, doppelte Cron-Einträge, Log-Größen, Backup-Alter/-Konfiguration/-Plattenplatz/-Wachstum, **Update-Konfiguration**, Docker-Storage-Driver, **Virenscanner-Ausnahme für `/var/lib/docker/`**, nginx-systemd-Drop-in, nginx-listen-Ziele, nginx-Paketquelle, certbot-Fenster, DNSSEC und DNS-Auflösung, Skript-Stände, Build-Cache, **CPU/RAM und Sizing der Odoo-Instanzen**, die Härtungsbereiche einzeln sowie gesperrter root-Login). Was auf einem Host bewusst nicht zutrifft, wird mit `ownerp_mute.py` stummgeschaltet. Fehlt `docker2update.yaml`, sagt der Bericht das seit v1.6.0 genauso deutlich wie beim Backup — vorher war der Verlust dieser Datei unsichtbar, und ein Server ohne sie kann kein `doup` fahren. Zu jedem Befund gehört genau ein kopierfertiger Fix-Befehl. **Rein lesend** — verändert nichts. Läuft automatisch am Ende jedes `ups`-Laufs (`--brief`), auf Zuruf per `chk`, und wöchentlich montags 06:00 per Cron (`--quiet`, meldet sich nur bei Abweichung)
- **nginx-cert-guard.py** — verhindert den nginx-Totalausfall, wenn eine Kunden-(Sub-)Domain nicht mehr auf den Server zeigt. `--reconcile` bringt nginx beim Renewal **immer** hoch und isoliert dabei nur die kaputte vhost (statt dass ein einzelnes fehlendes Zertifikat den ganzen Server lahmlegt); `--check` erkennt weg-zeigende Domains proaktiv per DNS und deaktiviert sie nach mehreren bestätigten Fehlläufen + Alarm-Mail. Mit Massenfehler-Schutz (kein Blind-Abschalten). Reaktivierung via `--restore <domain>`
- **deploy-nginx-base.sh** — rollt die von jeder vhost benötigten nginx-Basisdateien aus (`nginxconfig.io/security.conf`, `general.conf`, `html/custom_50x.html`) nach `/etc/nginx` und tauscht die `nginx.conf` abgesichert aus (Backup + `nginx -t` + automatischer Rollback bei Fehler). **Vor** dem Erstellen von vhosts ausführen, damit `include nginxconfig.io/...` nie fehlschlägt. Idempotent; `--no-main-conf`, `--dry-run`
- **ownerp_sizing.py** (v1.0.0) — Sizing-Bericht, gestartet mit `dosize`: Worker, Cron-Threads, Speichergrenzen, `db_maxconn` und PostgreSQL-Speicher je Instanz, berechnet für den ganzen Host aus einem Budget, mit Begründung für jeden Wert. Rein lesend; `--review NAME` fragt je Wert nach, `--cpus`/`--ram-mib` rechnet andere Hardware durch, `--json` für Maschinen. Angewendet wird von `doup`, nur für Instanzen mit `sizing:`-Block. Exitcode `0` passt / `1` über Budget oder Warnungen / `2` Konfiguration unlesbar
- **ownerp_pg_update.py** (v1.0.0) — PostgreSQL-Patch-Update, gestartet mit `pgup`: hebt Datenbank-Container auf das neueste Patch-Release ihrer Hauptversion, auf derselben Debian-Basis (sonst ändert sich die Text-Sortierung). Erst Backup, dann Umstieg, Prüfung und bei Fehler Rückbau; der alte Container bleibt als `<name>-pre-<version>` geparkt und wird vom Werkzeug nie entfernt. `pgup --json` und `--dry-run` ändern nichts, `--rollback NAME` geht zurück; ohne Terminal nur mit `--container NAME --no-input`
- **ownerp_pull_update.py** (v1.0.0) — Pull-Update: fragt alle 5 Minuten per Cron beim Release-Manager nach, ob für eine Instanz dieses Servers ein Update fällig ist, prüft den Auftrag gegen den Server und startet `doup` mit genau diesem Release. Keine eingehende Verbindung nötig; ohne `RM_PULL_URL` und Token in der `.env` tut es nichts. `--check` listet die eingerichteten Instanzen
- **ownerp_mute.py** (v1.0.0) — schaltet einen Befund von `chk` auf einem Host stumm, der dort bewusst nicht zutrifft (`--reason` ist Pflicht). Die Prüfung läuft weiter und erscheint im vollen Bericht, zählt aber nicht mehr; `--list`, `--unmute ID`
- **ownerp_migrate.py** (v1.6.1) — überführt die alten CSV-Konfigurationen nach YAML (läuft bei jedem `ups` still mit); überschreibt nie eine bestehende YAML und löscht nie eine CSV. `--from-docker` baut beide Konfigurationen aus den laufenden Containern neu auf, wenn sie verloren sind — nur auf ausdrücklichen Aufruf
- **Test-Restore-Playbooks** (`Dockerfiles/playbooks/generate.py` v1.8.0) — erzeugen odoodev-Playbooks, die die Testinstanz aus dem neuesten Live-Backup neu aufbauen, in einem wählbaren Datenzustand (neutral, anonymisiert, leer, Stammdaten, Vorlage, gemeinsames Testpasswort); Werte kommen aus beiden YAML-Konfigurationen → [Dockerfiles/playbooks/ANLEITUNG.md](Dockerfiles/playbooks/ANLEITUNG.md)

#### 3. Shell-Konfiguration (ab Version 7.0)

**Fish Shell** ist die primäre Shell mit Starship Prompt.

```
fish/
├── config.fish              # Einstiegspunkt
├── conf.d/
│   ├── 00-env.fish         # Umgebungsvariablen
│   ├── 10-path.fish        # PATH-Konfiguration
│   ├── 20-tools.fish       # Zoxide, Starship Init
│   ├── 30-aliases-*.fish   # Domain-spezifische Aliase
│   └── 50-prompt.fish      # Startup-Verhalten
└── functions/linux/        # Linux-spezifische Funktionen
```

**Starship Prompt** zeigt: Benutzer/Hostname, Git-Branch und -Status, Docker-Kontext, Python/Node.js/Rust-Versionen, Befehlsdauer (>2s).

#### 4. Systemkonfigurationen

- Nginx-Konfigurationen für Reverse Proxy
- Let's Encrypt SSL-Integration via certbot (Erneuerung standalone über `ssl-renew.sh`)
- Docker-Build-Konfigurationen

#### 5. Sicherheitsfeatures

- Mehrschichtige Serverhärtung über `server_hardening.py`: UFW-Firewall, fail2ban, SSH-Härtung (`sshd_config`), Kernel-Parameter (`sysctl`), Kernel-Modul-Blacklist, Docker-daemon-Härtung, auditd und AIDE (File-Integrity)
- Automatische Sicherheitsupdates (unattended-upgrades)
- Verschlüsselte Backups (GPG, Fallback 7z-AES-256)
- Automatische SSL-Zertifikatserneuerung (mit nginx-Ausfallschutz via `nginx-cert-guard.py`)
- DSGVO-konforme Weblog-Bereinigung (7 Tage Aufbewahrung)
- DNS-Optimierung für bessere Performance

#### 6. Shell-Aliase & Funktionen

Die Fish-Konfiguration enthält ~80 Aliase und Funktionen. Unten die wichtigsten — die **vollständige Referenz** steht in [docs/usage/09-reference.md](docs/usage/09-reference.md); [fish/README.md](fish/README.md) beschreibt den Aufbau der Fish-Konfiguration.

> **Hinweis:** `syspatch`, `ups`, `chk`, `dkrm`, `dkrmi`, `dkrmv` sind **Funktionen** (mit Logik/Bestätigung), keine einfachen Aliase.

##### System (Funktionen & Aliase)
- `syspatch` *(Funktion)* — umfassende Systemaktualisierung + Bereinigung (inkl. AIDE-Baseline)
- `ups` *(Funktion)* — ownERP-Skripte aus dem Repository aktualisieren
- `chk` *(Funktion)* — Readiness-Report: ist der Server auf Stand, was fehlt noch? (rein lesend)
- `prepatch` — Systemupdate in einer Screen-Session vorbereiten
- `cleandlog` *(Funktion)* — Container-Logs leeren: liest das Data-Root aus `docker info`, findet json-file- **und** local-Treiber, `--dry-run` meldet nur. Leert, löscht nie
- `dusort` — Verzeichnisgrößen sortiert anzeigen
- `f2b` — `fail2ban-client status`
- `fishcfg` — Fish-Konfiguration bearbeiten

##### ownERP / Backup
- `dobk` — Backup-Skript ausführen (`container2backup.py`)
- `edbk` — Backup-Konfiguration bearbeiten (`container2backup.yaml`)
- `konsole` — die Konsole (`ownerp_console.py`): Serverzustand **und** Konfiguration bearbeiten, im Vollbild. Zeile wählen → Aktionsmenü → `[e]` öffnet den Eintrag als Formular. Startet selbst nichts
- `dostat` — dieselben Fakten als Text (`ownerp_state.py`), pipe- und cron-tauglich, `--json` für Monitoring
- `doup` *(Funktion)* — Docker-Container aktualisieren (`update_docker_odoo.py`)
- `docron` — Wartungs-Cron: was läuft wann, und wann lief es zuletzt (`ownerp_cron.py`)
- `edup` — Update-Konfiguration bearbeiten (`docker2update.yaml`)
- `doval` — beide YAML-Konfigurationen prüfen (`ownerp_validate.py`): rein lesend, Exitcode `0`/`1`/`2`, Warnungen zählen nicht
- `dosize` — Sizing-Bericht (`ownerp_sizing.py`): Worker, Speicher und PostgreSQL je Instanz, rein lesend
- `pgup` — PostgreSQL-Container auf das neueste Patch-Release heben (`ownerp_pg_update.py`), mit Backup und Rückbau
- `wiz` / `wizup` / `wizbk` — Eintrag hinzufügen oder ein Feld ändern (`ownerp_wizard.py`): geführt, mit Vorschlägen aus der bestehenden Konfiguration. Prüft, bevor er ersetzt; verweigert ohne Terminal; entfernt nie einen Eintrag. **Der Fallback für Terminals ohne Textual** — `konsole` bearbeitet dieselben Dateien als Formular
- `llbk` / `cdbk` / `cpbk` — Backup-Verzeichnis `/opt/backups/docker` auflisten / hineinwechseln / kopieren

##### Nginx
- `cdngx` — ins Konfigurationsverzeichnis wechseln
- `ngx+` / `ngx-` / `ngx#` / `ngxr` / `ngxs` — Nginx start / stop / restart / reload / status
- `ngx!` / `ngxl` — Konfigurationstest
- `ngxset` — Konfiguration mit `nginx-set-conf` setzen
- `showcerts` — `certbot certificates`

##### Docker
- `dk` — Shortcut für `docker`
- `dps` / `dpsall` *(Funktionen)* — Container als Tabelle: Name, Image, Status, Ports (plus ID, Kommando und Erstellzeit bei `dpsall`). Sortiert, Überschrift oben, Ports gekürzt — eine Bindung außerhalb von Loopback bleibt farbig markiert
- `dpi` *(Funktion)* — Images als Tabelle: Repository:Tag, ID, Größe und **Alter**. Gekürzt (`4mo`), ab 90 Tagen markiert, verwaiste Images grau und gezählt
- `dkvol` — Docker-Volumes prüfen (`check_docker_volumes.sh`)
- `dkstop` — alle Container stoppen
- `dkrm` / `dkrmi` / `dkrmv` *(Funktionen)* — alle Container / Images / Volumes entfernen (mit Bestätigung)
- `dkprs` / `dkprv` / `dkprf` / `dkprfa` — Docker-System/-Volumes bereinigen
- `dco` / `dcup` / `dcdown` / `dclogs` / `dcps` — `docker compose`-Kürzel
- `ct` — Shortcut für `ctop`

##### Weitere Kategorien
- **Git** (`g`, `gst`, `gco`, `gcm`, `gp`, `gl`, `glog` …) — siehe [09-reference.md](docs/usage/09-reference.md)
- **Odoo** (`exec-live`, `exec-test`, `odoo-shell`, `odoo-logs`, `odoo-restart`, `pg-shell`) — siehe [09-reference.md](docs/usage/09-reference.md)

#### 7. DNS-Optimierung

```bash
./getScripts.py            # DNS-Optimierung als Teil der Installation
./getScripts.py --dns-check # Nur DNS-Prüfung
```

**Erkannte Probleme:** Hetzner-DNS-Server können Probleme mit DigitalOcean-Servern verursachen; langsame Auflösung (>50ms); suboptimale Konfiguration.

**Empfohlene DNS-Server:** 1.1.1.1 (Cloudflare), 8.8.8.8 (Google), 9.9.9.9 (Quad9).

### Branch-Verwaltung

```bash
# Wechsel zu einer spezifischen Version (z.B. 2026)
cd $HOME && rm -rf myodoo-docker && rm -rf nginx-conf && \
  git clone -b 2026 https://github.com/equitania/myodoo-docker.git && \
  cp myodoo-docker/getScripts.py $HOME && \
  $HOME/getScripts.py && exec fish
```

### Weiterführende Dokumentation

- **[docs/INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md) — der rote Faden: frischer Server → Odoo live/test in zehn Schritten (DE/EN), jeder Schritt mit Link in die zuständige Anleitung**

Die Anleitungen selbst liegen je Aufgabe in [docs/usage/](docs/usage/) — jede
zweisprachig, jede für sich lesbar:

| Anleitung | Worum es geht |
|---|---|
| [01 Provisionierung und Härtung](docs/usage/01-provisioning.md) | Überblick, Voraussetzungen, `bootstrap.sh`, `getScripts.py`, `server_hardening.py` |
| [02 nginx und Zertifikate](docs/usage/02-nginx-certs.md) | Basisdateien, Vhosts per Wizard, Let's Encrypt, Erreichbarkeit |
| [03 PostgreSQL und Odoo-Container](docs/usage/03-postgres-odoo.md) | `pg-local-deploy.sh`, Build-Ordner, Erststart von live und test |
| [04 Updates einrichten und fahren](docs/usage/04-updates.md) | `edup`, `doup`, Konsole `konsole`, Assistent `wiz`, Laufhistorie |
| [05 Backup und Restore](docs/usage/05-backup-restore.md) | `edbk`, `dobk`, Aufbewahrung, Verschlüsselung, Wiederherstellung, Notfall |
| [06 Wartung und optionale Komponenten](docs/usage/06-maintenance.md) | Wartungs-Cron, Bereitschaftsprüfung, FastReport, Debian-Major-Upgrade |
| [07 Betrieb hinter HTTP-Proxy](docs/usage/07-proxy.md) | Server, die nur über einen Firmen-Proxy ins Internet dürfen |
| [08 Troubleshooting](docs/usage/08-troubleshooting.md) | Symptom → Ursache → Lösung, inklusive hohler Images durch Virenscanner |
| [09 Skript- und Shell-Referenz](docs/usage/09-reference.md) | Alle Skripte mit Aufruf, alle fish-Aliase nach Kategorie |

- [scripts/README_BackUp.md](scripts/README_BackUp.md) — Backup-System (Konfiguration, Kompression, Automatisierung)
- [scripts/README_pg-local-deploy.md](scripts/README_pg-local-deploy.md) — PostgreSQL-Container-Deployment (Profile, Self-Signed-SSL)
- [scripts/NIGHTLY_CLEANUP.md](scripts/NIGHTLY_CLEANUP.md) — speicherbasierter Container-Neustart
- [fish/README.md](fish/README.md) — Aufbau der Fish-Konfiguration und die wichtigsten Aliase
- [Dockerfiles/playbooks/ANLEITUNG.md](Dockerfiles/playbooks/ANLEITUNG.md) — Test-Restore aus dem Live-Backup mit odoodev-Playbooks
- [docs/COMPONENTS.md](docs/COMPONENTS.md) — jedes Skript mit Version und Funktionsumfang
- [docs/MANUAL_DOCKER_UPDATE_GUIDE.md](docs/MANUAL_DOCKER_UPDATE_GUIDE.md) — manuelles Container-Update (veraltet, nur historisch)

#### Skripte auf einen Blick

| Aufgabe | Befehl / Skript | Details |
|---|---|---|
| Server initialisieren | `bootstrap.sh` (One-Liner) | [Provisionierung](docs/usage/01-provisioning.md#de-3-schritt-1-bootstrap) |
| Shell & Skripte installieren | `./getScripts.py` | [Provisionierung](docs/usage/01-provisioning.md#de-4-schritt-2-getscriptspy) |
| Server härten | `sudo python3 server_hardening.py --apply` | [Provisionierung](docs/usage/01-provisioning.md#de-5-schritt-3-server-härtung) |
| nginx-Basis + Vhosts | `deploy-nginx-base.sh`, `ngx-conf-wizard.sh`, `ngxset` | [nginx & Zertifikate](docs/usage/02-nginx-certs.md#de-6-schritt-4-nginx-basis--vhosts) |
| PostgreSQL deployen | `pg-local-deploy.sh` | [PostgreSQL & Odoo](docs/usage/03-postgres-odoo.md#de-7-schritt-5-postgresql-live-dbtest-db) |
| Odoo-Container starten | `docker run … start` | [PostgreSQL & Odoo](docs/usage/03-postgres-odoo.md#de-8-schritt-6-odoo-container-erststarten) |
| Updates | `edup` (Config) / `doup` (Lauf) / `konsole` (Konsole) | [Updates](docs/usage/04-updates.md#de-10-schritt-8-updates-einrichten-edupdoup) |
| Instanz hinzufügen | `wiz` (geführt, prüft vor dem Schreiben) | [Updates](docs/usage/04-updates.md#de-10-schritt-8-updates-einrichten-edupdoup) |
| Backups | `edbk` (Config) / `dobk` (Lauf) / `llbk` | [Backup & Restore](docs/usage/05-backup-restore.md#de-11-schritt-9-backups-einrichten-edbkdobk) |
| Konfiguration prüfen | `doval` (beide YAMLs, rein lesend) | [Backup & Restore](docs/usage/05-backup-restore.md#de-11-schritt-9-backups-einrichten-edbkdobk) |
| Wartungs-Cron | `setup-maintenance-cron.sh` / `docron` | [Wartung](docs/usage/06-maintenance.md#de-12-schritt-10-wartung-automatisieren) |
| Serverzustand | `dostat` (Text) / `konsole` (Vollbild) / `chk` (Abweichungen) | [Referenz](docs/usage/09-reference.md#de-14-skript-referenz) |
| Sizing | `dosize` (Bericht) / `doup` (anwenden) | [Referenz](docs/usage/09-reference.md#de-14-skript-referenz) |
| PostgreSQL-Patch-Update | `pgup` | [Referenz](docs/usage/09-reference.md#de-14-skript-referenz) |
| Test aus Live-Backup | `generate.py` + `odoodev run` | [Playbooks](Dockerfiles/playbooks/ANLEITUNG.md) |
| Restore | je Format von Hand, siehe [README_BackUp.md](scripts/README_BackUp.md) | [Backup & Restore](docs/usage/05-backup-restore.md#de-13-restore--notfall) |
| Proxy-Umgebung einrichten | `./getScripts.py --proxy-check` | [Proxy](docs/usage/07-proxy.md#de-18-betrieb-hinter-http-proxy) |
| Alle Skripte + Usages | — | [Referenz](docs/usage/09-reference.md#de-14-skript-referenz) |

---

<a name="english"></a>
## English

### About this Repository

This repository contains a collection of Docker configurations and management scripts for Odoo installations. It is used daily in professional customer system administration — from provisioning a fresh server through hardening to backup, SSL, and maintenance.

### Quick Start

➡️ **Complete guide from a fresh server to a running Odoo live/test system:** [docs/INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md)

For a **freshly installed Debian/Ubuntu server**, `bootstrap.sh` is the entry point. It sets up the baseline (Docker, nginx, certbot, UFW, fail2ban, automatic security updates) and then runs `getScripts.py`.

```bash
# Out-of-the-box initialization (as root):
curl -fsSL https://raw.githubusercontent.com/equitania/myodoo-docker/2026/scripts/bootstrap.sh \
  -o /opt/myodoo-bootstrap.sh && chmod +x /opt/myodoo-bootstrap.sh && /opt/myodoo-bootstrap.sh

# Classic script installation (if bootstrap is not used).
# Without Docker, getScripts.py offers bootstrap.sh itself and runs it on request.
apt install git python3-requests
git clone -b 2026 https://github.com/equitania/myodoo-docker.git
cp myodoo-docker/getScripts.py /root/
./getScripts.py && exec fish

# DNS optimization (standalone)
./getScripts.py --dns-check
```

### Server Lifecycle / Provisioning Workflow

The tools follow a clear sequence:

1. **`bootstrap.sh`** — baseline on a fresh server (idempotent, toggleable).
2. **`getScripts.py`** — Fish shell, aliases/functions, and all management scripts into `/root`.
3. **Fill `.env`** — `/root/.config/myodoo-docker/.env` (SSH port, allowed IPs) for hardening.
4. **`server_hardening.py`** — audit first (no `--apply`), then `--apply` (UFW, fail2ban, SSH, sysctl, auditd, AIDE …).
5. **`setup-maintenance-cron.sh`** — maintenance cron (backup, cert renewal, DSGVO weblog purge); since getScripts 9.35.0 `ups` installs it itself once Docker is present — the script remains for `--remove`.

### Main Components

#### 1. Provisioning & Hardening

- **bootstrap.sh** (v1.16.x)
  - Out-of-the-box initializer for fresh **Debian 12/13** and **Ubuntu 20.04/22.04/24.04/26.04**
  - Installs Docker CE (official repo), nginx (nginx.org), certbot, UFW (installed but deliberately DISABLED), fail2ban baseline, unattended-upgrades
  - Generates the `en_US.UTF-8` locale on minimal cloud images (e.g. IONOS) where SSH connects with `LANG=en_US.UTF-8` but the locale is not installed (eliminates perl/apt warnings)
  - Self-installs to `/opt`, idempotent, every stage toggleable via env var (`INSTALL_DOCKER`, `INSTALL_NGINX`, `INSTALL_CERTBOT`, `INSTALL_UFW`, `INSTALL_FAIL2BAN`, `INSTALL_UNATTENDED`)
  - Pins the `overlay2` storage driver — **for speed**, measured on 15.08.2026 against a real Odoo build: 14 s vs 37 s cold, 0–1 s vs 35–36 s warm, because the containerd store loses its build cache to the prune `doup` runs after every update (a `docker system prune -f` up to `update_docker_odoo.py` v5.14.x, `docker image prune -f` + `docker builder prune -f` since v5.15.0 — the build cache goes either way). `DOCKER_STORAGE_DRIVER=""` opts out
  - Builds and runs a two-line image after the install: a daemon that exports images with no filesystem passes every other check. `DOCKER_SMOKE_TEST=0` disables it

- **server_hardening.py** (v1.13.x)
  - Config-driven audit/apply tool (`hardening_config.yaml`); `--json` returns the audit as one JSON document (used by `chk` and `ups`)
  - Modules: `ufw`, `fail2ban`, `ssh`, `sysctl`, `sysctl_persist`, `kernel_modules`, `docker`, `auto_updates`, `auditd`, `aide`, `nginx`, `ports`
  - Without `--apply` it is a pure dry-run; with `--apply` files are changed (each with a timestamped backup)
  - Lockout-safe: the SSH config is swapped atomically only after `sshd -t`; Docker is never restarted automatically
  - `.env` fills the placeholders (SSH port, allowed source IPs); `--help` documents each module in detail
  - SSH port change as a transition (`--ssh-transition begin|finish|status`): old and new port stay open until a login over the new port from an admin IP exists; `ups` then closes the old port by itself

- **dist-upgrade-debian.sh** (v1.0.x)
  - Guided Debian major upgrade (e.g. bookworm → trixie), phased per the release notes
  - Backs up all apt sources before rewriting; prompts before reboot; refuses to run on Ubuntu

#### 2. Management Scripts

- **getScripts.py** (Version 9.x)
  - Main installation script: Fish shell with Starship prompt, all tools/dependencies
  - Updates existing installations, deploys the management scripts to `/root`
  - DNS configuration check and optimization (detects e.g. Hetzner DNS issues with DigitalOcean)
  - Lean output: without `-v` only server-optimization status, warnings and errors reach the screen. Everything else — every INFO line and all output of the programs it calls (apt, git, curl) — goes to `~/getscripts.log`; when a command fails, the tail of its output comes back on screen. `ups -v` forwards the flag

- **container2backup.py** (v4.15.x)
  - Automatic backup system for Odoo databases (SQL + filestore + additional paths)
  - YAML configuration; 7z/zip/gzip/zstd compression; optional GPG encryption (`.7z.gpg`, primary) with fallback to 7z-internal AES (only if `gnupg` is absent); streaming mode (`.tar.zst`) for very large filestores
  - Automatic cleanup of old backups; cron-safe (aborts cleanly and non-interactively on path issues)
  - `--sql-only` backs up the databases only, `--only-db NAME` (repeatable) just the named ones — without services, off-site sync and cleanup. A free-space reserve is checked before every backup; a second concurrent run is refused through a lock file. Default cron: full at night, SQL only at noon
  ```yaml
  # Example container2backup.yaml
  defaults:
    retention_days: 14
    db_user: ownerp
    compression:
      format: "7z"  # 7z, zip, gzip, zstd
      level: 5      # Compression level (0-9)
  ```
  → Detailed docs: [scripts/README_BackUp.md](scripts/README_BackUp.md)

- **update_docker_odoo.py** (v5.31.x) — automated Docker container updates incl. restart management; per-container option `db_password_via_env: true` in `docker2update.yaml` passes the DB password via `PGPASSWORD` environment variable instead of `--db_password=...` in argv (prevents exposure in `ps aux`); default: `false` (legacy mode for older images). Without `-v` the output stays terse; every warning and error of the whole run is collected in a closing block. Independently of that, every run writes a full log into the instance's build folder (`update_YYYYMMDD_HHMMSS.log`) — including the INFO lines the console withholds; the paths are named at the end, after an abort or a failure too
  - Picking systems for a single run without touching the YAML: `-s` takes several names (repeated or comma-separated), `--type M|F|N` overrides the mode for that run, `--comment "…"` records why it happened. **`-s` overrides `active: false`** — a container named explicitly runs even when the configuration has it parked; an unknown name aborts instead of silently doing nothing
  - Every container run appends a line to `~/update-history.jsonl`: when, which system, which mode, result, duration, log path and comment. Written by the script itself, so classic and cron runs are recorded too. Retention via `defaults.history_retention_days` (365 days by default, `0` = keep forever)
  - Single modules instead of "update everything": `-s NAME --modules a,b` (Odoo `-u`) or `--install x` (Odoo `-i`); before anything stops, `doup` checks the module states in the database and aborts on names that do not fit
  - A failed build keeps the instance up: the image is built as a candidate and verified before the old container stops. `--no-cache` builds without the BuildKit cache
  - Applies the sizing values from `dosize` (workers, memory limits, PostgreSQL), only for instances with a `sizing:` block; a hand edit always wins

- **ownerp_console.py** (v1.4.0) — the ownERP console, started with `konsole`: five tabs (overview, instances, backup, maintenance, system). Selecting a row opens a ctop-style action menu; `[e]` opens the whole entry as a **form** — every field at once, booleans as switches, the focused field's help at the bottom. **It owns no data and no write path**: facts from `ownerp_state.py`, configuration changes through `ownerp_wizard.py`, cron through `ownerp_cron.py`. **It starts nothing** — no updates, no backups, no container operations; that is exactly what lets it do without process supervision and a log pane. When Textual is missing it names `dostat`, `wiz`, `docron` and `doval` as full alternatives
- **ownerp_state.py** (v1.1.3) — the whole server on one page, started with `dostat`: instances, backup ages and sizes, maintenance jobs, readiness checks. When the backup or build-cache job is switched off via `docron`, the section shows "off" instead of an error. Exit code `0` clean / `1` needs attention / `2` broken, plus `--json` for monitoring. **It never writes.** Every source is optional: Docker down, PyYAML missing, unparseable YAML — each costs exactly one section and the rest of the page still stands
- **docker_table.py** (v1.2.0) — `docker ps` and `docker images` as a readable table, the renderer behind `dps`, `dpsall` and `dpi`. Ports are shortened (`127.0.0.1:11600->8069/tcp` → `11600→8069`) **but never in a way that hides reachability from outside**: every bind except loopback keeps a visible, coloured marker (`*:8080→80`). No colour off a terminal, an ASCII frame without UTF-8, no truncation in a pipe; Docker's own error text is passed through, never a traceback
- **odoo_build_cache.py** (v1.8.x) — host-side cache of the release archives under `/opt/odoo-build-cache`, shared by every instance on the same release: a build downloads only what actually changed. Never blocks a build — whatever the cache does not supply, `build_odoo.py` fetches itself as before. Also maintains the build folder's Dockerfile and `odoo.conf`, which nothing else updates: absent image directives (`HEALTHCHECK`, `VOLUME`, `EXPOSE`) are filled in, an `ADD` is aligned with the reference's `COPY` where the two do the same thing, and unset managed config keys (`http_interface`) are taken from the template — passwords are never touched, anything that merely differs is reported. `stats` shows the size, `gc` cleans up after 30 days (maintenance cron)
- **ownerp_validate.py** (v1.4.0) — read-only validation of `docker2update.yaml` and `container2backup.yaml` against their declared schema, started with `doval`. Checks required fields, types, port form (`11000`, `"11000"`, `"127.0.0.1:11000"`, `"[::1]:11000"`), duplicate container/database names and duplicate host ports (**among active entries only**), whether configured paths exist (warning), and unknown keys with a suggestion for the closest known name (also a warning). A block with `active: false` is checked in full, but its findings are downgraded to warnings prefixed `(inactive)` — a parked block never turns the exit code red. Never writes, never prints the value of a key whose name ends in `password`. **Exit code**: `0` no errors (warnings may be present and never affect the exit code), `1` at least one error, `2` a file is missing, unreadable, unparseable, or PyYAML is absent. `update_docker_odoo.py --validate` and `container2backup.py --validate` both call it internally
- **ownerp_wizard.py** (v1.4.0) — guided editing of `docker2update.yaml` (`wizup`) and `container2backup.yaml` (`wizbk`), started with `wiz`: add an entry, or change a single field of an existing entry. It reads the configuration before it asks anything and proposes values from it — the next free host port (across **both** port fields of **every** entry, active or not), a `db_user`/`db_host` the existing entries agree on, the shared build-folder pattern with the new name substituted, the shared image-name prefix. A suggestion sits in brackets and is taken with Enter; where the entries disagree it suggests nothing rather than guessing. **The only tool in this set that writes to a customer configuration** — which is why the write path is the substance: a backup to `<path>.bak-<YYYYmmdd_HHMMSS>` → the new text built in memory → a temporary file **in the same directory** → `ownerp_validate.py` run against that file → **any error: the temporary file *and* the backup are removed and the original is left byte-identical** → **clean: `os.replace()`**, and the backup stays. Warnings never block, because a build folder that does not exist yet is the normal state for a new instance. It **refuses rather than guesses**: without a terminal (naming `edup`), without `ownerp_validate.py` beside it (naming `ups`), on a configuration that does not parse (pointing at `doval`). A duplicate container or database name is rejected at the prompt, not at validation. It edits **scalars only**, plus two single-line exceptions, the `sizing` block and the `install_modules` list (`pre_build_files` and `proxy` are shown, never changed) and **never removes an entry**. `db_password` is never suggested, never echoed (`getpass`), and appears as `********` in every summary. Its one write outside the YAML is the empty build folder it offers to create — nothing is copied into it; populating a build folder belongs to `odoo_build_cache.py`
- **ownerp_cron.py** (v1.2.0) — overview and guided editing of `/etc/cron.d/myodoo-maintenance`, started with `docron`: shows when the maintenance jobs run and when they last ran. Run bare on a terminal, a menu to switch jobs on and off follows; `docron --disable container2backup` switches both backup lines off at once. Backups of the cron file go to `/var/backups/myodoo-docker`. Write path mirrors `ownerp_wizard.py` (timestamped backup → build in memory → temp file in the same directory → re-parse and validate → `os.replace()`); only the named job's line is rewritten, every other line stays byte-identical. Editing via `--set <job> --schedule '…'` plus `--enable`/`--disable`; a disabled job keeps its line behind `#OWNERP-DISABLED#` instead of being deleted, and a locally changed schedule is marked and reported by `server-readiness.py` as "customised locally" instead of drift
- **cleanup-weblogs.py** (v2.x) — DSGVO-compliant nginx log rotation: rotates `/var/log/nginx/*.log` and deletes `.bak` older than 7 days (access logs contain personal IP data)
- **nightly-cleanup.sh** — memory-based container restart above a threshold → [scripts/NIGHTLY_CLEANUP.md](scripts/NIGHTLY_CLEANUP.md)
- **setup-maintenance-cron.sh** — installs the maintenance cron jobs declaratively as `/etc/cron.d/myodoo-maintenance` plus a matching logrotate config (idempotent, `--remove` to uninstall)
- **server-readiness.py** (v1.19.0) — answers "is this server up to date, and what is still missing?" with a traffic-light list of more than 25 checks (maintenance cron, logrotate, duplicate cron entries, log sizes, backup age/config/disk space/growth, **update config**, Docker storage driver, **virus-scanner exclusion for `/var/lib/docker/`**, nginx systemd drop-in, nginx listen targets, nginx package source, certbot window, DNSSEC and DNS resolution, script staleness, build cache, **CPU/RAM and sizing of the Odoo instances**, each hardening area on its own, and a locked root login). Findings that deliberately do not apply on a host are muted with `ownerp_mute.py`. A missing `docker2update.yaml` is reported as plainly as a missing backup config since v1.6.0 — before that the loss of this file was invisible, and a server without it cannot run `doup` at all. Every finding carries exactly one copy-paste fix command. **Read-only** — changes nothing. Runs automatically at the end of every `ups` run (`--brief`), on demand via `chk`, and weekly on Mondays at 06:00 via cron (`--quiet`, speaks up only on drift)
- **nginx-cert-guard.py** — prevents a full nginx outage when a customer's (sub)domain stops pointing at the server. `--reconcile` always brings nginx up at renewal, isolating only the broken vhost (instead of one missing certificate taking the whole server down); `--check` proactively detects drifted domains via DNS and disables them after several confirmed failing runs plus an alert email. Includes a mass-failure guard (no blind shutdown). Re-enable with `--restore <domain>`
- **deploy-nginx-base.sh** — rolls out the base nginx files every vhost needs (`nginxconfig.io/security.conf`, `general.conf`, `html/custom_50x.html`) to `/etc/nginx`, and replaces `nginx.conf` safely (backup + `nginx -t` + automatic rollback on failure). Run it **before** creating vhosts so `include nginxconfig.io/...` never fails. Idempotent; `--no-main-conf`, `--dry-run`
- **ownerp_sizing.py** (v1.0.0) — sizing report, started with `dosize`: workers, cron threads, memory limits, `db_maxconn` and PostgreSQL memory per instance, computed for the whole host from one budget, with a reason for every value. Read-only; `--review NAME` asks per value, `--cpus`/`--ram-mib` computes other hardware, `--json` for machines. Applied by `doup`, only for instances with a `sizing:` block. Exit code `0` fits / `1` over budget or warnings / `2` config unreadable
- **ownerp_pg_update.py** (v1.0.0) — PostgreSQL patch update, started with `pgup`: moves database containers to the newest patch release of their major version, on the same Debian base (otherwise text collation changes). Backup first, then switch, verify and roll back on failure; the old container stays parked as `<name>-pre-<version>` and is never removed by the tool. `pgup --json` and `--dry-run` change nothing, `--rollback NAME` goes back; without a terminal only with `--container NAME --no-input`
- **ownerp_pull_update.py** (v1.0.0) — pull update: asks the release manager every 5 minutes via cron whether an update is due for an instance on this server, checks the job against the server and runs `doup` with exactly that release. No inbound connection needed; without `RM_PULL_URL` and a token in the `.env` it does nothing. `--check` lists the configured instances
- **ownerp_mute.py** (v1.0.0) — mutes a `chk` finding that deliberately does not apply on a host (`--reason` is required). The check keeps running and shows in the full report, but no longer counts; `--list`, `--unmute ID`
- **ownerp_migrate.py** (v1.6.1) — converts the legacy CSV configurations to YAML (runs silently on every `ups`); never overwrites an existing YAML and never deletes a CSV. `--from-docker` rebuilds both configurations from the running containers when they are lost — only when called explicitly
- **Test-restore playbooks** (`Dockerfiles/playbooks/generate.py` v1.8.0) — generate odoodev playbooks that rebuild the test instance from the newest live backup in a chosen data state (neutral, anonymized, empty, master data, template, common test password); values come from both YAML configurations → [Dockerfiles/playbooks/ANLEITUNG.md](Dockerfiles/playbooks/ANLEITUNG.md) (German)

#### 3. Shell Configuration (since Version 7.0)

**Fish Shell** is the primary shell with Starship Prompt.

```
fish/
├── config.fish              # Entry point
├── conf.d/
│   ├── 00-env.fish         # Environment variables
│   ├── 10-path.fish        # PATH configuration
│   ├── 20-tools.fish       # Zoxide, Starship init
│   ├── 30-aliases-*.fish   # Domain-specific aliases
│   └── 50-prompt.fish      # Startup behavior
└── functions/linux/        # Linux-specific functions
```

**Starship Prompt** shows: username/hostname, Git branch and status, Docker context, Python/Node.js/Rust versions, command duration (>2s).

#### 4. System Configurations

- Nginx configurations for reverse proxy
- Let's Encrypt SSL integration via certbot (renewal standalone through `ssl-renew.sh`)
- Docker build configurations

#### 5. Security Features

- Layered server hardening via `server_hardening.py`: UFW firewall, fail2ban, SSH hardening (`sshd_config`), kernel parameters (`sysctl`), kernel module blacklist, Docker daemon hardening, auditd and AIDE (file integrity)
- Automatic security updates (unattended-upgrades)
- Encrypted backups (GPG, fallback 7z AES-256)
- Automatic SSL certificate renewal (with nginx outage protection via `nginx-cert-guard.py`)
- DSGVO/GDPR-compliant weblog cleanup (7-day retention)
- DNS optimization for better performance

#### 6. Shell Aliases & Functions

The Fish configuration ships ~80 aliases and functions. The most important are below — the **full reference** lives in [docs/usage/09-reference.md](docs/usage/09-reference.md); [fish/README.md](fish/README.md) describes how the Fish configuration is structured.

> **Note:** `syspatch`, `ups`, `chk`, `dkrm`, `dkrmi`, `dkrmv` are **functions** (with logic/confirmation), not plain aliases.

##### System (functions & aliases)
- `syspatch` *(function)* — comprehensive system update + cleanup (incl. AIDE baseline)
- `ups` *(function)* — update ownERP scripts from the repository
- `chk` *(function)* — readiness report: is the server up to date, what is missing? (read-only)
- `prepatch` — prepare a system update in a screen session
- `cleandlog` *(function)* — truncate container logs: reads the data-root from `docker info`, finds both the json-file and the local driver, `--dry-run` only reports. Truncates, never deletes
- `dusort` — show directory sizes sorted
- `f2b` — `fail2ban-client status`
- `fishcfg` — edit the Fish configuration

##### ownERP / Backup
- `dobk` — run the backup script (`container2backup.py`)
- `edbk` — edit the backup configuration (`container2backup.yaml`)
- `konsole` — the console (`ownerp_console.py`): server state **and** configuration editing, full screen. Select a row → action menu → `[e]` opens the entry as a form. It starts nothing itself
- `dostat` — the same facts as text (`ownerp_state.py`), fit for a pipe and for cron, `--json` for monitoring
- `doup` *(function)* — update Docker containers (`update_docker_odoo.py`)
- `docron` — the maintenance cron: what runs when, and when it last ran (`ownerp_cron.py`)
- `edup` — edit the update configuration (`docker2update.yaml`)
- `doval` — validate both YAML configurations (`ownerp_validate.py`): read-only, exit code `0`/`1`/`2`, warnings do not count
- `dosize` — sizing report (`ownerp_sizing.py`): workers, memory and PostgreSQL per instance, read-only
- `pgup` — move PostgreSQL containers to the newest patch release (`ownerp_pg_update.py`), with backup and rollback
- `wiz` / `wizup` / `wizbk` — add an entry or change a field (`ownerp_wizard.py`): guided, with suggestions drawn from the existing configuration. Validates before it replaces anything; refuses without a terminal; never removes an entry. **The fallback for terminals without Textual** — `konsole` edits the same files as a form
- `llbk` / `cdbk` / `cpbk` — list / cd into / copy from the backup directory `/opt/backups/docker`

##### Nginx
- `cdngx` — change to the configuration directory
- `ngx+` / `ngx-` / `ngx#` / `ngxr` / `ngxs` — nginx start / stop / restart / reload / status
- `ngx!` / `ngxl` — configuration test
- `ngxset` — set the configuration via `nginx-set-conf`
- `showcerts` — `certbot certificates`

##### Docker
- `dk` — shortcut for `docker`
- `dps` / `dpsall` *(functions)* — containers as a table: name, image, status, ports (plus ID, command and creation time for `dpsall`). Sorted, header on top, ports shortened — a bind outside loopback keeps a coloured marker
- `dpi` *(function)* — images as a table: repository:tag, ID, size and **age**. Shortened (`4mo`), marked past 90 days, dangling images greyed and counted
- `dkvol` — check Docker volumes (`check_docker_volumes.sh`)
- `dkstop` — stop all containers
- `dkrm` / `dkrmi` / `dkrmv` *(functions)* — remove all containers / images / volumes (with confirmation)
- `dkprs` / `dkprv` / `dkprf` / `dkprfa` — clean Docker system/volumes
- `dco` / `dcup` / `dcdown` / `dclogs` / `dcps` — `docker compose` shortcuts
- `ct` — shortcut for `ctop`

##### Further categories
- **Git** (`g`, `gst`, `gco`, `gcm`, `gp`, `gl`, `glog` …) — see [09-reference.md](docs/usage/09-reference.md)
- **Odoo** (`exec-live`, `exec-test`, `odoo-shell`, `odoo-logs`, `odoo-restart`, `pg-shell`) — see [09-reference.md](docs/usage/09-reference.md)

#### 7. DNS Optimization

```bash
./getScripts.py            # DNS optimization as part of installation
./getScripts.py --dns-check # Run DNS check only
```

**Detected Issues:** Hetzner DNS servers may cause issues with DigitalOcean servers; slow resolution (>50ms); suboptimal configuration.

**Recommended DNS Servers:** 1.1.1.1 (Cloudflare), 8.8.8.8 (Google), 9.9.9.9 (Quad9).

### Branch Management

```bash
# Switch to a specific version (e.g., 2026)
cd $HOME && rm -rf myodoo-docker && rm -rf nginx-conf && \
  git clone -b 2026 https://github.com/equitania/myodoo-docker.git && \
  cp myodoo-docker/getScripts.py $HOME && \
  $HOME/getScripts.py && exec fish
```

### Further Documentation

- **[docs/INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md) — the thread: fresh server → Odoo live/test in ten steps (DE/EN), each step linking into the guide that covers it**

The guides themselves sit one per task in [docs/usage/](docs/usage/) — each
bilingual, each readable on its own:

| Guide | What it covers |
|---|---|
| [01 Provisioning and Hardening](docs/usage/01-provisioning.md) | Overview, prerequisites, `bootstrap.sh`, `getScripts.py`, `server_hardening.py` |
| [02 nginx and Certificates](docs/usage/02-nginx-certs.md) | Base files, vhosts via the wizard, Let's Encrypt, reachability |
| [03 PostgreSQL and the Odoo Containers](docs/usage/03-postgres-odoo.md) | `pg-local-deploy.sh`, build folders, first start of live and test |
| [04 Setting Up and Running Updates](docs/usage/04-updates.md) | `edup`, `doup`, the `konsole` console, the `wiz` assistant, run history |
| [05 Backup and Restore](docs/usage/05-backup-restore.md) | `edbk`, `dobk`, retention, encryption, restoring, emergencies |
| [06 Maintenance and Optional Components](docs/usage/06-maintenance.md) | Maintenance cron, readiness check, FastReport, Debian major upgrade |
| [07 Operation Behind an HTTP Proxy](docs/usage/07-proxy.md) | Servers that may only reach the internet through a corporate proxy |
| [08 Troubleshooting](docs/usage/08-troubleshooting.md) | Symptom → cause → fix, including hollow images caused by virus scanners |
| [09 Script and Shell Reference](docs/usage/09-reference.md) | Every script with its invocation, every fish alias by category |

- [scripts/README_BackUp.md](scripts/README_BackUp.md) — backup system (configuration, compression, automation)
- [scripts/README_pg-local-deploy.md](scripts/README_pg-local-deploy.md) — PostgreSQL container deployment (profiles, self-signed SSL)
- [scripts/NIGHTLY_CLEANUP.md](scripts/NIGHTLY_CLEANUP.md) — memory-based container restart
- [fish/README.md](fish/README.md) — structure of the Fish configuration and the most-used aliases
- [Dockerfiles/playbooks/ANLEITUNG.md](Dockerfiles/playbooks/ANLEITUNG.md) — test restore from the live backup with odoodev playbooks (German)
- [docs/COMPONENTS.md](docs/COMPONENTS.md) — every script with its version and feature set
- [docs/MANUAL_DOCKER_UPDATE_GUIDE.md](docs/MANUAL_DOCKER_UPDATE_GUIDE.md) — manual container update (outdated, historical only)

#### Scripts at a Glance

| Task | Command / script | Details |
|---|---|---|
| Initialize a server | `bootstrap.sh` (one-liner) | [Provisioning](docs/usage/01-provisioning.md#en-3-step-1-bootstrap) |
| Install shell & scripts | `./getScripts.py` | [Provisioning](docs/usage/01-provisioning.md#en-4-step-2-getscriptspy) |
| Harden the server | `sudo python3 server_hardening.py --apply` | [Provisioning](docs/usage/01-provisioning.md#en-5-step-3-server-hardening) |
| nginx base + vhosts | `deploy-nginx-base.sh`, `ngx-conf-wizard.sh`, `ngxset` | [nginx & certificates](docs/usage/02-nginx-certs.md#en-6-step-4-nginx-base--vhosts) |
| Deploy PostgreSQL | `pg-local-deploy.sh` | [PostgreSQL & Odoo](docs/usage/03-postgres-odoo.md#en-7-step-5-postgresql-live-dbtest-db) |
| Start Odoo containers | `docker run … start` | [PostgreSQL & Odoo](docs/usage/03-postgres-odoo.md#en-8-step-6-first-start-of-the-odoo-containers) |
| Updates | `edup` (config) / `doup` (run) / `konsole` (console) | [Updates](docs/usage/04-updates.md#en-10-step-8-set-up-updates-edupdoup) |
| Add an instance | `wiz` (guided, validates before writing) | [Updates](docs/usage/04-updates.md#en-10-step-8-set-up-updates-edupdoup) |
| Backups | `edbk` (config) / `dobk` (run) / `llbk` | [Backup & restore](docs/usage/05-backup-restore.md#en-11-step-9-set-up-backups-edbkdobk) |
| Validate configuration | `doval` (both YAMLs, read-only) | [Backup & restore](docs/usage/05-backup-restore.md#en-11-step-9-set-up-backups-edbkdobk) |
| Maintenance cron | `setup-maintenance-cron.sh` / `docron` | [Maintenance](docs/usage/06-maintenance.md#en-12-step-10-automate-maintenance) |
| Server state | `dostat` (text) / `konsole` (full screen) / `chk` (drift) | [Reference](docs/usage/09-reference.md#en-14-script-reference) |
| Sizing | `dosize` (report) / `doup` (apply) | [Reference](docs/usage/09-reference.md#en-14-script-reference) |
| PostgreSQL patch update | `pgup` | [Reference](docs/usage/09-reference.md#en-14-script-reference) |
| Test from the live backup | `generate.py` + `odoodev run` | [Playbooks](Dockerfiles/playbooks/ANLEITUNG.md) |
| Restore | by hand per format, see [README_BackUp.md](scripts/README_BackUp.md) | [Backup & restore](docs/usage/05-backup-restore.md#en-13-restore--emergency) |
| Set up a proxy environment | `./getScripts.py --proxy-check` | [Proxy](docs/usage/07-proxy.md#en-18-operation-behind-an-http-proxy) |
| All scripts + usages | — | [Reference](docs/usage/09-reference.md#en-14-script-reference) |

---

For more information:
- [ownERP.com](https://www.ownerp.com)

# Skript- und Shell-Referenz / Script and Shell Reference

Teil der [Server-Installationsanleitung](../INSTALLATION_GUIDE.md) · Part of the [server installation guide](../INSTALLATION_GUIDE.md)

[🇩🇪 Deutsch](#deutsch) | [🇬🇧 English](#english)

---

<a id="deutsch"></a>
# Skript- und Shell-Referenz

<a id="de-14-skript-referenz"></a>
## Skript-Referenz

Alle Skripte des Repos (`scripts/`, Stand 28.09.2026):

| Skript | Zweck | Aufruf |
|---|---|---|
| `bootstrap.sh` (1.16.0) | Grundausstattung frischer Server (Docker, nginx, certbot, UFW, fail2ban) | `curl … bootstrap.sh -o /opt/… && /opt/myodoo-bootstrap.sh` |
| `getScripts.py` (9.43.0) | fish-Shell, Aliase, Verwaltungsskripte nach `/root` (jetzt inkl. `server_hardening.py` + `hardening_config.yaml`); aktualisiert sich bei einem `ups` selbst und startet sofort neu, sobald das gerade geholte Repository eine neuere Version mitbringt; bietet auf einem Server ohne Konfiguration Wiederherstellen oder Abschalten der Jobs an, und fragt bei einem bewusst abweichenden Docker-Storage-Driver einmal je Lauf nach. Auf einem Terminal prüft es außerdem die Sicherheits-Härtung (`server_hardening.py --json`), bietet eine fehlende `.env` an und stellt zur Härtung eine einzige Frage; einen Portwechsel macht es als Übergang (alter Port bleibt offen, bis eine Anmeldung über den neuen gesehen wurde), Firewall/SSH nur nach Aussperr-Prüfung, nie einen Docker-Neustart bei vorhandenen Containern. Den Wartungs-Cron legt es selbst an, einen Server ohne Odoo-Instanz nennt es als solchen. Ohne root und ohne sudo ohne Passwort bietet es den eingeschränkten Modus an: nur die eigene Fish-Umgebung, dazu die Debian-Pakete, die der Administrator installieren muss; mit Gruppe `docker` zusätzlich `doup`, `dobk`, `edup`, `edbk`, `dostat`, `doval`, `wiz`, `dps`. In einem Home, das nicht root gehört und eine SCCS-Config (`~/.config/sccs/config.yaml`) hat, lässt es Fish-Konfiguration und `starship.toml` unangetastet. Als root legt es den Host-User `odoo` mit UID/GID 8069 an, passend zum odoo-User der Images. Ein von früheren Versionen geschriebenes `DNSSEC=allow-downgrade` in `/etc/systemd/resolved.conf.d/dns-optimization.conf` setzt es bei jedem Lauf auf `DNSSEC=no` (mit Sicherung); scheitert das Holen der Skripte an „Could not resolve host“, sagt es, ob der lokale Resolver oder das Netz schuld ist; liefert `ownerp_sizing.py` aus | `./getScripts.py [--dns-check\|--proxy-check\|--reconfigure\|--restricted]` |
| `server_hardening.py` (1.13.1) | Audit + Härtung (UFW, fail2ban, SSH, sysctl, auditd, AIDE); `--json` liefert das Audit als ein JSON-Dokument für `server-readiness.py`/`ups`, schreibt nichts, Admin-IPs erscheinen nur als Kommentar; Module laufen immer in fester Reihenfolge (ufw, fail2ban, ssh); `--ssh-transition begin/finish/status` wechselt den SSH-Port als Übergang mit beiden Ports offen; `--no-reboot` lässt den nächtlichen Neustart aus | `sudo python3 server_hardening.py [--apply] [-m MODUL …] [--json] [--no-reboot] [--ssh-transition begin\|finish\|status]` |
| `deploy-nginx-base.sh` (1.3.0) | nginx-Basis: Includes, Wartungsseite, nginx.conf (mit Rollback) | `./deploy-nginx-base.sh [--dry-run] [--no-main-conf]` |
| `ngx-conf-wizard.sh` (1.1.0) | Interaktiver YAML-Assistent für nginx-set-conf | `./ngx-conf-wizard.sh` |
| `pg-local-deploy.sh` (1.6.0) | PostgreSQL-Container interaktiv deployen, mit `--non-interactive` ohne Rückfrage (`--version`, `--password-file` Pflicht; `--help`) (Profile, optional SSL, optional pgvector); schlägt die neueste Version vom Docker Hub vor, neue Instanzen laufen als `postgres:5432`; Speicherwerte aus der Sizing-Berechnung | `./pg-local-deploy.sh` |
| `fr-local-deploy.sh` (1.0.0) | FastReport-API-Container deployen (Default `/opt/fast-report`); fragt zuerst den Registry-Token und schlägt dann den neuesten Image-Tag vor, legt den Host-Benutzer `frapi:10000` an; `--non-interactive` nimmt alle Werte aus Optionen (`--help`) | `./fr-local-deploy.sh` |
| `update_docker_odoo.py` (5.31.0) | Odoo-Container-Updates per YAML; Sizing aus der Hardware bei `sizing:`-Block (opt-in) | `doup` bzw. `python3 update_docker_odoo.py [-s NAME] [--type M\|F\|N] [--comment TEXT] [--validate] [--no-cache] [--release-file DATEI] [--modules NAMEN] [--install NAMEN]` (`--no-cache` = ohne BuildKit-Cache bauen, wenn ein Image ohne Dateisystem entsteht — meist ein Virenscanner auf `/var/lib/docker`. Datei = genau dieses Release statt Abfrage beim Release Manager; braucht genau ein `-s`. `--modules`/`--install` = nur diese Module aktualisieren bzw. installieren statt `-u all`; braucht `-s` und Typ F oder N; ein unpassender Modulzustand bricht vor dem Austausch ab) |
| `ownerp_console.py` (1.4.0) | Die Konsole: Serverzustand und Konfiguration bearbeiten, Vollbild. Startet nichts; Felder Role / Concurrent users / Modules to install after a test restore | `konsole` bzw. `python3 ownerp_console.py [--check]` |
| `ownerp_state.py` (1.1.3) | Derselbe Zustand als Text, rein lesend; Exit `0`/`1`/`2` | `dostat` bzw. `python3 ownerp_state.py [--json]` |
| `ownerp_sizing.py` (1.0.0) | Sizing-Bericht: Worker, Speicher, PostgreSQL je Instanz mit Begründung, rein lesend; Exit `0` passt / `1` über Budget oder Warnungen / `2` Konfiguration nicht lesbar; wird von `doup` importiert | `dosize` bzw. `python3 ownerp_sizing.py [--json] [--review NAME] [--cpus N --ram-mib M]` |
| `ownerp_pg_update.py` (1.0.0) | PostgreSQL-Patch-Update: bringt Datenbank-Container auf das neueste Patch-Release ihrer Hauptversion, immer auf der Debian-Basis, auf der sie laufen; Backup vor dem Umschalten, Prüfung danach, Rollback; ein Altbestand (`docker run`) wird in eine Compose-Datei überführt, der alte Container bleibt umbenannt als `<name>-pre-<version>` erhalten und wird nie entfernt; `--json` rein lesend; Exit `0` fertig oder nichts zu tun / `1` fehlgeschlagen und zurückgerollt / `2` braucht den Bediener | `pgup` bzw. `python3 ownerp_pg_update.py [--container NAME]… [--to VERSION] [--dry-run] [--json] [--no-input] [--sizing apply\|show\|skip] [--role live\|test\|demo] [--db-user USER] [--skip-backup] [--rollback NAME [--force]] [--config PATH]` |
| `docker_table.py` (1.2.0) | `docker ps`/`docker images` als Tabelle, sortiert, Ports gekürzt | `dps` / `dpsall` / `dpi` bzw. `python3 docker_table.py [--details\|--images]` |
| `odoo_build_cache.py` (1.8.0) | Release-Archiv-Cache aller Instanzen; pflegt zusätzlich Dockerfile und `odoo.conf` des Build-Ordners | von `doup` aufgerufen; `~/odoo_build_cache.py stats\|gc [--days 30]` |
| `container2backup.py` (4.15.0) | SQL+Filestore-Backups, Kompression/Streaming, GPG-Verschlüsselung für jedes Format; Exit 1, wenn für eine Datenbank kein Archiv entstand (alte Archive bleiben dann erhalten); Dienst-Backups mit `exclude:` (Standard für `docker_builds`: `*/zips`), Platzreserve `min_free_percent`/`min_free_gb` (auf einer RAM-Disk nur Prozent; ohne `temp_path` wird eine tmpfs-`/tmp` durch `/var/tmp` ersetzt), exklusive Sperre gegen Doppelläufe | `dobk` bzw. `~/container2backup.py [--sql-only] [--only-db NAME …] [--validate]` (`--only-db` = nur diese Datenbanken, ohne Dienste, Off-Site-Sync und Bereinigung) |
| `ownerp_validate.py` (1.4.0) | Rein lesende Schema-Prüfung von `docker2update.yaml`/`container2backup.yaml`; Schema des `sizing:`-Blocks und der Liste `install_modules` | `doval` bzw. `~/ownerp_validate.py [--update PATH\|--backup PATH]` |
| `ownerp_wizard.py` (1.4.0) | Geführtes Aufnehmen einer Instanz bzw. Ändern eines Feldes in `docker2update.yaml`/`container2backup.yaml`; prüft, bevor er ersetzt, und entfernt nie einen Eintrag; setzt Rolle/Sizing und die Module, die nach einem Test-Restore installiert werden | `wiz` bzw. `~/ownerp_wizard.py [--update PATH\|--backup PATH]` |
| `ownerp_cron.py` (1.2.0) | Wartungs-Cron (`/etc/cron.d/myodoo-maintenance`) anzeigen und bearbeiten; `--enable`/`--disable` schalten alle Zeilen eines Jobs auf einmal, Name auch ohne `.py`; Backups landen unter `/var/backups/myodoo-docker`, nie im `cron.d`-Verzeichnis selbst; ohne Argumente im Terminal folgt auf den Bericht ein Menü zum Ein- und Ausschalten (`--no-input` erzwingt den reinen Bericht) | `docron` bzw. `~/ownerp_cron.py [--brief\|--json\|--no-input] [--set JOB --schedule EXPR\|--enable JOB\|--disable JOB]` |
| `ownerp_migrate.py` (1.6.1) | Legacy-CSV-Konfigurationen einmalig nach YAML migrieren; nie überschreibend, nie löschend | läuft automatisch bei `ups`; `~/ownerp_migrate.py --from-docker [--dry-run\|--quiet]` |
| `ssl-renew.sh` (1.3.0) | certbot-Renewal, nginx nur bei Bedarf angehalten | `./ssl-renew.sh` (Cron) |
| `nginx-cert-guard.py` (1.2.0) | Defekte Vhosts quarantänisieren statt nginx zu blockieren | `--reconcile [--start]`, `--check [--apply]`, `--list`, `--restore DOMAIN` |
| `setup-maintenance-cron.sh` (1.4.1) | Wartungs-Cron + logrotate installieren; kommentiert doppelte Zeilen in der Root-Crontab aus (Sicherung vorher) | `./setup-maintenance-cron.sh [--remove\|--neutralise-legacy]` |
| `server-readiness.py` (1.19.0) | Konfigurations-Drift prüfen (rein lesend), inkl. Existenz der Backup-Container, inkl. Virenscanner-Ausnahme für `/var/lib/docker/`, CPU/RAM-Auslastung der Odoo-Instanzen und neun Härtungs-Checks (`hardening_env`, `hardening_firewall`, `hardening_fail2ban`, `hardening_ssh`, `hardening_kernel`, `hardening_docker`, `hardening_updates`, `hardening_integrity`, `root_login_locked`), jeder einzeln stummschaltbar; `backup_capacity` („Backup growth“) rechnet das Backup-Wachstum bei voller Aufbewahrung gegen den freien Platz und meldet verwaiste `*_dockerbackup_*`-Serien; Check `odoo_sizing` | `chk` bzw. `~/server-readiness.py [--brief\|--quiet\|--muted]` |
| `ownerp_mute.py` (1.0.0) | Readiness-Befund als geprüft, aber auf diesem Host nicht zutreffend markieren (dauerhaft, mit Begründung) | `konsole` → System → `[m]` bzw. `~/ownerp_mute.py CHECK_ID --reason TEXT` / `--list` / `--unmute CHECK_ID` |
| `ownerp_pull_update.py` (1.0.0) | Pull-Update-Agent: fragt alle 5 Minuten den Release Manager nach einem fälligen Update und führt es mit `update_docker_odoo.py --release-file` aus; Jobs enthalten nur Daten, nie Befehle, und werden gegen die Serverkonfiguration geprüft. Konfiguration in `/root/.config/myodoo-docker/.env` (`RM_PULL_URL`, `RM_PULL_TOKEN_<CONTAINER>`); ohne sie tut er nichts | Cron; `~/ownerp_pull_update.py --check` |
| `Dockerfiles/playbooks/generate.py` (1.8.0) | Erzeugt odoodev-Playbooks, die das Testsystem (`test-odoo`/`test-db`) aus dem neuesten Live-Backup neu aufsetzen: fünf Datenzustände, gemeinsames Passwort, ohne Vorab-Sicherung (`--safety-backup` sichert vorher und erzeugt `wiederherstellen.yaml`), Test-Einstellungen aus `/root/.config/odoodev/test-after-restore.sql`; Werte aus `docker2update.yaml`/`container2backup.yaml`. EBICS-Schritte nur mit `ebics: true` am Test-Container bzw. `--ebics`. Braucht odoodev ≥ 0.75.7, mit `install_modules` ≥ 0.78.0 | `python3 generate.py --version 18 --out ~/playbooks`; Anleitung `Dockerfiles/playbooks/ANLEITUNG.md` |
| `Dockerfiles/playbooks/passwort-setzen.py` (1.0.0) | Hash des gemeinsamen Testpassworts für `passwoerter.yaml`: fragt zweimal, schreibt einen Odoo-kompatiblen pbkdf2-sha512-Hash als `TEST_PASSWORD_HASH` nach `/root/.config/odoodev/test-passwords.env` (0600); das Passwort selbst wird nirgends gespeichert | `python3 passwort-setzen.py` (nur interaktiv) |
| `nightly-cleanup.sh` (1.1.0) | Container-Neustart bei Speicherdruck | Cron; `MEMORY_THRESHOLD=90 DRY_RUN=1 ./nightly-cleanup.sh` |
| `cleanup-weblogs.py` (2.0.0) | nginx-Log-Rotation, DSGVO-Löschung nach 7 Tagen | Cron; `python3 cleanup-weblogs.py` |
| `dist-upgrade-debian.sh` (1.0.0) | Geführtes Debian-Major-Upgrade (z.B. bookworm→trixie) | `./dist-upgrade-debian.sh [CODENAME] [--yes]` |
| `check_docker_volumes.sh` (1.0.0) | Volumes und referenzierende Container auflisten | `dkvol` |

<a id="de-15-shell-referenz-fish"></a>
## Shell-Referenz (fish)

Vollständige Referenz mit Definitionen: [fish/README.md](../../fish/README.md).
Die wichtigsten Aliase/Funktionen nach Kategorie:

**Backup & Update** (`33-aliases-backup.fish`)

| Alias | Befehl / Zweck |
|---|---|
| `dobk` | `$HOME/container2backup.py` — Backup ausführen |
| `edbk` | `mcedit $HOME/container2backup.yaml` — Backup-Config |
| `llbk` / `cdbk` | Backup-Verzeichnis listen / betreten (`/opt/backups/docker`) |
| `doup` | `$HOME/update_docker_odoo.py` — Container-Update |
| `edup` | `mcedit $HOME/docker2update.yaml` — Update-Config |
| `doval` | `$HOME/ownerp_validate.py` — beide YAMLs rein lesend prüfen |
| `wiz` / `wizup` / `wizbk` | `$HOME/ownerp_wizard.py` [`--update`\|`--backup`] — geführtes Bearbeiten, fragt ohne Flag nach der Datei |
| `docron` | `$HOME/ownerp_cron.py` — Wartungs-Cron anzeigen (Bearbeiten via `konsole` oder `--set`/`--enable`/`--disable`); die Kurzform `--brief` erscheint bei der Anmeldung einmal pro Sitzung |
| `dostat` | `$HOME/ownerp_state.py` — Serverzustand als Text, rein lesend |
| `dosize` | `$HOME/ownerp_sizing.py` — Sizing-Bericht, rein lesend; `--review NAME` fragt Wert für Wert |
| `pgup` | `$HOME/ownerp_pg_update.py` — PostgreSQL-Patch-Update; ohne Argumente Übersicht und Auswahl, `--json` rein lesend, `--rollback NAME` geht zurück |
| `konsole` | `$HOME/ownerp_console.py` — dieselben Fakten plus Bearbeiten, Vollbild; startet nichts |

**nginx** (`34-aliases-nginx.fish`)

| Alias | Befehl / Zweck |
|---|---|
| `ngxset` | `nginx-set-conf --config_path=$HOME/docker-builds/ngx-conf/` — Vhosts deployen |
| `ngx+` / `ngx-` / `ngx#` / `ngxr` | nginx start / stop / restart / reload |
| `ngx!` / `ngxs` | `nginx -t` / Service-Status |
| `cdngx` | `cd /etc/nginx/conf.d/` |
| `showcerts` | `certbot certificates` |

**Docker** (`32-aliases-docker.fish`)

| Alias | Befehl / Zweck |
|---|---|
| `dps` / `dpsall` | Container-Übersicht (formatiert, sortiert) |
| `dpi` | Images als Tabelle mit Alter (`docker_table.py --images`) |
| `dkvol` | Volumes + referenzierende Container |
| `dkstop` | Alle Container stoppen |
| `exec-live` / `exec-test` | Shell im live-/test-Container |
| `dco` / `dcup` / `dcdown` / `dclogs` / `dcps` | docker-compose-Kurzformen |
| `ct` | `ctop` — Container-Monitor |
| ⚠️ `dkprs` / `dkprv` / `dkprf` / `dkprfa` | `docker system/volume prune`-Varianten — **`dkprfa` löscht auch Volumes!** |
| `dkprfs` | `docker system prune -f` — wie `dkprs`, aber ohne Rückfrage; rührt keine Volumes an |

**System** (`30-aliases-system*.fish`)

| Alias | Befehl / Zweck |
|---|---|
| `ll` / `hg` / `mce` / `lg` | `ls -alh` / History-Grep / mcedit / lazygit |
| `rm` / `chmod` / `chown` | Safety-Wrapper (`rm -I`, `-c` verbose) |
| `cleandlog` | Docker-JSON-Logs leeren |
| `dusort` | Plattenbelegung sortiert |
| `f2b` | fail2ban-Status |
| `prepatch` | Update-Screen-Session öffnen (`screen -S sysupdate`) |

**Funktionen** (`fish/functions/linux/`)

| Funktion | Zweck |
|---|---|
| `syspatch` | Komplettes Systemupdate: journalctl-Vacuum → apt dist-upgrade → AIDE-Baseline (im Hintergrund, `journalctl -u aide-rebaseline`) → `docker image prune -f` |
| `ups` | ownERP-Skripte aktualisieren (getScripts.py neu ausführen; im eingeschränkten Modus ohne sudo) |
| `chk` | Readiness-Report: ist der Server auf Stand, was fehlt noch? (rein lesend) |
| `dkrm` / `dkrmi` / `dkrmv` | Alle Container/Images/Volumes löschen — mit Sicherheitsabfrage, `dkrmv` verlangt wörtlich `DELETE` |

**Odoo** (`35-aliases-odoo.fish`): `odoo-shell`, `odoo-logs`, `odoo-restart`,
`pg-shell` — Platzhalter-Container-Namen, pro Server anpassen.

---

<a id="english"></a>
# Script and Shell Reference

<a id="en-14-script-reference"></a>
## Script Reference

All scripts in this repository (`scripts/`, as of 28.09.2026):

| Script | Purpose | Invocation |
|---|---|---|
| `bootstrap.sh` (1.16.0) | Baseline for fresh servers (Docker, nginx, certbot, UFW, fail2ban) | `curl … bootstrap.sh -o /opt/… && /opt/myodoo-bootstrap.sh` |
| `getScripts.py` (9.43.0) | fish shell, aliases, management scripts into `/root` (now including `server_hardening.py` + `hardening_config.yaml`); self-updates and restarts mid-`ups` as soon as the repository it just pulled carries a newer version; offers restore or switching the jobs off on a server without configuration, and asks once per run about a deliberately non-overlay2 Docker storage driver. On a terminal it also checks the security hardening (`server_hardening.py --json`), offers a missing `.env` and asks one question to apply the hardening; a port change runs as a transition (the old port stays open until a login over the new one has been seen), firewall/SSH only after a lockout check, never a Docker restart while containers exist. It installs the maintenance cron itself and names a host without an Odoo instance as such. Without root and without passwordless sudo it offers the restricted mode: only the user's own Fish environment, plus the Debian packages the administrator must install; with the `docker` group also `doup`, `dobk`, `edup`, `edbk`, `dostat`, `doval`, `wiz`, `dps`. In a home not owned by root that holds an SCCS config (`~/.config/sccs/config.yaml`) it leaves the Fish configuration and `starship.toml` alone. As root it creates the host user `odoo` with UID/GID 8069, matching the images' odoo user. A `DNSSEC=allow-downgrade` written by earlier versions into `/etc/systemd/resolved.conf.d/dns-optimization.conf` is set to `DNSSEC=no` on every pass (with a backup); when fetching the scripts fails with "Could not resolve host", it says whether the local resolver or the network is at fault; delivers `ownerp_sizing.py` | `./getScripts.py [--dns-check\|--proxy-check\|--reconfigure\|--restricted]` |
| `server_hardening.py` (1.13.1) | Audit + hardening (UFW, fail2ban, SSH, sysctl, auditd, AIDE); `--json` prints the audit as one JSON document for `server-readiness.py`/`ups`, writes nothing, admin IPs appear only as their comment; modules always run in a fixed order (ufw, fail2ban, ssh); `--ssh-transition begin/finish/status` changes the SSH port as a transition with both ports open; `--no-reboot` leaves the nightly reboot off | `sudo python3 server_hardening.py [--apply] [-m MODULE …] [--json] [--no-reboot] [--ssh-transition begin\|finish\|status]` |
| `deploy-nginx-base.sh` (1.3.0) | nginx base: includes, maintenance page, nginx.conf (with rollback) | `./deploy-nginx-base.sh [--dry-run] [--no-main-conf]` |
| `ngx-conf-wizard.sh` (1.1.0) | Interactive YAML wizard for nginx-set-conf | `./ngx-conf-wizard.sh` |
| `pg-local-deploy.sh` (1.6.0) | Deploy a PostgreSQL container interactively, or with `--non-interactive` without prompts (`--version`, `--password-file` required; `--help`) (profiles, optional SSL, optional pgvector); suggests the newest version from Docker Hub, new instances run as `postgres:5432`; memory values from the sizing calculation | `./pg-local-deploy.sh` |
| `fr-local-deploy.sh` (1.0.0) | Deploy the FastReport API container (default `/opt/fast-report`); asks for the registry token first, then suggests the newest image tag; creates the host user `frapi:10000`; `--non-interactive` takes every value from options (`--help`) | `./fr-local-deploy.sh` |
| `update_docker_odoo.py` (5.31.0) | Odoo container updates via YAML; sizing from the hardware with a `sizing:` block (opt-in) | `doup` or `python3 update_docker_odoo.py [-s NAME] [--type M\|F\|N] [--comment TEXT] [--validate] [--no-cache] [--release-file FILE] [--modules NAMES] [--install NAMES]` (`--no-cache` = build without the BuildKit cache when an image comes out without a filesystem — usually a virus scanner on `/var/lib/docker`. file = install exactly this release instead of asking the release manager; needs exactly one `-s`. `--modules`/`--install` = update or install only these modules instead of `-u all`; needs `-s` and type F or N; a module state that does not fit stops the run before the swap) |
| `ownerp_console.py` (1.4.0) | The console: server state and configuration editing, full screen. Starts nothing; fields Role / Concurrent users / Modules to install after a test restore | `konsole` or `python3 ownerp_console.py [--check]` |
| `ownerp_state.py` (1.1.3) | The same state as text, read-only; exit `0`/`1`/`2` | `dostat` or `python3 ownerp_state.py [--json]` |
| `ownerp_sizing.py` (1.0.0) | Sizing report: workers, memory, PostgreSQL per instance with reasons, read-only; exit `0` fits / `1` over budget or warnings / `2` config unreadable; imported by `doup` | `dosize` or `python3 ownerp_sizing.py [--json] [--review NAME] [--cpus N --ram-mib M]` |
| `ownerp_pg_update.py` (1.0.0) | PostgreSQL patch update: moves database containers to the newest patch release of their major version, always on the Debian base they already run; backup before the switch, verification afterwards, rollback; a legacy container (`docker run`) is converted to a compose file, the old container stays as `<name>-pre-<version>` (renamed) and is never removed; `--json` is read-only; exit `0` done or nothing to do / `1` failed and rolled back / `2` needs the operator | `pgup` or `python3 ownerp_pg_update.py [--container NAME]… [--to VERSION] [--dry-run] [--json] [--no-input] [--sizing apply\|show\|skip] [--role live\|test\|demo] [--db-user USER] [--skip-backup] [--rollback NAME [--force]] [--config PATH]` |
| `docker_table.py` (1.2.0) | `docker ps`/`docker images` as a table, sorted, ports shortened | `dps` / `dpsall` / `dpi` or `python3 docker_table.py [--details\|--images]` |
| `odoo_build_cache.py` (1.8.0) | Release archive cache shared by all instances; also maintains the build folder's Dockerfile and `odoo.conf` | called by `doup`; `~/odoo_build_cache.py stats\|gc [--days 30]` |
| `container2backup.py` (4.15.0) | SQL+filestore backups, compression/streaming, GPG encryption for every format; exit 1 when a database got no archive (its old archives are then kept); service backups with `exclude:` (default for `docker_builds`: `*/zips`), free-space reserve `min_free_percent`/`min_free_gb` (percent only on a RAM disk; without `temp_path` a tmpfs `/tmp` is replaced by `/var/tmp`), exclusive lock against double runs | `dobk` or `~/container2backup.py [--sql-only] [--only-db NAME …] [--validate]` (`--only-db` = just these databases, without services, off-site sync and cleanup) |
| `ownerp_validate.py` (1.4.0) | Read-only schema validation of `docker2update.yaml`/`container2backup.yaml`; schema of the `sizing:` block and the `install_modules` list | `doval` or `~/ownerp_validate.py [--update PATH\|--backup PATH]` |
| `ownerp_wizard.py` (1.4.0) | Guided adding of an instance / changing a field in `docker2update.yaml`/`container2backup.yaml`; validates before it replaces, and never removes an entry; sets role/sizing and the modules to install after a test restore | `wiz` or `~/ownerp_wizard.py [--update PATH\|--backup PATH]` |
| `ownerp_cron.py` (1.2.0) | View and edit the maintenance cron (`/etc/cron.d/myodoo-maintenance`); `--enable`/`--disable` switch every line of a job at once, name accepted without `.py`; backups land under `/var/backups/myodoo-docker`, never inside `cron.d` itself; run bare on a terminal, a menu to switch jobs on and off follows the report (`--no-input` forces the plain report) | `docron` or `~/ownerp_cron.py [--brief\|--json\|--no-input] [--set JOB --schedule EXPR\|--enable JOB\|--disable JOB]` |
| `ownerp_migrate.py` (1.6.1) | One-way conversion of the legacy CSV configs to YAML; never overwrites, never deletes | runs automatically from `ups`; `~/ownerp_migrate.py --from-docker [--dry-run\|--quiet]` |
| `ssl-renew.sh` (1.3.0) | certbot renewal, nginx stopped only when needed | `./ssl-renew.sh` (cron) |
| `nginx-cert-guard.py` (1.2.0) | Quarantine broken vhosts instead of blocking nginx | `--reconcile [--start]`, `--check [--apply]`, `--list`, `--restore DOMAIN` |
| `setup-maintenance-cron.sh` (1.4.1) | Install maintenance cron + logrotate; comments out duplicate root-crontab lines (saved first) | `./setup-maintenance-cron.sh [--remove\|--neutralise-legacy]` |
| `server-readiness.py` (1.19.0) | Check configuration drift (read-only), incl. that the backup containers exist, incl. the virus-scanner exclusion for `/var/lib/docker/`, CPU/RAM sizing of the Odoo instances and nine hardening checks (`hardening_env`, `hardening_firewall`, `hardening_fail2ban`, `hardening_ssh`, `hardening_kernel`, `hardening_docker`, `hardening_updates`, `hardening_integrity`, `root_login_locked`), each mutable on its own; `backup_capacity` (“Backup growth”) projects backup growth at full retention against free space and flags orphaned `*_dockerbackup_*` series; check `odoo_sizing` | `chk` or `~/server-readiness.py [--brief\|--quiet\|--muted]` |
| `ownerp_mute.py` (1.0.0) | Mark a readiness finding as true but not applicable on this host (permanent, with a reason) | `konsole` → System → `[m]` or `~/ownerp_mute.py CHECK_ID --reason TEXT` / `--list` / `--unmute CHECK_ID` |
| `ownerp_pull_update.py` (1.0.0) | Pull update agent: asks the release manager every 5 minutes whether an update is due and runs it with `update_docker_odoo.py --release-file`; jobs carry data only, never commands, and are checked against the server configuration. Configured in `/root/.config/myodoo-docker/.env` (`RM_PULL_URL`, `RM_PULL_TOKEN_<CONTAINER>`); does nothing without it | cron; `~/ownerp_pull_update.py --check` |
| `Dockerfiles/playbooks/generate.py` (1.8.0) | Writes odoodev playbooks that rebuild the test instance (`test-odoo`/`test-db`) from the newest live backup: five data states, common password, no safety backup (`--safety-backup` saves first and writes `wiederherstellen.yaml`), test settings from `/root/.config/odoodev/test-after-restore.sql`; values from `docker2update.yaml`/`container2backup.yaml`. EBICS steps only with `ebics: true` on the test container or `--ebics`. Needs odoodev ≥ 0.75.7, with `install_modules` ≥ 0.78.0 | `python3 generate.py --version 18 --out ~/playbooks`; guide `Dockerfiles/playbooks/ANLEITUNG.md` |
| `Dockerfiles/playbooks/passwort-setzen.py` (1.0.0) | Hash of the common test password for `passwoerter.yaml`: asks twice, writes an Odoo-compatible pbkdf2-sha512 hash as `TEST_PASSWORD_HASH` to `/root/.config/odoodev/test-passwords.env` (0600); the password itself is stored nowhere | `python3 passwort-setzen.py` (interactive only) |
| `nightly-cleanup.sh` (1.1.0) | Container restart under memory pressure | cron; `MEMORY_THRESHOLD=90 DRY_RUN=1 ./nightly-cleanup.sh` |
| `cleanup-weblogs.py` (2.0.0) | nginx log rotation, GDPR purge after 7 days | cron; `python3 cleanup-weblogs.py` |
| `dist-upgrade-debian.sh` (1.0.0) | Guided Debian major upgrade (e.g. bookworm→trixie) | `./dist-upgrade-debian.sh [CODENAME] [--yes]` |
| `check_docker_volumes.sh` (1.0.0) | List volumes and referencing containers | `dkvol` |

<a id="en-15-shell-reference-fish"></a>
## Shell Reference (fish)

Complete reference with definitions: [fish/README.md](../../fish/README.md).
The most important aliases/functions by category:

**Backup & update** (`33-aliases-backup.fish`)

| Alias | Command / purpose |
|---|---|
| `dobk` | `$HOME/container2backup.py` — run a backup |
| `edbk` | `mcedit $HOME/container2backup.yaml` — backup config |
| `llbk` / `cdbk` | List / enter the backup directory (`/opt/backups/docker`) |
| `doup` | `$HOME/update_docker_odoo.py` — container update |
| `edup` | `mcedit $HOME/docker2update.yaml` — update config |
| `doval` | `$HOME/ownerp_validate.py` — read-only check of both YAMLs |
| `wiz` / `wizup` / `wizbk` | `$HOME/ownerp_wizard.py` [`--update`\|`--backup`] — guided editing; with no flag it asks which file |
| `docron` | `$HOME/ownerp_cron.py` — show the maintenance cron (edit via `konsole` or `--set`/`--enable`/`--disable`); the short form `--brief` is printed once per session at login |
| `dostat` | `$HOME/ownerp_state.py` — server state as text, read-only |
| `dosize` | `$HOME/ownerp_sizing.py` — sizing report, read-only; `--review NAME` asks per value |
| `pgup` | `$HOME/ownerp_pg_update.py` — PostgreSQL patch update; bare: overview and selection, `--json` read-only, `--rollback NAME` goes back |
| `konsole` | `$HOME/ownerp_console.py` — the same facts plus editing, full screen; starts nothing |

**nginx** (`34-aliases-nginx.fish`)

| Alias | Command / purpose |
|---|---|
| `ngxset` | `nginx-set-conf --config_path=$HOME/docker-builds/ngx-conf/` — deploy vhosts |
| `ngx+` / `ngx-` / `ngx#` / `ngxr` | nginx start / stop / restart / reload |
| `ngx!` / `ngxs` | `nginx -t` / service status |
| `cdngx` | `cd /etc/nginx/conf.d/` |
| `showcerts` | `certbot certificates` |

**Docker** (`32-aliases-docker.fish`)

| Alias | Command / purpose |
|---|---|
| `dps` / `dpsall` | Container overview (formatted, sorted) |
| `dpi` | Images as a table with their age (`docker_table.py --images`) |
| `dkvol` | Volumes + referencing containers |
| `dkstop` | Stop all containers |
| `exec-live` / `exec-test` | Shell into the live/test container |
| `dco` / `dcup` / `dcdown` / `dclogs` / `dcps` | docker compose shortcuts |
| `ct` | `ctop` — container monitor |
| ⚠️ `dkprs` / `dkprv` / `dkprf` / `dkprfa` | `docker system/volume prune` variants — **`dkprfa` also wipes volumes!** |
| `dkprfs` | `docker system prune -f` — like `dkprs`, but no confirmation prompt; never touches volumes |

**System** (`30-aliases-system*.fish`)

| Alias | Command / purpose |
|---|---|
| `ll` / `hg` / `mce` / `lg` | `ls -alh` / history grep / mcedit / lazygit |
| `rm` / `chmod` / `chown` | Safety wrappers (`rm -I`, `-c` verbose) |
| `cleandlog` | Truncate Docker JSON logs |
| `dusort` | Disk usage, sorted |
| `f2b` | fail2ban status |
| `prepatch` | Open an update screen session (`screen -S sysupdate`) |

**Functions** (`fish/functions/linux/`)

| Function | Purpose |
|---|---|
| `syspatch` | Full system update: journalctl vacuum → apt dist-upgrade → AIDE baseline (in the background, `journalctl -u aide-rebaseline`) → `docker image prune -f` |
| `ups` | Update the ownERP scripts (re-run getScripts.py; without sudo in restricted mode) |
| `chk` | Readiness report: is the server up to date, what is missing? (read-only) |
| `dkrm` / `dkrmi` / `dkrmv` | Delete all containers/images/volumes — confirmation-gated, `dkrmv` requires typing `DELETE` |

**Odoo** (`35-aliases-odoo.fish`): `odoo-shell`, `odoo-logs`, `odoo-restart`,
`pg-shell` — placeholder container names, adapt per server.

# Odoo Docker Backup-System

[🇩🇪 Deutsche Version](#deutsche-version) | [🇬🇧 English Version](#english-version)

---

<a id="deutsche-version"></a>
# Deutsche Version

## Übersicht

Dieses Backup-System sichert Odoo-Datenbanken, Docker-Container und zusätzliche Dienste in komprimierte Archive. Es wurde entwickelt, um komplette Backups von Odoo-Installationen zu erstellen, die in Docker-Containern laufen.

### Hauptfunktionen

- Backup von mehreren Odoo-Datenbanken (SQL-Dump + Filestore)
- Backup von FastReport-Dateien pro Datenbank
- Backup zusätzlicher Dienste (Nginx, Let's Encrypt, Docker-Builds)
- Verschiedene Kompressionsformate mit einstellbarem Kompressionsgrad
- Optionale AES-256-Verschlüsselung per GPG, für jedes Format (ab v4.11.0)
- Automatische Verwaltung von alten Backups
- Konfiguration über YAML-Datei

## Installation

1. Installieren Sie die benötigten Pakete:
   ```bash
   sudo apt-get install 7zip zstd gnupg
   sudo apt-get install python3-dotenv python3-yaml
   ```
   > **Hinweis:** `gnupg` wird für die empfohlene GPG-Verschlüsselung benötigt (s. u.).
   > `python3-dotenv`/`python3-yaml` sind die PEP-668-konformen Pakete (kein `pip3` in externen Umgebungen).

2. Kopieren Sie das Skript in ein Verzeichnis Ihrer Wahl (z.B. `/opt/scripts/`).

## Konfiguration

Die Konfiguration erfolgt über die YAML-Datei `container2backup.yaml` im Home-Verzeichnis des Benutzers.

### Beispielkonfiguration:

```yaml
# Backup-Konfiguration für Odoo-Datenbanken
defaults:
  retention_days: 14
  db_user: ownerp
  backup_path: /opt/backups
  compression:
    format: "7z"     # Kompressionsformat: 7z, zip, gzip, zstd
    level: 5         # Kompressionsgrad (0-9, Standard: 5)
  min_free_percent: 10   # Platzreserve (seit v4.12.0): max(Prozent, GB) muss frei bleiben
  min_free_gb: 5         # beide 0 = keine Prüfung

services:
  nginx:
    enabled: true
    source_path: /etc/nginx
    backup_path: nginx
    retention_days: 14

  letsencrypt:
    enabled: true
    source_path: /etc/letsencrypt
    backup_path: letsencrypt
    retention_days: 14

  docker_builds:
    enabled: true
    source_path: $HOME/docker-builds
    backup_path: docker-builds
    retention_days: 14
    exclude:             # seit v4.12.0; Standard für docker_builds: ["*/zips"]
      - "*/zips"         # Release-Archive (Hardlinks aus dem Build-Cache), neu erzeugbar

databases:
  - name: live_db
    sql_container: live-db
    data_container: live-odoo
    retention_days: 5
    only_sql_dump: false  # Optional: SQL-Dump und Filestore sichern (Standardverhalten)
    fast_report:
      enabled: true
      path: /opt/fast-report/live

  - name: test_db
    sql_container: test-db
    data_container: test-odoo
    retention_days: 5
    only_sql_dump: true   # Nur SQL-Dump sichern, Filestore überspringen
    fast_report:
      enabled: true
      path: /opt/fast-report/test

rsync:
  enabled: true
  commands:
    - "rsync -avz /opt/backups/docker/ user@remote-server:/backup/docker/"
```
> **Sicherheitshinweis (seit v4.6.0):** rsync-Kommandos aus der YAML werden ohne Shell ausgeführt.
> Nur Kommandos, die mit dem `rsync`-Binary beginnen, werden akzeptiert — alle anderen werden
> mit einer SECURITY-Warnung übersprungen.

> **Platzreserve, `exclude:` und Sperre (seit v4.12.0):**
> - `exclude:` ist eine Liste von Glob-Mustern relativ zu `source_path` (ein Muster ohne `/`
>   greift in jeder Tiefe); für `docker_builds` gilt standardmäßig `["*/zips"]`, `exclude: []`
>   schaltet das ab, eine eigene Liste ersetzt den Standard. Funktioniert in 7z, zip, gzip und zstd.
> - `defaults.min_free_percent` (10) und `defaults.min_free_gb` (5): Vor jedem Datenbank- und
>   Dienst-Backup muss der größere Wert frei bleiben. Sonst: ERROR, Eintrag gescheitert, alte
>   Archive bleiben, Exit 1. Beide `0` = aus.
> - Eine exklusive Sperre (`/run/lock/container2backup.lock`, Ersatz: `temp_path`) lässt einen
>   zweiten Lauf mit Exit 1 enden, ohne etwas zu schreiben. Ein gescheitertes Dienst-Backup
>   überspringt dessen Aufbewahrung und macht den Lauf zu Exit 1.

> **RAM-Disk als Zwischenablage (seit v4.13.0):** Debian 13 legt `/tmp` als `tmpfs` in den
> Arbeitsspeicher (halbe RAM-Größe). Ist kein `temp_path` gesetzt und `/tmp` eine RAM-Disk,
> wird stattdessen in `/var/tmp` zwischengespeichert. Auf einer RAM-Disk gilt nur
> `min_free_percent`, nicht `min_free_gb` — sonst würde eine 3,8-GiB-RAM-Disk jedes Backup
> ablehnen. `temp_path` nie unterhalb von `backup_path` legen: rsync lädt es sonst mit hoch.

### Konfiguration für SQL-Dump-Only Backups

Jede Datenbank kann mit der Option `only_sql_dump` konfiguriert werden:

- `only_sql_dump: false` (Standard): Sichert sowohl den SQL-Dump als auch den Filestore
- `only_sql_dump: true`: Sichert nur den SQL-Dump, überspringt den Filestore

Für SQL-Only-Backups wird der Dateiname mit `_sql_only` ergänzt, um den Inhalt zu kennzeichnen:
- Beispiel: `database_container_dockerbackup_2025-04-09_16-34-50_sql_only.7z`

Diese Option ist besonders nützlich für:
- Datenbanken mit sehr großen Filestores, wo eine regelmäßige Sicherung nur der Datenbank ausreicht
- Temporäre Kopien, bei denen der Filestore nicht benötigt wird
- Situations, in denen häufigere SQL-Dumps, aber seltenere vollständige Backups gewünscht sind

### Streaming-Voll-Backup für große Filestores (seit v4.7.0)

Standardmäßig wird ein Voll-Backup **vor** der Kompression unkomprimiert nach `temp_path`
zwischengelagert (Dump + entpackter Filestore), danach komprimiert. Das Backup-Medium
braucht dadurch Platz für `unkomprimierter Dump + unkomprimierter Filestore + Archiv` —
bei großen Filestores das Vielfache der eigentlichen Backup-Größe.

Mit `stream: true` wird der Voll-Backup stattdessen direkt in ein einzelnes `.tar.zst`
auf dem Ziel **gestreamt**: der Filestore wird **in-place** vom Host-Volume gelesen
(nie kopiert), der SQL-Dump als einziges klein zwischengelagert. Spitzenbedarf sinkt von
`Dump + Filestore + Archiv` auf `Dump + Archiv`.

```yaml
defaults:
  stream: false          # global; pro Datenbank überschreibbar
databases:
  - name: live_db
    stream: true         # für diese DB Streaming aktivieren
```

- **Restore-kompatibel:** Ausgabe ist `.tar.zst` mit `dump.sql` und `filestore/`, wie bei Odoos eigenen Backups.
- **Fallback:** Ist `zstd` nicht installiert, Verschlüsselung aktiv oder der Filestore-Host-Pfad
  nicht auflösbar, fällt der Lauf automatisch auf den klassischen Staging-Pfad zurück.
- **Disk-Preflight:** Vor jedem Voll-Backup wird geprüft, ob Temp- und Ziel-Mount genug Platz
  haben; reicht es nicht, bricht der Lauf **sauber** mit klarer Meldung ab (statt halb).
- **Kompressionsgrad:** Filestores sind meist bereits komprimierte Medien — `level: 3`
  liefert beim Streaming praktisch dieselbe Größe wie 9, aber deutlich schneller.

### Kompressionskonfiguration

Die Kompression kann im `defaults`-Bereich konfiguriert werden:

```yaml
defaults:
  compression:
    format: "7z"     # Kompressionsformat: 7z, zip, gzip, zstd
    level: 5         # Kompressionsgrad (0-9, Standard: 5)
```

#### Unterstützte Kompressionsformate

- **7z**: Beste Kompression
  - Verschlüsselung erfolgt wie bei allen Formaten per **GPG** (`gpg --symmetric --cipher-algo AES256`) nach der Archiv-Erstellung
  - Verschlüsselte Backups erhalten die Endung `.7z.gpg`; die Passphrase wird nie in der Prozessliste sichtbar
  - Fallback auf 7z-interne AES-Verschlüsselung (Datei endet auf `.7z`), wenn `gnupg` nicht installiert ist — dabei ist das Passwort in der Prozessliste sichtbar; eine Warnung wird ausgegeben
  - Benötigt neuere 7-Zip-Version mit dem 7zz-Befehl
  - **Wichtig**: Das alte 7z-Kommando wird nicht mehr unterstützt

- **zip**: Standard-ZIP-Format
  - Bessere Kompatibilität mit anderen Systemen
  - **Keine Verschlüsselung**

- **gzip**: tar.gz Format
  - Gute Kompatibilität
  - **Keine Verschlüsselung**

- **zstd**: tar.zst Format
  - Moderne, schnelle Kompression mit gutem Verhältnis
  - **Keine Verschlüsselung**

#### Kompressionsgrad

Der Kompressionsgrad kann eingestellt werden:
- Wertebereich: 0-9
  - 0: Keine Kompression (nur Archivierung)
  - 1-2: Schnelle Kompression
  - 3-6: Ausgewogene Kompression
  - 5: Standard
  - 7-9: Beste Kompression (langsamer)

## Dateistruktur und Speicherorte

### 1. Hauptbackup-Verzeichnis

Standardmäßig werden alle Backups im Verzeichnis `/opt/backups` gespeichert, sofern nicht anders konfiguriert:

```
/opt/backups/
├── docker/         # Odoo-Datenbank-Backups
├── nginx/          # Nginx-Konfigurationen
├── letsencrypt/    # Let's Encrypt-Zertifikate
└── docker-builds/  # Docker Build Konfigurationen
```

### 2. Datenbankbackups

Datenbankbackups befinden sich im Unterverzeichnis `docker` und enthalten die folgenden Elemente:

**Dateinamensformat:** (abhängig vom Kompressionsformat)
- 7z: `{db_name}_{container}_dockerbackup_{timestamp}.7z`
- GPG-verschlüsselt (jedes Format, ab v4.11.0): Endung + `.gpg`, z.B. `….7z.gpg`, `….tar.zst.gpg`, `….sql.zst.gpg`
- ZIP: `{db_name}_{container}_dockerbackup_{timestamp}.zip`
- GZIP: `{db_name}_{container}_dockerbackup_{timestamp}.tar.gz`
- ZSTD: `{db_name}_{container}_dockerbackup_{timestamp}.tar.zst`

**Interne Struktur des Archivs:**
```
/
├── dump.sql       # SQL-Dump der Datenbank
└── {db_name}/     # Filestore-Dateien, direkt mit Datenbanknamen beginnend
    ├── file1
    ├── file2
    └── ...
```

### 3. FastReport-Backups

FastReport-Backups werden separat erstellt und im gleichen `docker`-Verzeichnis wie die Datenbankbackups gespeichert:

**Dateinamensformat:** (abhängig vom Kompressionsformat)
- 7z: `{db_name}_FastReport_{timestamp}.7z`
- GPG-verschlüsselt (jedes Format, ab v4.11.0): Endung + `.gpg`
- ZIP: `{db_name}_FastReport_{timestamp}.zip`
- GZIP: `{db_name}_FastReport_{timestamp}.tar.gz`
- ZSTD: `{db_name}_FastReport_{timestamp}.tar.zst`

**Interne Struktur des Archivs:**
```
/
└── {Original FastReport Verzeichnisstruktur}
```

**Fehlender FastReport-Pfad (seit v4.9.0):** Existiert `fast_report.path` einer
Datenbank nicht oder ist `fast_report.enabled: true` ohne `path` gesetzt, wird
nur das FastReport-Backup dieser einen Datenbank übersprungen (`WARNING:
Fast-report path … does not exist — FastReport part of <db_name> skipped`).
SQL-Dump und Filestore dieser Datenbank sowie alle anderen konfigurierten
Datenbanken laufen unverändert weiter — der Lauf bricht dafür nicht mehr ab.
Andere Pfadprobleme (z. B. ein nicht nutzbarer `backup_path`/`temp_path`, oder
ein fehlender `source_path` bei einem Service wie `nginx`) brechen einen
nicht-interaktiven Lauf weiterhin ab wie bisher.

### 4. Service-Backups

Service-Backups werden in ihren eigenen Unterverzeichnissen gespeichert, mit dem jeweiligen Kompressionsformat als Dateierweiterung.

**Nginx:**
- Dateipfad: `/opt/backups/nginx/nginx_{timestamp}.[7z|zip|tar.gz|tar.zst]`
- Enthält: Komplette Nginx-Konfiguration

**Let's Encrypt:**
- Dateipfad: `/opt/backups/letsencrypt/letsencrypt_{timestamp}.[7z|zip|tar.gz|tar.zst]`
- Enthält: Let's Encrypt-Zertifikate und -Konfiguration

**Docker-Builds:**
- Dateipfad: `/opt/backups/docker-builds/docker-builds_{timestamp}.[7z|zip|tar.gz|tar.zst]`
- Enthält: Docker-Build-Konfigurationen und Dockerfiles

## Verschlüsselung

Die Verschlüsselung ist optional und kann über eine `.env`-Datei aktiviert werden:

1. Erstellen Sie eine `.env`-Datei im selben Verzeichnis wie das Skript:
   ```
   BACKUP_ENCRYPTION_ENABLED=true
   BACKUP_PASSWORD=IhrSicheresPasswort
   ```

2. **Ab v4.11.0 wird jedes Format verschlüsselt.** GPG verschlüsselt das fertige Archiv, das
   konfigurierte Format bleibt erhalten (`<archiv>.gpg`). Bis v4.10.0 wurde die Verschlüsselung
   bei zip, gzip und zstd stillschweigend ignoriert — solche Backups liegen unverschlüsselt vor.
   Ohne `gnupg` kann nur 7z noch verschlüsseln (7z-internes AES, s. u.); andere Formate werden
   dann mit deutlicher Warnung unverschlüsselt geschrieben.

3. **Verschlüsselungsverfahren (ab v4.6.0):**
   - **Primär (empfohlen):** GPG-Verschlüsselung nach der Archiv-Erstellung (`gpg --symmetric --cipher-algo AES256`).
     Die Passphrase wird sicher via File-Descriptor übergeben — nie in der Prozessliste sichtbar.
     Ausgabedatei: `<archiv>.gpg` (z.B. `.7z.gpg`, `.tar.zst.gpg`). Voraussetzung: `gnupg` installiert (`sudo apt-get install gnupg`).
   - **Fallback:** Wenn `gnupg` nicht installiert ist, wird 7z-interne AES-Verschlüsselung verwendet
     (`7zz ... -p...`). Das Passwort ist dabei in der Prozessliste sichtbar (`ps aux`). Es wird eine
     deutliche Warnung ausgegeben. Ausgabedatei: `<name>.7z`.

## Backup-Prozess

1. Datenbankbackup:
   - SQL-Dump wird aus dem SQL-Container extrahiert
   - Filestore wird aus dem Odoo-Container extrahiert
   - Beide werden in ein Archiv mit dem konfigurierten Format komprimiert

2. FastReport-Backup:
   - Separat vom Datenbankbackup erstellt
   - Direkt vom Host-Dateisystem komprimiert

3. Service-Backups:
   - Nginx, Let's Encrypt, Docker-Builds werden separat gesichert
   - Direkt vom Host-Dateisystem komprimiert

4. Remote-Synchronisation:
   - Optional über rsync-Kommandos konfigurierbar
   - Nach Abschluss aller Backups ausgeführt

## Extraktion von Backups

Je nach verwendetem Kompressionsformat gibt es verschiedene Möglichkeiten, Backups zu extrahieren:

### Vorschau der Inhalte

Bevor Sie ein Backup extrahieren, können Sie den Inhalt anzeigen:

#### 7z-Format (.7z)
```bash
# Mit relativem Pfad
7zz l pfad/zur/backup.7z

# Mit absolutem Pfad
7zz l /opt/backups/docker/datenbank_container_dockerbackup_timestamp.7z
```

#### GPG-verschlüsseltes 7z-Format (.7z.gpg) — seit v4.6.0 empfohlen
```bash
# Erst entschlüsseln, dann Inhalt anzeigen
gpg -d pfad/zur/backup.7z.gpg > /tmp/backup.7z
7zz l /tmp/backup.7z
```

#### GPG-verschlüsseltes zstd-Archiv (.tar.zst.gpg / .sql.zst.gpg) — ab v4.11.0
```bash
gpg -d pfad/zur/backup.tar.zst.gpg | zstd -dc | tar -tvf -
gpg -d pfad/zur/backup.sql.zst.gpg | zstd -dc > /tmp/dump.sql
```

#### 7z-Format mit 7z-interner Verschlüsselung (Fallback, .7z)
```bash
# Mit Passwort (falls mit 7z-internem AES verschlüsselt — Fallback wenn gnupg fehlt)
7zz l -p"IhrPasswort" pfad/zur/backup.7z
```

#### ZIP-Format (.zip)
```bash
# Mit relativem Pfad
unzip -l pfad/zur/backup.zip

# Mit absolutem Pfad
unzip -l /opt/backups/docker/datenbank_container_dockerbackup_timestamp.zip
```

#### GZIP-Format (.tar.gz)
```bash
# Mit relativem Pfad
tar -tvf pfad/zur/backup.tar.gz

# Mit absolutem Pfad
tar -tvf /opt/backups/docker/datenbank_container_dockerbackup_timestamp.tar.gz
```

#### ZSTD-Format (.tar.zst)
```bash
# Mit relativem Pfad
zstd -l pfad/zur/backup.tar.zst
tar -tvf <(zstd -dc pfad/zur/backup.tar.zst)

# Mit absolutem Pfad
zstd -l /opt/backups/docker/datenbank_container_dockerbackup_timestamp.tar.zst
tar -tvf <(zstd -dc /opt/backups/docker/datenbank_container_dockerbackup_timestamp.tar.zst)
```

### Extraktion der Backups

So extrahieren Sie die Backups in einen Zielordner:

#### 7z-Format (.7z)
```bash
# Mit relativem Pfad
7zz x pfad/zur/backup.7z -ozielordner

# Mit absolutem Pfad
7zz x /opt/backups/docker/datenbank_container_dockerbackup_timestamp.7z -o/pfad/zum/zielordner
```

#### GPG-verschlüsseltes 7z-Format (.7z.gpg) — seit v4.6.0 empfohlen
```bash
# Schritt 0: GPG-Entschlüsselung (Passphrase wird interaktiv abgefragt)
gpg -d pfad/zur/backup.7z.gpg > /tmp/backup_decrypted.7z

# Schritt 1: Extraktion (KEIN -p nötig — 7z-Archiv ist unverschlüsselt)
7zz x /tmp/backup_decrypted.7z -ozielordner
```

#### 7z-Format mit 7z-interner Verschlüsselung (Fallback, .7z)
```bash
# Mit Passwort (nur bei altem Fallback-Verhalten ohne gnupg)
7zz x pfad/zur/backup.7z -ozielordner -p"IhrPasswort"
```

#### ZIP-Format (.zip)
```bash
# Mit relativem Pfad
unzip pfad/zur/backup.zip -d zielordner

# Mit absolutem Pfad
unzip /opt/backups/docker/datenbank_container_dockerbackup_timestamp.zip -d /pfad/zum/zielordner
```

#### GZIP-Format (.tar.gz)
```bash
# Mit relativem Pfad
mkdir -p zielordner
tar -xzf pfad/zur/backup.tar.gz -C zielordner

# Mit absolutem Pfad
mkdir -p /pfad/zum/zielordner
tar -xzf /opt/backups/docker/datenbank_container_dockerbackup_timestamp.tar.gz -C /pfad/zum/zielordner
```

#### ZSTD-Format (.tar.zst)
```bash
# Mit relativem Pfad
mkdir -p zielordner
tar -I zstd -xf pfad/zur/backup.tar.zst -C zielordner

# Mit absolutem Pfad
mkdir -p /pfad/zum/zielordner
tar -I zstd -xf /opt/backups/docker/datenbank_container_dockerbackup_timestamp.tar.zst -C /pfad/zum/zielordner
```

### Wiederherstellung von Odoo-Datenbank Backups

Bei der Wiederherstellung einer Odoo-Datenbank müssen Sie beachten:

1. Extraktion des Backups in einen temporären Ordner
2. Wiederherstellung des SQL-Dumps
3. Kopieren des Filestore zum korrekten Zielort

Beispiel (für GPG-verschlüsseltes 7z-Format — empfohlener Weg seit v4.6.0):
```bash
# 0. GPG-Entschlüsselung (nur bei Dateien auf .gpg)
gpg -d /opt/backups/docker/datenbank_container_dockerbackup_timestamp.7z.gpg \
    > /tmp/backup_decrypted.7z

# 1. Backup extrahieren (KEIN -p — Archiv ist nach GPG-Decrypt unverschlüsselt)
mkdir -p /tmp/odoo_restore
7zz x /tmp/backup_decrypted.7z -o/tmp/odoo_restore

# 2. SQL-Dump wiederherstellen
docker exec -i container_name psql -U db_user -d datenbank_name < /tmp/odoo_restore/dump.sql

# 3. Filestore wiederherstellen
docker cp /tmp/odoo_restore/datenbank_name container_name:/opt/odoo/data/filestore/

# 4. Aufräumen
rm -f /tmp/backup_decrypted.7z
rm -rf /tmp/odoo_restore
```

> **Hinweis:** `restore-zip.sh` ist seit 29.09.2026 nicht mehr Teil des Repositorys; die
> Wiederherstellung wird neu aufgesetzt. Bis dahin gelten die Schritte oben.

## Aufräumen alter Backups

- Jeder Backup-Typ kann eine eigene Aufbewahrungsfrist haben (in Tagen)
- Nach Ablauf dieser Frist werden Dateien im entsprechenden Backup-Verzeichnis nach dem jeweiligen Präfix (Datenbankname oder Service-Name) gelöscht
- Die Aufbewahrungsfrist wird für jeden Service und jede Datenbank separat eingestellt
- Achten Sie darauf, keine anderen wichtigen Dateien in den Backup-Verzeichnissen zu speichern, die den gleichen Präfix haben

## Ausführung und Automatisierung

### Kommandozeilenparameter

Das Skript unterstützt folgende Kommandozeilenparameter:

- `--sql-only`: Erzwingt den SQL-Dump-Only-Modus für alle Datenbanken, unabhängig von der Einstellung in der YAML-Datei
- `--only-db NAME` (seit 4.14.0, wiederholbar): Sichert nur die genannten Datenbanken. Dienste, Off-Site-Sync und die Bereinigung alter Archive entfallen in diesem Lauf. Ein unbekannter Name wird abgelehnt, bevor irgendetwas beginnt. Kombinierbar mit `--sql-only` — so sichert `pgup` eine Datenbank vor dem Update
- `--validate`: Prüft nur die Konfiguration (über `ownerp_validate.py`) und beendet sich dann

Diese Option ist besonders nützlich, wenn das Skript per Cron zu unterschiedlichen Zeiten mit unterschiedlichen Backup-Strategien ausgeführt werden soll:

```bash
# Vollständiges Backup (SQL + Filestore)
/pfad/zu/container2backup.py

# Nur SQL-Dump (schneller, spart Speicherplatz)
/pfad/zu/container2backup.py --sql-only

# Nur eine Datenbank, nur SQL (z. B. vor einem Eingriff)
/pfad/zu/container2backup.py --sql-only --only-db live_db
```

### Automatisierung mit Cron

**Empfohlen:** Nutzen Sie das Helfer-Skript `setup-maintenance-cron.sh`. Es installiert die
Wartungs-Jobs deklarativ als `/etc/cron.d/myodoo-maintenance` (versioniert im Repo) plus eine
passende logrotate-Konfiguration — idempotent und sauber wieder entfernbar.

```bash
# Backup (02:00 + 14:00), Cert-Erneuerung und DSGVO-Weblog-Bereinigung einrichten
sudo /root/setup-maintenance-cron.sh

# Wieder entfernen
sudo /root/setup-maintenance-cron.sh --remove
```

Den installierten Zeitplan zeigt `docron` (`ownerp_cron.py`) an — wann die Jobs laufen und wann
sie zuletzt liefen — und bearbeitet ihn gezielt über `--set <job> --schedule '…'` sowie
`--enable`/`--disable`, ohne die Cron-Datei von Hand anzufassen.

**Server ohne Backups:** Auf einem Host, der absichtlich nie `dobk` läuft (z. B. ein
Entwickler-Terminalserver), schaltet `docron` beide Backup-Einträge mit einem Aufruf ab —
der Job läuft zweimal täglich, `--disable` schaltet beide Cron-Zeilen zugleich:

```bash
docron --disable container2backup
```

`server-readiness.py` (`chk`/`dostat`) liest das und zeigt `[MUTED] … cron job disabled on
this host` statt eines dauerhaften `FAIL`, ohne den Exit-Code zu beeinflussen. Wieder
einschalten mit `docron --enable container2backup`. Details (inkl. der
gleichen Regelung für `odoo_build_cache.py` auf Servern ohne doup-verwaltete Instanzen):
[docs/usage/06-maintenance.md](../docs/usage/06-maintenance.md).

Der installierte Job (seit 4.15.0: nachts voll, mittags nur die Datenbanken) sieht so aus:

```cron
# /etc/cron.d/myodoo-maintenance — von setup-maintenance-cron.sh verwaltet
0 2  * * * root /root/container2backup.py </dev/null >> /var/log/container2backup.log 2>&1
0 14 * * * root /root/container2backup.py --sql-only </dev/null >> /var/log/container2backup.log 2>&1
```

Wichtig zur Umleitung:

- `>> datei 2>&1` hängt **stdout UND stderr** an die Logdatei an. So landen auch Fehler
  (Tracebacks) im Log — anders als bei `| tee datei`, das stderr verwirft.
- `</dev/null` gibt dem Skript einen leeren stdin. container2backup.py erkennt einen
  fehlenden TTY und bricht bei echten Pfadproblemen (z. B. `backup_path` nicht nutzbar,
  Service-`source_path` fehlt) sauber ab, statt an einer Rückfrage zu hängen. Ein
  fehlender FastReport-Pfad allein bricht seit v4.9.0 nicht mehr ab, siehe oben.
- Die Logdateien werden über `/etc/logrotate.d/myodoo-maintenance` wöchentlich rotiert.

Wer lieber eine benutzergebundene Crontab pflegt (`crontab -e`), sollte dieselbe Umleitung
verwenden (`>> … 2>&1`, `</dev/null`) — nicht `| tee`.

**Alt-Einträge in der User-Crontab:** Wer das Skript auf einem Server mit existierenden
Crontab-Einträgen für `container2backup.py`, `ssl-renew.sh`, `cleanup-weblogs.py` oder
`nginx-cert-guard.py` ausführt, bekommt nach der Installation eine Warnung mit den
betroffenen Zeilen — diese würden parallel zum cron.d-Job laufen (z. B. Backup doppelt).
Das Skript editiert die User-Crontab **nie automatisch** (sie kann unverwandte Einträge
enthalten); entfernen lassen sich die Doppler mit `sudo crontab -e -u root`.

---

<a id="english-version"></a>
# English Version

## Overview

This backup system secures Odoo databases, Docker containers, and additional services in compressed archives. It was designed to create complete backups of Odoo installations running in Docker containers.

### Main Features

- Backup of multiple Odoo databases (SQL dump + filestore)
- Backup of FastReport files per database
- Backup of additional services (Nginx, Let's Encrypt, Docker builds)
- Various compression formats with adjustable compression level
- Optional AES-256 encryption via GPG, for every format (since v4.11.0)
- Automatic management of old backups
- Configuration via YAML file

## Installation

1. Install the required packages:
   ```bash
   sudo apt-get install 7zip zstd gnupg
   sudo apt-get install python3-dotenv python3-yaml
   ```
   > **Note:** `gnupg` is required for the recommended GPG encryption (see below).
   > `python3-dotenv`/`python3-yaml` are the PEP-668-compliant packages (no `pip3` in externally-managed environments).

2. Copy the script to a directory of your choice (e.g., `/opt/scripts/`).

## Configuration

Configuration is done via the YAML file `container2backup.yaml` in the user's home directory.

### Example Configuration:

```yaml
# Backup configuration for Odoo databases
defaults:
  retention_days: 14
  db_user: ownerp
  backup_path: /opt/backups
  compression:
    format: "7z"     # Compression format: 7z, zip, gzip, zstd
    level: 5         # Compression level (0-9, default: 5)
  min_free_percent: 10   # free-space reserve (since v4.12.0): max(percent, GB) must stay free
  min_free_gb: 5         # both 0 = no check

services:
  nginx:
    enabled: true
    source_path: /etc/nginx
    backup_path: nginx
    retention_days: 14

  letsencrypt:
    enabled: true
    source_path: /etc/letsencrypt
    backup_path: letsencrypt
    retention_days: 14

  docker_builds:
    enabled: true
    source_path: $HOME/docker-builds
    backup_path: docker-builds
    retention_days: 14
    exclude:             # since v4.12.0; default for docker_builds: ["*/zips"]
      - "*/zips"         # release archives (hardlinks from the build cache), regenerable

databases:
  - name: live_db
    sql_container: live-db
    data_container: live-odoo
    retention_days: 5
    only_sql_dump: false  # Optional: Back up SQL dump and filestore (default behavior)
    fast_report:
      enabled: true
      path: /opt/fast-report/live

  - name: test_db
    sql_container: test-db
    data_container: test-odoo
    retention_days: 5
    only_sql_dump: true   # Only back up SQL dump, skip filestore
    fast_report:
      enabled: true
      path: /opt/fast-report/test

rsync:
  enabled: true
  commands:
    - "rsync -avz /opt/backups/docker/ user@remote-server:/backup/docker/"
```
> **Security note (since v4.6.0):** rsync commands from the YAML are executed without a shell.
> Only commands starting with the `rsync` binary are accepted — all others are skipped with a
> SECURITY warning.

> **Free-space reserve, `exclude:` and lock (since v4.12.0):**
> - `exclude:` is a list of glob patterns relative to `source_path` (a pattern without `/` matches
>   at any depth); `docker_builds` defaults to `["*/zips"]`, `exclude: []` switches that off, an
>   explicit list replaces the default. Works in 7z, zip, gzip and zstd.
> - `defaults.min_free_percent` (10) and `defaults.min_free_gb` (5): before every database and
>   service backup the larger value must stay free. Otherwise: ERROR, item failed, old archives
>   kept, exit 1. Both `0` = off.
> - An exclusive lock (`/run/lock/container2backup.lock`, fallback `temp_path`) makes a second run
>   exit 1 without writing anything. A failed service backup skips that service's retention and
>   makes the run exit 1.

> **RAM disk as staging area (since v4.13.0):** Debian 13 mounts `/tmp` as `tmpfs` in memory
> (half the RAM). With no `temp_path` set and `/tmp` on a RAM disk, staging moves to `/var/tmp`.
> On a RAM disk only `min_free_percent` applies, not `min_free_gb` — otherwise a 3.8 GiB RAM disk
> refuses every backup. Never put `temp_path` below `backup_path`: rsync would upload it.

### Configuration for SQL Dump Only Backups

Each database can be configured with the `only_sql_dump` option:

- `only_sql_dump: false` (default): Backs up both SQL dump and filestore
- `only_sql_dump: true`: Backs up only the SQL dump, skips the filestore

For SQL-only backups, the filename is appended with `_sql_only` to indicate the content:
- Example: `database_container_dockerbackup_2025-04-09_16-34-50_sql_only.7z`

This option is particularly useful for:
- Databases with very large filestores where regular backup of just the database is sufficient
- Temporary copies where the filestore is not needed
- Situations where more frequent SQL dumps but less frequent full backups are desired

### Compression Configuration

Compression can be configured in the `defaults` section:

```yaml
defaults:
  compression:
    format: "7z"     # Compression format: 7z, zip, gzip, zstd
    level: 5         # Compression level (0-9, default: 5)
```

#### Supported Compression Formats

- **7z**: Best compression
  - Encryption uses **GPG** (`gpg --symmetric --cipher-algo AES256`) applied after archiving, as for every format
  - Encrypted backups get the extension `.7z.gpg`; the passphrase is never visible in the process list
  - Falls back to 7z-internal AES encryption (file ends in `.7z`) when `gnupg` is not installed — passphrase is then visible in the process list; a warning is printed
  - Requires newer 7-Zip version with the 7zz command
  - **Important**: The old 7z command is no longer supported

- **zip**: Standard ZIP format
  - Better compatibility with other systems
  - **No encryption**

- **gzip**: tar.gz format
  - Good compatibility
  - **No encryption**

- **zstd**: tar.zst format
  - Modern, fast compression with good ratio
  - **No encryption**

#### Compression Level

The compression level can be adjusted:
- Range: 0-9
  - 0: No compression (archiving only)
  - 1-2: Fast compression
  - 3-6: Balanced compression
  - 5: Default
  - 7-9: Best compression (slower)

## File Structure and Storage Locations

### 1. Main Backup Directory

By default, all backups are stored in the `/opt/backups` directory, unless configured otherwise:

```
/opt/backups/
├── docker/         # Odoo database backups
├── nginx/          # Nginx configurations
├── letsencrypt/    # Let's Encrypt certificates
└── docker-builds/  # Docker build configurations
```

### 2. Database Backups

Database backups are located in the `docker` subdirectory and contain the following elements:

**Filename format:** (depends on compression format)
- 7z: `{db_name}_{container}_dockerbackup_{timestamp}.7z`
- GPG-encrypted (every format, since v4.11.0): extension + `.gpg`, e.g. `….7z.gpg`, `….tar.zst.gpg`, `….sql.zst.gpg`
- ZIP: `{db_name}_{container}_dockerbackup_{timestamp}.zip`
- GZIP: `{db_name}_{container}_dockerbackup_{timestamp}.tar.gz`
- ZSTD: `{db_name}_{container}_dockerbackup_{timestamp}.tar.zst`

**Internal structure of the archive:**
```
/
├── dump.sql       # SQL dump of the database
└── {db_name}/     # Filestore files, starting directly with the database name
    ├── file1
    ├── file2
    └── ...
```

### 3. FastReport Backups

FastReport backups are created separately and stored in the same `docker` directory as the database backups:

**Filename format:** (depends on compression format)
- 7z: `{db_name}_FastReport_{timestamp}.7z`
- GPG-encrypted (every format, since v4.11.0): extension + `.gpg`
- ZIP: `{db_name}_FastReport_{timestamp}.zip`
- GZIP: `{db_name}_FastReport_{timestamp}.tar.gz`
- ZSTD: `{db_name}_FastReport_{timestamp}.tar.zst`

**Internal structure of the archive:**
```
/
└── {Original FastReport directory structure}
```

**Missing FastReport path (since v4.9.0):** if a database's `fast_report.path`
does not exist, or `fast_report.enabled: true` is set with no `path` at all,
only that one database's FastReport backup is skipped (`WARNING: Fast-report
path … does not exist — FastReport part of <db_name> skipped`). Its SQL dump
and filestore, and every other configured database, still run unchanged — the
run no longer aborts over this. Other path issues (an unusable
`backup_path`/`temp_path`, or a service like `nginx` with no `source_path`)
still abort a non-interactive run exactly as before.

### 4. Service Backups

Service backups are stored in their own subdirectories, with the respective compression format as file extension.

**Nginx:**
- File path: `/opt/backups/nginx/nginx_{timestamp}.[7z|zip|tar.gz|tar.zst]`
- Contains: Complete Nginx configuration

**Let's Encrypt:**
- File path: `/opt/backups/letsencrypt/letsencrypt_{timestamp}.[7z|zip|tar.gz|tar.zst]`
- Contains: Let's Encrypt certificates and configuration

**Docker Builds:**
- File path: `/opt/backups/docker-builds/docker-builds_{timestamp}.[7z|zip|tar.gz|tar.zst]`
- Contains: Docker build configurations and Dockerfiles

## Encryption

Encryption is optional and can be activated via a `.env` file:

1. Create a `.env` file in the same directory as the script:
   ```
   BACKUP_ENCRYPTION_ENABLED=true
   BACKUP_PASSWORD=YourSecurePassword
   ```

2. **Since v4.11.0 every format is encrypted.** GPG encrypts the finished archive and the
   configured format is kept (`<archive>.gpg`). Up to v4.10.0 encryption was silently ignored for
   zip, gzip and zstd - those backups are unencrypted. Without `gnupg` only 7z can still encrypt
   (7z-internal AES, see below); other formats are then written unencrypted with a clear warning.

3. **Encryption method (since v4.6.0):**
   - **Primary (recommended):** GPG encryption after archiving (`gpg --symmetric --cipher-algo AES256`).
     The passphrase is passed securely via file descriptor — never visible in the process list.
     Output file: `<archive>.gpg` (e.g. `.7z.gpg`, `.tar.zst.gpg`). Requires: `gnupg` installed (`sudo apt-get install gnupg`).
   - **Fallback:** If `gnupg` is not installed, 7z-internal AES encryption is used
     (`7zz ... -p...`). The passphrase is then visible in the process list (`ps aux`). A clear
     warning is printed. Output file: `<name>.7z`.

## Backup Process

1. Database backup:
   - SQL dump is extracted from the SQL container
   - Filestore is extracted from the Odoo container
   - Both are compressed into an archive with the configured format

2. FastReport backup:
   - Created separately from the database backup
   - Compressed directly from the host file system

3. Service backups:
   - Nginx, Let's Encrypt, Docker builds are backed up separately
   - Compressed directly from the host file system

4. Remote synchronization:
   - Optionally configurable via rsync commands
   - Executed after completion of all backups

## Extracting Backups

Depending on the compression format used, there are different ways to extract backups:

### Previewing Contents

Before extracting a backup, you can preview its contents:

#### 7z Format (.7z)
```bash
# With relative path
7zz l path/to/backup.7z

# With absolute path
7zz l /opt/backups/docker/database_container_dockerbackup_timestamp.7z
```

#### GPG-encrypted 7z Format (.7z.gpg) — recommended since v4.6.0
```bash
# Decrypt first, then list contents
gpg -d path/to/backup.7z.gpg > /tmp/backup.7z
7zz l /tmp/backup.7z
```

#### 7z Format with 7z-internal encryption (fallback, .7z)
```bash
# With password (only when using legacy fallback without gnupg)
7zz l -p"YourPassword" path/to/backup.7z
```

#### ZIP Format (.zip)
```bash
# With relative path
unzip -l path/to/backup.zip

# With absolute path
unzip -l /opt/backups/docker/database_container_dockerbackup_timestamp.zip
```

#### GZIP Format (.tar.gz)
```bash
# With relative path
tar -tvf path/to/backup.tar.gz

# With absolute path
tar -tvf /opt/backups/docker/database_container_dockerbackup_timestamp.tar.gz
```

#### ZSTD Format (.tar.zst)
```bash
# With relative path
zstd -l path/to/backup.tar.zst
tar -tvf <(zstd -dc path/to/backup.tar.zst)

# With absolute path
zstd -l /opt/backups/docker/database_container_dockerbackup_timestamp.tar.zst
tar -tvf <(zstd -dc /opt/backups/docker/database_container_dockerbackup_timestamp.tar.zst)
```

### Extracting Backups

To extract backups to a target directory:

#### 7z Format (.7z)
```bash
# With relative path
7zz x path/to/backup.7z -otarget_directory

# With absolute path
7zz x /opt/backups/docker/database_container_dockerbackup_timestamp.7z -o/path/to/target_directory
```

#### GPG-encrypted 7z Format (.7z.gpg) — recommended since v4.6.0
```bash
# Step 0: GPG decryption (passphrase prompted interactively)
gpg -d path/to/backup.7z.gpg > /tmp/backup_decrypted.7z

# Step 1: Extract (NO -p needed — the 7z archive is unencrypted after GPG decrypt)
7zz x /tmp/backup_decrypted.7z -otarget_directory
```

#### 7z Format with 7z-internal encryption (fallback, .7z)
```bash
# With password (only when using legacy fallback without gnupg)
7zz x path/to/backup.7z -otarget_directory -p"YourPassword"
```

#### ZIP Format (.zip)
```bash
# With relative path
unzip path/to/backup.zip -d target_directory

# With absolute path
unzip /opt/backups/docker/database_container_dockerbackup_timestamp.zip -d /path/to/target_directory
```

#### GZIP Format (.tar.gz)
```bash
# With relative path
mkdir -p target_directory
tar -xzf path/to/backup.tar.gz -C target_directory

# With absolute path
mkdir -p /path/to/target_directory
tar -xzf /opt/backups/docker/database_container_dockerbackup_timestamp.tar.gz -C /path/to/target_directory
```

#### ZSTD Format (.tar.zst)
```bash
# With relative path
mkdir -p target_directory
tar -I zstd -xf path/to/backup.tar.zst -C target_directory

# With absolute path
mkdir -p /path/to/target_directory
tar -I zstd -xf /opt/backups/docker/database_container_dockerbackup_timestamp.tar.zst -C /path/to/target_directory
```

### Restoring Odoo Database Backups

When restoring an Odoo database backup, you need to:

1. Extract the backup to a temporary directory
2. Restore the SQL dump
3. Copy the filestore to the correct location

Example (for GPG-encrypted 7z format — recommended since v4.6.0):
```bash
# 0. GPG decryption (only for files ending in .gpg)
gpg -d /opt/backups/docker/database_container_dockerbackup_timestamp.7z.gpg \
    > /tmp/backup_decrypted.7z

# 1. Extract backup (NO -p — archive is unencrypted after GPG decrypt)
mkdir -p /tmp/odoo_restore
7zz x /tmp/backup_decrypted.7z -o/tmp/odoo_restore

# 2. Restore SQL dump
docker exec -i container_name psql -U db_user -d database_name < /tmp/odoo_restore/dump.sql

# 3. Restore filestore
docker cp /tmp/odoo_restore/database_name container_name:/opt/odoo/data/filestore/

# 4. Clean up
rm -f /tmp/backup_decrypted.7z
rm -rf /tmp/odoo_restore
```

> **Note:** `restore-zip.sh` has not been part of the repository since 29.09.2026; the restore
> is being redone. Until then, follow the steps above.

## Cleaning up Old Backups

- Each backup type can have its own retention period (in days)
- After this period, files in the corresponding backup directory are deleted according to their prefix (database name or service name)
- The retention period is set separately for each service and database
- Be careful not to store other important files in the backup directories that have the same prefix

## Execution and Automation

### Command Line Parameters

The script supports the following command line parameters:

- `--sql-only`: Forces SQL dump only mode for all databases, regardless of the settings in the YAML file
- `--only-db NAME` (since 4.14.0, repeatable): Backs up only the named databases. Services, off-site sync and the cleanup of old archives are skipped in that run. An unknown name is refused before anything starts. Combines with `--sql-only` — that is how `pgup` backs up a database before an update
- `--validate`: Only validates the configuration (via `ownerp_validate.py`), then exits

This option is particularly useful when the script is executed by cron at different times with different backup strategies:

```bash
# Full backup (SQL + filestore)
/path/to/container2backup.py

# SQL dump only (faster, saves disk space)
/path/to/container2backup.py --sql-only

# One database only, SQL only (e.g. before an intervention)
/path/to/container2backup.py --sql-only --only-db live_db
```

### Automation with Cron

**Recommended:** use the helper script `setup-maintenance-cron.sh`. It installs the
maintenance jobs declaratively as `/etc/cron.d/myodoo-maintenance` (versioned in the repo)
plus a matching logrotate config — idempotent and cleanly removable.

```bash
# Install backup (02:00 + 14:00), cert renewal and DSGVO weblog cleanup
sudo /root/setup-maintenance-cron.sh

# Uninstall
sudo /root/setup-maintenance-cron.sh --remove
```

`docron` (`ownerp_cron.py`) shows the installed schedule — when the jobs run and when they
last ran — and edits it selectively via `--set <job> --schedule '…'` plus `--enable`/`--disable`,
without touching the cron file by hand.

**Server without backups:** on a host that deliberately never runs `dobk` (e.g. a developers'
terminal server), `docron` switches off both backup entries in one call — the job runs twice
a day, and `--disable` switches both cron lines at once:

```bash
docron --disable container2backup
```

`server-readiness.py` (`chk`/`dostat`) reads that and shows `[MUTED] … cron job disabled on
this host` instead of a permanent `FAIL`, without affecting the exit code. Switch it back on
with `docron --enable container2backup`. Details (including the same rule for
`odoo_build_cache.py` on hosts with no doup-managed instances):
[docs/usage/06-maintenance.md](../docs/usage/06-maintenance.md).

The installed job (since 4.15.0: full at night, databases only at noon) looks like this:

```cron
# /etc/cron.d/myodoo-maintenance — managed by setup-maintenance-cron.sh
0 2  * * * root /root/container2backup.py </dev/null >> /var/log/container2backup.log 2>&1
0 14 * * * root /root/container2backup.py --sql-only </dev/null >> /var/log/container2backup.log 2>&1
```

Notes on redirection:

- `>> file 2>&1` appends **both stdout AND stderr** to the log, so failures (tracebacks)
  actually land in the log — unlike `| tee file`, which drops stderr.
- `</dev/null` gives the script an empty stdin. container2backup.py detects the missing TTY
  and aborts cleanly on a genuine path issue (e.g. an unusable `backup_path`, or a service
  with no `source_path`) instead of hanging on a confirmation prompt. A missing FastReport
  path alone no longer aborts the run since v4.9.0, see above.
- The log files are rotated weekly via `/etc/logrotate.d/myodoo-maintenance`.

If you prefer a per-user crontab (`crontab -e`), use the same redirection
(`>> … 2>&1`, `</dev/null`) — not `| tee`.

**Legacy entries in the user crontab:** when run on a server that already had crontab
entries for `container2backup.py`, `ssl-renew.sh`, `cleanup-weblogs.py`, or
`nginx-cert-guard.py`, the installer prints a warning listing the offending lines —
those would run alongside the cron.d job (e.g. duplicate backups). The script **never
edits the user crontab automatically** (it may contain unrelated operator entries);
remove the duplicates with `sudo crontab -e -u root`.



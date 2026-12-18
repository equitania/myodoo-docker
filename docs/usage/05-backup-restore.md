# Backup und Restore / Backup and Restore

Teil der [Server-Installationsanleitung](../INSTALLATION_GUIDE.md) · Part of the [server installation guide](../INSTALLATION_GUIDE.md)

[🇩🇪 Deutsch](#deutsch) | [🇬🇧 English](#english)

---

<a id="deutsch"></a>
# Backup und Restore

<a id="de-11-schritt-9-backups-einrichten-edbkdobk"></a>
## Schritt 9: Backups einrichten (edbk/dobk)

`container2backup.py` sichert SQL-Dump + Filestore je Datenbank sowie
Service-Verzeichnisse (nginx, letsencrypt, docker-builds) — gesteuert über
`~/container2backup.yaml`:

```bash
edbk    # YAML bearbeiten
dobk    # Voll-Backup ausfuehren
dobk --sql-only                      # nur die Datenbanken, ohne Filestore
dobk --sql-only --only-db live_odoo  # nur diese Datenbank (wiederholbar)
wizbk   # Datenbank-Eintrag geführt aufnehmen oder ändern
llbk    # Backup-Verzeichnis ansehen (/opt/backups/docker)
```

`--only-db NAME` (seit 4.14.0) sichert nur die genannten Datenbanken — ohne
Dienste, ohne Off-Site-Sync und ohne Bereinigung alter Archive. Ein unbekannter
Name wird abgelehnt, bevor etwas beginnt. So sichert auch `pgup` eine Datenbank
vor dem PostgreSQL-Update.

**Zeitplan (seit 4.15.0):** Der Wartungs-Cron sichert um 02:00 alles und um
14:00 nur die Datenbanken (`--sql-only`). Die Daten haben damit einen
Wiederherstellungspunkt von 12 Stunden, die Anhänge von 24 Stunden, und auf der
Platte liegt nur noch etwa die Hälfte der Filestore-Kopien. Die Bereinigung
behält immer das neueste **vollständige** Archiv jeder Datenbank, auch bei
`retention_days` 0 oder 1. `ups` stellt bestehende Server um, solange die
14:00-Zeile unverändert ist.

Beispiel (Vorlage: `scripts/container2backup.yaml`):

```yaml
defaults:
  retention_days: 14
  db_user: ownerp
  backup_path: /opt/backups
  compression: { format: "7z", level: 5 }
  stream: false          # true = Streaming .tar.zst (grosse Filestores!)

databases:
  - name: live_odoo
    sql_container: live-db
    data_container: live-odoo
  - name: test_odoo
    sql_container: test-db
    data_container: test-odoo
    only_sql_dump: true
```

> 💡 **Erfahrungswert:** Bei großen Filestores (≫ 50 GB) `stream: true`
> setzen — das Backup läuft ohne unkomprimierte Zwischenkopie direkt in ein
> `.tar.zst`. Kompressionslevel 3 genügt (Filestore-Medien sind bereits
> komprimiert). Details, Verschlüsselung (AES-256/GPG) und Restore je Format:
> [scripts/README_BackUp.md](../../scripts/README_BackUp.md).

**Plattenplatz und Doppelläufe (container2backup 4.12.0):**

- **Platzreserve.** `defaults.min_free_percent` (10) und `defaults.min_free_gb`
  (5): vor jedem Datenbank- und Dienst-Backup muss der größere der beiden Werte
  frei bleiben. Sonst scheitert der Eintrag mit ERROR, seine alten Archive
  bleiben erhalten und der Lauf endet mit Exit `1`. Beide auf `0` schaltet die
  Prüfung ab.
- **RAM-Disk (seit 4.13.0).** Debian 13 legt `/tmp` als `tmpfs` in den
  Arbeitsspeicher. Ohne `temp_path` wird dann in `/var/tmp` zwischengespeichert,
  und auf einer RAM-Disk gilt nur `min_free_percent`. `temp_path` nie unterhalb
  von `backup_path` legen, sonst lädt rsync die Zwischendateien mit hoch.
- **`exclude:` je Dienst.** Glob-Muster relativ zu `source_path`. Für den
  Dienst `docker_builds` gilt standardmäßig `["*/zips"]` (Release-Archive,
  per Hardlink aus `/opt/odoo-build-cache`, jederzeit neu erzeugbar).
  `exclude: []` schaltet den Standard ab; eine eigene Liste ersetzt ihn.
- **Immer nur ein Lauf.** Eine exklusive Sperre (`/run/lock/container2backup.lock`)
  lässt einen zweiten Start mit Exit `1` enden, ohne etwas zu schreiben. Ein
  fehlgeschlagenes Dienst-Backup überspringt dessen Aufbewahrung und beendet
  den Lauf mit Exit `1`.
- **Reste abgebrochener Läufe (seit 4.15.0).** Zwischenverzeichnisse, die ein
  abgebrochener Lauf in `temp_path` hinterlassen hat, entfernt der nächste Lauf
  beim Start — nur unter der Sperre und nur, wenn sie älter als eine Stunde sind.
- `chk` zeigt die Prüfung **Backup growth**: Sie rechnet die Archive bei voller
  Aufbewahrung gegen den freien Platz und warnt vor verwaisten
  `*_dockerbackup_*`-Serien, die die Aufbewahrung nie löscht (z. B. nach einer
  Container-Umbenennung) — mit `ls` ansehen, erst nach Prüfung löschen.

### Konfiguration prüfen (doval)

Nach jeder manuellen Änderung an `docker2update.yaml` oder
`container2backup.yaml` lohnt sich ein kurzer Check, bevor der nächste `doup`
oder `dobk` darauf läuft:

```bash
doval                # beide Konfigurationen an ihren Standardpfaden prüfen
doval --update       # nur docker2update.yaml
doval --backup       # nur container2backup.yaml
```

`ownerp_validate.py` ist **rein lesend** — es schreibt nie in die YAML — und
prüft Pflichtfelder, Typen, Portform, doppelte Container-/Datenbanknamen und
-Ports (nur unter aktiven Einträgen) sowie unbekannte Schlüssel. Jeder Befund
nennt Datei und Zeilennummer.

**Die drei Exitcodes:**

| Exitcode | Bedeutung |
|---|---|
| `0` | keine Fehler. **Warnungen können trotzdem ausgegeben worden sein** — sie zählen für den Exitcode nicht |
| `1` | mindestens ein Fehler |
| `2` | eine Datei fehlt, ist unlesbar, nicht parsebar, oder PyYAML ist nicht installiert |

Ein Cronjob oder Wrapper-Skript, das auf `doval` aufsetzt, muss also den
Exitcode prüfen (`$status` in fish) — nicht, ob überhaupt etwas ausgegeben
wurde, denn Warnungen erscheinen auch bei Exitcode `0`.

### Eine Instanz aufnehmen, geführt (wiz)

Eine weitere Odoo-Instanz von Hand in `docker2update.yaml` einzutragen heißt:
einen bestehenden Block kopieren und zwölf Werte ändern, darunter zwei
Host-Ports, die mit nichts kollidieren dürfen. `wiz` führt stattdessen durch
die Felder:

```bash
wiz                                  # fragt: Update- oder Backup-Konfiguration
wizup                                # docker2update.yaml: 1) Instanz aufnehmen  2) Feld ändern
wizbk                                # container2backup.yaml: Datenbank aufnehmen oder ändern
```

Der Assistent liest die Konfiguration, **bevor** er etwas fragt, und schlägt
aus ihr vor — den nächsten freien Host-Port, den Build-Ordner nach dem Muster
der vorhandenen Einträge, den Image-Namen nach deren Konvention. Der Vorschlag
steht in eckigen Klammern und wird mit Enter übernommen; wo die Einträge sich
uneinig sind, schlägt er nichts vor, statt zu raten. Das Passwort wird nicht
angezeigt und erscheint in der Zusammenfassung als `********`.

**Geschrieben wird erst, wenn das Ergebnis die Prüfung besteht.** Der Ablauf
ist immer derselbe:

1. Sicherung nach `~/docker2update.yaml.bak-<JJJJMMTT_HHMMSS>`
2. der neue Text landet in einer temporären Datei **im selben Verzeichnis**
3. `ownerp_validate.py` prüft genau diese Datei
4. **Fehler** → temporäre Datei *und* Sicherung werden entfernt, das Original
   bleibt Byte für Byte unverändert, und der Assistent bietet an, das
   beanstandete Feld zu korrigieren
5. **sauber** → die Datei wird atomar ersetzt, die Sicherung bleibt liegen

Eine Sicherung bleibt also nur dann zurück, wenn tatsächlich etwas geändert
wurde — findet sich nach einem Lauf keine `.bak-*`-Datei, wurde die
Konfiguration nicht angefasst. Warnungen blockieren nicht: ein noch nicht
existierender Build-Ordner ist bei einer neuen Instanz der Normalfall, und der
Assistent bietet an, ihn leer anzulegen (mehr nicht — befüllt wird er beim
ersten `doup`).

> **Was `wiz` bewusst nicht tut:** Er **entfernt nie einen Eintrag**, und er
> bearbeitet nur einzelne Werte — mit zwei einzeiligen Ausnahmen, dem
> `sizing`-Block und der Liste `install_modules` (`wizup`, Menü 4). Andere Listen
> und Unterblöcke (`pre_build_files`, `proxy`) zeigt er an, ändert sie aber nicht — dafür bleibt `edup` (mcedit)
> zuständig. Ohne Terminal verweigert er den Start, ist also für Cronjobs
> ungeeignet und dort auch nicht nötig.

In der Konsole `konsole` bearbeitet `[e]` denselben Eintrag als Formular; danach
lädt die Maske die Liste neu, damit die neue Instanz sofort auswählbar ist.

<a id="de-13-restore--notfall"></a>
## Restore & Notfall

### Testsystem aus dem Live-Backup neu aufsetzen

Der häufigste Fall — das neueste Live-Backup als Testsystem einspielen — läuft
über die odoodev-Playbooks in `~/myodoo-docker/Dockerfiles/playbooks` (odoodev
ab 0.75.7). Sie ersetzen das zurückgezogene `restore-zip.sh` (seit 29.09.2026
nicht mehr ausgeliefert). Das Live-System wird dabei nicht berührt; gelesen wird
nur das Backup, das `dobk` geschrieben hat.

```fish
cd ~/myodoo-docker/Dockerfiles/playbooks
python3 generate.py --version 18 --out ~/playbooks   # Werte aus beiden YAML-Konfigurationen
mkdir -p /opt/backups/restore-tmp
cp passwort-setzen.py ~/playbooks/
cd ~/playbooks
odoodev run neutral.yaml --dry-run                   # zeigt die Schritte, ändert nichts
odoodev run neutral.yaml
```

Jedes Playbook endet mit einer neutralisierten Datenbank: geplante Aktionen und
Mailserver aus, Bankanbindung entfernt. Wählbar ist nur der **Datenzustand**:

| Playbook | Danach in der Datenbank |
|---|---|
| `neutral.yaml` | alle Live-Daten, neutralisiert |
| `anonym.yaml` | zusätzlich personenbezogene Daten durch Fantasiewerte ersetzt |
| `anonym-leer.yaml` | zusätzlich Chatter-Nachrichten und Anhänge gelöscht |
| `stammdaten.yaml` | Bewegungsdaten gelöscht, Stammdaten bleiben (Lagerbestände null) |
| `vorlage.yaml` | zusätzlich Kunden, Lieferanten und Kontakte gelöscht |
| `passwoerter.yaml` | setzt ein gemeinsames Passwort für alle Benutzer (vorher einmal `python3 passwort-setzen.py`) |

Optionen des Generators, u. a.: `--install-modules a,b` (Module nach jedem
Restore installieren, sonst aus `install_modules` in `docker2update.yaml`),
`--ebics` (EBICS abschalten und deinstallieren), `--no-anonymize-companies`
(Firmennamen bleiben echt, odoodev ≥ 0.80.0), `--safety-backup` (Testsystem
vorher sichern, dazu `wiederherstellen.yaml`). **Verschlüsselte Backups (`.gpg`)
können die Playbooks nicht lesen**, und das Live-Backup muss den Filestore
enthalten. Alle Einzelheiten:
[Dockerfiles/playbooks/ANLEITUNG.md](../../Dockerfiles/playbooks/ANLEITUNG.md).

### Andere Wiederherstellungen

Ein Backup von Hand zurückspielen — auf das Live-System, ein verschlüsseltes
Archiv oder ein einzelnes Format — beschreibt
[scripts/README_BackUp.md](../../scripts/README_BackUp.md) (Abschnitt
„Wiederherstellung von Odoo-Datenbank Backups“). Eine noch in `/root`
liegende Kopie von `restore-zip.sh` ist veraltet und nicht mehr zu verwenden.

Sind beide YAML-Konfigurationen verloren, baut
`~/ownerp_migrate.py --from-docker` sie aus den laufenden Containern neu auf
(erst `--dry-run`, danach `doval`). Für manuelle Container-Updates ohne `doup`
(Fallback):
[docs/MANUAL_DOCKER_UPDATE_GUIDE.md](../MANUAL_DOCKER_UPDATE_GUIDE.md).

---

<a id="english"></a>
# Backup and Restore

<a id="en-11-step-9-set-up-backups-edbkdobk"></a>
## Step 9: Set Up Backups (edbk/dobk)

`container2backup.py` backs up the SQL dump + filestore per database plus
service directories (nginx, letsencrypt, docker-builds) — driven by
`~/container2backup.yaml`:

```bash
edbk    # edit the YAML
dobk    # run a full backup
dobk --sql-only                      # databases only, no filestore
dobk --sql-only --only-db live_odoo  # just this database (repeatable)
wizbk   # add or change a database entry, guided
llbk    # list the backup directory (/opt/backups/docker)
```

`--only-db NAME` (since 4.14.0) backs up only the named databases — without
services, off-site sync or the cleanup of old archives. An unknown name is
refused before anything starts. This is also how `pgup` backs up a database
before a PostgreSQL update.

**Schedule (since 4.15.0):** the maintenance cron backs up everything at 02:00
and only the databases at 14:00 (`--sql-only`). The data thus has a 12-hour
recovery point, the attachments a 24-hour one, and the disk holds about half
the filestore copies. Retention always keeps the newest **full** archive of
every database, even with `retention_days` 0 or 1. `ups` moves existing servers
over as long as their 14:00 line is unchanged.

Example (template: `scripts/container2backup.yaml`):

```yaml
defaults:
  retention_days: 14
  db_user: ownerp
  backup_path: /opt/backups
  compression: { format: "7z", level: 5 }
  stream: false          # true = streaming .tar.zst (large filestores!)

databases:
  - name: live_odoo
    sql_container: live-db
    data_container: live-odoo
  - name: test_odoo
    sql_container: test-db
    data_container: test-odoo
    only_sql_dump: true
```

> 💡 **Lesson learned:** For large filestores (≫ 50 GB) set `stream: true` —
> the backup is piped straight into a `.tar.zst` without an uncompressed
> staging copy. Compression level 3 is enough (filestore media is already
> compressed). Details, encryption (AES-256/GPG) and per-format restore:
> [scripts/README_BackUp.md](../../scripts/README_BackUp.md).

**Disk space and double runs (container2backup 4.12.0):**

- **Free-space reserve.** `defaults.min_free_percent` (10) and
  `defaults.min_free_gb` (5): before every database and service backup the
  larger of the two must stay free. Otherwise the item fails with an ERROR,
  its old archives are kept and the run exits `1`. `0` for both disables it.
- **RAM disk (since 4.13.0).** Debian 13 mounts `/tmp` as `tmpfs` in memory.
  Without `temp_path` staging then moves to `/var/tmp`, and on a RAM disk only
  `min_free_percent` applies. Never put `temp_path` below `backup_path`, or
  rsync uploads the staging files.
- **`exclude:` per service.** Glob patterns relative to `source_path`. For
  the service `docker_builds` the default is `["*/zips"]` (release archives,
  hardlinked from `/opt/odoo-build-cache`, regenerable). `exclude: []`
  switches the default off; an explicit list replaces it.
- **One run at a time.** An exclusive lock (`/run/lock/container2backup.lock`)
  makes a second start exit `1` without writing anything. A failed service
  backup skips that service's retention and makes the run exit `1`.
- **Leftovers of aborted runs (since 4.15.0).** Staging directories an aborted
  run left in `temp_path` are removed by the next run at start — only under the
  lock and only when older than one hour.
- `chk` shows the check **Backup growth**: it projects the archives at full
  retention against the free space and warns about orphaned
  `*_dockerbackup_*` series that retention never deletes (for example after a
  container rename) — list them with `ls`, delete only after checking.

### Validate the configuration (doval)

After any manual edit to `docker2update.yaml` or `container2backup.yaml`, a
quick check before the next `doup` or `dobk` run is worth it:

```bash
doval                # validate both configurations at their default paths
doval --update       # only docker2update.yaml
doval --backup       # only container2backup.yaml
```

`ownerp_validate.py` is **read-only** — it never writes to the YAML — and
checks required fields, types, port form, duplicate container/database names
and ports (among active entries only), and unknown keys. Every finding names
the file and the line number.

**The three exit codes:**

| Exit code | Meaning |
|---|---|
| `0` | no errors. **Warnings may still have been printed** — they do not count against the exit code |
| `1` | at least one error |
| `2` | a file is missing, unreadable, unparseable, or PyYAML is not installed |

A cron job or wrapper script built on top of `doval` must therefore check the
exit code (`$status` in fish) — not whether anything was printed at all,
since warnings appear on exit code `0` too.

### Add an instance, guided (wiz)

Adding another Odoo instance to `docker2update.yaml` by hand means copying an
existing block and changing twelve values, two of them host ports that must
not collide with anything already in the file. `wiz` walks the fields instead:

```bash
wiz                                  # asks: update or backup configuration
wizup                                # docker2update.yaml: 1) add an instance  2) change a field
wizbk                                # container2backup.yaml: add or change a database
```

The assistant reads the configuration **before** it asks anything and proposes
values from it — the next free host port, the build folder following the
pattern of the existing entries, the image name following their convention. A
suggestion sits in square brackets and is taken with Enter; where the entries
disagree, it proposes nothing rather than guessing. The password is not echoed
and appears in the summary as `********`.

**Nothing is written until the result passes validation.** The sequence is
always the same:

1. a backup to `~/docker2update.yaml.bak-<YYYYMMDD_HHMMSS>`
2. the new text goes to a temporary file **in the same directory**
3. `ownerp_validate.py` runs against exactly that file
4. **error** → the temporary file *and* the backup are removed, the original
   is left byte for byte as it was, and the assistant offers to correct the
   field that was rejected
5. **clean** → the file is replaced atomically and the backup stays

A backup is therefore left behind only when something actually changed — no
`.bak-*` file after a run means the configuration was not touched. Warnings do
not block: a build folder that does not exist yet is the normal state for a new
instance, and the assistant offers to create it empty (nothing more — it is
populated by the first `doup`).

> **What `wiz` deliberately does not do:** it **never removes an entry**, and
> it edits single values only — with two single-line exceptions, the `sizing`
> block and the `install_modules` list (`wizup`, menu 4). Other lists and
> sub-blocks (`pre_build_files`, `proxy`) are shown but not changed — those stay with `edup` (mcedit). It
> refuses to start without a terminal, so it is unsuitable for cron jobs, and
> unnecessary there.

In the console `konsole`, `[e]` edits the same entry as a form; the
screen reloads the list afterwards, so the new instance can be selected right
away.

<a id="en-13-restore--emergency"></a>
## Restore & Emergency

### Rebuild the test system from the live backup

The most common case — restoring the newest live backup as the test system —
runs through the odoodev playbooks in `~/myodoo-docker/Dockerfiles/playbooks`
(odoodev 0.75.7 or newer). They replace the withdrawn `restore-zip.sh` (no
longer delivered since 29.09.2026). The live system is not touched; only the
backup `dobk` wrote is read.

```fish
cd ~/myodoo-docker/Dockerfiles/playbooks
python3 generate.py --version 18 --out ~/playbooks   # values from both YAML configurations
mkdir -p /opt/backups/restore-tmp
cp passwort-setzen.py ~/playbooks/
cd ~/playbooks
odoodev run neutral.yaml --dry-run                   # shows the steps, changes nothing
odoodev run neutral.yaml
```

Every playbook ends with a neutralized database: scheduled actions and mail
servers off, bank connection removed. Only the **data state** is a choice:

| Playbook | Afterwards in the database |
|---|---|
| `neutral.yaml` | all live data, neutralized |
| `anonym.yaml` | personal data additionally replaced by made-up values |
| `anonym-leer.yaml` | chatter messages and attachments additionally deleted |
| `stammdaten.yaml` | transactions deleted, master data kept (stock levels zero) |
| `vorlage.yaml` | customers, suppliers and contacts additionally deleted |
| `passwoerter.yaml` | sets one common password for all users (run `python3 passwort-setzen.py` once first) |

Generator options include `--install-modules a,b` (install modules after every
restore, otherwise taken from `install_modules` in `docker2update.yaml`),
`--ebics` (switch EBICS off and uninstall it), `--no-anonymize-companies` (real
company names stay, odoodev ≥ 0.80.0) and `--safety-backup` (save the test
system first, plus `wiederherstellen.yaml`). **The playbooks cannot read
encrypted backups (`.gpg`)**, and the live backup must contain the filestore.
All details (German):
[Dockerfiles/playbooks/ANLEITUNG.md](../../Dockerfiles/playbooks/ANLEITUNG.md).

### Other restores

Restoring a backup by hand — onto the live system, from an encrypted archive or
a particular format — is described in
[scripts/README_BackUp.md](../../scripts/README_BackUp.md) (section
"Restoring Odoo Database Backups"). A copy of `restore-zip.sh` still lying in
`/root` is outdated and must not be used.

When both YAML configurations are lost, `~/ownerp_migrate.py --from-docker`
rebuilds them from the running containers (`--dry-run` first, then `doval`).
For manual container updates without `doup` (fallback):
[docs/MANUAL_DOCKER_UPDATE_GUIDE.md](../MANUAL_DOCKER_UPDATE_GUIDE.md).

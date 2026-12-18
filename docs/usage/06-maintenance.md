# Wartung und optionale Komponenten / Maintenance and Optional Components

Teil der [Server-Installationsanleitung](../INSTALLATION_GUIDE.md) · Part of the [server installation guide](../INSTALLATION_GUIDE.md)

[🇩🇪 Deutsch](#deutsch) | [🇬🇧 English](#english)

---

<a id="deutsch"></a>
# Wartung und optionale Komponenten

<a id="de-12-schritt-10-wartung-automatisieren"></a>
## Schritt 10: Wartung automatisieren

Sobald `container2backup.yaml` steht, verdrahtet ein Aufruf alle
Wartungsjobs als `/etc/cron.d/myodoo-maintenance` (inkl. logrotate):

```bash
~/myodoo-docker/scripts/setup-maintenance-cron.sh
```

| Zeit | Job |
|---|---|
| 02:00 / 14:00 | `container2backup.py` — Backup: nachts komplett, mittags nur die Datenbanken (`--sql-only`) |
| 23:50 | `nginx-cert-guard.py --check --apply` — DNS-Drift/Zertifikats-Wache |
| 00:00 | `ssl-renew.sh` — Let's-Encrypt-Renewal |
| 03:00 | `cleanup-weblogs.py` — DSGVO-Weblog-Rotation (7 Tage) |
| 04:30 | `nightly-cleanup.sh` — speicherbasierter Container-Neustart |
| Mo 06:00 | `server-readiness.py --quiet` — Konfigurations-Drift-Report |
| So 03:30 | `odoo_build_cache.py gc` — Release-Archive entfernen, die 30 Tage niemand brauchte |
| alle 5 Min. | `ownerp_pull_update.py` — Pull-Update; ohne `RM_PULL_URL` und Token still ([Updates](04-updates.md)) |

Seit getScripts 9.35.0 legt `ups` die Datei selbst an, sobald Docker da ist.
Einzelne Jobs schaltet `docron --disable JOB` / `--enable JOB` um; die Zeile
bleibt dabei erhalten.

Entfernen mit `--remove`. Details zum Nightly-Cleanup:
[scripts/NIGHTLY_CLEANUP.md](../../scripts/NIGHTLY_CLEANUP.md).

**Alte Zeilen in der Root-Crontab:** Steht dort noch ein Job aus der Zeit vor
der cron.d-Datei (z. B. `container2backup.py`), liefe er doppelt — beim Backup
zur selben Sekunde, mit zerstörten Backups und volliger Platte als Folge.
`ups` (ab getScripts 9.37.0) und `setup-maintenance-cron.sh` kommentieren solche
Zeilen aus (Marke `#OWNERP-MOVED-TO-CRON.D# `, nichts wird gelöscht) und sichern
die Crontab vorher nach `/var/backups/myodoo-docker/crontab-root.<Zeitstempel>`.
Die Meldung steht im Installationsbericht; ist nichts zu tun, bleibt es still.
Fremde Dateien in `/etc/cron.d` fasst `ups` nie an — dafür meldet `chk` einen
FAIL mit der Korrektur. Von Hand:
`~/myodoo-docker/scripts/setup-maintenance-cron.sh --neutralise-legacy`.

Der wöchentliche Readiness-Report schreibt bewusst **kein** Logfile: `--quiet`
gibt nichts aus, solange alles in Ordnung ist, sodass Cron per `MAILTO=root`
ausschließlich bei tatsächlicher Abweichung eine Mail schickt. Den vollen
Bericht jederzeit auf Zuruf: `chk`.

**Befunde, die auf einem Host bewusst nicht zutreffen** — etwa die Firewall-Prüfung
auf einem Server hinter einer Firmen-Firewall —, werden stummgeschaltet statt
ignoriert. Die Prüfung läuft weiter und steht im vollen Bericht, zählt aber nicht
mehr; der Grund ist Pflicht:

```fish
~/ownerp_mute.py hardening_firewall --reason "Firmen-Firewall vor dem Server"
chk --muted                                   # was auf diesem Host stummgeschaltet ist
~/ownerp_mute.py --unmute hardening_firewall
```

> **Prüfen statt raten:** Nach diesem Schritt beantwortet `chk` die Frage, ob
> der Server vollständig eingerichtet ist. Genau dafür existiert das Werkzeug —
> auf Servern, auf denen `setup-maintenance-cron.sh` nie lief, fehlt die
> logrotate-Konfiguration, und `/var/log/container2backup.log` wächst
> unbemerkt ins Unendliche.

### Server ohne Backups / ohne Odoo-Instanzen

Ein reiner Entwickler-Terminalserver läuft absichtlich ohne `dobk` und ohne
`doup` — `container2backup.yaml` und `docker2update.yaml` fehlen dort zu
Recht. Damit `chk`, `dostat`/`konsole` und der Montags-Cron das nicht als
Dauerfehler melden, wird der jeweilige Wartungsjob abgeschaltet, statt eine
weitere Konfigurationsdatei zu pflegen:

```bash
# Keine Backups auf diesem Host — beide Backup-Einträge mit einem Aufruf
# abschalten (der Job läuft zweimal täglich, --disable schaltet beide
# Cron-Zeilen zugleich):
docron --disable container2backup

# Keine von doup verwalteten Odoo-Instanzen auf diesem Host:
docron --disable odoo_build_cache
```

`server-readiness.py` liest das über `DERIVED_MUTES`: die zugehörigen Befunde
(`backup_recency`/`backup_config` bzw. `update_config`) laufen weiter, zeigen
im vollständigen Bericht aber `[MUTED] … cron job disabled on this host` statt
`FAIL`, und zählen nicht mehr für `--brief`, `--quiet` oder den Exit-Code.
`dostat`/`konsole` zeigen dieselbe Entscheidung als eigene Zeile: `off  backups
disabled on this host — …` bzw. `off  no doup-managed instances — …`, statt
der sonst üblichen „Datei nicht gefunden“-Meldung. Wieder einschalten mit
`docron --enable <Job>` — der Bericht normalisiert sich sofort, ohne dass
irgendwo etwas aufgeräumt werden muss.

**Jobs interaktiv abschalten:** Ohne Flags im Terminal aufgerufen, zeigt
`docron` nach dem Bericht ein nummeriertes Menü — kein Merken von Job-Namen
oder Cron-Zeilen nötig:

```
docron
…
1  ✓ container2backup (2 lines)  daily 02:00, 14:00  1h ago
2  ✓ nginx-cert-guard            daily 23:50         3h ago
Nummer zum Ein-/Ausschalten, Enter zum Beenden: 1
container2backup auf diesem Server abschalten? Die Zeitpläne bleiben erhalten.
Danach meldet dostat Backup als „off“ und die Bereitschaftsprüfung zählt die
fehlende Backup-Konfiguration nicht mehr. [j/N] j
```

Läuft `docron` ohne Terminal (Skript, Cron, `--brief`, `--json`), erscheint
das Menü nicht — genau wie bisher. `docron --no-input` erzwingt den reinen
Bericht auch im Terminal.

<a id="de-17-optionale-komponenten"></a>
## Optionale Komponenten

**FastReport-API** (PDF-Rendering für Odoo): interaktiv per
`~/myodoo-docker/scripts/fr-local-deploy.sh` — Standard-Basis
`/opt/fast-report`, ein Container je System (z.B. `fr-live`, `fr-test`),
Registry-Zugang erforderlich. Die Backup-Einbindung erfolgt über den
`fast_report:`-Block in `container2backup.yaml` ([Kapitel 11](05-backup-restore.md#de-11-schritt-9-backups-einrichten-edbkdobk)).

Ohne Rückfragen (Cron, Ansible, Fernzugriff) — der Token liegt in einer Datei mit
Modus 600, ohne `--tag` gilt der neueste Release-Tag, erzeugte Passwörter stehen
danach in `settings/generated-credentials.txt` statt auf dem Bildschirm:

```fish
sudo ~/myodoo-docker/scripts/fr-local-deploy.sh --non-interactive \
    --name fr-live --port 8899 --token-file /root/.config/fr-registry-token
```

Ein bestehender Container gleichen Namens bleibt stehen, außer mit `--recreate`.

**Debian-Major-Upgrade:** `dist-upgrade-debian.sh` führt geführt durch ein
In-Place-Upgrade (Quellen umschreiben, phasenweises Upgrade, Reboot-Abfrage).

---

<a id="english"></a>
# Maintenance and Optional Components

<a id="en-12-step-10-automate-maintenance"></a>
## Step 10: Automate Maintenance

Once `container2backup.yaml` is in place, a single call wires up all
maintenance jobs as `/etc/cron.d/myodoo-maintenance` (incl. logrotate):

```bash
~/myodoo-docker/scripts/setup-maintenance-cron.sh
```

| Time | Job |
|---|---|
| 02:00 / 14:00 | `container2backup.py` — backup: full at night, databases only at noon (`--sql-only`) |
| 23:50 | `nginx-cert-guard.py --check --apply` — DNS drift/certificate guard |
| 00:00 | `ssl-renew.sh` — Let's Encrypt renewal |
| 03:00 | `cleanup-weblogs.py` — GDPR weblog rotation (7 days) |
| 04:30 | `nightly-cleanup.sh` — memory-based container restart |
| Mon 06:00 | `server-readiness.py --quiet` — configuration drift report |
| Sun 03:30 | `odoo_build_cache.py gc` — remove release archives nobody needed for 30 days |
| every 5 min | `ownerp_pull_update.py` — pull update; silent without `RM_PULL_URL` and a token ([Updates](04-updates.md)) |

Since getScripts 9.35.0 `ups` installs the file itself once Docker is present.
Single jobs are switched with `docron --disable JOB` / `--enable JOB`; the line
stays in place.

Remove with `--remove`. Nightly cleanup details:
[scripts/NIGHTLY_CLEANUP.md](../../scripts/NIGHTLY_CLEANUP.md).

**Legacy lines in root's crontab:** If a job from before the cron.d file is
still there (e.g. `container2backup.py`), it would run twice — a backup twice in
the same second, broken backups and a full disk as the result. `ups` (since
getScripts 9.37.0) and `setup-maintenance-cron.sh` comment such lines out
(marker `#OWNERP-MOVED-TO-CRON.D# `, nothing is deleted) and save the crontab
first to `/var/backups/myodoo-docker/crontab-root.<timestamp>`. The install
report says what moved; with nothing to do it stays silent. `ups` never touches
stray files in `/etc/cron.d` — `chk` reports a FAIL with the fix for those. By
hand: `~/myodoo-docker/scripts/setup-maintenance-cron.sh --neutralise-legacy`.

The weekly readiness report deliberately writes **no** logfile: `--quiet` prints
nothing while everything is fine, so cron mails via `MAILTO=root` only on actual
drift. For the full report at any time: `chk`.

**Findings that deliberately do not apply on a host** — for example the firewall
check on a server behind a corporate firewall — are muted rather than ignored.
The check keeps running and stays in the full report, but no longer counts; a
reason is required:

```fish
~/ownerp_mute.py hardening_firewall --reason "corporate firewall in front"
chk --muted                                   # what is muted on this host
~/ownerp_mute.py --unmute hardening_firewall
```

> **Check instead of guessing:** After this step, `chk` answers whether the
> server is fully set up. That is exactly what the tool exists for — on servers
> where `setup-maintenance-cron.sh` never ran, the logrotate config is missing
> and `/var/log/container2backup.log` grows unbounded unnoticed.

### Server without backups / without Odoo instances

A pure developers' terminal server deliberately runs neither `dobk` nor
`doup` — `container2backup.yaml` and `docker2update.yaml` are rightly absent
there. So that `chk`, `dostat`/`konsole` and the Monday cron do not report
that as a permanent fault, switch off the matching maintenance job instead of
maintaining yet another configuration file:

```bash
# No backups on this host — switch off both backup entries in one call
# (the job runs twice a day, and --disable switches both cron lines at once):
docron --disable container2backup

# No doup-managed Odoo instances on this host:
docron --disable odoo_build_cache
```

`server-readiness.py` reads that through `DERIVED_MUTES`: the corresponding
findings (`backup_recency`/`backup_config`, or `update_config`) keep running,
but the full report shows `[MUTED] … cron job disabled on this host` instead
of `FAIL`, and they no longer count towards `--brief`, `--quiet` or the exit
code. `dostat`/`konsole` show the same decision as their own line: `off
backups disabled on this host — …` or `off  no doup-managed instances — …`,
instead of the usual "file not found" message. Switch it back on with `docron
--enable <job>` — the report normalises immediately, with nothing left to
clean up anywhere.

**Switching jobs off interactively:** run bare in a terminal, `docron` shows
a numbered menu after the report — no need to remember job names or which
script runs from two cron lines. The prompts stay German, since that is the
operators' language on these servers:

```
docron
…
1  ✓ container2backup (2 lines)  daily 02:00, 14:00  1h ago
2  ✓ nginx-cert-guard            daily 23:50         3h ago
Nummer zum Ein-/Ausschalten, Enter zum Beenden: 1
container2backup auf diesem Server abschalten? Die Zeitpläne bleiben erhalten.
Danach meldet dostat Backup als „off“ und die Bereitschaftsprüfung zählt die
fehlende Backup-Konfiguration nicht mehr. [j/N] j
```

Running `docron` without a terminal (script, cron, `--brief`, `--json`)
never shows the menu — as before. `docron --no-input` forces the plain
report even in a terminal.

<a id="en-17-optional-components"></a>
## Optional Components

**FastReport API** (PDF rendering for Odoo): interactively via
`~/myodoo-docker/scripts/fr-local-deploy.sh` — default base
`/opt/fast-report`, one container per system (e.g. `fr-live`, `fr-test`),
registry access required. Backup integration via the `fast_report:` block in
`container2backup.yaml` ([chapter 11](05-backup-restore.md#en-11-step-9-set-up-backups-edbkdobk)).

Without prompts (cron, Ansible, remote access) — the token sits in a file with
mode 600, without `--tag` the newest release tag is used, generated passwords
end up in `settings/generated-credentials.txt` instead of on screen:

```fish
sudo ~/myodoo-docker/scripts/fr-local-deploy.sh --non-interactive \
    --name fr-live --port 8899 --token-file /root/.config/fr-registry-token
```

An existing container of the same name is left alone unless `--recreate` is given.

**Debian major upgrade:** `dist-upgrade-debian.sh` guides through an in-place
upgrade (rewrite sources, phased upgrade, reboot prompt).

# PostgreSQL und Odoo-Container / PostgreSQL and the Odoo Containers

Teil der [Server-Installationsanleitung](../INSTALLATION_GUIDE.md) · Part of the [server installation guide](../INSTALLATION_GUIDE.md)

[🇩🇪 Deutsch](#deutsch) | [🇬🇧 English](#english)

---

<a id="deutsch"></a>
# PostgreSQL und Odoo-Container

<a id="de-7-schritt-5-postgresql-live-dbtest-db"></a>
## Schritt 5: PostgreSQL (live-db/test-db)

Pro System ein eigener PostgreSQL-Container — interaktiv per:

```bash
~/myodoo-docker/scripts/pg-local-deploy.sh   # Lauf 1: live-db
~/myodoo-docker/scripts/pg-local-deploy.sh   # Lauf 2: test-db
```

Abgefragt werden u.a. Container-Name (`live-db`), Basis-Verzeichnis,
DB-User/-Passwort, PostgreSQL-Version (das Skript zeigt die neuesten Stände
vom Docker Hub, Enter übernimmt den neuesten), Performance-Profil
(2cpu4gb … 8cpu32gb), optional **Self-Signed-SSL** und optional **pgvector**
(Standard: aus — mit pgvector installiert Odoo 19 Enterprise das KI-Modul `ai`
in jeder neuen Datenbank von selbst). Das Skript erzeugt
Netzwerk (`live-db-net`), Compose-File (`<basis>/live-db-deploy/docker-compose.yml`)
und startet den Container. Eine neue Instanz läuft als Benutzer `postgres`
mit UID 5432; das Skript legt ihn auch auf dem Host an. Details: [scripts/README_pg-local-deploy.md](../../scripts/README_pg-local-deploy.md).

**Rolle und Speicherwerte (seit 1.5.0):** Das Skript fragt die Rolle (`live`,
`test`, `demo` oder `none`) und holt die Speicherwerte von `ownerp_sizing.py`
für den ganzen Host; eine Rolle im `sizing:`-Block der Instanz gewinnt. Schlägt
das fehl, gelten die vier festen Profile.

**Ohne Rückfragen (seit 1.6.0)** — für Cron, Ansible oder einen Aufruf aus der
Ferne. Das Passwort kommt aus einer Datei mit Modus 0600 (erste Zeile), nie von
der Kommandozeile; ein vorhandener Container ohne `--recreate` endet mit Exit 1:

```fish
~/myodoo-docker/scripts/pg-local-deploy.sh --non-interactive --name test-db \
    --version 17.12 --password-file /root/.config/pg.pw --role test
```

Weitere Optionen: `--basedir`, `--user`, `--db`, `--users N` (bei `live`),
`--profile`, `--port`, `--ssl`, `--pgvector`, `--recreate`.

> ⚠️ **Erfahrungswert (db_sslmode):** In der `odoo.conf` des Odoo-Images muss
> `db_sslmode = prefer` stehen. Mit `require` verweigert Odoo die Verbindung
> zu einem PostgreSQL ohne SSL („server does not support SSL, but SSL was
> required"). Vor dem ersten Start prüfen:
>
> ```fish
> docker run --rm --entrypoint grep odoo/live db_sslmode /opt/odoo/etc/odoo.conf
> # Erwartung: db_sslmode = prefer
> ```

<a id="de-8-schritt-6-odoo-container-erststarten"></a>
## Schritt 6: Odoo-Container erststarten

### 8.1 Image bereitstellen

Entweder aus eurer Registry ziehen oder auf dem Server bauen. Beim Build
liegt pro System ein Build-Verzeichnis vor (z.B. `$HOME/docker-builds/live-odoo/`
mit Dockerfile, `build_odoo.py`, `release.file`, `odoo.conf`, `bin/boot` —
siehe `Dockerfiles/v19-odoo/ReadMe.md`):

```fish
cd $HOME/docker-builds/live-odoo
docker build -t odoo/live .
```

### 8.2 Container starten

```fish
# LIVE
docker run -d -p 127.0.0.1:11000:8069 -p 127.0.0.1:12000:8072 \
  --restart=always --network live-db-net \
  -v /opt/odoo/live:/opt/odoo/data --name="live-odoo" odoo/live:latest start

# TEST
docker run -d -p 127.0.0.1:13000:8069 -p 127.0.0.1:14000:8072 \
  --restart=always --network test-db-net \
  -v /opt/odoo/test:/opt/odoo/data --name="test-odoo" odoo/test:latest start
```

Das Boot-Skript im Container akzeptiert genau drei Kommandos:
`start` (Normalbetrieb), `update` (Modul-Update, genutzt von `doup`),
`neutralize` (DB neutralisieren, z.B. nach Restore auf test).

> **Nur `start` liest die `odoo.conf`.** `update` und `neutralize` starten
> `odoo-bin` bewusst ohne `-c`, damit ein Update nicht den `addons_path`, den
> `db_host` und die Worker-Zahl der Instanz erbt. Eine Änderung an der
> `odoo.conf` wirkt sich deshalb erst auf den laufenden Container aus, nicht auf
> die Log-Ausgabe des `update odoo`-Schritts von `doup`.

### 8.3 Verifizieren

```fish
dps                                                # beide Container "Up"?
curl -sI http://127.0.0.1:11000/web/health         # HTTP/1.1 200 OK
docker logs --tail 20 live-odoo                    # Fehler im Log?
```

Danach im Browser `https://erp-live.example.com` → Datenbank anlegen.
Die `odoo.conf` je Instanz zeigt per `db_host` auf den DB-Container
(`live-db` bzw. `test-db`) — die Namensauflösung übernimmt das Docker-Netz.

> ⚠️ **Erfahrungswerte:**
> - **Immer mit `127.0.0.1:`-Prefix mappen.** Ohne Prefix lauschen 11000/12000
>   auf allen Interfaces — jeder im LAN umgeht dann nginx, SSL und
>   Security-Header.
> - Schlägt der Start mit `exec /app/bin/boot: no such file or directory`
>   fehl, obwohl das Build-Verzeichnis korrekt ist → fast immer ein
>   Virenscanner, der `/var/lib/docker` überwacht (hohler Image-Layer), siehe
>   [Troubleshooting](08-troubleshooting.md#de-16-troubleshooting).

### PostgreSQL später auf den neuesten Patch-Stand heben (pgup)

`pgup` (`ownerp_pg_update.py`) hebt einen Datenbank-Container auf das neueste
Patch-Release **derselben Hauptversion**, auf der Debian-Basis, die er schon hat
— ein Basiswechsel würde die Sortierung von Texten ändern. Vorher entsteht ein
Backup (Datenbanken aus `container2backup.yaml` über `dobk --sql-only --only-db`,
andere als eigener `pg_dump` unter `<deploy-verzeichnis>/pre-update/`). Die
Odoo-Container der Datenbank werden für den Wechsel angehalten und nach der
Prüfung wieder gestartet; scheitert etwas, wird zurückgebaut.

```fish
pgup --json                                  # nur lesen: Container, Versionen, Pläne
pgup --container live-db --dry-run           # Plan zeigen, nichts ändern
pgup --container live-db                     # ausführen (fragt einmal nach)
pgup --container live-db --no-input          # ohne Terminal: so und nicht anders
echo $status                                 # 0 fertig/nichts zu tun, 1 gescheitert und zurückgebaut, 2 braucht den Operator
pgup --rollback live-db                      # zurück auf den geparkten alten Container
```

Ein mit `docker run` angelegter Alt-Container wird dabei in eine Compose-Datei
überführt. Der alte Container bleibt als `<name>-pre-<version>` geparkt und
wird vom Werkzeug **nie entfernt** — das geschieht später von Hand, nach
Prüfung und mit genauem Namen. `--rollback` für ein Update, das älter als
7 Tage ist, verlangt zusätzlich `--force`.

---

<a id="english"></a>
# PostgreSQL and the Odoo Containers

<a id="en-7-step-5-postgresql-live-dbtest-db"></a>
## Step 5: PostgreSQL (live-db/test-db)

One dedicated PostgreSQL container per system — interactively via:

```bash
~/myodoo-docker/scripts/pg-local-deploy.sh   # run 1: live-db
~/myodoo-docker/scripts/pg-local-deploy.sh   # run 2: test-db
```

Prompts include container name (`live-db`), base directory, DB user/password,
PostgreSQL version (the script shows the newest releases from Docker Hub,
Enter takes the newest), performance profile
(2cpu4gb … 8cpu32gb), optional **self-signed SSL** and optional **pgvector**
(default: off — with pgvector, Odoo 19 Enterprise installs the AI module `ai`
in every new database by itself). The script creates the
network (`live-db-net`), a compose file
(`<base>/live-db-deploy/docker-compose.yml`) and starts the container. A new
instance runs as user `postgres` with UID 5432; the script creates that user on
the host as well.
Details: [scripts/README_pg-local-deploy.md](../../scripts/README_pg-local-deploy.md).

**Role and memory values (since 1.5.0):** the script asks the role (`live`,
`test`, `demo` or `none`) and takes the memory values from `ownerp_sizing.py`
for the whole host; a role in the instance's `sizing:` block wins. If that
fails, the four fixed profiles apply.

**Without prompts (since 1.6.0)** — for cron, Ansible or a remote call. The
password comes from a file with mode 0600 (first line), never from the command
line; an existing container without `--recreate` exits 1:

```fish
~/myodoo-docker/scripts/pg-local-deploy.sh --non-interactive --name test-db \
    --version 17.12 --password-file /root/.config/pg.pw --role test
```

Further options: `--basedir`, `--user`, `--db`, `--users N` (with `live`),
`--profile`, `--port`, `--ssl`, `--pgvector`, `--recreate`.

> ⚠️ **Lesson learned (db_sslmode):** The `odoo.conf` inside the Odoo image
> must contain `db_sslmode = prefer`. With `require`, Odoo refuses to talk to
> a PostgreSQL without SSL ("server does not support SSL, but SSL was
> required"). Check before the first start:
>
> ```fish
> docker run --rm --entrypoint grep odoo/live db_sslmode /opt/odoo/etc/odoo.conf
> # expected: db_sslmode = prefer
> ```

<a id="en-8-step-6-first-start-of-the-odoo-containers"></a>
## Step 6: First Start of the Odoo Containers

### 8.1 Provide the image

Either pull from your registry or build on the server. For a build, each
system has a build directory (e.g. `$HOME/docker-builds/live-odoo/` with
Dockerfile, `build_odoo.py`, `release.file`, `odoo.conf`, `bin/boot` — see
`Dockerfiles/v19-odoo/ReadMe.md`):

```fish
cd $HOME/docker-builds/live-odoo
docker build -t odoo/live .
```

### 8.2 Start the containers

```fish
# LIVE
docker run -d -p 127.0.0.1:11000:8069 -p 127.0.0.1:12000:8072 \
  --restart=always --network live-db-net \
  -v /opt/odoo/live:/opt/odoo/data --name="live-odoo" odoo/live:latest start

# TEST
docker run -d -p 127.0.0.1:13000:8069 -p 127.0.0.1:14000:8072 \
  --restart=always --network test-db-net \
  -v /opt/odoo/test:/opt/odoo/data --name="test-odoo" odoo/test:latest start
```

The boot script inside the container accepts exactly three commands:
`start` (normal operation), `update` (module update, used by `doup`),
`neutralize` (neutralize the DB, e.g. after restoring onto test).

> **Only `start` reads `odoo.conf`.** `update` and `neutralize` launch
> `odoo-bin` without `-c` on purpose, so an update cannot inherit the instance's
> `addons_path`, `db_host` and worker count. A change to `odoo.conf` therefore
> takes effect on the running container only — not on the log output of `doup`'s
> `update odoo` step.

### 8.3 Verify

```fish
dps                                                # both containers "Up"?
curl -sI http://127.0.0.1:11000/web/health         # HTTP/1.1 200 OK
docker logs --tail 20 live-odoo                    # errors in the log?
```

Then open `https://erp-live.example.com` in a browser → create the database.
Each instance's `odoo.conf` points at its DB container via `db_host`
(`live-db` / `test-db`) — name resolution is handled by the Docker network.

> ⚠️ **Lessons learned:**
> - **Always map with the `127.0.0.1:` prefix.** Without it, 11000/12000
>   listen on all interfaces — anyone on the LAN bypasses nginx, SSL and the
>   security headers.
> - If the start fails with `exec /app/bin/boot: no such file or directory`
>   although the build directory is correct → almost always a virus scanner
>   watching `/var/lib/docker` (a hollow image layer), see
>   [Troubleshooting](08-troubleshooting.md#en-16-troubleshooting).

### Moving PostgreSQL to the newest patch release later (pgup)

`pgup` (`ownerp_pg_update.py`) moves a database container to the newest patch
release of **the same major version**, on the Debian base it already runs — a
base change would alter how text is sorted. A backup comes first (databases in
`container2backup.yaml` through `dobk --sql-only --only-db`, others as an own
`pg_dump` below `<deploy dir>/pre-update/`). The Odoo containers on the
database are stopped for the switch and started again after verification; if
anything fails, the switch is rolled back.

```fish
pgup --json                                  # read only: containers, versions, plans
pgup --container live-db --dry-run           # show the plan, change nothing
pgup --container live-db                     # run it (asks once)
pgup --container live-db --no-input          # without a terminal: this form only
echo $status                                 # 0 done/nothing to do, 1 failed and rolled back, 2 needs the operator
pgup --rollback live-db                      # back to the parked old container
```

A legacy container created with `docker run` is converted to a compose file on
the way. The old container stays parked as `<name>-pre-<version>` and is
**never removed** by the tool — that happens later by hand, after checking and
by its exact name. `--rollback` for an update older than 7 days also needs
`--force`.

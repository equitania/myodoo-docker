# Updates einrichten und fahren / Setting Up and Running Updates

Teil der [Server-Installationsanleitung](../INSTALLATION_GUIDE.md) · Part of the [server installation guide](../INSTALLATION_GUIDE.md)

[🇩🇪 Deutsch](#deutsch) | [🇬🇧 English](#english)

---

<a id="deutsch"></a>
# Updates einrichten und fahren

<a id="de-10-schritt-8-updates-einrichten-edupdoup"></a>
## Schritt 8: Updates einrichten (edup/doup)

`update_docker_odoo.py` aktualisiert die Odoo-Container automatisiert
(Image-Rebuild, Container-Neuanlage, Modul-Update) — gesteuert über
`~/docker2update.yaml`:

```bash
edup    # YAML bearbeiten (mcedit)
doup    # Update-Lauf starten
```

Beispiel-Eintrag pro Container (Vorlage: `scripts/docker2update.yaml`):

```yaml
containers:
  - active: true
    type: "F"                        # [M]odules | [F]ull | [N]eutralize
    delay_time: 10
    container_name: "live-odoo"
    database_name: "live_odoo"
    port: "127.0.0.1:11000"
    longpolling_port: "127.0.0.1:12000"
    dockerfile_path: "$HOME/docker-builds/live-odoo/"
    docker_image_name: "odoo/live"
    db_user: "ownerp"
    db_password: "***"
    db_host: "live-db"
    volume: "--network live-db-net -v /opt/odoo/live:/opt/odoo/data"
    odoo_version: "19"
    translate: "Y"
```

Nützliche Optionen: `doup --validate` (Config prüfen), `-s CONTAINER`
(einzelner Container), `-v` (verbose), `--no-cache` (Build ohne Cache). **Proxy-Kunden:** `defaults.proxy` und
`pre_build_files` in der YAML, Daemon-Proxy via `getScripts.py --proxy-check`.
**Test-Instanz:** `install_modules: [eq_module_a, eq_module_b]` am Container (eine Zeile) nennt
Module, die die Test-Playbooks (`Dockerfiles/playbooks`) nach dem Einspielen eines Live-Backups
installieren; `doup` ignoriert den Schlüssel. Setzen mit `wizup` (Menü 4), in `konsole` oder per Hand.

### Was ein Lauf tut, und was bei einem Fehler bleibt

- **Erst bauen, dann tauschen (seit 5.27.0).** Das neue Image entsteht als
  `<image>:doup-candidate` und wird geprüft, während der alte Container weiter
  läuft. Erst danach wird es zu `:latest`, und der alte Container hält an.
  Scheitert der Build, meldet `doup` `'<container>' was not touched` und endet mit
  Exit 1 — die Instanz läuft weiter auf dem alten Stand. Scheitert dagegen das
  Modul-Update nach dem Tausch, ist der Container **nicht** gestartet; dann
  Ursache beheben und erneut `doup -s NAME`.
- **Release-Manager nicht erreichbar (seit 5.27.1):** `release manager ... FAILED`
  plus WARNING im Abschlussblock; gebaut wird auf dem bisherigen `release.file`.
- **`--no-cache`** baut ohne BuildKit-Cache — nur nötig, wenn ein Image ohne
  Dateisystem herauskommt (meist ein Virenscanner, siehe
  [Troubleshooting](08-troubleshooting.md#de-16-troubleshooting)).
- **Fortschritt (seit 5.28.0):** Während des Modul-Updates zeigt die Zeile einen
  Balken mit Zähler und dem gerade geladenen Modul. **Seit 5.32.0** zeigt auch
  `cache release archives` einen Balken, solange Archive vom Release-Server
  geladen werden — `[███░░░] 3/345, 342 left eq_sale.zip`. Beim ersten Lauf auf
  einem Server ist der Cache leer und dieser Schritt lädt das ganze Release; das
  dauert Minuten und ist kein Hänger. Mit `-v`, in einer Pipe oder unter Cron
  bleibt die Ausgabe wie bisher.
- **`--type N` fragt nicht nach.** Neutralisieren schreibt Mailserver, geplante
  Aktionen und Schnittstellen der Datenbank um; auf einem Live-System fällt damit
  alles aus, was sendet. `doup -s live-odoo --type N` läuft sofort los.

### Server ohne jede Konfiguration

Fehlen `container2backup.yaml` und `docker2update.yaml` beide — etwa nach
einem CSV-Löschfenster oder auf einem frisch übernommenen Server —, meldet
`ups` das und bietet am Terminal direkt einen Weg heraus: die Konfiguration
aus den laufenden Containern wiederherstellen (`ownerp_migrate.py
--from-docker`), Backup- und Build-Cache-Job bewusst abschalten (für Server,
die wirklich keine Backups und keine Odoo-Updates brauchen, etwa ein
Entwickler-Terminalserver), oder später entscheiden. Läuft `ups` unbeaufsichtigt
— aus einem Skript, per Cron, ohne Terminal —, erscheint nur ein Hinweis und
nichts wird automatisch verändert. Abschalten geschieht über `docron --disable
container2backup` bzw. `docron --disable odoo_build_cache` und lässt die
Zeitpläne stehen; rückgängig mit `docron --enable <job>`.

### Einzelne Systeme, Modus und Kommentar

`doup` fährt alle aktiven Instanzen. Für einen einzelnen Lauf genügen Argumente —
`-s` ist wiederholbar und stärker als `active: false` in der YAML, `--type`
überschreibt den Modus einmalig, `--comment` landet in der Laufhistorie und im
Kopf des Laufprotokolls.

```bash
doup                                 # alle aktiven Instanzen
doup -s live-odoo --type F           # ein System, Modus einmalig
doup -s live-odoo,test-odoo          # mehrere
doup -s live-odoo --comment "eq_stock nachgezogen"
```

### Nur einzelne Module aktualisieren oder installieren

Seit `update_docker_odoo.py` 5.30.0 muss ein Update nicht mehr alle Module
aktualisieren. `--modules` nennt die Module, die Odoo aktualisieren soll (`-u`),
`--install` die Module, die neu installiert werden (`-i`). Beides gilt nur für
diesen Aufruf und wird nie in die YAML geschrieben.

```bash
doup -s live-odoo --modules eq_stock              # nur eq_stock statt aller Module
doup -s live-odoo --modules eq_stock,eq_sale      # mehrere, auch mit wiederholtem --modules
doup -s live-odoo --install eq_neu                # eq_neu installieren, sonst nichts aktualisieren
doup -s live-odoo --modules all --install eq_neu  # alles aktualisieren und eq_neu installieren
```

Was dabei gilt:

- Ein Container muss mit `-s` genannt sein, und sein Typ muss die Datenbank
  aktualisieren (F oder N). Typ M aktualisiert keine Datenbank; dann bricht
  `doup` mit einem Hinweis auf `--type F` ab, bevor etwas angehalten wird.
- Das Image wird wie immer neu gebaut und der Container ausgetauscht. Nur der
  Datenbank-Schritt ist kürzer.
- Odoo aktualisiert Module, die von einem genannten Modul abhängen, mit.
- Bevor etwas angehalten wird, fragt `doup` die Datenbank nach dem Zustand der
  genannten Module und bricht in zwei Fällen ab; der alte Container läuft dann
  unverändert weiter:
  - Ein Modul bei `--modules` ist nicht installiert oder der Datenbank
    unbekannt. Odoo würde es ohne Meldung überspringen. Zum Installieren gibt es
    `--install`.
  - Ein Modul bei `--install` ist schon installiert. Odoo 16 und 18 würden es im
    Init-Modus neu laden; dabei können Datensätze überschrieben werden, die als
    `noupdate` geschützt sind. Ein installiertes Modul wird mit `--modules`
    aktualisiert.
- Ein neues Modul, das die Datenbank noch nicht kennt, ist bei `--install`
  erlaubt; Odoo trägt es erst beim Update in die Modulliste ein.
- Kann `doup` die Datenbank nicht fragen (Image startet nicht, Datenbank nicht
  erreichbar), bricht es ebenfalls ab und nennt den Grund.
- Ein unbekannter Modulname (Tippfehler) lässt den Lauf scheitern: Odoo meldet
  `invalid module names, ignored` und hätte sonst „ok“ gesagt.
- Der Container-Einstieg `bin/boot` muss die Auswahl kennen (2.6.0 bei v16/v18,
  2.9.0 bei v19). `doup` gleicht ihn selbst ab. Bestätigt ein Image die Auswahl
  nicht, wurde alles aktualisiert: Das meldet `doup` als Warnung, und als Fehler,
  wenn Module installiert werden sollten.
- Der YAML-Schlüssel `install_modules` hat damit nichts zu tun; er gehört zu den
  Test-Restore-Playbooks.

> **Die Auswahlmaske `tui` gibt es seit dem 13.08.2026 nicht mehr.** Sie war eine
> Oberfläche für `doup` und beantwortete eine Frage, die Operatoren nicht stellen —
> `doup -s live` tat das immer schon. Welche Instanzen es gibt und wie sie
> konfiguriert sind, zeigt und bearbeitet `konsole`; den Zustand als Text liefert
> `dostat`.

Jeder Lauf landet in `~/update-history.jsonl`: wann, welches System, welcher
Modus, welches Ergebnis, welcher Kommentar.

**Protokoll jedes Laufs.** Unabhängig von `-v` schreibt jeder Lauf eine
vollständige Logdatei in den Build-Ordner der Instanz:
`~/docker-builds/<name>/update_JJJJMMTT_HHMMSS.log`. Sie enthält auch die
INFO-Zeilen, die die Konsole ohne `-v` verschweigt — für die Frage, was der
nächtliche Cron-Lauf getan hat, ist genau das der interessante Teil. Die Pfade
werden am Ende genannt, auch wenn der Lauf abgebrochen ist oder gescheitert.
Dank `.dockerignore` liegen sie außerhalb des Build-Kontexts und kosten keine
Build-Zeit.

Aufgeräumt wird beim jeweils nächsten Lauf derselben Instanz: Standard sind
**90 Tage**, einstellbar über `defaults.log_retention_days` in der YAML oder
`log_retention_days` am einzelnen Container; `0` behält alles. Gelöscht werden
ausschließlich Dateien, deren Name exakt dem Muster `update_JJJJMMTT_HHMMSS.log`
folgt — eine eigene `build.log` im selben Ordner bleibt unangetastet, und
Unterordner wie `filestore-backup/` werden nicht durchsucht. Das Alter stammt
aus dem Dateinamen, nicht aus der mtime: der Name sagt, wann der Lauf war, die
mtime nur, wann die Datei zuletzt angefasst wurde.

**Build-Cache.** Vor jedem Build lädt `odoo_build_cache.py` die Release-Archive
auf den Host nach `/opt/odoo-build-cache` und verlinkt sie in den Build-Ordner
— alle Instanzen desselben Release teilen sich denselben Bestand, gebaut wird
nur noch mit dem, was sich geändert hat. Der Cache blockiert nie einen Build:
was er nicht liefert, lädt `build_odoo.py` wie zuvor selbst. Aufräumen erledigt
der Wartungs-Cron (`gc`, 30 Tage), `~/odoo_build_cache.py stats` zeigt die
Belegung pro Release.

Derselbe Schritt hält die **Dockerfile des Build-Ordners** aktuell. Diese Datei
gehört dem Kunden — `doup` überschreibt sie nie, weil sie eigene `COPY`- und
`RUN`-Schritte tragen kann. Deshalb kam etwa der `HEALTHCHECK` vom März 2026 nie
auf älteren Installationen an. Fehlende Image-Direktiven (`HEALTHCHECK`,
`VOLUME`, `EXPOSE`) werden jetzt ergänzt, vorher wird eine `.bak_<Zeitstempel>`
geschrieben. Zusätzlich wird ein `ADD` an das `COPY` der Repository-Vorlage
angeglichen, sofern beides nachweislich dasselbe tut (einfacher lokaler Pfad —
niemals bei URL, Archiv oder Platzhalter, weil `ADD` dort lädt bzw. entpackt).
Alles, was darüber hinaus nur *abweicht*, erscheint als Warnung mit der exakten
Zeile im Abschlussblock von `doup` und bleibt Handarbeit.

Genauso wird die **`odoo.conf` des Build-Ordners** gepflegt, die aus demselben
Grund nie verteilt wird: sie enthält `admin_passwd` und `db_password`. Ergänzt
werden ausschließlich zentral verwaltete Schlüssel und nur dort, wo der Kunde
keinen eigenen Wert gesetzt hat — ein leerer Wert zählt dabei als nicht gesetzt,
weil Odoo ihn selbst so behandelt. Erster Schlüssel ist `http_interface`: Odoo 19
warnt, wenn er fehlt, und **Odoo 20 stellt den Vorgabewert auf `127.0.0.1` um**,
womit jeder Container über seinen veröffentlichten Port unerreichbar wäre. Auch
hier wird vorher eine `.bak_<Zeitstempel>` geschrieben, und der Schreibvorgang
wird verweigert, sobald sich sonst irgendeine Einstellung ändern würde.

<a id="de-sizing"></a>
### Pull-Update: der Server holt sich Updates selbst

Statt dass jemand `doup` startet, kann der Release-Manager ein Update für eine
Instanz einplanen; der Server fragt alle 5 Minuten nach (`ownerp_pull_update.py`
im Wartungs-Cron). Es braucht **keine eingehende Verbindung**. Ein Auftrag
enthält nur Daten, nie Befehle, und wird gegen den Server geprüft:
Datenbankname, gleiche Odoo-Hauptversion, Image unter dem erlaubten Präfix,
Downloads nur als `*.zip` unter einer https-Adresse. Ein Auftrag, der das nicht
erfüllt, wird gemeldet und nie ausgeführt.

1. Im Release-Manager: Instanz → Reiter Update → „Neues Update-Token“ (wird nur
   einmal angezeigt), kopieren.
2. Auf dem Server als root zwei Zeilen in `/root/.config/myodoo-docker/.env`:
   `RM_PULL_URL=https://releasemanager.example.com` und
   `RM_PULL_TOKEN_<CONTAINER>=<token>` (Containername in Großbuchstaben, jedes
   andere Zeichen als `_`, z. B. `RM_PULL_TOKEN_LIVE_ODOO`).
3. `ups`, dann `docron --no-input` (abgeschaltete Jobs notieren),
   `/root/setup-maintenance-cron.sh`, danach diese Jobs mit `docron` wieder
   abschalten — die Vorlage stellt den Zeitplan des Repositorys her.
4. Prüfen: `~/ownerp_pull_update.py --check` listet die eingerichteten
   Instanzen und spricht mit niemandem.
5. Im Release-Manager das Pull-Update für die Instanz einschalten.

Optional in derselben `.env`: `RM_PULL_MODULE_HOST` (Host, von dem die Zips kommen
dürfen; Standard: der Host des Release-Managers) und `RM_PULL_IMAGE_PREFIX`
(Standard `myodoo/`). Ohne `RM_PULL_URL` und Token tut das Skript nichts und gibt
nichts aus. Protokoll: `/var/log/ownerp-pull-update.log`. Exitcode `0` nichts zu
tun oder erledigt, `1` Auftrag gescheitert oder abgewiesen, `2` Konfigurationsfehler.

### Sizing: Worker, Speicher, PostgreSQL

Wer will, lässt `doup` die Worker-Zahl, die Speichergrenzen und die
PostgreSQL-Speicherwerte aus der Hardware des Hosts berechnen. Das ist
freiwillig: nur eine Instanz, deren Eintrag in `docker2update.yaml` einen
`sizing:`-Block hat, wird behandelt.

```yaml
containers:
  - container_name: "live-odoo"
    # ... other keys of the entry ...
    sizing:
      profile: "live"      # live | test | demo (Pflicht)
      users: 30            # optional, ganze Zahl >= 1, nur bei live sinnvoll
      workers: 6           # optional: fester Wert statt Empfehlung
```

Der Block wird mit `wizup` (Menü „Set role/sizing“), in `konsole` (Felder Role /
Concurrent users) oder von Hand gesetzt. Außer `profile` und `users` sind
diese Überschreibungen erlaubt: `workers`, `max_cron_threads`,
`limit_memory_soft_mb`, `limit_memory_hard_mb`, `db_maxconn`,
`pg_shared_buffers_mb`, `pg_max_connections` (ganze Zahlen, mindestens 1, die
`*_mb`-Schlüssel mindestens 64; ein kleinerer Wert wird mit Warnung ignoriert
und der berechnete bleibt).

Gerechnet wird für den ganzen Host mit einem Budget: Prozesse = 2 × CPU + 1,
Reserve für das Betriebssystem 1 GiB + 10 % RAM, PostgreSQL 25 % RAM (live 3 :
test 1 : demo 1), 325 MiB je Odoo-Prozess. Instanzen ohne Block zählen mit
ihrer aktuellen `odoo.conf`; geparkte Einträge (`active: false`) zählen nicht.
Beispiel 4 CPU / 16 GiB, live + test: live 5 Worker, Cron 1, Soft-Limit
1189 MiB, Hard-Limit 1600 MiB, PostgreSQL `shared_buffers` 3072MB,
`max_connections` 132.

**Eine Handänderung gewinnt.** `doup` schreibt einen Wert nur, wenn er noch dem
Wert der Repo-Vorlage entspricht, wenn er in `dosize --review NAME` angenommen
wurde oder wenn er im Block als Überschreibung steht. Jeder von Hand
gehaltene Wert wird gemeldet („key: hand X, recommended Y - unchanged“). Eine
Empfehlung für einen von Hand gehaltenen Schlüssel übernehmen: den Wert als
Überschreibung in den Block schreiben oder ihn in `dosize --review NAME`
annehmen; die Durchsicht bietet auch einen Wert wieder an, der von Hand gehalten
wird oder nach dem Schreiben durch `doup` von Hand geändert wurde. Bis zur
ersten Durchsicht schreibt `doup` nur Werte, die noch der Vorlage entsprechen,
und meldet den Rest. Der Stand liegt je Build-Ordner in
`.sizing_state.json` (per `.dockerignore` aus dem Image gehalten).

```fish
dosize                  # Bericht: Hardware, Budget, Werte je Instanz, Gründe
dosize --json           # dasselbe maschinenlesbar
dosize --review live-odoo   # fragt je Wert (y / N / q); braucht ein Terminal
dosize --cpus 8 --ram-mib 32768   # Was-wäre-wenn
```

Exit-Status von `dosize`: 0 passt, 1 über Budget oder Warnungen, 2 Konfiguration
nicht lesbar.

`doup` bricht wegen des Sizings nie ab. Fehler (nicht lesbarer Stand oder
`odoo.conf`, PostgreSQL-Rollback, fehlendes Modul, nicht lesbare Hardware)
erscheinen als ERROR-Zeile, das Update läuft mit unveränderter Konfiguration
weiter, der Lauf endet mit Exit-Status 1, und die Zusammenfassung zeigt „sizing
errors N“. Passt selbst die kleinste Besetzung nicht ins Budget, setzt der
Assistent sie trotzdem und warnt („over budget“); das ist eine WARNING und
ändert den Exit-Status von `doup` nicht. `doup -s NAME` rechnet den ganzen Host
neu und wendet nur auf NAME an. `odoo.conf` wird gleich nach dem
Release-Archiv-Schritt geschrieben, mit Sicherung `odoo.conf.bak_<Zeitstempel>`
und der Sperre, dass sich keine fremde Einstellung ändert.

PostgreSQL wird im Neustartfenster angepasst, während Odoo gestoppt ist, und
nur bei einer lokalen DB-Instanz (ein Container mit Mount auf
`/var/lib/postgresql/data`); eine externe oder gestoppte Datenbank wird mit
einer Info-Zeile übersprungen. Werte, die außerhalb von `postgresql.conf`
stehen (`ALTER SYSTEM`, Kommandozeile), bleiben als Handänderung unangetastet.
Vorher entsteht `postgresql.conf.bak_<Zeitstempel>`; bei `shared_buffers` oder
`max_connections` folgt auf `CHECKPOINT` ein `docker restart -t 120` mit bis
zu 5 Minuten Wartezeit auf `pg_isready`, andere Schlüssel werden nur neu
geladen. Jeder geänderte Schlüssel wird mit `SHOW` geprüft; wird er nicht
übernommen, stellt `doup` die Sicherung wieder her und meldet „rolled back“.
Ein zurückgerollter Wert gilt danach als Handwert und wird nicht bei jedem
`doup` erneut versucht, sondern erst nach Annahme in `dosize --review NAME` oder
als Überschreibung im Block.

Teilen sich mehrere Einträge von `docker2update.yaml` (aktiv oder geparkt) einen
DB-Container (gleicher `db_host`), lässt `doup` PostgreSQL unverändert und gibt
eine WARNING aus („database container X is shared with Y - PostgreSQL left
unchanged“), denn gestoppt ist nur das Odoo der gerade aktualisierten Instanz;
`dosize` und `chk` zeigen denselben Hinweis. Ohne root-Rechte (eingeschränkte
Stufe) ist `postgresql.conf` nicht lesbar; der Schritt wird mit der Info-Zeile
„PostgreSQL settings need root“ übersprungen, ohne Fehler.

`server-readiness.py` (`chk`) prüft nur auf Hosts mit Sizing-Block
(`odoo_sizing`; sonst SKIP): FAIL, wenn aktueller Bedarf plus PostgreSQL das RAM
übersteigen, WARN, wenn selbst die kleinste Besetzung nicht ins Budget passt
(„over budget“), der aktuelle Bedarf über dem Budget liegt
(„exceeds the budget“) oder der Plan Warnungen trägt. `pg-local-deploy.sh`
fragt die Rolle und nimmt die Speicherwerte aus der gemeinsamen Berechnung;
fällt sie aus, gelten die vier festen Profile unverändert.

<a id="de-odoo-uid-8069"></a>
### Besitzer der Odoo-Daten: UID/GID 8069

Seit 07.10.2026 legen die Images den Benutzer `odoo` mit der festen **UID/GID
8069** an. Vorher bekam er die erste freie UID des Basis-Images, meist 1000. Auf
dem Host gehört diese Nummer dem Standardbenutzer des Cloud-Images (`debian`,
`ubuntu`) oder einem Admin-Konto, deshalb zeigte `ls -l` auf den Datenordnern je
nach Server einen anderen, fremden Namen. Das Dateisystem speichert nur die
Nummer, den Namen löst `ls` über die `/etc/passwd` **des Hosts** auf.

**Umstellung pro Server, einmalig:** zuerst `ups`, dann `doup`.

1. `ups` (getScripts ≥ 9.29.0) legt als root den Host-Benutzer `odoo` mit
   UID/GID 8069 an: ohne Home, ohne Login-Shell, gesperrt. Ein vorhandenes
   `odoo` mit anderer UID (etwa von einer nativen Odoo-Installation) oder ein
   anderer Inhaber der 8069 bleibt unangetastet und steht in der
   Install-Zusammenfassung.
2. `doup` (update_docker_odoo ≥ 5.24.0, odoo_build_cache ≥ 1.7.0) ersetzt im
   Dockerfile des Build-Ordners die alte `adduser`-Zeile durch die mit
   `--uid 8069` (mit `.bak_<Zeitstempel>`). Nach dem Build und vor dem ersten
   Start prüft es `/opt/odoo/data` im neuen Image und übergibt die Daten einmal
   per `chown -R` an dessen odoo-Benutzer. In der Ausgabe erscheint das als
   `data owner uid 1000 -> 8069`. Bei großen Filestores dauert das Minuten,
   danach kostet die Prüfung pro Lauf ein kurzes `docker run`.

Prüfen:

```fish
ls -ln /opt/odoo                       # Besitzer der Datenordner als Nummer
docker exec <container> id odoo        # erwartet: uid=8069(odoo) gid=8069(odoo)
getent passwd 8069                     # erwartet: odoo:x:8069:8069:...
```

`docker exec <container> id` ohne `odoo` zeigt immer root: Der Container startet
als root und gibt erst beim Start von Odoo an `odoo` ab (siehe unten).

**Zeigt `ls -l` nach `doup` noch den alten Namen**, zuerst die Skriptversionen
prüfen (`grep -m1 SCRIPT_VERSION ~/update_docker_odoo.py ~/odoo_build_cache.py
~/getScripts.py`). Beim ersten Server lag es genau daran, dass `ups` noch nicht
gelaufen war. Liegt danach im Build-Ordner kein neues `Dockerfile.bak_…` und
meldet `doup` „missing a repository instruction … adduser“, weicht die
`adduser`-Zeile des Kunden von der Original-Zeile ab und muss von Hand angepasst
werden.

**Warum nicht `docker run --user`:** Die Images starten bewusst als root. Erst
`bin/boot` setzt die Rechte auf ein leeres Datenverzeichnis und startet Odoo per
`su - odoo`, Odoo selbst läuft also nie als root. Mit `--user` scheitert dieses
`su`, und der Container startet nicht. Die UID gehört deshalb ins Image.

**Eine andere UID wählen** (z. B. wenn ein Kunde eine eigene Benutzerverwaltung
hat): im Dockerfile des Build-Ordners beide Nummern in der `adduser`-Zeile
ändern, den Host-Benutzer anpassen, dann `doup`. Die Rechteanpassung der Daten
folgt automatisch (`data owner uid 8069 -> <neu>`). Eine Zeile mit eigener
`--uid` lässt `odoo_build_cache.py` stehen und meldet sie nicht als Abweichung
(≥ 1.7.1). Die Nummer darf auf dem Host keinem anderen Konto gehören und sollte
nicht unter 1000 liegen. `ups` meldet danach in der Zusammenfassung, dass es den
Host-Benutzer 8069 nicht anlegt, weil `odoo` schon existiert. Das ist gewollt.

```fish
# Host-Benutzer von 8069 auf z. B. 1001 umstellen (als root)
groupmod -g 1001 odoo; usermod -u 1001 -g 1001 odoo
```

<a id="de-nginx-aktuell"></a>
### nginx aus nginx.org aktuell halten

Unsere Server beziehen nginx aus dem Repository von nginx.org. Die
Standard-Automatik der Distribution fasst dieses Repository nicht an, und ein
Release-Upgrade (z. B. Ubuntu 22.04 auf 24.04) schaltet es ab. Darum prüft
`ups` bei jedem Lauf als root:

- Ist nginx die Distributionsversion (Version ohne `~`), wechselt `ups` nichts
  und meldet in der Zusammenfassung, dass sie die HTTP/2-Lücken
  (CVE-2026-123007, CVE-2026-123633) noch nicht behoben hat. Bis dahin
  `http2 off;` in der `nginx.conf` setzen, `nginx -t`, neu laden.
- Fehlt der nginx.org-Eintrag für das aktuelle Release, schreibt `ups`
  `/etc/apt/sources.list.d/nginx.list` neu (Sicherung in
  `/var/backups/myodoo-docker`; ein falscher Eintrag in einer anderen Datei wird
  auskommentiert). Dateien wie `nginx.list.distUpgrade` liest apt nicht und
  `ups` lässt sie liegen.
- Gibt es eine neuere nginx-Version, aktualisiert `ups` nginx samt installierter
  `nginx-module-*` in einem Schritt, prüft `nginx -t` und den Dienst und
  installiert bei einem Fehler die vorherige Version zurück.

Die nächtlichen Sicherheitsupdates (`server_hardening.py`, Bereich
`auto_updates`) erlauben nginx.org ebenfalls und behalten die eigene
`nginx.conf`. `chk` zeigt den Zustand als Prüfung `nginx_repo`; die Behebung ist
immer `ups`.

---

<a id="english"></a>
# Setting Up and Running Updates

<a id="en-10-step-8-set-up-updates-edupdoup"></a>
## Step 8: Set Up Updates (edup/doup)

`update_docker_odoo.py` updates the Odoo containers automatically (image
rebuild, container re-creation, module update) — driven by
`~/docker2update.yaml`:

```bash
edup    # edit the YAML (mcedit)
doup    # run the update
```

Example entry per container (template: `scripts/docker2update.yaml`):

```yaml
containers:
  - active: true
    type: "F"                        # [M]odules | [F]ull | [N]eutralize
    delay_time: 10
    container_name: "live-odoo"
    database_name: "live_odoo"
    port: "127.0.0.1:11000"
    longpolling_port: "127.0.0.1:12000"
    dockerfile_path: "$HOME/docker-builds/live-odoo/"
    docker_image_name: "odoo/live"
    db_user: "ownerp"
    db_password: "***"
    db_host: "live-db"
    volume: "--network live-db-net -v /opt/odoo/live:/opt/odoo/data"
    odoo_version: "19"
    translate: "Y"
```

Useful options: `doup --validate` (check config), `-s CONTAINER` (single
container), `-v` (verbose), `--no-cache` (build without cache). **Proxy customers:** `defaults.proxy` and
`pre_build_files` in the YAML, daemon proxy via `getScripts.py --proxy-check`.
**Test instance:** `install_modules: [eq_module_a, eq_module_b]` on the container (one line) names
modules the test playbooks (`Dockerfiles/playbooks`) install after restoring a live backup;
`doup` ignores the key. Set it with `wizup` (menu 4), in `konsole` or by hand.

### What a run does, and what remains after a failure

- **Build first, swap afterwards (since 5.27.0).** The new image is built as
  `<image>:doup-candidate` and verified while the old container keeps running.
  Only then is it tagged `:latest` and the old container stopped. If the build
  fails, `doup` reports `'<container>' was not touched` and exits 1 — the
  instance keeps running on the old state. If instead the module update fails
  after the swap, the container is **not** running; fix the cause and run
  `doup -s NAME` again.
- **Release manager unreachable (since 5.27.1):** `release manager ... FAILED`
  plus a WARNING in the closing block; the build uses the previous
  `release.file`.
- **`--no-cache`** builds without the BuildKit cache — only needed when an image
  comes out with no filesystem (usually a virus scanner, see
  [Troubleshooting](08-troubleshooting.md#en-16-troubleshooting)).
- **Progress (since 5.28.0):** during the module update the line shows a bar
  with a counter and the module being loaded. **Since 5.32.0** `cache release
  archives` shows a bar as well while archives come from the release server —
  `[███░░░] 3/345, 342 left eq_sale.zip`. On a server's first run the cache is
  empty and this step fetches the whole release; that takes minutes and is not
  a hang. With `-v`, in a pipe or under cron the output is unchanged.
- **`--type N` does not ask.** Neutralizing rewrites the database's mail
  servers, scheduled actions and interfaces; on a live system everything that
  sends stops working. `doup -s live-odoo --type N` starts at once.

### A server with no configuration at all

When both `container2backup.yaml` and `docker2update.yaml` are missing —
after a CSV deletion window, say, or on a freshly taken-over server — `ups`
reports it and, at the terminal, offers a way out directly: rebuild the
configuration from the running containers (`ownerp_migrate.py
--from-docker`), deliberately switch off the backup and build-cache jobs (for
a server that genuinely needs neither backups nor Odoo updates, such as a
developers' terminal server), or decide later. When `ups` runs unattended —
from a script, from cron, with no terminal attached — only a hint is printed
and nothing changes on its own. Switching off goes through `docron --disable
container2backup` and `docron --disable odoo_build_cache` and leaves the
schedules in place; undo with `docron --enable <job>`.

### Single systems, mode and comment

`doup` runs every active instance. A single run needs nothing but arguments:
`-s` is repeatable and stronger than `active: false` in the YAML, `--type`
overrides the mode just this once, and `--comment` lands in the run history and
in the header of the run log.

```bash
doup                                 # every active instance
doup -s live-odoo --type F           # one system, mode just this once
doup -s live-odoo,test-odoo          # several
doup -s live-odoo --comment "pulled in eq_stock"
```

### Update or install single modules only

Since `update_docker_odoo.py` 5.30.0 an update no longer has to update every
module. `--modules` names the modules Odoo updates (`-u`), `--install` the
modules it installs (`-i`). Both apply to this call only and are never written
to the YAML.

```bash
doup -s live-odoo --modules eq_stock              # only eq_stock instead of every module
doup -s live-odoo --modules eq_stock,eq_sale      # several, or repeat --modules
doup -s live-odoo --install eq_new                # install eq_new, update nothing else
doup -s live-odoo --modules all --install eq_new  # update everything and install eq_new
```

What applies:

- A container must be named with `-s`, and its type must update the database
  (F or N). Type M updates no database; `doup` then stops with a hint to
  `--type F` before anything is stopped.
- The image is rebuilt and the container swapped as always. Only the database
  step is shorter.
- Odoo also updates the modules that depend on a named one.
- Before anything is stopped, `doup` asks the database for the state of the
  named modules and stops in two cases; the old container keeps running:
  - A module passed to `--modules` is not installed or unknown to the
    database. Odoo would skip it without a message. `--install` installs it.
  - A module passed to `--install` is already installed. Odoo 16 and 18 would
    reload it in init mode, which can overwrite records protected as
    `noupdate`. An installed module is updated with `--modules`.
- A new module the database does not know yet is accepted for `--install`;
  Odoo adds it to the module list only during the update.
- If `doup` cannot ask the database (the image does not start, the database is
  unreachable), it stops as well and names the cause.
- An unknown module name (a typo) fails the run: Odoo logs `invalid module
  names, ignored` and would otherwise have reported "ok".
- The container entrypoint `bin/boot` must know the selection (2.6.0 for
  v16/v18, 2.9.0 for v19). `doup` syncs it itself. When an image does not
  confirm the selection, everything was updated: `doup` reports that as a
  warning, and as an error when modules were to be installed.
- The YAML key `install_modules` is unrelated; it belongs to the test-restore
  playbooks.

> **The `tui` selection screen was withdrawn on 13.08.2026.** It was a front end
> for `doup` and answered a question operators do not ask — `doup -s live` always
> did that. What instances exist and how they are configured is shown and edited
> by `konsole`; `dostat` gives the same state as text.

Every run is recorded in `~/update-history.jsonl`: when, which system, which
mode, which result, which comment.

**Every run leaves a log.** Regardless of `-v`, each run writes a full log into
the instance's build folder: `~/docker-builds/<name>/update_YYYYMMDD_HHMMSS.log`.
It includes the INFO lines the console withholds without `-v` — which is exactly
the interesting part when the question is what last night's cron run did. The
paths are named at the end, after an abort or a failure too. Thanks to
`.dockerignore` they sit outside the build context and cost no build time.

Cleanup happens on that instance's next run: **90 days** by default, adjustable
via `defaults.log_retention_days` in the YAML or `log_retention_days` on the
individual container; `0` keeps everything. Only files whose name matches
`update_YYYYMMDD_HHMMSS.log` exactly are ever deleted — a `build.log` of your
own in the same folder stays untouched, and subfolders such as
`filestore-backup/` are not searched. The age comes from the file name, not the
mtime: the name says when the run happened, the mtime only says when the file
was last touched.

**Build cache.** Before every build, `odoo_build_cache.py` fetches the release
archives onto the host into `/opt/odoo-build-cache` and links them into the
build folder — every instance on the same release shares one set, and a build
downloads only what actually changed. The cache never blocks a build: whatever
it does not supply, `build_odoo.py` fetches itself as before. The maintenance
cron handles cleanup (`gc`, 30 days); `~/odoo_build_cache.py stats` shows the
size per release.

The same step keeps the **build folder's Dockerfile** current. That file belongs
to the customer — `doup` never overwrites it, because it may carry its own
`COPY` and `RUN` steps. This is why, for instance, the March 2026 `HEALTHCHECK`
never reached older installations. Absent image directives (`HEALTHCHECK`,
`VOLUME`, `EXPOSE`) are now filled in, with a `.bak_<timestamp>` written first.
An `ADD` is additionally aligned with the reference's `COPY` where the two
provably do the same thing (a plain local path — never a URL, an archive or a
wildcard, since `ADD` fetches or unpacks those). Anything that merely *differs*
beyond that is reported with its exact line in the closing block of `doup` and
stays manual.

The **build folder's `odoo.conf`** is maintained the same way and for the same
reason: it is never distributed either, because it holds `admin_passwd` and
`db_password`. Only centrally managed keys are filled in, and only where the
customer set no value of their own — an empty value counts as none, because Odoo
itself treats it that way. The first managed key is `http_interface`: Odoo 19
warns when it is unset, and **Odoo 20 changes the default to `127.0.0.1`**, which
would leave every container unreachable through its published port. A
`.bak_<timestamp>` is written first here too, and the write is refused as soon as
any other setting would change.

<a id="en-sizing"></a>
### Pull update: the server fetches updates itself

Instead of someone starting `doup`, the release manager can schedule an update
for an instance; the server asks every 5 minutes (`ownerp_pull_update.py` in the
maintenance cron). **No inbound connection** is needed. A job carries data
only, never commands, and is checked against the server: database name, same
Odoo major version, image under the allowed prefix, downloads only as `*.zip`
below one https address. A job that does not pass is reported and never run.

1. In the release manager: instance → tab Update → "New update token" (shown
   once), copy it.
2. On the server, as root, two lines in `/root/.config/myodoo-docker/.env`:
   `RM_PULL_URL=https://releasemanager.example.com` and
   `RM_PULL_TOKEN_<CONTAINER>=<token>` (container name upper-cased, every other
   character `_`, e.g. `RM_PULL_TOKEN_LIVE_ODOO`).
3. `ups`, then `docron --no-input` (note which jobs are switched off),
   `/root/setup-maintenance-cron.sh`, then switch those jobs off again with
   `docron` — the template restores the repository's schedule.
4. Check: `~/ownerp_pull_update.py --check` lists the configured instances and
   talks to nobody.
5. In the release manager, enable the pull update for the instance.

Optional in the same `.env`: `RM_PULL_MODULE_HOST` (host the zips may come from;
default: the release manager's host) and `RM_PULL_IMAGE_PREFIX` (default
`myodoo/`). Without `RM_PULL_URL` and a token the script does nothing and prints
nothing. Log: `/var/log/ownerp-pull-update.log`. Exit code `0` nothing to do or
done, `1` job failed or refused, `2` configuration error.

### Sizing: Workers, Memory, PostgreSQL

If you want, `doup` computes the worker count, the memory limits and the
PostgreSQL memory settings from the host's hardware. This is opt-in: only an
instance whose entry in `docker2update.yaml` has a `sizing:` block is handled.

```yaml
containers:
  - container_name: "live-odoo"
    # ... other keys of the entry ...
    sizing:
      profile: "live"      # live | test | demo (required)
      users: 30            # optional, integer >= 1, only meaningful for live
      workers: 6           # optional: fixed value instead of the recommendation
```

Set the block with `wizup` (menu "Set role/sizing"), in `konsole` (fields Role /
Concurrent users) or by hand. Besides `profile` and `users` these overrides are
allowed: `workers`, `max_cron_threads`, `limit_memory_soft_mb`,
`limit_memory_hard_mb`, `db_maxconn`, `pg_shared_buffers_mb`,
`pg_max_connections` (integers, minimum 1, the `*_mb` keys minimum 64; a lower
value is ignored with a warning and the computed one is kept).

The calculation is host-wide with one budget: processes = 2 × CPU + 1, OS
reserve 1 GiB + 10 % RAM, PostgreSQL 25 % RAM (live 3 : test 1 : demo 1),
325 MiB per Odoo process. Instances without a block count with their current
`odoo.conf`; parked entries (`active: false`) do not count. Example 4 CPU /
16 GiB, live + test: live 5 workers, cron 1, soft limit 1189 MiB, hard limit
1600 MiB, PostgreSQL `shared_buffers` 3072MB, `max_connections` 132.

**A hand edit wins.** `doup` writes a value only when it is still the repo
template's value, when it was accepted in `dosize --review NAME`, or when it is
an explicit override in the block. Every value kept by hand is reported
("key: hand X, recommended Y - unchanged"). To adopt a recommendation for a key
kept by hand, put the value into the block as an override or accept it in
`dosize --review NAME`; the review also offers again a value that is kept by hand
or was edited by hand after `doup` wrote it. Until the first review `doup`
writes only values that still equal the template and reports the rest. The state lives per build folder
in `.sizing_state.json` (kept out of the image via `.dockerignore`).

```fish
dosize                  # report: hardware, budget, per-instance values, reasons
dosize --json           # the same, machine-readable
dosize --review live-odoo   # asks per value (y / N / q); needs a terminal
dosize --cpus 8 --ram-mib 32768   # what-if
```

`dosize` exit status: 0 fits, 1 over budget or warnings, 2 configuration
unreadable.

`doup` never aborts because of sizing. Errors (unreadable state or `odoo.conf`,
PostgreSQL rollback, missing module, unreadable hardware) appear as ERROR lines,
the update continues with the unchanged config, the run exits 1, and the summary
shows "sizing errors N". If even the minimal staffing does not fit the budget
the assistant still sets it and warns ("over budget"); that is a WARNING and
does not change `doup`'s exit status. `doup -s NAME` recomputes the whole host
and applies only to NAME. `odoo.conf` is written right after the release-archive
step, with a backup `odoo.conf.bak_<timestamp>` and a gate that no foreign
setting may change.

PostgreSQL is adjusted in the restart window while Odoo is stopped, and only for
a local database container (a container with a mount on
`/var/lib/postgresql/data`); an external or stopped database is skipped with an
info line. Values set outside `postgresql.conf` (`ALTER SYSTEM`, command line)
are kept as hand edits. A backup `postgresql.conf.bak_<timestamp>` is written
first; for `shared_buffers` or `max_connections` a `CHECKPOINT` is followed by
`docker restart -t 120` and up to 5 minutes of waiting for `pg_isready`, other
keys are only reloaded. Every changed key is verified with `SHOW`; if it was not
taken, `doup` restores the backup and reports "rolled back". A rolled-back value
is then kept as a hand value and not retried on every `doup`, only after it is
accepted in `dosize --review NAME` or made an override in the block.

When more than one entry of `docker2update.yaml` (active or parked) uses the
same database container (same `db_host`), `doup` leaves PostgreSQL unchanged
with a WARNING ("database container X is shared with Y - PostgreSQL left
unchanged"), because only the Odoo of the instance being updated is stopped;
`dosize` and `chk` show the same note. Without root (restricted tier)
`postgresql.conf` cannot be read; the step is skipped with the info line
"PostgreSQL settings need root", not an error.

`server-readiness.py` (`chk`) checks only on hosts with a sizing block
(`odoo_sizing`; otherwise SKIP): FAIL when the current need plus PostgreSQL
exceeds RAM, WARN when even the minimal staffing does not fit ("over budget"),
when the current need is above the budget ("exceeds the budget") or when the
plan carries warnings. `pg-local-deploy.sh` asks
for the role and takes its memory values from the shared calculation; if that
fails, the four fixed profiles apply unchanged.

<a id="en-odoo-uid-8069"></a>
### Owner of the Odoo data: UID/GID 8069

Since 07.10.2026 the images create the `odoo` user with the fixed **UID/GID
8069**. Before, it got the base image's first free UID, mostly 1000. On the host
that number belongs to the cloud image's default user (`debian`, `ubuntu`) or an
administrator's account, so `ls -l` on the data folders showed a different,
foreign name depending on the server. The file system stores only the number;
`ls` resolves the name through the **host's** `/etc/passwd`.

**Switching a server over, once:** first `ups`, then `doup`.

1. `ups` (getScripts ≥ 9.29.0), run as root, creates the host user `odoo` with
   UID/GID 8069: no home, no login shell, locked. An existing `odoo` with another
   UID (for example from a native Odoo installation) or another owner of 8069 is
   left alone and named in the install summary.
2. `doup` (update_docker_odoo ≥ 5.24.0, odoo_build_cache ≥ 1.7.0) replaces the
   old `adduser` line in the build folder's Dockerfile with the one carrying
   `--uid 8069` (with a `.bak_<timestamp>`). After the build and before the first
   start it checks `/opt/odoo/data` inside the new image and hands the data to
   its odoo user once with `chown -R`. The output shows this as
   `data owner uid 1000 -> 8069`. Large filestores take minutes; afterwards the
   check costs one short `docker run` per run.

Check:

```fish
ls -ln /opt/odoo                       # owner of the data folders as a number
docker exec <container> id odoo        # expected: uid=8069(odoo) gid=8069(odoo)
getent passwd 8069                     # expected: odoo:x:8069:8069:...
```

`docker exec <container> id` without `odoo` always shows root: the container
starts as root and hands over to `odoo` only when it starts Odoo (see below).

**If `ls -l` still shows the old name after `doup`**, check the script versions
first (`grep -m1 SCRIPT_VERSION ~/update_docker_odoo.py ~/odoo_build_cache.py
~/getScripts.py`). On the first server that was exactly the cause: `ups` had not
run yet. If the build folder then has no new `Dockerfile.bak_…` and `doup`
reports "missing a repository instruction … adduser", the customer's `adduser`
line differs from the original line and has to be adjusted by hand.

**Why not `docker run --user`:** the images start as root on purpose. Only
`bin/boot` sets the rights on an empty data directory and starts Odoo through
`su - odoo`, so Odoo itself never runs as root. With `--user` that `su` fails
and the container does not start. The UID therefore belongs in the image.

**Choosing another UID** (for example when a customer has their own user
management): change both numbers in the `adduser` line of the build folder's
Dockerfile, adjust the host user, then `doup`. The data follows automatically
(`data owner uid 8069 -> <new>`). `odoo_build_cache.py` leaves a line with its
own `--uid` in place and does not report it as a deviation (≥ 1.7.1). The number
must not belong to another account on the host and should not be below 1000.
`ups` then reports in its summary that it does not create the host user 8069
because `odoo` already exists. That is intended.

```fish
# Move the host user from 8069 to e.g. 1001 (as root)
groupmod -g 1001 odoo; usermod -u 1001 -g 1001 odoo
```

<a id="en-nginx-current"></a>
### Keeping nginx from nginx.org current

Our servers install nginx from the nginx.org repository. The distribution's
default automation ignores that repository, and a release upgrade (e.g. Ubuntu
22.04 to 24.04) switches it off. So on every run as root `ups` checks:

- If nginx is the distribution package (version without `~`), `ups` does not
  switch it and reports in the summary that it does not have the HTTP/2 fixes
  (CVE-2026-123007, CVE-2026-123633) yet. Until it does, set `http2 off;` in
  `nginx.conf`, run `nginx -t` and reload.
- If the nginx.org entry for the current release is missing, `ups` rewrites
  `/etc/apt/sources.list.d/nginx.list` (backup in `/var/backups/myodoo-docker`;
  a wrong entry in another file is commented out). Files such as
  `nginx.list.distUpgrade` are not read by apt, and `ups` leaves them alone.
- If a newer nginx version exists, `ups` upgrades nginx together with the
  installed `nginx-module-*` packages in one step, checks `nginx -t` and the
  service, and reinstalls the previous version if anything fails.

The nightly security updates (`server_hardening.py`, area `auto_updates`) allow
nginx.org as well and keep the local `nginx.conf`. `chk` shows the state as the
`nginx_repo` check; the fix is always `ups`.

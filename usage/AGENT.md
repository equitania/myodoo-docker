<!--
  Capability Card — generated/maintained via the `cli-capability-card` skill.
  Audience: an LLM/agent that wants to USE this toolkit. Keep it dense and current.
  Command tables extracted from `--help` output (argparse) and script headers (bash)
  on 18.12.2026 — re-extract after CLI changes. No Click introspection available:
  this repo is a multi-script admin toolkit, flag coverage is taken verbatim from
  each script's --help/usage text.
-->
# myodoo-docker — Agent Capability Card

> Server administration toolkit for Odoo-on-Docker hosts: provision a fresh
> Debian/Ubuntu server, harden it, run nginx/PostgreSQL/Odoo containers, and
> keep them updated, backed up and certificate-renewed.

- **Invoke:** scripts live in `~/myodoo-docker/scripts/`; `getScripts.py` deploys the
  operational ones to `/root/` and installs fish aliases (`dobk`, `doup`, `ngxset`, …)
- **Install:** `curl -fsSL https://raw.githubusercontent.com/equitania/myodoo-docker/2026/scripts/bootstrap.sh -o /opt/myodoo-bootstrap.sh && chmod +x /opt/myodoo-bootstrap.sh && /opt/myodoo-bootstrap.sh`
- **Version:** branch `2026`; each script carries its own version header
- **Framework:** Python argparse + bash (no Click) · **Human docs:** `docs/INSTALLATION_GUIDE.md` = the ten-step thread; the instructions themselves are one file per task in `docs/usage/` (DE/EN)

## Capabilities at a glance
- Initialize a fresh Debian/Ubuntu server: Docker CE (overlay2 pinned), nginx, certbot, UFW, fail2ban, auto-updates
- Install the operator shell environment (fish, aliases, management scripts) idempotently
- Audit and apply server hardening (UFW, fail2ban, SSH, sysctl, auditd, AIDE) with per-module control
- Deploy nginx base files + generate reverse-proxy vhosts for Odoo/other services via wizard + `nginx-set-conf`
- Deploy PostgreSQL and FastReport containers interactively (profiles, optional self-signed SSL)
- Update Odoo containers unattended from YAML (image rebuild, module update, restart)
- Let the release manager schedule an update that the server pulls itself (`ownerp_pull_update.py`, no inbound connection)
- Add an Odoo instance to the update configuration through a guided assistant that validates before it writes
- Update or install single modules instead of `-u all` (`doup -s NAME --modules/--install`)
- See the whole server on one page (`dostat`, text/JSON) or in a full-screen console that edits the configuration but starts nothing (`konsole`)
- Size workers, memory limits and PostgreSQL for the whole host from one budget (`dosize`, applied by `doup`)
- Move PostgreSQL containers to the newest patch release with backup, verification and rollback (`pgup`)
- Back up Odoo databases (SQL + filestore) with compression/encryption/streaming, and restore them
- Rebuild a test instance from the newest live backup in a chosen data state (odoodev playbooks, `generate.py`)
- Report config drift (`chk`) and mute findings that do not apply on a host (`ownerp_mute.py`)
- Rebuild lost update/backup configurations from the running containers (`ownerp_migrate.py --from-docker`)
- Share downloaded release archives between all instances of one release (`odoo_build_cache.py`)
- Renew Let's Encrypt certificates without needless nginx downtime; quarantine broken vhosts
- Wire all maintenance jobs (backup, renewal, log GDPR purge, memory cleanup) into one cron drop-in
- Perform guided Debian major-release upgrades

## Command reference

All commands run as **root** on the target server. The interactive login shell is **fish**
(`$status`, not `$?`). Flags below are verbatim from `--help` / script usage headers.

| Command | Alias | Purpose | Args / Flags |
|---|---|---|---|
| `bootstrap.sh` | — | Fresh-server baseline init (idempotent) | env: `REPO_BRANCH=2026` `REPO_URL=…` `INSTALL_NGINX=1` `INSTALL_CERTBOT=1` `INSTALL_DOCKER=1` `INSTALL_UFW=1` `INSTALL_FAIL2BAN=1` `INSTALL_UNATTENDED=1` `INSTALL_PYTHON_DEPS=1` `RUN_GETSCRIPTS=1` `SELF_INSTALL=1` (set `0` to skip) |
| `getScripts.py` | `ups` (self-updates and restarts mid-run when the repo pull brings a newer version, so one `ups` is enough; ≥ 9.43.0 follows a rewritten GitHub history by itself when HEAD is listed in `history-rewrite.map` and nothing local would be lost — otherwise it keeps the old state and names the reason) | Deploy fish config, aliases, management scripts to `/root`. Console is lean: without `-v` only server-optimization status, warnings and errors appear; every INFO line and all child output (apt, git, curl) goes to `~/getscripts.log`, and a failed command's output tail comes back on screen. On a terminal it also checks the security hardening and offers to close the gaps: if `/root/.config/myodoo-docker/.env` is missing (and no legacy `/root/.env` exists), it offers to create it (`SSH_PORT` from `sshd -T`, `ALLOWED_IP_1` from the current SSH session); then, if any hardening area is off, a menu — fix now / show the commands / later / mute one area. UFW and SSH are only applied when every established SSH connection comes from an allowlist IP, sshd listens on `SSH_PORT` and nothing else, and `ssh.socket` is inactive; otherwise it prints the commands and, on a port mismatch, the six-step port-change sequence. Docker is not subject to this gate — its `daemon.json` is written either way, but the daemon restart only runs when that apply succeeded and no container exists at all (running or stopped). Never changes the SSH port. **First run (≥ 9.34.0):** the first-run dialogue has three blocks — proxy, DNS, SSH access (fixed port + comma-separated admin addresses, writes the `.env` at once; networks rejected). When `docker` is missing right after the clone, it offers `bash <repo>/scripts/bootstrap.sh` (runs it with `RUN_GETSCRIPTS=0`; without a TTY it prints only that one command line and continues; a decline is remembered in `~/.config/myodoo-docker/bootstrap-declined` and silences the offer). As root it needs no `sudo` package; version probes run under `LC_ALL=C` | `-v/--verbose` · `--clear-cache` · `--no-cache` · `--debug` · `--dns-check` · `--proxy-check` · `--first-run` · `--reconfigure` · `--restricted` (no root: only the user's own Fish environment + the Debian packages the admin must install; asked automatically without root/passwordless sudo, remembered in `~/.getscripts_restricted`, Debian 13+ only; DNS/proxy flags exit 1 there) |
| `server_hardening.py` | — | Audit (default) / apply server hardening. Delivered to `/root/server_hardening.py` since getScripts 9.26.0 — that path in the recipes below is now literal, not aspirational | `-c/--config CONFIG` · `-a/--apply` · `-f/--force` · `-m/--module {ufw,fail2ban,ssh,sysctl,sysctl_persist,kernel_modules,docker,auto_updates,auditd,aide,nginx,ports}…` · `--json` (audit only, exclusive with `--apply`: one JSON document on stdout, writes nothing, admin IPs appear only as their `.env` comment or `ALLOWED_IP_<n>` — never the address; consumed by `server-readiness.py` and by `ups`'s offer). Modules always run in a fixed order (`ufw` before `fail2ban` before `ssh`) regardless of the order given to `-m` · `--ssh-transition begin / finish / status` (1.12.0: safe port change — the old port stays open until a login on the new one; `finish` runs on every `ups`) · `--no-reboot` |
| `deploy-nginx-base.sh` | — | Roll out shared nginx includes + maintenance page + nginx.conf (backup/validate/rollback) | `--no-main-conf` · `--dry-run` · `--src DIR` · `--dest DIR` · `--help` |
| `ngx-conf-wizard.sh` | — | Interactive builder for the `nginx-set-conf` YAML (`$HOME/docker-builds/ngx-conf/`) | interactive only (template, domain, cert, ports, "one more?" loop, optional deploy) |
| `nginx-set-conf` | `ngxset` | Generate + deploy vhosts from the wizard YAML (PyPI tool) | `--config_path=$HOME/docker-builds/ngx-conf/` (alias preset) |
| `pg-local-deploy.sh` | — | Deploy a PostgreSQL container (compose file, network, profile, optional SSL) | interactive, or since 1.6.0 `--non-interactive --name N --version V --password-file F` (0600, first line) `[--basedir D] [--user U] [--db DB] [--role live\|test\|demo\|none [--users N]] [--profile P] [--port P] [--ssl] [--pgvector] [--recreate]` — agents always use this form; an existing container without `--recreate` exits 1. Interactive prompts: container name, base dir, db user/name, password, PG version — suggests the newest from Docker Hub, Enter accepts, profile `2cpu4gb\|2cpu8gb\|4cpu16gb\|8cpu32gb`, optional host port, optional self-signed SSL, optional pgvector — default off, `y` builds `postgres-pgvector:<version>` from `postgres:<version>` + `postgresql-<major>-pgvector`; a re-deploy without pgvector exits 1 when a database already uses `vector`). Since 1.4.0 a NEW instance runs as `postgres:5432` (compose `user:`, host user created); a re-deploy keeps the PGDATA owner, older instances stay at 999. `PGDATA` is set explicitly so `postgres:18+` works with the `/var/lib/postgresql/data` mount |
| `fr-local-deploy.sh` | — | Deploy the FastReport API container (`/opt/fast-report/<name>/…`) | interactive (container name, port, registry token, image tag — suggested from the registry's tag list after the token, optional secrets), or `--non-interactive --name N --port P --token-file F [--basedir D] [--tag T] [--recreate]`: never prompts, token only from a mode-600 file or `FR_REGISTRY_TOKEN`, newest release tag when `--tag` is absent, secrets kept or generated — generated ones go to `settings/generated-credentials.txt` (0600), never to stdout; an existing container is left alone (exit 0) unless `--recreate`. The image runs as `frapi` UID 10000 (fixed at build time, entrypoint drops privileges via gosu — never add `user:`); the script only creates the host user `frapi:10000` |
| `update_docker_odoo.py` | `doup` (config: `edup`) | Update Odoo containers from `~/docker2update.yaml` (rebuild image, update DB, restart). Writes a full run log per container to `<build folder>/update_<YYYYMMDD>_<HHMMSS>.log` regardless of `-v`; the paths are listed at exit. Logs older than `log_retention_days` (YAML `defaults` or per container, 90 days default, `0` = keep forever) are removed on that instance's next run. Each container run also appends one line to `~/update-history.jsonl` (`defaults.history_retention_days`, 365 default, `0` = forever) | `-c/--config CONFIG` · `-v/--verbose` · `-s/--specific-container NAME` (repeatable, also comma-separated; **overrides `active: false`**) · `--type {M,F,N}` (runtime mode override, never written to the YAML) · `--modules NAMES` / `--install NAMES` (Odoo `-u`/`-i` for these modules instead of `-u all`; needs `-s`, type F or N; 5.30.0) · `--comment TEXT` (into the run log header and the history) · `--no-cache` (build without the BuildKit cache — for an image exported without a filesystem, usually an on-access virus scanner holding BuildKit mounts) · `--validate` · `--release-file PATH` (install exactly this release instead of asking the release manager; needs exactly one `-s`) |
| `ownerp_console.py` | `konsole` | Full-screen console (Textual): five tabs — Overview, Instances, Backup, Maintenance, System. Selecting a row opens an action menu, `[e]` the whole entry as a form. Edits `docker2update.yaml`, `container2backup.yaml` and the maintenance cron, but **owns no write path** (changes go through `ownerp_wizard.py` / `ownerp_cron.py`, facts come from `ownerp_state.py`) and **starts nothing** — no updates, backups or container operations. Without Textual it names `dostat`, `wiz`, `docron`, `doval` and stops. Replaced the withdrawn `ownerp_tui.py`/`tui` (13.08.2026; `ups` removes the old copy) | `--check` (report whether it can start) · `--home PATH` · `--version` |
| `ownerp_state.py` | `dostat` | The whole server as text: instances, backup ages and sizes, maintenance jobs, readiness checks. Jobs switched off via `docron` show as `off`, not as an error. Every source is optional — Docker down, PyYAML missing or an unreadable YAML costs one section, not the report. **Never writes.** Exit 0 clean / 1 attention / 2 broken | `--json` · `-v/--verbose` (passing checks too) · `--no-docker` · `--no-checks` · `--home HOME` |
| `ownerp_wizard.py` | `wiz` / `wizup` / `wizbk` | Guided editing of `docker2update.yaml` (`--update`, `wizup`) or `container2backup.yaml` (`--backup`, `wizbk`; bare `wiz` asks which): add an entry, or change one scalar field of an existing entry. Suggests from the file itself — next free host port across both port fields of every entry, unanimous `db_user`/`db_host`, shared build-folder pattern and image prefix; Enter takes the value in brackets. **The only tool here that writes to a customer configuration**: backup → temp file in the same directory → `ownerp_validate.py` against it → error means temp file *and* backup removed and the original left byte-identical; clean means `os.replace()`. Warnings never block. **Refuses without a TTY**, without `ownerp_validate.py`, or on an unparseable config. Scalars only, plus two single-line exceptions: the `sizing` mapping and the `install_modules` list (`wizup` menu 4; comma-separated input, empty writes `[]` into an existing field; a block-style list is refused, use mcedit); **never removes an entry**; `db_password` never echoed or shown | `--update [PATH]` (default `~/docker2update.yaml`) · `--backup [PATH]` (default `~/container2backup.yaml`) · `--version` (no flag = menu) |
| `container2backup.py` | `dobk` (config: `edbk`) | Back up Odoo DBs (SQL + filestore) + service dirs per `~/container2backup.yaml`. Exit 1 + `Backup FAILED for …` when any database got no archive (container name not found, dump failed); that database's old archives are kept. Exit 1 also when a service backup fails (its retention is then skipped). Keys: per-service `exclude:` (globs relative to `source_path`; default `["*/zips"]` for `docker_builds`; `[]` disables, an explicit list replaces; 7z/zip/gzip/zstd), `defaults.min_free_percent` (10) / `defaults.min_free_gb` (5) = free-space reserve max(total×pct, GB) checked before every DB/service backup (refusal = ERROR, item failed, old archives kept; both 0 disables; on a RAM disk (tmpfs) only the percent applies, 4.13.0). Without a usable `defaults.temp_path`, a tmpfs `/tmp` (Debian 13 default) is replaced by `/var/tmp` for staging (4.13.0). Exclusive lock `/run/lock/container2backup.lock`: a second run exits 1 and writes nothing (4.12.0) | `--sql-only` · `--only-db NAME` (repeatable; just the named databases — skips services, off-site sync and retention cleanup; unknown name refused before anything starts, 4.14.0) · `--validate` |
| `ownerp_validate.py` | `doval` | Read-only schema validation of `docker2update.yaml` and/or `container2backup.yaml` — structure, required fields, types, enums, port form, duplicate container/database names and host ports (active entries only), path existence (warning), unknown keys with a suggestion (warning), `install_modules` (list of `[a-z0-9_]+` names; a repeated name is a warning). Findings name the file and line number; never prints a `*password` value; never writes | `--update [PATH]` (default `~/docker2update.yaml`) · `--backup [PATH]` (default `~/container2backup.yaml`) · `--version` (no flag = both, at default paths) |
| `ownerp_sizing.py` | `dosize` | Sizing report: workers, cron threads, memory limits, `db_maxconn` and PostgreSQL memory per instance with a reason per value, computed for the whole host from one budget; read-only. Imported by `doup`, `wiz`, `konsole`, `chk`; `pg-local-deploy.sh` calls the CLI (`ownerp_sizing.py pg --json`). Exit 0 fits / 1 over budget or warnings / 2 config unreadable | `[--json]` `[--review NAME]` (asks per value y/N/q, needs a terminal) `[--cpus N --ram-mib M]` (what-if) |
| `ownerp_pg_update.py` | `pgup` | Update PostgreSQL containers to the newest patch release of their major version, on the Debian base they already run (never a base change: text collation would differ). Backup first (databases in `container2backup.yaml` via `container2backup.py --sql-only --only-db NAME`, others an own `pg_dump` below `<deploy dir>/pre-update/`, never deleted), then switch, verify, roll back on failure. A legacy container (`docker run`) is converted to a compose file; the old one is parked as `<name>-pre-<version>` and **never removed by the tool**. Odoo containers on the database are stopped during the switch and started after verification. If any named plan has a problem nothing starts (exit 2); a series ends at the first failure | `--container NAME` (repeatable) · `--to VERSION` · `--dry-run` · `--json` · `--no-input` · `--sizing apply\|show\|skip` · `--role live\|test\|demo` · `--db-user USER` · `--skip-backup` · `--rollback NAME [--force]` · `--config PATH` |
| `ssl-renew.sh` | — | `certbot renew`; nginx bounced only when a cert is actually due | no flags (daily cron) |
| `nginx-cert-guard.py` | — | Keep nginx up when one vhost breaks; DNS-drift early warning | mode (required): `--reconcile` \| `--check` \| `--list` \| `--restore DOMAIN` · `--start` (with --reconcile) · `--apply` (with --check) · `--dry-run` · `--nginx-conf-dir DIR` · `--state-file FILE` |
| `cleanup-weblogs.py` | — | Rotate nginx logs, GDPR purge > 7 days | `--clear-cache` (also wipe proxy/FastCGI caches — off by default) |
| `nightly-cleanup.sh` | — | Restart containers over memory threshold (Odoo→PG order) | env: `MEMORY_THRESHOLD` (default 80, percent from `docker stats`) · `DRY_RUN=1` |
| `setup-maintenance-cron.sh` | — | Install `/etc/cron.d/myodoo-maintenance` + logrotate (idempotent) | `--remove` · env: `SCRIPT_DIR=/root` · `ups` runs it once by itself when the cron file is missing and Docker is present (getScripts 9.35.0) · `--neutralise-legacy`: only comment out root-crontab lines for jobs cron.d runs (marker `#OWNERP-MOVED-TO-CRON.D# `, crontab saved to `/var/backups/myodoo-docker/crontab-root.<ts>`, prints `moved <script>: <line>`/`backup <path>`, silent when nothing to do; also done after install, and by `ups` on every run since getScripts 9.37.0; stray `/etc/cron.d` files are never touched) |
| `ownerp_cron.py` | `docron` (edit: `konsole`) | Report + guided editing of `/etc/cron.d/myodoo-maintenance`. **Bare call on a real terminal is interactive**: report, then a German numbered on/off menu (a script name is one entry even when it is two cron lines, e.g. `container2backup`). **Agents must never rely on that prompt** — always pass `--brief`/`--json`/`--set`/`--enable`/`--disable`, or `--no-input` for the plain report; every one of those (and any non-TTY invocation) skips the menu exactly as before | `--path FILE` · `--brief` · `--json` · `--no-input` (suppress the menu on a terminal) · `--set JOB --schedule EXPR` · `--enable JOB` \| `--disable JOB` (script name, with or without `.py`, switches every line of it) |
| `ownerp_pull_update.py` | — | Pull-update agent (cron, every 5 min): asks the release manager (`GET <RM_PULL_URL>/rm/api/v1/job`, Bearer token per instance) whether an update is due for an instance here, checks the job against this server, runs `update_docker_odoo.py -s <container> --release-file <file> --comment "pull update run <id>"`, reports start and finish back. Does nothing and prints nothing without `RM_PULL_URL` and a token. Delivered to `/root` by `getScripts.py` ≥ 9.33.0; config in `/root/.config/myodoo-docker/.env` | `--check` (list configured instances, contact nobody) · exit 0 nothing to do / all done, 1 job failed or refused, 2 config error |
| `server-readiness.py` | `chk` | Report config drift vs. expected server state; read-only, one fix command per finding. A host with `docron --disable container2backup` or `docron --disable odoo_build_cache` mutes the checks that job explains (`backup_recency`+`backup_config`, or `update_config`) instead of failing on a config that is missing on purpose; `resolved_dnssec` FAILs when systemd-resolved validates DNSSEC (`yes`/`allow-downgrade`), because a root key change unknown to the installed systemd turns every lookup into SERVFAIL (happened 11.10.2026 on Ubuntu 22.04); `dns_resolution` is the one check that touches the network — one `getent ahosts github.com`, and only on failure one direct query to `1.1.1.1` (FAIL; WARN on a proxy host when neither answers); `dostat`/`konsole` show the same host as `off`, not as an error. `backup_capacity` ("Backup growth") projects each archive series at full retention (avg recent archive × `retention_days` × runs/day): FAIL when the additional need exceeds free − reserve, WARN above 50 % of the filesystem or under 7 days headroom; orphaned `*_dockerbackup_*` series (prefix matches no configured db/`data_container`, e.g. after a rename) WARN with an `ls` fix, never `rm`; the duplicate-cron fix is a fish one-liner that saves and comments out the legacy root crontab lines. Nine checks run `server_hardening.py --json` once per report and share its result: `hardening_env`, `hardening_firewall`, `hardening_fail2ban`, `hardening_ssh` (FAIL when off) and `hardening_kernel`, `hardening_docker`, `hardening_updates`, `hardening_integrity`, `root_login_locked` (WARN when off) — each mutable on its own (`ownerp_mute.py hardening_firewall --reason "…"`), so a server that deviates on purpose (e.g. behind a corporate firewall) mutes only that part. SKIP when `server_hardening.py` is missing or its audit fails, never a false alarm | `--brief` (non-OK only) \| `--quiet` (silent unless WARN/FAIL; for cron) \| `--muted` (list this host's muted checks) · `--root DIR` `--home DIR` `--repo DIR` (testing) |
| `dist-upgrade-debian.sh` | — | Guided Debian major upgrade (bookworm→trixie→…) | `[CODENAME]` optional target · `--yes` |
| `check_docker_volumes.sh` | `dkvol` | List volumes + referencing containers | none |
| `ownerp_mute.py` | — | Mark a readiness finding as not applicable on this host (`/root/.config/myodoo-docker/readiness-mutes.conf`). A muted check still runs and still shows its line in the full `chk` report; it just carries no weight. The id is checked against the readiness report | `CHECK_ID --reason TEXT` (reason required) · `--unmute CHECK_ID` · `--list` · `--no-verify-id` · `--home HOME` |
| `ownerp_migrate.py` | — | Convert the legacy CSV configurations to YAML; `ups` runs it with `--quiet` on every pass. Never overwrites an existing YAML, never deletes a CSV. `--from-docker` rebuilds **both** configs from the running containers, for servers whose CSVs are already gone — opt-in, never run by `ups` | `--dry-run` · `--from-docker` · `--quiet` · `--home HOME` |
| `odoo_build_cache.py` | — | Host cache of release archives under `/opt/odoo-build-cache`, shared by all instances of one release; `doup` runs `sync` before every build. Never blocks a build — what the cache cannot supply, `build_odoo.py` downloads itself. `sync` also fills image directives the build folder's Dockerfile lacks (`HEALTHCHECK`, `VOLUME`, `EXPOSE`) and unset managed `odoo.conf` keys from the reference; passwords untouched, other deviations only reported | `sync BUILD_DIR [--reference DOCKERFILE]` · `gc [--days N] [BUILD_DIR…]` (cron Sunday 03:30, 30 days default) · `stats` |
| `docker_table.py` | `dps` / `dpsall` / `dpi` | `docker ps` / `docker images` as a readable table. Ports shortened (`127.0.0.1:11600->8069/tcp` → `11600→8069`), but every non-loopback binding stays visibly marked; images with their age, marked from 90 days, dangling ones counted. No colours without a terminal, ASCII frame without UTF-8, no truncation in a pipe | `--details` (`dpsall`) · `--images` (`dpi`) · `--no-color` · `--width N` |
| `Dockerfiles/playbooks/generate.py` | — | Write the odoodev playbooks that rebuild the test instance from the newest live backup (one per data state, see recipe). Defaults come from `docker2update.yaml` / `container2backup.yaml` | `--version {16,18,19}` (required) · `--out DIR` · `--test-container` · `--test-db-container` · `--live-container` · `--test-db` · `--live-db` · `--data-dir` · `--backup-dir` · `--backup-suffix` · `--install-modules a,b` · `--ebics`/`--no-ebics` · `--safety-backup` · `--after-restore-sql FILE` · `--anonymize-companies`/`--no-anonymize-companies` · `--update-config` · `--backup-config` · `--no-detect` (do not read the server's YAMLs) |
| `Dockerfiles/playbooks/passwort-setzen.py` | — | Store the hash of the common test password for the `passwoerter` state: asks twice, writes an Odoo-compatible pbkdf2-sha512 hash as `TEST_PASSWORD_HASH` to `/root/.config/odoodev/test-passwords.env` (0600). The password itself is stored nowhere | interactive only, no flags |
| `build_odoo.py` · `check_dockerimage_odoo.py` · `bin/boot` | — | The image build chain in `Dockerfiles/v16\|v18\|v19-odoo/`, copied into each build folder and run by `doup` — not called by hand. `check_dockerimage_odoo.py` (3.5.0) asks the release manager for the release file; `build_odoo.py` (2.8.0) downloads and extracts the release and `*custom_modules*.zip` archives; `bin/boot` (2.6.0 v16/v18, 2.9.0 v19) is the container entrypoint | `bin/boot start \| update \| neutralize`; tuning via env `BUILD_ODOO_RETRIES`, `BUILD_ODOO_RETRY_BACKOFF`, `BUILD_ODOO_FAILURE_LIMIT`, `BUILD_ODOO_ALLOW_PARTIAL` (see guardrails) |
| fish functions | `syspatch` · `cleandlog` · `prepatch` · `help` | `syspatch`: full system update and cleanup, including the AIDE baseline. `cleandlog`: empty container logs (reads the data root from `docker info`, json-file and local driver; empties, never deletes). `prepatch`: a `screen` session `sysupdate` for patching. `help` / `ownerp-help`: the command overview printed at login | `cleandlog --dry-run` |
| fish aliases | `exec-live` · `exec-test` · `odoo-shell` · `odoo-logs` · `odoo-restart` · `pg-shell` | Shells and logs of fixed container names: `exec-live`/`exec-test` → bash in `live-odoo`/`test-odoo`; `odoo-*` → container `odoo-server`; `pg-shell` → `psql -U ownerp` in `postgres-db`. Only useful where those names exist — check `dps` first | none |

Notation: `[ARG]` optional positional · `ARG` required positional · `a|b` choice · `--flag` boolean.

## Recipes

### Provision a brand-new server end to end
```bash
curl -fsSL https://raw.githubusercontent.com/equitania/myodoo-docker/2026/scripts/bootstrap.sh \
  -o /opt/myodoo-bootstrap.sh && chmod +x /opt/myodoo-bootstrap.sh && /opt/myodoo-bootstrap.sh
ups   # on a terminal: first-run dialogue (proxy, DNS, SSH port + admin IPs), bootstrap offer, cron, ONE hardening question
```
Since getScripts 9.35.0 the hardening is one question — `Härtung jetzt anwenden? (j/N)` — preceded by
what applying means (new SSH port instead of the live one, access only from `ALLOWED_IP_n`, firewall,
fail2ban, security updates *without* the nightly reboot: `--no-reboot` is always passed). A pending
port change runs `server_hardening.py --ssh-transition begin`: sshd listens on old+new port, UFW admits
both for the admin IPs, the old port closes on a later `ups` once a login over the new port from an
admin IP exists (`--ssh-transition finish`; `chk` reports "Portwechsel läuft" until then). The lockout
check keeps: every established SSH session on the allowlist, at least one `ALLOWED_IP_n`, readable
`sshd -T`/`ss`; when it blocks, firewall/fail2ban/SSH wait with one status line and the other areas are
still offered. `docker` is not subject to this check — its `daemon.json` is applied, but the daemon
restart needs that apply to have succeeded and no container to exist at all (running or stopped).
A provider firewall (Hetzner Cloud Firewall, security group) must open the new port — nothing on the
host can do that. Manual alternative, e.g. from cron/CI or to control the order by hand:
```bash
mcedit /root/.config/myodoo-docker/.env                         # SSH_PORT, ALLOWED_IP_1..n
sudo python3 /root/server_hardening.py                          # audit first — changes nothing
sudo python3 /root/server_hardening.py --ssh-transition begin   # port change + ufw/fail2ban/ssh, both ports open
sudo python3 /root/server_hardening.py --ssh-transition status  # none | pending OLD -> NEW
sudo python3 /root/server_hardening.py --ssh-transition finish  # after a login on the new port: close the old one
sudo python3 /root/server_hardening.py --apply --no-reboot      # everything else (ssh module last, keep a 2nd session open)
```
Full step-by-step walkthrough: `docs/usage/01-provisioning.md`.

### Deploy PostgreSQL + first Odoo container (live)
```bash
~/myodoo-docker/scripts/pg-local-deploy.sh       # interactive: name 'live-db', profile, version (newest suggested)
~/myodoo-docker/scripts/pg-local-deploy.sh --non-interactive --name test-db --version 17.12 --password-file /root/.config/pg.pw --role test
docker run -d -p 127.0.0.1:11000:8069 -p 127.0.0.1:12000:8072 --restart=always \
  --network live-db-net -v /opt/odoo/live:/opt/odoo/data --name=live-odoo odoo/live:latest start
curl -sI http://127.0.0.1:11000/web/health       # expect HTTP/1.1 200 OK
```
Container entrypoint accepts exactly `start | update | neutralize`.

### Add an nginx vhost for a new domain
```bash
~/myodoo-docker/scripts/deploy-nginx-base.sh     # once per server, before the first vhost
~/myodoo-docker/scripts/ngx-conf-wizard.sh       # append an entry, template eq_odoo_ssl
ngxset && nginx -t && systemctl status nginx     # deploy + verify (start manually if inactive)
```
Behind NAT: bind the **local** IP (wizard lists them), never the public DNS IP.

### Update all active Odoo containers
```bash
python3 ~/update_docker_odoo.py --validate       # config sanity check, no changes
python3 ~/update_docker_odoo.py                  # or: doup — rebuilds image, updates DB, restarts
python3 ~/update_docker_odoo.py -s live-odoo -v  # single container, verbose
python3 ~/update_docker_odoo.py -s live-odoo --modules eq_stock   # one module instead of all (5.30.0)
# Exit 1 = at least one container failed. Since 5.22.0 that includes an Odoo run that exits 0
# but logs "Failed to initialize database"/"Failed to load registry" (entrypoint before
# bin/boot 2.5.0/2.8.0 dropped Odoo's status). After a failed update the container is NOT running.
# Since 5.23.0 a container also fails - BEFORE anything is stopped - when odoo_version in
# docker2update.yaml names another Odoo version than the release (kernel archive in release.file).
# Since 5.24.0 the image's odoo user is UID/GID 8069 (was the base image's first free UID, mostly
# 1000). The first doup after that change chowns /opt/odoo/data to 8069 once, before the new image
# starts ("data owner uid 1000 -> 8069"); a 100+ GB filestore takes minutes. Do not chown back.
# getScripts >= 9.29.0 (ups, as root) creates the matching host user odoo:8069 (nologin, locked);
# an existing odoo with another UID or another owner of 8069 is left alone (install summary).
```
Per-container `type`: `F` full update · `M` modules only · `N` neutralize then update.

### Update one system ad hoc, without editing the YAML
```fish
dostat                                           # which instances exist, their mode and last run
doup -s live-odoo,test-odoo --type F --comment "eq_stock"   # this run only; the YAML is not touched
tail -3 ~/update-history.jsonl                   # what ran where, and why
```
`konsole` shows the same facts full-screen but starts no update — `doup` is the only runner.

### Update or install single modules instead of "update all" (5.30.0)
```bash
python3 ~/update_docker_odoo.py -s live-odoo --modules eq_stock          # Odoo -u eq_stock, not -u all
python3 ~/update_docker_odoo.py -s live-odoo --modules eq_a,eq_b         # repeatable / comma-separated
python3 ~/update_docker_odoo.py -s live-odoo --install eq_new            # Odoo -i eq_new, nothing else updated
python3 ~/update_docker_odoo.py -s live-odoo --modules all --install eq_new   # full update + install
```
Runtime only, never written to the YAML. Needs `-s` and type F or N (type M or no `-s` → exit 1
before anything is touched). Names: letters, digits, `_`; `--install all` is refused. The image is
still rebuilt and the container swapped. Odoo also updates modules depending on a named one.
Since 5.31.0 doup reads the states from `ir_module_module` through the new image before anything is
stopped and exits 1 (old container untouched) when a `--modules` name is not installed/unknown, or an
`--install` name is already installed/`to upgrade`/`to remove` (Odoo 16/18 would reload it in init
mode and can overwrite noupdate records). Unknown names are allowed for `--install` (new module);
a typo there fails the run in Odoo (`invalid module names, ignored`). Probe failure (DB unreachable)
also exits 1. Needs bin/boot ≥ 2.6.0 (v16/v18) / 2.9.0
(v19), synced by doup itself; an image with an older boot updates everything — WARNING, or ERROR
when modules were to be installed. Not related to the YAML key `install_modules` (test-restore
playbooks only).
`--type`, `--modules` and `--install` change nothing on disk — `active:` and `type:` in the YAML
are only the defaults. `-s` beats `active: false`, so a parked system runs when it is named.

### Size workers, memory and PostgreSQL (opt-in per instance)
```fish
dosize                                           # report: hardware, budget, values, reasons, deviations
dosize --json                                    # machine-readable
dosize --review live-odoo                        # asks per value (y / N / q); needs a terminal
dosize --cpus 8 --ram-mib 32768                  # what-if for other hardware
echo $status                                     # right after dosize: 0 fits, 1 over budget/warnings, 2 config unreadable
doup -s live-odoo                                # recompute the whole host, apply to live-odoo only
```
Only an instance whose `docker2update.yaml` entry has a `sizing:` block is sized (set it with
`wizup` > "Set role/sizing", in `konsole`, or by hand). Keys: `profile` (required: live|test|demo),
`users` (int >= 1, live), overrides `workers`, `max_cron_threads`, `limit_memory_soft_mb`,
`limit_memory_hard_mb`, `db_maxconn`, `pg_shared_buffers_mb`, `pg_max_connections` (int >= 1, the
`*_mb` keys >= 64; a lower value is ignored with a warning). Instances without a block count with
their current `odoo.conf`; `active: false` entries do not count.
- **A hand edit wins.** `doup` writes a value only if it still equals the repo template's value,
  was accepted in `dosize --review NAME`, or is an override in the block. Kept hand values are
  reported ("key: hand X, recommended Y - unchanged"). To re-adopt a recommendation for such a
  key: put the value in the block as an override, or accept it in `dosize --review NAME` (the
  review offers every value kept by hand or hand-edited after `doup` wrote it). Until
  the first review `doup` writes only template-equal values and reports the rest. State:
  `<build folder>/.sizing_state.json`.
- **`doup` never aborts because of sizing**, but sizing errors (unreadable state/conf, PostgreSQL
  rollback, missing module, unreadable hardware) are ERROR lines, the update continues with the
  unchanged config, the run **exits 1** and the summary shows "sizing errors N".
- **Over budget is a warning**, not an error: the minimal staffing is set and "over budget:
  minimal staffing needs N MiB, budget M MiB" is printed (`doup` WARNING, exit unaffected; `chk`
  `odoo_sizing` WARN, FAIL if current need + PostgreSQL > RAM; `dosize` exit 1).
- PostgreSQL is changed in the restart window, only for a local db container; external or stopped
  db containers are skipped (info). Values set via `ALTER SYSTEM`/command line stay hand edits.
  Backups `odoo.conf.bak_<timestamp>` / `postgresql.conf.bak_<timestamp>`; changes are verified
  with `SHOW`, otherwise rolled back; a rolled-back value is kept as a hand value (not retried
  by every `doup`) until accepted in `dosize --review NAME` or made an override.
- **Shared db container** (another entry, active or parked, has the same `db_host`): `doup`
  leaves PostgreSQL unchanged with one WARNING "database container X is shared with Y -
  PostgreSQL left unchanged"; `dosize` and `chk` show the same note. **Not root** (restricted
  tier): the PostgreSQL step is skipped with "PostgreSQL settings need root" (info, no error).
- `pg-local-deploy.sh` (1.5.0) asks the role and calls the CLI `ownerp_sizing.py pg --json` for
  the memory values (a role in the instance's sizing block wins over the asked one, with a note);
  on any failure the four fixed profiles apply.

### Update PostgreSQL to the newest patch release
```fish
pgup --json                                      # read-only: containers, versions, plans; one JSON document on stdout
pgup --container live-db --dry-run               # show the plan, change nothing
pgup --container live-db --no-input              # execute; without a terminal --container NAME --no-input is required
pgup --container live-db --container test-db --no-input   # series, in this order; stops at the first failure
echo $status                                     # right after pgup: 0 done or nothing to do, 1 failed and rolled back, 2 needs the operator
pgup --rollback live-db --no-input               # back to the parked old container; an update older than 7 days also needs --force
```
Bare `pgup` on a terminal shows the overview and lets the operator pick by number; without a
terminal it prints the overview and exits 0. On a terminal `--container` and `--rollback` ask once
before they change anything; without a terminal both need `--no-input` (otherwise: nothing is
changed, exit 2). `--rollback` cannot be combined with `--dry-run`, `--json` or `--container`.
`--json` never changes anything (exit 0; 2 when Docker cannot be asked or a named container is
unknown). A lost terminal (SIGHUP) or SIGTERM ends the run like Ctrl-C: Odoo is started again or the old
server is put back; the remaining output is in `~/pg-deploy/state/pgup-lost-terminal.log`. The tool
**never removes** the parked `<name>-pre-<version>` container; the operator does that later, by
name, after checking. The base image is pinned to the Debian release the container runs on.

### Validate configuration after editing either YAML
```fish
doval                                            # both configs at their default paths
python3 ~/ownerp_validate.py --update ~/docker2update.yaml
python3 ~/ownerp_validate.py --backup ~/container2backup.yaml
echo $status                                     # fish; 0 = no errors, 1 = error(s), 2 = unreadable
```
Read-only, never writes. Check the exit code, not the presence of output — warnings print on a
clean (`0`) exit too.

### Add an Odoo instance to the update configuration
```bash
wiz                                              # asks: update or backup configuration
wizup                                            # = ownerp_wizard.py --update ~/docker2update.yaml
wizbk                                            # = ownerp_wizard.py --backup ~/container2backup.yaml (databases)
```
Interactive only — it refuses without a terminal. Enter takes the suggestion in brackets; the
build folder, ports and image name are proposed from the entries already in the file. Nothing is
written until the summary is confirmed *and* the result validates; a rejection leaves the file
byte-identical and names the field to correct. In `konsole` the same write path opens as a form
(`[e]` on a row).

### Run / restrict a backup
```bash
python3 ~/container2backup.py                    # or: dobk — full SQL+filestore per YAML
python3 ~/container2backup.py --sql-only         # SQL dumps only, all databases
python3 ~/container2backup.py --sql-only --only-db live_db   # just the named database(s); --only-db is repeatable
ls -lah /opt/backups/docker                      # or: llbk
```

### Restore a live backup as a test database
Use the odoodev playbooks in `~/myodoo-docker/Dockerfiles/playbooks` (odoodev ≥ 0.75.7, ≥ 0.78.0 with `install_modules`; they
replace the withdrawn `restore-zip.sh`). Target `test-odoo`/`test-db`, source the newest
`live-odoo` backup; every state ends neutralized, cron jobs off (switched off again after the rebuild and after `install_modules`) and verified (EBICS switched off and uninstalled only with `ebics: true` / `--ebics`).
```bash
cd ~/myodoo-docker/Dockerfiles/playbooks
python3 generate.py --version 18 --out ~/playbooks   # values from docker2update/container2backup YAML
# optional extra modules after every restore: `install_modules: [eq_module_a, eq_module_b]` on the
# test container in docker2update.yaml (doup ignores it), or: generate.py ... --install-modules a,b
# real company names in the anonymizing states: generate.py ... --no-anonymize-companies (anonymize_companies: false, odoodev >= 0.80.0)
# EBICS steps are opt-in: `ebics: true` on the test container, or generate.py ... --ebics (--no-ebics wins)
mkdir -p /opt/backups/restore-tmp   # + /opt/backups/prerestore with --safety-backup
cd ~/playbooks && odoodev run neutral.yaml --dry-run && odoodev run neutral.yaml
# states: neutral anonym anonym-leer stammdaten vorlage · passwoerter
# passwoerter needs the hash of the common test password once: python3 passwort-setzen.py (asks twice)
# no safety backup by default (test is overwritten anyway); --safety-backup adds it + wiederherstellen.yaml
# /root/.config/odoodev/test-after-restore.sql (0600) runs last if present: web.base.url, FR token, admin login
```
Never mark modules `to remove` via SQL and run `-u` — doup's `-u all` resets them and
`odoo-bin -u` next to the running server deadlocks; use odoodev `server.uninstall`.

### Enable unattended maintenance (after backup YAML is configured)
```bash
~/myodoo-docker/scripts/setup-maintenance-cron.sh
```
Installs: backups 02:00 full + 14:00 `--sql-only` (ups migrates the old two-full-runs default) · ssl-renew 00:00 · cert-guard `--check --apply` 23:50 · weblog purge 03:00 · nightly cleanup 04:30 · `server-readiness.py --quiet` Monday 06:00 · `odoo_build_cache.py gc` Sunday 03:30 · `ownerp_pull_update.py` every 5 minutes (silent without `RM_PULL_URL` and a token). `ups` installs the file itself when it is missing and Docker is present; switch single jobs with `docron --disable JOB` / `--enable JOB`.

### Silence a finding that does not apply, or recover lost configurations
```fish
chk --brief                                      # non-OK findings only, each with its id and one fix command
~/ownerp_mute.py hardening_firewall --reason "corporate firewall in front"   # still runs, carries no weight
chk --muted                                      # what is muted on this host
~/ownerp_mute.py --unmute hardening_firewall
~/ownerp_migrate.py --from-docker --dry-run      # both YAMLs gone: show what the running containers would give
~/ownerp_migrate.py --from-docker                # write them (never overwrites an existing YAML)
doval                                            # then check the result
```

### Switch on the pull update for an instance
```fish
# 1. In the release manager: instance form, tab Update, "New update token" (shown once). Copy it.
# 2. On the server, as root: add two lines to the central .env with an editor
mcedit /root/.config/myodoo-docker/.env
#      RM_PULL_URL=https://releasemanager.example.com
#      RM_PULL_TOKEN_WEB1=<token>      # container_name upper-cased, every other character "_"
# 3. Fetch the scripts, then install the cron template (ups alone only delivers it)
ups
docron --no-input              # note which jobs are switched off
/root/setup-maintenance-cron.sh
docron                         # the template restores the repository schedule: switch those jobs off again
# 4. Check: lists the configured instances, contacts nobody
~/ownerp_pull_update.py --check
# 5. In the release manager: enable the pull update for the instance.
```
Optional in the same `.env`: `RM_PULL_MODULE_HOST` (host the zip files may come from, default the
release manager's host), `RM_PULL_IMAGE_PREFIX` (default `myodoo/`). The log is
`/var/log/ownerp-pull-update.log`.

### Set up a customer user without root (restricted mode, getScripts ≥ 9.27.0)
```bash
python3 ~/getScripts.py --restricted   # as the ordinary user; no sudo anywhere
```
Missing packages → prints `apt-get update` / `apt-get upgrade` / `apt-get install fish git` (+ optional
`starship zoxide fastfetch`) for the admin and exits 1; installs nothing itself. Then copies Fish/Starship/
fastfetch config into the user's home and offers `chsh`. `ups` for that user runs without sudo.
Second tier (≥ 9.28.0): if `docker info` works for the user (member of `docker`), it also copies
`update_docker_odoo.py`, `container2backup.py`, `ownerp_validate/wizard/state/migrate.py`, `docker_table.py`
to `$HOME` → `doup`, `dobk`, `edup`, `edbk`, `dostat`, `doval`, `wiz`, `dps` work; names missing
`mc python3-yaml python3-dotenv 7zip zstd gnupg` and an unwritable `/opt/backups`. Never recommend
`usermod -aG docker` without saying the group is root-equivalent. `docron`, nginx, hardening, build
cache stay root-only.

### Configure a server behind an HTTP proxy
```bash
python3 ~/getScripts.py --proxy-check   # writes fish conf.d, /etc/environment, marker, docker daemon drop-in;
                                        # no_proxy gets the same intranet defaults as doup (≥ 9.22.0)
systemctl restart docker                # maintenance window — restarts ALL containers
```
Pin the proxy in `docker2update.yaml` (`defaults.proxy`): it drives `wget`, `docker build` AND
the container itself (`docker run -e`, update_docker_odoo ≥ 5.19.0 with bin/boot ≥ 2.4.0/2.7.0) —
without it the running Odoo has no proxy and cannot register the database. The intranet bypasses
the proxy by itself (≥ 5.20.0, `bypass_intranet` default true): `no_proxy` is extended at run time
with loopback, `.local`, 10/8, 172.16/12, 192.168/16, the host's own IPv4s and the DNS search
domains (host resolv.conf + `--dns-search` in `volume`). Hand-list only short hostnames and zones
outside the search list — a domain suffix never matches an IP, and only `requests` understands
CIDR (wget/apt/urllib do not). Full walkthrough: `docs/usage/07-proxy.md`.

## Guardrails & gotchas

- **Pull update: jobs carry data, never commands.** `ownerp_pull_update.py` checks every job against this
  server (database name = the container's `database_name`, same Odoo major version, image under
  `RM_PULL_IMAGE_PREFIX`, every download a plain `*.zip` under one https base address). A job that fails is reported
  to the release manager with exit code 2 and never run (the agent itself exits 1). A lock prevents parallel runs; the token is shown once in the
  release manager. `--release-file` needs exactly one `-s` (else exit 1) and the file is validated before
  anything is touched. Without `RM_PULL_URL` or a token the agent is silent by design.
- **pgvector is a decision, not a default.** Odoo 19 Enterprise's `ai_auto_install` installs the AI
  module `ai` in every new database whenever the server offers the `vector` extension. Never swap
  a customer's DB image for `pgvector/pgvector` "to be safe"; deploy with `pg-local-deploy.sh`
  (`y` at pgvector) or Ansible `pg_vector=true` only when the customer wants AI or a restored DB
  already uses `vector`. Ansible update/rollback inherit it from the running server.
- **Destructive:** `doup` (type `F`) **stops, removes and re-creates** the target container and
  removes its image before rebuilding — a failed run leaves the system down until re-run.
  Fish aliases `dkprfa`/`dkrmv` wipe
  Docker volumes (data loss) — never use them for cleanup.
- **`--type N` on the command line asks nothing.** Neutralizing rewrites the database's mail
  servers, cron jobs and outgoing interfaces; on a live system that is an outage of everything
  that sends. No tool asks a second time — the TUI that used to name the affected databases first
  was withdrawn, and `konsole` starts no update. `update_docker_odoo.py -s live-odoo --type N` runs immediately.
  Never pass `--type N` against a production database without the operator saying so in that turn.
- **`ownerp_wizard.py` (`wiz`) is the only tool in this set that writes to a customer
  configuration.** It refuses without a TTY, so it cannot be driven from a cron job or a
  non-interactive session — for unattended edits use `mcedit`/an editor plus `doval`, not the
  wizard. This covers both `docker2update.yaml` and `container2backup.yaml`. It never removes an
  entry, and it edits scalars plus two single-line exceptions (the `sizing` mapping and the
  `install_modules` list): `pre_build_files` and `proxy` stay manual. A rejected write leaves the file byte-identical and removes its own backup, so
  the absence of a `.bak-*` after a wizard run means nothing was changed.
- **`-s` overrides `active: false`.** A container parked in the YAML runs when it is named — that
  is deliberate, and it means `-s` is not a filter over the active set but a selection in its own
  right. Check the name against `docker2update.yaml` before running, not against what is running.
- **Prerequisites:** run everything as root on the server. `deploy-nginx-base.sh` must run before
  the first vhost. `container2backup.yaml`/`docker2update.yaml` live in `/root/` (edit via
  `edbk`/`edup`). Hardening needs `/root/.config/myodoo-docker/.env` with `SSH_PORT` (mandatory).
- **Interactive prompts:** `ngx-conf-wizard.sh`, `ownerp_wizard.py`, `passwort-setzen.py` and
  `konsole` are interactive-only — do not call them from cron/CI. `pg-local-deploy.sh` (≥ 1.6.0)
  and `fr-local-deploy.sh` need `--non-interactive` there; `pgup` needs `--container NAME --no-input`;
  `docron` needs one of its flags or `--no-input`.
  `server_hardening.py --apply` prompts unless `-f/--force`; `dist-upgrade-debian.sh` unless `--yes`.
- **Hollow Docker images are an on-access virus scanner, not a Docker defect.** A scanner (e.g.
  Sophos's `soapd`) watching `/var/lib/docker` holds a BuildKit mount open past its unmount and
  leaks it; the next build step reuses a snapshot still in use — `exec /app/bin/boot: no such file
  or directory` at start, or `stat /bin/sh: no such file or directory` mid-build. Fix at the
  source: exclude `/var/lib/docker/` (trailing slash) in the scanner policy; `server-readiness.py`
  checks it (`av_docker_exclusion`). `systemctl restart docker` only releases mounts already
  leaked; `doup` already retries once with an emptied builder cache.
- **The shipped `odoo.conf` is sized for one instance per host:** `workers = 3` +
  `max_cron_threads = 2` = 5 processes at 2 GB `limit_memory_soft` each. Live + test on 4 CPU / 16 GB
  exceeds Odoo's `2 x cores + 1` and 80 % of RAM; `server-readiness.py` warns (`odoo_capacity`,
  running containers only). Lower those keys in the instance's `odoo.conf` (volume `/opt/odoo/etc`).
- **overlay2 is pinned by `bootstrap.sh` for SPEED, not safety:** the containerd store is slower
  (2.6x cold build) and its build cache does not survive `doup`'s prune. A non-overlay2 driver is a
  readiness **WARN**. After a storage-driver switch reboot the server — that is about the switch,
  unrelated to the scanner.
- **nginx pid trap:** `nginx -t` can truncate `/run/nginx.pid`; the stock nginx.org unit then fails
  `reload` (kill usage text) while the old config stays live. Use the `$MAINPID` ExecReload drop-in.
- **`pg_isready` always needs `-d`:** without it libpq falls back to the database named after the
  connecting user, and every check logs `FATAL: database "<user>" does not exist` while still
  reporting success (`PQping` counts a FATAL reply as "server accepts connections"). Use
  `-d postgres` — it exists after every initdb, whereas the configured DB does not on a re-deploy
  over existing PGDATA. Containers deployed by `pg-local-deploy.sh` < 1.2.2 carry the old check;
  a healthcheck is frozen in at creation time, so fixing it means **recreating** the container
  (`docker compose -f <deploy-dir>/docker-compose.yml up -d`) — `docker container update` cannot.
- **nginx dies during apt upgrades:** the nginx.org unit ships `Restart=no`, so a start that fails
  mid-library-swap (glibc/openssl under `apt-daily-upgrade`) leaves nginx down until a human
  notices — `Connection refused` on 80 *and* 443 while SSH still answers. `bootstrap.sh` ≥ 1.9.0
  installs a `Restart=on-failure` drop-in and pins `certbot.timer` to 03:00 (its stock ≤12h jitter
  drifts into the 06:00–07:00 apt window, and standalone renewals stop nginx). Both are applied to
  pre-existing installs when bootstrap is re-run.
- **Port bindings:** always map Odoo ports with the `127.0.0.1:` prefix — without it the LAN
  bypasses nginx/SSL. Odoo ≥ 16 uses `/websocket` (templates handle it).
- **Shell:** interactive shell is fish — `$status` not `$?`, no heredocs; run bash snippets via
  `bash -c '…'`. Scripts themselves are bash/python and run normally.
- **Hardening order:** apply the `ssh` module last, with a second open SSH session as safety net.
  `docker` module never auto-restarts the daemon; UFW rules only take effect once UFW is enabled.
- **Cloud images lock root.** `disable_root: true` in `/etc/cloud/cloud.cfg` plus a locked
  password (`passwd -S root` reports `L`) is deliberate on most cloud images, and conflicts with
  a `hardening_config.yaml` that expects `PermitRootLogin yes` — `root_login_locked` WARNs, never
  fixes it automatically (it needs a password). Fix: `passwd root` and a drop-in
  `/etc/cloud/cloud.cfg.d/99-ownerp-root.cfg` with `disable_root: false`.
- **Changing the SSH port is a transition** (getScripts 9.35.0 / server_hardening 1.12.0). When
  `SSH_PORT` in `.env` differs from the port sshd listens on, the hardening question names the
  change and `j` runs `server_hardening.py --ssh-transition begin`: sshd listens on old AND new
  port, UFW admits both for the admin IPs, fail2ban watches both. The old port closes on a later
  `ups` (or `--ssh-transition finish`) only after an established session on the new port from an
  admin IP exists. What no script can see: a provider firewall/security group in front must have
  the new port open first. `begin` refuses on a `Port` line in `sshd_config.d/`, a busy new port,
  a foreign live SSH session, no admin IPs, or a marker that contradicts `SSH_PORT`.
- **Proxy hosts:** the Docker daemon drop-in written by `--proxy-check` (getScripts ≥ 9.8.0) only
  takes effect after `systemctl restart docker` — maintenance window, restarts all containers.
  fastfetch's `publicip` module ignores `http_proxy` and is stripped automatically on proxy hosts;
  ~1 s fastfetch runtime is normal (NetIO/DiskIO sampling). Corporate firewalls often drop
  outbound traffic silently — "hangs" usually means missing proxy env, not a slow server.
  "Fehler bei der Kommunikation mit dem Wartungsserver" on database registration = the Odoo
  process has no proxy: check `docker inspect <c> --format '{{.Config.Env}}'` for `http_proxy`;
  an image built before boot 2.4.0/2.7.0 drops it at `su - odoo` even when docker run sets it.
- **`doval`/`ownerp_validate.py` warnings never flip the exit code.** Exit `0`
  means zero *errors* — warnings (missing path, unknown key, an `(inactive)`
  finding inside a parked `active: false` block) can still be printed on a
  clean exit. A script or cron job that gates on the validator must check
  `$status`/`$?` `!= 0`, never "no output" or "output contains nothing
  alarming". Exit `1` is at least one error; exit `2` means the file itself
  could not be read (missing, unparseable, or PyYAML absent) — nothing was
  actually checked.
- **Custom modules:** every `*custom_modules.zip` in the build folder is extracted into the image
  (build_odoo ≥ 2.4.0; the generic `custom_modules.zip` first, customer-specific archives
  override). Stage archives via `pre_build_files` in `docker2update.yaml`.
  build_odoo ≥ 2.8.0 also takes a lowercase stage suffix: `xy_custom_modules_test.zip`,
  `xy_custom_modules_live.zip` (pattern `custom_modules(_[a-z]+)?\.zip$`). Next to a suffixed
  archive the unsuffixed one of the same name is skipped with a WARNING (old package); two
  suffixes of one name (`_test` and `_live`) stop the build — keep one stage per build folder.
  Older build_odoo silently dropped suffixed archives: green build, old code.
- **Release-server downtime:** downloads retry transient failures (connection refused/reset,
  timeouts, 5xx) 5× with exponential backoff, ~45 s total (build_odoo ≥ 2.5.0); 404/403 fail
  immediately. Tune via `BUILD_ODOO_RETRIES` / `BUILD_ODOO_RETRY_BACKOFF`. If the build still
  aborts with `Release server '…' could not be reached`, the web service on the release host is
  down — check `systemctl status nginx` there, then rerun.
- **Release manager unreachable** (check_dockerimage_odoo ≥ 3.5.0, update_docker_odoo ≥ 5.27.1):
  `release manager ... FAILED` plus a WARNING in the closing block; the build runs on the
  previous `release.file`, which stays untouched. The error names wget's exit code, never the URL
  — run logs of older versions carry the access code in a traceback.
- **The first run on a server is slow, not hung** (update_docker_odoo ≥ 5.32.0, odoo_build_cache ≥
  1.9.0): with an empty host cache `cache release archives` fetches the whole release — minutes.
  On a terminal the step shows `[███░░░] 3/345, 342 left <archive>`; older versions showed nothing
  until the step ended. Do not cancel; under cron or `srv` there is no bar, the run log has
  `Fetching <archive> (<n>/<total>)` lines.
- **A failed build keeps the instance up** (update_docker_odoo ≥ 5.27.0): the image is built as
  `<image>:doup-candidate` and verified while the old container still serves; only then is it tagged
  `:latest` and the old container stopped. A build failure prints `'<container>' was not touched`
  and exits 1 — the instance was NOT updated, rerun once the cause is fixed. Older versions
  removed container and image first, so a failed build meant the instance was down.
- **Incomplete images:** missing module archives fail the build (build_odoo ≥ 2.6.0). All failed
  archives are listed at the end instead of surfacing one rerun at a time; 3 consecutive failures
  abort the run early (`BUILD_ODOO_FAILURE_LIMIT`) so a dead release server cannot burn the retry
  budget on hundreds of archives. `BUILD_ODOO_ALLOW_PARTIAL=1` is the deliberate opt-out and the
  only way to ship an image with modules missing.

## Machine-readable outputs
- `--json` (one JSON document on stdout, read-only): `dostat`, `docron`, `pgup`, `dosize`
  (`ownerp_sizing.py pg --json` for the PostgreSQL values), `server_hardening.py` (audit only).
  Prefer these to parsing console text.
- `~/update-history.jsonl` is the run record of `doup`: JSON Lines, one object per
  container run, newest last. Keys: `ts` (`%Y-%m-%dT%H:%M:%S`, local time), `container`,
  `database`, `mode` (`M`/`F`/`N`), `comment`, `result` (`ok`/`warnings`/`errors`/`failed`),
  `warnings`, `errors`, `duration_s`, `log` (path of that run's log, empty when it could not be
  written), `script_version`. Written after each container, so an interrupted run still leaves
  behind what it did. Read it with `jq` or `python3 -c` — never parse the console output.
- Everything else: use exit codes. `ownerp_validate.py`/`doval` (0 = no errors,
  1 = at least one error, 2 = file missing/unreadable/unparseable or PyYAML
  absent — **warnings never affect the exit code**), `update_docker_odoo.py
  --validate` and `container2backup.py --validate` (both delegate to it and
  inherit that contract), `nginx -t`, `deploy-nginx-base.sh` (non-zero on
  failed reload), `server-readiness.py` (0 = no FAIL, 1 = at least one FAIL;
  WARN/SKIP do not affect it), `dostat` (0 clean, 1 attention, 2 broken), `dosize` (0 fits,
  1 over budget or warnings, 2 config unreadable), `pgup` (0 done or nothing to do, 1 failed
  and rolled back, 2 needs the operator), `ownerp_pull_update.py` (0 nothing to do or done,
  1 job failed or refused, 2 config error), `update_docker_odoo.py` and `container2backup.py`
  (1 = at least one container/database failed).
  Logs land in
  `/var/log/{container2backup,ssl-renew,cleanup-weblogs,nightly-cleanup,nginx-cert-guard}.log`.
  `server-readiness.py` deliberately writes no log — it reports to stdout so cron mails it.

## Deeper docs
- `docs/INSTALLATION_GUIDE.md` — the ten-step thread from a fresh server to Odoo live/test (DE/EN); each step links into the guide that covers it
- `docs/usage/` — one guide per task, each bilingual and readable on its own:
  `01-provisioning.md` · `02-nginx-certs.md` · `03-postgres-odoo.md` · `04-updates.md` (incl. `wiz`) ·
  `05-backup-restore.md` · `06-maintenance.md` · `07-proxy.md` · `08-troubleshooting.md` · `09-reference.md`
- `scripts/README_BackUp.md` — backup formats, encryption, per-format restore
- `scripts/README_pg-local-deploy.md` — PostgreSQL deploy details, conf profiles, SSL
- `scripts/NIGHTLY_CLEANUP.md` — memory-threshold restart logic
- `docs/MANUAL_DOCKER_UPDATE_GUIDE.md` — manual container update fallback
- `docs/usage/09-reference.md` — complete script, alias and function reference
- `fish/README.md` — structure of the fish configuration and the most-used aliases
- `Dockerfiles/playbooks/ANLEITUNG.md` — test-restore playbooks, states and options (German)
- `docs/COMPONENTS.md` — every script with its version and feature set

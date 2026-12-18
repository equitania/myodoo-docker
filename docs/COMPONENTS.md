# Components Reference

Detailed feature lists for the scripts in this repository. Moved out of
`CLAUDE.md` on 29.08.2026, where it cost about 17.500 tokens in every request.

**Read this when:** changing one of these scripts, or when you need the exact
feature set or version of a component. For the rules that govern *how* to work
in this repository, stay in `CLAUDE.md`.

---

### Key Components

#### 1. getScripts.py (v9.43.0)
- **Purpose**: Main installation and update script
- **Features**:
  - **Follows a rewritten history on GitHub** (v9.43.0, 05.12.2026): `recover_rewritten_history()` runs when `git pull` fails because the branches diverged (stderr names a fast-forward; timeouts and network errors never trigger it). It fetches `origin/<branch>` with `+refs/heads/<b>:refs/remotes/origin/<b>` and resets onto it only when HEAD is listed in `history-rewrite.map` on that branch (`<sha256(old ID)> <new ID>`, written at rewrite time from filter-repo's commit-map by `~/.claude/scripts/history_rewrite_map.py`; forty zeros = dropped) and the new ID is part of the branch, HEAD is `refs/heads/<branch>`, no merge/rebase/cherry-pick/bisect is unfinished, nothing tracked is modified or hidden with skip-worktree/assume-unchanged, and no untracked/ignored file sits where the branch adds one. Old HEAD kept as `refs/getscripts/before-history-rewrite-<stamp>`. No map → no reset, no claim. A refused reset keeps the old warning plus the reason. The commit list now reads `before..after` instead of `HEAD@{1}..HEAD`, and after a rewrite only what follows the old HEAD's rewritten twin
  - **Carries the new backup schedule to existing servers** (v9.42.0, 19.11.2026): `migrate_backup_schedule()` turns the old second full run at 14:00 into `--sql-only`, but only when the installed cron file still carries the old template's comment and an untouched `0 14 … container2backup.py` line — a rescheduled line, extra options, a parked line or a 14:00 run an operator set back to full stay as they are. The old file is saved to `/var/backups/myodoo-docker` first; the result is byte-identical to a fresh install
  - **Leaves an SCCS-managed shell configuration alone** (v9.41.0, 19.11.2026): `sccs_manages()` skips `copy_fish_configuration()` / `copy_starship_configuration()` when the target home is not owned by root and holds `~/.config/sccs/config.yaml` (unless `fish_config` / `starship_config` say `enabled: false`); install summary `fish config: skipped`. Before, `ups` overwrote same-named conf.d files and pruned every other `NN-name.fish` in a developer's account. `/root` always gets the ownERP configuration
  - **Keeps nginx from nginx.org current** (v9.40.0, 19.11.2026): repairs the nginx.org apt source when no active entry names the current release (a release upgrade leaves only `nginx.list.distUpgrade`/`nginx.list~`), then upgrades nginx and every installed `nginx-module-*` in one apt call, checks `nginx -t` and the service, and reinstalls the previous exact versions on failure. A distribution nginx (version without `~`) is never switched, only reported with the interim mitigation. nginx counts as installed only in dpkg state `ii`; apt and dpkg run under the C locale because their output is parsed. Silent when nothing is to do
  - **Delivers `ownerp_pg_update.py`** (v9.39.0, 18.11.2026): in the `copy_scripts()` list and in `RESTRICTED_DOCKER_SCRIPTS`; fish alias `pgup` (`33-aliases-backup.fish`) and a row in the login overview
  - **Delivers `ownerp_sizing.py`** (v9.38.0, 09.11.2026): in the `copy_scripts()` list and in `RESTRICTED_DOCKER_SCRIPTS` (restricted Docker tier); fish alias `dosize` (`33-aliases-backup.fish` 2.1.0) and a row in the login overview
  - Legacy root-crontab lines neutralised on every run (v9.37.0, 09.11.2026):
    `neutralise_legacy_root_crontab()` calls
    `setup-maintenance-cron.sh --neutralise-legacy` whenever
    `/etc/cron.d/myodoo-maintenance` exists. Root-crontab lines that start a
    job the cron.d file runs actively are commented out with the marker
    `#OWNERP-MOVED-TO-CRON.D# ` (never deleted); the crontab is saved first to
    `/var/backups/myodoo-docker/crontab-root.<timestamp>`. The install report
    lists what moved and where the backup is; a clean server prints nothing.
    Stray files in `/etc/cron.d` are never changed automatically. Reason: a
    pre-2026 crontab line started every backup a second time in the same second.
  - DNS diagnosis tells a dropping provider firewall from a dead network
    (v9.36.0, 29.10.2026): when the direct UDP query to 1.1.1.1 fails,
    `direct_tcp_probe()` tries a TCP handshake to 1.1.1.1:443. Success means
    the network is up and only UDP replies are dropped — a firewall in front
    of the server that tracks TCP but not UDP (netcup SCP) — and the text
    names the rules to add there (incoming UDP from source port 53 and 123)
    plus the `dig` vs `curl` counter-check. Both failing keeps the old
    ufw/proxy hint. Found on a netcup host where `ups` blamed UFW.
  - Port change in a box (v9.35.1, 29.10.2026): `_hardening_question()`
    shows a pending SSH port change as three framed steps (old port only →
    both ports after `j` → new login, whose `ups` closes the old port);
    `_box()` falls back to ASCII when stdout cannot encode the frame. A run
    that leaves `ssh-transition` pending ends with a "Jetzt neu anmelden" box
    (`ssh -p <new>`), last on screen. `fish/config.fish` 1.1.0 refuses being
    sourced from bash/zsh with one line naming `exec fish` instead of
    `set: -g: invalid option`.
  - Guided first setup (v9.35.0, 27.10.2026): `ensure_maintenance_cron()`
    runs `setup-maintenance-cron.sh` once when `/etc/cron.d/myodoo-maintenance`
    is missing and Docker is present (never again — re-running resets
    `docron` edits). `is_fresh_server()` (Docker, zero containers, no YAML)
    silences `offer_noconfig_recovery()` and ends the run with `Noch keine
    Odoo-Instanz. Nächster Schritt: wizup`. The hardening offer is **one
    question**: `_hardening_question()` says what applying means (new port
    instead of the live one, admin addresses, firewall, fail2ban, updates
    *without* the nightly reboot — `_hardening_command()` always passes
    `--no-reboot`), then `Härtung jetzt anwenden? (j/N)`; the four-option menu,
    `PORT_CHANGE_STEPS` and the separate reboot prompt are gone, the "Später"
    line names `chk`, `--help`, `ownerp_mute.py` and the reboot command. A
    pending port change runs `server_hardening.py --ssh-transition begin`
    (which applies ufw/fail2ban/ssh with both ports open); every run starts
    with `finish_ssh_transition()`, which turns `--ssh-transition finish`'s
    one-line verdict into `ssh port: updated|ok|failed`. `_lockout_blockers()`
    keeps no-admin-IPs, unreadable sshd/ss and a foreign live session, and
    drops the port-change and `ssh.socket` blockers the transition handles;
    when it blocks, the SSH-coupled areas wait with a status line and the
    rest is still offered
  - First run on a fresh server (v9.34.0, 27.10.2026): `offer_bootstrap()`
    runs right after the clone and, when `docker` is missing, offers to run
    `scripts/bootstrap.sh` from the repository (`RUN_GETSCRIPTS=0` as the
    recursion guard, output streamed, no timeout; non-TTY prints the command
    only; outcome in the install report; a decline is remembered in
    `~/.config/myodoo-docker/bootstrap-declined`). `run_install_packages()`
    keeps an apt failure from taking the offers and reports down. The first-run dialogue gains a
    third block, `configure_ssh_access()`: SSH port and comma-separated admin
    addresses, validated (`parse_admin_addresses()`, networks rejected), the
    `.env` written at once — from `scripts/.env.example` when present, else
    `render_minimal_env()`. `probe_output()` runs every `--version` probe
    under `LC_ALL=C` (Fish 4.9 prints „Version“ under a German locale and
    counted as missing); `strip_sudo_for_root()` drops the `sudo` word in
    `run_command()` as root and `write_system_file()` replaces the direct
    `sudo tee` calls, so a root-only host without the sudo package works;
    `ensure_base_packages()` installs curl/ca-certificates before the Fish
    setup; `resolve_install_home()` is the one home resolution for scripts,
    markers and the `.env`. Migration, no-config, storage-driver and hardening
    offers run after `install_packages()` (PyYAML, python3-dotenv). A missing
    bat/7zz is INFO, not ERROR; the Fish outcome is in the install report
  - Delivers `ownerp_pull_update.py` (v9.33.0, 14.10.2026) to `/root` in
    `copy_scripts()`, next to the other management scripts
  - Hardening `.env` derived from the server (v9.32.0, 12.10.2026):
    `_offer_env_creation()` takes `SSH_PORT` from `sshd -T` and the admin IPs
    from `_ufw_admin_sources()`, which reads ufw's own `user.rules`/`user6.rules`
    (`### tuple ###` lines: allow/limit, incoming, tcp or any, the SSH port or
    every port, one source address; the hex `comment=` becomes
    `ALLOWED_IP_<n>_COMMENT`), plus the connected SSH peers. One confirmation;
    `h` falls back to the typed dialog. Networks are named, not written —
    `ALLOWED_IP` takes single addresses only. Comments are stripped of quotes,
    `#`, `$`, backticks and newlines before they go into the file
  - DNS diagnosis on a failed pull (v9.31.0, 12.10.2026): when `git pull`
    says `Could not resolve host`, `diagnose_dns_failure()` asks `1.1.1.1`
    directly (hand-built UDP query, no dig needed) and prints whether the local
    resolver or the network is at fault, with the command — changes nothing
  - DNSSEC off in systemd-resolved (v9.30.0, 12.10.2026): the DNS optimisation
    writes `DNSSEC=no` (constant `RESOLVED_DNSSEC`), and
    `ensure_resolved_dnssec_off()` corrects the `allow-downgrade` earlier
    versions left in `dns-optimization.conf` on every root pass (backup
    `.bak_<timestamp>`, then `systemctl restart systemd-resolved`; silent when
    there is nothing to do). On 11.10.2026 the DNS root key changed; systemd 249
    knew only the old one, so every host with that line answered SERVFAIL for
    every name, `ups` included
  - Host user `odoo` with UID/GID 8069 (v9.29.0, 07.10.2026):
    `ensure_odoo_host_user()` runs as root on every pass and creates the
    account that matches the images' odoo user (no home, `nologin`, locked),
    so `ls -l` on a data volume shows `odoo` instead of a bare number. It only
    creates: an `odoo` with another UID (a native Odoo installation) or another
    owner of 8069 is reported in the install summary and left alone
  - Restricted mode (v9.27.0, 29.09.2026): for a customer who will not run
    the script as root or through sudo. Without root and without
    passwordless sudo, `choose_restricted_mode()` asks once (remembered in
    `~/.getscripts_restricted`; `--restricted` for runs without a terminal)
    and `run_restricted_mode()` takes over before anything that writes
    system files — first-run setup, DNS and proxy never run. It installs
    nothing itself: missing packages are named as `apt-get` lines for the
    administrator (Debian archive only — `fish git`, plus `ca-certificates`
    if absent; optional `starship zoxide fastfetch`), then it exits 1. With
    the packages present it clones/pulls the repository into the user's
    home, copies the Fish, Starship and fastfetch configuration and offers
    `chsh`. Requires Debian 13 (Fish 4.0); Debian 12 has Fish 3.6 and no
    backport of 4.x and is refused with that reason. `import requests` is
    now optional so the mode can speak on a system without
    python3-requests; the full run stops with the package name instead.
    `ups` (1.4.0) runs `getScripts.py --restricted` without sudo for such a
    user; `ownerp-help.fish` (1.6.0) shows a restricted panel there — only
    commands that work without root; `50-prompt.fish` (1.5.0) prints it at
    shell start like the server panel.
    The old "continue without sudo? (y/N)" prompt, which ran the full setup
    half-way, is gone.
    Second tier (v9.28.0): `restricted_docker_state()` (`docker info` works →
    active; listed in the group but not in this session → pending) and
    `restricted_docker_tier()` deliver `RESTRICTED_DOCKER_SCRIPTS` (doup,
    dobk, validator, wizard, state, migrate, docker_table — nothing that
    writes system files) and name `RESTRICTED_DOCKER_PACKAGES`. Without the
    group it names `usermod -aG docker` once, with the warning that the group
    is root-equivalent. One-time hints are recorded as lines in
    `~/.getscripts_restricted`, which is created once and never rewritten.
  - `offer_security_hardening()` (v9.26.0, 28.09.2026): the hardening
    `bootstrap.sh` deliberately leaves off (UFW installed but inactive) had
    nothing on the host reminding an operator of it after the bootstrap's
    closing message scrolled away — a fresh VPS provisioned by the book on
    28.09.2026 stayed wide open (253 failed SSH logins in six hours) because
    nobody ran `server_hardening.py` a second time. Runs after
    `offer_storage_driver_mute()`, before the readiness report, so the report
    reflects whatever the operator chose. Silent unless stdin/stdout are a
    terminal, `~/server_hardening.py` exists, its `--json` audit ran, and at
    least one `hardening_*` check is non-OK and not muted. If
    `~/.config/myodoo-docker/.env` is missing (and no legacy `~/.env`
    exists), offers to create it first — `SSH_PORT` suggested from
    `sshd -T`, `ALLOWED_IP_1` from the current SSH session(s) read via `ss`,
    further IPs optional; written 0600 in a 0700 directory, every other
    template line commented out (so backups are not silently switched to
    encryption), an existing file never touched. Then a menu: fix now / show
    the commands / later / mute one area (`ownerp_mute.py <check_id>
    --reason "..."`, argument mandatory). "Fix now" applies the harmless
    modules (`sysctl sysctl_persist kernel_modules auto_updates auditd aide`)
    directly with `-f`, AIDE last so its database does not immediately
    report the other changes. `auto_updates` asks first when
    `hardening_config.yaml` has `auto_reboot: true`: a separate prompt names
    the nightly reboot time (the backup cron starts at 02:00 and a large run
    can still be going), default No — on No it is left out and its command
    printed. `fail2ban` is *not* unconditionally harmless:
    its sshd jail follows `SSH_PORT`, so it is held back — printing the
    port-change steps, or a wait note when sshd's port cannot be read —
    whenever a port change is pending or `sshd -T`'s port is unreadable;
    otherwise it applies with the harmless group. `ufw`/`ssh` only behind the
    **lockout gate**: every established SSH peer on sshd's port (`ss -tnH
    state established` — not `$SSH_CONNECTION`, which `sudo` strips) must be
    allowlisted, sshd must listen on `SSH_PORT` and *only* `SSH_PORT` (a host
    still also listening on the old port counts as a pending port change,
    not a pass — the ssh module would otherwise rewrite every `Port` line to
    the new value alone and lock out anyone still on the old one), and
    `ssh.socket` must be inactive; failing any of those prints the command
    and the reason instead, and a port mismatch prints the six-step manual
    sequence (`PORT_CHANGE_STEPS`) instead of touching anything. `docker` is
    not subject to this lockout gate at all — its `daemon.json` is applied
    either way, and the restart only runs when that apply succeeded *and* no
    container exists at all (`docker ps -aq`, not `-q`: a container stopped
    on purpose still carries `--restart=always` and would come back on the
    restart) — a failed apply is reported and skips the restart outright, a
    successful one with any container present prints a maintenance-window
    hint instead. Never changed the SSH port itself (until v9.34.0; the
    transition of v9.35.0 above does). Any failure anywhere in the
    gate — including Ctrl-C — is "skip", never a broken `ups`
  - `copy_scripts()` (v9.26.0, 28.09.2026) now also delivers
    `server_hardening.py` and `hardening_config.yaml`, so
    `/root/server_hardening.py` — the path the documentation has always
    named — actually exists. The YAML is overwritten on every `ups` like
    every other delivered file; host-specific values belong in `.env`, never
    in it
  - `self_update_and_reexec()` (v9.25.0, 15.09.2026): a newer getScripts.py
    used to keep executing the OLD code for the rest of that same `ups` run —
    `update_repository()` pulled it, but the interpreter had already loaded
    the old file, so a new feature or fix only took effect on the *next*
    `ups`. Now runs right after `ensure_proxy_environment()`, before anything
    that would otherwise happen twice (pip/uv/apt/tool installation,
    Fish/Starship setup, ...): pulls `~/myodoo-docker`, and if its
    `getScripts.py` carries a strictly newer `SCRIPT_VERSION` (parsed from
    the file text, never imported), replaces the running script atomically
    (temp file, mode preserved, `os.replace()`) and restarts via
    `os.execv()` with `GETSCRIPTS_REEXECED=1` set. Skips entirely on a fresh
    install (no repository yet), on the loop guard
    (`GETSCRIPTS_REEXECED=1`), or when the running file already IS the
    repository's own copy. `update_repository()` tracks its own pull in a
    module-level `_REPO_PULL_STATE` so a second call in the same process (or
    the same run's ordinary call site, in the process this one just
    restarted into) never hits the network twice for one `ups` — the restart
    carries the pre-pull commit hash via `GETSCRIPTS_PREV_HEAD` so the
    "Repository updated" commit list still appears exactly once. Any
    failure (repository update, unreadable/unparsable version, file replace)
    is a warning; the current process simply continues with the code it
    already had
  - `offer_storage_driver_mute()` (v9.24.0, 15.09.2026): the same
    once-per-run pattern as `offer_noconfig_recovery()` below, for a host
    that deliberately keeps a non-overlay2 Docker storage driver. Silent
    unless Docker is installed, `docker info` names a live driver that is
    neither overlay2 nor empty, `~/ownerp_mute.py` exists, the check is not
    already muted, and both stdin and stdout are a terminal. Offers: show
    the manual switch-over steps (daemon.json merge, `systemctl restart
    docker`, reboot, `doup` to rebuild images — nothing runs
    automatically) / mute `docker_storage_driver` permanently via
    `ownerp_mute.py --reason "..."` (`run_command(..., interactive=True)`)
    / decide later. Any failure anywhere in the gate (missing Docker,
    `docker info` erroring or timing out, an unreadable mutes file) is
    "skip", never a broken `ups`
  - `ensure_proxy_environment()` (v9.23.1), the very first call in `main()`:
    recovers http_proxy/https_proxy/no_proxy in `os.environ` when sudo's
    `env_reset` stripped them before the script could even start — Debian
    ships `env_keep += "http_proxy https_proxy ..."` commented out, and
    `/etc/pam.d/sudo` has no `pam_env` line, so `/etc/environment` is not
    re-read under sudo either. Sources: the marker file
    `apply_proxy_settings()` writes (`~/.getscripts_proxy`), then
    `/etc/environment` (`ETC_ENVIRONMENT`, quoted or not). Each value is
    re-validated (`validate_proxy_url`/`validate_no_proxy`); an already-set
    variable is never overwritten. `ups` (`fish/functions/linux/ups.fish`
    v1.2.0) fixes this directly with
    `sudo --preserve-env=http_proxy,https_proxy,no_proxy,...`; this is the
    fallback for a caller that does not preserve the environment, or for a
    server still one `ups` behind
  - `--proxy-check` (v9.22.0) seeds `no_proxy` with the same intranet defaults
    `update_docker_odoo.py` applies at run time — loopback, `.local`, the
    private ranges, the host's own IPv4s and its DNS search domains — and asks
    only for exceptions beyond that
  - `run_command()` (v9.22.1) takes an optional `timeout` and `env`; every git
    operation that talks to a remote (`clone`, `pull`) runs with
    `GIT_TERMINAL_PROMPT=0`, git's own low-speed abort, and a 180s
    `GIT_NETWORK_TIMEOUT`, so a stalled proxy or an invisible credential
    prompt can no longer hang `ups` forever. A failed or timed-out `git pull`
    keeps the existing checkout and warns instead of aborting the run; only
    the initial clone (no checkout to fall back on) stays fatal. The one-shot
    curl downloads (Starship, uv, zoxide, the Fish signing key, Fisher) carry
    a matching `--max-time 120`
  - `offer_noconfig_recovery()` (v9.23.0): when both YAML configurations are
    missing and the backup or build-cache job is still on, a terminal run
    offers rebuild from Docker / switch both jobs off / later; without a
    terminal one hint line and no change
  - Lean console output: without `-v` only server-optimization status,
    warnings and errors reach the screen; every INFO line and all child
    process output (apt, git, curl) go to `~/getscripts.log`. A failed command
    puts the tail of its output back on screen. `ups -v` forwards the flag
  - **Removes withdrawn scripts on every pass** (v9.18.0, 13.08.2026): `RETIRED_SCRIPTS` maps each script this project once delivered and has since withdrawn (`ownerp_tui.py`, `.ownerp_tui_default`) to the reason, and every run removes it from `$HOME` and logs what replaced it. Taking a name off `copy_scripts()` alone stopped the delivery but left the old copy behind; `cleanup_legacy.txt` runs only on a fresh Fish installation. Strictly files this project delivered — never a customer's own file
  - Installs all dependencies and tools
  - Configures the Fish shell with Starship and the ownERP aliases and functions (ZSH/Oh-My-Zsh until 7.0.0)
  - Sets up Docker management environment
  - Supports branch-specific installations
  - Includes smart version checking and caching
  - DNS configuration check and optimization
  - Detects Hetzner DNS issues with DigitalOcean
  - Supports systemd-resolved, resolvconf, and direct DNS config

#### 2. container2backup.py (v4.15.0)
- **One full backup a day** (v4.15.0, 19.11.2026): the cron template runs the full
  backup at 02:00 and `--sql-only` at 14:00 — a 12-hour recovery point for the
  data, 24 hours for attachments, about half the filestore copies on disk
  (`getScripts.py` 9.42.0 migrates existing servers). Retention always keeps the
  newest **full** archive of every database: with `retention_days` 0 or 1 the
  cleanup after a 14:00 run would otherwise delete the only archive that still
  has the filestore. Staging directories of killed runs are removed from
  `temp_path` at start, before any free-space check — only while holding the run
  lock, only `<name>_<YYYYMMDD>_<HHMMSS>[_xxxxxxxx]` directories older than one
  hour that are empty or hold `dump.sql`/`filestore`; symlinks are unlinked, never
  followed. Without the lock it only warns
- **`--only-db NAME`** (v4.14.0, 18.11.2026): repeatable; backs up just the named
  databases (no services, no off-site sync, no retention cleanup). An unknown name is refused before the lock or any
  file is created. `ownerp_pg_update.py` uses it for the backup before a
  PostgreSQL switch.
- **No staging on a RAM disk** (v4.13.0, 13.11.2026): Debian 13 mounts `/tmp`
  as tmpfs (half the RAM). The 5 GiB floor of the reserve refused every
  database backup on a host with 7.6 GiB RAM, even a 37 MiB one. Now: without
  a usable `temp_path`, a tmpfs `/tmp` is replaced by `/var/tmp` (if that is on
  disk), and on a RAM disk the reserve is `min_free_percent` only. The refusal
  names `temp_path` as a remedy. Template and `ownerp_migrate.py` 1.6.1 write
  `temp_path: /var/tmp/odoo_backup`.
- **Excludes, free-space reserve and a run lock** (v4.12.0, 09.11.2026):
  - Per-service `exclude:` — glob list relative to `source_path` (a pattern
    without `/` matches at any depth). The built-in default for the service
    `docker_builds` is `["*/zips"]`: that folder holds release archives
    hardlinked from `/opt/odoo-build-cache`, regenerable, and were zipped
    once per name (1.8 GB per copy). `exclude: []` switches the default off;
    an explicit list replaces it. Works in 7z, zip, gzip and zstd; symlinks
    are stored as links when excludes are active. The size estimate counts
    each inode once and skips excluded paths.
  - Free-space reserve: `defaults.min_free_percent` (10) and
    `defaults.min_free_gb` (5); reserve = max(total × percent, GB), checked
    before every database and service backup. A refusal is an ERROR, the item
    fails, the old archives are kept and the run exits 1. Both 0 disables it.
  - Exclusive lock `/run/lock/container2backup.lock` (fallback
    `<temp_path>`): a second run exits 1 and writes nothing. The temp dir is
    unique per run, so two runs can no longer delete each other's files.
  - A failed service backup now skips that service's retention and makes the
    run exit 1 (before: exit 0, old archives pruned anyway).
- **Encryption works for every format** (v4.11.0, 12.10.2026): GPG encrypts the
  finished archive, so `zip`, `gzip` and `zstd` are encrypted too and keep their
  format (`.tar.zst.gpg`, `.sql.zst.gpg`, …). Before, encryption was dropped for
  every format but 7z - a server with `format: zstd` and encryption switched on
  shipped plaintext archives offsite, and the streaming fallback even promised a
  7z. Without gnupg only 7z can still encrypt (its own AES); other formats are
  written unencrypted with a warning. `BACKUP_SUFFIXES` (container2backup,
  server-readiness 1.14.1, ownerp_state 1.1.3) lists every `<archive>.gpg`.
- **A database without a new archive fails the run** (v4.10.0, 12.10.2026):
  before each database, `sql_container` and `data_container` are looked up in
  `docker ps -a`; a name that does not exist is reported with the containers the
  host does have. A failed pre-check or a failed dump keeps **all** existing
  archives of that database (retention is skipped - with `retention_days: 1` a
  failing dump would otherwise delete the last good backup, and `rsync --delete`
  the remote copy), the services and rsync still run, and the run ends with
  `Backup FAILED for N database(s)` and exit 1. Before, a run whose every dump
  failed printed `Backup completed!` and exited 0.
- **Retention covers every format it writes** (v4.9.2, 12.10.2026): one
  `BACKUP_SUFFIXES` list (`.7z`, `.7z.gpg`, `.zip`, `.tar.gz`, `.tar.zst`,
  `.sql.gz`, `.sql.zst`) for both cleanup functions, mirrored by
  `server-readiness.py` and `ownerp_state.py`. Before, SQL-only backups
  (`.sql.zst`/`.sql.gz`) and encrypted ones (`.7z.gpg`) were never deleted
  and never counted — one server held 24 daily dumps (49 GB) under
  `retention_days: 1`, while `chk` reported "no archive found".
  `tests/test_backup_suffixes.py` checks every `output_file` ending
- **Purpose**: Automated backup system for Odoo deployments
- **Features**:
  - SQL + Filestore backup
  - Multiple compression formats (7z, zip, gzip, zstd)
  - Optional AES-256 encryption
  - Automatic retention management
  - Service backups (nginx, letsencrypt)
  - FastReport integration
  - `--validate` delegates to `ownerp_validate.py` (exit 2 when it is not
    installed — a backup tool must never report "cannot check" as success)
  - `check_paths()` (v4.9.0) separates a database's FastReport path problem
    from a hard path problem: the former is a per-database WARNING that
    skips only that FastReport backup (the DB dump and filestore still run);
    the latter (a service with no usable `source_path`, or an unusable
    `backup_path`/`temp_path`) still aborts a non-interactive run
  - Disk pre-flight (v4.9.1) sizes the SQL dump from table data without
    indexes (`pg_table_size`, x1.5), not `pg_database_size`; the refusal hint
    matches the mode, and leftover `<db>_<timestamp>` staging directories
    under `temp_path` are reported as a WARNING (never removed)

#### 3. update_docker_odoo.py (v5.32.0)
- **Purpose**: Automated Docker container updates for v16+ Odoo instances
  (image rebuild, container re-creation, module update), driven by
  `docker2update.yaml`
- **Sizing from the hardware** (v5.26.0, 09.11.2026): for an instance whose `docker2update.yaml` entry has a `sizing:` block, `doup` computes workers, memory limits and PostgreSQL memory via `ownerp_sizing.py` (opt-in). A hand edit wins; `-s NAME` recomputes the host and applies one instance; sizing errors are ERROR lines, never an abort, but the run exits 1 ("sizing errors N"); over budget is a WARNING. `odoo.conf` gets a `.bak_<timestamp>` and a regression gate; PostgreSQL is changed in the restart window for local database containers only, verified with `SHOW`, rolled back on failure. See `docs/usage/04-updates.md`
- **Single modules instead of "update all"** (v5.30.0, 06.12.2026): `--modules
  NAMES` updates only these modules (Odoo `-u`), `--install NAMES` installs
  modules (Odoo `-i`); install alone updates nothing else, `--modules all
  --install X` does both. Runtime only, never in the YAML. Checked before
  anything is touched (`module_selection_from_args()`,
  `module_selection_problem()`): `-s` required, type M refused, names
  `[A-Za-z0-9_]` only, `--install all` refused. Handed to the container as
  `ODOO_UPDATE_MODULES` / `ODOO_INSTALL_MODULES` on the two update runs only;
  `ODOO_INSTALL_MODULES` is passed even when empty, so an `ENV` in a customer
  image cannot install anything; without a selection the command is
  byte-identical. Odoo's `invalid module
  names, ignored` fails the run; an image whose `bin/boot` does not print
  `module selection:` updated everything - WARNING, ERROR when modules were to
  be installed. Recorded in the run log header and as `modules` in the history
- **Module states checked first** (v5.31.0, 06.12.2026): with a selection,
  `check_module_states()` starts the verified candidate image once (instance
  volume flags, `--entrypoint python3`, no `--name`/`-p`, password only as
  `-e PGPASSWORD`) and reads `ir_module_module` via psycopg2
  (`MODULE_STATES_PROBE`, answer line `MODULE_STATES {json}`). Runs after
  `verify_built_image()` and before `promote_candidate_image()`, so a refusal
  discards the candidate and leaves the old container running.
  `module_state_refusals()`: `--modules` needs `installed`/`to upgrade`;
  `--install` refuses `installed`/`to upgrade`/`to remove` (Odoo 16/18 would
  re-init it and can overwrite noupdate records) and accepts unknown names (new
  module). No readable answer = refusal. `--modules all` alone asks nothing
- **First run without errors** (v5.29.0, 27.11.2026): when Docker says the
  container does not exist (`docker container inspect` → "No such container"),
  the `stop`/`remove` steps print `skipped (no container yet - first run)`
  instead of counting two errors. Any other answer, including Docker not
  responding, runs both steps as before (`container_missing()`)
- **Progress bar for the release download** (v5.32.0, 18.12.2026): the
  `cache release archives` step had no display at all — on a first run, with
  the host cache empty, it fetched the whole release for minutes and looked
  hung. It now shows a spinner and, while archives are fetched,
  `[███░░░] 3/345, 342 left <archive>` (`ArchiveProgress`, read from the
  `Fetching <archive> (<n>/<total>)` lines of `odoo_build_cache.py` ≥ 1.9.0,
  which runs under `python3 -u` so they arrive live). A warm cache keeps the
  bare spinner
- **Progress bar for the module update** (v5.28.0, 23.11.2026): in the quiet
  display the `update odoo` step shows `[████░░░░] 123/345 | sale_stock` instead
  of the bare spinner, read from Odoo's own `Loading module <name> (<n>/<total>)`
  lines (`ModuleProgress`). Terminal only; every other step keeps the spinner,
  `-v` and cron output are unchanged
- **An unreachable release manager is a WARNING in the closing block** (v5.27.1,
  23.11.2026): the build runs on the previous `release.file`, which
  `check_dockerimage_odoo.py` ≥ 3.5.0 keeps in place; before, only a debug-level
  "continuing anyway" said so
- **Build first, swap afterwards** (v5.27.0, 20.11.2026): the new image is built
  under the tag `<image>:doup-candidate` while the old container keeps serving,
  checked by `verify_built_image()`, and only then tagged as `<image>` (`:latest`).
  The old container is stopped and removed after that, right before the database
  update; the old image is no longer removed by name (`docker rmi`) - once its
  container is gone it is untagged and `clean_docker_system()` prunes it. A failed
  or hollow build leaves the instance running on its previous image and prints
  `BUILD_FAILED_KEPT_ADVICE`; before, container and image were removed first and
  every failed build was an outage (demo server 20.11.2026, a download dropped
  for seconds). The host needs room for both images during the build
- **Features**:
  - **`--release-file PATH`** (v5.25.0, 14.10.2026): installs exactly this
    release instead of asking the release manager (skips
    `check_dockerimage_odoo.py` and `release.txt`). Needs exactly one `-s`
    (else exit 1). `release_file_problem()` validates the file before anything
    is touched: line 1 an http(s) base URL, line 2 an image reference, every
    other line a plain zip name, no path. `apply_release_file()` keeps the old
    `release.file` as `release.file-<timestamp>`, sets Dockerfile line 1 to
    `FROM <image>` and updates the `# Date` line 4. Used by
    `ownerp_pull_update.py`; without the flag nothing changes
  - **Data volume follows the image's odoo UID** (v5.24.0, 07.10.2026): the
    odoo user is pinned to UID/GID 8069 in the Dockerfiles; before, it was the
    base image's first free UID (mostly 1000, on the host the cloud image's
    `debian`/`ubuntu` user). After the build and before the new image first
    starts, `align_data_ownership()` runs a short probe inside the new image
    with the instance's `volume` flags (bind mount or named volume alike) and,
    when `/opt/odoo/data` or one of its direct entries belongs to another UID,
    a one-time `chown -R` to the image's odoo user. `bin/boot` cannot do this:
    it changes ownership only on an empty data directory. A failed chown is an
    error with the manual command, not an abort - the old container is gone by then
  - **`odoo_version` is checked against the release** (v5.23.0, 30.09.2026):
    right after the release file is fetched and before anything is stopped or
    removed. The kernel archive in `release.file` names the release's Odoo
    version; a different `odoo_version` stops that container with an error when
    the build scripts of the release's version exist (`v<N>-odoo`), and is a
    warning when they do not (a v17 instance has to borrow a neighbour's)
  - **A failed Odoo update is a failed update** (v5.22.0, 30.09.2026): the update
    and neutralize runs fail when their output carries `Failed to initialize
    database` or `Failed to load registry`, even at exit status 0 — an image
    built with `bin/boot` before 2.5.0 (v16/v18) / 2.8.0 (v19) drops Odoo's
    status. The newer entrypoint returns it. After a failed update the
    container is not started, and the run says so
  - Full run log per container in the build folder, with configurable
    retention (`log_retention_days`, default 90 days)
  - Run history in `~/update-history.jsonl` (one line per container run,
    `defaults.history_retention_days`, 365 default, 0 = forever)
  - `-s` repeatable/comma-separated and stronger than `active: false`
  - `--type M|F|N` overrides the YAML mode for one run, `--comment TEXT` is
    recorded in the history and the run log header
  - Proxy support (`defaults.proxy`, `pre_build_files`): wget, `docker build`
    (`--build-arg`) and, since v5.19.0, the container itself (`docker run -e`
    on update/neutralize/start — needs bin/boot ≥ 2.4.0/2.7.0, which whitelists
    the proxy names across `su - odoo`). Since v5.20.0 the intranet bypasses
    the proxy by itself: `augment_no_proxy()` adds loopback, `.local`, the
    private ranges, the host's own IPv4s and the DNS search domains (host +
    `--dns-search`) to `no_proxy`; `bypass_intranet: false` turns that off.
    Calls `odoo_build_cache.py sync` before the build
- **Hollow-image advice names the real cause** (v5.21.0, 15.09.2026): an
  on-access virus scanner (e.g. Sophos's `soapd`) holding BuildKit mounts on
  `/var/lib/docker`, fixed by excluding `/var/lib/docker/` in the scanner
  policy — checked by `server-readiness.py` (`av_docker_exclusion`). Texts
  only; the automatic retry is unchanged
- **A successful build is not a usable image** (v5.13.0, 14.08.2026).
  `verify_built_image()` runs the built image's own entrypoint through
  `test -x` before the update step. A build can export a **hollow** image
  (cause found 04.09.2026: an on-access virus scanner leaking BuildKit
  mounts, see above — not moby/moby#52431 as first assumed): every step
  `CACHED`, two seconds total, plausible size, and not one file present at
  runtime. The container
  then restart-loops with `exec /app/bin/boot: no such file or directory`,
  which reads like a Dockerfile bug and is not one — seen on one customer
  server on 16.07.2026 and again on 14.08.2026
- **Since v5.27.0 it keeps the instance up.** The image is checked under its
  candidate tag while the old container still runs, so a hollow image is never
  promoted and the instance keeps its previous image. Up to v5.26.0 the previous
  image was deleted *before* the build, and this check could only name the outage
  where it happened instead of a cryptic runtime error half a minute later
- **It is SPORADIC, and one automatic retry is the answer** (v5.16.0,
  17.08.2026). This is the single most useful fact about the defect and the
  hardest-won: on one server it appeared in **both** shapes within an hour — the
  build failing on `exec: "/bin/sh": stat /bin/sh: no such file or directory`,
  and a "successful" build whose image `verify_built_image()` found empty — and a
  **plain rebuild succeeded right after each of them**. The build step therefore
  retries **once**, and only when `build_looks_hollow()` matches the signature: a
  Dockerfile error, a full disk or a timed-out download must not be repeated,
  that would burn the same minutes twice before the real message. Giving up on
  the first attempt skips the update (since v5.27.0 the instance keeps its old
  image; up to v5.26.0 it was an outage) — that is what this buys
- **Do not build an escalation ladder out of a handful of runs.** During that
  incident three explanations were proposed and all three died: sibling
  containers running during the build, a poisoned build cache, a broken base
  image. A reboot of a production host was recommended for something a retry
  fixed. What survives as evidence: `docker builder prune -af` and `--no-cache`
  both failed to help while `systemctl restart docker` did — so the daemon's
  overlay mounts are the better suspect than the cache, and the pin does not
  cover them. But that is the second step, after the retry. Resolved on
  04.09.2026: the mounts were leaked by an on-access virus scanner; the
  restart only released them until the next build
- **A warning for a correct state is silenced, not hidden** (v5.16.0).
  `update-ca-certificates` runs `openssl rehash` over `/etc/ssl/certs`, where
  Debian also keeps the bundle `ca-certificates.crt`; rehash needs one
  certificate per file and skips the bundle on **every** run — including the runs
  that reported `2 added, 0 removed` and whose certificates then verified an LDAP
  connection. `BENIGN_CHILD_NOISE` keeps `classify_line()` from counting it, so
  the recap does not carry a permanent warning on every build that touches the
  trust store. The line still appears in the build log verbatim. The list is
  deliberately tiny and a test holds it that way: each entry silences a warning
  forever, so it may only hold lines whose harmlessness is established
- **A pinned overlay2 storage driver does not prevent it.** That server had
  `{"storage-driver": "overlay2"}` in `daemon.json` and a classic image store —
  `containerd` appeared only as a runtime, which is normal since Docker 20. The
  defect sits in the mounts of the running daemon, which the pin does not cover.
  Reading `Storage Driver: overlay2` as "not affected" is the wrong conclusion,
  and it was drawn once
- **The cleanup after a build no longer touches containers** (v5.15.0,
  17.08.2026). `clean_docker_system()` ran `docker system prune -f`, which also
  removes every **stopped container** and unused network on the host — with no
  project filter of any kind, in a script whose own repository rule forbids
  exactly that. On 17.08.2026 it deleted two of a customer's Odoo containers:
  one had been stopped by hand a minute earlier for a diagnostic test, and the
  prune after the next build took it. A container stopped for any unrelated
  reason — another project, a manual `docker stop`, a crash awaiting diagnosis —
  goes the same way. Now `docker image prune -f` plus `docker builder prune -f`:
  same space reclaimed (the 296 MB of that run were image layers), no containers,
  no networks. Never `-af` on the builder — that would discard the cache that
  makes a warm build take a second instead of half a minute
- **`dmesg` names it, but the count is not a warning signal**:
  `overlayfs: lowerdir is in-use as upperdir/workdir of another mount, accessing
  files from both mounts will result in undefined behavior`. It appears with
  mount activity — a daemon restart plus a rebuild added 30 lines on a healthy
  system — so a rising count proves nothing and a steady one guarantees nothing.
  The reliable check is the image probe, not the kernel log
- **No entrypoint means no verdict**: an installation may drive its container
  through `CMD` alone, and failing that build would be a worse failure than the
  one being guarded against
- **`--no-cache`** forces a cache-free build, which is the fix for the above
  once the cache is the suspect
- **It no longer writes to the customer's configuration at all** (v5.14.0,
  17.08.2026). Until then every run appended
  `--dns 1.1.1.1 --dns 8.8.8.8 --dns 9.9.9.9` to any `volume` string that had no
  `--dns`, and wrote that back into the YAML. The premise in the code —
  "containers do NOT inherit host DNS" — was simply wrong: Docker copies the
  host's `/etc/resolv.conf` into every container, filtering loopback addresses,
  so the default was already right. On a server with an internal DNS zone the
  injection was actively harmful: the container could never resolve the
  customer's AD or LDAP names. And *adding* the internal servers alongside does
  not fix it — an NXDOMAIN from a public resolver listed first is a valid,
  authoritative answer, so nothing asks the next one. Explicit `--dns` and
  `--dns-search` in `volume` remain the way to override, unchanged
- **`save_updated_config()` went with it**, and with it the last
  string-replacement write path in this script. Configuration changes belong to
  `ownerp_wizard.py` and the console, which have backup, temp file, validation
  and an atomic replace. `--dns-optimize` is gone as well
- **`ca-certificates/` in the build folder** (17.08.2026). The repository
  Dockerfiles carry `COPY ca-certificates/ /usr/local/share/ca-certificates/`
  and `RUN update-ca-certificates`, placed after `USER 0` because
  `update-ca-certificates` writes to `/etc/ssl/certs` and would fail as `odoo`.
  The directory ships empty; a README keeps it in git and explains the rest.
  It exists because Odoo's `auth_ldap` builds `ldap://host:port` and calls
  `start_tls_s()` while setting **no** TLS options at all — an LDAP/AD server
  whose certificate comes from an internal CA therefore fails with
  `unable to get local issuer certificate` (OpenSSL verify code 20, *not* 18
  self-signed). **The host's trust store does not apply inside the container**:
  the host can verify the very same connection successfully while the container
  cannot, which is what makes this hard to place. Pair it with
  `pre_build_files: [{source: "/usr/local/share/ca-certificates", target: "."}]`
  so the host store stays the single source of truth
- **That Dockerfile change reaches new installations only, and deliberately
  says nothing to the others.** `ADDITIVE_KEYWORDS` in `odoo_build_cache.py`
  covers `VOLUME`, `HEALTHCHECK` and `EXPOSE` — never `COPY`, which is the safe
  behaviour: inserting the `COPY` into an existing build folder that has no
  `ca-certificates/` directory would break every build there. But the reference
  comparison reports every repository instruction a customer's Dockerfile lacks,
  so without further ado these two lines would produce two permanent warnings on
  every server that has no internal CA. `OPTIONAL_INSTRUCTIONS` in
  `odoo_build_cache.py` v1.6.0 exempts them (see there). An existing
  installation is patched by hand when it needs them — together with the
  directory, because the `COPY` fails without it

#### 4. odoo_build_cache.py (v1.9.0)
- **Purpose**: Host-side cache of Odoo release archives, shared by every instance
- **Why**: `build_odoo.py` runs inside the build container and re-downloads all
  several hundred archives on every build; the Docker layer holding them is
  removed by the `docker system prune -f` after each `doup`
- **Cache key is the file name** — release archives carry their version, so a
  name that is present is by definition the right content (no revalidation)
- **Download progress** (v1.9.0, 18.12.2026): `sync` counts the archives the
  cache does not hold yet and prints `Fetching <n> of <m> archive(s) from the
  release server`, then `Fetching <archive> (<i>/<n>)` before each download —
  doup ≥ 5.32.0 turns these into its progress bar. A warm cache prints none
- **An archive listed twice in `release.file`** (v1.7.2, 20.11.2026) no longer
  crashes `sync`; the duplicate is linked once
- **Commands**: `sync <build-dir> [--reference <repo Dockerfile>]` (called by
  update_docker_odoo.py before the build), `gc [--days 30]` (weekly via cron),
  `stats`
- **Location**: `/opt/odoo-build-cache`, partitioned by release URL
- **Never blocks a build**: anything the cache did not supply is downloaded by
  `build_odoo.py` exactly as before
- **Customer module archives** (v1.8.0): every `custom_modules.zip`,
  `xy_custom_modules.zip` and stage-suffixed `xy_custom_modules_test.zip` /
  `_live.zip` in the build folder is linked into `zips/` — the same pattern
  `build_odoo.py` ≥ 2.8.0 extracts, which decides which of them is used
- **Also maintains the build folder's Dockerfile**, because nothing else does:
  `sync_build_scripts()` distributes `build_odoo.py` and `bin/` but never the
  Dockerfile — it is the customer's file. Without this, a directive added to the
  repository later (the March 2026 `HEALTHCHECK`) never reaches an installation
  created before it. With `--reference` it inserts image directives that are
  **entirely absent** (`VOLUME`, `HEALTHCHECK`, `EXPOSE`) ahead of the
  `ENTRYPOINT`, aligns an `ADD` with the reference's `COPY` where the two are
  the same operation (v1.4.0, see below), and only reports anything else that
  differs. It never touches `FROM` (owned by `check_dockerimage_odoo.py`), takes
  a `.bak_<timestamp>` first, and refuses the write when the before/after
  instruction comparison shows an unintended change
- **The one content rewrite: `ADD` → `COPY`** (v1.4.0). The repository moved
  `bin/` from `ADD` to `COPY` in July 2026 (ADD auto-extracts tar archives), and
  every older installation reported that difference on every `doup` forever.
  Applied only when the source is a plain local path — **never** for a remote
  URL (ADD fetches it), a local archive (ADD unpacks it), a glob (may be
  either), or an unknown flag — **and** the reference carries exactly that
  `COPY`. The rewrite must be announced to `_dockerfile_regression()`, which
  accepts only that exact pair
- **The second content rewrite: the odoo UID pin** (v1.7.0, 07.10.2026). The
  repository's own unpinned `RUN adduser --home=/opt/odoo ... odoo`
  (`UNPINNED_USER_LINES`) is swapped for the pinned `addgroup --gid 8069` /
  `adduser --uid 8069 --gid 8069` line the reference carries. Unlike ADD→COPY
  this changes the image — its files belong to 8069 afterwards — which is
  safe only because `update_docker_odoo.py` hands the data volume over before
  the image starts. A customer's own adduser variant is reported, never
  touched — and a customer line that pins its own `--uid` is not reported
  as a deviation either (v1.7.1): a deliberately chosen UID is the
  customer's decision (procedure in `docs/usage/04-updates.md`). v1.7.0 also stops `_find_directive()` from taking a continuation
  line (HEALTHCHECK's `    CMD wget ...`) for a directive of its own: in a
  Dockerfile without `ENTRYPOINT` a missing `EXPOSE` was inserted between the
  two halves of the HEALTHCHECK, and the guard then refused the whole patch
- **Also maintains the build folder's `odoo.conf`** (v1.5.0), which is never
  distributed either — it holds `admin_passwd` and `db_password`. Only
  `MANAGED_CONF_KEYS` are filled in, only from the repository template beside
  the reference Dockerfile, and only where the customer set no value of their
  own (**an empty value counts as none** — Odoo's `config.py` deletes an empty
  entry and falls through to its default). `_conf_regression()` refuses the
  write if any other setting would change, vanish or appear.
  `http_interface` is the first managed key: Odoo 19 warns when it is unset and
  **Odoo 20 defaults it to `127.0.0.1`**, which would leave every container
  unreachable through its published port
- **`OPTIONAL_INSTRUCTIONS` — a repository instruction whose absence is not a
  defect** (v1.6.0, 17.08.2026). The reference comparison reports every
  instruction a customer's Dockerfile lacks, and that is right for almost all of
  them. It is wrong for `COPY ca-certificates/` and `RUN update-ca-certificates`:
  they serve installations whose LDAP/AD server uses an internal CA, most have
  none, and they cannot be inserted automatically because the `COPY` needs a
  directory that would not be there. Without the exemption every server without
  an internal CA would carry two permanent warnings — and the code says why that
  matters in its own words a few lines above: it *"would train everyone to ignore
  these warnings, which is how the one that matters gets missed"*
- **The exemption is normalised through `_normalise()`**, not written twice, so
  the two spellings cannot drift apart. A test asserts the repository Dockerfiles
  carry both instructions **and** the `ca-certificates/` directory beside them —
  a `COPY` without its directory would break every fresh build

#### 5. ownerp_validate.py (v1.4.0)
- **`install_modules` list** (v1.4.0, 20.11.2026): optional per container; a list of strings matching `^[a-z0-9_]+$` (the same rule as odoodev's `server.install`) (wrong type or bad name = error with the line number, a repeated name = warning, an empty list is fine). `doup` ignores the key; the test-instance playbooks read it
- **`sizing:` block schema** (v1.3.0): `profile` (live | test | demo), `users`, and the seven override keys (`workers`, `max_cron_threads`, `limit_memory_soft_mb`, `limit_memory_hard_mb`, `db_maxconn`, `pg_shared_buffers_mb`, `pg_max_connections`), asserted equal to `OVERRIDE_KEYS` in `ownerp_sizing.py`
- **v1.2.0 (09.11.2026):** knows the container2backup keys `exclude` (list of
  glob patterns per service, each entry checked) and `defaults.min_free_percent`
  / `defaults.min_free_gb` (numbers ≥ 0), so they no longer show up as unknown keys
- **Purpose**: Read-only validation of `docker2update.yaml` and
  `container2backup.yaml` against their declared schemas — no other script
  writes as much unattended config as these two, so a typo surfaces at `doval`
  time, not mid-run
- **Checks**: structure, required fields, types, enums, port form (`11000`,
  `"11000"`, `"127.0.0.1:11000"`, `"[::1]:11000"`), duplicate container/database
  names and duplicate host ports **among active entries only**, whether
  configured paths exist (a warning, not an error), and unknown keys with a
  suggestion from the closest known name (also a warning). The proxy block
  accepts `bypass_intranet` (bool) since v1.1.0
- **`active: false` blocks are checked in full**, but their findings are
  downgraded to warnings prefixed `(inactive)` — a parked block never turns
  the exit code red
- **Exit codes**: `0` no errors (**warnings may be present and never affect the
  exit code**), `1` at least one error, `2` a file is missing, unreadable,
  unparseable, or PyYAML is absent
- **Never writes**, and never prints the value of a key whose name ends in
  `password`
- **`update_docker_odoo.py --validate` and `container2backup.py --validate`**
  both delegate to it

#### 6. ownerp_wizard.py (v1.4.0)
- **Purpose**: Guided editing of `docker2update.yaml` **and**
  `container2backup.yaml` — add an entry, or change one field of an existing
  one. `wiz` asks which file, `wizup`/`wizbk` go straight there
- **Role and sizing** (v1.3.0): `wizup` menu "Set role/sizing" writes the `sizing:` block (one-line mapping); plan warnings are shown before asking
- **Modules to install** (v1.4.0, 20.11.2026): `wizup` menu 4 and `set_fields(..., {"install_modules": [...]})` write `install_modules` as a one-line flow list `[a, b]`; input is comma-separated, whitespace tolerated. Empty input writes `[]` into an existing field and writes nothing for an absent one (the line is never deleted). A list written in block style or over several lines is refused with a pointer to mcedit; the write path is unchanged
- **The only tool in this set that writes to a customer's configuration**, so
  the write path is the substance: timestamped backup → build in memory →
  temporary file **in the same directory** → `ownerp_validate.py` runs against
  that file → **error: temp file and backup removed, original byte-identical**
  → **clean: `os.replace()`**, backup kept. Warnings never block (a build
  folder that does not exist yet is the normal state for a new instance)
- **Suggests from the file itself**: the next free host port across both port
  fields of every entry (active or not), a unanimous `db_user`/`db_host`, the
  shared build-folder pattern with the new name substituted, the shared image
  prefix. Enter takes the value in brackets; a disagreement suggests nothing
  rather than guessing
- **Field edits address the line the positioned loader recorded** — not a
  forward text search from the container name, which can land in the following
  entry. That was `save_updated_config()` in `update_docker_odoo.py`, removed in
  v5.14.0 along with the DNS injection that was its only caller. Indentation and
  any trailing comment on the edited line survive
- **Refuses** instead of guessing: no TTY (naming `edup`), no
  `ownerp_validate.py` beside it (naming `ups`), an unparseable configuration
  (pointing at `doval`). A duplicate container/database name is rejected at the
  prompt, not at validation
- **Scalars only** (`pre_build_files` and `proxy` are shown, never edited),
  **never removes an entry**, and `db_password` is never suggested, never
  echoed, and masked in every summary
- **Its one write outside the YAML** is the empty build folder it offers to
  create — nothing is copied into it; populating a build folder belongs to
  `odoo_build_cache.py`
- **The backup side (v1.1.0)**: `container2backup.yaml` had no editor at all
  before this. `safe_write()` picks the schema from the kind — validating a
  backup config against the update schema would reject every field it has and
  accept none it lacks, so the wrong one there is a tool that can never write
  that file
- **The backup form suggests from `docker2update.yaml`**: which Postgres
  container holds a database and which Odoo container holds its filestore are
  already recorded as `db_host` and `container_name`. Naming the database fills
  in the rest. Two update entries on one database suggest nothing — that is an
  error the validator reports, and a guess in front of someone fixing it is
  worse than a blank field
- **A write API with no terminal in it** (v1.1.0): `load_config()`,
  `add_entry()`, `set_field()`, each returning a `WriteResult`. The console of
  stage 3 consumes it and the interactive wizard runs on it, so the path used
  less often cannot rot unnoticed. Duplicate names and a port's localhost bind
  address are handled there rather than in the prompts
- **`set_fields()` — a whole form in one write** (v1.2.0). A form edits an
  entry, not a field: one write per changed field would leave a `.bak-*` per
  keystroke-session and, worse, a half-applied entry when the third of five is
  rejected. The whole set is validated once and the file replaced once.
  `set_field()` is now that call with one entry in the dict
- **The order inside it is the substance, not tidiness**: a recorded line
  number describes the file as it was *read*. Replacing a line keeps every
  other number valid; inserting one shifts everything below it. So fields that
  already have a line are patched first, and only then are absent ones
  appended — each recomputing the entry's end against the lines as they now
  stand. Two absent fields in one call is the case that catches a regression
  here; one absent field passes either way
- **The prompt path now names the better route** (v1.2.0): one line saying the
  console edits the same file as a form. It stays because a terminal that
  cannot run Textual still needs it — but an operator who does not know about
  `konsole` keeps coming back to a field-at-a-time prompt

#### 7. ownerp_cron.py (v1.2.0)
- **Purpose**: Overview and guided editing of `/etc/cron.d/myodoo-maintenance` —
  the backup, cert-renewal, DNS-guard and cleanup jobs an ownERP server runs
- **`--enable`/`--disable` switch every cron line of a script at once**
  (v1.1.0, 15.09.2026), and accept the script name without `.py` — so
  `docron --disable container2backup` now covers both of that job's daily
  entries in one call; the numbered ids (`container2backup.py:1`/`:2`) still
  address a single line for `--set`/`--schedule`
- **Bare `docron` on a terminal is interactive** (v1.2.0, 15.09.2026): after
  the report a numbered menu groups a script's cron lines into one on/off
  entry (`container2backup (2 lines)`, marker ✓/•/◐), confirms in German
  before writing and explains the `dostat`/readiness consequence for
  `container2backup` and `odoo_build_cache`. Only a terminal on both stdin and
  stdout triggers it; `--brief`, `--json`, a mutation flag, a pipe or
  `--no-input` print the plain report. `interactive()` takes its streams as
  parameters, so it is tested without a real terminal
- **Two consumers, one implementation**: `getScripts.py` prints `--brief` after
  the install summary (read-only and non-interactive, because `ups` also runs
  unattended), `ownerp_console.py` edits through this module's API, so the
  write path exists exactly once
- **Write path mirrors `ownerp_wizard.py`**: timestamped backup → build in
  memory → temp file **in the same directory** → re-parse and validate that
  file → `os.replace()`. Mode 0644 is set **before** the rename: cron silently
  ignores a group- or world-writable `cron.d` file
- **Backups of a cron.d file never land in cron.d** (v1.1.1, 15.09.2026,
  fixing a bug found on a server): a `.bak_<timestamp>` copy next to
  `/etc/cron.d/myodoo-maintenance` sits exactly where cron.d's own run-parts
  naming rule (cron(8): only `[A-Za-z0-9_-]`) makes it invisible to cron, but
  `server-readiness.py`'s `check_duplicate_cron_entries()` read every file in
  the directory and reported it as a competing schedule — nothing ran twice,
  but the finding was wrong and the backup was in the wrong place. Such a
  backup now goes to `BACKUP_DIR` (`/var/backups/myodoo-docker`) instead;
  anything outside cron.d (a test's temp copy, say) keeps landing next to the
  file. Any stray backup a previous version left in cron.d is swept into
  `BACKUP_DIR` on the next write — moved, never deleted; a same-named file
  already there keeps both
- **Only the named job's line is rewritten** — `_regression()` refuses the write
  if any other job would move, and untouched lines keep the template's column
  alignment byte for byte
- **Range validation is strict**: cron accepts `0 25 * * *` and then never fires
  it, so a field-count check alone would pass exactly the mistake this tool exists
  to prevent
- **A job switched off keeps its line** behind `#OWNERP-DISABLED#` rather than
  being deleted — the schedule survives for whoever switches it back on
- **Local edits are marked, not hidden**: an edit stamps `# ownerp-cron-edit:`
  into the header and `server-readiness.py` reads it, so a deliberate schedule
  change reports as "customised locally" instead of as drift. Re-running
  `setup-maintenance-cron.sh` restores the repository schedule and discards the
  customisation — that is its job, and the tool says so before it writes

#### 8. ownerp_migrate.py (v1.6.1)
- **v1.6.1 (13.11.2026):** the generated `container2backup.yaml` stages in
  `/var/tmp/odoo_backup` instead of the tmpfs `/tmp` of Debian 13.
- **v1.6.0 (27.10.2026):** Docker present but no container at all is a fresh
  server waiting for its first instance: the no-CSV/no-YAML path prints
  `No Odoo instance yet — create the first one with: wizup` instead of the
  `--from-docker` hint, and stays silent under `--quiet` (ups names the next
  step itself). `_container_count()` (`docker ps -aq`) tells zero from a
  daemon that does not answer (None keeps the old hint)
- **v1.5.1 (27.10.2026):** no CSV, no YAML and no Docker is a fresh server —
  the hint names `bootstrap.sh` (ups offers it) and `wizup` instead of
  `--from-docker`
- **Purpose**: One-way conversion of the legacy CSV configurations to YAML —
  `container2backup.csv` + `container2backup_path.csv` + `rsync_targets.csv` →
  `container2backup.yaml`, `docker2update.csv` → `docker2update.yaml`
- **Runs from every `ups`**, after `copy_scripts()` and **before**
  `cleanup_legacy_files()`, and is silent once there is nothing to convert
- **Why the ordering matters**: those four CSVs used to be listed in
  `cleanup_legacy.txt`, which deletes what it names on a fresh Fish install —
  the very run that lifts an old server onto the new stack. The configuration
  was destroyed by the upgrade that needed to read it. They are off that list;
  this script owns them
- **Never overwrites an existing YAML** — writes `<name>.yaml.from-csv` beside
  it instead and leaves the CSV in place for comparison
- **Never installs a config that fails validation** — `ownerp_validate.py` runs
  against the generated file first (with the matching `--backup`/`--update`
  flag). Errors block, warnings never do
- **Never deletes**: consumed CSVs move to `$HOME/legacy-csv/<timestamp>/`,
  created `0700`; generated YAML is written `0600` — `docker2update.csv` carries
  database passwords in clear text
- **A commented-out CSV row stays switched off**: `active: false` in
  `docker2update.yaml`; `container2backup.yaml` has no such key, so those rows
  become a commented-out block rather than vanishing or silently activating
- **`--from-docker` (v1.1.0)**: rebuilds both configs from the running
  containers, for servers whose CSVs were already deleted. `docker inspect`
  yields 12 of the 14 update columns exactly; the database name comes from
  `psql -l` in the paired Postgres container. What is unrecoverable (`type`,
  `delay_time`, `translate`, `retention_days`) gets a documented default **and**
  an entry in the `REVIEW BEFORE USE` block at the top of the file — a guess
  that looks like a fact would update the wrong database. **Opt-in only**;
  never runs from `ups`
- **Each review point knows which file it concerns** (v1.3.0). `type`,
  `delay_time`, `odoo_version` and the build folder do not exist in a backup
  configuration; `retention_days` does not exist in an update one. A `ReviewNote`
  carries `update`, `backup` or `both`, `_provenance()` filters on it, and the
  per-file count follows — a header stating seven points while listing three
  sends the reader hunting for four that were never printed
- **Silent on an empty run** (v1.4.0). `print_results()` always was; `main()`
  printed "Nothing to migrate" underneath it anyway, on every `ups`. A server
  whose CSVs were converted long ago is then told forever, which is how the
  block stops being read on the one server where it says something. `--quiet`
  (what `ups` passes) suppresses only the empty case
- **An instance missing from the backup file is named, not omitted quietly**
  (v1.3.0). A backup entry needs a database name; without one no row is written.
  Saying so is the point — the file otherwise looks complete while one
  production database is not backed up, which surfaces only when a restore is
  needed
- **`--quiet` silences the empty run, never an unconfigured server** (v1.5.0,
  25.08.2026). The two cases looked identical to `main()` and are not: "the
  CSVs were converted years ago" deserves silence on every `ups`, "there is
  no CSV **and** no YAML" is a server with nothing to run on. On 25.08.2026 a
  host was updated, said nothing about it, and left the operator to find
  `--from-docker` in a readiness message that covered only the backup half.
  Now the missing files are named, `--quiet` or not — the flag exists to stop
  a block being ignored, and suppressing the one run where it says something
  is exactly what it was meant to prevent
- **The CSVs it converts were already gone on servers updated before
  13.08.2026.** Until `9d3eb75` they were listed in `cleanup_legacy.txt`, and
  `cleanup_legacy_files()` deletes that list on a fresh Fish install. This
  script can convert nothing there; `--from-docker` is the whole answer for
  those hosts, and both readiness checks now point at it

#### 9. ownerp_state.py (v1.1.3)
- **Purpose**: The whole server on one page — instances, backup ages,
  maintenance jobs, readiness checks. Started with `dostat`; stage 1 of the
  console design in `docs/superpowers/specs/2026-08-13-ownerp-console-design.md`
- **A host with no backups and no doup-managed instances is not broken**
  (v1.1.0, 15.09.2026). It reads the same disabled-job fact
  `server-readiness.py`'s `DERIVED_MUTES` reads — `docron --disable
  container2backup` or `docron --disable odoo_build_cache` — and
  renders a neutral `off` line instead of the "config not found" error for
  that section, without letting a missing config or a stale backup age push
  `worst()` to WARN/FAIL. A leftover configuration is still listed, only its
  grading is switched off
- **Two consumers, one collector**: `dostat` is this file's own `main()`, and
  `ownerp_console.py` is the second. It therefore carries **no
  interface import** — a data layer that knew about its UI could not be tested
  without it, and `dostat` could not exist
- **Every source is optional**, because a status tool is read on a broken
  server. Docker down, PyYAML absent, a YAML that does not parse, `/etc`
  unreadable — each costs exactly one section, states its reason, and leaves
  the rest of the page standing
- **"Not asked" is not "down"**: skipping the Docker query used to leave an
  empty status string that rendered as a stopped container. Container state is
  three-valued (`True`/`False`/`None`) and `worst()` never counts an unknown as
  a fault
- **Never writes** — no `os.replace`, no `chmod`, no `remove`. Configuration
  changes stay with `ownerp_wizard.py`, cron changes with `ownerp_cron.py`; the
  test suite fails if a write call or a UI import appears here
- **Does not reimplement the readiness checks**: `collect_health()` runs
  `server-readiness.py`'s own `run_checks()`. A second opinion that drifted
  from the first would be worse than none
- **Exit code** `0` clean / `1` needs attention / `2` broken, plus `--json`, so
  cron and monitoring never parse the text

#### 10. ownerp_console.py (v1.4.0)
- **Purpose**: The ownERP console — server state and configuration editing in
  a full-screen interface. Started with `konsole`; stage 3 (last) of
  `docs/superpowers/specs/2026-08-13-ownerp-console-design.md`
- **Role and users** (v1.3.0): form fields Role / Concurrent users write the `sizing:` block
- **Modules to install** (v1.4.0): text field on the update-container form, current list shown as `a, b`, saved through `set_fields`
- **Owns no data and no write path**: facts from `ownerp_state.py`,
  configuration changes through `ownerp_wizard.py`, cron changes through
  `ownerp_cron.py`. The suite fails if a write call appears here — a second
  implementation of backup/validate/replace is a second place for it to drift
- **Starts nothing**: no updates, no backups, no container operations. That is
  what lets it skip process supervision, a cancel path and a log pane
  entirely; every action finishes in under a second or fails with a message
- **Never the only route**: `dostat`, `wiz`, `docron`, `doval` cover the same
  ground without Textual. Missing library → one re-exec through
  `uv run --with`, then a message naming those four
- **`uv run --with X <absolute-interpreter>` cannot see X** (v1.1.2). The
  re-exec passed `sys.executable`; uv builds the environment and then starts
  something that is not its Python, because a virtualenv takes effect through
  its own binary and not through `PATH`. `python3` lets uv resolve the
  interpreter *inside* the environment. That one word was the difference
  between `ups` reporting ok and `konsole` refusing to start on the same
  machine
- **`uv_command()` is the single builder**, and `ups` runs
  `ownerp_console.py --check` rather than a second spelling of it. The bug
  above survived precisely because there were two: getScripts wrote `python3`,
  the console wrote `sys.executable`, and the warm-up therefore tested the one
  that worked. A check that does not exercise the real path proves nothing
  about it
- **Installing it is `ups`'s job, and it has to be checked there** (v1.1.1,
  14.08.2026). A server ran `konsole` after many updates and got "Textual is
  not available". `warm_console_cache()` existed, but ran `python3 -c pass` —
  which proves an environment can be built and imports nothing the console
  needs, so it could not fail. It installs a missing uv instead of skipping
  silently, and writes the outcome to the **install report**: every failure
  path used to be a `logger` call, and under the lean output policy those are
  invisible on screen
- **Parent and child are the same script**, so only one of them explains a
  failure. `ALREADY_REPORTED` (exit 2) is that signal; without it the message
  appeared twice and read like two separate faults
- **The message names `ups`, never `pip install --user`** — Debian 12+ refuses
  that outright (externally-managed-environment). It also separates a missing
  uv (an update fixes it) from an unreachable PyPI (nothing typed there will),
  and a non-zero `uv run` falls through to it rather than exiting on uv's own
  error
- **`uv run --with` is an ISOLATED environment** — the system site-packages
  are not on its path. PyYAML is therefore declared next to Textual; without
  it every section reported "unknown", which looks exactly like a broken
  server. `getScripts.py` warms that cache at install time and parses the
  specs out of this file rather than duplicating them
- **Textual pinned `>=8,<9`**: a widget API is not stable across majors
- **Select a row → an action menu, ctop-style** (v1.1.0): a small box at the
  top left over the table it acts on, one letter per action. It is placed
  there rather than centred so the row it belongs to stays visible. `ACTIONS`
  says what each tab offers. The System tab had none until v1.2.0, on the
  grounds that readiness findings are facts and not settings — with muting
  they are both: the finding stays a fact, its **relevance on this host**
  becomes a setting
- **`[e]` in a `Label` is Rich markup for a style tag** and renders as
  nothing. Every menu line silently lost its key, which is the whole menu —
  `markup=False`, and a test that reads what is on screen rather than what is
  in `ACTIONS`
- **The menu clips, it does not wrap**: "database only, no filest" is not a
  shorter way of saying the same thing, it is a different sentence. Labels are
  held under `MENU_LABEL_WIDTH` by a test
- **`[e]` opens the whole entry as a form** (v1.1.0), replacing the
  pick-a-field/enter-a-value pair. What allows it is `wizard.set_fields()`: a
  form that wrote field by field could half-apply, which is exactly what the
  two modals were avoiding. A boolean is a `Switch`, typed from the
  validator's schema rather than inferred from a value that may be absent
- **The password field starts empty and means "unchanged"**: the stored value
  is never rendered, not even masked — a mask that round-trips is a mask that
  gets written back as the new password
- **The focused field's help is shown at the bottom.** The prompt wizard
  printed it per question; a form that dropped it would be prettier and less
  informative, which is not the trade being made here
- **Suggestions for a new entry run in two passes**: what can be known before
  the name is filled in at open time, and whatever the operator left blank is
  suggested once `container_name` exists — that is what turns an empty build
  folder into `$HOME/docker-builds/<name>/`. A form cannot do it in one pass
  the way a sequential prompt can
- **Still starts nothing.** "run backup now" is deliberately not in any menu:
  the console has no process supervision, no cancel path and no log pane
  precisely because it never starts anything, and a 20-minute backup behind a
  keystroke would need all three

#### 11. Login command overview (fish)
- **`fish/functions/linux/ownerp-help.fish`** prints the dozen commands an
  operator actually needs; `help` is aliased to it
- **Maintenance cron below the panel** (`50-prompt.fish` 1.5.0, 23.11.2026):
  `docron --brief` — which jobs are on, their schedule, when each last ran.
  Same once-per-session gate as the panel; nothing for a restricted user, without
  `ownerp_cron.py`, or before the cron file is installed
- **Footer line for single-module updates** (1.8.0, 06.12.2026): `single
  modules: doup -s NAME --modules MOD · --install MOD` under the table, also in
  the restricted panel when doup is delivered there. A flag gets a line, not a
  row; `tests/test_fish_help.py` checks that doup still has both flags
- **Once per session**, not per interactive shell — `fastfetch` is four lines
  and can run every time, this panel is fifteen and a tmux session with six
  panes would print it six times
- **The gate is an exported marker, not `status is-login`** (14.08.2026). The
  login test never fired on a customer server: operators reach root with
  `sudo su`, and `su` without `-` gives an interactive shell that is *not* a
  login shell — fastfetch appeared, the panel did not. `OWNERP_HELP_SHOWN` is
  inherited by everything started from that shell (tmux panes, subshells, `su`)
  and reset by `sudo` and by a fresh ssh session, which is exactly where the
  panel belongs. It must stay `set -gx`: a `set -g` would not reach a child
  shell, and every pane would print it again
- **Curated, not generated** — but `tests/test_fish_help.py` asserts every
  advertised command still resolves to an alias or function, so a rename fails
  the suite instead of sending an operator to type something that is gone
- **No `odoodev` line** (14.08.2026): that CLI is workstation tooling and this
  panel is what an operator needs on a server

#### 12. docker_table.py (v1.2.0)
- **Purpose**: `docker ps` and `docker images` as readable tables — the renderer
  behind `dps`, `dpsall` and `dpi`
- **Why it exists**: the aliases piped `docker ps --format table` into `sort`,
  which sorted the **header line along with the containers**. Under a UTF-8
  locale `NAMES` collates after `ivy-odoo`, so the column titles arrived at
  the bottom of every listing. Sorting rows without the header is the whole
  reason for the file; the frame and the colours are what it does afterwards
- **The rule the port column is built around**: a shortened port must never
  hide that a port is reachable from outside. `127.0.0.1:11600->8069/tcp`
  becomes `11600→8069` because loopback is the norm here — every other bind
  keeps a visible marker (`*:8080→80`, or the literal address) and is coloured.
  A dual-stack publish that Docker prints twice is listed once
- **Degrades rather than fails**: no colour off a terminal, ASCII box
  characters when the output encoding cannot carry the frame, no truncation
  when the width is unknown (a pipe gets the full table). Docker's own error
  text and exit code are passed through — never a traceback
- **NAME and STATUS are protected, not sacred**: they are the last columns to
  be shrunk, but on a narrow terminal they *are* shrunk, because a frame three
  characters too wide wraps and the table stops being a table
- **The fish side keeps a fallback**: `__ownerp_docker_ps` falls back to
  `docker ps` + `awk` (header held back, rows sorted) when the renderer is not
  installed yet — `dps` is typed on servers where `ups` has not run
- **`--images` is the `dpi` view** (v1.1.0, 14.08.2026): repository:tag, ID,
  size and **age**. Docker 29's `docker images` answers with DISK USAGE,
  CONTENT SIZE and EXTRA and no age at all, which is the one question actually
  asked of an image list on a server. Ages are shortened (`4 months ago` →
  `4mo`) and amber past `STALE_DAYS` (90); dangling images are greyed and
  counted separately in the summary line
- **Wording the age parser does not recognise is passed through, never
  guessed** — a row coloured on an invented number is worse than an uncoloured
  one
- **An alias would shadow the function.** `dps`, `dpsall`, `dpi` and
  `cleandlog` are functions now; nothing may reintroduce an alias under those
  names
- **`NETWORK` sits directly before `PORTS`** (v1.2.0, 21.08.2026), sourced from
  the `{{.Networks}}` field `docker ps` already returns — no second invocation,
  no `docker inspect`. The two columns answer the same question from opposite
  directions: who can reach this container. Names are never shortened —
  Docker Compose calls a network `<project>_default`, and trimming that to
  `<project>` would print a name `docker network inspect` does not recognise,
  the same failure the port column was built to avoid

#### 13. check_dockerimage_odoo.py (v3.5.0)
- **Purpose**: Sets the build folder's `FROM` line from the release file (owns
  that line — `odoo_build_cache.py` never touches it), and since v3.4.0 checks
  the build context before the build gets to fail on it
- **A failed download keeps the previous release file** (v3.5.0, 23.11.2026):
  wget (`--timeout=30 --tries=3`) writes to `release.file.download`; only a
  non-empty result replaces `release.file`, the old one moving to
  `release.file-<timestamp>`. On failure the script names wget's exit code,
  never the URL (it carries the access code), leaves `release.file` and the
  `FROM` line untouched and exits 2. Up to 3.4.0 it renamed `release.file`
  away first, so an unreachable release manager left an empty file, the build
  failed on `No valid release file`, and the unhandled `CalledProcessError`
  printed the access code into the run log
- **Lives in the build folder**, one byte-identical copy per version under
  `Dockerfiles/v{16,18,19}-odoo/`. `sync_build_scripts()` distributes it by
  comparing the `# Version X.Y.Z` header, so **a fix must land in all three** or
  the installations on the other versions never receive it. A test holds the
  three copies identical
- **`zips/` is the reason it exists** (21.08.2026). The Dockerfile bind-mounts
  it; without the directory Docker aborts with `failed to compute cache key:
  ... "/zips"`, which names neither the purpose nor the way out and reads like a
  Dockerfile defect. `update_docker_odoo.py` creates it as a fallback — but only
  on the `doup` path, and the **first** build of a new instance is regularly a
  manual `docker build`, which is precisely when the folder is newest and most
  likely incomplete. `ca-certificates/` is the same trap one `COPY` further
  down: it ships empty, so it is dropped just as easily when a build folder is
  assembled from an existing one
- **Dockerfile-driven, never a list of names**: an installation's Dockerfile is
  the customer's file and may carry its own `COPY` lines, which a hard-coded
  list would not see. `parse_context_sources()` classifies each source — a
  `--mount=type=bind` source and a `COPY`/`ADD` source **written with a trailing
  slash** may legitimately be empty and are created; anything else carries
  content nothing here can reconstruct and is reported. Globs, remote URLs,
  `--from=` stage sources and the downloaded `release.file` are skipped
- **Creating a directory must never exit non-zero.** Most installations have no
  internal CA; an exit code for the normal state would put a permanent warning
  on every build, which is how the one that matters gets missed — the same
  reasoning behind `OPTIONAL_INSTRUCTIONS` in `odoo_build_cache.py`. Only a
  missing **file** fails, and `update_docker_odoo.py` turns that into a warning
  and continues, so a `doup` is never aborted by this check
- **`if __name__ == "__main__":`** (was `if __file__:`, always true). Importing
  the script no longer downloads a release file or rewrites a Dockerfile — that
  is what makes the check testable at all
- **A missing `Dockerfile` is now a sentence, not a traceback**:
  `update_dockerfile()` ran `sed -i` unconditionally and died in
  `CalledProcessError`

#### 14. ownerp_mute.py (v1.0.0)
- **Purpose**: Mark a readiness finding as true but not applicable on this
  host — permanently, with a reason. `chk --muted` lists them, `konsole` →
  System → `[m]` sets them
- **Why**: a host whose certificates come from an internal CA collects a
  permanent `certbot timer` WARN; a test server with no backups by design
  collects a permanent `Backup recency` FAIL that mails every Monday. Both
  findings are correct. The cost is not the noise: an operator who learns that
  two lines are always there stops reading the block, and the third line — the
  one that matters — goes with them. Same reasoning as `BENIGN_CHILD_NOISE` in
  `update_docker_odoo.py` and `OPTIONAL_INSTRUCTIONS` in
  `odoo_build_cache.py`, extended from two hard-coded lists to a per-host
  decision
- **Muted is not off**: the check still runs, still measures, still prints its
  line in the full report — with the date and the reason it does not count. It
  drops out of `--brief`, `--quiet` and the exit code, and nothing else. A
  check that was *removed* leaves a report that looks complete while a class
  of faults goes unwatched; a muted one leaves a line saying so
- **The count is never suppressed**, not even in `--brief`. A report that
  quietly omits part of itself is lying about its own coverage, and that is
  the one way muting could turn into hiding
- **The reader lives in `server-readiness.py`, the writer here.** The obvious
  arrangement is the opposite, and it is wrong: `server-readiness.py` runs on
  hosts where this script has not been delivered yet, so a reader that could be
  absent would silently stop every mute from applying and hand the operator
  back exactly the messages they had switched off
- **Not YAML**, against the repository's own default. `server-readiness.py`
  runs today without PyYAML — it imports `yaml` inside one check and SKIPs when
  it fails. A YAML mute file would inherit that failure mode; a three-field
  line cannot. Robustness beats format consistency for a file whose whole job
  is to stay quiet
- **A mute without a reason is refused.** It is the only field that makes the
  entry survivable: an entry nobody can justify a year later gets deleted
  rather than understood, which brings the message back on a host that decided
  against it
- **A disabled cron job mutes the checks it explains, with no entry at all**
  (`DERIVED_MUTES`). `ownerp_cron.py` parks a switched-off job behind
  `#OWNERP-DISABLED#` rather than deleting it, so the cron file already records
  the decision — reading it beats asking for the same fact twice, and
  re-enabling the job brings the checks back with nothing left behind. One job
  can explain more than one check: `container2backup` (v1.7.0, 15.09.2026)
  covers both `backup_recency` and `backup_config`, `odoo_build_cache` covers
  `update_config`. Matched on a word boundary, not a bare substring, so a
  future script that merely contains one of these names cannot be caught by
  it (or catch it) by accident
- **`mute_registry` is on `UNMUTABLE`**: it is the WARN that reports mute
  entries naming a check that no longer exists. Muting it would switch off the
  guard against silent mutes, and the failure it guards is the nastiest one
  here — the message simply returns one day while the file still looks like it
  should be preventing it
- **No expiry date**, deliberately. Both driving cases are permanent, and the
  risk an expiry would guard against — a mute nobody remembers — is already
  covered by the visible `[MUTED]` line and the count in every summary

#### 15. server-readiness.py (v1.19.0)
- **v1.19.0 (19.11.2026):** new check `nginx_repo` — SKIP without nginx, WARN for
  the distribution package or a pending update, FAIL without an active nginx.org
  source for the current release; fix: `ups`. nginx counts as installed only in
  dpkg state `ii`, and `apt-cache policy` runs under the C locale.
- **v1.18.1 (18.11.2026):** the stale-tooling check `script_versions` also compares `ownerp_pg_update.py` (`pgup`).
- **`odoo_sizing`** (v1.18.0): only on hosts with a `sizing:` block (otherwise SKIP). FAIL when the current configuration plus PostgreSQL exceeds RAM; WARN when over budget, above budget or with plan warnings; OK with a note listing deviations. Fix line: `dosize`
- **v1.17.0 (09.11.2026):** new check `backup_capacity` ("Backup growth").
  Projects each archive series at full retention (average of the recent
  archives × `retention_days` × runs per day). FAIL when the additional need
  exceeds free space minus the backup reserve; WARN above 50 % of the
  filesystem or with under 7 days of headroom. Orphaned `*_dockerbackup_*`
  series whose prefix matches no configured database or `data_container`
  (e.g. after a container rename) are never pruned by retention: WARN with an
  `ls` fix, never `rm`. The duplicate-cron fix is now a fish one-liner that
  backs up the root crontab and comments out the legacy lines.
- **v1.16.0 (27.10.2026):** `backup_config`, `update_config` and
  `backup_recency` are SKIP `no Odoo instance yet — wizup` when the file is
  missing, Docker is present and `_container_count() == 0`; a present config
  on a host whose containers are gone stays FAIL. A missing backup log with
  the maintenance cron installed names `wizbk` as the fix, not the cron setup.
  A pending SSH port transition surfaces as the audit's own WARN line
  (`Portwechsel läuft: anmelden über <port>, dann ups`)
- **v1.15.0 (27.10.2026):** `backup_config` and `backup_recency` SKIP with
  "docker not installed", like `update_config` — a host without Docker is a
  fresh server, not a broken one.
- **v1.14.2 (14.10.2026):** `ownerp_pull_update.py` is one of the
  `DELIVERED_SCRIPTS`, so the stale-tooling check covers it.
- **v1.14.0 (12.10.2026): configured backup containers must exist.**
  `backup_config` FAILs when a `sql_container` / `data_container` is not in
  `docker ps -a` and lists the containers that are; `backup_recency` names the
  same cause and points to `edbk` instead of `dobk`, which cannot help then.
  Unknown Docker state is not a finding.
- **Purpose**: Reports whether this server matches the state myodoo-docker
  expects — 29 read-only checks (cron, logrotate, backup and update
  configuration, Docker storage driver, DNSSEC in systemd-resolved
  (`resolved_dnssec`, v1.12.0), actual DNS resolution (`dns_resolution`,
  v1.13.0), virus-scanner exclusion for
  `/var/lib/docker/`, nginx, certbot timing, script versions, Odoo CPU/RAM
  sizing, nine security-hardening areas), each non-OK finding carrying
  exactly one copy-paste fix. `chk`, `dostat`/`konsole`, the block after
  `ups` and the Monday cron all go through the same `run_checks()`, so a mute
  can never disagree between them
- **Nine hardening checks** (v1.11.0, 28.09.2026): `hardening_env`,
  `hardening_firewall`, `hardening_fail2ban`, `hardening_ssh` (FAIL when off)
  and `hardening_kernel`, `hardening_docker`, `hardening_updates`,
  `hardening_integrity`, `root_login_locked` (WARN when off) — one audit run
  (`server_hardening.py --json`, subprocess, 120 s timeout) shared and cached
  on the context, so nine checks cost one process, not nine. Each id is
  mutable on its own — `ownerp_mute.py hardening_firewall --reason "..."`
  mutes only the firewall on a host that deviates on purpose (a corporate
  firewall in front of it, say), everything else keeps reporting. `hardening_env`
  points the fix at `ups` (which offers to create the file) and at the
  manual `cp`/`mcedit` alternative; the other checks' fix names the module(s)
  and `ups`. **SKIP, never a false alarm**, when `server_hardening.py` is
  missing (a host one `ups` behind), the subprocess fails or times out, or
  the JSON does not parse — the SKIP detail names the reason.
  `root_login_locked`: cloud images lock root's password and set
  `disable_root: true` in `/etc/cloud/cloud.cfg`, which conflicts with a
  `hardening_config.yaml` expecting `PermitRootLogin yes`; WARN, never
  auto-fixed (needs a password). On a host with no container at all,
  `check_backup_config`/`check_update_config` point at `wizup` (add the
  first instance) instead of `ownerp_migrate.py --from-docker`, which has
  nothing to rebuild from there (SKIP since v1.16.0)
- **`hardening_env` names the fix that works** (v1.11.1, 29.09.2026). A
  `.env` that exists but was not loaded (no `python3-dotenv`) is reported as
  exactly that, before any audit error — otherwise the operator saw
  `ssh.port invalid: ''` and was sent to edit a file with nothing wrong in it.
  An audit error points at the `.env` only when it names a value the `.env`
  supplies (`ENV_VALUE_ERROR`: `port invalid`, `Invalid IP`, `IP must be`);
  anything else is `hardening audit not run: …` with the text-mode run of
  `server_hardening.py` as the fix
- **Never writes.** No `/etc` change, no service restart — safe to run on a
  live server at any time. The only network traffic is `dns_resolution`
  (v1.13.0): one `getent ahosts github.com` through the host's resolver and,
  only when that fails, one direct DNS query to `1.1.1.1` that tells a broken
  local resolver from blocked outbound DNS. Behind a proxy, "no DNS at all" is
  a WARN, since such hosts may legitimately not resolve external names
- **`MUTED`**: a finding that is true and simply does not apply on this host
  (see `ownerp_mute.py` above for the write path and the derived-mute
  mechanics). Still shown in the full report with its reason; carries no
  weight in `--brief`, `--quiet` or the exit code
- **`check_backup_recency()` (v1.8.0) reads the newest archive per configured
  database** — matched the same way `ownerp_state.find_archives()` does —
  instead of the backup log's mtime, which an aborting run still touches.
  `BACKUP_FAIL_AGE` is now 50 hours, agreeing with `ownerp_state.py`. Falls
  back to the log-mtime reading when `container2backup.yaml` is missing,
  unreadable or empty; names the log's abort line in the detail when present
- **`odoo_capacity` ("Odoo capacity")** (v1.10.0, 17.09.2026): do the running
  Odoo instances fit the machine? Finds running containers by their
  `/opt/odoo/etc` mount (not by name), reads each `odoo.conf` from the volume's
  host path and counts processes — `workers + max_cron_threads`, or 1 in
  threaded mode (`workers = 0`), Odoo's defaults for missing keys. WARN when
  the processes exceed `2 x cores + 1` (Odoo's sizing rule) or the sum of
  `limit_memory_soft` over all processes exceeds 80 % of RAM — a deliberate
  worst case, since at that point the OOM killer and not Odoo picks the
  victim. Stopped instances do not count. Example: live + test on the shipped
  V19 `odoo.conf` on 4 CPU / 16 GB = 10 processes > 9 and 20 GB > 12.8 GB.
  SKIP without Docker, without running Odoo containers or when `/proc` is
  unreadable; an unreadable `odoo.conf` is named in the detail, not guessed
- **`check_docker_storage_driver` is a WARN, not a FAIL** (v1.9.0,
  15.09.2026): a non-overlay2 driver costs build speed and the build cache
  after `doup`'s prune; it was never shown to break a build. Its fix hint
  (v1.9.1) also names the alternative for a host that keeps the driver on
  purpose: `ownerp_mute.py docker_storage_driver --reason "..."` —
  `getScripts.py`'s `offer_storage_driver_mute()` (v9.24.0) asks for exactly
  this on an interactive `ups`
- **`av_docker_exclusion` ("Virus scanner")** (v1.9.0, 15.09.2026): reads
  Sophos's on-access policy for an exclusion covering `/var/lib/docker/`;
  SKIP without Sophos or Docker, WARN on an unreadable policy, OK when off
  or excluded, FAIL otherwise with the exact exclusion to add — the known
  cause of hollow images
- **Missing backup/update configuration** (v1.9.0): the fix hint also names
  `docron --disable container2backup` / `docron --disable odoo_build_cache`
  for a host that deliberately runs neither
- **`DERIVED_MUTES` maps a job to a tuple of checks** (v1.7.0, 15.09.2026):
  `container2backup` → `backup_recency`, `backup_config`; `odoo_build_cache` →
  `update_config`. Only `update_config` for the build-cache job, deliberately
  — `docker_storage_driver`, the nginx checks, `certbot_timer_window` and
  `script_versions` describe the host's Docker/nginx setup on its own terms,
  independent of whether doup manages an instance here
- **`check_update_config`** (v1.6.0) is `check_backup_config`'s counterpart:
  SKIP without Docker, FAIL when `docker2update.yaml` is missing or does not
  parse, WARN when every entry is parked `active: false` — doup then runs and
  updates nothing, which looks exactly like success
- **`check_duplicate_cron_entries` now skips a cron.d name cron itself would
  skip** (v1.7.1, 15.09.2026): a file whose name holds anything outside
  `[A-Za-z0-9_-]` — run-parts naming, cron(8) — is never read by cron, so it
  reported `ownerp_cron.py`'s own `.bak_<timestamp>` backup as a duplicate
  job that in fact never ran. See `ownerp_cron.py` above, which fixes the
  backup's location for the same reason

#### 16. server_hardening.py (v1.13.1)
- **Backups out of the live directories** (v1.13.1, 19.11.2026): `backup_file()`
  wrote its copy next to the file, and five of those directories are read as a
  whole — apt loaded `20auto-upgrades.backup_<ts>` after `20auto-upgrades`, so the
  OLD settings won; systemd, modprobe, augenrules and sysctl applied the old copy
  alongside the new one. Backups now go to
  `/var/backups/myodoo-docker/hardening/<original path>.backup_<ts>`, and every
  `--apply` first moves copies an older version left in `apt.conf.d`, `sysctl.d`,
  `modprobe.d`, `audit/rules.d` and `docker.service.d` there (exact
  `.backup_YYYYMMDD_HHMMSS` marker only). An audit still writes nothing
- **nginx.org in unattended-upgrades** (v1.13.0, 19.11.2026): the drop-in allows
  `origin=nginx,codename=${distro_codename}` and passes
  `--force-confdef --force-confold` (a modified `nginx.conf` otherwise makes
  unattended-upgrades skip the package). The audit FAILs when nginx.org nginx is
  installed and the drop-in lacks the origin
- **SSH port change as a transition** (v1.12.0, 27.10.2026):
  `--ssh-transition begin` makes sshd listen on the old *and* the new port
  (`_rewrite_ports()` replaces every `Port` line, `sshd -t` on a temp file,
  backup, atomic replace, `systemctl reload ssh`, then `sshd -T` and an SSH
  banner on the new port — any failure restores the backup), writes the
  marker `/root/.config/myodoo-docker/ssh-transition` (`"<old> <new>"`), and
  applies `ufw`, `fail2ban` and `ssh` with both ports admitted
  (`apply_transition_to_config()` adds a transitional `restricted_ports`
  entry for the old port and sets the sshd jail to `old,new`). It refuses on
  a marker that contradicts `SSH_PORT`, no `ALLOWED_IP_n`, unreadable sshd,
  a `Port` line in a `sshd_config.d` drop-in (named), a new port held by
  another process, or an established SSH peer outside the allowlist; an
  active `ssh.socket` is switched to `ssh.service` first. `--ssh-transition
  finish` closes the old port only after an established session on the new
  port from an admin address exists (single `Port` line, `ufw delete` per
  admin IP, marker removed) and prints exactly one line: `none | pending
  OLD -> NEW | closed OLD -> NEW`; `status` prints the same without touching
  anything (no root needed). While the marker exists `audit_ssh` expects both
  ports and reports `Portwechsel läuft: anmelden über NEW, dann ups` as a
  warn. `--no-reboot` applies `auto_updates` with `Automatic-Reboot "false"`
  regardless of `auto_reboot` in the config
- **nginx-bad-request watches the vhost logs** (v1.11.1, 12.10.2026):
  `nginx.conf` switches the global `access.log` off and nginx-set-conf vhosts
  write `/var/log/nginx/<domain>-access.log`, so the jail now reads
  `/var/log/nginx/*-access.log` (fail2ban expands the glob at start — a new
  vhost is watched after the next fail2ban restart). `logpath_present()`
  understands globs and several paths. A jail left off because no log exists
  is an info line in the audit, no longer a FAIL that `ups` offered to "fix"
  on every run
- **fail2ban cannot be left without jails** (v1.11.0, 12.10.2026): a jail with
  `backend = systemd` needs `python3-systemd`, which came only with a fresh
  fail2ban install. On a host where fail2ban already existed (Ubuntu 22.04,
  fail2ban 0.11.2, which loads all jails in one stream) the result was
  `Number of jail: 0`. `--apply` now installs the module when missing, falls
  back to `/var/log/auth.log` (or disables only that jail) if it cannot, and
  after the restart checks `fail2ban-client status`: zero jails → the new
  `jail.local` moves to `jail.local.failed_<ts>`, the previous one is restored,
  fail2ban restarts, and the run reports a FAIL. The audit names the missing
  module as the cause
- **AIDE database built in the background** (v1.10.0, 12.10.2026): the first
  build (and a rebuild after changed excludes) runs as the transient unit
  `aide-rebaseline` at idle CPU/IO priority — the same unit `syspatch` uses,
  so neither starts a second build while one runs. A running build counts as
  OK in the audit. Progress: `journalctl -u aide-rebaseline -f`. Without
  `systemd-run` it falls back to the foreground `aideinit`
- **Purpose**: Audits and applies the server hardening `bootstrap.sh`
  deliberately leaves off (UFW installed but inactive) — UFW, fail2ban, SSH,
  sysctl, sysctl persistence, kernel module blacklisting, the Docker daemon,
  automatic security updates, auditd and AIDE, plus a read-only nginx/ports
  overview. Default is a dry-run audit; `--apply` writes, always with a
  `<file>.backup_YYYYMMDD_HHMMSS` before touching anything. SSH reloads only
  after `sshd -t` accepts the candidate config, atomically. Docker is never
  auto-restarted (would stop every container)
- **`--json`** (v1.9.0, 28.09.2026): prints the audit — never combined with
  `--apply` — as one JSON document instead of coloured text, so
  `server-readiness.py` and `getScripts.py`'s hardening offer can consume it
  without scraping console output. Writes nothing: seeding
  `~/.config/myodoo-docker/` from `.env.example` now happens only under
  `--apply` (or `getScripts.py`'s own offer), never during a plain audit —
  every other readiness check is side-effect-free too, and this one wasn't.
  Admin IPs never appear as addresses: a finding naming an allowlist entry
  carries its `ALLOWED_IP_<n>_COMMENT`, or the bare `ALLOWED_IP_<n>` slot
  when it has no comment; only the text-mode summary line (console, not
  JSON) still prints the address, because an operator at the console needs
  it to act. A root check, a config error or a module crash all become a
  JSON error document with exit 1, never a traceback with empty stdout
- **Modules always run in a fixed order** (v1.9.0): `ufw` before `fail2ban`
  before `ssh`, regardless of the order given to `-m` — `-m ssh ufw` used to
  run SSH first
- **UFW: rules before enable** (v1.9.0, first-setup defect found
  28.09.2026): `--apply` used to enable UFW before adding any allow rule, so
  new SSH connections were refused for a few seconds. Defaults and every
  allow rule are now set first, `ufw enable` runs last
- **apt installs get a real timeout** (v1.9.0): every `apt-get install` now
  runs with `timeout=600` and `DEBIAN_FRONTEND=noninteractive` — AIDE pulls
  in a mail transport agent whose debconf prompt nobody would see, and used
  to time out at the old 30 s default and keep installing in the background
- **SSH comparison ignores whitespace** (v1.9.0): Debian writes
  `Subsystem sftp     /usr/lib/openssh/sftp-server` with runs of spaces the
  audit used to compare literally, reporting a permanent false mismatch;
  values are now compared after collapsing whitespace
- **Delivered to `/root/server_hardening.py`** since `getScripts.py` 9.26.0
  (`copy_scripts()`, together with `hardening_config.yaml`) — the path the
  documentation has always named now actually exists after one `ups`
- **`AREAS`** groups the modules into the seven check ids `--json` reports
  under (`hardening_firewall`→`ufw`, `hardening_fail2ban`→`fail2ban`,
  `hardening_ssh`→`ssh`, `hardening_kernel`→`sysctl`+`sysctl_persist`+
  `kernel_modules`, `hardening_docker`→`docker`, `hardening_updates`→
  `auto_updates`, `hardening_integrity`→`auditd`+`aide`), each with its
  `on_fail` severity. `server-readiness.py`'s `HARDENING_AREAS` mirrors this
  list rather than importing it — that script must keep running without
  PyYAML — so a test holds both equal

#### 17. ownerp_pull_update.py (v1.0.0)
- **Purpose**: Pull-update agent. The release manager never connects to the
  server; this script asks it whether an update is due for an instance here
  and carries it out with `update_docker_odoo.py --release-file`. Delivered to
  `/root` by `getScripts.py` 9.33.0
- **Cron**: `*/5 * * * * root /usr/bin/python3 /root/ownerp_pull_update.py >>
  /var/log/ownerp-pull-update.log 2>&1`, the last job of
  `scripts/myodoo-maintenance.cron`; `myodoo-maintenance.logrotate` covers the
  log. Cron starts without proxy variables, so the script loads them from
  `/etc/environment`
- **Protocol**: `GET <RM_PULL_URL>/rm/api/v1/job` (204 nothing to do, 200 a
  job), then `POST .../runs/<id>/start` and `.../runs/<id>/finish` with the
  exit code and the last ~900 KB of the log. One Bearer token per instance
- **Jobs carry data, never commands.** Before use the job is checked against
  this server: database name equals the container's `database_name`; Odoo
  major version matches; image starts with `RM_PULL_IMAGE_PREFIX` (default
  `myodoo/`); every download is a plain `*.zip` under one https base address
  on `RM_PULL_MODULE_HOST` (default: host of `RM_PULL_URL`). A refused job is
  reported with exit code 2 and never run
- **Run**: writes a release file, then `update_docker_odoo.py -s <container>
  --release-file <file> --comment "pull update run <id>"` (UPDATE_TIMEOUT 4 h).
  A lock (`/run/lock/ownerp_pull_update.lock`) prevents parallel runs
- **Configuration** in the central `.env` (`/root/.config/myodoo-docker/.env`,
  0600): `RM_PULL_URL` (https only), `RM_PULL_TOKEN_<CONTAINER>` (the
  `container_name` upper-cased, other characters `_`), optional
  `RM_PULL_MODULE_HOST`, `RM_PULL_IMAGE_PREFIX`. Without `RM_PULL_URL` or any
  token it does nothing and prints nothing
- **`--check`** lists the configured instances and contacts nobody
- **Exit codes**: 0 nothing to do or all done, 1 a job failed or was refused,
  2 configuration error
- **Token**: created in the release manager (instance form, tab Update, "New
  update token", shown once)
- **Tests**: `tests/test_ownerp_pull_update.py`

#### 18. Dockerfiles/playbooks (generate.py v1.8.0, passwort-setzen.py v1.0.0)
- **Purpose**: Rebuild the test instance (`test-odoo` / `test-db`) from the
  newest `live-odoo` backup with odoodev server playbooks (odoodev ≥ 0.75.7),
  Odoo 16, 18 and 19. Replaces the withdrawn `restore-zip.sh` path
- **generate.py**: writes the playbooks for one server. Reads the test
  database and its host data directory from `~/docker2update.yaml`, the backup
  directory, the database name in the live backup files and the archive
  suffix (`stream` → `.tar.zst`, else `compression.format`) from
  `~/container2backup.yaml`; every value has a flag (`--help`). `v16/`, `v18/`,
  `v19/` hold the output for the templates' values as examples
- **Extra modules** (v1.2.0): `install_modules: [a, b]` on the test container in `docker2update.yaml` (or `--install-modules a,b`, which wins; empty = none) adds a `server.install` step after "Neutralize" and before the final verify to every restore playbook; the header then says `odoodev >= 0.78.0`. Without modules the output is unchanged
- **Test settings before Odoo first starts; new servers** (v1.7.0, 27.11.2026): the test settings file now also runs right after `server.restore`, before `server.rebuild` starts Odoo on the copy - before, the copy ran the whole module update with live's `web.base.url` and live's FastReport URL and token, and with an empty token Odoo still POSTs report data to that URL. It still runs at the end as well (neutralize empties the token), so the file must be safe to run twice. The first step (`container.stop` of the test container) has `on_error: continue`: on a new server the container does not exist yet and the rebuild creates it; a container still running is refused by `server.restore`
- **Cron jobs off again** (v1.6.0, 23.11.2026): `server.rebuild` (`-u all`) and `server.install` re-enable cron jobs whose XML is not noupdate, although `server.restore` had switched them off (`deactivate_cron`). Every restore playbook therefore has a `sql.execute` step `UPDATE ir_cron SET active = false;` (same statement as odoodev's sanitize) after the rebuild, and a second one after the install step when `install_modules` is set
- **Real company names** (v1.8.0, 14.12.2026): `--no-anonymize-companies` writes
  `anonymize_companies: false` into `server.restore` of every state that anonymizes (odoodev >= 0.80.0,
  named in the playbook header). Company partners keep name and contact data; persons, bank accounts,
  employees and leads are anonymized as before. Command line only, default unchanged.
- **EBICS opt-in** (v1.5.0, 23.11.2026): the two EBICS steps (SQL switch-off before the rebuild, `server.uninstall` of `account_ebics*` after it) are only written with `ebics: true` on the test container in `docker2update.yaml` or `--ebics` (`--no-ebics` wins over the file). Default: no EBICS steps; `ownerp_validate.py` knows the key
- **States**: `neutral`, `anonym`, `anonym-leer`, `stammdaten`, `vorlage`
  (odoodev sanitize flags), plus `passwoerter.yaml` (one pbkdf2 hash for every user except the technical
  accounts, 2FA off; the hash comes from `passwort-setzen.py`, stored in
  `/root/.config/odoodev/test-passwords.env`, 0600)
- **Test settings file** (v1.4.0, 20.11.2026): `/root/.config/odoodev/test-after-restore.sql` (0600, or `--after-restore-sql PATH`) runs via `sql.execute file:` after neutralize and `server.install`, followed by `container.stop`/`container.start`, before the final verify - for `web.base.url`, the test FastReport URL/token (neutralize empties the token), an admin login. Read at run time; no secret in the playbook
- **No safety backup by default** (v1.3.0, 20.11.2026): a test instance is overwritten
  on every run, and the prerestore archive (size of a full backup, never pruned) cost
  ~8 GB a night. `--safety-backup` restores the old flow: a `server.backup` to
  `/opt/backups/prerestore` first, plus `wiederherstellen.yaml` (newest prerestore file,
  itself without a safety backup). Without the flag an older `wiederherstellen.yaml` in
  the output directory is reported, never deleted
- **Flow**: (safety backup, only with `--safety-backup`) → stop → restore via staging DB (unpacked in
  `/opt/backups/restore-tmp`, the backup dir may be a read-only share) →
  (with `ebics: true`: EBICS off via SQL before start →) `doup --type F` →
  (with `ebics: true`: `server.uninstall` of `account_ebics*` →) `odoo-bin neutralize` → `server.verify`
- **Pitfalls found on a real server**: modules marked `to remove` via SQL are
  reset by doup's `-u all`; `odoo-bin -u` inside the running container
  deadlocks against the serving process — hence `server.uninstall`. One active
  mail server afterwards is Odoo's neutralization placeholder (host `invalid`)
- **Not readable by server.restore**: encrypted (`.gpg`) and SQL-only backups

#### 19. ownerp_sizing.py (v1.0.0)
- **Purpose**: Sizing assistant. Computes workers, cron threads, memory limits,
  `db_maxconn` and PostgreSQL memory for the whole host from one budget, with a
  reason for every value. Started with `dosize`; imported by `update_docker_odoo.py`
  (`doup`), `ownerp_wizard.py`, `ownerp_console.py` and `server-readiness.py`;
  `pg-local-deploy.sh` calls the CLI (`ownerp_sizing.py pg --json`), so all show
  the same result
- **Opt-in**: only an instance whose `docker2update.yaml` entry has a `sizing:`
  block is sized. Keys: `profile` (required: live | test | demo), `users`
  (optional, integer >= 1, live only), overrides `workers`, `max_cron_threads`,
  `limit_memory_soft_mb`, `limit_memory_hard_mb`, `db_maxconn`,
  `pg_shared_buffers_mb`, `pg_max_connections` (minimum 1, the `*_mb` keys
  minimum 64; a lower value is ignored with a warning)
- **Calculation**: processes = 2 x CPU + 1; OS reserve 1 GiB + 10 % RAM;
  PostgreSQL 25 % RAM split live 3 / test 1 / demo 1; 325 MiB per Odoo process;
  live minimum 2 workers; test 2 workers / cron 1 / 512 / 1200 MiB; demo 1 worker
  / 384 / 1024 MiB; live limits between 600/1600 and 2048/2560 MiB;
  `db_maxconn` 16; `max_connections` = max(100, processes x 16 + 20). Instances
  without a block count with their current `odoo.conf`; parked entries
  (`active: false`) do not count
- **Never refuses**: if even the minimal staffing does not fit, it sets it and
  warns "over budget: minimal staffing needs N MiB, budget M MiB"
- **A hand edit wins**: a value is written only when it is still the repo
  template's value, was accepted in `dosize --review NAME`, or is an explicit
  override in the block. State per build folder in `.sizing_state.json`.
  `dosize --review NAME` offers every value kept by hand or hand-edited after
  `doup` wrote it
- **PostgreSQL guards**: a database container shared with another entry (active
  or parked, same `db_host`) is left unchanged with one WARNING ("database
  container X is shared with Y - PostgreSQL left unchanged"), and `dosize` / `chk`
  show the same note; without root the step is skipped ("PostgreSQL settings need
  root", info); a rolled-back value is kept as a hand value until it is accepted
  in `dosize --review NAME` or made an override, so it is not retried every run
- **`dosize`**: report (hardware, budget, per-instance values, reasons,
  deviations); `--json`; `--review NAME` asks per value (y / N / q) and needs a
  terminal; `--cpus N --ram-mib M` what-if. Exit 0 fits, 1 over budget or
  warnings, 2 config unreadable
- **`pg-local-deploy.sh` (v1.6.0)**: `--non-interactive` with options for every
  prompt (`--name`, `--version`, `--password-file` 0600, `--role`, `--profile`,
  `--port`, `--ssl`, `--pgvector`, `--recreate`; `--help`); `--version` and
  `--password-file` are required without a terminal. The password prompt stops
  at EOF instead of looping (an answer file on stdin one line short hung forever).
  Since v1.5.0 it asks the role (German dialog) and takes the
  memory settings from `ownerp_sizing.py pg --json` as an override block after
  the base profile; any failure falls back to the four fixed profiles

#### 20. ownerp_pg_update.py (v1.0.0)
- **Purpose**: PostgreSQL patch update (`pgup`). Moves database containers to the
  newest patch release of their major version, always on the Debian base the
  container already runs (a base change alters text collation; the plain
  `postgres:16.x` tag switched from bookworm to trixie with 16.9)
- **Modes**: bare on a terminal = overview, recommendations, selection by number,
  all plans shown, one confirmation; bare without a terminal = overview, exit 0;
  `--json` = read-only, one JSON document (exit 0, or 2 when Docker cannot be
  asked); `--container NAME` (repeatable) with `--no-input` = unattended;
  `--dry-run`; `--to VERSION` (exactly one container); `--rollback NAME`
  (`--force` after 7 days)
- **Safety**: a problem in any named plan starts nothing (exit 2); a container
  already on the newest release is skipped; a series ends at the first failure.
  Backup first: databases in `container2backup.yaml` via
  `container2backup.py --sql-only --only-db NAME`, others an own `pg_dump` below
  `<deploy dir>/pre-update/` (never deleted). Odoo containers on the database are
  stopped during the switch and started after verification
- **Legacy containers**: converted to a compose file; the old container is
  renamed `<name>-pre-<version>` (restart=no) and never removed by the tool
  (service named after the container; a compose file already in the deploy
  directory is kept as `docker-compose.yml.replaced-<time>`)
- **Lost terminal**: SIGHUP and SIGTERM end the run like Ctrl-C; output that
  could not be printed goes to `~/pg-deploy/state/pgup-lost-terminal.log`
- **Exit codes**: 0 done or nothing to do, 1 failed and rolled back, 2 failed or
  needs the operator

#### 21. bootstrap.sh (v1.16.0)
- **Purpose**: Out-of-the-box initializer for a fresh Debian 12/13 or Ubuntu
  20.04–26.04 server; OS and codename come from `os-release`. Idempotent, no
  destructive operations
- **Stages** (each switchable with an `INSTALL_*=0` variable): self-install to
  `/opt`; base packages and the `en_US.UTF-8` locale (minimal images); Docker CE
  from the Docker repository with the `overlay2` storage driver pinned **for
  speed** (cold Odoo build 14 s against 37 s, warm 0–1 s against 35–36 s on the
  containerd store, whose build cache does not survive `doup`'s prune;
  `DOCKER_STORAGE_DRIVER=""` opts out); nginx from nginx.org; certbot; UFW
  (installed, deliberately **disabled**); fail2ban baseline; unattended-upgrades;
  `python3-yaml`/`python3-dotenv` via apt; clone of this repository and
  `getScripts.py` (`RUN_GETSCRIPTS=0` skips it, which is how `ups` calls it)
- **Docker smoke test**: a two-line image is built and run after the install — a
  daemon that exports images with no filesystem passes every other check.
  `DOCKER_SMOKE_TEST=0` disables it
- **nginx unit drop-ins** (v1.9.0): `Restart=on-failure` (the nginx.org unit ships
  `Restart=no`, so a start that fails while apt swaps glibc/openssl leaves nginx
  down); `ExecReload` via `$MAINPID`, because `nginx -t` truncates `/run/nginx.pid`.
  `certbot.timer` is pinned to 03:00, clear of the 06:00–07:00 apt window.
  Applied to existing installs on a re-run
- **fail2ban never bans the installer** (v1.16.0, 24.11.2026): on its first start
  fail2ban reads the journal back over `findtime`, and the operator's own mistyped
  passwords banned them mid-bootstrap. The baseline `ignoreip` now carries the
  `ALLOWED_IP_<n>` values of the `.env` and the addresses of every SSH session
  logged in at that moment; malformed values are dropped. A re-run rewrites a
  `jail.local` that carries the bootstrap's marker line (lifting such a ban); one
  written by `server_hardening.py` or by hand is left alone
- **Usage**: the one-liner from the repository README, or `./scripts/bootstrap.sh`;
  overrides `REPO_BRANCH`, `REPO_URL`, `INSTALL_NGINX`, `INSTALL_CERTBOT`,
  `INSTALL_DOCKER`, `INSTALL_UFW`, `INSTALL_FAIL2BAN`, `INSTALL_UNATTENDED`,
  `INSTALL_PYTHON_DEPS`, `RUN_GETSCRIPTS`, `SELF_INSTALL`

#### 22. setup-maintenance-cron.sh (v1.4.1) and myodoo-maintenance.cron
- **Purpose**: installs the maintenance jobs declaratively as
  `/etc/cron.d/myodoo-maintenance` plus `/etc/logrotate.d/myodoo-maintenance`.
  Idempotent; a re-run refreshes both files. `ups` runs it once by itself when
  the cron file is missing and Docker is present (getScripts 9.35.0)
- **Jobs** (the template is authoritative): `container2backup.py` 02:00 full and
  14:00 `--sql-only`; `nginx-cert-guard.py --check --apply` 23:50; `ssl-renew.sh`
  00:00; `cleanup-weblogs.py` 03:00; `nightly-cleanup.sh` 04:30;
  `server-readiness.py --quiet` Monday 06:00; `odoo_build_cache.py gc` Sunday
  03:30; `ownerp_pull_update.py` every 5 minutes
- **Options**: `--remove` uninstalls both files; `--neutralise-legacy` only comments
  out root-crontab lines for jobs the cron.d file runs actively (marker
  `#OWNERP-MOVED-TO-CRON.D# `, crontab saved to
  `/var/backups/myodoo-docker/crontab-root.<ts>` first) — also done after every
  install and by `ups` on every run (getScripts 9.37.0). A job parked with
  `docron --disable` is not moved; lines are never deleted, other users'
  crontabs never touched. `SCRIPT_DIR=/path` when the scripts are not in `/root`
- **Does not check** whether `container2backup.yaml` exists or certificates are
  issued: the backup job exits cleanly without a config, `ssl-renew.sh` is a no-op
  without certificates. Single jobs are switched with `docron`

#### 23. pg-local-deploy.sh (v1.6.0)
- **Purpose**: deploy a PostgreSQL container on the host (compose file, network,
  conf profile, optional self-signed SSL), mirroring the Ansible playbook for
  servers without Semaphore
- **Non-interactive** (v1.6.0, 27.11.2026): `--non-interactive --name N --version V
  --password-file F` (mode 0600, first line) `[--basedir D] [--user U] [--db DB]
  [--role live|test|demo|none [--users N]] [--profile P] [--port P] [--ssl]
  [--pgvector] [--recreate]`; an existing container without `--recreate` exits 1
- **Sizing** (v1.5.0): asks the role and takes the memory values from
  `ownerp_sizing.py pg --json` (a role in the instance's `sizing:` block wins);
  on any failure the four fixed profiles `2cpu4gb|2cpu8gb|4cpu16gb|8cpu32gb` apply
- **Fixed user and version suggestion** (v1.4.0): a new instance runs as
  `postgres:5432` (compose `user:`, host user created, never changed); a re-deploy
  keeps the PGDATA owner. The newest patch release per major version is suggested
  from Docker Hub. `PGDATA` is set explicitly, because `postgres:18+` refuses a
  mount at `/var/lib/postgresql/data` it does not use
- **pgvector is opt-in** (v1.3.0): Odoo 19 Enterprise installs its AI module in
  every new database when the server offers `vector`. `y` builds
  `postgres-pgvector:<version>` from `postgres:<version>` plus the distribution
  package; a re-deploy without pgvector exits 1 when a database uses `vector`
- **Healthcheck** (v1.2.2): `pg_isready -d postgres` — without `-d` every check logs
  a FATAL for a database named after the user. Older containers need recreating
- → `scripts/README_pg-local-deploy.md`

#### 24. fr-local-deploy.sh (v1.0.0)
- **Purpose**: deploy the FastReport API container under
  `/opt/fast-report/<name>/{Reports,ReportsData,Logfiles,settings}/`, the same
  volume layout as production; mirrors the Ansible playbook. Version header added
  on 18.12.2026 — the script had none before
- **Interactive**: container name, port, registry token, image tag (suggested from
  the registry's tag list after the token, Enter takes the newest), optional new
  admin/superuser/JWT secrets
- **Non-interactive** (19.11.2026): `--non-interactive --name N --port P
  --token-file F [--basedir D] [--tag T] [--recreate]` — never prompts; the token
  only from a mode-600 file or `FR_REGISTRY_TOKEN`, never from argv; newest
  release tag without `--tag`; generated credentials go to
  `settings/generated-credentials.txt` (0600), never to stdout. An existing
  container is left alone (exit 0) unless `--recreate`
- **Fixed user**: the image runs as `frapi` UID/GID 10000 (fixed at build time, the
  entrypoint drops privileges via gosu — a compose `user:` would break it); the
  script only creates the matching host user
- **Mount path by tag** (16.11.2026): only a tag with a leading year before 2026
  gets `/app/fr_api/wwwroot`; newer years and unversioned tags get `/app/wwwroot`
- **Security**: no shared baked-in secrets (generated per deployment),
  `appsettings.json` 0600, `docker login --password-stdin`, whitelist validation
  of container name and tag, an image-content audit after the pull. Needs GNU tools

#### 25. deploy-nginx-base.sh (v1.3.0)
- **Purpose**: roll out the files every vhost from `nginx-set-conf` includes —
  `nginxconfig.io/security.conf`, `nginxconfig.io/general.conf`,
  `html/custom_50x.html` — because a missing include makes `nginx -t` fail for the
  whole server. Run once per server, before the first vhost
- **Main `nginx.conf`**: replaced safely — backup, `nginx -t`, rollback on failure.
  Host-specific `load_module` lines are carried over (dynamic modules are
  installed per host). A pre-flight `nginx -t` runs before anything is written, so
  a config broken beforehand is reported as such, not rolled back
- **Options**: `--no-main-conf` · `--dry-run` · `--src DIR` (default
  `scripts/nginx/`) · `--dest DIR` (default `/etc/nginx`). Non-zero exit on a
  failed reload

#### 26. ngx-conf-wizard.sh (v1.1.0)
- **Purpose**: interactive builder for the `nginx-set-conf` YAML in
  `$HOME/docker-builds/ngx-conf/`, which `ngxset` deploys: pick a template, answer
  its questions, "one more?", write, optionally deploy
- Templates and YAML keys mirror `nginx-set-conf` (`port`, `cert_name`, `cert_key`,
  `pollport`, `grpcport`, `redirect_domain`, `auth_file`, `allowed_ips`,
  `backend_ip`, `root_path`, `disable_domain_listen`, `enable_http3`); every value
  that ends up in the YAML is whitelist-validated. Behind NAT bind the local IP
  the wizard lists, never the public DNS address
- Interactive only — no flags, not for cron or CI

#### 27. nginx-cert-guard.py (v1.2.0)
- **Purpose**: keep nginx up when one customer vhost breaks (a missing certificate,
  or a `listen <hostname>` whose DNS moved away), and warn early when a domain
  stops pointing at this server
- `--reconcile [--start]`: when `nginx -t` fails, quarantine the offending vhost(s)
  (`<domain>.conf` → `<domain>.conf.disabled`) until nginx tests clean, then start.
  A mass-failure guard rolls back instead of disabling every customer on a global
  fault. `ssl-renew.sh` starts nginx through it
- `--check [--apply]`: resolve each vhost's domain; after
  `GUARD_FAIL_THRESHOLD` consecutive failures quarantine it (only with `--apply`)
  and send an alert mail. A domain that also appears in a `listen` directive is
  acted on at the first failing run (v1.2.0, 13.08.2026: one moved A record took
  all ten vhosts of a host down — bindability, not resolvability, is what matters)
- `--list` · `--restore DOMAIN` · `--dry-run` · `--nginx-conf-dir DIR` ·
  `--state-file FILE`. Alert mail settings (`ALERT_EMAIL_TO/FROM`,
  `ALERT_SMTP_*`) from `/root/.config/myodoo-docker/.env`. Log
  `/var/log/nginx-cert-guard.log`

#### 28. ssl-renew.sh (v1.3.0)
- `certbot renew` daily from the maintenance cron; nginx is stopped **only** when a
  certificate is actually due (certbot's pre/post hooks fire only then), so a
  normal day has no downtime
- For standalone certificates the pre-hook frees port 80; the post-hook brings
  nginx back through `nginx-cert-guard.py --reconcile --start` (v1.2.0), so one
  broken vhost cannot keep the server down; falls back to `systemctl start nginx`
  without the guard. Log `/var/log/ssl-renew.log`

#### 29. cleanup-weblogs.py (v2.0.0)
- Rotates `/var/log/nginx/*.log` to `*.log<YESTERDAY>.bak`, then `nginx -s reopen`;
  removes backups older than 7 days (access logs hold personal IP addresses —
  GDPR). An `fcntl` lock prevents parallel runs
- `--clear-cache` additionally empties the nginx proxy and FastCGI caches (off by
  default). Log `/var/log/cleanup-weblogs.log`

#### 30. nightly-cleanup.sh (v1.1.0)
- Restarts only containers whose memory use from `docker stats` exceeds
  `MEMORY_THRESHOLD` percent (default 80), with
  before/after reporting. Order: FastReport independently; Odoo stop → PostgreSQL
  restart → `pg_isready` → Odoo start. Afterwards `journalctl --vacuum-time`
- Env: `MEMORY_THRESHOLD=80` · `DRY_RUN=1`. Cron 04:30, log
  `/var/log/nightly-cleanup.log` → `scripts/NIGHTLY_CLEANUP.md`

#### 31. dist-upgrade-debian.sh (v1.0.0)
- Guided in-place Debian major upgrade: rewrites the codename in every apt source
  (`sources.list`, `*.list`, `*.sources`), then the phased upgrade from the release
  notes. Current codename auto-detected and mapped to the next release; an
  optional `CODENAME` argument overrides it
- Refuses on Ubuntu (`do-release-upgrade`); backs up every sources file to
  `~/history/<timestamp>/`; asks before starting (`--yes` skips) and before the
  reboot; keeps existing conffiles on conflict. Run inside screen/tmux, with a
  snapshot ready

#### 32. check_docker_volumes.sh (v1.0.0)
- Lists every Docker volume with the containers that reference it (`dkvol`).
  Reads only; no flags

#### 33. build_odoo.py (v2.8.0)
- **Purpose**: runs inside the image build (copied into each build folder from
  `Dockerfiles/v16|v18|v19-odoo/`); downloads the release named in `release.file`
  and builds the server. Archives pre-fetched by `odoo_build_cache.py` are
  bind-mounted and used first
- **Custom modules**: every `*custom_modules.zip` in the build folder is extracted
  (v2.4.0; the generic archive first, customer-specific ones override).
  v2.8.0 (14.12.2026) also takes a lowercase stage suffix
  (`xy_custom_modules_test.zip`, pattern `custom_modules(_[a-z]+)?\.zip$`); next to
  a suffixed archive the unsuffixed one of the same name is skipped with a
  WARNING, two suffixes of one name stop the build. Older versions silently
  dropped suffixed archives
- **Downloads**: transient failures (refused/reset, timeouts, 5xx) retried 5× with
  exponential backoff, ~45 s (v2.5.0); 404/403 fail at once. A missing archive
  fails the build (v2.6.0); all failures are listed at the end, three in a row
  abort early. Env: `BUILD_ODOO_RETRIES`, `BUILD_ODOO_RETRY_BACKOFF`,
  `BUILD_ODOO_FAILURE_LIMIT`, `BUILD_ODOO_ALLOW_PARTIAL=1` (the only way to ship an
  image with modules missing)

#### 34. bin/boot (v2.6.0 for Odoo 16/18, v2.9.0 for Odoo 19)
- **Purpose**: the container entrypoint; accepts exactly `start | update |
  neutralize`. The two numbering lines are separate — 2.6.0 (v16/v18) and 2.9.0
  (v19) are the same feature level
- **Proxy and password** (2.4.0 / 2.7.0): `su - odoo` keeps `PGPASSWORD` and the
  proxy variables `docker run` passes; before, Odoo on a proxy host could not
  register the database
- **Exit status** (2.5.0 / 2.8.0): Odoo's own exit status is passed on; before, an
  update that logged "Failed to initialize database" ended with 0
- **Module selection** (2.6.0 / 2.9.0): reads `ODOO_UPDATE_MODULES` /
  `ODOO_INSTALL_MODULES` from `doup --modules/--install` and prints a confirmation
  line; without it `doup` treats the image as updating everything. `doup` syncs
  `bin/boot` into the build folder itself

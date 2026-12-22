# Release Notes

## nginx-cert-guard 1.2.1: shared config files are no longer disabled (22.12.2026)

*scripts/nginx-cert-guard.py*

The nightly `--check --apply` treated every `*.conf` in `/etc/nginx/conf.d` as a
customer site. A file holding only shared settings (a `map` and a
`limit_req_zone`) had its file name looked up in DNS and was disabled after three
runs. nginx kept running until the next certificate renewal restarted it; the
start then failed on the missing variable, and the guard disabled five healthy
sites until the configuration was valid again. Visitors got another site's
certificate and a browser warning.

### Fixed

- Files without a `server` block are not sites: the guard no longer checks,
  counts, lists or disables them. The same applies to the vhost checks in
  `server-readiness.py`, which use the guard's list.
- A file already disabled this way comes back with
  `nginx-cert-guard.py --restore <file name without .conf>`, before the sites
  that depend on it.

## doup 5.32.0 / odoo_build_cache 1.9.0: progress bar for the release download (18.12.2026)

*scripts/update_docker_odoo.py · scripts/odoo_build_cache.py*

On the first `doup` on a server the host cache is empty, and the step
`cache release archives` fetches the whole release — several hundred archives,
minutes. The step showed nothing at all until it finished: no spinner, no line.
An operator took it for a hang and cancelled the run while the download was
still going.

### Changed

- **`odoo_build_cache.py sync`** counts the archives the cache does not hold yet
  and prints `Fetching <n> of <m> archive(s) from the release server`, then
  `Fetching <archive> (<i>/<n>)` before each download. A warm cache prints none.
- **`doup`** shows a spinner for the step and, while archives are fetched, a bar
  with how many are still to come: `[███░░░] 3/345, 342 left eq_sale.zip`
  (`ArchiveProgress`, sharing the renderer of the module-update bar from 5.28.0).
  The sync runs under `python3 -u`; through a pipe Python would otherwise hand
  over every line at once at the end. Terminal only — `-v`, pipes and cron are
  unchanged, the run log records the `Fetching` lines.
- Docs: 04 Updates, capability card, COMPONENTS, reference table.

## Docs: the task guides in docs/usage catch up with the tools (18.12.2026)

*docs/usage/02 · 03 · 04 · 05 · 06 · 08 · 09 · ReadMe.md · usage/AGENT.md*

The backup guide still said the restore was "being redone" two months after the
test-restore playbooks shipped, and `pgup` and the pull update appeared in no guide
at all — only in the reference table.

### Changed

- **05 Backup and Restore:** the restore section now leads with the odoodev
  playbooks (generator, data states, `passwort-setzen.py`, the limits: no `.gpg`,
  filestore required); manual restores and `ownerp_migrate.py --from-docker` follow.
  New: `--only-db`, the 02:00 full / 14:00 SQL-only schedule (4.15.0), removal of
  leftover staging directories, `wizbk`, and the wizard's `sizing`/`install_modules`
  exceptions.
- **03 PostgreSQL:** `pg-local-deploy.sh` role question (1.5.0) and
  `--non-interactive` (1.6.0); a new section on `pgup`. The hint on
  `exec /app/bin/boot: no such file` names the virus scanner instead of a "Docker 29
  store bug" — also in the README's guide table.
- **04 Updates:** what a run does on failure (build first, swap afterwards;
  unreachable release manager), `--no-cache`, the progress bar, `--type N` asking
  nothing, and a step-by-step section on the pull update.
- **06 Maintenance:** the cron table lists all nine jobs; muting a readiness
  finding with `ownerp_mute.py`.
- **08 Troubleshooting:** six cases — backups refused on a Debian 13 RAM-disk
  `/tmp`, fail2ban banning the installer, hardening backups acting as live
  configuration, a lost nginx.org source, stage-suffixed custom modules silently
  skipped, an unreachable release manager.
- **09 Reference:** current versions for getScripts, server_hardening,
  server-readiness, odoo_build_cache, setup-maintenance-cron and fr-local-deploy;
  a row for `passwort-setzen.py`.
- **02 nginx:** a pointer that `ups` keeps nginx from nginx.org current.
- **Capability card:** a refused pull-update job is reported to the release
  manager with exit code 2; the agent itself exits 1.

## Docs: COMPONENTS.md covers every script; fr-local-deploy.sh gets a version header (18.12.2026)

*docs/COMPONENTS.md · scripts/fr-local-deploy.sh 1.0.0 · usage/AGENT.md*

`docs/COMPONENTS.md` says it holds the feature set and version of every script, but
three headings were behind, seven changes around 19.11.2026 were missing, and a
dozen scripts had no section at all.

### Changed

- **Brought up to date:** `container2backup.py` 4.15.0 (one full backup a day,
  leftover staging directories removed, retention keeps the newest full archive),
  `server-readiness.py` 1.19.0 (`nginx_repo`), `server_hardening.py` 1.13.0/1.13.1
  (nginx.org in unattended-upgrades, backups out of the live directories),
  `getScripts.py` 9.40.0 (nginx.org kept current) and 9.42.0 (backup schedule
  migration), the retired-scripts cleanup, `odoo_build_cache.py` 1.7.2, and the
  cron overview at login. The getScripts list no longer claims it configures ZSH.
- **Removed:** the section on `update_docker_myodoo.py`, which left the repository
  with the switch to Fish (7.0.0). Sections renumbered.
- **New sections:** `bootstrap.sh`, `setup-maintenance-cron.sh` with the cron
  template, `pg-local-deploy.sh`, `fr-local-deploy.sh`, `deploy-nginx-base.sh`,
  `ngx-conf-wizard.sh`, `nginx-cert-guard.py`, `ssl-renew.sh`, `cleanup-weblogs.py`,
  `nightly-cleanup.sh`, `dist-upgrade-debian.sh`, `check_docker_volumes.sh`,
  `build_odoo.py` and `bin/boot`.
- **`fr-local-deploy.sh` 1.0.0:** first version header (the only delivered script
  without one); the comment still named it `local-deploy.sh`. No behaviour change.
- **Capability card:** `nightly-cleanup.sh` defaults to `MEMORY_THRESHOLD=80`, not 90.

## Docs: capability card and README brought up to the current toolkit (18.12.2026)

*usage/AGENT.md · ReadMe.md · scripts/README_BackUp.md · docs/usage/09-reference.md*

The capability card still described `ownerp_tui.py`/`tui`, withdrawn on 13.08.2026, in five
places — an agent reading it would have proposed a command that no longer exists. The README
named versions from the summer and none of the tools added since October.

### Changed

- **Capability card:** the TUI is gone from the table, the recipes and the guardrails;
  `konsole` and `dostat` have rows of their own. New rows for `ownerp_mute.py`,
  `ownerp_migrate.py`, `odoo_build_cache.py`, `docker_table.py` (`dps`/`dpsall`/`dpi`), the
  playbook generator and `passwort-setzen.py`, the image build chain and the fish helpers.
  `doup` loses `--dns-optimize` (removed long ago) and gains `--no-cache`; `wiz` covers
  `container2backup.yaml` too. The cron recipe lists all nine jobs, "Machine-readable outputs"
  lists every `--json` tool and exit code, and two contradictions are resolved
  (`pg-local-deploy.sh` has a non-interactive mode; the wizard edits `sizing` and
  `install_modules` besides scalars). A table row with unescaped `|` no longer breaks the table.
- **ReadMe.md (DE/EN):** current versions throughout; new entries for `dosize`, `pgup`, the pull
  update, `ownerp_mute.py`, `ownerp_migrate.py` and the test-restore playbooks; the restore row no
  longer says "being redone". The complete alias reference is `docs/usage/09-reference.md` —
  `fish/README.md` only lists the most-used ones, and the links now say so.
- **README_BackUp.md, 09-reference.md:** `--only-db` and `--validate` for `dobk`, `--no-cache`,
  `--type` and `--comment` for `doup`.

## Change: reference Dockerfiles start from the base images of 16.12.2026 (16.12.2026)

*Dockerfiles/v16-odoo/Dockerfile · Dockerfiles/v18-odoo/Dockerfile ·
Dockerfiles/v19-odoo/Dockerfile*

The three base images were rebuilt today for `eq-chatbot-core` 4.4.0. Python stays
on 3.13.18 / 3.12.16.

### Changed

- **v19:** `myodoo/prepare-v19:26.12.16-3.13.18` (was `26.12.05-3.13.18`).
- **v18:** `myodoo/prepare-v18:26.12.16-3.13.18` (was `26.12.05-3.13.18`).
- **v16:** `myodoo/prepare-v16:26.12.16-3.12.16` (was `26.12.05-3.12.16`).

`eq-chatbot-core` 4.4.0 reports the Anthropic tokens read from or written to the
prompt cache, which the chatbot weights in its daily allowance; 4.3.5 returns the
answers typed into PDF form fields. The AI modules of Odoo 16 to 20 now require
`eq-chatbot-core>=4.4.0,<5.0.0`, and Odoo 18 and newer refuse to install or update
them on an image with an older library — so a server needs this base image
before it receives those module versions. Everything else moves by minor or
patch releases only (openai, boto3, protobuf, qdrant-client and others).

Checked in each new image: `eq-chatbot-core` 4.4.0 with the new cache-token fields,
and imports of the chatbot, vector database, document, PDF, image and PostgreSQL
libraries.

## Test-restore playbooks can keep real company names (14.12.2026)

*Dockerfiles/playbooks/generate.py 1.8.0*

### Added

- **`generate.py --no-anonymize-companies`.** The anonymizing states renamed company
  partners like every other contact, so a test instance lost the customer and vendor
  names its users test against. With the new option those states write
  `anonymize_companies: false` into the restore step: contacts marked as a company keep
  name, address and contact data, while natural persons, bank accounts, employees and
  leads are anonymized as before. Needs odoodev 0.80.0 or newer; the playbook header
  names the version. Without the option the playbooks are unchanged. Sole traders
  entered as a company are personal data - check for them before switching it on.

## Fix: stage-suffixed custom module archives are extracted (14.12.2026)

*Dockerfiles/v16-odoo, v18-odoo, v19-odoo/build_odoo.py 2.8.0,
scripts/odoo_build_cache.py 1.8.0*

### Fixed

- **`xy_custom_modules_test.zip` and `xy_custom_modules_live.zip` are now
  extracted.** A customer pipeline that builds one package per stage names its
  archives with a suffix. `build_odoo.py` only knew names ending in
  `custom_modules.zip`: the suffixed packages were copied into the build, never
  extracted, and deleted by the cleanup. The build was green and Odoo ran on
  old code — or on an older unsuffixed package still lying in the build folder.
  The pattern is now `custom_modules(_[a-z]+)?\.zip$`, in `build_odoo.py` and
  in `odoo_build_cache.py`, which links the archives into the `zips/` mount
  (without that, a suffixed archive never reached the build at all).

### Changed

- **An old unsuffixed archive next to a suffixed one is skipped** with a
  WARNING naming it. Extracting both would bring back modules the new package
  no longer carries.
- **Two stages of the same archive stop the build** (`_test` and `_live` in one
  build folder): which one belongs in the image cannot be told. Since doup
  5.27.0 a failed build leaves the running container untouched.
- The commented `COPY` example in the reference Dockerfiles reads
  `*custom_modules*.zip`; `*custom_modules.*` does not match a suffixed name.

### Rollout

`ups`, then `doup` — the build scripts are synced into the build folder by
`doup` itself. A Dockerfile that renames the packages on `COPY` as a stopgap
keeps working; it can go back to the plain names afterwards.

## Add: doup checks the module states before `--modules` / `--install` (06.12.2026)

*scripts/update_docker_odoo.py 5.31.0*

### Added

- **A module selection that does not fit the database is refused before
  anything is stopped.** Odoo gives no warning in two cases: `-u` on a module
  that is not installed does nothing, and `-i` on an installed module reloads it
  in init mode on Odoo 16 and 18, which can overwrite records protected as
  `noupdate`. doup now reads the named modules' states from `ir_module_module`
  first and stops when
  - a module passed to `--modules` is not installed, or the database does not
    know it (a typo, or a new module that needs `--install`);
  - a module passed to `--install` is already installed (also `to upgrade` or
    `to remove`). The rule is the same on Odoo 19, where a second `-i` is
    harmless but pointless.

  A name the database does not know yet is accepted for `--install`: a new
  module enters the module list only during the update. A misspelt one still
  fails the run there (`invalid module names, ignored`).
- **How it asks.** The freshly built image is started once with the instance's
  own volume flags, so it reaches the database the same way the update will,
  and a short Python script reads the states through `psycopg2`. It runs after
  the image check and before the new image is tagged: the old container is
  still running, and a refusal leaves the server exactly as it was. No `--name`,
  no `-p`, and the password travels only as `-e PGPASSWORD`, also for instances
  with `db_password_via_env: false`. `--modules all` alone asks nothing.
- **No answer counts as a refusal.** If the image does not start, the database
  cannot be reached or the answer cannot be read, doup stops and names the
  cause. With `--install` at stake, "could not check" must not pass for
  "checked". Each selection run takes one short container start longer.

## Fix: `doup --install` is only for modules that are not installed yet (06.12.2026)

*scripts/update_docker_odoo.py 5.30.1 — help text and documentation only*

### Fixed

- **The documentation of `--install` claimed that an already installed module
  is left untouched.** That holds for Odoo 19 only. Odoo 16 and 18 mark every
  module named in `-i` for initialisation, installed or not, and reload it in
  init mode; that can overwrite records protected as `noupdate`. The `--help`
  text, `docs/usage/04-updates.md`, `usage/AGENT.md` and the entry below now
  say: use `--install` only for modules that are not installed yet, and
  `--modules` for installed ones. doup does not check the installed state
  itself.

## Add: doup updates or installs single modules instead of "update all" (06.12.2026)

*scripts/update_docker_odoo.py 5.30.0 · Dockerfiles/v16-odoo, v18-odoo/bin/boot 2.6.0 ·
Dockerfiles/v19-odoo/bin/boot 2.9.0 · fish/functions/linux/ownerp-help.fish 1.8.0*

### Added

- **`doup -s NAME --modules eq_a,eq_b`** updates only these modules (Odoo `-u`)
  instead of every module. Before, a database update was always
  `--update=all` (type F/N) or nothing at all (type M).
- **`doup -s NAME --install eq_new`** installs modules (Odoo `-i`) and updates
  nothing else; `--modules all --install eq_new` updates everything and
  installs as well. Both flags are repeatable, take comma-separated lists, and
  apply to this call only; nothing is written to the YAML.
- Everything is checked before a container is stopped or an image built: a
  container must be named with `-s`, its type must be F or N (type M updates no
  database and is refused with a hint to `--type F`), module names may contain
  only letters, digits and `_`, and `--install all` is refused.
- **An unknown module name fails the run.** Odoo logs `invalid module names,
  ignored` and exits 0; without this check a typo would have been reported as a
  successful update that changed nothing.
- `bin/boot` reads the selection from `ODOO_UPDATE_MODULES` /
  `ODOO_INSTALL_MODULES`, refuses anything but a list of module names before
  Odoo starts, and confirms it with a `module selection:` line. Without the
  variables it runs `--update=all` as before. When an image does not confirm the
  selection (an older boot), `doup` reports that everything was updated: a
  warning, or an error when modules were to be installed.
- The selection appears in the section header, in the run log header and as
  `modules` in `~/update-history.jsonl`.
- The command overview (`help`, shown once per session) names the flags in a
  line under the table: `single modules: doup -s NAME --modules MOD ·
  --install MOD`.

Without the new flags the `docker run` commands are byte-identical to 5.29.0.
The image is still rebuilt and the container swapped; only the database step
gets shorter. Odoo also updates modules that depend on a named one, and skips a
named module that is not installed without a message — `--install` is the flag
for that. `--install` is only for modules that are not installed yet: Odoo 16
and 18 reload an installed module named there in init mode, which can overwrite
records protected as `noupdate` (Odoo 19 ignores it).

## Fix: the getScripts output tests pass under pytest too (06.12.2026)

*tests/test_getscripts_output.py · tests/test_getscripts_network.py — no delivered script changed*

### Fixed

- **Eight console-output tests failed under pytest and passed under unittest.**
  getScripts.py sets up its console and log-file handlers with
  `logging.basicConfig()`, which does nothing when the root logger already has a
  handler. pytest attaches its log capture before the import, so the script's
  handlers were never attached and the tests read an empty console. The two
  console fixtures now attach the script's handlers themselves when they are
  missing and remove them after each test. On a server the script runs as
  `__main__` with an empty root logger and was never affected, so getScripts.py
  stays as it is.

## Change: tests independent of the disk, ty as an advisory type check (06.12.2026)

*tests/test_ownerp_state.py · ty.toml · CLAUDE.md — no delivered script changed*

### Changed

- **The `ownerp_state` tests no longer read the real disk.** `collect_backups()`
  measures the disk of the backup path, and `worst()` counts a full disk. On a
  development machine with a disk 85 % full or more, seven tests expecting `OK`
  got `WARN`. The shared fixture now answers with a fixed half-full disk; the
  tests of the measurement itself still call the real function.

### Added

- **`ty.toml`**: ty as a second, advisory type check, as in odoo-dev. It covers
  the delivered code only (`getScripts.py`, `scripts/` without `scripts/lib/`)
  and checks against Python 3.8, the Python of the oldest supported server
  (Ubuntu 20.04). It reports and never blocks; the unittest suite stays the
  gate. Baseline: 209 diagnostics, almost all optional values used without a
  `None` check. The command is in `CLAUDE.md`.

## Add: servers follow a rewritten history on GitHub instead of freezing (05.12.2026)

*getScripts.py 9.43.0 · tests/test_getscripts_history_rewrite.py · docs/COMPONENTS.md*

The history of this repository on GitHub is about to be rewritten, to remove data
that must not be public. Every server's checkout then holds the old commits.
`git pull` with `pull.ff=only` fails for good, and until now `update_repository()`
kept the old state with a warning. The server would never have received another
update.

### Added

- **`recover_rewritten_history()`**: runs when the pull fails because the branches
  diverged. A timeout or a network error never triggers it. It fetches
  `origin/<branch>` with an explicit force refspec and resets the checkout onto it
  only when all of the following hold:
  - The server's HEAD is listed in `history-rewrite.map` on the new branch, and its
    new ID belongs to that branch. The server then sits exactly on a rewritten
    upstream commit and has no commits of its own. The map is written at rewrite
    time from git filter-repo's commit map, one line
    `<sha256 of the old commit ID> <new commit ID>` per rewritten commit. The old IDs
    are hashed so the file is no index of the removed commits.
  - HEAD is the branch itself, neither detached nor another branch.
  - No merge, rebase, cherry-pick or bisect is unfinished.
  - No tracked file is modified, and none is hidden with skip-worktree or
    assume-unchanged.
  - No untracked or ignored file sits where the new branch adds a file.

  The old HEAD stays reachable under `refs/getscripts/before-history-rewrite-<stamp>`.
  Without a map nothing is reset and nothing is claimed.
- **A refused reset keeps the old warning and adds one line with the reason** and the
  command to look at it.
- **The "Repository updated" list reads `before..after` instead of the reflog
  (`HEAD@{1}`)**, which is missing without a reflog and wrong after a reset. After a
  rewrite it lists only the commits that follow the rewritten twin of the old HEAD.

### Note

The rewrite on GitHub happens only after the servers run 9.43.0. A server still on an
older getScripts freezes at its current state and keeps working. To put it back on
track by hand, first check `git -C ~/myodoo-docker status` for local changes, then run
`git -C ~/myodoo-docker fetch origin; and git -C ~/myodoo-docker reset --hard
origin/2026`.

## Change: reference Dockerfiles start from the base images of 05.12.2026 (05.12.2026)

*Dockerfiles/v16-odoo/Dockerfile · Dockerfiles/v18-odoo/Dockerfile ·
Dockerfiles/v19-odoo/Dockerfile*

The three base images were rebuilt today for `eq-chatbot-core` 4.3.4 and for
security fixes in pinned packages. Python stays on 3.13.18 / 3.12.16.

### Changed

- **v19:** `myodoo/prepare-v19:26.12.05-3.13.18` (was `26.11.24-3.13.18`).
- **v18:** `myodoo/prepare-v18:26.12.05-3.13.18` (was `26.11.24-3.13.18`).
- **v16:** `myodoo/prepare-v16:26.12.05-3.12.16` (was `26.11.24-3.12.16`).

Pillow 12.3.0 -> 13.0.0 in all three (43 advisories, 5 of them critical; the v16
image already carried 13.0.0 because pdfplumber pulled it in), pypdf 6.19.0 ->
6.21.4 on v18/v19 (18 denial-of-service advisories), oauthlib 4.0.0 -> 4.0.1.
`deepl` is held below 2.0 on v16/v18: 2.0.0 removed `deepl.Translator`, which the
DeepL translation modules use. `eq-chatbot-core` 4.3.4 imports PyMuPDF under its
current name, which silences a deprecation warning on every start.

Checked in each new image: `eq-chatbot-core` 4.3.4, Pillow 13.0.0, imports of the
chatbot, document, PDF, LDAP and PostgreSQL libraries, a rendered QR code, the
DeepL class (v16/v18) and `wkhtmltopdf`. Odoo's image, PDF and barcode tests ran
green against Pillow 13 and pypdf 6.21.4 on v18 and v19.

### Note

On a running server `check_dockerimage_odoo.py` sets the `FROM` line from the
release file at every `doup`, so these lines only serve new installations.
Existing servers receive the new base image once the release names it.

## Fix: a new server's first test playbook, first doup and PostgreSQL deploy without a terminal (27.11.2026)

*Dockerfiles/playbooks/generate.py 1.7.0 · scripts/update_docker_odoo.py 5.29.0 ·
scripts/pg-local-deploy.sh 1.6.0 · Dockerfiles/playbooks/ANLEITUNG.md ·
scripts/README_pg-local-deploy.md · tests/test_playbook_generate.py ·
tests/test_update_docker_odoo.py · tests/test_deploy_scripts.py · docs/COMPONENTS.md ·
docs/usage/09-reference.md · usage/AGENT.md*

Setting up a new customer server from scratch, through a remote-maintenance
wrapper without a terminal, ran into three gaps on 27.11.2026.

### Fixed

- **The test copy no longer talks to the live FastReport server while it is
  rebuilt.** The test settings file (`test-after-restore.sql`) ran only at the
  end of a restore playbook. Until then the copy held live's values, and the
  rebuild step starts Odoo on it: for the whole module update the test instance
  had live's `web.base.url` and live's FastReport URL and token. Neutralize
  empties only the token, and with an empty token Odoo still POSTs the report
  data to the URL. The file now also runs right after the restore, before Odoo
  first starts, and again at the end as before. It must therefore be safe to
  run twice (`UPDATE …` or `INSERT … ON CONFLICT … DO UPDATE`).
- **The first test playbook on a new server no longer stops at step 1.** It
  began with "Stop test-odoo", which fails when the container does not exist
  yet; the workaround was a placeholder container. The step now carries
  `on_error: continue`; the rebuild creates the container. A test container that
  is still running is still caught, because `server.restore` refuses to drop a
  database under a running Odoo.
- **The first `doup` of a new instance no longer reports two errors.** With no
  old container, `docker stop` and `docker rm` failed and were counted. When
  Docker says the container does not exist, both steps now print
  `skipped (no container yet - first run)`. Any other answer, Docker not
  responding included, runs them as before.

### Added

- **`pg-local-deploy.sh --non-interactive`.** Every prompt has an option
  (`--name`, `--basedir`, `--user`, `--db`, `--version`, `--role`, `--users`,
  `--profile`, `--port`, `--ssl`, `--pgvector`, `--recreate`; `--help`).
  Without a terminal `--version` and `--password-file` are required: the
  PostgreSQL major should match the dump to be restored, so there is no silent
  "newest", and the password comes from the first line of a 0600 file, never
  from an argument. An existing container is replaced only with `--recreate`,
  otherwise exit 1. Until now the only way was an answer file on stdin, where one
  missing line shifted every later answer, and a password prompt that hit the
  end of the file asked again forever; it now stops at EOF.

## Fix: fail2ban no longer bans the operator during the first installation (24.11.2026)

*scripts/bootstrap.sh 1.16.0 · tests/test_bootstrap.py · docs/usage/01-provisioning.md ·
docs/usage/09-reference.md*

On a fresh server the SSH session froze in the middle of the bootstrap, right
at `systemctl enable --now fail2ban`, and every new login from the same address
timed out. fail2ban's systemd backend reads the journal back over `findtime`
(10 minutes) on its first start; the operator's own mistyped passwords before
the login that started the installation counted, and the baseline jail exempted
only loopback. The address was banned for 24 hours, the session died, and with
it the rest of the bootstrap and of `getScripts.py` (unattended upgrades,
Python dependencies, scripts, cron, hardening).

### Fixed

- **The baseline `jail.local` exempts the operator.** `ignoreip` now carries,
  besides loopback, the `ALLOWED_IP_<n>` values of
  `~/.config/myodoo-docker/.env` (written by the first-run dialogue before the
  bootstrap is offered) and the addresses of every SSH session logged in at that
  moment (`who`, plus `SSH_CLIENT`). Values that are not a plain IPv4/IPv6
  address or network are dropped, because one malformed entry stops fail2ban
  from starting.
- **A re-run refreshes our own baseline.** A `jail.local` that starts with the
  bootstrap's marker line is rewritten and a running fail2ban restarted, which
  also lifts an existing ban of an admin address. A `jail.local` written by
  `server_hardening.py` (or by hand) is still left untouched.

## Change: reference Dockerfiles start from the base images of 24.11.2026 (24.11.2026)

*Dockerfiles/v16-odoo/Dockerfile · Dockerfiles/v18-odoo/Dockerfile ·
Dockerfiles/v19-odoo/Dockerfile*

The three base images were rebuilt today for two reasons: the Python security
releases of October 2026 and `eq-chatbot-core` 4.3.2 (the previous images carry
4.3.0).

### Changed

- **v19:** `myodoo/prepare-v19:26.11.24-3.13.18` (was `26.10.13-3.13.16`).
- **v18:** `myodoo/prepare-v18:26.11.24-3.13.18` (was `26.10.13-3.13.16`).
- **v16:** `myodoo/prepare-v16:26.11.24-3.12.16` (was `26.10.13-3.12.15`).

Python 3.12.16 and 3.13.18 fix CVE-2026-114583 (`tarfile.tar_filter()` accepted
link members resolving to the destination directory) and CVE-2026-115557 (`ssl`
now rejects certificate chains with the compromised eMudhra intermediate CA
keys), plus a cookie-domain check in `http.cookiejar`, a cleanup race in
`tempfile.TemporaryDirectory` and the bundled libexpat 2.9.0. The exact pins
of the images (Werkzeug, cryptography, lxml, Pillow, `setuptools<82` on v16) are
unchanged; about 40 unpinned packages moved to their current release.

Checked in each new image: Python version, `eq-chatbot-core` 4.3.2, imports of
the chatbot, document, PDF, LDAP and PostgreSQL libraries, `pip check` and
`wkhtmltopdf`.

### Note

On a running server `check_dockerimage_odoo.py` sets the `FROM` line from the
release file at every `doup`, so these lines only serve new installations.
Existing servers receive the new base image once the release names it.

## Change: doup shows a progress bar during the module update (23.11.2026)

*scripts/update_docker_odoo.py 5.28.0 · tests/test_update_docker_odoo.py · docs/COMPONENTS.md · docs/usage/09-reference.md*

Without `-v` the `update odoo` step showed only `Updating database <name>` and a spinner for
the whole module update, which can run for many minutes. Odoo reports every module it updates
together with its position (`Loading module sale (13/345)`); those lines were read and dropped.

- The step now shows a bar, the counter and the module being loaded:
  `Updating database prod [████████░░░░░░░░░░░░░░░░] 123/345 | sale_stock`. The spinner
  character stays in the line as the sign of life for a module that takes long.
- After the last module the bar is full and reads `finishing` - registry checks and
  translations still follow.
- Until Odoo names the first module, and in every other step (build, neutralize), the plain
  spinner stays. Warnings and errors still appear above the bar as before.
- The line is shortened to the terminal width (module name first, then the bar) and falls back
  to `#`/`-` on a terminal without UTF-8. Nothing changes under `-v`, in a pipe or under cron,
  and the run log is unaffected.

## Fix: test-instance playbooks switch cron jobs off again after the module update (23.11.2026)

*Dockerfiles/playbooks/generate.py 1.6.0 · Dockerfiles/playbooks/ANLEITUNG.md · Dockerfiles/playbooks/v16, v18, v19 · tests/test_playbook_generate.py · docs/COMPONENTS.md · docs/usage/09-reference.md · usage/AGENT.md*

`server.restore` switches the cron jobs off, but the full module update of the following
`server.rebuild` re-enables the jobs whose cron XML is not noupdate. They were due at once and
ran in the test container: they blocked the later `server.install` step (Odoo refuses module
operations while a cron holds `ir_cron`) and ran jobs such as report mails on a copy of live data.
A test server showed 9 active cron jobs after a run.

- New step "Switch cron jobs off again (the module update re-enabled them)" right after the
  rebuild in every restore playbook, running `UPDATE ir_cron SET active = false;` - the same
  statement as odoodev's `deactivate_cron` sanitize.
- With `install_modules` the step is repeated after the install step, because installing
  modules can re-enable jobs too. One shared constant in generate.py.
- The example playbooks in `v16`, `v18`, `v19` are regenerated. Existing playbooks on a server
  stay as they are until `generate.py` runs again.

## Change: EBICS steps in the test-instance playbooks are opt-in (23.11.2026)

*Dockerfiles/playbooks/generate.py 1.5.0 · scripts/ownerp_validate.py · Dockerfiles/playbooks/ANLEITUNG.md · Dockerfiles/playbooks/v16, v18, v19 · tests/test_playbook_generate.py · tests/test_ownerp_validate.py · docs/COMPONENTS.md · docs/usage/09-reference.md · usage/AGENT.md*

Every restore playbook used to contain "Switch off EBICS" and "Uninstall EBICS", although
only one server actually uses EBICS; on all others both steps did nothing.

- The steps are now only generated when asked for: `ebics: true` on the test container in
  `docker2update.yaml`, or `generate.py --ebics`. `--no-ebics` wins over the file. Default is
  off. A value that is not `true`/`false` is reported as a warning and treated as off.
- A server that needs the steps sets `ebics: true` on its test container and runs
  `generate.py` again; the steps then look exactly as before.
- generate.py prints `EBICS: steps included ...` or `EBICS: no steps ...` at the end.
- `ownerp_validate.py` knows the `ebics` key (type bool). The example playbooks in
  `v16`, `v18`, `v19` are regenerated without the EBICS steps.
- Existing playbooks on a server keep their EBICS steps until `generate.py` runs again.

## Fix: an unreachable release manager no longer breaks the build or logs the access code (23.11.2026)

*Dockerfiles/v16-odoo, v18-odoo, v19-odoo/check_dockerimage_odoo.py 3.5.0 · scripts/update_docker_odoo.py 5.27.1 · tests/test_check_dockerimage.py · docs/COMPONENTS.md · usage/AGENT.md*

When the release manager could not be reached for a moment, the check script had already
moved `release.file` aside, wget left an empty file in its place, and the build then failed
on `No valid release file` although the previous release was perfectly usable. The unhandled
error also printed the download URL - access code included - into the run log.

- The download goes to `release.file.download`, bounded by `--timeout=30 --tries=3`. Only a
  non-empty result replaces `release.file`; the previous one is kept as
  `release.file-<timestamp>` as before.
- On failure `release.file` and the Dockerfile's `FROM` line stay as they are, the message
  names wget's exit code (e.g. `4 (network failure)`) and never the URL, and the script exits 2.
- doup then builds with the previous release and reports `release manager not reachable`
  as a WARNING in its closing block instead of a debug line nobody sees.
- Run logs written by older versions may still contain the access code in a traceback
  (`update_*.log` in the build folder, kept 90 days by default).

## Change: the maintenance cron overview is shown at login (23.11.2026)

*fish/conf.d/50-prompt.fish 1.5.0 · tests/test_fish_help.py*

Arriving on a server now prints the cron overview (`docron --brief`) below the command
panel: which maintenance jobs are switched on, their schedule and when each last ran. Until
now only `ups` showed it. Like the panel it appears once per session, not in every tmux pane
or subshell. Nothing is printed for a user in restricted mode, on a server that does not have
`ownerp_cron.py` yet, or before the maintenance cron file is installed.

## Fix: odoo_build_cache no longer crashes on an archive listed twice in release.file (20.11.2026)

*scripts/odoo_build_cache.py 1.7.2 · tests/test_odoo_build_cache.py*

When a release.file listed the same archive twice, linking it into `zips/` a second time
failed with `FileExistsError`, the copy fallback then with `shutil.SameFileError`, and the
uncaught error ended the run: doup showed `cache release archives ... FAILED` and the build
folder was only half populated (the build still fetched the rest itself). A repeated name is
now linked once.

## Change: test playbooks no longer save the test instance first, and apply its own settings last (20.11.2026)

*Dockerfiles/playbooks/generate.py 1.4.0 · Dockerfiles/playbooks/ANLEITUNG.md · tests/test_playbook_generate.py · Dockerfiles/playbooks/v16, v18, v19 · docs/COMPONENTS.md · docs/usage/09-reference.md · usage/AGENT.md*

A test instance is overwritten on every run, and the safety backup in
`/opt/backups/prerestore` (the size of a full backup, never pruned) filled the disk by
about 8 GB per run - fatal for a nightly mirror.

- **Default:** the state playbooks start with "Stop test-odoo"; no `server.backup` step,
  no `wiederherstellen.yaml`. generate.py says `safety backup: off` and reports an older
  `wiederherstellen.yaml` in the output directory without deleting it.
- **`--safety-backup`** brings back the previous behaviour: every state playbook saves the
  test instance first, and `wiederherstellen.yaml` restores it.
- The example playbooks under `v16/`, `v18/`, `v19/` are regenerated with the default.
- **Settings of the test instance:** a restore brings the live values, and neutralizing
  empties the FastReport token (`eq_fr_core/data/neutralize.sql`). When
  `/root/.config/odoodev/test-after-restore.sql` exists (or `--after-restore-sql PATH`;
  empty = none), every restore playbook runs it after neutralizing and installing, then
  restarts the test container (Odoo caches configuration parameters) before the final
  verify. Typical content: `web.base.url`, the FastReport URL and token of the test server,
  an admin login without 2FA. odoodev reads the file at run time, so no secret is written
  into a playbook. A missing file is refused; a file readable by others is warned about.

## Change: install_modules - the test playbooks install extra modules after a restore (20.11.2026)

*Dockerfiles/playbooks/generate.py 1.2.0 · scripts/ownerp_validate.py 1.4.0 · scripts/ownerp_wizard.py 1.4.0 · scripts/ownerp_console.py 1.4.0 · scripts/docker2update.yaml · Dockerfiles/playbooks/ANLEITUNG.md · tests · docs/COMPONENTS.md · docs/usage · usage/AGENT.md*

A test instance often needs a few modules on top of the live state. A new optional
per-container field in `docker2update.yaml` names them, always on one line:

    install_modules: [eq_module_a, eq_module_b]

- **generate.py:** reads the field from the test container's entry (override:
  `--install-modules a,b`; an empty value means none). With modules every restore
  playbook gets the step "Install additional modules" (`server.install`) after
  "Neutralize" and before the final verify, and its header says `odoodev >= 0.78.0`.
  Without modules the output is unchanged, so the committed example playbooks stay as they are.
- **doval:** the key must be a list of names matching `[a-z0-9_]+` (the rule of odoodev's `server.install`); wrong type or
  bad name is an error with the line number, a repeated name a warning, `[]` is fine.
  A typo such as `instal_modules` is caught by the unknown-key suggestion.
- **wizup / konsole:** the list is written and replaced as a single flow line, like the
  sizing block. Input is comma-separated; empty input writes `[]` into an existing field
  and leaves an absent one alone. A list in block style is refused with a pointer to
  mcedit. wizup has the new menu entry 4; the konsole form shows the list as `a, b`.
- **doup** ignores the key (covered by a test).

## Change: doup builds the new image first and swaps afterwards, so a failed build no longer takes the instance down (20.11.2026)

*scripts/update_docker_odoo.py 5.27.0 · tests/test_update_docker_odoo.py · docs/COMPONENTS.md · usage/AGENT.md*

On the demo server the nightly update of one instance failed during the image
build: the release server could not be reached for a few seconds (`wget` exit 4,
then `build_odoo.py` aborted). The container and its image had already been
removed before the build, so the instance stayed offline until it was rebuilt by
hand the next morning. The instances updated a quarter of an hour before and
after it went through normally.

- **New order:** release manager, cache and sizing as before, then the build
  under the tag `<image>:doup-candidate` while the old container keeps
  serving, then `verify_built_image()` on that candidate. Only a candidate that
  built and passed verification is tagged as `<image>` (`:latest`); after
  that the old container is stopped and removed, PostgreSQL sizing runs, and
  the database update and start follow as before.
- **A failed or hollow build changes nothing on the instance.** The candidate
  tag is removed, the run prints `'<container>' was not touched: … NOT
  updated` and exits 1. The automatic retry for hollow layers is unchanged.
- **Shorter downtime:** Odoo is now down only for the database update, not for
  build plus update.
- **`docker rmi <image>:latest` is gone.** The previous image loses its tag
  when the new one is promoted and is pruned by the existing
  `docker image prune -f` at the end of a successful run, once its container is
  removed. After a failed database update it stays on disk as an untagged image
  until the next successful run.
- **Disk space:** during the build the old and the new image exist side by
  side, so the host needs room for one more image than before.
- **Not changed:** a failed database update still leaves the instance stopped
  (the old code cannot safely run on a partly updated database).

## Change: one full backup a day, the 14:00 run backs up databases only; leftover temp directories are removed (19.11.2026)

*scripts/container2backup.py 4.15.0 · scripts/myodoo-maintenance.cron · scripts/setup-maintenance-cron.sh 1.4.1 · getScripts.py 9.42.0 · Dockerfiles/playbooks/generate.py 1.1.0 (+ regenerated v16/v18/v19 playbooks) · scripts/README_BackUp.md · docs/usage/06-maintenance.md · usage/AGENT.md · tests/test_container2backup.py · tests/test_getscripts_backup_schedule.py*

On a customer server the free-space reserve refused the database backup: five
full archives of 8.2 GB each (two full runs a day, two days retention) took a
third of the disk, and staging directories of killed runs in `temp_path` took
the rest of the margin until the operator emptied it by hand.

- **Backup schedule:** the cron template runs the full backup (databases and
  filestores) at 02:00 and `--sql-only` at 14:00. The data keeps a 12-hour
  recovery point, attachments a 24-hour one; the disk holds roughly half the
  filestore copies. `ups` carries this to existing servers
  (`migrate_backup_schedule()`), but only when the installed file still has
  the old template's comment and an untouched `0 14 … container2backup.py`
  line: a rescheduled line, extra options, or a 14:00 run an operator set back
  to full after the migration stay as they are. A parked line stays parked.
  The old file is saved to `/var/backups/myodoo-docker` first; the result is
  byte-identical to a fresh install, so the readiness check stays green.
- **Leftover temp directories:** `container2backup.py` removes staging
  directories of earlier runs from `temp_path` at start, before any
  free-space check. Only while it holds the run lock (no other backup can use
  them), only directories directly under `temp_path` named
  `<name>_<YYYYMMDD>_<HHMMSS>[_xxxxxxxx]` that are empty or hold `dump.sql` /
  `filestore`, and only when older than one hour. Symlinks are never
  followed - a streaming run's `filestore` link to the live filestore is
  unlinked, not emptied. Without the lock it only warns.
- **Retention keeps the newest full archive** of every database: with
  `retention_days` 0 or 1 the cleanup after a 14:00 `--sql-only` run would
  otherwise have deleted the only archive that still has the filestore.
- **Test-restore playbooks:** the live-backup pattern spells out the timestamp
  (`…_dockerbackup_????-??-??_??-??-??.<ext>`), so the 14:00 archive
  (`…_sql_only`) is never picked as the newest backup - a test instance would
  have come up without its filestore. Regenerate server playbooks with
  `generate.py`.

## Feature: `fr-local-deploy.sh --non-interactive` (19.11.2026)

*scripts/fr-local-deploy.sh · tests/test_deploy_scripts.py · docs/usage/06-maintenance.md · docs/usage/09-reference.md · usage/AGENT.md*

The FastReport deploy script asked for every value at the terminal, so it
could not run from cron, Ansible or a remote session. It now takes them as
options; without options it behaves exactly as before, and options given in
interactive mode only skip their own question.

- `--non-interactive --name N --port P --token-file F [--basedir D] [--tag T] [--recreate]`
  never prompts; a missing required value stops the run with exit 1 before
  anything is created.
- The registry token comes from a file with mode 600/400 or from
  `FR_REGISTRY_TOKEN` — never from the command line, where `ps` would show it.
- Without `--tag` the newest release tag of the registry is used.
- Admin/superuser passwords and the JWT key are kept from an existing
  `appsettings.json` or generated. Generated passwords are written to
  `settings/generated-credentials.txt` (0600) instead of the screen, because
  the output of an unattended run ends up in logs.
- An existing container of the same name is left untouched (exit 0) unless
  `--recreate` is given; a foreign-owned volume is reset without asking (the
  interactive default).

## Fix: `ups` no longer overwrites an SCCS-managed shell configuration (19.11.2026)

*getScripts.py 9.41.0 · docs/usage/01-provisioning.md · docs/usage/09-reference.md · docs/COMPONENTS.md · tests/test_getscripts_sccs_guard.py*

In a personal account whose Fish configuration is synchronised by SCCS, `ups`
replaced `config.fish`, overwrote every conf.d file of the same name and pruned
every other `NN-name.fish` — a developer lost their project hooks
(`45-project-hooks.fish`) and PATH entries (`10-path.fish`). The
`config.fish.bak` it wrote is overwritten on every run and kept nothing.

- `sccs_manages()`: a home **not owned by root** with
  `~/.config/sccs/config.yaml` keeps its Fish configuration and
  `starship.toml`, unless the SCCS config sets `fish_config` /
  `starship_config` to `enabled: false`. An unreadable SCCS config counts as
  managed. Line-based, no PyYAML.
- Both paths are guarded — the normal run (also under `sudo`, which installs
  into `SUDO_USER`'s home) and the restricted mode. The install summary shows
  `fish config: skipped — managed by SCCS`; the restricted overview
  „Fish-Konfiguration: von SCCS verwaltet, übersprungen“.
- `/root` and every customer server without SCCS behave as before.

## Fix: hardening backups no longer act as live configuration (19.11.2026)

*scripts/server_hardening.py 1.13.1*

`backup_file()` wrote its copy next to the file (`20auto-upgrades.backup_<ts>`,
`99-hardening.backup_<ts>.conf`), and five of those directories are read as a
whole. apt loaded `20auto-upgrades.backup_<ts>` after `20auto-upgrades`, so the
OLD settings won; systemd (`docker.service.d`), modprobe, augenrules and sysctl
applied the old copy alongside the new one.

- Backups now go to `/var/backups/myodoo-docker/hardening/<original path>.backup_<ts>`
  (the same place `ownerp_cron.py` uses since 1.1.1). Rollbacks use the returned
  path and are unchanged.
- Every `--apply` first moves backups an older version left in `apt.conf.d`,
  `sysctl.d`, `modprobe.d`, `audit/rules.d` and `docker.service.d` there. Only
  names with the exact `.backup_YYYYMMDD_HHMMSS` marker are touched; an audit
  without `--apply` still writes nothing.

## New: nginx from nginx.org stays installable and current (19.11.2026)

*getScripts.py 9.40.0 · scripts/server_hardening.py 1.13.0 · scripts/server-readiness.py 1.19.0 · docs/usage/04-updates.md*

Two nginx CVEs (CVE-2026-123007, CVE-2026-123633; HTTP/2, fixed in nginx 1.30.7)
showed that nothing kept nginx current on our servers: unattended-upgrades only
allows the distribution's origins, and a release upgrade had switched the
nginx.org source off (Ubuntu 22.04 to 24.04 left only `nginx.list.distUpgrade`
and `nginx.list~`, which apt does not read).

- `ups` (getScripts 9.40.0) repairs the nginx.org source when no active entry
  names the current release, then upgrades nginx and every installed
  `nginx-module-*` in one apt call, checks `nginx -t` and the service and
  reinstalls the previous exact versions on failure. A distribution nginx
  (version without `~`) is never switched; it is reported with the interim
  mitigation (`http2 off;`). Silent when nothing is to do. Backups of edited
  apt files go to `/var/backups/myodoo-docker`.
- `server_hardening.py` 1.13.0: the unattended-upgrades drop-in now allows
  `origin=nginx,codename=${distro_codename}` and passes
  `--force-confdef --force-confold` (a modified `nginx.conf` otherwise makes
  unattended-upgrades skip the package). The audit FAILs when nginx.org nginx
  is installed and the drop-in lacks the origin; applying rewrites the file, so
  existing servers get it on the next hardening run.
- `server-readiness.py` 1.19.0: new check `nginx_repo` (SKIP without nginx, WARN
  for the distribution package or a pending update, FAIL without an active
  source for the current release; fix: `ups`).
- All three count nginx as installed only in dpkg state `ii`. A removed nginx
  keeps its version in dpkg (`rc`, config files left), and getScripts would
  otherwise have tried an upgrade, failed `nginx -t` and "rolled back" by
  installing nginx on a host that had none.
- apt and dpkg run in the C locale (getScripts) / `apt-cache policy` does
  (readiness): their output is parsed, and on a German server apt answers
  "Installationskandidat:" instead of "Candidate:". Found on the first live run,
  where every unit test had passed and nothing was upgraded.

## New: `pgup`, the PostgreSQL Patch Update (18.11.2026)

*scripts/ownerp_pg_update.py 1.0.0 · scripts/container2backup.py 4.14.0 · getScripts.py 9.39.0 · scripts/server-readiness.py 1.18.1 · fish/conf.d/33-aliases-backup.fish · usage/AGENT.md · docs*

`pgup` moves a PostgreSQL container to the newest patch release of its major
version. Bare `pgup` on a terminal shows an overview with recommendations and
lets the operator pick containers by number; `pgup --json` is read-only;
unattended runs need `--container NAME --no-input`. Before the switch the
database is backed up: databases listed in `container2backup.yaml` through
`container2backup.py`, all others with an own `pg_dump` below
`<deploy dir>/pre-update/` (never deleted). A legacy container (started with
`docker run` or `pg-local-deploy.sh`) is converted to a compose file; the old
container is renamed to `<name>-pre-<version>` and is never removed by the tool.
Odoo containers on the database are stopped during the switch and started only
after the new server is verified. A failed update is rolled back
(exit 1); `pgup --rollback NAME` goes back later: it asks once on a terminal,
needs `--no-input` without one, and for an update older than 7 days asks again
or needs `--force`. If any named container has a problem nothing is started
(exit 2). A dropped SSH session or a `kill` ends the run like Ctrl-C (Odoo is
started again or the old server is put back); what could no longer be printed
is in `~/pg-deploy/state/pgup-lost-terminal.log`. A compose file that already
lies in the deploy directory of a legacy container is kept as
`docker-compose.yml.replaced-<time>`. The `pgup` alias and a row in the login overview come with it;
`getScripts.py` 9.39.0 delivers the script, also in the restricted Docker tier;
`chk` (`server-readiness.py` 1.18.1) reports an outdated copy on a server.

`container2backup.py` 4.14.0 gains `--only-db NAME` (repeatable): only the named
databases are backed up, no services; an unknown name is refused before
anything starts.

Docker Hub finding behind the base pinning: the plain `postgres:16.x` tag is
the Debian bookworm image up to 16.8 and the trixie image from 16.9 on. A base
change alters text collation, so `pgup` always pins the base the running
container already has.

## FastReport Deploy: 2027 Images Got the Legacy Mount Path (16.11.2026)

*scripts/fr-local-deploy.sh · tests/test_deploy_scripts.py*

A container deployed from a `2027.x` image died at start with
"The configuration file 'wwwroot/App_Data/settings/appsettings.json' was not
found". The script chose the mount path by the rule "tag contains 2026";
every other tag fell into the branch for the old images and was mounted under
`/app/fr_api/wwwroot`, while the image reads `/app/wwwroot`. Changing the tag
in the generated `docker-compose.yml` by hand kept the wrong paths.

### Fixed

- **Mount path no longer expires with the year.** Only a tag with a leading
  year before 2026 gets `/app/fr_api/wwwroot`; newer years and unversioned
  tags (`latest`, branch tags) get `/app/wwwroot`.

### Repairing an affected instance

In `/opt/fast-report/<name>/docker-compose.yml` replace `/app/fr_api/wwwroot/`
by `/app/wwwroot/` in the five volume lines, then recreate the container with
`docker compose -f /opt/fast-report/<name>/docker-compose.yml up -d`. The data
on the host is untouched.

## Backups: No Staging on a RAM Disk (13.11.2026)

*container2backup.py v4.13.0 · ownerp_migrate.py v1.6.1 ·
scripts/container2backup.yaml · scripts/README_BackUp.md · docs/COMPONENTS.md ·
docs/usage/09-reference.md · usage/AGENT.md*

On a Debian 13 host with 7.6 GiB RAM every database backup was refused, even
one of 37 MiB: "not enough free space on /tmp/… - free 3.8 GiB … reserve to
keep 5.0 GiB". Debian 13 mounts `/tmp` as a tmpfs of half the RAM, the config
had no `temp_path`, and the free-space reserve of 4.12.0 demands at least
`min_free_gb` (5 GiB) free - more than that RAM disk holds in total. Service
backups and rsync still ran, so only the "Backup FAILED" summary showed it.

### Fixed

- **No staging on a RAM disk by default.** Without a usable `temp_path`, a
  tmpfs `/tmp` is replaced by `/var/tmp` when that is on disk; the run says
  so. A dump staged in RAM also competes with Odoo and PostgreSQL for memory,
  and without swap ends in the OOM killer.
- **Reserve on a RAM disk is percent only.** `min_free_gb` protects a root
  disk; on a tmpfs only `min_free_percent` applies. The refusal now names
  `temp_path` as a remedy next to `backup_path`.
- **Template and migration stage on disk.** `container2backup.yaml` and the
  YAML generated by `ownerp_migrate.py` use `temp_path: /var/tmp/odoo_backup`
  (was `/tmp/odoo_backup`, a RAM disk on Debian 13).

## Sizing Assistant: Workers, Memory Limits and PostgreSQL from the Hardware (09.11.2026)

*ownerp_sizing.py v1.0.0 (new) · update_docker_odoo.py v5.26.0 ·
ownerp_validate.py v1.3.0 · ownerp_wizard.py v1.3.0 · ownerp_console.py v1.3.0 ·
server-readiness.py v1.18.0 · pg-local-deploy.sh v1.5.0 · getScripts.py v9.38.0 ·
fish/conf.d/33-aliases-backup.fish v2.1.0 · docs/COMPONENTS.md ·
docs/usage/04-updates.md · docs/usage/09-reference.md · usage/AGENT.md*

Worker counts, memory limits and PostgreSQL memory were copied from a template
or guessed per host, and nobody could tell afterwards why a server ran with
the values it had. The sizing assistant computes them for the whole host from
one budget, gives a reason for every value, and never overwrites a value
somebody set by hand. It is opt-in: only an instance whose `docker2update.yaml`
entry has a `sizing:` block is touched.

### Added

- **`ownerp_sizing.py` and the `dosize` alias.** A read-only report with
  hardware, budget, per-instance values, reasons and deviations. `--json`,
  `--review NAME` (asks per value, y / N / q, needs a terminal) and
  `--cpus N --ram-mib M` for a what-if. Exit 0 fits, 1 over budget or
  warnings, 2 configuration unreadable. Delivered by `ups`, also in the
  restricted Docker tier, and listed in the login overview.
- **The `sizing:` block.** `profile` (required: live | test | demo), `users`
  (optional, live), and the overrides `workers`, `max_cron_threads`,
  `limit_memory_soft_mb`, `limit_memory_hard_mb`, `db_maxconn`,
  `pg_shared_buffers_mb`, `pg_max_connections`. A value below the minimum is
  ignored with a warning. Set it with `wizup` (menu "Set role/sizing"), in
  `konsole`, or by hand; `doval` checks it.
- **`doup` applies the sizing.** `odoo.conf` is written right after the
  release-archive step with a `.bak_<timestamp>` backup and a gate that no
  foreign setting may change. PostgreSQL is changed in the restart window
  while Odoo is stopped, for a local database container only, verified with
  `SHOW` and rolled back from `postgresql.conf.bak_<timestamp>` on failure.
  `doup -s NAME` recomputes the whole host and applies one instance.
- **`chk` check `odoo_sizing`.** Only on hosts with a sizing block, otherwise
  SKIP. FAIL when the current need plus PostgreSQL exceeds RAM; WARN when over
  budget, when the current need is above the budget, or with plan warnings.
- **`pg-local-deploy.sh` 1.5.0** asks the role and takes the PostgreSQL memory
  values from the shared calculation; on any failure the four fixed profiles
  apply as before.

### Behaviour worth knowing

- **A hand edit wins.** `doup` writes a value only when it still equals the
  repo template's value, was accepted in `dosize --review NAME`, or is an
  explicit override in the block. Every kept value is reported ("key: hand X,
  recommended Y - unchanged"). To adopt a recommendation for such a key, put
  the value in the block as an override or accept it in the review; the review
  offers every value kept by hand or hand-edited after `doup` wrote it. Until
  the first review `doup` writes only values that still equal the template.
- **A shared database container is left alone.** When another entry of
  `docker2update.yaml` (active or parked) has the same `db_host`, `doup` leaves
  PostgreSQL unchanged with one WARNING ("database container X is shared with
  Y - PostgreSQL left unchanged"): only one instance's Odoo is stopped, and the
  plan's values would fit that instance only. `dosize` and `chk` show the same
  note.
- **PostgreSQL needs root.** Without it (restricted tier) `postgresql.conf`
  cannot be read; the step is skipped with "PostgreSQL settings need root", an
  info line, not an error.
- **A rolled-back value is not retried every run.** It is kept as a hand value
  until it is accepted in `dosize --review NAME` or made an override, so a
  refused change does not cost a database restart on every `doup`.
- **Instances without a block are counted as they run.** They are never
  squeezed to minimal staffing, because `doup` never writes them; when they
  leave too little, the plan says "over budget" with the real need.
- **Sizing never aborts an update.** Errors are ERROR lines, the update goes on
  with the unchanged config, the run exits 1 and the summary shows "sizing
  errors N".
- **Over budget is a warning.** A host too small even for the minimal staffing
  gets that staffing and "over budget: minimal staffing needs N MiB, budget M
  MiB"; `doup` exit status is unaffected. `doup` prints every plan warning
  (over budget, an override above the budget, too many processes) as a WARNING
  in the plan's own words, and a block without a valid profile as a WARNING
  that points at `doval`.

## A Full Root Disk: Double Backup Runs, Zipped Hardlinks, No Reserve (09.11.2026)

*container2backup.py v4.12.0 · server-readiness.py v1.17.0 · getScripts.py
v9.37.0 · setup-maintenance-cron.sh v1.4.0 · ownerp_validate.py v1.2.0 ·
scripts/container2backup.yaml · scripts/README_BackUp.md · docs/COMPONENTS.md ·
docs/usage/05-backup-restore.md · docs/usage/06-maintenance.md ·
docs/usage/09-reference.md · usage/AGENT.md*

On a customer server the root disk filled up and a PostgreSQL container
crash-looped on "No space left on device". Three faults added up. A legacy
root crontab still started every backup a second time in the same second,
next to the managed `/etc/cron.d/myodoo-maintenance`; both runs shared one
temp directory, so every database backup failed from 06.11.2026 on and
retention never ran. The `docker_builds` service backup zipped the release
archives in `zips/` — hardlinks from `/opt/odoo-build-cache`, 1.8 GB per
copy, twice a day, 14 days kept. And nothing checked the free space before a
backup started.

### Added

- **`exclude:` per service in container2backup.** A glob list relative to
  `source_path`; a pattern without `/` matches at any depth. The built-in
  default for the service `docker_builds` is `["*/zips"]` (the folder holds
  regenerable release archives). `exclude: []` switches the default off, an
  explicit list replaces it. Works for 7z, zip, gzip and zstd; with excludes
  active symlinks are stored as links instead of being followed into
  excluded content. The size estimate counts each inode once and skips
  excluded paths.
- **A free-space reserve.** `defaults.min_free_percent` (10) and
  `defaults.min_free_gb` (5); the reserve is the larger of percent of the
  filesystem and the GB value and is checked before every database and
  service backup. A refusal is an ERROR: the item fails, its old archives are
  kept and the run exits 1. Setting both to 0 disables the check.
- **An exclusive run lock.** `/run/lock/container2backup.lock` (fallback
  `<temp_path>`): a second run exits 1 and writes nothing. The temp directory
  is now unique per run.
- **`backup_capacity` ("Backup growth") in server-readiness.** Projects every
  archive series at full retention (average recent archive × `retention_days`
  × runs per day). FAIL when the additional need exceeds the free space minus
  the reserve; WARN above 50 % of the filesystem or with under 7 days of
  headroom. Orphaned `*_dockerbackup_*` series — the prefix matches no
  configured database or `data_container`, for example after a container
  rename — are never pruned by retention; they get a WARN with an `ls` fix,
  never an `rm`.
- **`ups` neutralises legacy root-crontab lines on every run.** Lines that
  start a job `/etc/cron.d/myodoo-maintenance` runs actively are commented
  out with the marker `#OWNERP-MOVED-TO-CRON.D# ` — nothing is deleted — and
  the crontab is saved to `/var/backups/myodoo-docker/crontab-root.<timestamp>`
  first. The install report lists what moved; a clean server stays silent.
  Stray files in `/etc/cron.d` are never changed automatically.
  `setup-maintenance-cron.sh` does the same after installing and has a
  `--neutralise-legacy` mode that getScripts uses.
- **`ownerp_validate.py` knows `exclude`, `min_free_percent` and
  `min_free_gb`**, so `doval` no longer reports them as unknown keys.

### Changed

- **A failed service backup now skips that service's retention and makes the
  run exit 1.** Before, it exited 0 and pruned the old archives anyway.
- **The duplicate-cron fix line in server-readiness is a fish one-liner** that
  saves the root crontab and comments out the legacy lines, instead of the
  `crontab -e` hint.

### Tests

- 1616 tests (+75): excludes in all four formats, the free-space reserve, the
  run lock, failed service backups, `backup_capacity`, the legacy-crontab
  neutralisation in the shell script and in getScripts, and the new validator keys.

## DNS Diagnosis Tells a Provider Firewall from a Dead Network (29.10.2026)

*getScripts.py v9.36.0 · docs/COMPONENTS.md · docs/usage/08-troubleshooting.md ·
docs/usage/09-reference.md*

On a fresh netcup host, `ups` failed with `Could not resolve host: github.com`
and the DNS diagnosis sent the operator to `ufw status verbose`. UFW was
fine. The provider firewall in front of the server tracks TCP connections
but not UDP, so every DNS reply was dropped while `curl` to the same address
worked — and the first visible symptom had been a 15-second login delay,
fastfetch waiting for three resolver timeouts before its own one-second
limit even applied.

### Added

- **A TCP counter-probe in `diagnose_dns_failure()`.** When the direct UDP
  query to 1.1.1.1 fails, `direct_tcp_probe()` completes a handshake to
  1.1.1.1:443 (nothing is sent). Success means the network is up and only
  UDP replies are being dropped: the text now names a firewall in front of
  the server, the rules to add there (incoming UDP from source port 53 for
  DNS and 123 for NTP, destination ports 32768-60999) and the `dig` vs
  `curl` check to confirm it. Both failing keeps the previous ufw/proxy
  hint, so a proxy-only host reads as before.

### Tests

- 1541 tests (+3): the firewall branch, the probe not running when DNS
  answers, and the probe returning False instead of raising.

## SSH Port Change Explained in a Box (29.10.2026)

*getScripts.py v9.35.1 · fish/config.fish v1.1.0 · docs/COMPONENTS.md ·
docs/usage/09-reference.md*

The first live run of the guided setup on an empty host went through, and two
things still needed explaining. The hardening question said "SSH-Port 16667
statt 22" and, one line later, that port 22 stays open — read together, it was
not clear which port was in force when. And the run ended in
`-bash: set: -g: invalid option`: the shell was still bash, and bash sourced
`config.fish`.

### Changed

- **The port change is three framed steps.** Before: SSH only on the old
  port, this session. After `j`: the new port is added, the old one stays
  open, keep this session. Then: log in over the new port and run `ups` —
  only that run closes the old port. The provider-firewall note sits in the
  same box. The frame falls back to ASCII when the terminal cannot encode it.
- **A run that leaves a port change pending ends with "Jetzt neu anmelden"**,
  after `Script completed successfully!`, naming `ssh -p <new port>` and the
  `ups` that closes the old port. The new login also starts the new login
  shell, so no `exec fish` is needed.

### Fixed

- **`source ~/.config/fish/config.fish` from bash or zsh** prints
  "Das ist die Fish-Konfiguration - Fish starten mit: exec fish" and returns
  instead of failing on `set -g`. The guard line parses in all three shells
  and leaves fish with status 0, so `ups`, which sources the file, still
  returns 0.

## Guided First Setup (27.10.2026)

*getScripts.py v9.35.0 · scripts/server_hardening.py v1.12.0 ·
scripts/server-readiness.py v1.16.0 · scripts/ownerp_migrate.py v1.6.0 ·
ReadMe.md · docs/usage/01-provisioning.md · docs/usage/09-reference.md ·
docs/COMPONENTS.md · usage/AGENT.md*

The 9.34.0 rollout on two empty Debian 13 hosts worked and still left the
operator confused: the readiness report told them to install the maintenance
cron by hand, the next `ups` opened a recovery dialogue about containers that
did not exist, and the hardening offer refused the very port change the
operator had just typed in and pointed at six manual steps. Decision: the
values are collected once, the installation runs through, and at the end one
explicit question applies the hardening — port change included. Design:
`docs/superpowers/specs/2026-10-27-guided-first-setup-design.md`.

### Added

- **SSH port change as a transition** (`server_hardening.py --ssh-transition
  begin|finish|status`). `begin` makes sshd listen on the old *and* the new
  port (temp file, `sshd -t`, backup, atomic replace, reload, then `sshd -T`
  and an SSH banner on the new port — any failure restores the backup),
  records the transition in `/root/.config/myodoo-docker/ssh-transition` and
  applies ufw, fail2ban and ssh with both ports admitted. It refuses when the
  marker contradicts `SSH_PORT`, no `ALLOWED_IP_n` exists, sshd's ports cannot
  be read, a `sshd_config.d` drop-in sets `Port` (the file is named), another
  process holds the new port, or an SSH session from an address outside the
  allowlist is open; an active `ssh.socket` (Ubuntu) is switched to
  `ssh.service` first. `finish` closes the old port only after an established
  session on the new port from an admin address exists, removes the UFW rules
  for the old port and the marker, and prints one line (`none | pending OLD ->
  NEW | closed OLD -> NEW`). While the transition is pending the audit expects
  both ports and reports `Portwechsel läuft: anmelden über NEW, dann ups`.
- **`server_hardening.py --no-reboot`** applies `auto_updates` with
  `Automatic-Reboot "false"` whatever `hardening_config.yaml` says.
- **getScripts installs the maintenance cron itself** (`ensure_maintenance_cron`):
  once, when `/etc/cron.d/myodoo-maintenance` is missing and Docker is present,
  with the result in the install report. Never re-run on a host that has the
  file (that would reset `docron` edits).
- **Fresh-server mode**: Docker present, no container ever created, no YAML.
  `offer_noconfig_recovery()` stays silent, `ownerp_migrate.py` prints
  `No Odoo instance yet — create the first one with: wizup` (nothing under
  `--quiet`), and the run ends with `Noch keine Odoo-Instanz. Nächster
  Schritt: wizup`.

### Changed

- **The hardening offer is one question.** Instead of the four-option menu,
  `ups` prints what applying means — new SSH port instead of the live one (only
  on a port change), access only from the admin addresses, firewall on,
  fail2ban, automatic security updates *without* the nightly reboot — plus the
  note that the old port stays open until the first login over the new one and
  that a provider firewall must open the new port, then asks `Härtung jetzt
  anwenden? (j/N)`. `j` with a pending port change runs `--ssh-transition
  begin` first; the other modules follow as before (harmless, docker with its
  restart rule, AIDE). Anything else prints the "Später" line, which names
  `chk`, `server_hardening.py --help`, `ownerp_mute.py <id>` and the command
  for the nightly reboot. The separate reboot prompt is gone (`--no-reboot` is
  always passed); "show commands" and "mute" are no longer menu items.
- **Every `ups` finishes a pending transition** (`finish_ssh_transition`, right
  after the package step, terminal or not): `ssh port: updated — 22
  geschlossen, sshd lauscht auf 16667`, or `ok — Portwechsel läuft`.
- **The lockout gate keeps only what no automation may decide**: no admin
  addresses in the `.env`, unreadable `sshd -T`/`ss`, or an open SSH session
  from an address outside the allowlist (named, with the hint to add it). The
  port-change and `ssh.socket` blockers moved into the transition. When the
  gate blocks, firewall/fail2ban/SSH wait with one status line and the other
  areas are still offered. A muted `hardening_ssh` with `SSH_PORT` still
  differing from the live port blocks them too — UFW would otherwise open
  only the port sshd is not on. On Ubuntu, `begin` puts `ssh.socket` back and
  stops when `ssh.service` does not come up after the switch.
- **The first-run SSH block** no longer says the port is "only recorded": the
  hardening at the end of the installation changes it and asks once before.
- **server-readiness 1.16.0**: `backup_config`, `update_config` and
  `backup_recency` are SKIP (`no Odoo instance yet — wizup`) when the file is
  missing on a host with Docker and zero containers; a present config whose
  containers are gone stays FAIL. A missing backup log with the cron installed
  names `wizbk` as the fix, not the cron setup.
- Docs: the six manual port-change steps are replaced by the transition in
  *SSH-Port wechseln / Changing the SSH port*; `setup-maintenance-cron.sh` is
  documented as something `ups` runs itself.

### Removed

- `PORT_CHANGE_STEPS`, the hardening menu, the separate auto-reboot prompt and
  the `ssh.socket` blocker in getScripts.py.

## First Run on a Fresh Server (27.10.2026)

*getScripts.py v9.34.0 · scripts/ownerp_migrate.py v1.5.1 · scripts/server-readiness.py
v1.15.0 · README.md · docs/usage/01-provisioning.md · docs/INSTALLATION_GUIDE.md ·
docs/COMPONENTS.md · usage/AGENT.md*

The toolkit was rolled out onto an empty Debian 13 the way the README one-liner
says — install git, clone, run `getScripts.py` — and the run reported success
with no usable result: Fish installed but not recognised, the hardening audit
failing on a `.env` it had just been handed, a `--from-docker` hint on a host
without Docker, and a `.env` pre-filled with port 22 and the current session's
address. Design: `docs/superpowers/specs/2026-10-27-first-run-fresh-server-design.md`.

### Added

- **getScripts offers `bootstrap.sh` on a fresh server.** When `docker` is
  missing right after the clone, `offer_bootstrap()` lists what bootstrap
  installs (Docker CE, nginx, certbot, UFW off, fail2ban, unattended upgrades,
  python3-yaml/-dotenv, curl/git, UTF-8 locale) and runs it on a yes, with
  `RUN_GETSCRIPTS=0` so bootstrap does not call getScripts in turn. Output is
  streamed, there is no timeout, the outcome lands in the install report and
  the run continues either way. Without a terminal only the command line is
  printed. A decline is remembered in
  `~/.config/myodoo-docker/bootstrap-declined`, so a host that deliberately
  runs without Docker is asked once, not on every `ups`.
- **The first-run dialogue asks for the SSH access.** Third block after proxy
  and DNS: the fixed SSH port (suggested from `sshd -T`) and the admin
  addresses, comma-separated (suggested: the connected sessions). Every entry
  must be a single address — networks are rejected by name — and the `.env` is
  written at once, 0600: rendered from `scripts/.env.example` when the clone
  exists, otherwise as a minimal file carrying only `SSH_PORT` and
  `ALLOWED_IP_<n>` and the template path. A port other than the live one is
  recorded, not changed; the hardening's lockout gate waits until sshd
  listens there and prints the six steps. An existing `.env` is shown, never
  rewritten; `--reconfigure` asks again when none exists.
- `ensure_base_packages()` installs `curl` and `ca-certificates` before the
  Fish setup when curl is missing.
- `run_install_packages()` wraps the package step: an apt failure there is an
  install-report line, and the offers and reports behind it still run.

### Changed

- Migration, no-config, storage-driver and hardening offers now run after
  `install_packages()`, which delivers PyYAML and python3-dotenv. Before, the
  hardening audit on a fresh host reported `ssh.port invalid: ''` for the
  `.env` created two lines above, because python3-dotenv was not installed
  yet.
- `ownerp_migrate.py` 1.5.1: with no CSV, no YAML and no Docker the hint
  names `bootstrap.sh` (ups offers it) and `wizup` instead of `--from-docker`.
- `server-readiness.py` 1.15.0: `backup_config` and `backup_recency` SKIP
  with "docker not installed", like `update_config`.
- A missing bat or 7zz on a fresh host is INFO, said once, not three ERROR
  lines; "bat older than upstream" after an apt install is INFO.
- `resolve_install_home()` is the one home resolution for the scripts, the
  Fish configuration, the first-run marker and the `.env`; the legacy marker
  location is still honoured.
- README one-liners install `git python3-requests` together and end in
  `exec fish` — bash cannot source a Fish configuration file.

### Fixed

- **Fish was installed and not recognised.** Fish 4.9 localises its version
  line (`fish, Version 4.9.3` under a German locale); the case-sensitive match
  treated it as missing and `install_fish_if_needed()` fell through silently.
  Every `--version` probe now runs through `probe_output()` under `LC_ALL=C`
  with a case-insensitive match, and the Fish outcome is in the install report
  — including the case "apt reported success, but `fish --version` gave no
  version".
- **A failed mcedit verification aborted the whole run** before the install
  report. `mcedit --version` exits 1 when nothing exported `TERM`, and
  `apt-cache policy` speaks the locale ("Installiert:"), so the update check
  never fired under a German `LANG`. Both go through `probe_output()` now
  (`TERM=dumb` when unset), and a verification failure is an install-report
  line, not an abort.
- **Root without the `sudo` package.** Every privileged command was spelled
  `sudo …`; a root-only minimal Debian failed every apt call. As root,
  `run_command()` drops the command-position `sudo` word and the seven direct
  `sudo tee` writes go through `write_system_file()`.

## Test Instance Playbooks for odoodev (21.10.2026)

*Dockerfiles/playbooks/generate.py v1.0.0 (new) · Dockerfiles/playbooks/passwort-setzen.py
v1.0.0 (new) · Dockerfiles/playbooks/ANLEITUNG.md · Dockerfiles/playbooks/v16/ ·
Dockerfiles/playbooks/v18/ · Dockerfiles/playbooks/v19/ ·
docs/COMPONENTS.md · docs/usage/09-reference.md · usage/AGENT.md*

Rebuilding a test instance from the live backup was a sequence of manual steps.
odoodev server playbooks now do it in one run, for Odoo 16, 18 and 19, with the test
instance `test-odoo` / `test-db` as target and the newest `live-odoo` backup as
source.

### Added

- **`generate.py`** writes the playbooks for one server. It reads the test
  database and its data directory from `~/docker2update.yaml` and the backup
  directory, the database name in the live backup files and the archive format
  from `~/container2backup.yaml`; every value can be overridden. `v16/`, `v18/`
  and `v19/` hold the playbooks generated with the templates' values as examples.
- **Five data states:** `neutral`, `anonym`, `anonym-leer` (plus chatter and
  attachments deleted), `stammdaten` (transactional data deleted) and
  `vorlage` (customer, vendor and contact partners deleted as well). Every
  state saves the test instance first, restores via a staging database,
  rebuilds and updates the image with `doup --type F`, and ends neutralized
  (crons and mail servers off, bank sync removed, `odoo-bin neutralize`) and
  verified.
- **EBICS** is switched off before Odoo starts (configuration and users
  inactive, stored passphrases cleared) and then uninstalled with odoodev's
  `server.uninstall`. Marking the modules `to remove` via SQL does not work:
  the rebuild's `-u all` resets them, and `odoo-bin -u` next to the serving
  process deadlocks.
- **`wiederherstellen.yaml`** puts back the state saved before the last run;
  **`passwoerter.yaml`** with `passwort-setzen.py` sets one common password
  for every user (only its pbkdf2 hash is stored, in a root-only env file)
  and switches 2FA off.

Needs odoodev 0.75.7 or later. The backup is unpacked in
`/opt/backups/restore-tmp`, because the backup directory may be a read-only
network share. Encrypted and SQL-only backups cannot be restored.

## Pull Update: the Server Asks the Release Manager (14.10.2026)

*scripts/ownerp_pull_update.py v1.0.0 (new) · scripts/update_docker_odoo.py v5.25.0 ·
scripts/myodoo-maintenance.cron · scripts/myodoo-maintenance.logrotate ·
getScripts.py v9.33.0 · scripts/server-readiness.py v1.14.2 ·
tests/test_ownerp_pull_update.py · tests/test_update_docker_odoo.py ·
docs/COMPONENTS.md · docs/usage/09-reference.md · usage/AGENT.md*

Until now an update on a customer server started only when an operator typed
`doup`. The release manager can now also schedule one, without ever opening a
connection to the server: a new agent on the server asks it, every five
minutes, whether an update is due.

### Added

- **`ownerp_pull_update.py`** asks `GET <RM_PULL_URL>/rm/api/v1/job` with one
  Bearer token per instance. A job carries data only (database name, Odoo
  version, image, kernel and module zip files with their download addresses),
  never a command. The agent checks it against this server before use: the
  database name must equal the container's `database_name`, the Odoo major
  version must match, the image must start with `RM_PULL_IMAGE_PREFIX`
  (default `myodoo/`), and every download must be a plain `*.zip` under one
  https base address on `RM_PULL_MODULE_HOST` (default: the release manager's
  host). It then writes a release file, runs `update_docker_odoo.py -s
  <container> --release-file <file> --comment "pull update run <id>"` and
  reports start and finish (exit code and the last ~900 KB of the log) back.
  A job that fails the checks is reported with exit code 2 and never run. A
  lock (`/run/lock/ownerp_pull_update.lock`) prevents parallel runs.
- **Configuration** in the central `.env` (`/root/.config/myodoo-docker/.env`,
  0600): `RM_PULL_URL` (https only), `RM_PULL_TOKEN_<CONTAINER>` (the
  `container_name` upper-cased, every other character `_`), optional
  `RM_PULL_MODULE_HOST` and `RM_PULL_IMAGE_PREFIX`. Without `RM_PULL_URL` or
  without any token the agent does nothing and prints nothing, so the cron
  line is safe on every server. `--check` lists the configured instances and
  contacts nobody. Exit codes: 0 nothing to do or all done, 1 a job failed or
  was refused, 2 configuration error. Cron starts without proxy variables, so
  the agent loads them from `/etc/environment`.
- **Cron job** `*/5 * * * * root /usr/bin/python3 /root/ownerp_pull_update.py
  >> /var/log/ownerp-pull-update.log 2>&1` as the last job of
  `myodoo-maintenance.cron`; the logrotate file covers the log.
- **`update_docker_odoo.py --release-file PATH`** (5.25.0) installs exactly
  this release instead of asking the release manager (no
  `check_dockerimage_odoo.py`, no `release.txt`). It needs exactly one `-s`
  (otherwise exit 1) and validates the file before anything is touched: line 1
  an http(s) base URL, line 2 an image reference, every further line a plain
  zip name without a path. The old `release.file` is kept as
  `release.file-<timestamp>`; Dockerfile line 1 becomes `FROM <image>` and the
  `# Date` line 4 is updated. Without the flag nothing changes.

### Changed

- `getScripts.py` 9.33.0 delivers `ownerp_pull_update.py` to `/root`;
  `server-readiness.py` 1.14.2 counts it among the delivered scripts, so the
  stale-tooling check covers it.

### Note

The token is created in the release manager (instance form, tab Update, "New
update token", shown once). `ups` delivers the new cron template, but only
`/root/setup-maintenance-cron.sh` (1.3.1, which now also checks that
`ownerp_pull_update.py` is present) installs it into `/etc/cron.d` — and it
restores the repository schedule, so a job switched off with `docron` must be
switched off again afterwards.
Tests: 1392 green (new `tests/test_ownerp_pull_update.py`, `ReleaseFileTest`,
cron job counts updated).

## Base Images with eq-chatbot-core 4.3 (13.10.2026)

*Dockerfiles/v16-odoo/Dockerfile · Dockerfiles/v18-odoo/Dockerfile ·
Dockerfiles/v19-odoo/Dockerfile*

The reference Dockerfiles now start from the base images built today. They
carry `eq-chatbot-core>=4.3.0,<5.0.0`, which the chatbot addons of all three
Odoo versions already require; with an older base image Odoo refuses to
install those modules.

### Changed

- **v19:** `myodoo/prepare-v19:26.10.13-3.13.16` (was `26.08.12-3.13.15`).
  Also adds `typst`, which `eq_knowledge_datasheet` needs to render its PDFs.
- **v18:** `myodoo/prepare-v18:26.10.13-3.13.16` (was `26.05.19-3.13.13`).
- **v16:** `myodoo/prepare-v16:26.10.13-3.12.15` (was `25.02.24-3.11.11`).

### Note

On a running server `check_dockerimage_odoo.py` sets the `FROM` line from the
release file at every `doup`, so these lines only serve new installations.
Existing servers receive the new base image once the release names it.

## Backup Encryption Works for Every Format (12.10.2026)

*scripts/container2backup.py v4.11.0 · scripts/server-readiness.py v1.14.1 ·
scripts/ownerp_state.py v1.1.3 · scripts/container2backup.yaml ·
scripts/README_BackUp.md · tests/test_container2backup.py ·
docs/COMPONENTS.md · docs/usage/09-reference.md*

On a server with `format: zstd` in `container2backup.yaml` and
`BACKUP_ENCRYPTION_ENABLED=true` in the `.env`, every archive went to the
offsite copy unencrypted. Encryption was documented as "7z only" and silently
dropped for every other format; the streaming fallback even announced an
"encryptable 7z backup" and then wrote a plain `.tar.zst`.

### Fixed

- **GPG encrypts the finished archive, whatever its format.** The configured
  format is kept and `.gpg` is appended: `.tar.zst.gpg`, `.sql.zst.gpg`,
  `.tar.gz.gpg`, `.zip.gpg`, `.7z.gpg`. The unencrypted archive is removed
  after a successful encryption; the run prints the matching `gpg -d` command.
- **Without gnupg** only 7z can still encrypt (its own AES, password visible
  in the process list, as before). Any other format is written unencrypted
  with a clear warning naming the fix.
- **Retention, `chk` and `dostat` know every encrypted ending.** The shared
  backup suffix list now contains `<archive>.gpg` for every format.

### Note

Archives written before this version on such servers are unencrypted. After
the next run, new archives need `gpg -d` before they can be unpacked.

## A Backup That Backed Up No Database No Longer Reports Success (12.10.2026)

*scripts/container2backup.py v4.10.0 · scripts/server-readiness.py v1.14.0 ·
tests/test_container2backup.py · tests/test_server_readiness.py ·
docs/COMPONENTS.md · docs/usage/09-reference.md ·
docs/usage/08-troubleshooting.md · usage/AGENT.md*

On a server, `container2backup.yaml` named a database container that did not
exist. Twice a day the cron run failed with `pg_dump error: … No such
container`, backed up nginx and the build folders, and ended with `Backup
completed!` and exit 0. The readiness report said only `no archive found` and
suggested `dobk` - which failed the same way and said the same.

### Fixed

- **`dobk` checks the configured container names first.** A `sql_container` or
  `data_container` the host does not have is reported by name, together with
  the containers it does have, and the fix (`edbk`).
- **A database without a new archive keeps its old ones.** Its retention
  cleanup is skipped. With `retention_days: 1`, a failing dump would otherwise
  have deleted the last good backup - and `rsync --delete` the remote copy.
- **The run fails when any database got no archive.** Services and rsync still
  run; the run ends with `Backup FAILED for N database(s)`, the list, and
  exit 1.
- **`chk` names the cause.** `Backup config` fails on a container name that does
  not exist and lists the existing ones; `Backup recency` repeats the cause and
  points to `edbk` instead of `dobk`.

## PostgreSQL and FastReport Deploys: Fixed Users, Newest Version Suggested (12.10.2026)

*scripts/pg-local-deploy.sh v1.4.0 · scripts/fr-local-deploy.sh ·
scripts/README_pg-local-deploy.md · tests/test_deploy_scripts.py ·
docs/usage/03-postgres-odoo.md · docs/usage/09-reference.md · usage/AGENT.md*

The Odoo images got a fixed user (odoo, UID 8069) on 07.10.2026. The two
deploy scripts for the database and FastReport containers now follow the same
idea for new instances, and both suggest the newest version instead of asking
for one blind.

### Changed

- **A new PostgreSQL instance runs as `postgres` with UID/GID 5432.** The
  official image uses 999, which on the host usually belongs to a system
  account such as `systemd-coredump`, so `ls -l` showed the data directory under
  a different, unrelated name on every server. The compose file now carries
  `user: "5432:5432"`, and the script creates the host user `postgres:5432`
  without a login. An existing name or UID is left alone, as with `odoo:8069`.
- **Existing PostgreSQL instances are not migrated.** A re-deploy onto an
  existing data directory keeps its owner; instances created earlier keep
  running as 999. Without root or sudo the script cannot set an owner and also
  stays with 999.
- **`PGDATA` is set explicitly.** From `postgres:18` the image keeps its data
  under `/var/lib/postgresql/18/docker` and refuses to start when a directory it
  does not use is mounted at `/var/lib/postgresql/data` - which is where these
  deployments mount it. Setting `PGDATA` keeps versions 14 to 18 on one layout.
- **The PostgreSQL version is suggested from Docker Hub.** The script lists the
  newest patch release of every major version and Enter takes the newest. Before
  choosing a new major version, check that the Odoo version supports it. Without
  a connection the version is typed by hand, as before.
- **FastReport asks for the registry token first and then suggests the newest
  image tag** from the registry's tag list. Tags that do not start with a digit
  (`latest`, branch builds) are never suggested.
- **FastReport gets a host user `frapi:10000`.** The image already creates
  `frapi` with the fixed UID 10000, starts as root, hands its volumes to that
  user and drops privileges with gosu - a `user:` entry would break that start.
  The only thing missing was a name for 10000 on the host.

## The nginx-bad-request Jail Reads the Real Access Logs (12.10.2026)

*scripts/server_hardening.py v1.11.1 · scripts/hardening_config.yaml ·
tests/test_server_hardening.py · docs/COMPONENTS.md*

The `nginx-bad-request` jail pointed at `/var/log/nginx/access.log`, which no
ownERP server has: `nginx.conf` switches the global access log off and every
vhost writes its own `/var/log/nginx/<domain>-access.log`. The hardening then
disabled the jail - correctly - but the audit still reported it as an error,
so `ups` offered the same fix on every run and `chk` kept a permanent FAIL.

### Fixed

- **The jail reads `/var/log/nginx/*-access.log`.** fail2ban expands the
  pattern when it starts; a vhost added later is watched after the next
  fail2ban restart.
- **A jail without any log file is no longer an error.** The audit lists it as
  switched off and why, and `ups` stops offering a fix that cannot change
  anything.

## fail2ban Is No Longer Left Without Jails (12.10.2026)

*scripts/server_hardening.py v1.11.0 · tests/test_server_hardening.py ·
docs/COMPONENTS.md*

After the hardening rewrote `jail.local` on an Ubuntu 22.04 server, fail2ban
ran with no jail at all - not even `sshd` - while the run reported success.
`/var/log/fail2ban.log` said: `Backend 'systemd' failed to initialize due to No
module named 'systemd'`.

The `sshd` jail reads the journal (`backend = systemd`), which needs the
`python3-systemd` package. The hardening installed it only together with
fail2ban; where fail2ban already existed it was missing. fail2ban 0.11 loads
all jails in one go, so the one jail that could not start took every other
jail down with it.

### Fixed

- **The module is installed when a jail needs it.** If that is not possible,
  the jail reads `/var/log/auth.log` instead, and is only switched off when
  that file does not exist either.
- **The restart is checked.** If fail2ban reports no jail afterwards, the new
  `jail.local` is set aside as `jail.local.failed_<timestamp>`, the previous one
  is restored, fail2ban is restarted and the run reports an error.
- **The audit names the cause.** A missing `python3-systemd` is reported as such
  instead of only "Jail NICHT aktiv".

## SQL-Only and Encrypted Backups Are Deleted and Counted Again (12.10.2026)

*scripts/container2backup.py v4.9.2 · scripts/server-readiness.py v1.13.1 ·
scripts/ownerp_state.py v1.1.2 · tests/test_backup_suffixes.py ·
tests/test_container2backup.py · docs/COMPONENTS.md · docs/usage/09-reference.md*

A server backing up SQL only with zstd reported "no archive found" in `chk`
although a dump was written every night. Its backup volume held 24 daily
dumps (49 GB) under `retention_days: 1`.

`container2backup.py` writes SQL-only backups as `.sql.zst` or `.sql.gz` and
encrypted ones as `.7z.gpg`. Its retention, `server-readiness.py` and
`ownerp_state.py` only knew `.7z`, `.zip`, `.tar.gz` and `.tar.zst`, so these
archives were never deleted and never counted as a backup.

### Fixed

- **Retention deletes every format the script writes.** One list of endings
  serves both cleanup functions; `chk` and `dostat` use the same list. A test
  checks every file name the script builds against it.
- **Expect a large first cleanup.** The first backup run after `ups` removes
  every SQL-only or encrypted archive older than `retention_days` at once -
  and with `rsync --delete` in the configuration, on the remote copy as well.
  Raise `retention_days` (`edbk`) beforehand if more history should be kept.

## The First AIDE Build No Longer Holds Up ups (12.10.2026)

*scripts/server_hardening.py v1.10.0 · tests/test_server_hardening.py ·
docs/COMPONENTS.md*

Applying the hardening for the first time built the AIDE database in the
foreground, so `ups` sat at "AIDE-Initialisierung kann mehrere Minuten
dauern..." for a long time. `syspatch` had already moved its rebuild into the
background; the first build had not.

### Changed

- **The AIDE database is built in the background.** `server_hardening.py`
  starts it as the transient systemd unit `aide-rebaseline` at idle CPU and IO
  priority and returns at once. It is the same unit `syspatch` uses, so neither
  starts a second build while one is running. Progress:
  `journalctl -u aide-rebaseline -f`.
- **A build in progress counts as OK.** The audit, `chk` and the next `ups` no
  longer report a missing database while it is being built.
- Hosts without `systemd-run` build it in the foreground as before.

## The Hardening .env Is Taken From the Server (12.10.2026)

*getScripts.py v9.32.0 · tests/test_getscripts_security_offer.py ·
docs/COMPONENTS.md · docs/usage/01-provisioning.md · docs/usage/09-reference.md*

On a server whose firewall was already set up, `ups` still asked for the SSH
port and every admin address by hand before the hardening could run - values
the server already knew.

### Changed

- **`ups` derives the `.env` from the server.** `SSH_PORT` comes from
  `sshd -T`, the admin IPs from the ufw rules that let a single address reach
  SSH on that port (or every port), each with its ufw comment as
  `ALLOWED_IP_<n>_COMMENT`, plus every SSH session connected right now. The
  values are shown once and confirmed once; `h` falls back to typing them by
  hand. The rules are read from ufw's own rule files, whose format was checked
  against ufw on Debian 13.
- **Networks are named, not written.** `ALLOWED_IP` takes single addresses
  only, so a rule like `allow from 198.51.100.0/24` is listed as not taken
  over. Its ufw rule stays in place - the hardening only adds rules.
- **The "create it later" hint appears once.** Declining the offer printed the
  same `cp … ; and mcedit …` line a second time right after it.

## A DNS Outage Explains Itself (12.10.2026)

*getScripts.py v9.31.0 · scripts/server-readiness.py v1.13.0 ·
tests/test_dns_diagnosis.py · docs/COMPONENTS.md ·
docs/usage/08-troubleshooting.md · docs/usage/09-reference.md · usage/AGENT.md*

The DNSSEC outage of 11.10.2026 showed two blind spots. `ups` reported
"Could not resolve host: github.com" and suggested checking the proxy, which
was not the cause. And `chk` only reads configuration, so it would not have
noticed a host that resolves nothing for any other reason.

### Added

- **`ups` diagnoses a failed pull that could not resolve the host.** It asks
  `1.1.1.1` directly and says which side is at fault: the local resolver
  (with the `DNSSEC` line and the `sed` that switches it off, or the
  `journalctl` command that shows why) or the network (outbound UDP 53 blocked,
  or the proxy). It changes nothing. The query is built by hand, so it works
  on servers without `dig` or `nslookup`.
- **`chk` checks that the host can actually resolve `github.com`
  (`dns_resolution`).** This is the first check with network traffic: one
  lookup through the host's resolver and, only when that fails, the same direct
  query as above. FAIL when the name does not resolve; on a host behind a
  proxy, where external names may legitimately not resolve, a failure with no
  direct answer either is only a WARN.

## DNS No Longer Fails When the Root Key Changes (12.10.2026)

*getScripts.py v9.30.0 · scripts/server-readiness.py v1.12.0 ·
tests/test_getscripts_dnssec.py · tests/test_server_readiness.py ·
docs/COMPONENTS.md · docs/usage/08-troubleshooting.md ·
docs/usage/09-reference.md · usage/AGENT.md*

Since 11.10.2026 several servers could not resolve any name at all - not
`github.com`, not their own domains - so `ups` could not even fetch a fix.
`nslookup` showed `SERVFAIL` from `127.0.0.53`, `resolvectl query` said
`DNSSEC validation failed: missing-key`, while asking `1.1.1.1` directly worked.

On that day the DNS root zone switched to a new signing key (KSK-2024).
systemd-resolved checks DNSSEC against a root key compiled into systemd, and
systemd 249 in Ubuntu 22.04 only knows the old one. The DNS optimisation in
`getScripts.py` had written `DNSSEC=allow-downgrade` into
`/etc/systemd/resolved.conf.d/dns-optimization.conf`, so those hosts validated
and failed every answer. Ubuntu's own default is `DNSSEC=no`, and
`allow-downgrade` never protected anything: an attacker can force the
downgrade.

### Changed

- **The DNS optimisation writes `DNSSEC=no`.** Both places that write the
  drop-in use one constant now.
- **`ups` corrects the line earlier versions left behind.** On every pass as
  root, `getScripts.py` sets `DNSSEC=no` in its own `dns-optimization.conf`
  (backup `.bak_<timestamp>` next to it), restarts systemd-resolved and says so
  in the install summary. Other files in `resolved.conf.d` are not touched.
  A server that is already broken cannot pull this version - fix it by hand
  once (see `docs/usage/08-troubleshooting.md`), then run `ups`.

### Added

- **`chk` checks DNSSEC in systemd-resolved (`resolved_dnssec`).** It reads
  `resolved.conf` and its drop-ins in systemd's own order and FAILs when
  validation is on, naming the file and the command that switches it off.
  Hosts whose `resolv.conf` does not go through systemd-resolved are skipped.

## The odoo User Has the Same UID on Every Server (07.10.2026)

*Dockerfiles/v16-odoo/Dockerfile · Dockerfiles/v18-odoo/Dockerfile ·
Dockerfiles/v19-odoo/Dockerfile · scripts/update_docker_odoo.py v5.24.0 ·
scripts/odoo_build_cache.py v1.7.1 · getScripts.py v9.29.0 ·
tests/test_update_docker_odoo.py · tests/test_odoo_build_cache.py ·
tests/test_getscripts_odoo_user.py · docs/COMPONENTS.md · docs/usage/04-updates.md ·
docs/usage/08-troubleshooting.md · docs/usage/09-reference.md · usage/AGENT.md*

On a server built from a Debian cloud image, `ls -l` showed the Odoo data
directory as owned by `debian`. The Dockerfiles created the odoo user without a
UID, so it got the base image's first free one - 1000 on most images - and on
the host that number belongs to whoever has it there: `debian`, `ubuntu`, or an
administrator's account. The owner shown therefore differed from server to
server.

### Changed

- **The odoo user is UID/GID 8069 in every image.** The Dockerfiles now run
  `addgroup --gid 8069 odoo && adduser --uid 8069 --gid 8069 ...`. `adduser`
  hands out login UIDs upwards from 1000, so 8069 does not collide with the
  cloud image's default user or the accounts created after it.
- **Existing installations get the pin with their next `doup`.** A build
  folder's Dockerfile is the customer's file and is never redistributed.
  `odoo_build_cache.py` therefore swaps the repository's own unpinned adduser
  line for the pinned one, with the usual `.bak_<timestamp>` backup. A
  customer's own adduser variant is reported, not touched - unless it pins a
  UID of its own: a deliberately chosen UID is not a deviation (v1.7.1). The
  procedure for choosing another UID is in `docs/usage/04-updates.md`.
- **`doup` hands the data volume to the new UID before the image starts.**
  `bin/boot` changes ownership only on an empty data directory, so the rebuilt
  image could otherwise no longer write its filestore and sessions. After the
  build, `update_docker_odoo.py` checks `/opt/odoo/data` inside the new image
  with the instance's own volume flags and, if it belongs to another UID, runs
  `chown -R` once. The step shows as `data owner uid 1000 -> 8069`; on a large
  filestore it takes minutes. Afterwards the check finds nothing and costs one
  short `docker run` per update. If the chown fails, the run reports an error
  with the command to run by hand and still starts the container.
- **`ups` creates the matching host user.** Run as root, `getScripts.py` adds
  the account `odoo` with UID/GID 8069 - no home, no login shell, locked - so
  `ls -l` on a data volume shows `odoo odoo` instead of a bare number. It only
  creates: an existing `odoo` with another UID, as a native Odoo installation
  has, or another account holding 8069 is named in the install summary and
  left alone.

### Fixed

- **`odoo_build_cache.py` no longer splits a multi-line HEALTHCHECK.** It took
  HEALTHCHECK's continuation line `CMD wget ...` for a `CMD` instruction of its
  own. In a Dockerfile without `ENTRYPOINT` a missing `EXPOSE` was then
  inserted between the two halves, and the safety check refused the whole
  patch. Installations with an `ENTRYPOINT` - all of ours - were not affected.

## A Failed Odoo Update No Longer Reports "ok" (30.09.2026)

*Dockerfiles/v16-odoo/bin/boot v2.5.0 · Dockerfiles/v18-odoo/bin/boot v2.5.0 ·
Dockerfiles/v19-odoo/bin/boot v2.8.0 · scripts/update_docker_odoo.py v5.23.0 ·
tests/test_boot_script.py · tests/test_update_docker_odoo.py · docs/COMPONENTS.md ·
docs/usage/09-reference.md · usage/AGENT.md*

On a customer server `doup` printed `update odoo ... ok` and `successful updates 1`
for a run whose output said `Failed to initialize database`. The container was
started afterwards and answered every request with HTTP 500. The release had
combined a kernel from March with modules from September, so the first module
import failed - but nothing in the summary said that the update had not happened.

### Fixed

- **The container's entrypoint passes on Odoo's exit status.** Odoo exits
  non-zero when it cannot load the database. `bin/boot` ran `update` and
  `neutralize` under `set +e`, dropped that status, ran on to its final `wait`
  and exited 0 - so `docker run` reported success. Both functions now return
  what `odoo-bin` returned. `start` is unchanged. The new entrypoint reaches an
  installation with the next `doup`, which copies it into the build folder
  before the image is built.
- **`update_docker_odoo.py` reads the output as well.** An image built with an
  older entrypoint still exits 0. The update and neutralize runs therefore fail
  when their output carries `Failed to initialize database` or `Failed to load
  registry`, and say so in one line: "exit status 0, but Odoo could not load
  the database". The run counts as a failed update and the script exits 1.

### Added

- **`odoo_version` is checked against the release** (`update_docker_odoo.py`
  5.23.0). On the same server `docker2update.yaml` said `odoo_version: "18"`
  for an Odoo 19 release. The value picks the folder the build scripts and the
  entrypoint are copied from, so the image was assembled with the wrong ones,
  and the run header even printed "odoo 18". The update now reads the release's
  version from the kernel archive named in `release.file`, right after the
  release manager step and before anything is stopped or removed. A different
  `odoo_version` fails that container with the value to set; the running
  container stays up. Where no build scripts exist for the release's version
  (there is no `v17-odoo` folder) the difference is reported as a warning only.

### Changed

- **A failed update says what state it leaves behind.** The old container and
  image are removed before the build, and after a failed update the container
  is not started. That was already so for every update that failed with a
  non-zero status; it now also applies to the case above, where the script used
  to start a container that could not serve. The message names it:
  "'<container>' is NOT running ... fix the cause, then run the update again."

## syspatch No Longer Waits for AIDE (29.09.2026)

*fish/functions/linux/syspatch.fish v1.4.0 · scripts/hardening_config.yaml ·
docs/usage/09-reference.md*

### Changed

- **The AIDE baseline rebuild runs in the background.** `aide --update`
  hashes the whole filesystem and kept `syspatch` busy for more than half an
  hour on Docker hosts. It now starts as the transient systemd unit
  `aide-rebaseline` at idle CPU and I/O priority, and `syspatch` carries on
  straight away. Progress and result: `journalctl -u aide-rebaseline -f`. A
  second `syspatch` while a rebuild is still running skips the step.
- **`/var/lib/containerd` is excluded from AIDE.** With the containerd image
  store (the default since Docker 29) the image layers live there instead of
  under `/var/lib/docker`. The next `server_hardening.py --apply` writes the
  new exclude and rebuilds the database once.

### Fixed

- A stale `aide.db.new` left behind by an aborted run could be promoted to
  the baseline. It is now removed before every rebuild.

## Restricted Mode, Second Tier: the Docker Group (29.09.2026)

*getScripts.py v9.28.0 · ownerp_state.py v1.1.1 · fish/functions/linux/ownerp-help.fish
v1.7.0 · tests/test_getscripts_restricted.py · docs/usage/01-provisioning.md ·
docs/usage/09-reference.md · docs/COMPONENTS.md · usage/AGENT.md*

### Added

- **A restricted user in the `docker` group gets the Odoo tools.** When
  `docker info` works for the user, the restricted mode also copies
  `update_docker_odoo.py`, `container2backup.py`, `ownerp_validate.py`,
  `ownerp_wizard.py`, `ownerp_state.py`, `ownerp_migrate.py` and
  `docker_table.py` into the home directory, so `doup`, `dobk`, `edup`,
  `edbk`, `dostat`, `doval`, `wiz` and `dps` work. It names the Debian
  packages they need (`mc python3-yaml python3-dotenv 7zip zstd gnupg`),
  points to `ownerp_migrate.py --from-docker` while the YAMLs are missing and
  gives the command that makes `/opt/backups` writable. `docron`, nginx,
  hardening, the build cache and the maintenance crons stay with root.
  Membership that is configured but not active in the session asks for a new
  login. The command panel lists the tools only when they are delivered.
- **Without the group, the mode names `usermod -aG docker` once — with the
  warning that the group is root in all but name.** Whoever controls Docker
  can mount the host's filesystem into a container; the choice stays with
  the customer. Verified on Debian 13 with Docker and a user in the group.

### Fixed

- **One-time hints repeated on every `ups`.** The marker
  `~/.getscripts_restricted` was rewritten on every run, which lost the
  record of what had been shown; it is now created once and only appended
  to. The recommended packages are named once as well; a missing required
  package still appears on every run.
- `dostat` told a restricted user to "run ups" for `ownerp_cron.py` and
  `server-readiness.py`, which `ups` never delivers in that mode. It now
  says that they need root.

## restore-zip.sh Withdrawn (29.09.2026)

*getScripts.py v9.27.1 · server-readiness.py v1.11.2 · scripts/README_BackUp.md ·
docs/usage/05-backup-restore.md · docs/usage/09-reference.md · ReadMe.md ·
usage/AGENT.md*

### Removed

- **`restore-zip.sh` is no longer part of the repository.** The restore is
  being redone. `copy_scripts()` stops delivering it and `chk` no longer
  compares it. It is deliberately not on `RETIRED_SCRIPTS`: copies already
  in `/root` stay until the replacement exists, so operators keep a restore
  tool meanwhile. The documentation points to the manual steps in
  `scripts/README_BackUp.md` until then.

## pgvector Becomes an Explicit Choice (29.09.2026)

*pg-local-deploy.sh v1.3.0 · scripts/README_pg-local-deploy.md ·
docs/usage/03-postgres-odoo.md · docs/usage/09-reference.md · usage/AGENT.md*

Odoo 19 Enterprise ships `ai_auto_install`: installed with every database,
it checks whether the database server offers the `vector` extension
(pgvector) and, if so, installs the AI module `ai` without asking. A
customer's server with a pgvector image therefore got the AI module in its
database; our own images never had pgvector, so it only surfaced when that
backup could not be restored here.

### Added

- **`pg-local-deploy.sh` asks about pgvector, default no.** The prompt says
  what the choice means (the AI module in every new Odoo 19 Enterprise
  database, texts to an external AI provider). With `y` no third-party
  image is used: `postgres-pgvector:<version>` is built from
  `postgres:<version>` plus `postgresql-<major>-pgvector` from the
  PostgreSQL package archive already configured in the official image, so
  the exact version (e.g. 16.14) is kept. The Dockerfile stays in
  `{base}/{name}-deploy/pgvector/` and the compose file can rebuild from it;
  proxy variables are passed to the build. Verified on 16.14, 17 and 18
  (pgvector 0.8.6).
- **A re-deploy without pgvector stops when a database already uses it.**
  Those tables (Odoo's `ai_embedding`) would otherwise be unreadable.

The Ansible playbooks (`semaphore/playbooks/odoo/pg/`) follow the same logic
with `pg_vector`; see the commit there.

## Restricted Mode Keeps Its Command Overview (29.09.2026)

*fish/functions/linux/ownerp-help.fish v1.6.0 · fish/conf.d/50-prompt.fish
v1.4.0 · tests/test_fish_help.py · tests/test_getscripts_restricted.py ·
docs/usage/01-provisioning.md · docs/COMPONENTS.md*

### Changed

- **The command overview is back in restricted mode, cut down to what
  works.** The first version switched the panel off at shell start, because
  every server command on it (`doup`, `dobk`, `konsole`, …) is missing for a
  user without root. The first test run on Debian showed that the overview
  itself was missed. `ownerp-help` now shows its own variant in that mode:
  `ups`, `help`, `ll`, `hg`, `z`/`zi` (when zoxide is installed), the git
  shortcuts `gst`/`glog`/`gl`/`gd` and `ff` (when fastfetch is installed),
  plus a line saying that system updates are the administrator's job.

## Restricted Mode: Fish Without Root (29.09.2026)

*getScripts.py v9.27.0 · fish/functions/linux/ups.fish v1.4.0 ·
fish/conf.d/50-prompt.fish v1.3.0 · tests/test_getscripts_restricted.py ·
docs/usage/01-provisioning.md · docs/usage/09-reference.md ·
docs/COMPONENTS.md · usage/AGENT.md*

### Added

- **Restricted mode for users without root or sudo.** A customer wants the
  Fish environment on Debian without ever granting the script root rights.
  When neither root nor passwordless sudo is available, getScripts.py now
  asks whether to continue in restricted mode (`--restricted` skips the
  question; the choice is remembered in `~/.getscripts_restricted`). The
  mode installs nothing system-wide. It names the Debian packages the
  administrator must install — from the Debian archive only: `fish git`
  (plus `ca-certificates` if absent), optionally `starship zoxide
  fastfetch` — together with `apt-get update` / `apt-get upgrade`, and then
  sets up only what lives in the user's home: the repository checkout and
  the Fish, Starship and fastfetch configuration, and offers `chsh` with
  the user's own password. Hardening, proxy, DNS and the server tools are
  not touched; they stay with root.
- Debian 13 ships Fish 4.0, which is enough for the delivered
  configuration. Debian 12 has Fish 3.6 and no Fish 4 in its backports, so
  the mode stops there with that reason instead of half-configuring a shell.
- `ups` runs the script without sudo for such a user, and the server
  command panel is no longer printed at shell start there (`help` still
  shows it).

### Changed

- `requests` is no longer required at import time. On a minimal Debian
  without `python3-requests` the script used to die with a traceback before
  it could name a package; the full run now stops with the package name.
- The old "Do you want to continue without sudo? (y/N)" prompt is gone. It
  ran the full setup half-way and failed step by step; a run without root
  now either enters the restricted mode or stops with the sudo command.
  Without a terminal it exits 1 and names both options.

## Readiness `.env` Check Names the Right Fix (29.09.2026)

*server-readiness.py v1.11.1 · tests/test_server_readiness.py ·
docs/usage/01-provisioning.md · docs/COMPONENTS.md · usage/AGENT.md*

### Fixed

- **`hardening_env` sent the operator to the wrong place.** Without
  `python3-dotenv` the `.env` is never loaded, `SSH_PORT` stays unresolved and
  the audit fails with `ssh.port invalid: ''`. The check reported that raw
  error with `mcedit <.env>` — editing the file fixes nothing. It now checks
  for the missing package first and names `apt install -y python3-dotenv`.
- **Errors outside the `.env` are no longer blamed on it.** A broken
  `hardening_config.yaml` or a crashed audit module used to show up as a
  `.env` FAIL with `mcedit <.env>`. Only validation messages about values the
  `.env` supplies (`… port invalid`, `Invalid IP …`, `IP must be …`) point
  there now; anything else reads `hardening audit not run: …` with
  `python3 /root/server_hardening.py`, whose text mode shows the full error.

### Documentation

- The lockout gate in `01-provisioning.md` (DE/EN) now says what the code
  does since 28.09.2026: sshd must listen on `SSH_PORT` **only**; a second
  listening port counts as a port change.
- The separate confirmation for auto-updates when `hardening_config.yaml` has
  `auto_reboot: true` is now documented in `01-provisioning.md`,
  `COMPONENTS.md` and `AGENT.md`, not only in the release notes.

## `ups` Checks and Offers the Security Hardening (28.09.2026)

*getScripts.py v9.26.0 · server-readiness.py v1.11.0 · server_hardening.py v1.9.0 ·
bootstrap.sh · tests · docs*

### Added

- **`server_hardening.py --json`.** Runs the same audit as a plain dry-run
  and prints it as one JSON document instead of coloured text, so it can be
  consumed by another script instead of scraped from console output. Writes
  nothing — unlike the old dry-run, which still seeded
  `~/.config/myodoo-docker/` from `.env.example`. Admin IPs never appear as
  addresses: a finding names its `ALLOWED_IP_<n>_COMMENT`, or the bare slot
  when there is no comment. Any error (missing root, unreadable/invalid
  config, a module crash) becomes a JSON error document with exit 1, never a
  traceback.
- **Nine new `server-readiness.py` checks** — `hardening_env`,
  `hardening_firewall`, `hardening_fail2ban`, `hardening_ssh` (FAIL when off),
  `hardening_kernel`, `hardening_docker`, `hardening_updates`,
  `hardening_integrity`, `root_login_locked` (WARN when off) — sharing one
  `--json` audit per report. Each is mutable on its own, so a server that
  deviates on purpose (a corporate firewall in front of it, say) mutes only
  that part and keeps reporting on the rest.
- **`ups` offers to close what it finds.** On a terminal, after the storage-
  driver offer and before the readiness report, `ups` runs the audit and, if
  anything is off, offers a menu: fix now / show the commands / later /
  mute one area. "Fix now" applies the harmless modules directly — except
  `fail2ban`, held back (with the port-change steps, or a wait note) whenever
  a port change is pending or sshd's port cannot be read, since its jail
  follows `SSH_PORT` — and applies UFW/SSH only behind a lockout gate: every
  established SSH connection must come from an allowlisted IP, sshd must
  listen on `SSH_PORT` and only `SSH_PORT`, and `ssh.socket` must be
  inactive — otherwise it prints the commands and the reason instead, with
  the six-step manual sequence on a port mismatch. The Docker module is not
  subject to this gate: its `daemon.json` is applied unconditionally, and
  the daemon restart only runs when that apply succeeded and no container
  exists at all (running or stopped). `ups` never changes the SSH port.
  Without a terminal (cron, CI) it only reports, exactly as before.
- **`.env` creation.** When `/root/.config/myodoo-docker/.env` and any
  legacy `/root/.env` are both missing, `ups` offers to create the central
  file: `SSH_PORT` suggested from `sshd -T`, `ALLOWED_IP_1` from the current
  SSH session, more IPs optional. Written 0600 in a 0700 directory, every
  template line beyond `SSH_PORT`/`ALLOWED_IP_<n>` commented out (so backups
  are not silently switched to encryption), an existing file never
  overwritten.

### Fixed

Eight defects surfaced while walking the hardening through module by module
on a fresh VPS on 28.09.2026:

- `getScripts.py` never delivered `server_hardening.py` or
  `hardening_config.yaml` to `/root` — the documented `/root/server_hardening.py`
  path did not exist until the repository was cloned by hand.
- `check_backup_config`/`check_update_config` pointed a host with no
  container at all to `ownerp_migrate.py --from-docker`, which has nothing
  to rebuild from there — they now point at `wizup`.
- With no `.env`, hardening could never run in the first place — nothing on
  the host offered to create one.
- `--json` (and the old dry-run) leaked allowlisted admin IPs into its
  output — they now appear only as their `.env` comment.
- `apt-get install` ran with the 30 s default timeout; AIDE (which pulls in
  a mail transport agent) timed out on a fresh VPS and kept installing in
  the background — installs now get `timeout=600` and
  `DEBIAN_FRONTEND=noninteractive`.
- `--apply` enabled UFW before adding any allow rule, refusing new SSH
  connections for a few seconds — rules are now set first, `ufw enable`
  last.
- The SSH audit compared `sshd_config` values literally; Debian's own
  `Subsystem sftp     /usr/lib/openssh/sftp-server` (extra spaces) reported
  a permanent false mismatch — comparison now collapses whitespace first.
- Cloud images lock root's password and set `disable_root: true`, which
  conflicts with a `hardening_config.yaml` expecting `PermitRootLogin yes`
  — nothing reported the mismatch; the new `root_login_locked` check does.

A further five surfaced in the branch's final whole-branch review:

- **Dual-port lockout.** The gate accepted sshd listening on both the old
  and the new port as "no change" once `SSH_PORT` matched one of them — the
  `ssh` module then rewrote every `Port` line to the new value alone and UFW
  opened only that port, locking out an operator still connected on the old
  one. The gate now requires sshd to listen on `SSH_PORT` and nothing else;
  anything wider counts as a pending port change.
- **Docker restart could wake up a container stopped on purpose.** The
  check only asked whether a container was currently *running*
  (`docker ps -q`); one stopped deliberately still carries
  `--restart=always` and would come back on the daemon restart anyway. It
  now asks whether any container exists at all (`docker ps -aq`).
- **`auto_updates` could silently turn on a nightly reboot.** It sits in the
  harmless group, but `hardening_config.yaml` ships `auto_reboot: true` at
  03:30 while backups start 02:00. "Fix now" now asks a separate question
  for it, naming the configured reboot time, default No.
- **`check_hardening_env` ignored `data["error"]`.** A bad `ALLOWED_IP_<n>`
  or an out-of-range `SSH_PORT` made the `.env` check report OK while every
  `hardening_*` area SKIPped underneath on the same error — a report that
  read clean and mailed nothing with `--quiet`. It now reads the error and
  FAILs with it (or SKIPs when the error has nothing to do with the `.env`,
  e.g. "root required").
- **A hung hardening audit could wipe the whole readiness report.**
  `getScripts.py` ran `server-readiness.py --brief` under a 120 s timeout
  while that script's own internal hardening-audit timeout was 180 s — the
  outer timeout could fire first and discard everything already printed.
  The internal timeout is now 120 s and the outer one 240 s, so the inner
  timeout always fires first and only that one finding is lost.

### Upgrade note

Every server where the hardening was never applied shows new FAILs after
its first `ups` with this version — in the block after `ups`, in `chk`, and
in the Monday mail. That is the intent: `chk` reported none of this before,
because none of it was among its checks. A server that deviates on purpose
mutes the area once, with a reason: `ownerp_mute.py hardening_firewall
--reason "..."`.

## Readiness Check Warns When Odoo Outgrows the Machine (17.09.2026)

*server-readiness.py v1.10.0 · tests/test_server_readiness.py ·
docs/COMPONENTS.md · docs/usage/09-reference.md · ReadMe.md · usage/AGENT.md*

### Added

- **New check `odoo_capacity` ("Odoo capacity").** Nothing compared the
  running Odoo instances with the hardware: a 4-CPU / 16 GB host with live and
  test on the shipped V19 `odoo.conf` runs ten Odoo processes (3 workers + 2
  cron threads each) against Odoo's sizing rule of `2 x cores + 1` = 9, and
  their `limit_memory_soft` values add up to 20 GB — more than the machine
  has before PostgreSQL gets any. The check finds running containers by their
  `/opt/odoo/etc` mount, reads each `odoo.conf` from the volume on the host
  and warns when processes exceed `2 x cores + 1` or the soft limits exceed
  80 % of RAM. Stopped instances do not count. Read-only; the fix names the
  three `odoo.conf` keys to lower and `ownerp_mute.py odoo_capacity` for a
  host that runs overbooked on purpose. Nine tests.

## Bootstrap in a `sudo su` Shell Installs for root (17.09.2026)

*bootstrap.sh v1.15.2 · tests/test_bootstrap.py · docs/usage/09-reference.md*

### Fixed

- **Started from a `sudo su` root shell, `bootstrap.sh` still targeted the
  operator.** That shell keeps `SUDO_USER`, so the script cloned myodoo-docker
  into the operator's home and ran `getScripts.py` as the operator — while
  `getScripts.py` itself (>= 9.7.3) installs for root in exactly that case.
  The new `started_from_sudo_root_shell()` reads `SUDO_COMMAND`: `su` and a
  bare shell (`sudo -s`, `sudo -i`) mean root is the target; a shell running a
  script (`sudo bash bootstrap.sh`) still targets the operator. The target's
  home now always comes from `getent passwd` instead of an inherited `$HOME`.
  Covered by seven tests.

## Bootstrap Started with sudo Clones the Repository Again (17.09.2026)

*bootstrap.sh v1.15.1 · tests/test_bootstrap.py · docs/usage/09-reference.md*

### Fixed

- **`bootstrap.sh` aborted with `-u: command not found` when started with
  sudo.** Under sudo the script runs as root, so `SUDO` is empty, but the
  target user is the operator who called sudo. `run_as_target()` then
  expanded `$SUDO -u <user> -H git clone …` to `-u <user> -H git clone …` and
  the clone of myodoo-docker failed (exit 127). Root now switches to the
  target user with `runuser -u <user> -- env HOME=<home>` (util-linux, present
  even without sudo); a non-root caller uses `sudo -u <user> -H` explicitly.
  Covered by three tests that stub `id`, `runuser` and `sudo`.

## Backup Pre-flight No Longer Refuses Backups That Fit (17.09.2026)

*container2backup.py v4.9.1 · tests/test_container2backup.py ·
docs/COMPONENTS.md · docs/usage/09-reference.md*

### Fixed

- **The disk pre-flight sized the SQL dump from `pg_database_size()`.** That
  figure includes every index, and indexes never reach a `pg_dump`. On an
  index-heavy Odoo database (observed: 18 GiB table data, 72 GiB indexes)
  the pre-flight demanded ~156 GiB for a streaming backup that needs ~74 GiB
  and aborted the database backup every night, while services, FastReport
  and rsync still ran and the run ended with "Backup completed!". The new
  `get_database_data_size_bytes()` sums `pg_table_size()` (heap + TOAST) over
  tables and materialized views; the dump estimate is that figure x1.5
  (`DUMP_SIZE_FACTOR`), since TOAST-compressed text is written uncompressed
  and bytea as hex. The query no longer interpolates the database name.
- **The refusal hint recommended `stream: true` to a run that was already
  streaming.** `preflight_hint()` now only suggests streaming in staging
  mode; a streaming run is pointed at freeing space in `temp_path` or moving
  it to a larger mount.

### Added

- **`warn_stale_temp_dirs()`**: before the pre-flight, directories named
  `<db>_<YYYYMMDD>_<HHMMSS>` under the configured `temp_path` that belong to
  an earlier run are reported as a WARNING. A run killed mid-backup never
  reaches its own cleanup, and such a leftover (observed: 41 GiB, a year
  old) silently eats the space the pre-flight then finds missing. The
  script only reports them; removing them stays the operator's decision.

## `ups` Now Takes Effect the Same Run It Pulls (15.09.2026)

*getScripts.py v9.25.0 · fish/functions/linux/ups.fish v1.3.0 ·
tests/test_getscripts_selfupdate.py · tests/test_getscripts_network.py ·
docs/COMPONENTS.md · docs/usage/09-reference.md · docs/usage/01-provisioning.md ·
usage/AGENT.md*

### Added

- **`self_update_and_reexec()` in `getScripts.py`.** `update_repository()`
  already pulled a newer `getScripts.py` into `~/myodoo-docker` on every
  `ups`, but the interpreter had already loaded the OLD file at process
  start, so the rest of that run — and any new offer or fix it shipped —
  kept executing the old code. An operator had to run `ups` a second time
  before it took effect. Now, right after `ensure_proxy_environment()` and
  before anything that would otherwise run twice (pip/uv/apt/tool
  installation, Fish/Starship setup, ...), `self_update_and_reexec()` pulls
  the repository, compares its `getScripts.py`'s `SCRIPT_VERSION` (parsed
  from the file text, never imported) against the version currently running,
  and — only if the repository is strictly newer — replaces the running
  script atomically (temp file in the same directory, executable bit kept,
  `os.replace()`) and restarts the process via `os.execv()` with
  `GETSCRIPTS_REEXECED=1` set. That env var is the loop guard: the restarted
  process skips the check entirely. `update_repository()` itself now tracks
  its own pull in a module-level `_REPO_PULL_STATE`, so neither a second call
  in the same process nor the ordinary call site in the freshly restarted one
  hits the network again for the same `ups` — the restart carries the
  pre-pull commit hash via `GETSCRIPTS_PREV_HEAD` so the familiar "Repository
  updated, new changes downloaded" commit list still appears exactly once.
  Skips without side effects on a fresh install (no repository yet) and when
  the running file already IS the repository's own copy (e.g. a developer
  running it straight out of the clone). Any failure along the way —
  repository update, unreadable or unparsable version, file replace — is a
  warning; the current process simply keeps running the code it already had,
  exactly as before this existed.

### Changed

- **`ups.fish` (v1.3.0)** keeps its `sudo cp $HOME/myodoo-docker/getScripts.py
  $HOME/` as a harmless, idempotent safety net, but the comment now says why
  it is usually a no-op: getScripts.py already replaced that file itself
  mid-run.
- **The 9.23.0/9.24.0 release notes above, which say a new offer "appears
  from the second `ups`"**, describe behaviour this release replaces — from
  9.25.0 on, one `ups` is enough. A server still on 9.24.0 or older needs one
  last double `ups` to reach this fix (or, on a proxy host still below
  9.23.1, the manual `git pull`/`cp` from that section first).

## `ups` Asks Once About a Deliberately Non-overlay2 Docker Driver (15.09.2026)

*getScripts.py v9.24.0 · server-readiness.py v1.9.1 ·
tests/test_getscripts_driver_offer.py · tests/test_server_readiness.py ·
docs/COMPONENTS.md · docs/usage/09-reference.md · docs/usage/01-provisioning.md*

### Added

- **`offer_storage_driver_mute()` in `getScripts.py`.** `chk` has reported a
  permanent WARN since v1.9.0 whenever Docker's storage driver is not
  `overlay2` — correct, and pure noise on a host that keeps a different
  driver on purpose (a developers' terminal server that never builds, or a
  server nobody wants to restart for the switch). Mirrors the no-config offer
  added in 9.23.0: silent unless Docker is installed, `docker info` names a
  live driver that is neither `overlay2` nor empty, `~/ownerp_mute.py`
  exists, the check is not already muted, and both stdin and stdout are a
  terminal — and asks at most once per interactive `ups` run:
  1. show the manual switch-over steps (merge `"storage-driver": "overlay2"`
     into `/etc/docker/daemon.json`, `systemctl restart docker`, reboot,
     then `doup` to rebuild images) — nothing runs automatically;
  2. mute `docker_storage_driver` permanently, via `ownerp_mute.py
     docker_storage_driver --reason "Storage-Driver <driver> bewusst
     beibehalten (ups, <date>)"`, run with `interactive=True` so the
     confirmation prints;
  3. decide later.

  Any failure anywhere along the gate — Docker missing, `docker info`
  erroring or timing out, the mutes file being unreadable — is treated as
  "skip", never as a reason to break `ups`. A non-interactive run (cron,
  piped) gets no extra line; the `chk` report already carries the warning.

### Changed

- **`check_docker_storage_driver`'s fix hint** in `server-readiness.py` now
  also names the alternative for a host that keeps the driver on purpose:
  `ownerp_mute.py docker_storage_driver --reason "..."`, alongside the
  existing pin-and-restart instructions.

## `ups` No Longer Loses the Proxy That sudo Resets (15.09.2026)

*getScripts.py v9.23.1 · fish/functions/linux/ups.fish v1.2.0 ·
tests/test_getscripts_proxy_env.py · docs/usage/07-proxy.md ·
docs/usage/08-troubleshooting.md · docs/usage/09-reference.md ·
docs/COMPONENTS.md*

### Fixed

- **`ups` hung (and, since 9.22.1, silently kept the old checkout) on a
  proxy-only server.** The operator is root, the fish session carries
  http_proxy/https_proxy/no_proxy (`99-proxy.fish`), and `/etc/environment`
  carries them too (written by `getScripts.py --proxy-check`) — but `ups`
  runs `sudo getScripts.py`, and Debian's sudoers ships `Defaults env_reset`
  with the `env_keep += "http_proxy https_proxy ..."` line commented out.
  `sudo env | grep -i proxy` comes back empty. Worse, `/etc/pam.d/sudo` has
  no `pam_env` line, so `/etc/environment` is not re-read under sudo either —
  there was no second chance to pick the proxy back up. `getScripts.py`'s own
  `git pull` then went direct, and the firewall dropped it without a visible
  error.
  - `fish/functions/linux/ups.fish` now calls
    `sudo --preserve-env=http_proxy,https_proxy,no_proxy,HTTP_PROXY,HTTPS_PROXY,NO_PROXY`
    (sudo >= 1.8.21 — Debian 12/13, Ubuntu 22.04/24.04) — the direct fix, so
    the sudo child simply keeps the variables the fish session already has.
  - `getScripts.py`'s new `ensure_proxy_environment()` runs as the very first
    thing in `main()`, before any network call. If the proxy is still
    missing, it recovers it from the marker file `apply_proxy_settings()`
    writes (`~/.getscripts_proxy`), or failing that from `/etc/environment`
    directly — a second line of defence for a server still on an `ups` that
    predates the fish-side fix, or for any other caller that does not
    preserve the environment. Each value is re-validated
    (`validate_proxy_url`/`validate_no_proxy`) before being applied, and an
    already-set variable is never overwritten.
  - **A server stuck on a pre-9.23.1 `getScripts.py` cannot fetch its own
    fix** — its `git pull` is exactly what is failing. It needs one manual
    update in the root shell: `git -C ~/myodoo-docker pull --ff-only` (the
    proxy already works there), then `cp ~/myodoo-docker/getScripts.py ~/`.
    After that, `ups` updates normally again.

## Hollow Docker Images Were an On-Access Virus Scanner, Not Docker (15.09.2026)

*scripts/server-readiness.py v1.9.0 · scripts/update_docker_odoo.py v5.21.0 ·
scripts/bootstrap.sh v1.15.0 · docs/usage/08-troubleshooting.md ·
docs/INSTALLATION_GUIDE.md · docs/COMPONENTS.md · usage/AGENT.md · ReadMe.md ·
docs/specs/2026-08-02-server-readiness-check-design.md ·
tests/test_server_readiness.py · tests/test_update_docker_odoo.py*

### Added

- **`server-readiness.py` gains a 17th check, `av_docker_exclusion` ("Virus
  scanner").** The hollow Docker images on a customer server were traced to
  an on-access virus scanner (Sophos's `soapd`) watching `/var/lib/docker`: it
  held a BuildKit executor mount open past its unmount, the unmount failed
  silently (EBUSY), and the leaked overlay mount survived — so the next build
  step found a snapshot still in use as another mount's upperdir and exported
  a layer with nothing in it. The check reads Sophos's on-access policy
  (tolerant of its undocumented JSON shape): SKIP without Sophos or without
  Docker, WARN when the policy cannot be read, OK when on-access scanning is
  off or `/var/lib/docker/` is excluded (the broad path or all three narrow
  ones), FAIL with the exact exclusion to add otherwise.

### Fixed

- **`check_docker_storage_driver` no longer FAILs on a non-`overlay2`
  driver.** The moby/moby#52431 causality it named was measured away on
  14.08.2026 (clean builds on both stores); what remains is a measured speed
  cost — slower builds, and a build cache that does not survive `doup`'s
  prune. That is a WARN, not a broken server.
- **The fix hints for a missing backup or update configuration name the
  `docron --disable` alternative** for a host that deliberately runs no
  backups or no `doup` instances.

### Changed

- **`update_docker_odoo.py`'s `HOLLOW_IMAGE_ADVICE`, its `--no-cache` help and
  the surrounding comments and log lines** no longer blame "Docker >=29
  (moby/moby#52431)". They name the on-access scanner as the known cause and
  its `/var/lib/docker/` exclusion as the fix, and say plainly that
  `systemctl restart docker` or a cache prune only clear mounts already
  leaked. No behaviour change: the automatic retry is untouched.
- **`bootstrap.sh`'s smoke-test and driver-switch warnings** point at the
  scanner exclusion before a prune or reboot, and keep the reboot advice
  where it belongs — after a storage-driver switch.
- **Troubleshooting (DE+EN), installation guide, COMPONENTS, AGENT.md and
  ReadMe** tell the scanner story; "downgrade to Docker 28" is gone. The
  readiness design spec gets a dated addendum instead of a rewrite.

## Switching a Job Off No Longer Needs Its Name (15.09.2026)

*getScripts.py v9.23.0 · scripts/ownerp_cron.py v1.2.0 ·
tests/test_getscripts_noconfig.py · tests/test_ownerp_cron.py ·
docs/usage/04-updates.md · docs/usage/06-maintenance.md · usage/AGENT.md*

### Added

- **Bare `docron` on a terminal asks.** Switching a maintenance job off meant
  knowing its name, and knowing that the backup runs from two cron lines. A
  bare call with stdin and stdout on a terminal now prints the usual report,
  then a numbered menu — one entry per script, `container2backup (2 lines)`
  as a single decision, marked `✓` on, `•` off, `◐` partly off. A number asks
  for confirmation in German before anything is written, and for
  `container2backup`/`odoo_build_cache` says what changes in `dostat` and the
  readiness report afterwards. Every write goes through the same
  `set_active()` as `--enable`/`--disable` and `konsole`. A pipe, cron,
  `--brief`, `--json` or a mutation flag never prompt; the new `--no-input`
  forces the plain report on a terminal, for scripts and agents.
- **`ups` offers a way out of a server with no configuration.** When
  `container2backup.yaml` and `docker2update.yaml` are both missing and the
  backup or build-cache job is still on, `ups` used to name the problem and
  move on. On a terminal it now asks: rebuild the configuration from the
  running containers (`ownerp_migrate.py --from-docker`), switch backups and
  build cache off after one confirmation (`docron --disable container2backup`,
  `docron --disable odoo_build_cache`; schedules are kept), or decide later.
  Without a terminal it prints one line naming both commands and changes
  nothing. It stays silent when a configuration exists, when `ownerp_cron.py`
  is missing or unreadable, or when both jobs are already off — an operator
  who decided once is not asked again. The prompt lives in `getScripts.py`
  itself and every command it starts runs with `interactive=True`: a prompt
  inside a captured child process would be invisible and hang `ups`.
  `ups` copies the new `getScripts.py` into place only after it has run, so
  the offer appears from the second `ups` after this release.

## Backup Recency Lied, and One Missing Report Path Blocked Every Database (15.09.2026)

*scripts/server-readiness.py v1.8.0 · scripts/container2backup.py v4.9.0 ·
scripts/container2backup.yaml · scripts/README_BackUp.md ·
tests/test_server_readiness.py · tests/test_container2backup.py ·
tests/test_readiness_mute.py*

### Fixed

- **`server-readiness.py`'s backup check watched the wrong file.**
  `check_backup_recency()` only read `/var/log/container2backup.log`'s
  modification time, and an aborting run still touches that log on its way
  out. On a test server, a FastReport path had gone missing, every
  non-interactive backup aborted before writing a single archive, and the
  newest archives on disk were two months old — yet `chk`/`server-readiness.py`
  reported "all 16 checks pass" on every run, while `ownerp_state.py`
  (`dostat`) correctly showed `XX live_db no archive found`. The check now
  reads the newest archive per configured database, matched the same way
  `ownerp_state.find_archives()` already does, and names the stalest database
  (or `no archive found for <db>`) in its detail. `BACKUP_FAIL_AGE` moves from
  7 days to 50 hours to actually agree with `ownerp_state.py`'s threshold, as
  the comments on both files already claimed it did but the constants did
  not. When `container2backup.yaml` is missing, unreadable or configures no
  databases — a case `backup_config` already reports under its own title —
  the check falls back to the previous log-mtime reading rather than failing
  the same condition twice under two titles. When the log's last line is the
  script's own abort message, that is named in the detail too.
- **One missing FastReport path aborted every database's backup.**
  `container2backup.py`'s pre-flight `check_paths()` lumped a database's
  optional `fast_report.path` in with hard problems like a service's missing
  `source_path`, so one stale FastReport directory made a non-interactive run
  abort before touching a single database — SQL dumps and filestores
  included. A FastReport path problem is now a separate, per-database
  WARNING (`Fast-report path … does not exist — FastReport part of <db>
  skipped`); that database's SQL dump and filestore still run as usual, and
  the run completes rather than aborting. A genuinely unusable
  `backup_path`/`temp_path`, or a service with no `source_path`, still aborts
  a non-interactive run exactly as before.

### Changed

- **A skipped FastReport part does not fail the run.** `container2backup.py`
  prints `Backup completed with warnings (N FastReport path issue(s)
  skipped).` instead of `Backup completed!` when this happens, but keeps exit
  code 0 — consistent with every other WARNING message already in the script
  (the gpg-fallback and missing-password warnings, for instance), none of
  which change the exit code either.

## `ups` Could Hang Forever Behind a Stalled Proxy (15.09.2026)

*getScripts.py v9.22.1 · tests/test_getscripts_network.py ·
docs/COMPONENTS.md · docs/usage/09-reference.md · docs/usage/08-troubleshooting.md*

### Fixed

- **`ups` hung indefinitely and silently on a proxy-only server, stuck inside
  `git pull` with no error and no visible credential prompt.** `run_command()`
  had no `timeout` parameter at all, so a stalled proxy connection - or an
  invisible `GIT_TERMINAL_PROMPT` credential prompt, since output is captured
  in lean mode - simply blocked forever; the operator saw nothing, not even a
  hint to check `Ctrl+C`. `run_command()` now accepts an optional `timeout`
  (subprocess.TimeoutExpired becomes a returncode-124 result, logged as a
  warning, or a `CommandError` when `check=True`) and an optional `env`,
  merged over the current environment rather than replacing it. Every git
  operation that talks to a remote (`git clone`, `git pull`) now runs with
  `GIT_TERMINAL_PROMPT=0` and `-c http.lowSpeedLimit=1000 -c
  http.lowSpeedTime=30`, bounded by a 180s `GIT_NETWORK_TIMEOUT`. A failed or
  timed-out `git pull` no longer aborts the update: `update_repository()` logs
  "git pull fehlgeschlagen … vorhandener Stand wird weiterverwendet" with a
  proxy hint and the tail of git's error, keeps the existing checkout, and
  `ups` continues with the rest of the run - only the initial clone (no
  checkout to fall back on) stays fatal, now with a clear message instead of
  an incidental crash. The one-shot binary downloads that share the same risk
  (Starship, uv, zoxide, the Fish repository signing key, Fisher) now carry
  curl's own `--max-time 120` guard.

## A Cron Backup Reported Itself as a Duplicate Job (15.09.2026)

*scripts/ownerp_cron.py v1.1.1 · scripts/server-readiness.py v1.7.1 ·
tests/test_ownerp_cron.py · tests/test_server_readiness.py ·
docs/COMPONENTS.md · docs/usage/09-reference.md*

### Fixed

- **`docron`'s own backup made `server-readiness.py` report a duplicate cron
  job that never actually ran twice.** `ownerp_cron.py` wrote its timestamped
  backup next to the file it edits — for the real maintenance cron that is
  `/etc/cron.d/myodoo-maintenance.bak_<timestamp>`, inside the very directory
  cron reads. Debian/Ubuntu's cron.d applies run-parts naming (cron(8)): a
  file whose name holds anything outside `[A-Za-z0-9_-]` is never read, so
  nothing ran twice — but `check_duplicate_cron_entries()` reads every file
  in the directory regardless and FAILed with "scheduled twice", and the
  backup itself sat in the wrong place. `ownerp_cron.py` now writes backups
  of a cron.d file to `/var/backups/myodoo-docker` instead of next to it
  (unchanged for anything outside cron.d, such as a test's temp copy), and
  moves any earlier stray `.bak_*` file out of cron.d — never deleting, a
  same-named file already there keeps both. `server-readiness.py` now skips
  any cron.d entry whose name does not match cron's own naming rule, since
  cron never reads it either.

## A Host Without Backups or Instances Is Not Broken (15.09.2026)

*scripts/server-readiness.py v1.7.0 · scripts/ownerp_state.py v1.1.0 ·
scripts/ownerp_cron.py v1.1.0 ·
tests/test_readiness_mute.py · tests/test_ownerp_state.py · tests/test_ownerp_cron.py ·
docs/COMPONENTS.md · docs/usage/09-reference.md ·
docs/usage/06-maintenance.md · scripts/README_BackUp.md · usage/AGENT.md ·
docs/superpowers/specs/2026-08-21-readiness-mute-design.md*

### Fixed

- **A server that deliberately has no backups and no doup-managed Odoo
  instance — a developers' terminal server, say — reported permanent
  failures that buried real findings.** `server-readiness.py` FAILed
  `Backup config` and `Update config` forever (their YAML files legitimately
  do not exist there), and `dostat`/`konsole` showed `Instances  ?
  /root/docker2update.yaml not found` and `Backup  ?
  /root/container2backup.yaml not found`, dragging their exit code down with
  them. Nothing on the host was actually wrong; nothing said so.

### Changed

- **`DERIVED_MUTES` now maps a cron job to every check it explains, not just
  one.** A host where `docron --disable container2backup` shows
  the backup job off mutes both `backup_recency` and `backup_config`; a host
  where `docron --disable odoo_build_cache` shows the build-cache job off
  mutes `update_config`. Both keep running and keep showing their line in the
  full report, `[MUTED] … cron job disabled on this host` — they simply stop
  counting for `--brief`, `--quiet` and the exit code. `odoo_build_cache`
  explains only `update_config`, deliberately: the Docker/nginx checks
  describe the host on their own terms, independent of whether doup manages
  an instance here. `_disabled_jobs()` now matches on a word boundary rather
  than a bare substring, so a future job sharing letters with an existing one
  cannot be caught by it, or catch it, by accident.
- **`ownerp_state.py` reads the same cron file** — through the `CronJob`
  objects `collect_maintenance()` already parses, requiring every matching
  entry to be inactive — and renders a neutral line instead of the error:
  `off  backups disabled on this host — docron --enable
  container2backup` and `off  no doup-managed instances — docron
  --enable odoo_build_cache`. Neither a missing config nor a stale/absent
  backup age can raise `worst()`'s verdict while the matching job is off; a
  leftover configuration from before the job was disabled is still listed,
  only its grading is switched off. Both `Instances` and `Backups` gain a
  `disabled` field, reflected in `--json`.
- **`ownerp_cron.py` 1.1.0: `--enable`/`--disable` switch every line of a
  script at once and accept the name without `.py`.**

## The Intranet Bypasses the Proxy by Itself (14.09.2026)

*scripts/update_docker_odoo.py v5.20.0 · getScripts.py v9.22.0 ·
scripts/ownerp_validate.py v1.1.0 · scripts/docker2update.yaml ·
scripts/docker2update-proxy-example.yaml · tests/test_update_docker_odoo.py ·
tests/test_getscripts_proxy.py · docs/usage/07-proxy.md · usage/AGENT.md*

### Fixed

- **A domain suffix in `no_proxy` did not cover an IP address.** Hours after the
  proxy reached the running container (release below), the FastReport API at
  a customer — configured in Odoo as `http://192.168.1.50:8899` — failed with
  "Status Code: 503": `.intra.example.com` was in `no_proxy`, the IP was not,
  so `requests` sent the call to the proxy, which could not reach the internal
  host. Direct from the container the API answered. Listing IPs by hand is the
  wrong tool for this — the next customer trips over the next address.

### Changed

- **Everything in the intranet bypasses the proxy, by default.** When a proxy is
  active, `update_docker_odoo.py` extends `no_proxy` at run time with `localhost`,
  `127.0.0.1`, `::1`, `.local`, the private ranges `10.0.0.0/8`, `172.16.0.0/12`
  and `192.168.0.0/16` (every Docker network lives there), the host's own IPv4
  addresses, and the DNS search domains from the host's `resolv.conf` and from
  `--dns-search` in the container's `volume` string — as suffixes. YAML entries
  stay first, duplicates collapse, the log names what was added. The host's own
  addresses go in verbatim because CIDR is understood by `requests` only: `wget`
  (the HEALTHCHECK), `apt` and Python's `urllib` compare plain suffixes. A new
  option `bypass_intranet: false` in the proxy block turns the extension off;
  `ownerp_validate.py` knows the key. Hosts without a proxy see no change.
- **`getScripts.py --proxy-check` seeds the same intranet defaults** into the
  fish config, `/etc/environment` and the marker file, so a shell, a cron job and
  `doup` agree on what goes direct. The prompt now asks only for what lies beyond
  the intranet.
- **What still has to be listed by hand** — and the documentation says so: short
  hostnames without a dot and internal zones outside the search list. A proxy
  library compares names; it never resolves them.

## The Proxy Never Reached the Running Odoo (14.09.2026)

*scripts/update_docker_odoo.py v5.19.0 · Dockerfiles/v16-odoo/bin/boot v2.4.0 ·
Dockerfiles/v18-odoo/bin/boot v2.4.0 · Dockerfiles/v19-odoo/bin/boot v2.7.0 ·
scripts/docker2update.yaml · tests/test_boot_script.py ·
tests/test_update_docker_odoo.py · docs/usage/07-proxy.md*

### Fixed

- **`defaults.proxy` covered the build, not the container.** The proxy went to
  `wget` and to `docker build` as `--build-arg`, and Docker deliberately keeps
  build-args out of the image's `ENV`. Nothing carried it into `docker run`, so on
  a proxy-only host the running Odoo had no `http_proxy` at all: `publisher_warranty`
  went out directly, the firewall dropped it, and the database could not be
  registered — "Es ist ein Fehler bei der Kommunikation mit dem Wartungsserver
  aufgetreten" (14.09.2026). The `update`, `neutralize` and `start`
  runs now receive the resolved proxy via `-e`, lower- and upper-case, from the
  same YAML block that already drives the build. Hosts without a proxy see no
  change in their `docker run` lines.
- **`su - odoo` dropped the variables anyway.** A login shell keeps only what is
  whitelisted, and the whitelist was `PGPASSWORD`. The `sudoers` `env_keep` that
  once solved this for a customer stopped working with the switch from `sudo` to
  `su` in boot 2.1.0 — a patched Dockerfile would have kept the variables in the
  image and still lost them at the user switch. All three boot scripts now
  whitelist the six proxy names next to `PGPASSWORD`; an unset variable is simply
  not there.

### Changed

- **`no_proxy` is documented as mandatory, not optional.** The container
  `HEALTHCHECK` runs `wget` against `localhost` with the container's environment:
  a proxy without a `localhost` exception sends the health probe through the
  proxy and the container turns `unhealthy` after three misses. Internal zones
  (FastReport API, LDAP, internal hosts) belong in the same list — whatever is
  missing goes through the proxy. Template, inline help and `07-proxy.md` say so.

## The Update Ran Without Its Own Configuration (26.08.2026)

*Dockerfiles/v19-odoo/bin/boot v2.6.0 · Dockerfiles/v16-odoo/bin/boot v2.3.0 ·
Dockerfiles/v18-odoo/bin/boot v2.3.0 · scripts/update_docker_odoo.py v5.18.0 ·
tests/test_boot_script.py · tests/test_update_docker_odoo.py ·
docs/usage/08-troubleshooting.md*

### Fixed

- **`update` and `neutralize` lost `data_dir` along with the configuration file.**
  They start `odoo-bin` without `-c` on purpose, so they cannot inherit the
  customer's `addons_path`, `db_host` or worker count. Nobody had noticed that this
  also drops `data_dir`: Odoo then falls back to `$HOME/.local/share/Odoo` while the
  filestore sits under `/opt/odoo/data`. The running server never saw it — it does
  read the configuration. Migration scripts running during the update did: every one
  that touches an attachment saw an empty filestore. Odoo returns empty content for a
  file it cannot read rather than raising, so the failure surfaced as whatever the
  script made of empty input. At biwe on 26.08.2026 that was 168 SCORM packages
  reporting "File is not a zip file", with the real cause — `FileNotFoundError` under
  `/opt/odoo/.local/share/Odoo/filestore/<db>` — buried above it in the log. The one
  value those runs cannot do without is now read out of `odoo.conf` and passed as
  `--data-dir`, before `"$@"` so an explicit argument still wins. A commented-out or
  empty setting, or a missing configuration file, leaves the run exactly as it was.
  All three versions were affected and all three are fixed.
- **The build retry reused the cache that had just produced the hollow layers.**
  `--no-cache` tells Docker not to USE the cache; it does not remove it. On one customer server
  the retry reported `rebuild image odoo/test ... ok (0s)` and handed back the same
  unusable image, twice in a row — a rebuild that finishes in no time has rebuilt
  nothing. The retry now empties the builder cache (`docker builder prune -af`) and
  builds `--no-cache --pull`, which is the combination that finally produced a usable
  image there. It runs only in the branch that already handles detected hollow layers,
  never on an ordinary build, and is never fatal: a prune that fails must not swallow
  the retry. No container, image or network is touched — the repository's Docker rule
  requires that and a test asserts it. The cost is real and the warning says so: the
  second attempt now takes as long as a full build.

### Changed

- **The advice printed after two failed builds was one-sided.** It named the daemon
  restart as the cure and declared the build cache ruled out, on the strength of a
  single observation from 17.08.2026. On 26.08.2026 the opposite held: `docker builder
  prune -af` plus a scratch build fixed it while a daemon restart did nothing. Both
  cures are now named, cheapest first, and the text says plainly what it had never
  mentioned — that a daemon restart interrupts every container on the host, production
  included. Whether the defect is host-specific is still open: every recorded
  occurrence may be the same server, which carries six containers where a normal host
  has two.
- **Troubleshooting gained the missing-filestore signature** (DE/EN): hundreds of
  `FileNotFoundError` under `~/.local/share/Odoo/filestore/<db>` during a module
  update, while the running server reads the same files without trouble.

## Half of a Lost Configuration Was Invisible (25.08.2026)

*scripts/server-readiness.py v1.6.0 · scripts/ownerp_migrate.py v1.5.0 ·
tests/test_server_readiness.py · tests/test_ownerp_migrate.py ·
tests/test_readiness_mute.py · CLAUDE.md*

### Added

- **`check_update_config` — `docker2update.yaml` gets a readiness check.** A server
  was updated on 25.08.2026 and the report read 13 OK, one FAIL: the backup config
  was missing. It was not the only thing missing. `ownerp_migrate.py --from-docker`
  wrote **both** files "from the running Docker state" a minute later, which it only
  does for a file that is not there — so `docker2update.yaml` was gone as well and
  that host could not have updated a single container. Nothing had ever said so.
- **Both files were lost the same way.** `cleanup_legacy.txt` listed the four CSVs
  until `9d3eb75` (13.08.2026), and `cleanup_legacy_files()` deletes what it names
  on a fresh Fish install — the very run that lifts an old server onto the new
  stack. On every server updated before that date the CSVs were already gone when
  `ownerp_migrate.py` arrived; `--from-docker` is the whole answer there, and both
  checks now point at it. One half of that loss had a check, the other half had
  none.
- **What the check says.** SKIP where docker is not installed (this file drives
  container updates and nothing else), FAIL when it is missing or unparseable —
  with `--from-docker` as the fix, because what `docker inspect` still knows should
  not be retyped into an empty editor — and WARN when every entry is parked behind
  `active: false`. That last one is the quiet case: `doup` then runs, updates
  nothing, and reports success.
- **A test pins that the check is in `CHECKS`**, which is the whole story of this
  finding: a check nobody registered runs nowhere. `test_readiness_mute.py`'s
  exit-code fixture needed the new config file too — it builds a tree with exactly
  one FAIL left standing, and this was the second.

### Fixed

- **`--quiet` swallowed the one run that had something to say.**
  `migrate_legacy_csv()` passes it on every `ups`, and rightly so: a server whose
  CSVs were converted years ago must not be told the same two lines forever, or the
  block stops being read on the one server where it matters. But two states looked
  identical to `main()` and are not. "No CSV left to convert" deserves that silence;
  "no CSV **and** no YAML" is a server with no configuration to run on — and the
  line suppressed there was the one naming `--from-docker`. The missing files are
  now named whenever both sources are absent, `--quiet` or not.
- **The two existing quiet tests were written against an empty home**, which is now
  the loud case. They set up the state they actually mean: CSVs gone, YAMLs present.

## The Build Context Is Checked Before the Build, Not by It (21.08.2026)

*Dockerfiles/v16-odoo/, v18-odoo/, v19-odoo/check_dockerimage_odoo.py v3.4.0 ·
tests/test_check_dockerimage.py · CLAUDE.md*

### Added

- **`check_build_context()` verifies the build folder and creates what may be
  empty.** A manually created build folder has no `zips/`, and the Dockerfile
  bind-mounts it. Docker aborts with `failed to compute cache key: ... "/zips"`,
  which names neither the directory's purpose nor the way out — it reads like a
  Dockerfile defect and is not one. `update_docker_odoo.py` creates `zips/` as a
  fallback, but only on the `doup` path; the **first** build of a new instance is
  regularly done by hand, which is exactly when the folder is newest and most
  likely incomplete. Seen on a V16→V18 migration.
- **`ca-certificates/` is the same trap one `COPY` further down.** It ships empty
  (a README keeps it in git), so anyone assembling a build folder from an existing
  one drops it just as easily — and `COPY ca-certificates/` fails without it.
- **The check is Dockerfile-driven, not a list of known names.** An installation's
  Dockerfile is the customer's file and may carry its own `COPY` lines; a
  hard-coded list would not see them. `parse_context_sources()` reads the
  instructions and classifies each source: a `--mount=type=bind` source and a
  `COPY`/`ADD` source written with a trailing slash **may be empty** and are
  created; everything else carries content nothing here can reconstruct and is
  reported. Globs, remote URLs, `--from=` stage sources and the downloaded
  `release.file` are skipped on purpose.
- **A created directory is never a failure.** Most installations have no internal
  CA, and an exit code for the normal state would put a permanent warning on every
  build — which is how the one that matters gets missed, the same reasoning that
  produced `OPTIONAL_INSTRUCTIONS` in `odoo_build_cache.py`. Only a missing file
  exits non-zero, and `update_docker_odoo.py` turns that into a warning and carries
  on, so a `doup` is never aborted by it.
- **18 tests**, including one asserting the three shipped build folders pass their
  own check, and one asserting v16/v18/v19 stay byte-identical — `sync_build_scripts()`
  compares the `# Version` header, so a copy left behind is never distributed.

### Fixed

- **A missing `Dockerfile` no longer dies in `sed`.** `update_dockerfile()` ran
  `sed -i` unconditionally; without the file, `check=True` raised
  `CalledProcessError` and the operator got a traceback instead of a sentence.
- **The module-level block is now `if __name__ == "__main__":`** (it was
  `if __file__:`, which is always true). Importing the script no longer downloads
  a release file or rewrites a Dockerfile — that is what makes it testable.

## The Hollow Build Is Sporadic, So the Build Retries Once (17.08.2026)

*scripts/update_docker_odoo.py v5.16.0 · tests/test_update_docker_odoo.py ·
CLAUDE.md*

### Added

- **One automatic retry when a build comes out hollow.** Docker >=29 sporadically
  produces layers that carry nothing (moby#52431), in two shapes: the build
  failing because the first `RUN` finds no `/bin/sh`, or a build reporting success
  whose image `verify_built_image()` then finds empty. On a customer server both
  shapes occurred within an hour, and **a plain rebuild succeeded right after each
  of them**. Since the previous image is deleted before the build, giving up on
  the first attempt is an outage rather than a failed step — on that server the
  live instance was down for 13 minutes for exactly this reason.
- **The retry hangs off a signature, not off failure in general.**
  `build_looks_hollow()` matches `stat /bin/sh: no such file or directory` and
  `runc run failed: unable to start container process`. A Dockerfile error, a full
  disk or a timed-out download is **not** retried — that would burn the same
  minutes twice and delay the message that actually helps. Tests cover all four
  negative cases.
- **Both shapes now give the same advice**, from one shared `HOLLOW_IMAGE_ADVICE`
  — they are one defect seen from two sides, and the instructions had drifted into
  only one of the two paths.

### Changed

- **The advice says SPORADIC first.** The previous wording sent the reader
  straight to a daemon restart and then to a reboot. During this incident that
  cost a recommendation to reboot a production host over something a retry fixed.
  What survives as evidence: `docker builder prune -af` and `--no-cache` both
  failed to help while `systemctl restart docker` did, so the daemon's overlay
  mounts remain the better suspect than the cache — but that is step two.
- **`rehash: warning: skipping ca-certificates.crt` no longer counts as a
  warning.** `update-ca-certificates` runs `openssl rehash` over `/etc/ssl/certs`,
  where Debian also keeps the bundle; rehash needs one certificate per file and
  skips the bundle on every single run — including the runs that reported
  `2 added, 0 removed` and whose certificates then verified an LDAP connection.
  It appeared in the `warnings & errors` recap of every build touching the trust
  store, which is precisely how a recap stops being read.
  `BENIGN_CHILD_NOISE` exempts it from `classify_line()`; the build log keeps the
  line verbatim. **Deliberately not filtered in the Dockerfile** — a
  `| grep -v` there would replace the exit code of `update-ca-certificates` with
  grep's and swallow real failures. The list is tiny and a test keeps it that way.
- **Documentation caught up with the same day's findings.**
  `docs/usage/08-troubleshooting.md` still sent the reader to
  `docker builder prune -af` and `--no-cache` first — both of which failed on
  17.08.2026 — and explained the overlay messages as orphaned mounts from a store
  switch, which `/var/lib/docker` on that host refutes (no containerd snapshotter
  directories at all). It now leads with the automatic retry, names the daemon
  restart as step two, and states that the kernel-message count is neither an
  alarm nor a metric: it went 92 → 114 across a daemon restart and a rebuild on a
  system that verified clean afterwards. `ReadMe.md` (both languages) attributed
  the lost build cache to a `docker system prune -f` that `doup` no longer runs.

## The Cleanup After a Build Deleted Two Customer Containers (17.08.2026)

*scripts/update_docker_odoo.py v5.15.0 · tests/test_update_docker_odoo.py ·
CLAUDE.md*

### Fixed

- **`clean_docker_system()` ran `docker system prune -f` after every container
  update.** That removes every **stopped container** on the host, plus unused
  networks — with no project filter of any kind, in a script whose own
  repository rule opens with "NEVER delete Docker resources without explicit
  verification that they belong to the current project".
- **It went off on 17.08.2026.** A diagnostic test called for stopping two of a
  customer's Odoo instances before a build; the prune that followed the build
  took the stopped container with it, and an earlier prune had already taken the
  other. No data was lost — filestores and databases are bind mounts — but both
  containers had to be rebuilt. A container stopped for any unrelated reason
  (another project, a manual `docker stop`, a crash awaiting diagnosis) would
  have gone the same way, on any server, at any time since this call existed.
- **Now `docker image prune -f` plus `docker builder prune -f`.** Images and
  build cache are what a build actually leaves behind, and that is where the
  space is: the 296 MB reclaimed in that run were image layers. Containers and
  networks are untouched — pruning a network frees nothing and can take one an
  instance still needs.
- **Never `-af` on the builder.** Discarding the whole cache would turn a warm
  build from one second into half a minute; only unreferenced entries go. A test
  asserts it.
- **A test that had started passing for the wrong reason.**
  `test_a_hollow_image_fails_and_names_the_way_out` asserted the message
  contained `docker builder prune -af`. After the message was rewritten earlier
  the same day, that string survived only inside the sentence explaining what did
  **not** help — so the assertion still passed while no longer testing anything.
  It now asserts the daemon restart and the overlay2-pin caveat, the two things
  the message exists to convey.

## The Trust Store Is the Container's, Not the Host's (17.08.2026)

*Dockerfiles/v16-odoo · Dockerfiles/v18-odoo · Dockerfiles/v19-odoo ·
scripts/update_docker_odoo.py v5.14.0 · scripts/odoo_build_cache.py v1.6.0 ·
tests/test_odoo_build_cache.py · CLAUDE.md*

### Added

- **An empty `ca-certificates/` directory in every build folder**, copied into
  `/usr/local/share/ca-certificates/` and registered by
  `RUN update-ca-certificates`. Placed after `USER 0`, because
  `update-ca-certificates` writes to `/etc/ssl/certs` and would fail as `odoo`.
- **Why it has to exist at all**: Odoo's `auth_ldap` builds `ldap://host:port`
  and calls `start_tls_s()` without setting a single TLS option, and it has no
  field for a CA certificate. Validation therefore rests entirely on the
  container's trust store. An LDAP/AD server presenting a certificate from an
  internal CA fails with `error:0A000086 … unable to get local issuer
  certificate` — OpenSSL verify code 20, issuer unknown, **not** code 18,
  self-signed. Worth separating: the two send you looking in different places.
- **The part that costs the afternoon**: the host's trust store does not apply
  inside the container. A server can verify the very same connection
  successfully — `openssl s_client` returns `Verify return code: 0 (ok)` —
  while the container it runs cannot. Diagnosed on a customer server on
  17.08.2026, where the CA had been installed on the host since 2022.
- Pairs with `pre_build_files: [{source: "/usr/local/share/ca-certificates",
  target: "."}]`, so the host store stays the single source of truth and a CA
  added later reaches the image by itself. A missing source aborts the run, so
  it cannot quietly vanish from a build.
- **Reaches new installations only.** `ADDITIVE_KEYWORDS` in
  `odoo_build_cache.py` covers `VOLUME`, `HEALTHCHECK` and `EXPOSE`, never
  `COPY` — and that is the safe behaviour: inserting the `COPY` into an existing
  build folder without the directory would break every build there.
- **`OPTIONAL_INSTRUCTIONS`, so the others hear nothing about it**
  (`odoo_build_cache.py` v1.6.0). The reference comparison reports every
  repository instruction a customer's Dockerfile lacks, which is right for almost
  all of them and wrong for these two: a server with no internal CA would have
  carried two permanent warnings from this release onwards. The code already
  argued the case for a different instruction a few lines above — reporting a
  correct state *"would train everyone to ignore these warnings, which is how
  the one that matters gets missed"*. The exemption is normalised through
  `_normalise()` rather than written twice, and a test asserts the repository
  Dockerfiles carry both instructions **and** the `ca-certificates/` directory
  beside them, since a `COPY` without its directory would break every fresh
  build. Verified by clearing the exemption and watching both warnings reappear.

### Removed

- **The hardcoded public DNS resolvers.** `optimize_dns_for_container()`
  appended `--dns 1.1.1.1 --dns 8.8.8.8 --dns 9.9.9.9` to any `volume` string
  that had no `--dns`, on every run. Its stated premise — "Docker containers do
  NOT inherit host DNS configuration by default" — is wrong: Docker copies the
  host's `/etc/resolv.conf` into every container, filtering loopback addresses.
  The default was already correct.
- **On a server with an internal DNS zone it was actively harmful**, because the
  container could then never resolve the customer's AD or LDAP names. And
  adding the internal servers *alongside* does not repair it: an NXDOMAIN from a
  public resolver listed first is a valid, authoritative answer, so nothing asks
  the next one. Explicit `--dns` and `--dns-search` in `volume` remain the way
  to override, unchanged — that path was always the opt-out and still is.
- **`save_updated_config()`**, whose only caller was that injection. With it
  goes the last string-replacement write path in the script: it scanned forward
  from the container name to the next `volume:` line, which is precisely the
  technique `ownerp_wizard.py` exists to avoid. `update_docker_odoo.py` now
  never writes to a customer's configuration.
- **`--dns-optimize`**, which only made sense as a way to run that injection on
  its own.

## A Version Header Lagged Its Constant, for the Second Time (15.08.2026)

*scripts/docker_table.py v1.1.0 · tests/test_delivered_scripts.py · ReadMe.md ·
docs/usage/09-reference.md*

### Fixed

- **`docker_table.py` announced 1.0.0 in its header while `SCRIPT_VERSION` said
  1.1.0.** Cosmetic with an operational cost: the header is what a reader sees
  when they open the file, the constant is what lands in a pasted log, and when
  the two disagree a support conversation starts from the wrong version.
- **A test now guards it**, because this is the second time — `ownerp_cron.py`
  had the same defect (commit aa29034). `VersionHeaderTest` compares every
  script's `# Version` header against its `SCRIPT_VERSION`, checks only files
  that carry both, and comes with a test asserting the check can actually fail.
  Verified by reintroducing the mismatch.

### Changed

- **Documentation caught up with what shipped this week.** `ReadMe.md` still
  described `dpi` as "Images anzeigen" and `bootstrap.sh` as v1.6.x;
  `docs/usage/09-reference.md` listed `dpi` as plain `docker images` and
  bootstrap as 1.7.0. Both language versions of both files now carry the age
  column, the overlay2 measurement and the post-install build check.

## The overlay2 Pin Comes Back — for a Different Reason (15.08.2026)

*scripts/bootstrap.sh v1.14.0 · docs/usage/01-provisioning.md*

Yesterday the pin was removed because its justification (a broken image export
on the containerd store) did not survive measurement. Today the *real* Odoo build
was measured on the same throwaway box — Docker 29.7.2, 394 module archives
pre-fetched exactly as `odoo_build_cache.py` does in production — and the pin
comes back on entirely different grounds.

| | overlay2 | containerd |
|---|---|---|
| cold build | **14 s** | 37 s (2.6×) |
| of which export | 3.5 s | 19.7 s (5.6×) |
| warm build | **0–1 s** | 35–36 s |

### Changed

- **`DOCKER_STORAGE_DRIVER` defaults to `overlay2` again**, with speed as the
  stated reason. `DOCKER_STORAGE_DRIVER=""` leaves Docker's default in place —
  note the `${VAR-default}` form rather than `${VAR:-default}`, so an explicit
  empty value really means "Docker's choice" instead of falling back.
- **The warm row is why.** On the containerd store the build cache does not
  survive the `docker system prune -f` that `update_docker_odoo.py` runs after
  every update: the warm build takes as long as the cold one and its longest
  step is `build_odoo.py` running again. Every `doup` there would be a full
  rebuild. (Observed, not explained — the mechanism was not chased down.)
- **The mechanism check passed**: the totals moved *and* the export step moved
  with them, 5.6×. Had the totals differed while the export step did not, the
  storage driver would not have been the cause and the explanation offered for
  it — content blob plus snapshot, i.e. the data written twice — would have been
  wrong.
- **Nothing is switched on a running server.** That hides existing images until
  a restart and a reboot. `report_storage_driver()` states the cost and the
  manual steps, and leaves the timing to a human.
- `docs/usage/01-provisioning.md` carries the table in both languages, including
  what the containerd store buys — multi-platform images, attestations,
  encrypted images, lazy pulls — and why none of it applies here: these images
  are built locally, never pushed, single-platform.

### Correction

The benchmark's first `use-containerd` step was wrong and cost an arm: removing
`daemon.json` only removes the *pin*. The containerd store is the default for
**fresh installs**; once an installation holds state in the classic store Docker
stays there rather than making every image invisible. The switch is
`{"features": {"containerd-snapshotter": true}}`. The bench script now asserts
the live driver matches the arm's name before recording anything — mislabelled
numbers would have compared an arm against itself.

## The overlay2 Pin Was Measured Away (14.08.2026)

*scripts/bootstrap.sh v1.13.0 · docs/usage/01-provisioning.md ·
docs/usage/08-troubleshooting.md*

`bootstrap.sh` pinned `storage-driver: overlay2` from 1.7.0 to 1.12.0, because
Docker ≥29 puts fresh installs on the containerd image store whose export failed
for large builds (moby/moby#52431). The Captain challenged the thesis rather than
the symptom, and the challenge held.

The evidence against it, before any test was run:

- The upstream issue describes a **failed** build (`ref … locked`), not a hollow
  image. The link to hollow images was our own inference from one server.
- That server produced a hollow image on 14.08.2026 **while pinned to
  overlay2**. The pin was not sufficient.
- "Other Debian and Ubuntu servers never showed it" decides nothing — they were
  installed on Docker ≤28 and were on overlay2 anyway.

### Changed

- **A/B test on a throwaway Debian 13 box, Docker 29.7.2, containerd store
  active** (`driver: overlayfs`): five rounds building a 2.2 GB image of 22
  layers — cold, warm, and after `docker system prune -f`, the sequence `doup`
  runs. **5/5 clean, zero overlayfs kernel messages.** The workload was not a
  toy: same size as the real `odoo/staging` image (2.14 GB) and twice its layer
  count. The pass/fail rules were fixed in writing before the run.
- **The control arm was run too**, and it is the more interesting half: the same
  box with `overlay2` pinned and rebooted was **5/5 clean as well**. Had it
  failed, our own pin would have been the cause of what we blamed on the store.
  It did not — so by elimination the hollow images on that one server come from
  neither store. They come from the machine: overlapping overlay mounts reported
  there since 12.08.2026, and the build cache that grew out of them. Nothing
  reproduces on a fresh host with either setting.
- **Observed, not acted on:** `overlay2` built 44% faster (20s vs 36s), evenly
  across all rounds, so not a warm-up artefact. On a workload where the export
  is nearly the whole runtime. Whether any of that reaches a real Odoo build —
  dominated by downloading and unpacking modules — this test does not say, so it
  is not a reason to change the default.
- **The pin is now opt-in**: `DOCKER_STORAGE_DRIVER=overlay2 ./bootstrap.sh`
  for a host where a store fault is actually observed. Fresh installs get
  Docker's own default. Existing servers keep their pin — `bootstrap.sh` removes
  nothing.
- **The "Docker already present" branch no longer warns about the containerd
  store** or stages a pin behind the operator's back. It reports the driver in
  effect and moves on.
- `ensure_overlay2_pin()` → `ensure_storage_driver_pin(<driver>)`,
  `verify_overlay2_active()` → `report_storage_driver()`. A test asserts there is
  exactly one call site and that it is guarded by the variable: reintroducing a
  default pin has to be a decision, not a leftover.
- **The smoke test's limit is now written down** where it belongs, in the
  function and in both language versions of the docs: a two-line busybox image
  is a coarse probe, and the July observation on that server was that a 1-layer
  image built fine while the 22-layer one did not. It catches a comprehensively
  broken daemon, not a selectively broken one.
- Troubleshooting no longer calls the hollow image an "aftermath of the store
  bug". The cause is not established, and the row says so.

## bootstrap.sh: the Pin Was Written, Never Verified (14.08.2026)

*scripts/bootstrap.sh v1.12.0 · tests/test_bootstrap.py (new)*

`bootstrap.sh` has pinned `storage-driver: overlay2` before the daemon's first
start since 1.7.0. The incident of the same day showed the two things
that pin does not cover.

### Fixed

- **An existing `daemon.json` skipped the pin entirely.** The check was
  `if [ ! -f /etc/docker/daemon.json ]`, with a warning in the else branch. That
  file is on plenty of hosts for reasons unrelated to the storage driver —
  `log-opts`, a registry mirror, a DNS list — and every one of them came up on
  the containerd store while the install log said nothing was wrong. One server
  behaving unlike all the others is exactly the shape of fault that costs a day
  to find. `ensure_overlay2_pin()` now merges the single key in and keeps every
  other setting; a file that already names a *different* driver is reported and
  left alone, because overriding a deliberate choice unattended is worse than
  the bug being guarded against; a file that cannot be parsed is never written
  over, since a half-written `daemon.json` stops docker from starting at all.

### Added

- **`verify_overlay2_active()`** — "we wrote the file" is not "it is in effect".
  A pin that lands after the first daemon start, a typo, or a hand-edit never
  followed by a restart all leave it inert, and the host looks healthy right up
  to the first large build.
- **`verify_docker_can_build()`** — builds a two-line image and runs it. A
  Docker ≥29 host can build, tag and report success for an image with no
  filesystem at all; every other check in this script passes on such a host, and
  the fault surfaces days later as an Odoo container restart-looping on
  `exec /app/bin/boot: no such file or directory`. Sixty seconds here against an
  afternoon there. Never fatal — an unreachable registry is not a broken daemon,
  and the message says so. `DOCKER_SMOKE_TEST=0` switches it off. It also runs
  in the "Docker already present" branch, which is what `--harden` takes on an
  existing server — precisely where a daemon has had time to start doing this.
- **`tests/test_bootstrap.py`** — the script had no tests at all. `main "$@"` is
  now behind `BOOTSTRAP_NO_MAIN`, so the suite can source the file and exercise
  the merge against a temp file instead of provisioning the machine it runs on.

## `dpi` Now Says How Old an Image Is (14.08.2026)

*scripts/docker_table.py v1.1.0 · fish/functions/linux/dpi.fish (new) ·
fish/conf.d/32-aliases-docker.fish v1.3.0*

`dpi` was `docker images`, and Docker 29 answers that with DISK USAGE, CONTENT
SIZE and EXTRA — and no age at all, which is the one question actually asked of
an image list on a server.

### Added

- **An AGE column**, in the same renderer as `dps`/`dpsall` rather than a second
  half-built one. Ages are shortened the way the port column is (`4 months ago`
  → `4mo`) and turn amber past 90 days, because a base image that has not moved
  in a quarter has missed several security updates.
- **Dangling images are greyed out** and counted separately in the summary line:
  `4 images · 1 older than 90 days · 1 dangling`.
- Wording the age parser does not recognise is passed through unchanged and
  counts as zero days. A row coloured on a guessed number is worse than an
  uncoloured one.

### Changed

- `dpi` is a **function** now, not an alias — an alias would shadow the
  function fish has already autoloaded. Like `dps`, it falls back to
  `docker images` + `awk` (header held back, rows sorted) on a server where
  `ups` has not run yet.

## A Build Reported Success and Shipped an Image With No Filesystem (14.08.2026)

*scripts/update_docker_odoo.py v5.13.0*

On a customer server a `doup` finished with `build image odoo/staging ... ok (2s)` and left
the instance in a restart loop:

```
exec /app/bin/boot: no such file or directory
```

The Dockerfile was fine. The image had no filesystem at all — not even
`/bin/sh`. Docker ≥29 can export a hollow image from the build cache
(moby/moby#52431, open): every step reports `CACHED`, the export takes 0.0s, the
image carries a plausible size, and every file is missing at runtime. Same
server, same fault as 16.07.2026.

### Added

- **`verify_built_image()` runs after every build**, before the update step. It
  reads the image's own entrypoint and probes it with
  `docker run --rm --entrypoint /bin/sh <image> -c "test -x <entrypoint>"`,
  which catches both shapes of the fault: a hollow image has no shell and
  `docker run` refuses outright, an image that merely lost its last `COPY` has a
  shell and fails the test. Three seconds per run.
- **The failure message carries the way out** — `docker builder prune -af`,
  rebuild, and `dmesg -T | grep -i overlayfs` if it recurs — because the error
  that surfaces without it points at the wrong file and costs an hour.
- **An image without an absolute entrypoint is not condemned.** An installation
  may drive its container through `CMD` alone; failing that build would be a
  worse failure than the one being guarded against.
- **`--no-cache`** on `doup`, so the fix for a poisoned build cache does not
  require typing `docker build` by hand in the build folder.

### Fixed

- Nothing here can roll back: the previous image is removed *before* the build
  (`docker rmi {image}:latest`), together with the container. That is why a
  hollow build is an outage rather than an inconvenience, and why the check has
  to speak at the moment it happens.

## The Command Overview Never Appeared on a Customer Server (14.08.2026)

*fish/conf.d/50-prompt.fish v1.2.0*

`fastfetch` printed, the panel below it did not. The two hang on different
conditions, and the second one was wrong for the way these servers are actually
used.

### Fixed

- **`status is-login` is not the boundary it looked like.** Operators reach root
  with `sudo su`, and `su` without `-` starts an interactive shell that is *not*
  a login shell — so the test was false on every one of those sessions and the
  panel was skipped in silence. Measured on the affected server: `is-login` no,
  `is-interactive` yes, function present, configuration current.
- **The gate is now an exported marker, `OWNERP_HELP_SHOWN`.** It keeps what the
  login test was for — a tmux session with six panes must not print fifteen
  lines six times — because everything started from that shell inherits it. A
  fresh ssh session starts without it, and so does `sudo`, which resets the
  environment: arriving as root is a new session and gets the panel.
- The marker must stay `set -gx`. A `set -g` would not reach a child shell, and
  every pane would print the panel again — pinned by a test, as is the absence
  of `status is-login` from the executable lines.

## The Documentation Still Sent Operators to `tui` (14.08.2026)

*ReadMe.md · docs/INSTALLATION_GUIDE.md · docs/usage/04-updates.md ·
docs/usage/05-backup-restore.md · docs/usage/09-reference.md*

`ownerp_tui.py` was withdrawn on 13.08.2026 and removed from every server by
`RETIRED_SCRIPTS`. The operating documentation kept advertising it in fourteen
places, including a step-by-step section with commands to type. `tests/test_fish_help.py`
guards the login panel against exactly this kind of rot; nothing guards prose.

### Fixed

- **Fourteen references to a command that no longer exists**, across both language
  versions: the component list, the alias tables, the "TUI mode" section of the
  update guide, the script reference table, and the two documentation indexes. The
  update guide now documents what actually replaces it — `-s`, `--type` and
  `--comment` on `doup`, which is what the screen was a front end for — and says
  plainly that the screen is gone and where the overview lives now.

### Changed

- **`konsole`, `dostat` and `docron` are documented at all.** They have been the
  central tools since 13.08.2026 and appeared in `ReadMe.md` exactly zero times,
  while a withdrawn curses screen had its own paragraph. `dps`/`dpsall` and
  `cleandlog` describe what they now do rather than what they used to, including
  `cleandlog --dry-run`.

## One Word Made Every Console Start Fail (14.08.2026)

*getScripts.py v9.20.1 · scripts/ownerp_console.py v1.1.2*

`ups` reported `✓ console (konsole): ok — textual>=8,<9, pyyaml>=6`, and thirty
seconds later `konsole` on the same machine answered that Textual could not be
fetched. Both were telling the truth.

### Fixed

- **`uv run --with textual sys.executable` cannot see what uv just installed.**
  The re-exec handed uv an absolute path to the system interpreter. uv builds the
  environment correctly and then starts something that is not its Python: a
  virtualenv takes effect through its own binary, not through `PATH`. Writing
  `python3` instead lets uv resolve the interpreter inside the environment it just
  built. Reproduced in one line, off the affected server entirely:

      uv run --with 'textual>=8,<9' python3       -c 'import textual'   # ok
      uv run --with 'textual>=8,<9' /usr/bin/python3 -c 'import textual'   # fails

- **The warm-up rebuilt the console's command instead of running it**, and that is
  why nothing caught the above. Two spellings of the same intention, one in
  getScripts.py and one in the console, differing in exactly that word — the
  warm-up tested the spelling that worked while the console used the other. The
  command now has one builder (`uv_command()`), and `ups` no longer approximates
  anything: it runs `ownerp_console.py --check`, which *is* the console starting
  and confirming its own import. A check that does not exercise the real path
  proves nothing about it, however carefully it is written.

- **The message printed twice.** Parent and child are the same script, and both
  explained the same failure. The child's exit code says "already reported"; the
  parent stays quiet.

## The Console Was Never Installed (14.08.2026)

*getScripts.py v9.20.0 · scripts/ownerp_console.py v1.1.1 ·
scripts/ownerp_migrate.py v1.4.0*

`konsole` answered "The console needs Textual, and it is not available" on a server
that had been updated many times. Everything built for it was unreachable, and the
update that was supposed to install it reported success.

### Fixed

- **The warm-up verified nothing.** `warm_console_cache()` ran

      uv run --with textual --with pyyaml python3 -c pass

  which proves an environment can be built and never imports a single thing the
  console needs. A check that cannot fail is not a check. It now imports what the
  console imports — `textual` and `yaml`, the latter under its module name rather
  than its distribution name.

- **Every failure was a logger call.** Under the lean output policy those go to
  `~/getscripts.log`, so an operator watching `ups` scroll past saw a clean update
  and met the missing library days later, in a different context, with no reason to
  connect the two. The outcome is an entry in the install report now — the part that
  is actually read — and a failure names what it means: `konsole` will not start,
  `dostat` and `wiz` still work.

- **A missing uv was skipped in silence**, with `install_uv()` sitting in the same
  file. uv is a prerequisite of this project, not an optional extra; it is installed
  and the result recorded.

- **The console's own message pointed at `pip install --user`.** That is wrong twice
  over: Debian 12 and later refuse it outright (externally-managed-environment), and
  nothing else on an ownERP server arrives by hand. It names `ups`, and it separates
  the two causes — a missing uv, which an update fixes, from an unreachable PyPI,
  which nothing the operator types here will fix. A non-zero exit from `uv run`
  falls through to that message instead of exiting on uv's error alone.

### Changed

- **`ups` no longer says "Nothing to migrate" on every run.** `print_results()`
  already stayed silent when there was nothing to convert; `main()` printed two
  lines underneath it anyway. It runs from every update, so a server whose CSVs were
  converted long ago — or never existed — was told forever, which is how a block
  stops being read on the one server where it matters. `--quiet` (used by `ups`)
  suppresses only the empty case; a real conversion still prints in full, and typed
  by hand the answer is still there.

## The Console Gets a Menu and a Form (14.08.2026)

*scripts/ownerp_console.py v1.1.0 · scripts/ownerp_wizard.py v1.2.0*

The console could already edit a configuration. It did it by asking which field, then
asking for the value — the prompt wizard's logic wearing a nicer coat, and an operator
told us plainly that changing the YAML by hand was faster.

### Added

- **Select a row, get a menu.** ctop's shape: a small box at the top left, over the
  table it acts on, one letter per action. It is placed there rather than centred so
  the row it belongs to stays visible. What each tab offers is data (`ACTIONS`), and
  the System tab offers nothing — readiness findings are facts, not settings.

- **`[e]` opens the whole entry as a form.** Every field at once, booleans as a switch
  instead of a box you type `true` into, and the focused field's help at the bottom.
  The prompt wizard printed that help per question; a form that dropped it would be
  prettier and less informative.

- **`ownerp_wizard.set_fields()` — a whole form in one write.** This is what makes the
  form permissible at all. The two modals existed because a form that writes field by
  field can half-apply: reject the third of five changes and the entry is left in a
  state nobody asked for, with a `.bak-*` per keystroke-session. `set_fields()`
  validates the whole set once and replaces the file once. `set_field()` is now that
  call with one entry in the dict, so both paths cannot drift apart.

  The order inside it is the substance rather than tidiness. A recorded line number
  describes the file as it was *read*: replacing a line keeps every other number
  valid, while inserting one shifts everything below it. Fields that already have a
  line are patched first, and only then are absent ones appended, each recomputing the
  entry's end against the lines as they now stand. The regression test uses **two**
  absent fields — with one, the wrong order passes just as well.

- **New entries are suggested in two passes.** A sequential prompt knows the container
  name by the time it reaches the build folder; a form showing every field at once does
  not. So whatever can be known up front is filled in at open time, and whatever the
  operator left blank is suggested once the name exists — which is what turns an empty
  build folder into `$HOME/docker-builds/<name>/`, exactly as the prompt does.

### Fixed

- **The action menu rendered without its keys.** `[e]` is valid Rich markup for a style
  tag, so a Textual `Label` renders it as nothing at all: every line lost the letter
  that reaches it, which is the entire point of the menu. Forty-five green tests said
  nothing, because they asserted on the `ACTIONS` constant instead of on the screen.
  Found by looking at a rendered screenshot. `markup=False`, and the test now reads
  what is displayed.

- **A menu label ran past the box.** "database only, no filest" is not a shorter way of
  saying the same thing — it is a different sentence, and the menu clips rather than
  wraps. Labels are held under `MENU_LABEL_WIDTH` by a test.

### Unchanged on purpose

- **The console still starts nothing.** "Run backup now" is deliberately not in any
  menu. Having no process supervision, no cancel path and no log pane is what a tool
  that starts nothing may do; a twenty-minute backup behind a keystroke would need all
  three.

- **`wizup`/`wizbk` stay**, because a terminal that cannot run Textual still needs
  them. They now say so in their first line: the console edits the same file as a form,
  and this prompt is the fallback.

## `dps` Puts Its Header Back on Top (14.08.2026)

*scripts/docker_table.py v1.0.0 (new) · getScripts.py v9.19.0 ·
fish/conf.d/32-aliases-docker.fish v1.2.0 ·
fish/conf.d/30-aliases-system.linux.fish v1.1.0 ·
fish/functions/linux/ownerp-help.fish v1.5.0 · dps/dpsall/cleandlog (new functions)*

### Added

- **Containers as a table.** `dps` and `dpsall` are rendered by a new
  `docker_table.py`: a framed table, colour by state, and a count of what is running
  underneath it. They are fish **functions** now — an alias in conf.d would shadow the
  function, so nothing may reintroduce one under either name.

- **Ports are shortened, but never quietly.** `127.0.0.1:11600->8069/tcp` becomes
  `11600→8069` because loopback is the norm on these hosts. Every other bind keeps a
  visible, coloured marker — `*:8080→80` for a wildcard, the literal address for a
  specific one. A shortened port must never hide that a port is reachable from
  outside. A dual-stack publish, which Docker prints twice, is listed once.

- **It degrades instead of failing.** No colour off a terminal, ASCII box characters
  when the output encoding cannot carry the frame, no truncation into a pipe (a pipe
  has no width, and truncating for a guessed one throws away information nobody asked
  to lose). Docker's own error text and exit code are passed through — never a
  traceback. `__ownerp_docker_ps` falls back to `docker ps` + `awk` where the renderer
  is not installed yet, because `dps` gets typed on servers where `ups` has not run.

### Fixed

- **The column titles arrived at the bottom of every listing.** Both aliases piped
  `docker ps --format table` into `sort`, which sorted the header line along with the
  containers — and under a UTF-8 locale `NAMES` collates after `ivy-odoo`. Sorting
  the rows without the header is the whole reason the renderer exists; the frame and
  the colours are what it does afterwards.

- **`cleandlog` could never truncate a single log.** It was

      sudo sh -c "cat /dev/null > /var/lib/docker/containers/*/*-json.log"

  A redirect takes exactly one target while a glob yields many, so at best one file was
  emptied and the rest were handed to `cat` as arguments. Where the pattern matched
  nothing — a relocated data-root, or the `local` log driver, whose files are not named
  `*-json.log` — the shell answered "Directory nonexistent" and trimmed nothing at all.
  It is a function now: it reads the data-root from `docker info`, finds both drivers'
  files, truncates them with `find -exec` and reports how much it freed. `--dry-run`
  says what it would do. It truncates and never deletes — the file belongs to the
  daemon, and unlinking it under a running container leaves a writer holding a handle
  to nothing.

### Changed

- **The login panel lists `dpi`, `dkvol` and `ct`**, and no longer advertises
  `odoodev`: that CLI is workstation tooling, and this panel is what an operator needs
  on a server.

## The TUI Is Withdrawn (13.08.2026)

*scripts/ownerp_tui.py removed · getScripts.py v9.18.0 ·
scripts/ownerp_cron.py v1.0.2 · fish/functions/linux/doup.fish v2.0.0 ·
fish/conf.d/33-aliases-backup.fish v2.0.0 ·
fish/functions/linux/ownerp-help.fish v1.4.0 · cleanup_legacy.txt v1.1.0*

### Removed

- **`ownerp_tui.py` and its `tui` alias.** `konsole` replaces it for the full-screen
  version and `dostat` for the text one. The `.ownerp_tui_default` marker and the branch
  in `doup` go with it — `doup` is a plain call to the runner again.

### Fixed

- **Withdrawing a delivered script did not reach existing servers.** Taking a name off
  `copy_scripts()` stops it being delivered; it does not remove the copy already sitting in
  `$HOME`. `cleanup_legacy.txt` does not close that gap either — it runs **only on a fresh
  Fish installation**, so on every server that already had Fish, `ownerp_tui.py` would have
  outlived its replacement indefinitely, with an alias that may still point at it.

  `RETIRED_SCRIPTS` in getScripts.py removes withdrawn scripts on **every** pass, and logs
  what replaced each one. Strictly limited to files this project delivered: a customer's own
  file must never appear there. That distinction is the whole lesson of the CSV loss — a
  deletion list that named the customer's configuration destroyed it during the upgrade
  meant to convert it.

- **`restore-zip.sh` was delivered and then deleted by the same run.** It appeared on the
  `copy_scripts()` list *and* in `cleanup_legacy.txt`, and the cleanup runs afterwards — so
  every fresh Fish installation set the server up and removed its restore tool again. Found
  while adding the entry above, and it is the same shape as the CSV loss: a list that
  deletes what the same run just produced. It is off the cleanup list, and
  `tests/test_delivered_scripts.py` now fails if any delivered script is ever listed there
  again.

## The ownERP Console (13.08.2026)

*scripts/ownerp_console.py v1.0.0 (new) · getScripts.py v9.17.0 ·
fish/conf.d/33-aliases-backup.fish v1.7.0 ·
fish/functions/linux/ownerp-help.fish v1.3.0*

Stage 3, the last one. `konsole` starts it.

### Added

- **A full-screen console** with five tabs — overview tiles, instances, backup, maintenance,
  system — mouse support, sortable tables and real input fields. Selecting a row opens the
  entry's fields; selecting a field edits it. Cron jobs can be switched off and rescheduled.

- **It owns no data and no write path.** Every fact comes from `ownerp_state.py`, every
  configuration change from `ownerp_wizard.py`, every cron change from `ownerp_cron.py` —
  which already back up, validate and refuse on regression. The test suite fails if a
  write call appears in the console itself.

- **It starts nothing.** No updates, no backups, no container operations. That boundary is
  the design: a tool that starts nothing long-running needs no process supervision, no
  cancel path, no log pane and no partial-failure recovery. Every action finishes in well
  under a second or fails with a message. `doup` and `dobk` stay what they are.

- **Never the only route to anything.** `dostat`, `wiz`, `docron` and `doval` do everything
  the console does, without Textual — which is what makes it safe to depend on a library
  for the comfortable version. If Textual is missing, the console re-executes itself
  through `uv run --with` once; if that fails too, it names those four commands and stops.

- **`getScripts.py` warms the console's uv cache** at install time, so the first start does
  not wait on the network at the moment somebody wants to look at a misbehaving server.
  Never fatal — a machine with no network keeps working, and the console says so itself.
  The specs are parsed out of `ownerp_console.py` rather than duplicated: a warm-up for the
  wrong version looks exactly like a successful one.

### Fixed before it shipped

- **`uv run --with` builds an isolated environment.** The re-executed console found no
  PyYAML and reported *every* section as unknown — which looks precisely like a broken
  server, the worst way for a status tool to be wrong. PyYAML is now declared alongside
  Textual, and a test reads the source to keep both in the list and both passed to uv.
  This only surfaced in a live run; no unit test would have caught it.

### Not done, deliberately

- **`ownerp_tui.py` still ships.** The design has it removed, and that is right — but only
  after the console has run on a real server. Until then the TUI is the fallback for a
  problem this machine could not show. `tui` is unchanged.

### A note on running the tests

The console's 17 interface tests need Textual and skip without it. The full suite:

```bash
uv run --with 'textual>=8,<9' --with pyyaml python3 -m unittest $(ls tests/test_*.py | sed 's|/|.|; s|\.py$||')
```

The eight that always run are the ones that catch what reaches a customer: the dependency
list, the write-path ownership, and the wording of the refusals.

## The Backup Configuration Gets an Editor (13.08.2026)

*scripts/ownerp_wizard.py v1.1.0 · fish/conf.d/33-aliases-backup.fish v1.6.0 ·
fish/functions/linux/ownerp-help.fish v1.2.0*

Stage 2 of the ownERP console design.

### Added

- **`container2backup.yaml` can be edited.** It had no editor at all — not in the wizard,
  not in the TUI, only `edbk` and mcedit. `wizbk` now adds a database or changes a field
  through the same validated write path the update configuration has always used:
  timestamped backup, temp file in the same directory, validation of that file,
  `os.replace()`. A rejected result leaves the original byte for byte.

  `safe_write()` picks the schema from the kind. Validating a backup configuration against
  the update schema would reject every field it has and accept none it lacks — the wrong
  one there is not a near miss but a tool that can never write that file.

- **The backup form suggests from `docker2update.yaml`.** A backup entry needs to know
  which Postgres container holds the database and which Odoo container holds the
  filestore — and both are already written down as `db_host` and `container_name`. Type
  `test_db` and the remaining three fields arrive filled in. Asking an operator to retype
  a pairing they have already recorded is asking them to introduce a typo into a backup.

  Two update entries naming one database suggests nothing rather than picking one: that is
  a configuration error the validator reports, and a guess in front of someone mid-way
  through fixing it is worse than a blank field.

- **A write API with no terminal in it** — `load_config()`, `add_entry()`, `set_field()`,
  each returning a `WriteResult`. This is what stage 3's console consumes, and the
  interactive wizard now runs on it too. One write path per file, exercised by both
  callers, so the one used less often cannot rot unnoticed. Duplicate names and the
  localhost bind address of a port are handled there rather than in the prompts, where the
  console would have had to repeat them.

### Changed

- The wizard asks which configuration to edit when started without a flag. Defaulting
  silently to the update file would keep the backup side invisible to anyone who does not
  read `--help` — and that is the side that had no editor until now.

- `render_container`, `containers_end`, `append_container` and `patch_field` are now thin
  update-shaped wrappers over generic equivalents. Same signatures, same behaviour, and the
  91 existing tests pass unchanged.

## The Whole Server on One Page (13.08.2026)

*scripts/ownerp_state.py v1.0.0 (new) · getScripts.py v9.16.0 ·
fish/conf.d/33-aliases-backup.fish v1.5.0 ·
fish/functions/linux/ownerp-help.fish v1.1.0*

Stage 1 of the ownERP console design.

### Added

- **`dostat`** — instances, backup ages, maintenance jobs and the readiness checks in one
  page of text. Every fact was already on the machine, spread across five tools with five
  output formats; nothing put it together. Exit code `0` clean / `1` needs attention /
  `2` broken, so a cron job can act on it without parsing anything, and `--json` for
  anything that would otherwise parse the text.

  The module carries no interface import at all. Stage 3 puts a Textual console on top of
  the same collectors — a data layer that knew about its interface could neither be tested
  without it nor produce `dostat`.

- **A status tool has to work on a broken server**, because that is where it is read. Every
  source is optional: Docker down, PyYAML absent, a YAML that does not parse, `/etc`
  unreadable — each costs exactly one section, states its reason in a sentence, and leaves
  the other three standing.

  One distinction is load-bearing and cost a test to get right: **"not asked" is not
  "down"**. Skipping the Docker query left an empty status string, which read as a stopped
  container — the report would have announced every instance as down on a machine where
  nobody had looked. Container state is now genuinely three-valued.

- **`ownerp_state.py` never writes.** It opens files for reading, runs `docker ps`, and
  calls the read-only entry points of its siblings. Configuration changes stay with
  `ownerp_wizard.py`, cron changes with `ownerp_cron.py` — one write path per file, and
  this is not one. `tests/test_ownerp_state.py` fails the suite if a write call or a UI
  import ever appears in it.

- **The readiness checks are not reimplemented.** `collect_health()` calls
  `server-readiness.py` through its own `run_checks()`; a second opinion that drifted from
  the first would be worse than none.

### Changed

- The design places the collector in `lib/`, which turned out to be wrong: `copy_scripts()`
  delivers flat files to `$HOME` and has never delivered `scripts/lib/`, so a collector
  there would not exist on any server. It ships as `ownerp_state.py` beside its siblings
  instead — the pattern `ownerp_cron.py` and `ownerp_validate.py` already prove out.

- `dostat` heads the login panel. It is what an operator wants first after logging in.

## A Backup Header That Talks About Backups (13.08.2026)

*scripts/ownerp_migrate.py v1.3.0 ·
docs/superpowers/specs/2026-08-13-ownerp-console-design.md (new)*

### Fixed

- **The reconstructed `container2backup.yaml` opened with the update program's questions.**
  `reconstruct_from_docker()` collected one flat list of review points and handed the same list
  to both renderers, so a backup configuration was topped with notes about `type`, `delay_time`,
  `translate`, `odoo_version`, port 8072 and the build folder — six things a backup configuration
  does not have. The update file meanwhile carried `retention_days`, which only the backup one
  has. On the ucore stack both files listed the same seven points; they now list three and two,
  with no overlap.

  Each point now declares which file it concerns at the moment it is raised (`update`, `backup`
  or `both`) and `_provenance()` filters on it. Collection is unchanged — only delivery. The
  per-file count changed with it: a header stating seven points while listing three sends the
  reader hunting for four that were never printed.

- **An instance whose database could not be identified was left out of the backup configuration
  silently.** A backup entry needs a database name, and without one no row was written — but
  nothing said so. The generated file looked complete while one production database was not
  backed up at all. That is worse than any header defect: a missing update entry means nobody
  updates the instance, a missing backup entry means nobody notices until a restore is needed.
  Every instance that does not make it into the file is now named in the backup header and in
  the `--dry-run` output, in those words.

### Added

- **`docs/superpowers/specs/2026-08-13-ownerp-console-design.md`** — the design for the ownERP
  console that replaces `ownerp_tui.py`. The TUI was built as a front end for `doup` and answers
  a question operators do not ask; what they need is server state and a way to change
  configuration without hand-editing YAML. The console shows state and edits configuration, and
  deliberately starts nothing: no updates, no backups, no container operations. Four stages, each
  leaving something usable behind — this release is stage 0. The superseded design is marked as
  such rather than deleted.

## Getting the Deleted Configuration Back, and a Login That Says What to Type (13.08.2026)

*scripts/ownerp_migrate.py v1.1.0 · scripts/server-readiness.py v1.4.1 ·
fish/functions/linux/ownerp-help.fish v1.0.1 (new) · fish/conf.d/50-prompt.fish v1.1.0 ·
fish/conf.d/30-aliases-system.fish v1.1.0*

### Fixed

- **`docron` and `ownerp_migrate.py` arrived on the server unexecutable.** Both were committed
  `100644`, so the alias died with `exists but is not an executable file` — on the customer's
  terminal, at the moment the reconstruction was needed. `odoo_build_cache.py` had the same mode
  and only got away with it because cron invokes it through `/usr/bin/python3`.

  Correcting the committed mode is **not** sufficient, and assuming it was cost a round trip:
  `cp` takes the source's mode only when it *creates* the target. Onto a file that already exists
  it truncates and writes, leaving the old mode untouched — so a script that once landed as `0644`
  would have stayed `0644` on that server forever. The fix is in `copy_scripts()`, which now sets
  the execute bit on any delivered file starting with `#!`: a shebang is the file declaring it is
  meant to be run, a property of the content rather than of whoever last touched the permissions.
  Data files delivered by the same loop (`myodoo-maintenance.cron`, `.logrotate`) have none and
  keep their mode. The three committed modes are corrected as well, for fresh installs, and
  `tests/test_delivered_scripts.py` fails the suite if a shebang script is ever committed without
  the bit again.

  **On a server already updated past this point:** the repair ships *inside* getScripts.py, and
  `ups` runs the copy in `$HOME` that was loaded before the pull — so it lands one run late. Either
  run `ups` a second time, or:
  `chmod +x /root/ownerp_cron.py /root/ownerp_migrate.py /root/odoo_build_cache.py`

- **`--from-docker --dry-run` reported the number of review points while withholding the points.**
  The REVIEW block lives in the generated file's header, and a dry run writes no file — so the one
  moment an operator is deciding whether to run it for real was the one moment the reasons were
  invisible. The review list is printed to the console now, in both modes.

### Added

- **`ownerp_migrate.py --from-docker` reconstructs both configs from the running containers.**
  For the servers whose CSVs were deleted before the previous release existed. The configuration
  is off the disk but not off the machine: `docker inspect` still knows the ports, the image, the
  network, the volumes and — because the Odoo images take them that way — the database
  credentials.

  Twelve of the fourteen `docker2update.csv` columns come back exactly: `container_name`,
  `database_name` (via `psql -l` in the paired Postgres container), `port`, `longpolling_port`,
  `docker_image_name`, `db_user`, `db_password`, `db_host`, `volume` (network + binds),
  `odoo_version`, `dockerfile_path`. The backup config gets the database, its SQL container and
  its data container from the same pairing.

  What cannot come back is **named rather than guessed**. `type` (M/F/N), `delay_time`,
  `translate` and `retention_days` were operator choices stored nowhere on the machine;
  documented defaults are used and a `REVIEW BEFORE USE` block at the top of each generated file
  lists every one of them, plus anything that had to be left as `REVIEW_ME` — an unpublished
  port, an unreadable password, several databases behind one container. A guess that looks like
  a fact would quietly update the wrong database.

  Same install path as the CSV conversion, so the same refusals: never overwrites an existing
  YAML, never installs what does not validate, mode `0600`. **Opt-in only — it never runs from
  `ups`.** `server-readiness.py` now points at it when the backup config is missing and Docker is
  present, because on such a machine that is far more likely to be the deleted CSV than a server
  nobody ever configured.

- **A command overview at login.** `fastfetch` keeps running on every interactive shell; the new
  panel prints once per *login* shell — an ssh session gets it, a new tmux window does not — and
  `help` shows it again on demand. It names the dozen commands that matter: `doup`, `tui`, `wiz`,
  `dobk`, `edbk`, `doval`, `docron`, `ups`, `ngxset`, `dps` and friends.

  Curated by hand rather than generated: a listing of all ninety aliases is forty lines nobody
  reads. Curation rots, so `tests/test_fish_help.py` checks that every command the panel
  advertises still exists as an alias or function — a renamed alias fails the suite instead of
  sending an operator to type something that is gone.

## The Upgrade Deleted the Configuration It Was Supposed to Convert (13.08.2026)

*scripts/ownerp_migrate.py v1.0.0 (new) · cleanup_legacy.txt · getScripts.py v9.15.0 ·
scripts/ownerp_cron.py v1.0.1*

### Fixed

- **`cleanup_legacy.txt` listed the customer's configuration for deletion.** The four legacy
  CSV files — `container2backup.csv`, `container2backup_path.csv`, `docker2update.csv`,
  `rsync_targets.csv` — were on the cleanup list, and `cleanup_legacy_files()` removes what that
  list names on a fresh Fish installation. That is precisely the run which lifts an old server
  onto the new stack. The configuration was therefore destroyed by the upgrade that needed to read
  it, and the first sign was a readiness report saying `container2backup.yaml not found`, with no
  CSV left to convert. Every affected customer had to rebuild their backup and update
  configuration by hand.

  The four files are off that list. `ownerp_migrate.py` owns them now — one file, one owner, and
  this owner archives instead of deleting.

- **The cron overview showed a schedule nobody could act on.** `ups` prints the table in `--brief`
  mode, which suppressed the editing hint — so the only place most operators ever see the schedule
  was the one place that did not say how to change it. A schedule you cannot act on is a schedule
  you edit by hand in `mcedit`, which is exactly the unvalidated write `ownerp_cron.py` exists to
  replace. Both modes carry the hint now.

### Added

- **`ownerp_migrate.py` (new): the CSV to YAML migration happens by itself.** It runs from every
  `ups`, before the legacy cleanup, and stays completely silent once there is nothing left to
  convert.

  | legacy file | becomes |
  |---|---|
  | `container2backup.csv` | `databases:` in `container2backup.yaml` |
  | `container2backup_path.csv` | `defaults.backup_path` |
  | `rsync_targets.csv` | `rsync.commands` |
  | `docker2update.csv` | `containers:` in `docker2update.yaml` |

  What it refuses to do is the substance:
  - **Never overwrites an existing YAML.** A server that already has one is already migrated, or
    was configured by hand; either way the CSV is not the authority. The conversion is written
    beside it as `<name>.yaml.from-csv` and the CSV stays put for comparison.
  - **Never installs a config that does not validate.** `ownerp_validate.py` runs against the
    generated file first, with the right schema flag per config. Errors block installation and
    keep the file as `.from-csv`; warnings never block, because a build folder that does not exist
    yet is a finding, not a reason to withhold the whole configuration.
  - **Never deletes.** Consumed CSVs move to `$HOME/legacy-csv/<timestamp>/`, created `0700`
    because `docker2update.csv` holds database passwords in clear text. The generated YAML is
    written `0600` for the same reason.

  A row commented out in the CSV meant "switched off", and it still does: in `docker2update.yaml`
  it becomes `active: false`; `container2backup.yaml` has no such key, so those rows are emitted
  as a commented-out block. Dropping them would lose configuration, and activating them would
  silently start backing up a database somebody deliberately turned off.

  Two details the conversion adds rather than copies, both flagged in the generated file: the
  `services:` block (nginx, letsencrypt, docker-builds — the CSV format had no equivalent) and
  `db_password_via_env: true`, the current runner's secure default, because an argv password is
  visible to every local user through `ps aux`.

## One Customer's DNS Edit Took Ten Sites Down, and Nothing Saw It Coming (13.08.2026)

*scripts/nginx-cert-guard.py v1.2.0 · scripts/server-readiness.py v1.4.0 ·
scripts/ownerp_cron.py v1.0.0 (new) · scripts/ownerp_tui.py v1.2.0 ·
getScripts.py v9.14.0 · fish/conf.d/33-aliases-backup.fish v1.4.0*

### Fixed

- **A guard built for exactly this scenario watched it happen and said nothing.**
  A customer moved the A record of `other-customer.example` to another provider. Ten vhosts
  on the host still carried the pre-1.11.0 form `listen <hostname>:443`; nginx resolves
  a listen hostname at config-parse time, got the new owner's IP, and refused to start
  with `bind() to 198.51.100.20:443 failed (99: Cannot assign requested address)`. Every
  site on the machine went down over one DNS edit somebody else made.

  `nginx-cert-guard.py` was supposed to catch this. It checked whether a listen hostname
  **resolved** — and this one resolved perfectly, just not to us. IP literals were skipped
  outright, on the reasoning that "those always resolve"; they do, and it was never the
  property that mattered. `unbindable_listen_target()` replaces the resolvability test with
  a bindability test: every listen target, hostname or literal, must be an address this
  machine actually holds. When `ip addr` cannot be read the check is skipped rather than
  failed, because "unknown" must never be rendered as "nothing is bindable".

- **The proactive check treated a total outage as a customer slowly drifting away.**
  `--check` confirmed a departed domain over `GUARD_FAIL_THRESHOLD` (3) runs before acting
  — right for a domain that merely appears in `server_name`, wrong for one in a `listen`
  directive, where every day of confirmation is a day the whole host is one reload from
  darkness. Listen-bound domains now act on the first failing run; everything else keeps
  the confirmation counter.

- **The mass-failure guard counted instead of measuring scope.** Both `--reconcile` and
  `--check` escalated only above `GUARD_MAX_DISABLE` (5), so a three-vhost server whose own
  IP had changed would slip under the limit and be emptied one file at a time. "All of them"
  is now a mass failure regardless of the count, and when every candidate shares one cause
  the alert names that cause instead of listing the same sentence ten times.

### Added

- **`server-readiness.py` checks that every `listen` target is bindable** (`nginx listen
  targets`). This is the check that would have reported the outage days before the deploy
  hit it. It imports the guard rather than re-implementing the rule — two copies of
  "what can nginx bind" would disagree exactly when it counts — and reports SKIP with a
  pointer to `ups` when the guard is absent or predates v1.2.0.

- **`ownerp_cron.py` (new): the maintenance cron is visible and editable.** The jobs an
  ownERP server depends on — backup, cert renewal, DNS guard, log cleanup — were invisible
  unless somebody opened `/etc/cron.d/myodoo-maintenance`, and a job never installed looked
  exactly like a job running nightly.
  - `ups` now prints the schedule after the install summary: job, when it runs, when it
    last ran. Read-only and non-interactive, because `ups` also runs unattended.
  - `tui` key `t` reschedules jobs and switches them on and off. Same write discipline as
    `ownerp_wizard.py`: timestamped backup → temp file in the same directory → re-parse and
    validate → `os.replace()`, with mode 0644 set before the rename (cron silently ignores
    a group-writable `cron.d` file). Only the named job's line is rewritten; a regression
    check refuses the write if anything else moved, and the template's column alignment on
    untouched lines survives.
  - Range validation is strict on purpose: cron accepts `0 25 * * *` at write time and then
    simply never fires it.
  - A job switched off keeps its line behind `#OWNERP-DISABLED#` rather than being deleted,
    so the schedule is there for whoever switches it back on.
  - An edit stamps the file, and `server-readiness.py` reads that stamp — a deliberate
    schedule change reports as "customised locally" instead of nagging as drift forever.
    Re-running `setup-maintenance-cron.sh` still restores the repository schedule.
  - New alias `docron` for the report on its own.

**Companion release:** `nginx-set-conf` v1.18.0 stops blaming the base configs for
environmental faults. Its pre-flight had been aborting the very redeploy that rewrites
hostname-bound listens into IP-bound ones — the repair for this outage.

## A PostgreSQL Healthcheck That Stops Writing FATAL Every Ten Seconds (12.08.2026)

*scripts/pg-local-deploy.sh v1.2.2 · semaphore playbooks/odoo/pg/pb_pg_docker_start.yaml*

### Fixed
- **Every deployed PostgreSQL container logged `FATAL: database "ownerp" does not
  exist` every ten seconds, forever.** The generated healthcheck ran
  `pg_isready -U <user>` without `-d`. libpq then falls back to the database named
  after the connecting user, so a cluster created with `POSTGRES_DB=postgres`
  rejected every single check — while the check itself kept reporting healthy,
  because `PQping` counts a FATAL reply as "server is up and accepting
  connections".

  Nothing was broken, which is exactly the problem: the container was fine, the
  database was fine, and the log of a production database filled with FATAL lines
  that bury the errors worth reading. On a customer server the noise arrives
  wrapped in a `docker logs` excerpt that looks like a database outage.

  Fixed in all four places the call appears: the Compose healthcheck, the
  `docker run` fallback's `--health-cmd`, and both `pg_isready` wait loops. The
  same two calls in the Ansible playbook the script mirrors were pulled along —
  that playbook sets no healthcheck, so its noise was limited to deploy time, but
  the two deployment paths have to stay comparable line by line.

  The check targets `postgres`, not the configured `$pg_db`: the maintenance
  database exists after every initdb, whereas `$pg_db` is never created on a
  re-deploy over existing PGDATA (`POSTGRES_DB` only takes effect during initdb)
  — which would have reproduced the same failure under a different name.

  **Existing containers keep the old check.** A healthcheck is frozen into the
  container configuration when it is created, and `docker container update` cannot
  change it; it knows only resource limits. Correct the `pg_isready` line in
  `{base}/{name}-deploy/docker-compose.yml` and run `docker compose -f … up -d`,
  or re-run the script — either way the container is recreated, and PGDATA lives
  on the host and is untouched.

## The v19 Container Resolves Visitor Countries Again (12.08.2026)

*v19-odoo/bin/boot v2.5.0*

### Fixed
- **The visitor country stayed "Unknown" in every Odoo 19 website statistic.**
  Odoo reads geolocation data through `geoip2`, which understands the MaxMind DB
  format (`.mmdb`) and nothing else. The base image installed the Debian package
  `geoip-database`, which ships the discontinued legacy format — in Trixie exactly
  `GeoIP.dat` and `GeoIPv6.dat`. GeoIP therefore looked installed in every
  container while Odoo found nothing at the path configured in `odoo.conf`, with
  no message above debug level to show for it.

  The base image `prepare-19` now carries `geoip-refresh` instead, and `boot`
  calls it in `start` before handing over to `odoo-bin`. The order matters: Odoo
  opens the database once during start-up and caches the reader, so a later
  refresh would not take effect until the next restart. It runs while we are
  still root, which the write to `/usr/share/GeoIP` needs.

  Databases come from DB-IP by default, which needs no account. Setting
  `GEOIPUPDATE_ACCOUNT_ID` and `GEOIPUPDATE_LICENSE_KEY` in the container
  environment switches to MaxMind GeoLite2 and its weekly instead of monthly
  refresh; there is no separate switch to remember. `odoo.conf` stays unchanged
  either way.

  Two prerequisites remain on the operator: `/usr/share/GeoIP` should be a
  persistent volume, or the database is downloaded again on every start, and
  `proxy_mode = True` has to be set, or Odoo only sees the reverse proxy's own
  address and finds no country regardless of the database.

  The call is guarded, so a container still built on an older base image starts
  exactly as before, and a failing refresh never keeps the server down — without
  a database Odoo simply leaves the country empty.

  Requires a base image built after this change; bump the `FROM` tag in
  `Dockerfiles/v19-odoo/Dockerfile` once the `prepare-19` pipeline has published it.

## A Guided Assistant for docker2update.yaml (12.08.2026)

*ownerp_wizard.py v1.0.0, ownerp_tui.py v1.1.0, getScripts.py v9.13.0*

### Added
- **`ownerp_wizard.py`**, started with `wiz`. Walks an operator through adding
  an Odoo instance to `docker2update.yaml`, and through changing a single
  field of an existing entry. It reads the configuration before it asks
  anything and proposes values from it — the next free host port (across
  **both** port fields of **every** entry, active or not), a `db_user` the
  existing entries agree on, the shared build-folder pattern with the new
  container name substituted, the shared image-name prefix. A suggestion sits
  in brackets and is taken with Enter.
  ```
  ownerp_wizard.py                    # menu: add an instance / change a field
  ownerp_wizard.py --update [PATH]    # default ~/docker2update.yaml
  ownerp_wizard.py --version
  ```
  This is the **only tool in the ownERP set that writes to a customer's
  configuration**, so the write path is the substance:

  1. the file is copied to `<path>.bak-<YYYYmmdd_HHMMSS>`,
  2. the new text is built in memory and written to `<path>.tmp-<pid>` **in the
     same directory**, so the later replacement is atomic,
  3. `ownerp_validate.py` runs against that temporary file,
  4. **any error → the temporary file and the backup are both removed and the
     original is left byte-identical**,
  5. **clean → `os.replace()`**, and the backup stays.

  Warnings do not block a write: a build folder that does not exist yet is the
  normal state for an instance being created. A backup is therefore kept only
  when the original was actually replaced — a backup of a file nobody changed
  is litter, and litter teaches operators to ignore `.bak-*` files.

  It **refuses** rather than guesses: without a terminal (naming `edup`),
  without `ownerp_validate.py` beside it (naming `ups`), and on a configuration
  that does not parse (pointing at `doval` for the line). A duplicate container
  or database name is rejected at the prompt, where the operator is still
  typing, rather than five prompts later at validation.

  It edits **scalars only** — `pre_build_files` and `proxy` are a list and a
  mapping, and a value spanning several lines has no single line to replace.
  It **never removes an entry**. `db_password` is never suggested, never
  echoed (`getpass`), and appears as `********` in every summary. Its one write
  outside the YAML is the empty build folder it offers to create; nothing is
  copied into it, because populating a build folder belongs to
  `odoo_build_cache.py`.
- **`ownerp_tui.py` v1.1.0**: the new key **`w`** leaves curses, runs the
  wizard, and **reloads the container list on return** — unlike `v`
  (validate), which only reads, the wizard may have added an entry, and a
  stale list would send the next Enter against a system that no longer looks
  that way. The wizard's exit code is deliberately not folded into the run's:
  a cancelled wizard is not a failed update.
- **`wiz` alias** and distribution via `getScripts.py` v9.13.0.

### Fixed
- **`ownerp_wizard.py`**: a `Ctrl-C` between the backup and the replacement
  left the `.bak-*` and `.tmp-*` behind. `KeyboardInterrupt` does not inherit
  from `Exception`, so the cleanup clause walked straight past it — an operator
  abort must leave no trace, and now does not.
- **`ownerp_wizard.py`**: `Ctrl-D` at a prompt ended in an `EOFError`
  traceback. Closing the input is an operator's decision, not a fault, and it
  now reads like one.

## One Validator for Both Configurations (11.08.2026)

*ownerp_validate.py v1.0.0, update_docker_odoo.py v5.12.0,
container2backup.py v4.8.0, getScripts.py v9.12.0*

### Added
- **`ownerp_validate.py`**, started with `doval`. Read-only validation of both
  `docker2update.yaml` and `container2backup.yaml` against their declared
  schemas — structure, required fields, types, enums, port form (`11000`,
  `"11000"`, `"127.0.0.1:11000"`, `"[::1]:11000"`), duplicate container/database
  names and duplicate host ports **among active entries only**, whether
  configured paths exist, and unknown keys with a suggestion from the closest
  known name. Findings name the file and the line number. A block with
  `active: false` is checked in full, but its findings are downgraded to
  warnings prefixed `(inactive)`, so a parked block never turns the exit code
  red. It never writes, and never prints the value of a key whose name ends in
  `password`.
  ```
  ownerp_validate.py                  # both configurations at their default paths
  ownerp_validate.py --update [PATH]  # only docker2update.yaml
  ownerp_validate.py --backup [PATH]  # only container2backup.yaml
  ownerp_validate.py --version
  ```
  Exit codes: `0` no errors (**warnings may be present and do not affect the
  exit code**), `1` at least one error, `2` a file is missing, unreadable,
  unparseable, or PyYAML is absent.
- **`container2backup.py --validate`** delegates to `ownerp_validate.py`.

### Changed
- **`update_docker_odoo.py --validate`** now delegates to `ownerp_validate.py`
  instead of the old built-in per-container check. When the validator is not
  yet installed beside the script (older installation), it falls back to the
  built-in check rather than failing hard — run `ups` to install it.
- **`update_docker_odoo.py --validate` is read-only again.** The DNS
  optimisation step used to rewrite `volume:` entries in the YAML even during
  a validation-only run; it is now skipped under `--validate`.

### Fixed
- **`container2backup.py`**: `service_config['backup_path']` no longer raises
  `KeyError` mid-backup when a `services` entry omits it — a config problem
  that `doval`/`--validate` now catches before a backup run gets there.
- **`container2backup.py`**: a `services` entry without `source_path` is now
  skipped with a message naming the service, instead of raising `KeyError`.
  `check_paths()` already warned about it before the run, but an operator who
  answered `y` to its "continue anyway?" prompt reached the crash anyway. No
  fallback path is guessed here — backing up the wrong directory is worse than
  backing up nothing.
- **`ownerp_validate.py`**: a YAML file containing an unhashable mapping key is
  now reported as a syntax error with its line number and exit 2. It used to be
  dropped silently, so the validator could report "no findings" for a file that
  `update_docker_odoo.py` itself refuses to load.

### Notes
- `getScripts.py` 9.12.0 distributes `ownerp_validate.py` alongside the other
  management scripts.

## Picking Systems Instead of Editing YAML (11.08.2026)

*ownerp_tui.py v1.0.0, update_docker_odoo.py v5.11.0, getScripts.py v9.11.0*

### Added
- **A TUI for ad-hoc updates**, started with `tui`. It lists every system from
  `docker2update.yaml` with its mode and its last run, and hands the selection
  to `update_docker_odoo.py`. Selecting a system for one run used to mean
  editing `active:` and `type:` with mcedit and editing them back afterwards —
  with twenty systems that is where mistakes come from, because the file is
  left in a state nobody intended and the next scheduled run acts on it.
- **The TUI never writes to the YAML.** Ticks and modes are read from `active:`
  and `type:` as a starting point; the run itself is passed as arguments. There
  is nothing to turn back afterwards, and the heavily commented config — which
  is the documentation for these files — is never at risk.
- **`~/update-history.jsonl`**: one line per container run — what ran when, in
  which mode, with which result, duration, log path and comment. Written by the
  runner, so classic and cron runs are recorded too, which is the whole point of
  a central file. Retention via `defaults.history_retention_days`, 365 days by
  default, `0` keeps everything.
- **`--comment TEXT`** is recorded in the history and in the run log header,
  where whoever opens that log a month later reads why the run happened.
- **`--type M|F|N`** overrides the YAML mode for one run without touching it.
  Since it applies per invocation, a selection with mixed modes becomes one
  runner call per mode, run in order.

### Changed
- **`-s` takes several names**, repeated or comma-separated. `-s live-odoo`
  keeps working exactly as before.
- **`doup` becomes a function** that starts the TUI only when all three
  conditions hold: no arguments, an interactive shell, and
  `~/.ownerp_tui_default` present (toggled with `d` in the TUI, or
  `ownerp_tui.py --make-default`). Arguments and non-interactive shells always
  reach the runner directly — no cron job can end up waiting inside a TUI.

### Fixed
- **`-s` now overrides `active: false`.** The container loop checked `active`
  before the `-s` match, so an explicitly named but parked container was skipped
  without a word. Naming a container is a deliberate act. An unknown name is now
  an error instead of a run that silently updates nothing.

### Notes
- Stdlib `curses`, no new dependency: the root-run scripts use system Python,
  PEP 668 makes `pip install` as root fail, and `python3-textual` is not
  available across all target distributions.
- Blocks two and three of the design — schema validation and the guided
  assistants for onboarding and backup configuration — are specified in
  `docs/superpowers/specs/2026-08-11-tui-update-runner-design.md` and not yet
  built. `v` in the TUI calls the existing `--validate` until then.

## `ups` Says Only What Matters (11.08.2026)

*getScripts.py v9.10.0, fish/functions/linux/ups.fish v1.1.0*

### Changed
- **The console output is now lean, like `update_docker_odoo.py`'s.** An `ups`
  run touches a dozen tools and every one of them has something to say — apt,
  git, curl, tar and uv all write straight to the terminal, none of it through
  the logger — which buried the handful of lines an operator actually needs.
  Without `-v` the console keeps three things: the status of server
  optimizations (DNS, proxy, repository, phase markers), warnings, and errors.
  Everything else moves to `~/getscripts.log`.
- **Nothing is lost, only moved.** The file handler is untouched and still
  records the whole run at INFO, including the child output the console no
  longer shows — that is what makes dropping lines from the screen safe. The
  header of every run names its mode and the log path, so a pasted excerpt says
  what was left out.
- **A failed command puts its output back on screen.** In lean mode a child's
  output is captured rather than streamed; on a non-zero exit the tail of it
  (capped at 20 lines, the rest pointed at in the log) is appended to the
  warning that reports the failure. Silence is for commands that worked.
- **`ups` forwards its arguments**, so `ups -v` reaches the script instead of
  being swallowed by the function.

### Added
- **`-v` / `--verbose`** restores the old behaviour: every INFO line on screen
  and every child process streaming live. `--debug` implies it, and
  `GETSCRIPTS_DEBUG=1` still works — the flag handling reads
  `getEffectiveLevel()` so it cannot reset what the environment variable set.
- **A `STATUS` log level (25)**, between INFO and WARNING, so a single handler
  level selects status lines together with warnings and errors — no filter, no
  second output channel.
- **`tests/test_getscripts_output.py`** — 15 tests covering the level split,
  the log file's completeness, the failure excerpt and its cap.

### Notes
- **Commands that may prompt are never swallowed.** A captured password prompt
  is an invisible prompt: sudo still reads from the terminal, so the run only
  appears to hang. `chsh` is marked `interactive=True`, and a `sudo …` command
  is streamed whenever passwordless sudo is unavailable.
- The change lives in `getScripts.py` itself. `scripts/lib/` carries a
  near-identical copy of the logging setup and was left untouched: nothing
  imports it, so a change applied there would pass every check and reach no
  server. See the dead-code note under v9.9.0.

## The Keyring apt Was Not Allowed to Read (10.08.2026)

*getScripts.py v9.9.1*

### Fixed
- **The Fish signing key is now readable by `_apt`.** apt drops privileges to
  the unprivileged `_apt` user before it verifies repository signatures, and it
  silently ignores any keyring that user cannot read — warning about it once per
  *configured repository*, so a single unreadable key produced seven warnings on
  every `apt update` and pointed at the innocent Debian mirrors rather than at
  itself. The key is staged through `tempfile.mkstemp()`, which always creates
  its file with `0600` regardless of umask, and the `sudo mv` into
  `/etc/apt/trusted.gpg.d/` preserves that mode. The hardening that made the
  temp file unpredictable (a deliberate fix against symlink races) is what made
  the keyring unreadable — every installation on this code path was affected,
  not just hardened hosts.
- **Existing installations repair themselves.** `fix_apt_keyring_permissions()`
  runs on every invocation, not only when the key is imported, because the hosts
  that already have the wrong mode are precisely the ones that never re-import.
  It touches only keys that are actually unreadable and never aborts the Fish
  setup — a failed `chmod` costs cosmetic warnings, not the install.

### Notes
- The fix lives in `getScripts.py` itself. `scripts/lib/fish_setup.py` carries a
  near-identical copy of the same code and was left untouched: nothing imports
  `scripts/lib/`, so a fix applied there would pass every check and reach no
  server. See the dead-code note under v9.9.0.

## Every Run Leaves a Log Behind (06.08.2026)

*update_docker_odoo.py v5.10.0*

### Added
- **update_docker_odoo.py v5.9.0: a full run log per container**, written to the
  instance's own build folder as `update_<YYYYMMDD>_<HHMMSS>.log`. The console
  output is deliberately lossy — without `-v` every INFO line of a twenty-minute
  update is dropped, and what survives scrolls away. That is the right trade-off
  while watching a run and the wrong one the morning after, when the question is
  what the cron job did at three. The file is written regardless of `-v` and
  keeps what the screen dropped: the section header, every step with its
  timing, and **every** child line at every level, recorded before the filter
  rather than after it.
- **The paths are named at exit**, via `atexit` rather than from the summary
  block — a run that was interrupted or died is exactly the one whose log
  matters, and it never reaches the summary.
- **`.dockerignore` is kept in shape.** The build folder *is* the build context,
  so a year of daily logs would be shipped to the daemon on every build. The
  repository's own `.dockerignore` has excluded `*.log` for a while, but that
  file is the customer's and is distributed by nothing, so an installation may
  have none at all. Opening a log now makes sure the pattern is present —
  appended, never replacing what is there, and a commented-out `# *.log` does
  not count as covered.
- Losing the log never costs the update: a build folder that has vanished or
  cannot be written to produces one warning and the run continues. Every
  function in the block swallows its own I/O errors for that reason, and a test
  pins each case down.
- The suite grew from 110 to 144 cases, 16 of them on the retention alone. The new file is the first coverage
  `update_docker_odoo.py` has ever had; PyYAML is imported at module level but
  used by nothing under test, so a placeholder stands in where it is absent
  rather than adding a dependency to a repository that has none.

- **Retention, configurable in `docker2update.yaml`.** A daily `doup` would
  otherwise leave a file per instance per day forever. Old logs are removed on
  that instance's next run: `defaults.log_retention_days` for the installation,
  `log_retention_days` on a container to override it, `0` to keep everything,
  90 days when nothing says otherwise. An unusable value falls back to the
  default with a warning instead of raising — a typo in the YAML must not be
  able to stop an update, and refusing to delete is the safe direction.
- **The deletion is deliberately narrow**, because the folder is the customer's
  and this is the one part of the feature that destroys something. Only names
  matching `update_<YYYYMMDD>_<HHMMSS>.log` exactly are candidates — not a glob
  on `*.log`, so a `build.log` of their own survives. Directories with a
  matching name are skipped, subfolders are not searched, the log of the running
  update is excluded by path no matter what the clock says, and the age comes
  from the name rather than the mtime: the name records when the run happened,
  an mtime records when something last touched the file.

## Corrections That No Longer Need a Human (06.08.2026)

Both changes close the same gap from the other side: v1.3.0 made the repository's
Dockerfile improvements reach existing installations, but only for directives it
could *add*. Anything that merely differed was reported — correctly, and then
forever, on every single `doup`. A warning that nobody can act on without opening
an editor is a warning everybody learns to scroll past.

### Added
- **odoo_build_cache.py v1.4.0: `ADD` is aligned with the reference's `COPY`.**
  The repository moved `bin/` from `ADD` to `COPY` in July 2026 (`ADD`
  auto-extracts tar archives), and every installation older than that reported
  `missing a repository instruction, add it by hand: COPY bin /app/bin/` on every
  run. The two are the same operation for a plain local path, which makes this
  the one rewrite of a line's content whose effect on the build is provably nil —
  so it is applied instead of reported. Deliberately narrow: the source must not
  be a remote URL (`ADD` fetches it), a local archive (`ADD` unpacks it), a
  wildcard (may be either) or carry a flag beyond `--chown`/`--chmod`/`--link`,
  and the reference must carry *exactly* that `COPY`. An `ADD` the customer added
  themselves is never touched. `_dockerfile_regression()` has to be told about the
  rewrite and accepts only that exact pair — an unannounced one still counts as a
  dropped instruction and refuses the write.
- **odoo_build_cache.py v1.5.0: the build folder's `odoo.conf` is maintained too.**
  It is never distributed for the same reason as the Dockerfile — it carries
  `admin_passwd` and `db_password` — so a setting added to the repository template
  never arrives either. `sync --reference` now also reads the `odoo.conf` beside
  that Dockerfile and fills in `MANAGED_CONF_KEYS`, currently `http_interface`.
  Only where the customer set no value of their own, and an **empty value counts
  as none**: Odoo's `config.py` deletes an empty entry and falls through to its
  default, which is precisely why the warning appeared despite the key being
  present. The value always comes from the template, never hardcoded, and the
  comments explaining it come along — a setting that arrives without the sentence
  saying why it is there invites the next person to remove it.

### Fixed
- **`http_interface` is not cosmetic — it is an Odoo 20 time bomb.** Odoo 19 logs
  `missing --http-interface/http_interface, using 0.0.0.0 by default, will change
  to 127.0.0.1 in 20.0` on every start (v16 and v18 do not: they have no such
  check). The warning names the real problem: on Odoo 20 a container that sets
  nothing will listen on loopback *inside its own namespace*, so the published
  port `127.0.0.1:<port>:8069` leads nowhere and the instance is simply
  unreachable. All three repository templates set the value explicitly since
  03.08.2026; from now on existing installations get it as well, v16 and v18
  included, so the upgrade to Odoo 20 does not walk into a dead instance.
- **A config file is worse to get wrong than a Dockerfile**, because a silently
  changed `db_password` takes the instance down at runtime with no build failing
  first. `_conf_regression()` therefore compares every setting before and after
  and refuses the write if any of them would change, vanish or appear; a
  `.bak_<timestamp>` is taken first, as with the Dockerfile. Keys outside the
  managed list are never added — what else the template contains (`workers`,
  `list_db`) are examples, not policy.
- **v19-odoo/bin/boot v2.4.0: the warning in the `doup` report came from
  somewhere else entirely.** `odoo.conf` only reaches the process that `start`
  launches — `update` and `neutralize` run `odoo-bin` bare, on purpose, so they
  cannot inherit the customer's `addons_path`, `db_host` or worker count. That
  run therefore kept reporting the missing `http_interface` no matter what the
  config said, which is what made the correction look like it had not worked.
  Both now pass `--http-interface=0.0.0.0` explicitly, ahead of the caller's own
  arguments so an explicit one still wins. Nothing about the run changes: with
  `--stop-after-init` there is no HTTP server to bind. Adding `-c "$file"`
  instead would have been the tempting fix and the wrong one — it would hand the
  update run the customer's configuration, a real behaviour change to buy a
  cosmetic line. v16 and v18 keep their boot scripts unchanged; neither version
  emits the warning, so the argument would be a change to a customer image for
  nothing.
- The test suite grew from 60 to 110 cases, all stdlib `unittest`. Beyond the
  happy paths they pin down what must *not* happen: a tar/URL/wildcard source
  stays an `ADD`, an unknown flag stays an `ADD`, a customer's own `ADD` and their
  own config values stay untouched, passwords are never written. Two guards check
  the repository's own files — that every `Dockerfiles/v*/Dockerfile` carries the
  additive directives, and that every `Dockerfiles/v*/odoo.conf` has a value for
  each managed key. Without the second one, a managed key missing from a template
  would quietly do nothing on every server. The nine `boot` cases run the script
  for real against a recording stand-in for `odoo-bin`, rather than grepping it:
  they pin down that `update` gained the argument, that `start` did not (its
  config supplies it), that `update` still does *not* read the config file, and
  that the v16/v18 scripts stayed clean.

## The Dockerfile Update Reaches Existing Installations (04.08.2026)

### Fixed
- **A build folder's Dockerfile never received anything added to the repository since it was created.** `sync_build_scripts()` distributes `build_odoo.py`, `check_dockerimage_odoo.py` and `bin/`, but deliberately not the Dockerfile — that file is the customer's and may carry its own `COPY` and `RUN` steps. The consequence went unnoticed: the `HEALTHCHECK` added to all three repository Dockerfiles in March 2026 is present on no installation commissioned before that date, and no amount of `ups`/`doup` would ever have changed that. The same holds for the July 2026 `ADD` → `COPY` hardening of `bin/`.
  `odoo_build_cache.py sync` now takes `--reference <repository Dockerfile>` and fills in the image directives that are entirely absent — `VOLUME`, `HEALTHCHECK`, `EXPOSE`, inserted ahead of the `ENTRYPOINT` where the reference keeps them, with their explaining comment. These describe the finished image and change no other instruction's behaviour, which is exactly why they are safe to insert. `update_docker_odoo.py` v5.8.0 passes the reference for the container's Odoo version.
- **Everything else is reported, never applied.** An instruction that differs rather than being absent — the customer's `ADD bin /app/bin/` against the repository's `COPY bin /app/bin/`, an extra `RUN` — is printed as a warning naming the exact line and left alone, so it lands in the closing `warnings & errors` block of `doup` for a human to decide on. A step the customer *extended* (`RUN cd /opt/odoo/ && python3 build_odoo.py && pip3 install …`) is not reported: warning about that would train everyone to skip these lines, which is how the one that matters gets missed.
- **The guards from v1.1.1 still hold.** `_dockerfile_regression()` now knows which additions were intended and refuses the write when anything else changed; a `.bak_<timestamp>` copy is still taken first; the `FROM` line stays untouched, since `check_dockerimage_odoo.py` owns it. Running the repository Dockerfile against itself is a no-op, and a second run changes nothing — verified for v16, v18 and v19.
- The Dockerfile step no longer depends on the cache: it runs before the `release.file` check, so a build folder without one is still brought up to date. `ensure_dockerfile_mount()` remains as a thin wrapper for callers that have no reference.
- **Two scripts reported a version they were not.** `bootstrap.sh` carried `1.9.0 — 31.07.2026` in its header while `SCRIPT_VERSION` — the one it prints and the one that appears in a support log — said `1.11.0`. `container2backup.py` had it the other way round: header `4.7.1`, constant `4.7.0 / 19.06.2026`, so `--version` on a customer server named a build from three weeks before the code it was running. Both now agree.
- **Documentation caught up with the code.** The script tables in `docs/INSTALLATION_GUIDE.md` still listed `update_docker_odoo.py` at 5.3.1, `deploy-nginx-base.sh` at 1.1.0 and `server-readiness.py` at 1.0.0, and `odoo_build_cache.py` was absent from every document. Both language sections of the guide and the ReadMe now describe the cache and what it does to the Dockerfile.

## Archives Bind-Mounted Instead of Copied (04.08.2026)

### Added
- **Customer module archives take the same route.** `COPY *custom_modules.* /opt/odoo/` has the identical layer problem as the release archives, only smaller: the archives stay in the image no matter that `build_odoo.py` deletes them after extracting. `populate_build_dir()` (odoo_build_cache.py v1.2.0) now links every `*custom_modules.zip` from the build folder into `zips/` as well, and `build_odoo.py` v2.7.2 looks for them in the working directory **and** in `zips/`. The working directory keeps precedence, so an existing `COPY` behaves exactly as before — but it can now be commented out, and the modules stop inflating the image. That last step stays manual: the patch never removes a line the customer put there.

### Fixed
- **odoo_build_cache.py v1.1.1: the Dockerfile patch destroyed customer changes.** It replaced the content of the `RUN` line with a fixed string, so a step the customer had extended — `RUN cd /opt/odoo/ && pip install --user -r requirements-custom.txt && python3 build_odoo.py` — lost everything after `cd /opt/odoo/ &&`. On a customer server that would have produced an image missing their packages, silently. Only the `RUN ` keyword is replaced now; the rest of the line is carried over verbatim. Three further guards: a customer comment above a legacy `COPY` is no longer swept away with it (only comments this script wrote itself are, recognised by marker), a `.bak_<timestamp>` copy is written before any change, and `_dockerfile_regression()` compares the instructions before and after and refuses to write when anything but the intended mount would change. The Dockerfile belongs to the customer — an extra `COPY`, a different base image or an additional command must all survive.

- **The build cache inflated every image by the size of the release (~270 MB).** `COPY zips/` created its own layer, and Docker layers are additive: the `rm -rf zips` in `build_odoo.py` could only add a deletion marker in a *later* layer, so the archives stayed in the image regardless. The `Permission denied` that made the cleanup visible (`COPY` writes as root, `build_odoo.py` runs as odoo) was the symptom; the cleanup had been pointless from the start.
  The build step now bind-mounts the folder instead: `RUN --mount=type=bind,source=zips,target=/opt/odoo/zips`. The archives are readable for the duration of that step, leave no layer behind, and need neither `--chown` nor a cleanup — the image comes out smaller than before the cache existed.
- **scripts/update_docker_odoo.py v5.7.0**: sets `DOCKER_BUILDKIT=1` for the build (the mount requires BuildKit) and creates `zips/` before building, so a server whose `odoo_build_cache.py` never ran can still build — a bind mount fails on a missing source directory.
- **scripts/odoo_build_cache.py v1.1.0**: `ensure_dockerfile_mount()` replaces `ensure_dockerfile_copy_line()`. It rewrites the `RUN` step and removes a legacy `COPY zips/` line together with the comment block belonging to it. Without this the correction would never reach an existing server: `sync_build_scripts()` does not distribute Dockerfiles.
- **build_odoo.py v2.7.1**: the `rm -rf zips` cleanup is gone — the mount is read-only, and there is nothing left to clean.

## Quiet Runs and a Closing Problem Block (04.08.2026)

### Added
- **update_docker_odoo.py v5.6.2**: prints `update_docker_odoo.py <version> (<date>) · quiet, -v for details` as the first line of every run. A pasted log now says which version produced it, and whether the output was filtered — the two things always asked back first when a report comes in from a server. The constants are kept next to the header comment they mirror.

### Fixed
- **odoo_build_cache.py v1.0.1**: `ensure_dockerfile_copy_line()` also *updates* an outdated form of the line, not just inserts a missing one. The `--chown` correction below would otherwise never reach an existing installation: `sync_build_scripts()` does not distribute Dockerfiles, and the old line was already present, so the insert branch never ran.
- **scripts/update_docker_odoo.py v5.6.1**, from the first live run: `should_filter` was **always false**, with or without `-v`, so the whole verbosity distinction had been dead for as long as it existed. `logging.basicConfig()` configures the *root* logger; the module's own `logger.level` stays at `NOTSET` (0), and `0 > logging.INFO` is false. The `-v` path fared no better: it sets the level to `INFO`, and `20 > 20` is false too. Every `logger.level` comparison now uses `logger.getEffectiveLevel()`, which resolves through the root logger and returns the 30 that was intended. Wiring `docker build` into the same condition in v5.6.0 therefore changed nothing visible — this is what actually makes it quiet.
- **Dockerfiles/v{16,18,19}-odoo**: `COPY zips/` now carries `--chown=odoo:odoo`. `COPY` writes as root even after `USER odoo`, while `build_odoo.py` runs as odoo, so its cleanup `rm -rf zips` failed with `Permission denied` on every archive — and all 273 MB of them stayed in the finished image.
- **scripts/update_docker_odoo.py v5.6.0**: there was effectively no non-verbose mode left. `docker build` was the one long-running step invoked without `filter_output`, so a plain `doup` streamed every line of a ten-to-twenty-minute build — several hundred `Downloaded: …` lines per container — while the Odoo update runs next to it already honoured the setting. It now filters like the rest: without `-v` only warnings and errors appear, with `-v` the full stream as before.
- update_docker_odoo.py: a filtered long-running step keeps its spinner. Previously the first emitted line stopped it for good, on the reasoning that "once output flows, the output is the progress indicator" — true for an unfiltered stream, but with filtering a single warning would leave the remaining twenty minutes of a build without any sign of life. Both writers hold the same lock, so the frame is cleared before a line is written and redrawn afterwards.

### Added
- **update_docker_odoo.py: closing `warnings & errors` block.** Warnings were counted but never collected, and errors only got a short recap when a command failed. So the only way to find out whether a run across a dozen containers had problems was scrolling back through the whole log — and the filtered output above makes that worse, not better, because the interesting lines sit between the step lines of every other container. Every warning and error is now listed once at the end, grouped by container and step, errors first within each group. Repeats of the same message are collapsed with a count (`(3x)`) — the key ignores the leading timestamp columns, otherwise the same warning would count as new on every repetition. Capped at 40 entries with a pointer to `-v` for the rest. Printed before the summary, so its counts refer to the block right above them.

## Build Cache for Release Archives (04.08.2026)

### Added
- **scripts/odoo_build_cache.py v1.0.0**: image builds download only what changed. Until now every build fetched all several hundred archives named in `release.file` — ten to twenty minutes each time, even for a single changed module — because `build_odoo.py` runs *inside* the container, deletes the archives in its cleanup step, and the layer that held them is removed by the `docker system prune -f` that `update_docker_odoo.py` runs after each pass. A BuildKit cache mount would meet the same prune.
  The archive names carry their version (`<modul>_<odoo-version>.<modul-version>.zip`), so the file name is a valid cache key: a name that is present is by definition the right content. No revalidation, no conditional GET, no metadata. `sync <build-dir>` reads the release file, fetches what is missing into `/opt/odoo-build-cache` — partitioned by release URL, so instances on the same release share every archive and two Odoo versions cannot collide — and hardlinks everything into `<build-dir>/zips/`.
  Downloads are atomic (`.tmp` + `os.replace`) and verified with `zipfile.is_zipfile()` before entering the cache. A release server answering an error with a 200 HTML page would otherwise poison it permanently; today such a file dies with the build container.
  Standard library only (`urllib.request` honours `http_proxy`/`https_proxy` by itself, which `build_odoo.py` had to build by hand for urllib3), so nothing new has to be installed on a customer server.
- odoo_build_cache.py: `gc` drops archives unused for 30 days — tracked as the file's `mtime`, refreshed on every hit, so there is no index to keep consistent between parallel runs. Deliberately not "absent from the current release.file": another instance on the same server may still run an older release. It also prunes the `release.file-<timestamp>` copies that `check_dockerimage_odoo.py` has been creating on every run since commissioning and never deleting. Scheduled Sundays 03:30 via the maintenance cron; `stats` shows size per release.
- **Dockerfiles/v{16,18,19}-odoo/.dockerignore**: none existed. The build context is the instance's build folder, which for instances without a volume holds **two** complete filestore copies — the `docker cp` backup and its `.bak` rotation — so both were shipped to the Docker daemon on every build, gigabytes for a large instance. Together with the accumulated `release.file-*` archives they are excluded now.
- **tests/test_odoo_build_cache.py**: the first tests in this repository. `unittest` from the standard library rather than a new framework, with a local `http.server` fixture for the download paths. Run with `python3 -m unittest tests.test_odoo_build_cache`.

### Changed
- **Dockerfiles/v{16,18,19}-odoo/build_odoo.py v2.7.0**: extracts `zips/<name>` when the host provided it, downloads it otherwise. `download_and_extract()` returns `(ok, from_cache)` so the closing summary reports what the cache carried. A missing archive is not an error — the cache is an optimisation, and the existing completeness check stays the authority on whether an image is complete. All three copies remain byte-identical.
- **scripts/update_docker_odoo.py v5.5.0**: runs `odoo_build_cache.py sync` before `docker build` when the script is present, and moves the filestore backup from `<build-dir>/<db_name>` to `<build-dir>/filestore-backup/<db_name>` (with its `.bak` rotation) so the `.dockerignore` above can exclude it by a fixed name.
- **scripts/server-readiness.py v1.3.0**: reports the cache size. Its absence is SKIP, not a warning — a server that never built one simply has none.

### Fixed
- **build_odoo.py: path traversal in the release CSV.** `_validate_csv_filename()` checked `^[A-Za-z0-9._/-]+$`, which permits both `.` and `/` — so `../../etc/passwd` matched it. The value is the target of `open()` and the argument of `unzip -d`, i.e. a manipulated or compromised release file could write outside the build directory. Traversal segments and absolute paths are rejected explicitly now. Found by the parser tests written for the cache, which inherited the same pattern.

## Fix Hints You Can Actually Paste (04.08.2026)

### Added
- **scripts/nginx/ is now the single source for the nginx base files.** `nginx-set-conf` embedded its own copies of `nginx.conf`, `general.conf` and `security.conf`, two revisions behind these. Each tool declared the other's work "drift" and overwrote it on every run, and since nginx-set-conf v1.16.0 that ping-pong had teeth: its pre-flight replaced a working `nginx.conf` with its older copy, `nginx -t` failed on the missing `limit_req`/`proxy_cache` zones (and on the njs `load_module` both copies dropped), and the deploy aborted — leaving the tool unable to deploy anything on such a host. nginx-set-conf ≥ 1.17.0 generates its constants byte-identically from these files (`tools/sync_base_templates.py`, guarded by a test), so both tools now write the same bytes and neither sees drift. Changing a file here means regenerating there and releasing the package.
- **scripts/bootstrap.sh v1.11.0**: `--harden` runs only the two systemd hardening steps and nothing else. It exists because of the mistake below: a report can now name one short command instead of printing a `printf` that has to survive copy & paste. `--help` documents both modes; an unknown option is refused instead of silently starting a full bootstrap.
- **scripts/server-readiness.py v1.2.0**: the multi-line fixes introduced earlier the same day were the wrong answer and are gone. Written out, the `nginx unit` fix ran to roughly 180 characters per line including the indent — it wrapped in every terminal, and the wrapped fragments ran back together when copied, which is worse than the one-line hint it replaced. Both fixes are now `bash <repo>/scripts/bootstrap.sh --harden`, and the detail texts were cut to match: the longest line in the report went from ~180 to 89 characters. The lesson is recorded in `print_report()` — a fix that needs several commands belongs in a script that can be named in one line, not spelled out in the report.
- **scripts/bootstrap.sh v1.10.0**: `harden_nginx_service()` also writes `/etc/systemd/system/nginx.service.d/10-reload-mainpid.conf` (`ExecReload=/bin/kill -s HUP $MAINPID`). Until now no script installed it — it existed only as a manual command in the installation guide, so `server-readiness.py` reported `nginx unit` as WARN on every server indefinitely. The stock nginx.org unit reloads via `kill -s HUP $(cat /run/nginx.pid)`, and a preceding `nginx -t` truncates that pid file to zero bytes: the command degenerates to a bare `kill -s HUP`, the reload reports failure, and the old config silently stays live while the new one looks deployed. The empty `ExecReload=` reset line is mandatory — without it systemd appends to the original command instead of replacing it, and the broken `kill` still runs first. Applied to pre-existing installs too, like the other hardening steps.
- bootstrap.sh: the version header said 1.8.0 while carrying the v1.9.0 changes (the bump was missed on 31.07.2026); it now reads 1.10.0.

### Fixed
- **scripts/nginx/nginxconfig.io/security.conf v1.4**: the Content-Security-Policy allowed `'unsafe-inline'` but not `'unsafe-eval'`. Odoo 17 and later compile their OWL templates at runtime via `new Function()`, which that CSP blocks — the login page renders blank, client-side, with nothing in the nginx log to explain it. This file is deployed by `deploy-nginx-base.sh`, so the header was live on every server that ran it. `nginx-set-conf` had independently arrived at the same conclusion and shipped its copy with the CSP commented out entirely; its whole v1.16.0 pre-flight exists to heal servers carrying this line.
- **scripts/nginx/nginx.conf v1.6**: ends with `include /etc/nginx/conf.local.d/*.conf;`. Carrying `load_module` lines over is not enough for njs — the matching `js_import` lives in the `http` block, which a base-config sync replaces wholesale, so a vhost using `js_access` failed with `no imports defined for "js_access" …`. Rather than chase individual directives, this is a directory no tool writes to, where host-specific http-level directives (js_import, custom maps, upstreams, extra zones) survive every sync. `deploy-nginx-base.sh` v1.3.0 creates it. On an affected host the `js_import` line has to be moved out of `nginx.conf` into e.g. `conf.local.d/njs.conf` once — until then the base config cannot be synced, so the CSP and `http2 on;` fixes do not reach that server.
- **scripts/nginx/nginx.conf v1.5**: `http2 on;` was missing. Since nginx 1.25.1 that directive is the only way to enable HTTP/2 — the `listen ... http2` parameter is deprecated and ignored — and the vhost templates emit a plain `listen <ip>:443 ssl;`. Every vhost on a server using this config was therefore serving HTTP/1.1 only. Found by nginx-set-conf's test suite when the two versions of the file were merged.
- **scripts/deploy-nginx-base.sh v1.2.0**: the main `nginx.conf` deploy no longer drops host-specific `load_module` lines. On a server running njs, `nginx -t` failed straight after the deploy with `unknown directive "js_periodic"` — the versioned template carries no `load_module` line (it cannot: dynamic modules like njs, brotli or geoip2 are installed per host), so overwriting `/etc/nginx/nginx.conf` unloaded the module while the vhost using its directives stayed in place. The rollback worked as designed, which means the deploy was simply impossible to complete on that host. `build_main_conf()` now reads the `load_module` lines out of the existing config and prepends them to the template, deduplicated by `.so` path so a re-run does not stack them.
- deploy-nginx-base.sh: a pre-flight `nginx -t` runs before the first write. A config that was already broken beforehand is now reported as such, and the post-deploy failure says so explicitly instead of pointing at an `nginx.conf` that was never the fault.
- **scripts/server-readiness.py v1.1.0**: the `certbot timer` fix hint was pasted verbatim into a drop-in — parenthetical prose and all. It read `systemctl edit certbot.timer   # OnCalendar=*-*-* 03:00:00 (clear OnCalendar= first)`, which squeezes a four-line file, an editor session and a caveat into one comment; what landed in the drop-in was the literal line `OnCalendar=*-*-* 03:00:00 (clear OnCalendar= first)`, without the `[Timer]` header, which breaks the unit. The hint now spells out the exact file content as commands that can be pasted as they stand, states why the empty `OnCalendar=` line is mandatory, and names `bootstrap.sh` as the alternative.
- server-readiness.py: the `nginx unit` fix named `/root/deploy-nginx-base.sh`, which writes no unit drop-in at all — it only repairs an empty `/run/nginx.pid` at runtime. Neither does `bootstrap.sh` write the `ExecReload=$MAINPID` one (it writes only the `Restart=on-failure` drop-in). The hint now emits the `printf` command for whichever of the two drop-ins is actually missing.
- server-readiness.py: `print_report()` renders a multi-line fix with its continuation lines aligned under the first. A fix that has to state a file's exact content cannot be folded into one line without inviting exactly the paste error above.
- **scripts/server-readiness.py v1.1.1**: the two backup checks read a config schema that does not exist. `check_backup_config()` looked for `odoo_instances` and reported "the backup would do nothing" on a server with five databases configured and backing up nightly; `check_backup_disk_space()` looked for `defaults.backup_folder` and fell back to `/home/backup/`, a path no installation uses, so it reported SKIP instead of checking the disk that actually fills up. `container2backup.py` reads `databases` and `defaults.backup_path` (default `/opt/backups`) — the checks now do the same, including the `expandvars`/`expanduser` the backup applies. The wrong keys came from the example in CLAUDE.md, not from the code.
- **CLAUDE.md**: the `container2backup.yaml` example documented `odoo_instances`, `backup_folder`, `db_pass`, `filestore_paths` and `additional_paths` — none of which container2backup.py ever reads (encryption credentials come from `.env`). Replaced with the keys that are real, plus a pointer to `scripts/container2backup.yaml` as the authoritative commented template.

## Readable Update Output (03.08.2026)

### Changed
- **scripts/update_docker_odoo.py v5.4.0**: the update log is legible again. Three defects compounded each other. `read_pipe()` wrote an 80-blank spinner-clear sequence before *every* line, whether a spinner was running or not — in a customer log that shows up as `update odoo...` followed by a field of padding and only then the next entry. Each passed-through container line was additionally stamped with this script's own timestamp on top of the one Odoo already emits, which with a UTC container and a local host reads like a two-hour clock drift. And in filtered mode errors and warnings were printed live *and* repeated in full at the end.
  Child output now passes through verbatim (`classify_line()`): one timestamp — the child's, redundant date dropped, level column aligned. The spinner only runs on a TTY (`IS_TTY`) and erases itself with `\033[K` instead of blank padding. A failure repeats its errors only once at least `ERROR_RECAP_DISTANCE` lines have scrolled past; otherwise the recap would sit directly beneath the line it repeats.
- update_docker_odoo.py: log-level detection no longer guesses. The old cascade searched the entire line for `" ERROR "` and consequently needed a special case for "INFO line that happens to contain the word error". `classify_line()` reads the level from the actual level field of the Odoo (`<ts> <pid> LEVEL <db> …`) or python (`<ts> - LEVEL - …`) format and only falls back to a content check for lines with no recognisable format.
- update_docker_odoo.py: `clean_docker_system()` follows the same step schema. Its prune listing (deleted containers, untagged images) is suppressed and collapsed into `docker system prune ....... ok, 1.207GB reclaimed (4s)` — the reclaimed space is the only part of that output anyone reads.
- update_docker_odoo.py: the closing summary uses the same schema, under a `══ summary ══` header that is distinguishable from a container section at a glance. It previously went through a local helper inside `main()` that hand-assembled `<timestamp> - INFO - <message>` lines with `time.strftime` — the very double-prefix pattern this release removes, only built by hand to dodge the logger's level prefix. That helper is gone, and with it a second function named `print_summary()` carrying a different signature than the module-level one. The redundant `if not args.validate:` guard around the final cleanup (unreachable when false, being inside the `else` of that same condition) is gone too.
- update_docker_odoo.py: per-container output is structured — a `── <container> ──` section header, compact one-line steps (`stop equitania ....... ok (2s)`) for the short docker calls, streamed blocks for `docker build` and the Odoo update runs, and a closing `→ <db>: N warning(s), M error(s), <duration>`. The startup countdown only counts down on a TTY; under cron it sleeps silently instead of writing carriage returns into the log file. `original_level`/`show_full_output` (assigned, never read) are gone.

### Fixed
- **scripts/update_docker_odoo.py v5.4.2**: the update and neutralize runs no longer ask for a terminal (`docker run -it --rm` → `docker run --rm`). This is the cause of the mangled output seen on the server, where every line began in the column the previous one ended in. Only stdout and stderr of the child are redirected into pipes — its stdin stays attached to the real terminal, so `-t` made the docker client put *that* terminal into raw mode for the duration of the run. Raw mode disables ONLCR, the translation of `\n` into CR+LF, so every `\n` written by this script became a bare line feed and the output walked diagonally down the screen. These are one-shot `--rm` batch containers; nobody types into them, and neither `-i` nor `-t` was ever needed.
- update_docker_odoo.py: as a safety net every write to a terminal is now prefixed with a carriage return (`CR`), which repairs the staircase should any other child leave the terminal in raw mode. It is a no-op in normal cooked mode and is never emitted into a log file, where it would only leave stray `^M` bytes. Verified by replaying the raw byte stream through a raw-mode terminal model: 6 staircased lines without the prefix, 0 with it.
- **scripts/update_docker_odoo.py v5.4.1**, from the first verbose run on a live server: `-v` printed `Command completed successfully with no warnings or errors` in front of *every* step line that already said `ok`, plus `Running command: …` in front of every streamed one. Both are gone (the latter moved to `logger.debug`). The wrapper's own log lines now use `HH:MM:SS LEVEL message` indented to the step column when writing to a terminal — the date repeated on every line of a run that takes minutes; a log file still gets the full timestamp, where the date does matter.
- update_docker_odoo.py: the spinner now stops the moment the child produces its first line, instead of continuing to redraw underneath the streamed output. Two writers competing for the same cursor is a race with no upside — once output flows, the output *is* the progress indicator. The spinner's exit path no longer re-clears a line `emit()` has already taken over.
- update_docker_odoo.py: `read_pipe()` reads to EOF instead of polling with `select()`. The old loop gave up as soon as `process.poll()` reported an exit, so lines still sitting in the text buffer at that moment were dropped — and its `raise TimeoutError` ran on a reader thread where nothing could catch it. The real timeout was, and remains, `process.wait(timeout=…)`; the readers now get 5s to drain instead of 1s.
- **Dockerfiles/v18-odoo/odoo.conf, v16-odoo/odoo.conf**: `http_interface` is now set explicitly to `0.0.0.0` instead of being left empty. Behaviourally identical on those versions, but Odoo 19 warns about the unset value (`missing --http-interface/http_interface, using 0.0.0.0 by default, will change to 127.0.0.1 in 20.0`) — and configs get carried over on upgrades. `127.0.0.1` would be fatal in a container: published ports would stop reaching Odoo. Host-side exposure stays restricted by publishing as `127.0.0.1:<port>:8069`, not by the container's bind address. v19-odoo/odoo.conf already had the value; it gained the comment explaining why it must stay.
- Note for existing servers: `sync_build_scripts()` deliberately never syncs `odoo.conf` (it holds per-instance secrets), so these template changes do **not** reach a running system. A server built before this change keeps the old conf in its build folder and must have the line added there by hand before the next `doup`.

## Server Readiness Report (02.08.2026)

### Added
- **scripts/server-readiness.py v1.0.0**: answers "is this server up to date, and what is still missing?" instead of leaving the administrator to check known problems one by one from memory. Runs 13 read-only checks and prints a traffic-light report in which every non-OK finding carries exactly one copy-paste fix command. The gap it closes: `copy_scripts()` in getScripts.py delivers `setup-maintenance-cron.sh` and its two templates to `/root` but never runs or even mentions them — so on servers still driving the backup from a hand-written `crontab -e` entry, `/etc/logrotate.d/myodoo-maintenance` was never installed and `/var/log/container2backup.log` had been growing unbounded since commissioning, with nothing surfacing it.
  Checks: maintenance cron present/current, logrotate present/coverage, duplicate cron entries (root crontab *and* stray `/etc/cron.d` files — with the managed cron active, a leftover entry means two concurrent dumps of the same database), oversized logs, backup recency, backup config, backup disk space, Docker storage driver (moby#52431), nginx systemd drop-in, certbot timer window, script staleness vs. the repository checkout.
  Modes: full report (default), `--brief` (non-OK only), `--quiet` (silent unless WARN/FAIL — for cron). Exit code 1 on any FAIL. `--root/--home/--repo` allow running it against a fixture tree instead of a live server. A check that raises becomes a SKIP finding rather than costing the whole report.
- **fish/functions/linux/chk.fish v1.0.0**: `chk` runs the full report on demand.
- myodoo-maintenance.cron: weekly readiness report Mondays 06:00 via `--quiet`, deliberately **without** a logfile redirect — `MAILTO=root` delivers it only on actual drift, and appending it to an unwatched logfile would repeat the very mistake the report exists to catch.

### Changed
- **getScripts.py v9.9.0**: delivers `server-readiness.py` and prints the readiness report (`--brief`) after the install summary, so every `ups` run ends with the server's actual state. The readiness exit code deliberately does not propagate — an `ups` run that installed its packages correctly must not fail because a maintenance cron is missing.
- setup-maintenance-cron.sh v1.3.0: `server-readiness.py` added to `MANAGED_SCRIPTS` so its absence is reported at install time.
- docs/INSTALLATION_GUIDE.md v1.2.0, ReadMe.md, usage/AGENT.md, fish/README.md: `chk`/`server-readiness.py` documented (DE/EN).

### Known issue (not addressed here)
- `scripts/lib/` (7451 lines) is dead code: no file in the repository imports it, `getScripts.py` uses only the standard library plus `requests`, and the versions have drifted apart (`lib/constants.py` 9.5.0 vs. getScripts.py 9.9.0). The v8.0 modularisation was apparently never wired up. Left untouched deliberately; its fate needs a separate decision.

## nginx Survives apt Upgrades (31.07.2026)

### Added
- **bootstrap.sh v1.9.0**: installs two systemd drop-ins that close a real outage path found on a release server (two outages in two days, 29./31.07.2026). `harden_nginx_service()` writes `Restart=on-failure` + `RestartSec=10` for nginx — the nginx.org unit ships `Restart=no`, so a start failing transiently while `apt-daily-upgrade` swapped glibc resp. openssl left nginx down until someone noticed; a three-second library swap became an outage of hours. `StartLimitBurst=5`/`StartLimitIntervalSec=300` keep it bounded so a genuinely broken config still fails visibly instead of restart-looping. `harden_certbot_timer()` pins the distro `certbot.timer` to 03:00–03:30 — its stock randomized delay of up to 12 h is what put a renewal at 06:51, inside the apt window, and standalone renewals stop nginx. The empty `OnCalendar=` reset line is mandatory: without it systemd *adds* the schedule to the unit's original one instead of replacing it.
- bootstrap.sh: both hardening steps also run on the "already installed" paths of `install_nginx()` / `install_certbot()`, so re-running bootstrap against an existing production server applies them — those are the hosts that need it most.

### Changed
- docs/INSTALLATION_GUIDE.md v1.1.3: the nginx-outage troubleshooting entry (DE/EN) now notes that bootstrap.sh ≥ 1.9.0 sets both drop-ins automatically.
- usage/AGENT.md: new "nginx dies during apt upgrades" guardrail with the symptom (`Connection refused` on 80 *and* 443 while SSH answers) and the automated remedy.

## No More Silently Incomplete Images (31.07.2026)

### Changed
- **build_odoo.py v2.6.0 (v16/v18/v19)**: a module archive that cannot be installed now fails the build instead of only printing a line. Previously the image was built regardless and shipped silently missing that module — a defect that typically surfaces much later as a puzzling `ImportError` or a menu entry that never appears in Odoo. All failed archives are collected and listed together at the end, so one run reveals every problem rather than exposing them one rerun at a time; filenames rejected by the release-file validator are tracked as failures too, since they are just as absent from the image. A circuit breaker aborts the run after 3 consecutive failures (`BUILD_ODOO_FAILURE_LIMIT`) — without it, a release server that disappears mid-build would burn the full ~45 s retry budget on each of several hundred remaining archives. `BUILD_ODOO_ALLOW_PARTIAL=1` is the deliberate opt-out for builds that knowingly tolerate missing modules.
- build_odoo.py: the closing statistic counts successful downloads only. It previously incremented per *attempt*, so `Files downloaded: 407/407` was printed even when archives had failed.
- docs/INSTALLATION_GUIDE.md v1.1.2: new troubleshooting entry (DE/EN) for the aborted build with the archive list, incl. `BUILD_ODOO_FAILURE_LIMIT` and the `BUILD_ODOO_ALLOW_PARTIAL` opt-out.
- usage/AGENT.md: new "Incomplete images" guardrail; the kernel-vs-module asymmetry noted earlier no longer applies.

## Build Resilience Against Release-Server Downtime (31.07.2026)

### Added
- **build_odoo.py v2.5.0 (v16/v18/v19)**: downloads now survive a briefly unavailable release server instead of aborting the whole image build. Transient failures (connection refused/reset, timeouts, HTTP 408/425/429/5xx) are retried up to 5× with exponential backoff (3 s, 6 s, 12 s, 24 s, capped at 60 s — ~45 s total), which comfortably covers a systemd restart of the web service on the release host. Permanent failures (404/403) still fail immediately rather than wasting four retries on a file that does not exist. Every attempt is logged with its cause and the pending delay (flushed immediately), so a waiting build is visible in the Docker build output instead of appearing to hang; the final message names the unreachable host and points at `systemctl status nginx`. Tunable via `BUILD_ODOO_RETRIES` and `BUILD_ODOO_RETRY_BACKOFF`. urllib3's own retry layer is disabled for these requests so the logged attempt count matches reality.

### Changed
- docs/INSTALLATION_GUIDE.md v1.1.1: two new troubleshooting entries (DE/EN) — aborted builds with `Release server '…' could not be reached` (incl. the caveat that only a failed *kernel* download aborts, while a failed *module* download silently yields an incomplete image), and nginx staying dead after an apt upgrade because it was restarted mid-swap of glibc/openssl while the nginx.org unit ships `Restart=no`, with the `Restart=on-failure` and `certbot.timer` drop-ins as the fix.
- usage/AGENT.md: new "Release-server downtime" guardrail covering the retry behaviour, both env vars, and the kernel-vs-module abort asymmetry.

## Proxy Customer Support & Multi-ZIP Builds (16.–17.07.2026)

### Added
- **docs/INSTALLATION_GUIDE.md v1.1.0**: new chapter 18 "Operation Behind an HTTP Proxy" (DE/EN) — initial installation behind a proxy (session env before bootstrap), the four locations `--proxy-check` writes with their activation points, `docker2update.yaml` `defaults.proxy` + `pre_build_files`, proxy peculiarities (fastfetch, uv, `no_proxy` for internal domains), verification block and troubleshooting table. Distilled from a real proxy-customer deployment.
- usage/AGENT.md: agent capability card for the admin toolkit (LLM-facing usage reference).

### Changed
- Repo hygiene: untrack internal planning artifacts, prune legacy `.gitignore` entries.

### Fixed
- getScripts.py v9.8.0: `--proxy-check` now really writes the Docker daemon systemd drop-in (`docker.service.d/http-proxy.conf` + daemon-reload; deliberately no automatic restart — that restarts all containers) as long documented by update_docker_odoo.py. fastfetch deploy is proxy-aware: the `publicip` module (raw sockets, ignores `http_proxy`, hung every login behind silently-dropping firewalls) gets a 1 s timeout globally and is stripped entirely on hosts with a configured proxy marker; `--proxy-check` re-deploys the config immediately.
- getScripts.py v9.8.1/v9.8.2: no more warning noise from `uv self update` on package-manager installs — the command result is classified instead of guessing from the binary path (unreliable: `pip install --user uv` lands in `~/.local/bin`, the standalone installer's location; pip-wheel and homebrew builds also word the refusal differently). Known "cannot self-update" messages log as INFO skip; real failures keep the WARNING with stderr.
- bootstrap.sh v1.8.0: stage the overlay2 pin on existing Docker installs too (previously fresh installs only).
- build_odoo.py v2.4.0 (v16/v18/v19): extract **all** `*custom_modules.zip` archives from the build context — a second customer-specific archive (e.g. `xy_custom_modules.zip`) was copied into the image but silently never extracted. The generic `custom_modules.zip` is processed first so customer-specific archives can override its modules. Dockerfile template comment widened to `*custom_modules.*`.

## Deployment Tooling, Docker-29 Hardening & Installation Guide (15.–16.07.2026)

### Added
- **docs/INSTALLATION_GUIDE.md**: bilingual (DE/EN) step-by-step guide for system administrators — fresh server → two production Odoo systems (live/test) behind nginx with Let's Encrypt, updates (`edup`/`doup`) and backups (`edbk`/`dobk`). Covers all repository scripts (reference table with usages), the complete fish alias/function reference, and a troubleshooting section built from real rollout lessons (Docker ≥ 29 containerd-store export bug incl. orphaned-overlay-mount aftermath, nginx pid-file reload trap, NAT bind-IP, split-horizon DNS, `db_sslmode`, `127.0.0.1:` port binding). ReadMe.md links the guide prominently and gains a "Scripts at a Glance" usage table (DE + EN).
- ngx-conf-wizard.sh v1.0.0/v1.1.0: interactive YAML config builder for nginx-set-conf — all 19 templates, entry-by-entry loop with validation, append/overwrite with backup, local-IP display with warning on non-local bind IPs (NAT), optional deploy at the end.
- pg-local-deploy.sh v1.2.0: optional self-signed SSL for the PostgreSQL container (server.crt/server.key in PGDATA, RSA-4096, 10 years, idempotent) — mirrored in the Semaphore playbook (`pg_ssl` extra var).

### Changed
- pg-local-deploy.sh v1.2.1: version prompt shows a current example (16.14) plus the Docker Hub tag-search URL.
- fr-local-deploy.sh: default volume base `/opt/fast-report`, current image-tag example.

### Fixed
- bootstrap.sh v1.7.0: pin the classic overlay2 storage driver on fresh Docker ≥ 29 installs (`/etc/docker/daemon.json`) — the containerd image store's export is broken for large builds (moby/moby#52431: `ref … locked: unavailable`, or hollow images missing even `/bin/sh`). Existing installs are never switched automatically; a warning with the manual remediation path is printed instead.
- odoo.conf v16/v18/v19: revert `db_sslmode` to `prefer` — `require` (from the 14.07 security review) broke database creation against every standard PostgreSQL container without SSL.
- getScripts.py v9.7.3: install for root in sudo-spawned root shells (`SUDO_COMMAND` detection) — operators working via `sudo su` previously got the fish config installed into the admin user's home instead of `/root`.
- deploy-nginx-base.sh v1.1.0: surface nginx reload failures (previously swallowed — old config silently stayed live) and repair an empty `/run/nginx.pid` from systemd's MainPID before reloading; internal `SCRIPT_VERSION` aligned with the header.

## Repository Security Review & Hardening (14.07.2026)

Full-repository security review (Python, Shell/Fish, Docker/config) with fixes applied across all severities.

### Added
- pg-local-deploy.sh / fr-local-deploy.sh: password input now shows one `*` per typed character (with backspace), so the number of entered characters is visible while the secret itself stays hidden (`_read_masked`). Same masking added to fr-local-deploy.sh registry-token input and restore-zip.sh password fallback.

### Changed
- fr-local-deploy.sh **[CRITICAL]**: removed the shared "baked default" secrets (JWT signing key, MD5 admin hash, bcrypt superuser hash) — they were identical across all deployments and would be an auth-bypass if the repo is readable. When no override and no existing appsettings.json is present, admin/superuser passwords and the JWT key are now generated **randomly per deployment** (`secrets`) and shown once in the final banner. When the superuser hash is needed and `bcrypt` is missing from the system Python, the script now provisions it automatically in a cached **uv venv** (`~/.cache/fr-local-deploy/venv`) instead of aborting.
- update_docker_odoo.py v5.3.1 **[HIGH]**: `db_password_via_env` now defaults to **true** — the DB password goes via `-e PGPASSWORD` instead of the `docker run` argv (previously visible in `ps aux`). Example YAMLs document the flag.
- bin/boot v2.2.0/v2.3.0 (v16/v18/v19): container entrypoint now whitelists `start|update|neutralize`; arbitrary arguments are no longer executed as root.
- build_odoo.py v2.3.0 (v16/v18/v19): `unzip` runs without `shell=True` (+ CSV filename validation); TLS downloads enforce `cert_reqs=CERT_REQUIRED` with certifi.
- odoo.conf (v16/v18/v19): `db_sslmode = require`; v19 gains a `proxy_access_token` placeholder. Dockerfiles: `ADD` → `COPY`.
- syspatch.fish v1.3.0: dropped the unconfirmed `docker volume prune -f` (could irreversibly delete data volumes of stopped containers); prunes only dangling images now.

### Fixed
- fr-local-deploy.sh **[CRITICAL/HIGH]**: appsettings.json (contains the JWT key in cleartext) now `chmod 0600`; `docker login --password-stdin` and stdin/WGETRC-based basic auth instead of credentials in argv; whitelist validation for container name and image tag (Compose-YAML injection).
- pg-local-deploy.sh v1.1.0 **[MEDIUM]**: whitelist validation for DB user/name; compose file created via `umask 077` (no world-readable TOCTOU window); docker-run fallback uses `--env-file` instead of `-e` for the password.
- container2backup.py v4.7.1 **[HIGH]**: the backup password is masked in log output — the gpg-less 7z fallback no longer writes the cleartext password into the cron log.
- restore-zip.sh v2.1.0: DB password resolved from `PGPASSWORD` env → positional arg (warns) → masked prompt, instead of a plain positional argument visible in `ps aux`; GPG-decrypted dump written with `umask 077`.
- getScripts.py v9.7.2 / proxy_config.py: `no_proxy` is validated before being written into the sourced fish startup file (command-injection); missing `requests.get` timeouts added; predictable `/tmp` download paths replaced with `tempfile.mkstemp`; jammy APT repo over HTTPS.

## Live Version Checks & Fail2Ban Audit Polish (11.06.2026)

### Changed
- getScripts.py v9.5.0: all GitHub/PyPI latest-version lookups (ctop, fastfetch, zoxide, bat, 7zip, pypi_*) now query the live API first; the 24h cache is only used as a fallback when the API is unreachable. Previously `ups` was blind to releases published within a day (e.g. ctop 0.8.7 was ignored while 0.8.6 was still cached). Resilience preserved, freshness restored; GitHub calls without a timeout now use `timeout=15`.
- server_hardening.py v1.8.0: Fail2Ban UFW bans (banaction=ufw, rules commented `by Fail2Ban`) are now reported as **info** with banned IP and jail name instead of "Unbekannte Regel" warnings — the per-ban noise was hiding real configuration drift. All other unexpected UFW rules keep warning as before.

### Fixed
- hardening_config: the four nginx Fail2Ban jails pointed at `/var/log/fail2ban_nginx-*.log` — files nothing ever writes. `--apply` therefore auto-disabled them on every run while the audit kept counting them as errors (unfixable loop). They now parse the real host-nginx logs (`error.log` / `access.log` for bad-request). security_headers: dropped deprecated `X-XSS-Protection` (removed from security.conf v1.3), added `Content-Security-Policy` + `Permissions-Policy` so the audit matches the deployed header policy.

## nightly-cleanup in Standard-Cron (11.06.2026)

### Changed
- nightly-cleanup.sh is now part of the standard maintenance setup: deployed to `/root` by getScripts.py (v9.4.0) and scheduled daily at **04:30** in `/etc/cron.d/myodoo-maintenance` (setup-maintenance-cron.sh v1.2.0) — deliberately after the 02:00 backup window so a container restart can never hit a running backup. Log rotation was already in place. The installer now also warns when the legacy standalone `/etc/cron.d/nightly-cleanup` (old manual instructions, 03:00) is present, which would cause duplicate runs. NIGHTLY_CLEANUP.md (DE+EN) rewritten for the standard path; the manual `/usr/local/bin` install remains documented as an alternative.

## Script Review Follow-up (11.06.2026)

### Added
- restore-zip.sh v2.0.0: Multi-format restore with automatic detection — supports every format container2backup.py produces: `.zip`, `.7z`, `.7z.gpg` (GPG decrypt with passphrase prompt), `.tar.gz`, `.tar.zst`. Previously only `.zip` was supported although `7z` is the backup default. New guards: required inputs are rejected when empty (an empty DB name could previously expand `rm -rf` to the backup root), and the cleanup step can no longer delete `/opt/backups/docker/` itself.

### Fixed
- nginx-cert-guard.py v1.1.0: bracketed IPv6 listeners (`[::1]:443`) are no longer misreported as unresolvable (would have quarantined healthy vhosts); rollback now matches quarantined files by exact path instead of `server_name` (a duplicate server_name could restore vhosts quarantined manually before the run); quarantine report now reads the domain from the renamed file (was read from the no-longer-existing pre-rename path).
- server_hardening.py v1.7.0: banner printed v1.5.0 while the header said v1.6.0 (now a single `SCRIPT_VERSION` constant); defective/empty YAML config now exits with a clear message instead of an `AttributeError` traceback; changing the SSH port now warns loudly when the new port is missing from the UFW rules (lockout guard).
- ssl-renew.sh v1.3.0: if even the final nginx fallback start fails, the script now exits 2 with a clear error instead of exiting 0 with nginx down.
- nightly-cleanup.sh v1.1.0: `POSTGRES_PATTERN` anchors the `db` tokens (`^db-`, `-db$`) — bare `-db`/`db-` also matched containers like `redis-db-cache`; `/var/log/nightly-cleanup.log` added to myodoo-maintenance.logrotate (grew unbounded).
- getScripts.py v9.3.1: removed ghost entry `container2backup_zstd.py` from `copy_scripts()` (file no longer exists).

### Removed (orphaned)
- `config/backup_config.yaml`, `config/backup_credentials.yaml`(+`.example`): leftovers of a pre-`.env` architecture, read by no script; the credentials file was tracked despite its own "NEVER commit" notice (placeholder only, no leak). `.gitignore` now blocks `config/backup_credentials.yaml` permanently.
- `scripts/docker-clean-logs.sh`: unversioned 4-liner with unquoted `rm $(...)`; the `cleandlog` alias never used it (truncates log files directly).

### Docs
- README_BackUp.md, ReadMe.md, .env.example: encryption sections rewritten for GPG/`.7z.gpg` (incl. `gpg -d` restore steps and gnupg dependency), version references refreshed, `db_password_via_env` documented, `pip3 install` replaced with PEP-668-compliant apt packages.

## Security Hardening & IONOS Compatibility (11.06.2026)

### Fixed
- getScripts.py v9.2.0: Fish OBS repo setup no longer requires gnupg (minimal images like IONOS Debian 13 ship without it). The signing key is written as ASCII-armored `.asc`; a failed key download no longer leaves apt broken system-wide (rollback + self-healing of half-configured repos + fallback to the Debian fish package).
- bootstrap.sh v1.6.0: Generates the `en_US.UTF-8` locale on minimal images (IONOS) — eliminates the perl/apt `setlocale` warnings on every command.
- Dockerfiles/v18-odoo: `FROM` pointed at `myodoo/prepare-v16:25.02.24-3.11.11` (copy-paste error). Now `myodoo/prepare-v18:26.05.19-3.13.13`; v19 raised to `myodoo/prepare-v19:26.05.19-3.13.13`.

### Security (project audit follow-up)
- getScripts.py v9.3.0 + scripts/lib: starship, zoxide and uv are no longer installed via `curl … | sh` pipes running unreviewed remote code as root — they now use official GitHub release binaries/.deb packages (same pattern as ctop/fastfetch/7zz). Fisher bootstrap is pinned to the latest tagged release instead of the moving main branch. Fish OBS repo URL switched to https (existing http `.list` files are migrated on the next run).
- container2backup.py v4.6.0: Encrypted backups now use GPG (AES-256, passphrase via fd) producing `.7z.gpg` — the former `7zz -p<password>` exposed the backup password in the process list. Decrypt: `gpg -d backup.7z.gpg > backup.7z`. Falls back to 7z AES (with a loud warning) when gnupg is missing. The `rsync.commands` YAML list now only accepts the rsync binary (no generic root command runner).
- update_docker_odoo.py v5.2.0: New per-container option `db_password_via_env: true` passes the DB password via `PGPASSWORD` environment (docker `-e` forwarding) instead of `--db_password=` in argv (visible in `ps`). Requires images built from 11.06.2026 (boot scripts now whitelist PGPASSWORD across `su`); default remains the legacy argv mode for older images.
- restore-zip.sh v1.4.0: `PGPASSWORD` is forwarded via the environment instead of appearing in the `docker exec` argv.
- requirements: CVE-affected pins raised in prepare-18/prepare-19 (Jinja2 3.1.6, Werkzeug 3.0.6, Pillow 10.4.0/11.3.0, requests 2.32.5, urllib3 1.26.20/2.5.0) and custom libs modernized (pycryptodome 3.23.0, oauthlib 3.3.1, bleach 6.4.0, pandas 2.2.3, numpy 1.26.4, holidays 0.69, xmltodict 0.15.1, pypandoc 1.17, python-docx 1.2.0, pdfminer.six 20260107, msal 1.37.0). Root requirements.txt: requests>=2.32.0, PyYAML>=6.0.2.

## nginx OCSP Stapling Removal (28.05.2026)

### Changed
- nginx/nginx.conf v1.4: Disabled `ssl_stapling` / `ssl_stapling_verify` (with explanatory comment). Let's Encrypt retired OCSP in May 2025; renewed LE certificates no longer carry an OCSP responder URL, so `nginx -t` started logging one warning per certificate at every startup/reload and stapling did nothing useful. Re-enable only if switching to a CA that still issues OCSP-bearing certificates. To apply on a server: `ups` + `sudo /root/deploy-nginx-base.sh` (which will back up the prior nginx.conf before installing the new one).

## Maintenance Cron Follow-up (28.05.2026)

### Changed
- setup-maintenance-cron.sh v1.1.0: After installing `/etc/cron.d/myodoo-maintenance` the script now scans root's user-crontab (`crontab -l -u root`) for legacy entries referencing the managed scripts (`container2backup.py`, `ssl-renew.sh`, `cleanup-weblogs.py`, `nginx-cert-guard.py`) and warns about them — these would otherwise run **in addition** to the cron.d jobs (e.g. backups firing twice a day). Read-only: the script never edits the user crontab (it may contain unrelated operator entries); removal is left to the operator via `sudo crontab -e -u root`. README_BackUp.md updated accordingly.

## nginx Base Rollout & Config Hygiene (27.05.2026)

### Added
- deploy-nginx-base.sh v1.0.0: Rolls out the shared nginx files every vhost depends on — `nginxconfig.io/security.conf`, `nginxconfig.io/general.conf`, `html/custom_50x.html` — to `/etc/nginx`, so a missing `include` can no longer make `nginx -t` fail and take the whole server down on rollout. Also replaces `nginx.conf` safely: backup + `nginx -t` + automatic rollback on failure. Idempotent; `--no-main-conf`, `--dry-run`, `--src`/`--dest`. Deployed to /root by getScripts.py; referenced as a next step in bootstrap.sh (v1.4.2).

### Changed
- nginx/nginxconfig.io/security.conf v1.3: removed deprecated `X-XSS-Protection`; activated an Odoo-tuned `Content-Security-Policy` (ws/wss for longpolling, `frame-ancestors 'self'`). This file is now the single source of truth for security headers.
- nginx/nginx.conf v1.3: removed the duplicate security-header block (headers are not inherited once a child block sets its own — the http-level copy was dead and divergent) and the dead `error_page /404.html` / `/50x.html` directives (vhosts set `/custom_50x.html` themselves).
- nginx/nginxconfig.io/general.conf v1.1: removed the redundant per-vhost `gzip` (it is configured globally in nginx.conf).

## nginx Outage Protection (27.05.2026)

### Added
- nginx-cert-guard.py v1.0.0: Prevents a full nginx outage when a customer's (sub)domain stops pointing at the server. `--reconcile [--start]` brings nginx up at renewal and quarantines only the broken vhost (missing `ssl_certificate` file, or an old `listen <domain>:443` whose host no longer resolves) instead of letting one bad vhost block the whole server; includes a mass-failure guard with rollback so a global fault never causes a blind shutdown. `--check [--apply]` proactively detects drifted domains via DNS and disables them after `GUARD_FAIL_THRESHOLD` confirmed runs (guards against DNS glitches / Cloudflare-fronted domains via a confirmation counter + `GUARD_IGNORE_DOMAINS`). `--list` / `--restore <domain>` for inspection and recovery. SMTP alert mail via `smtplib`.
- Maintenance cron: daily proactive `nginx-cert-guard.py --check --apply` at 23:50, just before the cert renewal; `/var/log/nginx-cert-guard.log` added to logrotate.
- `.env.example`: `ALERT_*` (SMTP relay) and `GUARD_*` (server IPs, ignore list, thresholds) keys.

### Changed
- ssl-renew.sh v1.2.0: nginx is restarted via `nginx-cert-guard.py --reconcile --start` (post-hook + safety net) instead of a bare `systemctl start nginx`, so a single broken vhost can no longer take the whole server down. Falls back to `systemctl start nginx` when the guard is absent.
- getScripts.py: deploys `nginx-cert-guard.py` to /root.

## Server Provisioning & Hardening (27.05.2026)

### Added
- bootstrap.sh v1.4.x: Out-of-the-box initializer for fresh Debian 12/13 and Ubuntu 20.04/22.04/24.04/26.04 — installs Docker CE, nginx, certbot, UFW (disabled), fail2ban baseline, and unattended-upgrades; self-installs to `/opt`, idempotent, every stage toggleable via env var
- server_hardening.py v1.5.0: Config-driven audit/apply hardening tool (`hardening_config.yaml`) covering UFW, fail2ban, SSH, sysctl, sysctl_persist, kernel module blacklist, Docker daemon, auto-updates, auditd, AIDE, nginx, and port modules; lockout-safe SSH swap (atomic after `sshd -t`), dynamic `ALLOWED_IP_<n>` allowlist, detailed `--help`
- dist-upgrade-debian.sh v1.0.0: Guided, phased Debian major release upgrade (e.g. bookworm → trixie) with apt-source backup and reboot prompt; refuses to run on Ubuntu
- setup-maintenance-cron.sh v1.0.0 + myodoo-maintenance.cron/.logrotate: Declarative `/etc/cron.d/` maintenance jobs (backup 02:00/14:00, daily cert renewal, daily DSGVO weblog purge) plus weekly logrotate; idempotent with `--remove`
- bootstrap.sh: certbot (Let's Encrypt client) installation step

### Changed
- ssl-renew.sh v1.1.0: Renew via certbot `--pre-hook/--deploy-hook/--post-hook` — nginx is only bounced when a certificate is actually due (no more unconditional weekly downtime); own logging and an "nginx never left down" safety net
- syspatch.fish v1.2.0: Rebuild the AIDE baseline after a system update; pass `--config` explicitly (AIDE 0.18+ on Debian trixie ships no compiled-in default config)
- getScripts.py v9.0.8/v9.0.9: Switch the 7-Zip download to the `ip7z/7zip` GitHub mirror (fixes 404 on stale pinned URLs), robust 7zz version parsing, and restore the default-shell prompt
- getScripts.py: copy_scripts deploys the new maintenance scripts/templates to `/root`

### Fixed
- container2backup.py v4.5.1: Guard the path-issue confirmation prompt with `sys.stdin.isatty()` — under cron (no TTY) it now aborts cleanly instead of raising `EOFError`
- .gitignore: Remove a corrupted line so `scripts/.env` is reliably ignored
- dist-upgrade-debian.sh: Validate codenames against `^[a-z][a-z0-9]*$` before interpolating into the sed rewrite
- server_hardening.py v1.4.1: Apply AIDE excludes even when a database already exists (prevents the 30+ min Docker-host scan); literal numeric strings no longer int-cast into Docker daemon.json

## Security Hardening (21.04.2026)

### Added
- cleanup-weblogs.py v2.0.0: Atomic log rotation via `nginx -s reopen` (SIGUSR1), fcntl lock against concurrent runs, opt-in cache clearing via `--clear-cache`, backup cleanup restricted to `*.bak` files

### Changed
- container2backup.py v4.5.0: Validate `db_name`, `db_user`, `sql_container`, `data_container` against `[A-Za-z0-9_.-]+` at config-load time; skip invalid entries instead of aborting
- getScripts.py v9.0.7: Cache layer migrated from pickle to JSON

### Fixed
- [H1] container2backup.py: Eliminate all `shell=True` subprocess calls (filestore extract, zip/gzip/zstd compression) — replace with list-form arguments, `Popen` pipelines, and `cwd=` parameter. Closes command-injection vector via YAML-controlled identifiers.
- [H2] scripts/lib/cache.py + getScripts.py: Replace unsafe `pickle.load` with `json.load`; enforce cache-key allowlist (`[A-Za-z0-9._-]+`) to prevent path traversal from cache directory. Existing pickle caches self-heal on first read.

## Security Hardening (17.03.2026)

### Added
- HEALTHCHECK directive for all Odoo Dockerfiles (v16, v18, v19) using wget --spider on /web/health

### Fixed
- [H1] restore-zip.sh: Fix shell injection via unquoted variables, broken bash syntax on lines 205/233, add input validation and set -euo pipefail
- [H2] check_dockerimage_odoo.py: Replace os.system() with subprocess.run() argument lists, add regex validation for Docker image references
- [H3] container2backup.py: Replace shell=True rsync execution with shlex.split() argument parsing
- [H4] getScripts.py, proxy_config.py, dns_optimizer.py: Replace all `echo | sudo tee` shell injection patterns with subprocess.run(input=) (8 locations)

## Version 9.0.0 (26.02.2026)

### Changed
- Migrate CLI tool manager from pipx to uv (`uv tool install/upgrade`)
- Auto-update uv on every run (`uv self update`)
- Auto-upgrade all installed uv tools on every run (`uv tool upgrade --all`)
- Replace all pipx functions with uv equivalents in getScripts.py and package_manager.py
- Rename packages.txt section header from `# PIPX packages` to `# UV tool packages`
- Remove pipx from system packages (uv is installed via curl, not apt)

### Fixed
- Backward compatibility: parser still accepts legacy `# PIPX packages` section header

### Migration
- pipx is automatically uninstalled if still present (after uv tools are installed)
- All pipx-managed tools are migrated to uv tool management

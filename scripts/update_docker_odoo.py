#!/usr/bin/python3
# -*- coding: utf-8 -*-
# This script performs an update of an Odoo database in a Docker container
# Version 5.32.0
# Date 18.12.2026
##############################################################################
#
#    Shell Script for Odoo, Open Source Management Solution
#    Copyright (C) 2014-now Equitania Software GmbH(<http://www.equitania.de>).
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################
import os
import re
import sys
import time
import yaml
import json
import atexit
import shlex
import shutil
import platform
import logging
import argparse
import subprocess
from os.path import expanduser, isdir, isfile, join
import threading

# On a terminal the date repeats on every line of a run that takes minutes,
# and this script's own messages should line up with the indented child
# output. A log file keeps the full timestamp - there the date matters.
IS_TTY = sys.stdout.isatty()

# A terminal left in raw mode by a child stops translating '\n' into CR+LF:
# every following line then starts in the column where the previous one ended,
# producing a staircase. 'docker run -t' does exactly this to the client's
# terminal, which is why the batch runs below no longer ask for a TTY. Leading
# every write with a carriage return repairs the damage should it happen
# anyway, and is a no-op in normal cooked mode. Never in a log file, where it
# would only leave stray ^M bytes.
CR = "\r" if IS_TTY else ""

# Set up logging - Default to WARNING level
logging.basicConfig(
    level=logging.WARNING,  # Default to WARNING level now
    format=(f'{CR}  %(asctime)s %(levelname)-5s %(message)s' if IS_TTY
            else '%(asctime)s - %(levelname)s - %(message)s'),
    datefmt='%H:%M:%S' if IS_TTY else None,
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

##############################################################################
# Output formatting
#
# Two writers share stdout: this script's own messages (via logging) and the
# verbatim output of child processes (docker build, odoo update, helper
# scripts). Child lines already carry their own timestamp and log level, so
# they are passed through unchanged instead of being wrapped in a second
# '<date> - INFO - ' prefix. Progress spinners only run on a TTY - under cron
# their carriage returns would end up in the log file.
##############################################################################

# Kept in sync with the header comment above. Printed at the start of every run
# so a pasted log says which version produced it — the single most common
# question when a report comes back from a server.
SCRIPT_VERSION = "5.32.0"
SCRIPT_DATE = "18.12.2026"

# Set by --no-cache. A module-level flag rather than another parameter through
# process_container(): the build is six call levels below the argument parser,
# and this switch is reached for on a bad day, not on a normal one.
BUILD_NO_CACHE = False

# Set by --release-file (5.25.0): the release this run installs, handed over by
# ownerp_pull_update.py from the release manager's pull job. When set, the
# release manager download (check_dockerimage_odoo.py + release.txt) is skipped
# and this file becomes the build folder's release.file. Module-level for the
# same reason as BUILD_NO_CACHE. (Not RELEASE_FILE: that is the file name.)
RELEASE_FILE_OVERRIDE = None

# Set by --modules / --install (5.30.0): which modules the database update of
# this run touches, as (update, install) - two lists of module names, either
# possibly empty. None means no selection: the update runs '--update=all' as it
# always did and the docker run command stays byte-identical. Handed to the
# container as ODOO_UPDATE_MODULES / ODOO_INSTALL_MODULES, which bin/boot
# 2.6.0 (v16/v18) / 2.9.0 (v19) turn into --update= / --init=. Module-level for
# the same reason as BUILD_NO_CACHE.
MODULE_SELECTION = None

# What a module name may look like, here and in bin/boot. The names end up in
# a 'su -c' command line inside the container, so nothing else gets through.
MODULE_NAME_RE = re.compile(r'^[A-Za-z0-9_]+$')

# Printed by bin/boot >= 2.6.0 / 2.9.0 before an update run. Its absence means
# the image carries an older boot, which ignores the selection and updates
# every module (and installs nothing).
MODULE_SELECTION_CONFIRMATION = "module selection:"

# Odoo logs this when -u/-i names a module it does not know, and then carries on
# with exit status 0 - a typo would otherwise be reported as a successful update
# that touched nothing.
ODOO_INVALID_MODULE_MARKER = "invalid module names, ignored"

# A release file names files, never paths: base URL, image, kernel zip, modules.
_RELEASE_IMAGE_RE = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9_./-]*:[a-zA-Z0-9_.-]+$')
_RELEASE_NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.+-]*\.zip$')

# Column at which the dots of a compact step line end
STEP_WIDTH = 44

# Width of a section header line
SECTION_WIDTH = 64

# How many errors are repeated as a recap when a command fails
ERROR_RECAP_LIMIT = 10

# Every warning and error of the whole run, collected so the closing block can
# list them in one place. Without it the only way to find out whether a run of
# a dozen containers had problems is scrolling back through twenty minutes of
# build output — and with filtered output the lines are printed live but still
# sit between the step lines of every other container.
RUN_ISSUES = []                      # list of (context, level, text)

# Named so a collected line can say where it came from. Set by print_section
# (container) and run_step/run_stream (the individual step).
CURRENT_SECTION = ""
CURRENT_STEP = ""

# Cap for the closing block: a broken module update can emit hundreds of
# identical warnings, and a recap that scrolls is no better than no recap.
ISSUE_RECAP_LIMIT = 40

# Leading "HH:MM:SS <pid> LEVEL " columns of an already formatted line, stripped
# before comparing two messages for the recap — otherwise the same warning
# counts as new on every repetition purely because of its timestamp.
ISSUE_KEY_RE = re.compile(r'^\d{2}:\d{2}:\d{2}\s+\d+\s+\S+\s+|^\S+\s+')


# Minimum number of lines that must have scrolled past the last error before
# repeating it is worth anything - otherwise the recap sits directly below the
# line it repeats
ERROR_RECAP_DISTANCE = 20


##############################################################################
# Run log
#
# The console output is deliberately lossy: without -v every INFO line of a
# twenty-minute update is dropped, and what is left scrolls away. That is the
# right trade-off while watching a run and the wrong one afterwards, when the
# question is what a cron job did at three in the morning. The file written
# here keeps the whole run - steps, timings and every child line regardless of
# level - next to the instance it belongs to.
#
# It is a convenience, never a precondition: a folder that cannot be written to
# costs the log, not the update. Every function here swallows its own I/O
# errors for that reason.
##############################################################################

# Every log file written this run, listed once at exit.
RUN_LOG_FILES = []

_RUN_LOG_HANDLE = None

# The build folder is the build context, so a year of daily logs would be sent
# to the daemon on every build. The repository's .dockerignore has excluded
# them since the filestore backups made the context huge - but that file is the
# customer's and is distributed by nothing, so an installation may have none.
LOG_IGNORE_PATTERN = "*.log"

# How long a run log is kept, in days. Override per installation with
# 'defaults.log_retention_days' in docker2update.yaml, or per instance with
# 'log_retention_days' on the container. 0 disables the cleanup entirely.
DEFAULT_LOG_RETENTION_DAYS = 90

# The only names prune_run_logs() will ever delete. Deliberately not a glob on
# '*.log': this folder belongs to the customer and may hold logs of their own.
# The timestamp doubles as the age - the file name is what the run wrote, while
# an mtime can be changed by anything that touches the file afterwards.
RUN_LOG_NAME_RE = re.compile(r'^update_(\d{8}_\d{6})\.log$')


def ensure_log_ignored(build_dir):
    """Keep the run logs out of the build context."""
    path = join(build_dir, ".dockerignore")
    try:
        existing = ""
        if isfile(path):
            with open(path, encoding="utf8") as handle:
                existing = handle.read()
            # A commented-out pattern excludes nothing, so compare the whole
            # stripped line rather than searching for the text.
            if any(line.strip() == LOG_IGNORE_PATTERN
                   for line in existing.splitlines()):
                return
        with open(path, "a", encoding="utf8") as handle:
            if not existing:
                handle.write("# Run logs written by update_docker_odoo.py. This folder is the\n"
                             "# build context - without this line they would be sent to the\n"
                             "# daemon on every build.\n")
            elif not existing.endswith("\n"):
                handle.write("\n")
            handle.write(LOG_IGNORE_PATTERN + "\n")
    except OSError as exc:
        logger.warning(f"Could not update {path}: {exc}")


def resolve_log_retention(config, container):
    """Days to keep run logs: container setting, else defaults, else built-in.

    An unusable value falls back to the default rather than raising - a typo in
    the YAML must not be able to stop an update, and refusing to delete is the
    safe direction. A negative value is read as 'disabled'.
    """
    defaults = (config or {}).get('defaults') or {}
    for source in ((container or {}), defaults):
        if 'log_retention_days' not in source:
            continue
        # Present but empty reads as 'not configured', the same way the rest of
        # the YAML is treated. 0 does NOT - it is the explicit 'never delete'.
        value = source.get('log_retention_days')
        if value is None or value == "":
            continue
        try:
            days = float(value)
        except (TypeError, ValueError):
            logger.warning(f"Ignoring unusable log_retention_days: {value!r}")
            return DEFAULT_LOG_RETENTION_DAYS
        return max(0, days)
    return DEFAULT_LOG_RETENTION_DAYS


def prune_run_logs(build_dir, retention_days, keep=None):
    """Delete run logs in build_dir older than retention_days.

    Only files whose name this script produced itself are candidates - the
    folder is the customer's and may hold logs of their own. Directories are
    skipped, subfolders are not searched, and the log of the running update is
    never a candidate no matter what the clock says.

    Args:
        keep: Path that must survive regardless of its age.

    Returns:
        int: Number of files removed.
    """
    if not retention_days or retention_days <= 0:
        return 0
    cutoff = time.time() - retention_days * 86400
    removed = 0
    try:
        names = os.listdir(build_dir)
    except OSError:
        return 0
    for name in names:
        match = RUN_LOG_NAME_RE.match(name)
        if not match:
            continue
        path = join(build_dir, name)
        if not isfile(path) or (keep and os.path.abspath(path) == os.path.abspath(keep)):
            continue
        try:
            written = time.mktime(time.strptime(match.group(1), "%Y%m%d_%H%M%S"))
        except ValueError:
            # A name that matches the pattern but holds an impossible date is
            # not ours to interpret, let alone delete.
            continue
        if written >= cutoff:
            continue
        try:
            os.remove(path)
            removed += 1
        except OSError as exc:
            logger.warning(f"Could not remove old run log {path}: {exc}")
    return removed


def open_run_log(build_dir, container_name, header_lines=(), retention_days=None):
    """Start the run log for one container in its build folder.

    Returns:
        str: Path of the log file, or None when it could not be created.
    """
    global _RUN_LOG_HANDLE
    close_run_log()
    if not isdir(build_dir):
        logger.warning(f"No run log: build folder not found: {build_dir}")
        return None
    path = join(build_dir, time.strftime("update_%Y%m%d_%H%M%S.log"))
    try:
        _RUN_LOG_HANDLE = open(path, "w", encoding="utf8")
    except OSError as exc:
        logger.warning(f"No run log: {exc}")
        return None
    ensure_log_ignored(build_dir)
    run_log_write(f"update_docker_odoo.py {SCRIPT_VERSION} ({SCRIPT_DATE})")
    run_log_write(f"container: {container_name}")
    run_log_write(f"started:   {time.strftime('%d.%m.%Y %H:%M:%S')}")
    for line in header_lines:
        run_log_write(line)
    RUN_LOG_FILES.append(path)
    # After opening, so the new file is protected by 'keep' and the result is
    # recorded in the log that reports it.
    removed = prune_run_logs(build_dir, retention_days, keep=path)
    if removed:
        message = (f"retention: removed {removed} run log(s) older than "
                   f"{retention_days:g} day(s)")
        run_log_write(message)
        logger.info(message)
    return path


def run_log_write(text):
    """Append one line to the run log. A no-op when no log is open.

    Flushes on every line: a run killed mid-build must still leave behind
    everything up to the moment it died - that is when the file matters most.
    """
    if _RUN_LOG_HANDLE is None:
        return
    try:
        # The carriage returns that repair a terminal left in raw mode would
        # only be stray ^M bytes here.
        _RUN_LOG_HANDLE.write(text.replace("\r", "") + "\n")
        _RUN_LOG_HANDLE.flush()
    except (OSError, ValueError):
        pass


def close_run_log():
    """Finish the current run log, if any."""
    global _RUN_LOG_HANDLE
    if _RUN_LOG_HANDLE is None:
        return
    try:
        _RUN_LOG_HANDLE.write(
            f"\nfinished:  {time.strftime('%d.%m.%Y %H:%M:%S')}\n")
        _RUN_LOG_HANDLE.close()
    except (OSError, ValueError):
        pass
    _RUN_LOG_HANDLE = None


def print_run_log_files():
    """Name the log files this run produced.

    Registered with atexit rather than printed from the summary block, so an
    interrupted or failed run - the case where the file is worth the most -
    still says where to look.
    """
    close_run_log()
    if not RUN_LOG_FILES:
        return
    print(f"\n{CR}run log{'s' if len(RUN_LOG_FILES) > 1 else ''}:")
    for path in RUN_LOG_FILES:
        print(f"{CR}  {path}")
    sys.stdout.flush()


atexit.register(print_run_log_files)


##############################################################################
# Run history
#
# One JSON line per container run, in the operator's home rather than in a
# build folder: the point of this file is the view across all instances, which
# is exactly what a per-instance log cannot give. Written by the runner and not
# by its callers, so runs started classically or from cron are recorded too.
#
# It is a convenience, never a precondition. Every function here swallows its
# own I/O errors - a history that cannot be written costs a log line, not an
# update.
##############################################################################

HISTORY_FILE = join(expanduser("~"), "update-history.jsonl")

HISTORY_TS_FORMAT = "%Y-%m-%dT%H:%M:%S"

# How long an entry is kept, in days. Override with
# 'defaults.history_retention_days' in docker2update.yaml. 0 keeps everything.
DEFAULT_HISTORY_RETENTION_DAYS = 365


def resolve_history_retention(config):
    """Days to keep history entries: defaults block, else built-in.

    An unusable value falls back to the default rather than raising, the same
    way resolve_log_retention() treats one: a typo in the YAML must not be able
    to stop an update, and refusing to delete is the safe direction.
    """
    defaults = (config or {}).get('defaults') or {}
    value = defaults.get('history_retention_days')
    # Present but empty reads as 'not configured'. 0 does NOT - it is the
    # explicit 'never delete'.
    if value is None or value == "":
        return DEFAULT_HISTORY_RETENTION_DAYS
    try:
        days = float(value)
    except (TypeError, ValueError):
        logger.warning(f"Ignoring unusable history_retention_days: {value!r}")
        return DEFAULT_HISTORY_RETENTION_DAYS
    return max(0, days)


def read_history(path=None, limit=None):
    """Return history entries, newest first.

    A line that cannot be parsed is skipped rather than reported: the only way
    one gets there is a write cut short by a crash, and the reader's job is to
    survive that, not to explain it.
    """
    entries = []
    try:
        with open(path or HISTORY_FILE, encoding="utf8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        return []
    entries.reverse()
    return entries[:limit] if limit else entries


def write_history(entry, path=None, retention_days=DEFAULT_HISTORY_RETENTION_DAYS):
    """Append one entry, dropping what has expired. Never raises.

    The file is rewritten through a temp file and os.replace() so a crash
    mid-write cannot leave a truncated history behind - the old file stays
    intact until the new one is complete.
    """
    path = path or HISTORY_FILE
    try:
        cutoff = (time.time() - retention_days * 86400) if retention_days else None
        kept = []
        try:
            with open(path, encoding="utf8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    if cutoff is None:
                        kept.append(line)
                        continue
                    try:
                        written = time.mktime(time.strptime(
                            json.loads(line).get("ts", ""), HISTORY_TS_FORMAT))
                    except (ValueError, TypeError, AttributeError):
                        # An entry we cannot date is not ours to delete.
                        kept.append(line)
                        continue
                    if written >= cutoff:
                        kept.append(line)
        except OSError:
            pass  # no history yet, or unreadable - either way, start fresh

        kept.append(json.dumps(entry, ensure_ascii=False, sort_keys=True))
        tmp = f"{path}.tmp"
        with open(tmp, "w", encoding="utf8") as handle:
            handle.write("\n".join(kept) + "\n")
        os.replace(tmp, path)
    except OSError as exc:
        logger.warning(f"Could not write run history: {exc}")


def history_entry(container, comment, success, warnings, errors, duration, log_path):
    """Build the history line for one finished container run.

    Kept apart from write_history() so the classification - which is the only
    judgement in the whole file - can be asserted without touching the disk.
    """
    if not success:
        result = "failed"
    elif errors:
        result = "errors"
    elif warnings:
        result = "warnings"
    else:
        result = "ok"
    return {
        "ts": time.strftime(HISTORY_TS_FORMAT),
        "container": container.get('container_name', 'unknown'),
        "database": container.get('database_name', ''),
        "mode": container.get('type', ''),
        "comment": comment or "",
        **({"modules": module_selection_label(MODULE_SELECTION)}
           if MODULE_SELECTION is not None else {}),
        "result": result,
        "warnings": warnings,
        "errors": errors,
        "duration_s": int(duration),
        "log": log_path or "",
        "script_version": SCRIPT_VERSION,
    }


def note_issue(level, text):
    """Record a warning or error for the closing block."""
    context = " · ".join(part for part in (CURRENT_SECTION, CURRENT_STEP) if part)
    RUN_ISSUES.append((context, level, text))

# Odoo log line: "2026-08-03 17:25:26,102 12 WARNING ? odoo.tools.config: ..."
ODOO_LOG_RE = re.compile(
    r'^(?P<date>\d{4}-\d{2}-\d{2})\s+(?P<time>\d{2}:\d{2}:\d{2}),\d+\s+'
    r'(?P<pid>\d+)\s+(?P<level>[A-Z]+)\s+(?P<db>\S+)\s+(?P<rest>.*)$'
)

# Log line of a nested python helper: "2026-08-03 19:25:26,103 - INFO - ..."
PY_LOG_RE = re.compile(
    r'^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2},\d+\s+-\s+(?P<level>[A-Z]+)\s+-\s+'
    r'(?P<rest>.*)$'
)

# Shortened level names so the passthrough columns stay aligned
LEVEL_ALIASES = {'WARNING': 'WARN', 'CRITICAL': 'CRIT'}

ERROR_LEVELS = {'ERROR', 'CRITICAL', 'FATAL'}
WARNING_LEVELS = {'WARNING', 'WARN'}


def _level_bucket(level):
    """Map a raw log level name onto ERROR / WARNING / INFO."""
    level = level.upper()
    if level in ERROR_LEVELS:
        return 'ERROR'
    if level in WARNING_LEVELS:
        return 'WARNING'
    return 'INFO'


# Lines that read like a warning and describe a correct state. Kept as a
# deliberately short, exact-substring list: every entry here is a warning the
# recap will never show again, so it has to be a line whose harmlessness is
# established, not merely assumed.
#
# update-ca-certificates runs `openssl rehash` over /etc/ssl/certs, where Debian
# also keeps the bundle ca-certificates.crt. rehash needs exactly one
# certificate per file and skips the bundle, saying so on every single run -
# including the runs that reported "2 added, 0 removed" and whose certificates
# then verified an LDAP connection. Counting it would put a permanent warning in
# the recap of every build that touches the trust store.
BENIGN_CHILD_NOISE = (
    'rehash: warning: skipping ca-certificates.crt',
)


def classify_line(line):
    """Determine the log level of a child-process line and format it for display.

    The level is taken from the line's actual log-level field (Odoo format or
    the '<ts> - LEVEL - msg' python format) instead of scanning the whole line
    for substrings like ' ERROR '. A module name, a file path or a translated
    string containing that word must not turn an INFO line into an error.

    Only lines without any recognisable log format fall back to a conservative
    content check, and only an explicit 'error:'/'warning:' marker counts.

    Args:
        line: Raw line as read from the child process

    Returns:
        tuple: (level, display) - level is 'ERROR', 'WARNING' or 'INFO';
               display is the text to print (redundant date dropped, this
               script's own timestamp never added).
    """
    stripped = line.rstrip()

    match = ODOO_LOG_RE.match(stripped)
    if match:
        level = match.group('level')
        display = (f"{match.group('time')} {match.group('pid'):>5} "
                   f"{LEVEL_ALIASES.get(level, level):<5} "
                   f"{match.group('db')} {match.group('rest')}")
        return _level_bucket(level), display

    match = PY_LOG_RE.match(stripped)
    if match:
        level = match.group('level')
        display = f"{LEVEL_ALIASES.get(level, level):<5} {match.group('rest')}"
        return _level_bucket(level), display

    if any(noise in stripped for noise in BENIGN_CHILD_NOISE):
        return 'INFO', stripped

    lower = stripped.lower()
    if lower.startswith('error') or lower.startswith('exception') or 'error: ' in lower:
        return 'ERROR', stripped
    if lower.startswith('warning') or 'warning: ' in lower:
        return 'WARNING', stripped
    return 'INFO', stripped


class ModuleProgress:
    """Progress of an Odoo module update, read from Odoo's own log lines.

    Odoo logs 'Loading module <name> (<index>/<count>)' at INFO for every
    module it updates. Without -v those lines never reach the screen, but
    run_command() still reads them - so the quiet display can show how far the
    update is instead of only that something is alive.

    The count can grow while the update runs (base is loaded alone as '1/1',
    a module installed along the way extends the graph), so the largest count
    seen is the total and the lone base pass is not shown as a full bar.
    """

    LINE_RE = re.compile(r'Loading module (\S+) \((\d+)/(\d+)\)')
    # Logged once after the last module; registry checks, view validation and
    # translations still follow and can take minutes
    LOADED_MARK = 'odoo.modules.loading: Modules loaded.'
    BAR_WIDTH = 24
    MIN_BAR_WIDTH = 8

    def __init__(self):
        self.index = 0
        self.total = 0
        self.name = ""
        self.loaded = False

    def feed(self, line):
        """Take one child-process line; lines without progress are ignored."""
        match = self.LINE_RE.search(line)
        if match:
            index, total = int(match.group(2)), int(match.group(3))
            if total <= 1 and self.total <= 1:
                return
            self.total = max(self.total, total)
            self.index = min(index, self.total)
            self.name = match.group(1)
            self.loaded = False
        elif self.total and self.LOADED_MARK in line:
            self.loaded = True

    def render(self, msg, frame, columns, unicode_ok=True):
        """Return the progress line, or None while no module has been seen.

        The line never exceeds columns - 1: it is redrawn with a carriage
        return, and a wrapped line would leave a copy behind on every frame.
        """
        if not self.total:
            return None
        fill, empty = ("█", "░") if unicode_ok else ("#", "-")
        done, counter, name = self._state()
        limit = max(columns - 1, 1)

        def line(width, with_name):
            filled = width * done // self.total
            text = f"{msg} [{fill * filled}{empty * (width - filled)}] {counter} {frame}"
            return f"{text} {name}" if with_name else text

        for width, with_name in ((self.BAR_WIDTH, True), (self.BAR_WIDTH, False),
                                 (self.MIN_BAR_WIDTH, False)):
            text = line(width, with_name)
            if len(text) <= limit:
                return text
        text = line(self.BAR_WIDTH, True)
        if len(line(self.BAR_WIDTH, False)) <= limit:
            return text[:limit]  # only the module name is cut
        return f"{msg} {counter} {frame}"[:limit]

    def _state(self):
        """(finished, counter text, name) for the bar."""
        if self.loaded:
            # The module being loaded is not done yet, the bar only fills
            # completely once Odoo reports the last one loaded
            return self.total, f"{self.total}/{self.total}", "finishing"
        return self.index - 1, f"{self.index}/{self.total}", self.name


class ArchiveProgress(ModuleProgress):
    """Progress of the release download in the 'cache release archives' step.

    odoo_build_cache.py sync (1.9.0) prints 'Fetching <archive> (<n>/<total>)'
    before every archive the host cache does not hold yet. On a first run that
    is the whole release, and the step used to show nothing at all for minutes:
    an operator took it for a hang and cancelled the run while the download was
    still going. The counter says how many archives are still to come; a warm
    cache prints no such line, and the step keeps the bare spinner.
    """

    LINE_RE = re.compile(r'^Fetching (\S+) \((\d+)/(\d+)\)$')

    def feed(self, line):
        """Take one line of the sync; lines without progress are ignored."""
        match = self.LINE_RE.search(line)
        if match:
            self.total = int(match.group(3))
            self.index = min(int(match.group(2)), self.total)
            self.name = match.group(1)

    def _state(self):
        done = self.index - 1
        return done, f"{done}/{self.total}, {self.total - done} left", self.name


def _stdout_takes_unicode():
    """Whether the terminal encoding can carry the bar's block characters."""
    try:
        "█░".encode(sys.stdout.encoding or "ascii")
        return True
    except (UnicodeError, LookupError):
        return False


def format_duration(seconds):
    """Format a duration as '42s' or '3m12s'."""
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    return f"{seconds // 60}m{seconds % 60:02d}s"


def print_section(title, rune='─'):
    """Print a section header.

    Args:
        title: Section name, e.g. the container name
        rune: Line character - the closing summary uses a different one so it
              is distinguishable from a container section at a glance
    """
    global CURRENT_SECTION
    CURRENT_SECTION = title
    prefix = f"{rune * 2} {title} "
    padding = max(3, SECTION_WIDTH - len(prefix))
    print(f"\n{CR}{prefix}{rune * padding}")
    run_log_write(f"\n{prefix}{rune * padding}")
    sys.stdout.flush()


def print_step(label, status, duration=None):
    """Print a compact one-line step result: 'label ......... ok (94s)'."""
    dots = '.' * max(3, STEP_WIDTH - len(label))
    suffix = f" ({format_duration(duration)})" if duration is not None else ""
    print(f"{CR}  {label} {dots} {status}{suffix}")
    run_log_write(f"  {label} {dots} {status}{suffix}")
    sys.stdout.flush()


def print_issue_recap():
    """List every warning and error of the run in one closing block.

    Runs regardless of -v: without it, finding out whether a run had problems
    means scrolling back through the whole log. Identical lines from the same
    step are collapsed with a count — a single broken module update can emit
    the same warning hundreds of times, and a recap that scrolls is no better
    than none.
    """
    if not RUN_ISSUES:
        return

    # Collapse repeats of the same message. The key drops the leading
    # timestamp/pid/level columns: the same warning emitted a hundred times
    # differs only in its timestamp, and keeping them apart would defeat the
    # whole point of the block. The first occurrence is what gets shown, so
    # its timestamp still says when the problem started.
    collapsed = {}                       # key -> [context, level, text, count]
    for context, level, text in RUN_ISSUES:
        key = (context, level, ISSUE_KEY_RE.sub('', text))
        if key in collapsed:
            collapsed[key][3] += 1
        else:
            collapsed[key] = [context, level, text, 1]

    errors = [entry for entry in collapsed.values() if entry[1] == 'ERROR']
    warnings = [entry for entry in collapsed.values() if entry[1] == 'WARNING']

    total_errors = sum(entry[3] for entry in errors)
    total_warnings = sum(entry[3] for entry in warnings)
    print_section(f"warnings & errors: {total_errors} error(s), "
                  f"{total_warnings} warning(s)", rune='═')

    # One heading per step, errors before warnings within it. Listing all
    # errors first instead would repeat the heading for every step that has
    # both.
    context_order = {}
    for entry in collapsed.values():
        context_order.setdefault(entry[0], len(context_order))
    entries = sorted(collapsed.values(),
                     key=lambda e: (context_order[e[0]], e[1] != 'ERROR'))

    shown = 0
    last_context = None
    for context, level, text, count in entries:
        if shown >= ISSUE_RECAP_LIMIT:
            remaining = len(entries) - shown
            print(f"{CR}  ... and {remaining} more (run with -v for the full log)")
            break
        if context != last_context:
            print(f"{CR}  {context or 'run'}:")
            last_context = context
        suffix = f"  ({count}x)" if count > 1 else ""
        print(f"{CR}    {LEVEL_ALIASES.get(level, level):<5} {text}{suffix}")
        shown += 1
    sys.stdout.flush()


def print_section_summary(label, warnings, errors, duration):
    """Print the closing line of a container section."""
    print(f"{CR}  → {label}: {warnings} warning(s), {errors} error(s), "
          f"{format_duration(duration)}")
    sys.stdout.flush()

# Default configuration
home_path = expanduser("~")
# First check if config file exists in current directory, then fall back to home directory
current_dir_config = "docker2update.yaml"
home_config = join(home_path, "docker2update.yaml")
default_config_file = current_dir_config if isfile(current_dir_config) else home_config
git_path = "https://rm.ownerp.io/staff/v"
build_script = "-muster/build_odoo.py"
check_script = "-muster/check_dockerimage_odoo.py"

# Proxy support: recognised keys for the optional YAML proxy blocks and the
# marker file written by getScripts.py first-run setup (KEY=VALUE lines).
PROXY_KEYS = ('http_proxy', 'https_proxy', 'no_proxy')
# Options that steer the script and never become environment variables.
PROXY_OPTION_KEYS = ('bypass_intranet',)
PROXY_MARKER_FILE = join(home_path, '.getscripts_proxy')

# What bypasses the proxy on every host, unless bypass_intranet is false:
# loopback, mDNS and the three private address ranges - every Docker network
# lives in the last two. The host's own addresses and its DNS search domains
# are added at run time (see augment_no_proxy). A domain suffix in no_proxy
# never matches an IP address, and listing IPs by hand is what went wrong at
# a customer on 14.09.2026: FastReport configured as http://192.168.1.50:8899,
# '.intra…' listed, the IP not, every report 503 from the proxy.
INTRANET_NO_PROXY = ('localhost', '127.0.0.1', '::1', '.local',
                     '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')
RESOLV_CONF_FILES = ('/run/systemd/resolve/resolv.conf', '/etc/resolv.conf')

# Local source for build_odoo.py / check_dockerimage_odoo.py / bin files:
# the myodoo-docker repository clone that getScripts.py keeps up to date.
# Overridable via 'defaults: dockerfiles_source:' in docker2update.yaml.
DEFAULT_DOCKERFILES_SOURCE = join(home_path, 'myodoo-docker', 'Dockerfiles')

# Check if we are running on macOS or Linux
is_macos = platform.system() == 'Darwin'

def expand_path(path):
    """Expand environment variables and ~ in paths."""
    if not path:
        return path
    # First expand the standard HOME variable with ~
    expanded_path = os.path.expanduser(path)
    # Then expand any other environment variables
    expanded_path = os.path.expandvars(expanded_path)
    return expanded_path

def selected_container_names(args):
    """Flatten -s into a list of names; empty when the flag was not given.

    Both spellings are accepted because both are natural: repeating the flag is
    what a script does, a comma-separated list is what a person types.
    """
    names = []
    for value in (getattr(args, 'specific_container', None) or []):
        names.extend(part.strip() for part in str(value).split(',') if part.strip())
    return names


def container_matches_selection(container, selected):
    """Whether this container takes part in the run.

    An explicit selection wins over 'active'. Naming a container is a deliberate
    act; skipping it because the YAML has it parked is the opposite of what was
    asked - `doup -s live-odoo` on a parked entry is somebody who knows it is
    parked and wants it updated anyway.
    """
    if selected:
        return container.get('container_name') in selected
    return bool(container.get('active', True))


def split_module_names(values):
    """Flatten repeated, comma-separated --modules/--install values.

    Order is kept and duplicates collapse, so the log shows what was typed.
    """
    names = []
    for value in values or []:
        for part in str(value).split(','):
            part = part.strip()
            if part and part not in names:
                names.append(part)
    return names


def module_selection_from_args(args):
    """Return (selection, problem) for --modules/--install.

    selection is None when neither flag was given (the full update as always),
    otherwise (update, install) as two lists. problem is an error text or None.
    Everything here is checked before the first container is touched: a typo
    found after the build would come after the old container was removed.
    """
    modules_given = getattr(args, 'modules', None) is not None
    install_given = getattr(args, 'install', None) is not None
    if not modules_given and not install_given:
        return None, None
    update = split_module_names(getattr(args, 'modules', None))
    install = split_module_names(getattr(args, 'install', None))
    if modules_given and not update:
        return None, "--modules needs at least one module name"
    if install_given and not install:
        return None, "--install needs at least one module name"
    bad = [name for name in update + install if not MODULE_NAME_RE.match(name)]
    if bad:
        return None, ("not a module name: " + ", ".join(bad)
                      + " (letters, digits and _ only; separate names with commas)")
    if 'all' in install:
        return None, "--install all is refused: it would install every module of the release"
    if 'all' in update and len(update) > 1:
        update = ['all']  # 'all' already covers every other name
    return (update, install), None


def module_selection_problem(config, selected, update_type_override):
    """Why --modules/--install cannot run against this selection, or None.

    -s is required: which modules exist differs per instance, and a selection
    meant for one database should never reach every active one by default.
    Type M updates no database at all, so a module list there would silently
    do nothing.
    """
    if not selected:
        return ("--modules/--install need the container(s) named with -s "
                "(e.g. -s live-odoo)")
    for container in config.get('containers') or []:
        if container.get('container_name') not in selected:
            continue
        effective = update_type_override or container.get('type')
        if effective == 'M':
            return (f"{container.get('container_name')}: type M updates no database, "
                    "so --modules/--install would do nothing - add --type F")
    return None


def module_selection_env(selection):
    """The docker run -e arguments that hand the selection to bin/boot.

    An empty update list is passed as an empty value on purpose: bin/boot reads
    'unset' as all and 'empty' as no --update at all (install only). The
    install list is always passed too, empty or not, so a value set anywhere
    else (an ENV line in a customer Dockerfile) can never install modules
    nobody asked for in this run.
    """
    if selection is None:
        return ""
    update, install = selection
    return (f"-e ODOO_UPDATE_MODULES={','.join(update)} "
            f"-e ODOO_INSTALL_MODULES={','.join(install)} ")


def module_selection_label(selection):
    """Short text for the section header and the run log, '' without one."""
    if selection is None:
        return ""
    update, install = selection
    parts = []
    if update:
        parts.append("update " + ",".join(update))
    if install:
        parts.append("install " + ",".join(install))
    return " · ".join(parts)


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Update Odoo Docker containers based on YAML configuration.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  python3 update_docker_odoo.py                       # Use default config file
  python3 update_docker_odoo.py -c my_config.yaml     # Use custom config file
  python3 update_docker_odoo.py -v                    # Verbose output
  python3 update_docker_odoo.py -s live-odoo          # Update only specified container
  python3 update_docker_odoo.py -s live-odoo,test-odoo  # Update several containers
  python3 update_docker_odoo.py -s live-odoo --type F   # Override the YAML 'type' once
  python3 update_docker_odoo.py -s live-odoo --comment "eq_stock"   # Note it in the log/history
  python3 update_docker_odoo.py -s live-odoo --modules eq_stock      # Update one module, not all
  python3 update_docker_odoo.py -s live-odoo --install eq_new        # Install a module, update nothing else
  python3 update_docker_odoo.py -s live-odoo --modules all --install eq_new   # Both
  python3 update_docker_odoo.py --validate            # Only validate config, don't update
  
Configuration File Format (YAML):
  containers:
    - active: true
      type: "F"                                   # F=Full, M=Module, N=Neutralize
      delay_time: 30                              # Seconds to wait after restart
      container_name: "live-odoo"                 # Docker container name
      database_name: "live_db"                    # Odoo database name
      port: "127.0.0.1:11000"                     # HTTP port mapping
      longpolling_port: "127.0.0.1:12000"         # Longpolling port mapping
      dockerfile_path: "/path/to/dockerfile/dir/" # Where Dockerfile is located
      docker_image_name: "odoo/live"              # Image name to build
      db_user: "user"                             # Database username
      db_password: "password"                     # Database password
      db_password_via_env: true                   # Pass password via PGPASSWORD env, not argv
                                                  # (hidden from ps; needs image >= 11.06.2026)
      db_host: "db-host"                          # Database hostname/IP
      volume: "--network net -v /path:/data"      # Raw docker run flags (-v, --dns, ...)
      odoo_version: "16"                          # Odoo version for scripts
      translate: "Y"                              # Load translations? Y/N
      proxy:                                      # Optional: per-container proxy override
        http_proxy: "http://proxy.local:3128"
      pre_build_files:                            # Optional: copied into dockerfile_path
        - source: "/opt/customer/eq_custom"       #   file OR directory
          target: "custom-addons/"                #   relative to dockerfile_path (default ".")

  defaults:                                       # Optional global section
    proxy:                                        # wget downloads, docker build (env + --build-arg)
      http_proxy: "http://proxy.local:3128"       #   AND the container (docker run -e), so Odoo
      https_proxy: "http://proxy.local:3128"      #   reaches services.odoo.com. Fallback order without
      no_proxy: "fr-server"                       #   this block: container proxy > defaults.proxy >
      bypass_intranet: true                       #   environment vars > ~/.getscripts_proxy.
                                                  #   The intranet bypasses the proxy by itself:
                                                  #   localhost, ::1, .local, 10/8, 172.16/12,
                                                  #   192.168/16, the host's own IPs and the DNS
                                                  #   search domains (host + --dns-search) are added
                                                  #   to no_proxy at run time. List only what that
                                                  #   misses: short hostnames and zones outside the
                                                  #   search list. bypass_intranet: false turns it off
    dockerfiles_source: "~/myodoo-docker/Dockerfiles"  # Local source for build_odoo.py /
                                                  #   check_dockerimage_odoo.py / bin files
                                                  #   (default shown; kept current via 'ups')

Note: Container DNS is inherited from the host - Docker copies /etc/resolv.conf
      into every container, filtering loopback addresses. Set explicit
      "--dns <ip>" and "--dns-search <zone>" in 'volume' only when an instance
      needs different resolvers than its host, which is the case on servers
      with an internal DNS zone (AD domain, LDAP, internal hostnames).
      Build scripts are synced from the local myodoo-docker repository (newer
      version header wins); the release-manager wget only runs as fallback.
      Base image pulls are done by the Docker daemon itself - configure its proxy
      via getScripts.py --proxy-check (systemd drop-in), not in this file.
'''
    )
    
    parser.add_argument('-c', '--config', 
                        default=default_config_file,
                        help=f'Path to configuration YAML file (default: {default_config_file})')
    
    parser.add_argument('-v', '--verbose', 
                        action='store_true',
                        help='Increase output verbosity')
    
    parser.add_argument('-s', '--specific-container', action='append', metavar='NAME',
                        help='Update only the named container. Repeatable, and '
                             'accepts a comma-separated list. A named container '
                             'runs even when its "active" is false.')

    parser.add_argument('--type', dest='update_type', choices=['M', 'F', 'N'],
                        help="Runtime override of the container's 'type' for this "
                             "run. The YAML file is not modified.")

    parser.add_argument('--modules', action='append', metavar='NAMES',
                        help='Update only these modules instead of all of them '
                             '(Odoo -u). Repeatable, and accepts a comma-separated '
                             'list; "all" is the full update. Needs -s and a type '
                             'that updates the database (F or N). The image is '
                             'still rebuilt; modules that depend on a named one are '
                             'updated with it. Before anything is stopped the '
                             'database is asked: a module that is not installed '
                             'is refused (Odoo would skip it silently) - use '
                             '--install.')

    parser.add_argument('--install', action='append', metavar='NAMES',
                        help='Install these modules (Odoo -i). Repeatable, '
                             'comma-separated. Without --modules nothing else is '
                             'updated; add "--modules all" to update everything '
                             'as well. A module that is already installed is '
                             'refused before anything is stopped (Odoo 16/18 '
                             'would reload it in init mode, which can overwrite '
                             'noupdate records). Needs -s and type F or N.')

    parser.add_argument('--comment', metavar='TEXT',
                        help='Recorded in the run log header and the run history')

    parser.add_argument('--no-cache',
                        action='store_true',
                        help='Build without the BuildKit cache. Needed when a '
                             'cached build exports an image with no filesystem '
                             '- usually an on-access virus scanner (e.g. Sophos) '
                             'holding BuildKit mounts open on /var/lib/docker.')

    parser.add_argument('--release-file', metavar='PATH',
                        help='Install exactly this release instead of asking the '
                             'release manager: base URL, image, kernel zip and '
                             'module zips, one per line (the release.file format). '
                             'Needs exactly one -s. Written by ownerp_pull_update.py.')

    parser.add_argument('--validate',
                        action='store_true',
                        help='Only validate the configuration without performing updates')
    
    return parser.parse_args()

# What Odoo logs when it cannot bring a database up on the image's code. Each of
# these means the instance will not serve, whatever the exit status says: an
# entrypoint before bin/boot 2.5.0 / 2.8.0 dropped Odoo's status and exited 0,
# and on 30.09.2026 a run with 'Failed to initialize database' in its output
# was reported as 'update odoo ... ok' and counted as a successful update.
ODOO_LOAD_FAILURE_MARKERS = (
    "Failed to initialize database",
    "Failed to load registry",
)


# Printed under a failed update. The old container is already gone at that
# point (it is removed after the new image was built and verified, right before
# the database update), so nothing serves until the next successful run - which
# the operator has to know without reading the code.
UPDATE_FAILED_ADVICE = (
    "    '{container}' is NOT running: the update of its database failed, so the\n"
    "    container was not started. Fix the cause named above (full log below),\n"
    "    then run the update again."
)

# Printed under a failed build. Since v5.27.0 the build comes first, so the
# instance was not touched - the operator must not go looking for an outage
# that did not happen, nor assume the update went through.
BUILD_FAILED_KEPT_ADVICE = (
    "    '{container}' was not touched: the new image did not build, so the\n"
    "    instance keeps running on its previous image and was NOT updated.\n"
    "    Fix the cause named above, then run the update again."
)

# Tag the new image is built under until it has passed verify_built_image().
# Only then does it become :latest, so a failed or hollow build never replaces
# the image the running container came from.
BUILD_CANDIDATE_TAG = "doup-candidate"


def fatal_line_verdict(line):
    """What a fail-marker line means, said in words for the summary."""
    if ODOO_INVALID_MODULE_MARKER in line:
        return ("exit status 0, but Odoo ignored module names it does not know "
                "(nothing was updated for them): " + line)
    return "exit status 0, but Odoo could not load the database: " + line


def update_fail_markers():
    """Fail markers of the Odoo update run for this run's module selection.

    The unknown-name warning only fails a run that named modules: with
    '--update=all' Odoo never logs it.
    """
    if MODULE_SELECTION is None:
        return ODOO_LOAD_FAILURE_MARKERS
    return ODOO_LOAD_FAILURE_MARKERS + (ODOO_INVALID_MODULE_MARKER,)


def check_module_selection_confirmed(output):
    """Return (level, text) when the image ignored the selection, else None.

    bin/boot older than 2.6.0 / 2.9.0 knows nothing of ODOO_UPDATE_MODULES and
    runs '--update=all' - the update succeeds, but not as asked. With modules
    to install that is an error: they were not installed. With an update list
    only it is a warning: more was updated than asked, nothing is missing.
    """
    if MODULE_SELECTION is None:
        return None
    if MODULE_SELECTION_CONFIRMATION in (output or ""):
        return None
    _, install = MODULE_SELECTION
    base = ("the image did not confirm the module selection - its bin/boot is older "
            "than 2.6.0 (v16/v18) / 2.9.0 (v19), so every module was updated")
    if install:
        return 'ERROR', base + " and NOTHING was installed: " + ",".join(install)
    return 'WARNING', base


# Odoo reacts to a module in the wrong state without a word: '-u' on a module
# that is not installed does nothing, and '-i' on an installed one reloads it in
# init mode on Odoo 16/18 (graph.py takes the init flag from the command line),
# which can overwrite records marked noupdate. Odoo 19 ignores the latter, but
# the rule is the same everywhere because it is the same mistake.
MODULE_STATES_PREFIX = "MODULE_STATES "
MODULE_STATES_UPDATABLE = ("installed", "to upgrade")
MODULE_STATES_INSTALLED = ("installed", "to upgrade", "to remove")

# Runs inside the freshly built image with the instance's own volume flags, so
# it reaches the database the same way the update will (network, --add-host,
# DNS). Connection values come from the environment and the password from
# PGPASSWORD, which libpq reads by itself; nothing secret is on the command line.
# No single quote in it: the command wraps it in single quotes.
MODULE_STATES_PROBE = (
    'import json, os, psycopg2; '
    'c = psycopg2.connect(host=os.environ["PROBE_DB_HOST"], '
    'user=os.environ["PROBE_DB_USER"], dbname=os.environ["PROBE_DB_NAME"], '
    'connect_timeout=20); '
    'r = c.cursor(); '
    'r.execute("SELECT name, state FROM ir_module_module WHERE name = ANY(%s)", '
    '(os.environ["PROBE_MODULES"].split(","),)); '
    f'print("{MODULE_STATES_PREFIX}" + json.dumps(dict(r.fetchall())))')

MODULE_CHECK_KEPT_ADVICE = (
    "    '{container}' was not touched: the instance keeps running on its\n"
    "    previous image and its database was NOT updated."
)


def module_names_to_check(selection):
    """Every named module of a selection - 'all' is not a module and not checked."""
    if selection is None:
        return []
    update, install = selection
    names = []
    for name in list(update) + list(install):
        if name != "all" and name not in names:
            names.append(name)
    return names


def module_states_command(image, volume, db_host, db_user, db_name, names):
    """The docker run that reads the modules' states from the database.

    No --name and no -p: the old container still runs and holds both.
    """
    env_args = " ".join(
        f"-e {key}={shlex.quote(value)}" for key, value in (
            ("PROBE_DB_HOST", db_host), ("PROBE_DB_USER", db_user),
            ("PROBE_DB_NAME", db_name), ("PROBE_MODULES", ",".join(names))))
    volume_part = f"{volume} " if (volume or "").strip() else ""
    return (f"docker run --rm -e PGPASSWORD {env_args} {volume_part}"
            f"--entrypoint python3 {image} -c '{MODULE_STATES_PROBE}'")


def parse_module_states(output):
    """Return (states, problem) from the probe's output.

    states is a dict name -> state; a module the database does not know is
    simply absent. problem is set whenever the output gives no clear answer.
    """
    for line in reversed((output or "").splitlines()):
        line = line.strip()
        if line.startswith(MODULE_STATES_PREFIX):
            try:
                states = json.loads(line[len(MODULE_STATES_PREFIX):])
            except ValueError:
                break
            if isinstance(states, dict):
                return states, None
            break
    tail = [line.strip() for line in (output or "").splitlines() if line.strip()]
    reason = tail[-1] if tail else "no output"
    return None, f"could not read the module states from the database ({reason})"


def module_state_refusals(selection, states):
    """Return one line per module whose state does not fit the flag it was given.

    --modules needs an installed module: Odoo skips '-u' on anything else
    without a message. --install refuses an installed one. A name the database
    does not know yet is fine for --install - a new module enters the module
    list only during the update itself; a misspelt one still fails the run there
    ('invalid module names, ignored').
    """
    if selection is None:
        return []
    update, install = selection
    refusals = []
    for name in update:
        if name == "all":
            continue
        state = states.get(name)
        if state in MODULE_STATES_UPDATABLE:
            continue
        if state is None:
            refusals.append(
                f"--modules {name}: the database does not know this module - "
                f"misspelt, or new (then: --install {name})")
        else:
            refusals.append(
                f"--modules {name}: it is '{state}', not installed - Odoo would "
                f"skip it without a word (to install it: --install {name})")
    for name in install:
        state = states.get(name)
        if state in MODULE_STATES_INSTALLED:
            refusals.append(
                f"--install {name}: it is already '{state}' - installing it again "
                "can overwrite records Odoo marks noupdate on Odoo 16/18 "
                f"(to update it: --modules {name})")
    return refusals


def check_module_states(image, volume, db_host, db_user, db_password, db_name):
    """Check the selected modules' states before anything is stopped.

    Returns None when the selection fits the database, else the message to
    stop with. Not knowing counts as a refusal: with --install at stake,
    'could not check' must never pass for 'checked'.
    """
    names = module_names_to_check(MODULE_SELECTION)
    if not names:
        return None
    success, output, *_ = run_command(
        module_states_command(image, volume, db_host, db_user, db_name, names),
        show_output=False, filter_output=True, timeout=180,
        env={"PGPASSWORD": db_password or ""})
    states, problem = parse_module_states(output)
    if states is None:
        if not success:
            problem += " - the image or the database could not be reached"
        return (f"Module check for database {db_name} failed: {problem}.\n"
                "    Nothing was changed. Without the check, a module could be "
                "installed twice or skipped silently.")
    refusals = module_state_refusals(MODULE_SELECTION, states)
    if not refusals:
        return None
    return (f"Module selection does not fit database {db_name}:\n"
            + "\n".join(f"    {line}" for line in refusals))


def run_command(command, show_output=True, filter_output=False, show_progress=False,
                progress_msg=None, timeout=None, env=None, output_indent="    ",
                fail_markers=None, progress_tracker=None):
    """Run a shell command with proper error handling and output filtering.

    Child output is passed through verbatim (only reformatted by
    classify_line) instead of being re-wrapped in this script's log format,
    so every line carries exactly one timestamp - its own.

    Args:
        env: Optional dict of extra environment variables (merged over os.environ),
             e.g. proxy settings for commands that need internet access.
        output_indent: Prefix for passed-through child lines, so they sit
             visually underneath the step that produced them.
        fail_markers: Optional texts that fail the command when one appears in
             its output, even if it exits 0 - see ODOO_LOAD_FAILURE_MARKERS.
        progress_tracker: Optional object with feed(line) and
             render(msg, frame, columns, unicode_ok) - see ModuleProgress. Once
             it has something to show, its line replaces the bare spinner.
    """
    try:
        # Debug only - under -v this echoed the command in front of every
        # step, right above the step line that already names it
        if logger.getEffectiveLevel() <= logging.DEBUG:
            logger.debug(f"Running command: {command}")

        # Set up process with pipes
        process = subprocess.Popen(
            command,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            bufsize=1,  # Line buffered
            env={**os.environ, **env} if env else None
        )
        
        # Collected for the failure recap (warnings are printed live only)
        all_errors = []
        # Lines that carry one of fail_markers
        fatal_lines = []
        # Line bookkeeping, so the recap can tell whether the last error is
        # still on screen or has scrolled away in a long build log
        emitted_lines = 0
        last_error_line = None
        warnings_count = 0
        errors_count = 0
        info_count = 0  # Counter for INFO messages
        
        # Start progress indicator if requested
        progress_thread = None
        stop_progress = False
        progress_lock = threading.Lock()
        spinner_running = False

        def emit(text):
            """Print a child-process line verbatim, indented under its step.

            Deliberately bypasses the logger: the line already carries the
            child's own timestamp and level, and a second '<date> - INFO - '
            prefix only makes the output harder to read.
            """
            nonlocal emitted_lines, spinner_running, stop_progress
            with progress_lock:
                if spinner_running and filter_output:
                    # Filtered output produces a line only for a warning or an
                    # error, so here the output is NOT a progress indicator —
                    # a single warning must not leave the remaining twenty
                    # minutes of a build without any sign of life. Clear the
                    # spinner frame and let it keep drawing afterwards; both
                    # writers hold this lock, so they cannot interleave.
                    sys.stdout.write("\r\033[K")
                elif spinner_running:
                    # Once the child produces output, that output *is* the
                    # progress indicator. Running both means every emitted
                    # line races a half-drawn spinner frame for the cursor.
                    stop_progress = True
                    spinner_running = False
                    sys.stdout.write("\r\033[K")
                sys.stdout.write(f"{CR}{output_indent}{text}\n")
                sys.stdout.flush()
                emitted_lines += 1
        
        # A spinner only makes sense on a terminal - under cron its carriage
        # returns would be written into the log file.
        if show_progress and IS_TTY:
            spinner_running = True

            def show_spinner():
                spinner = "|/-\\"
                idx = 0
                msg = progress_msg or "Processing"
                unicode_ok = _stdout_takes_unicode()
                while not stop_progress:
                    frame = spinner[idx % len(spinner)]
                    bar = None
                    if progress_tracker:
                        bar = progress_tracker.render(
                            msg, frame, shutil.get_terminal_size((80, 24)).columns,
                            unicode_ok)
                    with progress_lock:
                        if bar:
                            # Its length changes with the module name
                            sys.stdout.write(f"\r{bar}\033[K")
                        else:
                            sys.stdout.write(f"\r{msg} {frame} ")
                        sys.stdout.flush()
                    idx += 1
                    time.sleep(0.1)
                # Clear the line when done - unless emit() already took over,
                # in which case it has erased the last frame itself
                with progress_lock:
                    if spinner_running:
                        sys.stdout.write("\r\033[K")
                        sys.stdout.flush()
            
            progress_thread = threading.Thread(target=show_spinner)
            progress_thread.daemon = True
            progress_thread.start()
        
        # Read output line by line
        stdout_lines = []
        stderr_lines = []
        
        def read_pipe(pipe, line_list):
            """Read one child pipe to EOF, classifying and printing as we go.

            Plain blocking reads. The timeout is enforced by the caller's
            process.wait(timeout=...), which kills the process and thereby
            closes this pipe. The previous select()-based loop gave up as
            soon as process.poll() reported an exit - lines still sitting in
            the text buffer at that moment were silently dropped.
            """
            nonlocal warnings_count, errors_count, info_count, last_error_line
            for line in iter(pipe.readline, ''):
                line_list.append(line)
                stripped_line = line.strip()
                
                if not stripped_line:
                    continue
                
                # Level detection and display formatting live in classify_line();
                # see there for why substring matching on the raw line is wrong.
                level, display = classify_line(line)
                if progress_tracker:
                    progress_tracker.feed(stripped_line)
                if fail_markers and any(marker in stripped_line for marker in fail_markers):
                    fatal_lines.append(display)

                # Before any filtering: the console drops INFO without -v, the
                # file keeps everything. Reconstructing a build from a log that
                # was filtered the same way as the screen is impossible.
                run_log_write(f"    {display}")

                if level == 'ERROR':
                    errors_count += 1
                    all_errors.append(display)
                    note_issue(level, display)
                elif level == 'WARNING':
                    warnings_count += 1
                    note_issue(level, display)
                else:
                    info_count += 1
                    # INFO is noise unless the caller asked to see it
                    if filter_output or not (show_output or logger.getEffectiveLevel() <= logging.INFO):
                        continue

                # Errors and warnings always appear - exactly once, here
                emit(display)
                if level == 'ERROR':
                    last_error_line = emitted_lines
        
        # Start threads to read stdout and stderr
        stdout_thread = threading.Thread(
            target=read_pipe,
            args=(process.stdout, stdout_lines)
        )
        stderr_thread = threading.Thread(
            target=read_pipe,
            args=(process.stderr, stderr_lines)
        )

        stdout_thread.daemon = True
        stderr_thread.daemon = True
        stdout_thread.start()
        stderr_thread.start()

        # Wait for process to complete. The readers hit EOF when the process
        # closes its pipes; give them room to drain rather than cutting them
        # off mid-buffer.
        try:
            exit_code = process.wait(timeout=timeout)
            stdout_thread.join(5)
            stderr_thread.join(5)
        except subprocess.TimeoutExpired:
            process.kill()
            stop_progress = True
            if progress_thread:
                progress_thread.join(1)
            logger.error(f"Command timed out after {timeout} seconds")
            return False, "Command timed out", 0, 0, 1  # Return counts with the error
        
        # Stop progress indicator
        stop_progress = True
        if progress_thread:
            progress_thread.join(1)
        spinner_running = False

        stdout_output = "".join(stdout_lines)
        stderr_output = "".join(stderr_lines)
        
        # Errors and warnings have already been printed live, so there is no
        # blanket repeat here. Only a failure gets a short recap, so the cause
        # sits right above the failure message instead of scrolled far up in a
        # 20-minute build log.
        if exit_code != 0:
            logger.error(f"Command failed with exit code {exit_code}")
            scrolled_away = (last_error_line is not None and
                             emitted_lines - last_error_line >= ERROR_RECAP_DISTANCE)
            if all_errors and scrolled_away:
                recap = all_errors[-ERROR_RECAP_LIMIT:]
                omitted = len(all_errors) - len(recap)
                header = f"--- last {len(recap)} error(s)"
                if omitted:
                    header += f", {omitted} earlier one(s) above"
                emit(header + " ---")
                for msg in recap:
                    emit(msg)
            return False, stderr_output, info_count, warnings_count, errors_count
        
        if fatal_lines:
            # Exit status 0, and still not a success. Said in so many words,
            # because the lines themselves have already scrolled past as
            # ordinary errors of a step that was about to be called "ok".
            verdict = fatal_line_verdict(fatal_lines[0])
            logger.error(verdict)
            note_issue('ERROR', verdict)
            emit(verdict)
            return False, stdout_output + stderr_output, info_count, warnings_count, errors_count + 1

        # No success message here - the step line already reports 'ok'. Under
        # -v this used to print 'Command completed successfully with no
        # warnings or errors' in front of every single step.
        return True, stdout_output, info_count, warnings_count, errors_count
    except Exception as e:
        stop_progress = True
        if 'progress_thread' in locals() and progress_thread:
            progress_thread.join(1)
        logger.error(f"Exception running command: {e}")
        return False, str(e), 0, 0, 1  # Return counts with the error

def run_step(label, command, **kwargs):
    """Run a short command and report it as one compact line.

    Output is suppressed unless it contains warnings or errors - for a
    'docker stop' the interesting information is 'did it work and how long
    did it take', not its chatter.

    Returns:
        tuple: Same as run_command (success, output, info, warnings, errors)
    """
    global CURRENT_STEP
    started = time.time()
    kwargs.setdefault('show_output', False)
    kwargs.setdefault('filter_output', True)
    CURRENT_STEP = label
    try:
        result = run_command(command, **kwargs)
    finally:
        CURRENT_STEP = ""
    print_step(label, "ok" if result[0] else "FAILED", time.time() - started)
    return result


def run_stream(label, command, **kwargs):
    """Run a long command whose output is streamed verbatim under a heading.

    Used for docker build and the Odoo update runs, where watching progress
    is the whole point.

    Returns:
        tuple: Same as run_command (success, output, info, warnings, errors)
    """
    global CURRENT_STEP
    started = time.time()
    print(f"{CR}  {label}")
    run_log_write(f"  {label}")
    sys.stdout.flush()
    CURRENT_STEP = label
    try:
        result = run_command(command, **kwargs)
    finally:
        CURRENT_STEP = ""
    print_step(label, "ok" if result[0] else "FAILED", time.time() - started)
    return result


def load_config(config_file):
    """Load configuration from YAML file."""
    try:
        if not isfile(config_file):
            logger.error(f"Configuration file not found: {config_file}")
            return None
            
        with open(config_file, 'r') as f:
            config = yaml.safe_load(f)
            
        if not config or 'containers' not in config:
            logger.error("Invalid configuration file format. 'containers' section is missing.")
            return None
            
        return config
    except yaml.YAMLError as e:
        logger.error(f"Error parsing YAML configuration: {e}")
        return None
    except Exception as e:
        logger.error(f"Error loading configuration: {e}")
        return None

VALIDATOR_SCRIPT = "ownerp_validate.py"


def validator_path():
    """The validator that ships beside this script."""
    return join(os.path.dirname(os.path.abspath(__file__)), VALIDATOR_SCRIPT)


def run_external_validation(config_file):
    """Hand --validate to ownerp_validate.py.

    Returns (handled, exit_code). handled is False when the validator is not
    installed - an older installation keeps the flag it always had, with the
    built-in per-container check behind it, rather than losing it to a hard
    failure.
    """
    validator = validator_path()
    if not isfile(validator):
        logger.warning(
            f"{VALIDATOR_SCRIPT} not found beside this script - falling back "
            "to the built-in configuration check. Run 'ups' to install it.")
        return False, 0
    result = subprocess.run([sys.executable, validator, "--update", config_file])
    return True, result.returncode

def resolve_proxy_settings(config, container):
    """Resolve proxy settings for a container.

    Precedence: per-container 'proxy' block > global 'defaults.proxy' block >
    environment variables > ~/.getscripts_proxy marker file (written by the
    getScripts.py first-run setup). Returns an empty dict when no proxy is
    configured anywhere, so callers behave exactly as before.
    """
    for source_name, block in (
        ('container config', container.get('proxy')),
        ('defaults config', (config.get('defaults') or {}).get('proxy')),
    ):
        if isinstance(block, dict):
            unknown_keys = [key for key in block
                            if key not in PROXY_KEYS and key not in PROXY_OPTION_KEYS]
            if unknown_keys:
                logger.warning(f"Ignoring unknown proxy keys {unknown_keys} in {source_name}")
            proxy = {key: str(block[key]) for key in PROXY_KEYS if block.get(key)}
            if proxy:
                if 'bypass_intranet' in block:
                    proxy['bypass_intranet'] = _is_enabled(block['bypass_intranet'])
                logger.info(f"Using proxy settings from {source_name}")
                return proxy

    proxy = {}
    for key in PROXY_KEYS:
        value = os.environ.get(key) or os.environ.get(key.upper())
        if value:
            proxy[key] = value
    if proxy:
        logger.info("Using proxy settings from environment variables")
        return proxy

    if isfile(PROXY_MARKER_FILE):
        try:
            with open(PROXY_MARKER_FILE, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#') or '=' not in line:
                        continue
                    key, _, value = line.partition('=')
                    if key.strip().lower() in PROXY_KEYS and value.strip():
                        proxy[key.strip().lower()] = value.strip()
        except Exception as e:
            logger.warning(f"Failed to read proxy marker file {PROXY_MARKER_FILE}: {e}")
        if proxy:
            logger.info(f"Using proxy settings from {PROXY_MARKER_FILE}")
    return proxy

def _is_enabled(value):
    """YAML booleans arrive as bool, hand-typed ones as text - both count."""
    if isinstance(value, str):
        return value.strip().lower() not in ('false', 'no', 'off', '0', '')
    return bool(value)

def host_ipv4_addresses():
    """The host's own non-loopback IPv4 addresses, or [] when unknown.

    They go into no_proxy verbatim: CIDR entries are understood by requests
    but not by wget, apt or Python's urllib, and "FastReport next to Odoo on
    the same machine" must work in every one of them."""
    try:
        result = subprocess.run(['hostname', '-I'], capture_output=True, text=True, timeout=5)
        candidates = result.stdout.split() if result.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        candidates = []
    return [ip for ip in candidates
            if re.fullmatch(r'\d{1,3}(?:\.\d{1,3}){3}', ip) and not ip.startswith('127.')]

def host_search_domains():
    """DNS search domains of the host, from systemd-resolved's real file first
    and the stub in /etc second; [] when neither says anything."""
    domains = []
    for path in RESOLV_CONF_FILES:
        try:
            with open(path, encoding='utf-8') as handle:
                for line in handle:
                    parts = line.split()
                    if len(parts) > 1 and parts[0] in ('search', 'domain'):
                        for name in parts[1:]:
                            if name not in domains:
                                domains.append(name)
        except OSError:
            continue
    return domains

def dns_search_from_volume(volume):
    """Zones handed to the container via --dns-search in the raw run flags.
    A customer with an internal DNS zone sets them there, not on the host."""
    if not volume:
        return []
    return re.findall(r'--dns-search[=\s]+([^\s"\']+)', volume)

def augment_no_proxy(proxy_settings, container=None):
    """Return proxy settings whose no_proxy covers the whole intranet.

    Kept in this order: what the YAML says, then INTRANET_NO_PROXY, then the
    host's own addresses, then the DNS search domains of host and container as
    suffixes. Duplicates collapse. bypass_intranet: false in the YAML block
    returns the settings untouched - for the rare network where internal
    traffic must go through the proxy too. Without a proxy there is nothing
    to extend and the input comes back as it is."""
    if not proxy_settings:
        return proxy_settings
    if 'bypass_intranet' in proxy_settings and not _is_enabled(proxy_settings['bypass_intranet']):
        return proxy_settings
    entries = []

    def add(entry):
        entry = entry.strip()
        if entry and entry not in entries:
            entries.append(entry)

    for entry in (proxy_settings.get('no_proxy') or '').split(','):
        add(entry)
    for entry in INTRANET_NO_PROXY:
        add(entry)
    for address in host_ipv4_addresses():
        add(address)
    for domain in host_search_domains() + dns_search_from_volume((container or {}).get('volume')):
        add('.' + domain.lstrip('.'))
    result = dict(proxy_settings)
    result['no_proxy'] = ','.join(entries)
    return result

def build_proxy_env(proxy_settings):
    """Build extra environment variables (lower- and uppercase) for subprocesses
    like wget, or None when no proxy is configured."""
    if not proxy_settings:
        return None
    env = {}
    for key, value in proxy_settings.items():
        if key not in PROXY_KEYS:
            continue
        env[key] = value
        env[key.upper()] = value
    return env

def build_proxy_run_args(proxy_settings):
    """Build 'docker run' -e options (trailing space included) so the Odoo
    process inside the container reaches the internet through the proxy.

    The build-args cover only the RUN steps of the build; Docker deliberately
    keeps them out of the image's ENV. Until 5.19.0 nothing carried the proxy
    into the running container, so on a proxy-only host publisher_warranty
    went out directly and the database could not be registered. Both spellings
    go in: Python's requests reads the lower-case names first, other tools the
    upper-case ones. The image's boot script must whitelist them across
    'su -' (bin/boot >= 2.4.0 / 2.7.0). Returns an empty string when no proxy
    is configured."""
    if not proxy_settings:
        return ""
    args = []
    for key, value in proxy_settings.items():
        if key not in PROXY_KEYS:
            continue
        args.append(f'-e {key}="{value}"')
        args.append(f'-e {key.upper()}="{value}"')
    return " ".join(args) + " "

def drop_builder_cache_before_retry():
    """Empty the builder cache before a retry forced by hollow layers.

    --no-cache tells Docker not to USE the cache; it does not remove it. The
    hollow layers stay on disk and the snapshotter keeps working alongside
    them, which is why building --no-cache alone was not enough on a customer
    server on 26.08.2026 - clearing the cache first and then building without
    it was.

    Deliberately scoped to this one branch: it runs only after hollow layers
    were actually detected, never on an ordinary build. Note that
    `docker builder prune -af` empties the build cache of the WHOLE host, not
    just this image - there is no per-image filter. On a machine that builds
    nothing but Odoo images that costs build time and no data, which is the
    trade being made here.

    Never fatal. A prune that fails must not swallow the retry - the retry is
    the point, the prune only improves its odds.

    Returns:
        tuple: (info, warnings, errors) counted for the run's log statistics
    """
    logger.info("Dropping the builder cache before the retry")
    success, _output, info, warn, err = run_command(
        "docker builder prune -af", show_output=False, filter_output=True,
        timeout=600)
    if not success:
        logger.warning(
            "Could not drop the builder cache - retrying the build anyway")
    return info, warn, err


def build_command_for_attempt(image, attempt, cache_arg="", proxy_build_args=""):
    """Return the `docker build` command line for this attempt.

    The retry exists for hollow layers - usually an on-access virus scanner
    (e.g. Sophos's soapd) holding a BuildKit mount open on /var/lib/docker -
    and hollow layers live in the very cache the first attempt just wrote.
    Reusing it reproduces them: on a customer server on 26.08.2026 the retry
    reported "ok (0s)" and handed back the same unusable image, twice in a row.
    A rebuild that finishes in no time has rebuilt nothing.

    The second attempt therefore starts from nothing and re-pulls the base
    image. That costs a full build - ten to twenty minutes where the first
    attempt took seconds off the cache - which is why the caller says so in the
    warning it prints: an operator who is not told will read the pause as a
    hang.

    Args:
        image: Image name the build tags
        attempt: 1 for the first build, higher for a retry
        cache_arg: Cache flag the first attempt uses (from BUILD_NO_CACHE)
        proxy_build_args: Proxy build-args, already formatted with a trailing space

    Returns:
        str: The complete docker build command
    """
    flags = "--no-cache --pull " if attempt > 1 else cache_arg
    return f"docker build {flags}{proxy_build_args}-t {image} ."


def build_proxy_build_args(proxy_settings):
    """Build 'docker build' --build-arg options (trailing space included) so RUN
    steps inside the image build reach the internet through the proxy.
    Returns an empty string when no proxy is configured."""
    if not proxy_settings:
        return ""
    args = []
    for key, value in proxy_settings.items():
        args.append(f'--build-arg {key}="{value}"')
        args.append(f'--build-arg {key.upper()}="{value}"')
    return " ".join(args) + " "

# The signature of Docker's hollow-layer defect in a FAILED build. The layers
# exist and carry nothing, so the first RUN that needs a shell cannot start -
# which surfaces as a build error naming /bin/sh rather than as a hollow image.
# Same defect, other shape: seen both ways on one server on 17.08.2026.
HOLLOW_BUILD_SIGNATURES = (
    'stat /bin/sh: no such file or directory',
    'runc run failed: unable to start container process',
)

# One retry is worth its seconds, so the advice below is what remains after the
# retry has also failed. Shared by both shapes of the fault.
HOLLOW_IMAGE_ADVICE = (
    "The known cause is an on-access virus scanner (e.g. Sophos's soapd) watching\n"
    "/var/lib/docker: it holds a BuildKit executor mount open, the unmount fails\n"
    "silently, and the leaked mount survives - so the NEXT build step finds a\n"
    "snapshot still in use as another mount's upperdir and exports a layer that\n"
    "carries nothing. It is SPORADIC because it depends on the scanner's timing,\n"
    "not on Docker.\n"
    "\n"
    "A retry was already made, and since v5.17.0 that retry builds from scratch\n"
    "(--no-cache --pull); since v5.18.0 it also empties the builder cache first\n"
    "('docker builder prune -af'). That cure worked on a customer server on\n"
    "26.08.2026 - but neither step touches a scanner that is leaking TODAY's\n"
    "mounts, only yesterday's cache, which is why it does not always help.\n"
    "\n"
    "Fix at the source: exclude /var/lib/docker/ (trailing slash) from on-access\n"
    "scanning in the scanner's own policy - for Sophos: Sophos Central -> Server\n"
    "Threat Protection policy -> Exclusions -> 'File or folder (Linux)'.\n"
    "server-readiness.py checks this automatically (av_docker_exclusion).\n"
    "\n"
    "Until that exclusion is set, a daemon restart only releases the mounts\n"
    "already leaked - it interrupts EVERY container on this host, production\n"
    "included, and the scanner leaks new mounts on the next build, so treat it\n"
    "as a scheduled step, not a quick one:\n"
    "\n"
    "  systemctl restart docker       release the daemon's leaked mounts, then:\n"
    "  <this script> -s <container>   build again\n"
    "\n"
    "Containers with restart=always come back on their own. If it is still\n"
    "hollow after both, check for still-leaked mounts before a reboot:\n"
    "  grep buildkit/executor /proc/1/mountinfo\n"
    "\n"
    "A pinned overlay2 storage driver does NOT prevent this: the fault is in the\n"
    "leaked mounts, not in the image store.")


def build_looks_hollow(output):
    """Whether a FAILED build carries the hollow-layer signature.

    The distinction matters because the retry hangs off it: a Dockerfile error,
    a full disk or a download that timed out must not be retried - that would
    only burn the same minutes twice and delay the real message.
    """
    text = (output or "")
    return any(signature in text for signature in HOLLOW_BUILD_SIGNATURES)


def verify_built_image(image):
    """Check that a freshly built image actually carries a filesystem.

    A HOLLOW image can be exported: the build reports success in seconds
    because every step came from the BuildKit cache, the image has a
    plausible size, and at runtime every single file is missing. The known
    cause is an on-access virus scanner (e.g. Sophos's soapd) holding a
    BuildKit executor mount open on /var/lib/docker past its unmount, which
    leaks it into the root namespace for the next build step to collide with
    (see HOLLOW_IMAGE_ADVICE). The container then restart-loops with

        exec /app/bin/boot: no such file or directory

    which reads like a Dockerfile bug and is not one. Seen on one customer
    server on 16.07.2026 and again on 14.08.2026.

    Since v5.27.0 the image is checked under its candidate tag while the old
    container is still running, so a hollow image is never promoted to :latest
    and the instance stays up on its previous image. Before, the previous image
    was removed ahead of the build and this check could only name the outage.

    The probe runs the image's own entrypoint executable through `test -x`, so
    it fails in both shapes the fault takes: a hollow image has no /bin/sh and
    `docker run` itself refuses, and an image that merely lost its last COPY
    still has a shell but fails the test.

    Args:
        image: Image reference to probe (the candidate tag during an update)

    Returns:
        tuple: (usable, message) - message is empty when usable
    """
    success, output, *_ = run_command(
        f"docker image inspect --format '{{{{index .Config.Entrypoint 0}}}}' {image}",
        show_output=False, timeout=60)
    entrypoint = (output or "").strip().splitlines()
    entrypoint = entrypoint[-1].strip() if entrypoint else ""
    if not success or not entrypoint or not entrypoint.startswith("/"):
        # No entrypoint to probe. Not a verdict on the image: an installation
        # may legitimately drive its container through CMD alone, and refusing
        # to build that would be a worse failure than the one guarded against.
        logger.debug(f"No absolute entrypoint on {image} - skipping the image probe")
        return True, ""

    success, _, *_ = run_command(
        f'docker run --rm --entrypoint /bin/sh {image} -c "test -x {entrypoint}"',
        show_output=False, filter_output=True, timeout=120)
    if success:
        return True, ""

    return False, (
        f"The image {image} was built but does not carry {entrypoint}.\n"
        + HOLLOW_IMAGE_ADVICE.replace(
            "<this script>", os.path.basename(sys.argv[0])))


def candidate_image(image):
    """Return the reference the new image is built and verified under.

    An image name that already carries a tag (odoo/live:18) keeps its
    repository and gets the candidate tag instead; a registry port
    (host:5000/odoo/live) is not mistaken for a tag.
    """
    repository = image
    last = image.rsplit("/", 1)[-1]
    if ":" in last:
        repository = image[: len(image) - len(last)] + last.split(":", 1)[0]
    return f"{repository}:{BUILD_CANDIDATE_TAG}"


def promote_candidate_image(candidate, image):
    """Make the verified candidate the image the instance runs from.

    `docker tag` moves `image` (:latest when untagged) onto the candidate. The
    running container is not affected - it references its image by ID - and
    the previous image, now untagged, is removed by clean_docker_system() once
    the old container is gone. The candidate tag is dropped afterwards; that
    only removes a name, never the image, because `image` still points at it.

    Returns:
        tuple: (promoted, message) - message is empty when promoted
    """
    success, output, *_ = run_command(
        f"docker tag {candidate} {image}", show_output=False, timeout=60)
    if not success:
        return False, (f"Could not tag {candidate} as {image}: "
                       f"{(output or '').strip() or 'docker tag failed'}")
    discard_candidate_image(candidate)
    return True, ""


def discard_candidate_image(candidate):
    """Remove the candidate tag - after a failed build, or once promoted.

    Never fatal and never counted: when no candidate exists (the build failed
    before tagging anything) `docker rmi` fails, and that is the normal case.
    """
    run_command(f"docker rmi {candidate}", show_output=False,
                filter_output=True, timeout=120)


# Run inside the new image as root, with the instance's own volume flags, so it
# sees /opt/odoo/data exactly as Odoo will - bind mount or named volume alike,
# without parsing the raw 'volume' string. Prints one line only when the data
# directory or one of its direct entries belongs to someone other than the
# image's odoo user; a deeper check would walk the whole filestore on every run.
DATA_OWNERSHIP_PROBE = (
    'd=/opt/odoo/data; [ -d "$d" ] || exit 0; '
    'u=$(id -u odoo 2>/dev/null) || exit 0; g=$(id -g odoo); '
    'f=$(find "$d" -maxdepth 1 ! -uid "$u" -print -quit); '
    '[ -z "$f" ] || echo "ownership-mismatch $u:$g $(stat -c %u "$f")"')


def align_data_ownership(image, volume):
    """Hand the data volume to the odoo user of the freshly built image.

    The odoo user's UID became fixed on 07.10.2026 (8069, see the Dockerfiles).
    Before, it was the first free UID of the base image - 1000 on most - so an
    existing data volume belongs to the old number, and the rebuilt image's
    Odoo could no longer write its filestore or sessions. bin/boot cannot fix
    this: it changes ownership only on an EMPTY data directory.

    Runs after the build and before the first start of the new image; the old
    container is already removed, so nothing writes to the data meanwhile. Once
    the volume matches, the probe finds nothing and this costs one short
    'docker run' per update.

    A failed chown is reported as an error but does not abort the update: the
    old container is gone at this point, and a running container with a write
    problem beats no container at all.

    Args:
        image: Image name without a tag (the build tags it as-is)
        volume: The instance's raw docker run volume flags ('' for none)

    Returns:
        tuple: (info_count, warning_count, error_count)
    """
    if not (volume or "").strip():
        return 0, 0, 0              # no volume: the data lives in the container
    run_prefix = f"docker run --rm --user 0 --entrypoint /bin/sh {volume} {image} -c"
    success, output, *_ = run_command(
        f"{run_prefix} '{DATA_OWNERSHIP_PROBE}'",
        show_output=False, filter_output=True, timeout=300)
    if not success:
        message = (f"Could not check the owner of /opt/odoo/data for {image} - "
                   "if Odoo cannot write its filestore after this update, run: "
                   f"docker run --rm --user 0 --entrypoint chown {volume} {image} "
                   "-R odoo:odoo /opt/odoo/data")
        logger.warning(message)
        note_issue("WARNING", message)
        return 0, 1, 0

    match = re.search(r"ownership-mismatch (\d+):(\d+) (\d+)", output or "")
    if not match:
        logger.debug("Data volume already belongs to the image's odoo user")
        return 0, 0, 0

    uid, gid, old_uid = match.groups()
    logger.info(f"Data volume belongs to UID {old_uid}, the image's odoo user is "
                f"{uid} - changing owner (one-time migration)")
    success, *_ = run_stream(
        f"data owner uid {old_uid} -> {uid}",
        f"{run_prefix} 'chown -R {uid}:{gid} /opt/odoo/data'",
        show_output=False, filter_output=True, show_progress=True,
        progress_msg="  changing owner of /opt/odoo/data",
        timeout=7200)       # a filestore of 100+ GB takes a while
    if success:
        return 1, 0, 0
    message = (f"Changing the owner of /opt/odoo/data to {uid}:{gid} failed - "
               "Odoo will not be able to write its filestore. Run by hand: "
               f"docker run --rm --user 0 --entrypoint chown {volume} {image} "
               f"-R {uid}:{gid} /opt/odoo/data")
    logger.error(message)
    note_issue("ERROR", message)
    return 0, 0, 1


def copy_pre_build_files(container, path):
    """Copy customer-specific files/directories into the build folder before docker build.

    Driven by the optional per-container 'pre_build_files' list of
    {source, target} entries; 'target' is relative to dockerfile_path
    (default "."). A missing source is a hard error: building without the
    customer's custom modules would produce a broken image.

    Returns:
        tuple: (success, info_count, warning_count, error_count)
    """
    entries = container.get('pre_build_files') or []
    info_count = 0
    base = os.path.realpath(path)
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get('source'):
            logger.error(f"Invalid pre_build_files entry (needs 'source'): {entry}")
            return False, info_count, 0, 1
        source = expand_path(str(entry['source']))
        target_rel = str(entry.get('target') or '.')
        target_dir = os.path.realpath(join(base, target_rel))
        if target_dir != base and not target_dir.startswith(base + os.sep):
            logger.error(f"pre_build_files target escapes the build folder: {target_rel}")
            return False, info_count, 0, 1
        if not os.path.exists(source):
            logger.error(f"pre_build_files source not found: {source}")
            return False, info_count, 0, 1
        try:
            os.makedirs(target_dir, exist_ok=True)
            destination = join(target_dir, os.path.basename(source.rstrip('/')))
            if isdir(source):
                shutil.copytree(source, destination, dirs_exist_ok=True)
            else:
                shutil.copy2(source, destination)
            logger.info(f"Copied pre-build file: {source} -> {destination}")
            info_count += 1
        except Exception as e:
            logger.error(f"Failed to copy pre-build file {source}: {e}")
            return False, info_count, 0, 1
    return True, info_count, 0, 0

def get_script_version(file_path):
    """Parse '# Version X.Y.Z' from the first lines of a script file.

    Returns:
        tuple: Version numbers as int tuple, or None if not found/readable.
    """
    try:
        with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
            for _ in range(10):
                line = f.readline()
                if not line:
                    break
                match = re.match(r'^#\s*Version\s+(\d+(?:\.\d+)*)\s*$', line.strip())
                if match:
                    return tuple(int(part) for part in match.group(1).split('.'))
    except Exception as e:
        logger.warning(f"Could not read version from {file_path}: {e}")
    return None

def sync_build_scripts(version, path, source_base):
    """Sync build_odoo.py, check_dockerimage_odoo.py and bin/ files from the
    local myodoo-docker repository into the build folder.

    A file is copied only when it is missing in the build folder or the
    repository copy has a NEWER '# Version X.Y.Z' header; files without a
    parsable header are copied when their content differs. Nothing is ever
    deleted from the build folder. The repository itself is kept up to date
    by getScripts.py ('ups'), not here.

    Args:
        version: Odoo version string (e.g. "18")
        path: Build folder of the container (dockerfile_path)
        source_base: Directory containing the v{version}-odoo folders

    Returns:
        tuple: (synced, info_count, warning_count, error_count) - synced is
               False when the source folder is unavailable and the caller
               should fall back to the legacy release-manager download.
    """
    source_dir = join(source_base, f"v{version}-odoo")
    if not isdir(source_dir):
        logger.warning(f"Local Dockerfiles source not found: {source_dir} - "
                       f"falling back to release-manager download")
        return False, 0, 1, 0

    sync_files = ['build_odoo.py', 'check_dockerimage_odoo.py']
    bin_dir = join(source_dir, 'bin')
    if isdir(bin_dir):
        for name in sorted(os.listdir(bin_dir)):
            if isfile(join(bin_dir, name)):
                sync_files.append(join('bin', name))

    info_count = 0
    warning_count = 0
    for rel_name in sync_files:
        source_file = join(source_dir, rel_name)
        target_file = join(path, rel_name)
        if not isfile(source_file):
            logger.warning(f"Missing in Dockerfiles source: {source_file}")
            warning_count += 1
            continue

        reason = None
        if not isfile(target_file):
            reason = "missing in build folder"
        else:
            source_version = get_script_version(source_file)
            target_version = get_script_version(target_file)
            if source_version and target_version:
                if source_version > target_version:
                    reason = ("version " +
                              ".".join(map(str, target_version)) + " -> " +
                              ".".join(map(str, source_version)))
            elif source_version and not target_version:
                reason = "no version header in build folder copy"
            else:
                # No comparable version headers: copy when content differs
                try:
                    with open(source_file, 'rb') as src, open(target_file, 'rb') as dst:
                        if src.read() != dst.read():
                            reason = "content differs"
                except Exception as e:
                    logger.warning(f"Could not compare {rel_name}: {e}")
                    warning_count += 1
                    continue
        if not reason:
            continue

        try:
            target_dir = os.path.dirname(target_file)
            if target_dir:
                os.makedirs(target_dir, exist_ok=True)
            # copy2 preserves the executable bit (bin/boot)
            shutil.copy2(source_file, target_file)
            logger.info(f"Synced {rel_name} from {source_dir} ({reason})")
            info_count += 1
        except Exception as e:
            logger.error(f"Failed to sync {rel_name}: {e}")
            return True, info_count, warning_count, 1

    if info_count == 0:
        logger.info("Build scripts are up to date (local Dockerfiles source)")
    return True, info_count, warning_count, 0

RELEASE_FILE = "release.file"
_KERNEL_VERSION_RE = re.compile(r"odoo-kernel-(\d+)\.")
_URL_VERSION_RE = re.compile(r"/(\d+)\.\d+/?$")


def release_odoo_version(build_dir):
    """Major Odoo version of the release in the build folder, '' when it cannot be told.

    release.file is what the release manager hands out for the access code: the
    download URL, the base image, the kernel archive, then the modules. The
    kernel archive carries the version in its name (odoo-kernel-19.0.-...zip);
    the URL ends in the version folder and serves as the fallback.
    """
    try:
        with open(join(build_dir, RELEASE_FILE), encoding="utf8") as handle:
            rows = [line.split(",")[0].replace(" ", "").strip()
                    for line in handle if line.strip()]
    except (OSError, UnicodeDecodeError):
        return ""
    if len(rows) >= 3:
        match = _KERNEL_VERSION_RE.search(rows[2])
        if match:
            return match.group(1)
    if rows:
        match = _URL_VERSION_RE.search(rows[0])
        if match:
            return match.group(1)
    return ""


def release_version_problem(configured, build_dir, source_base, container_name):
    """Compare odoo_version with the release that is about to be built.

    odoo_version picks the folder the build scripts are synced from. When it
    names another version than the release, the image is built with the wrong
    build script and entrypoint - and until 5.23.0 nothing said so.

    Returns None when both agree or no statement is possible, otherwise
    (level, message). ERROR when the scripts of the release's own version
    exist, so the configuration is simply pointing at the wrong ones; WARNING
    when they do not (no v17-odoo folder: such an instance has to borrow a
    neighbouring version's scripts, and a difference proves nothing).
    """
    configured = str(configured if configured is not None else "").strip().split(".")[0]
    released = release_odoo_version(build_dir)
    if not configured or not released or configured == released:
        return None
    if isdir(join(source_base, f"v{released}-odoo")):
        return "ERROR", (
            f'{container_name}: docker2update.yaml has odoo_version "{configured}", but the release '
            f"for this instance is Odoo {released}. The image would be built with the build "
            f"scripts of version {configured}. Set odoo_version to \"{released}\" (wizup) and run "
            f"the update again - nothing was stopped or removed.")
    return "WARNING", (
        f'{container_name}: docker2update.yaml has odoo_version "{configured}", the release for '
        f"this instance is Odoo {released}. There are no build scripts for version {released}, "
        f"so the ones of version {configured} are used.")


def validate_container_config(container):
    """Validate container configuration."""
    required_fields = [
        'type', 'container_name', 'database_name', 'port', 'longpolling_port',
        'dockerfile_path', 'docker_image_name', 'db_user', 'db_password', 'db_host'
    ]
    
    for field in required_fields:
        if field not in container or not container[field]:
            logger.error(f"Missing required field in container configuration: {field}")
            return False
    
    # Expand and validate dockerfile path
    if 'dockerfile_path' in container:
        container['dockerfile_path'] = expand_path(container['dockerfile_path'])
    
    # Validate update type
    if container['type'] not in ['F', 'M', 'N']:
        logger.error(f"Invalid update type: {container['type']}. Must be 'F', 'M', or 'N'.")
        return False
        
    # Validate Dockerfile path
    if not isdir(container['dockerfile_path']):
        logger.error(f"Dockerfile path does not exist: {container['dockerfile_path']}")
        return False

    # Validate optional pre_build_files block
    pre_build_files = container.get('pre_build_files')
    if pre_build_files is not None:
        if not isinstance(pre_build_files, list):
            logger.error("pre_build_files must be a list of {source, target} entries")
            return False
        for entry in pre_build_files:
            if not isinstance(entry, dict) or not entry.get('source'):
                logger.error(f"Invalid pre_build_files entry (needs 'source'): {entry}")
                return False
            if not os.path.exists(expand_path(str(entry['source']))):
                logger.warning(f"pre_build_files source does not exist (yet): {entry['source']}")

    # Validate optional proxy block
    proxy = container.get('proxy')
    if proxy is not None and not isinstance(proxy, dict):
        logger.error("proxy must be a mapping with http_proxy/https_proxy/no_proxy")
        return False

    return True

def clean_docker_system():
    """Reclaim what a build leaves behind - without touching containers.

    This ran `docker system prune -f` until v5.15.0, which ALSO removes every
    stopped container and unused network on the host, with no project filter of
    any kind. On 17.08.2026 that deleted two of a customer's Odoo containers: one
    had been stopped by hand a minute earlier for a test, and the prune after the
    next build took it with it. A container stopped for any unrelated reason -
    another project, a manual `docker stop`, a crash awaiting diagnosis - goes
    the same way. The repository's own Docker rule forbids exactly that.

    Images and build cache are what a build actually leaves behind, and pruning
    only those reclaims the same space: the 296MB of that run were image layers.
    Networks are deliberately left alone - they free nothing and removing one is
    never worth the risk of taking a network an instance still needs.
    """
    started = time.time()
    total_info = total_warn = total_err = 0
    reclaimed = []
    # The listing itself is noise; the reclaimed space is the one number worth
    # carrying into the step line.
    for label, command in (("images", "docker image prune -f"),
                           ("cache", "docker builder prune -f")):
        success, output, info, warn, err = run_command(
            command, show_output=False, filter_output=True)
        total_info += info
        total_warn += warn
        total_err += err
        if not success:
            print_step("docker prune", f"FAILED ({label})",
                       time.time() - started)
            return total_info, total_warn, total_err
        found = re.search(r'Total reclaimed space:\s*(.+)', output or "")
        if found:
            reclaimed.append(f"{label} {found.group(1).strip()}")
    status = "ok, " + ", ".join(reclaimed) if reclaimed else "ok"
    print_step("docker prune", status, time.time() - started)
    return total_info, total_warn, total_err

def _release_rows(path):
    """The first column of every non-empty line of a release file."""
    with open(path, encoding="utf-8") as handle:
        rows = [line.split(",")[0].replace(" ", "").strip() for line in handle]
    return [row for row in rows if row]


def release_file_problem(path):
    """Why a handed-over release file must not be used, or None.

    Checked before anything is touched: line 1 an http(s) base URL, line 2 an
    image reference, every further line a plain zip file name - no path, so a
    release can never point the build at a file outside the cache.
    """
    if not isfile(path):
        return "file not found"
    try:
        rows = _release_rows(path)
    except (OSError, UnicodeDecodeError) as exc:
        return f"cannot read: {exc}"
    if len(rows) < 3:
        return "needs at least base URL, image and kernel zip"
    if not re.match(r'^https?://[^\s/]+(/[^\s]*)?$', rows[0]):
        return f"line 1 is not a base URL: {rows[0]}"
    if not _RELEASE_IMAGE_RE.match(rows[1]):
        return f"line 2 is not an image reference: {rows[1]}"
    for row in rows[2:]:
        if not _RELEASE_NAME_RE.match(row):
            return f"not a plain zip file name: {row}"
    return None


def apply_release_file(path):
    """Make ``path`` this build folder's release.file and set the image.

    Does what check_dockerimage_odoo.py does after its download: keeps the old
    release.file as release.file-<timestamp>, sets line 1 of the Dockerfile to
    FROM <image> and the "# Date" line 4. Runs in the build folder. Returns a
    problem text, or None.
    """
    problem = release_file_problem(path)
    if problem:
        return problem
    if not isfile("Dockerfile"):
        return "no Dockerfile in the build folder - cannot set the image"
    image = _release_rows(path)[1]
    if isfile(RELEASE_FILE):
        os.rename(RELEASE_FILE, RELEASE_FILE + "-" + time.strftime("%Y-%m-%d_%H-%M-%S"))
    shutil.copyfile(path, RELEASE_FILE)
    with open("Dockerfile", encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    lines[0] = f"FROM {image}"
    if len(lines) > 3 and lines[3].startswith("# Date"):
        lines[3] = "# Date " + time.strftime("%d.%m.%Y")
    with open("Dockerfile", "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info(f"Release file applied, image {image}")
    return None


# --- sizing: apply the container's `sizing` block ---------------------------
#
# Two steps per container, both optional (no `sizing` block: nothing happens,
# nothing is printed) and both without any power to stop the update: every
# failure is an ERROR/WARNING line, the update goes on with the unchanged
# config, and only the final exit status carries the sizing errors.

SIZING_ERRORS = 0                    # reset by main(); exit status 1 when > 0
SIZING_PLAN = {}                     # container name -> (InstanceResult, pg override keys)
SIZING_COMMAND_TIMEOUT = 300         # above `docker restart -t 120`

def sizing_module():
    """ownerp_sizing.py from this script's own folder; None when missing or broken."""
    module = sys.modules.get('ownerp_sizing')
    if module is not None:
        return module
    try:
        import importlib.util
        path = join(os.path.dirname(os.path.abspath(__file__)), 'ownerp_sizing.py')
        if not isfile(path):
            return None
        spec = importlib.util.spec_from_file_location('ownerp_sizing', path)
        module = importlib.util.module_from_spec(spec)
        sys.modules['ownerp_sizing'] = module     # dataclasses look the module up
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop('ownerp_sizing', None)
            raise
        return module
    except Exception as error:
        logger.debug(f"ownerp_sizing.py not usable: {error}")
        return None


def default_runner(argv):
    """Run a docker argv list; (exit code, output). Never raises."""
    try:
        done = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=SIZING_COMMAND_TIMEOUT)
        out = done.stdout or ""
        if done.returncode != 0:
            out += done.stderr or ""
        return done.returncode, out
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {SIZING_COMMAND_TIMEOUT} s: {' '.join(argv)}"
    except (OSError, ValueError) as error:
        return 127, f"cannot run {argv[0] if argv else 'command'}: {error}"


def exit_code_for(failure_count, sizing_errors):
    """0 only when no container failed and sizing had no errors."""
    return 0 if failure_count == 0 and sizing_errors == 0 else 1


def _sizing_line(text):
    print(f"{CR}    {text}")
    run_log_write(f"    {text}")
    sys.stdout.flush()


def _sizing_problem(level, text):
    """One WARNING/ERROR line on screen and in the run log, plus the closing recap."""
    _sizing_line(f"{level}: {text}")
    note_issue(level, text)


def run_sizing_odoo(container, all_containers, path, dockerfiles_source, hardware=None):
    """Write the recommended settings into the build folder's odoo.conf.

    Returns (info, warnings, errors). Never raises.
    """
    global SIZING_ERRORS, CURRENT_STEP
    if not isinstance(container.get('sizing'), dict):
        return 0, 0, 0
    info = warnings = errors = 0
    label = "sizing odoo.conf"
    CURRENT_STEP = label
    try:
        sizing = sizing_module()
        if sizing is None:
            errors += 1
            print_step(label, "FAILED")
            _sizing_problem("ERROR", "ownerp_sizing.py is missing or broken; odoo.conf left unchanged")
            return info, warnings, errors
        name = container['container_name']
        hw = hardware if hardware is not None else sizing.probe_hardware()
        instances = sizing.instances_from_config(all_containers or [container], selected=name)
        if not any(i.name == name for i in instances):
            instances += sizing.instances_from_config([container], selected=name)
        plan = sizing.compute_plan(hw, instances)
        result = next((r for r in plan.results if r.name == name), None)
        if result is None or not result.sized:
            # a block without a usable profile: nothing to apply, but say so
            warnings += 1
            print_step(label, "skipped")
            _sizing_problem("WARNING", f"{name}: the sizing block has no valid profile "
                                       "(live, test or demo) and is ignored; check it with doval")
            return info, warnings, errors
        pg_overrides = sizing.override_conf_keys(result, "pg")
        SIZING_PLAN[name] = (result, pg_overrides)

        major = sizing.odoo_major(container.get('odoo_version'))   # "18.0" -> 18, as dosize/chk
        template = {}
        if major is not None:
            template_path = join(dockerfiles_source or DEFAULT_DOCKERFILES_SOURCE,
                                 f"v{major}-odoo", "odoo.conf")
            template = sizing.parse_conf_values(sizing.read_text(template_path) or "")
        sync = sizing.sync_odoo_conf(path, result.odoo,
                                     sizing.override_conf_keys(result, "odoo"),
                                     template)
        if sync.error:
            errors += 1
            print_step(label, "FAILED")
            _sizing_problem("ERROR", f"{sync.error}; update continues with the unchanged odoo.conf")
        else:
            written = sum(1 for d in sync.decisions if d.action == "write") if sync.changed else 0
            print_step(label, f"{written} written, {len(sync.decisions) - written} unchanged")
            for d in sync.decisions:
                if d.action == "keep" or (d.action == "write" and sync.changed):
                    _sizing_line(sizing.format_decision(d))
                    info += d.action == "keep"
            if sync.backup:
                _sizing_line(f"backup {sync.backup}")
        for text in result.warnings:
            _sizing_line(f"note: {text}")
        for text in plan.warnings:       # over budget, overrides, process count: the plan's own words
            warnings += 1
            _sizing_problem("WARNING", text)
    except Exception as error:
        errors += 1
        print_step(label, "FAILED")
        _sizing_problem("ERROR", f"sizing odoo.conf failed ({type(error).__name__}: {error}); "
                                 "update continues with the unchanged odoo.conf")
    finally:
        CURRENT_STEP = ""
        SIZING_ERRORS += errors
    return info, warnings, errors


FIRST_RUN_STEP_STATUS = "skipped (no container yet - first run)"


def container_missing(name, runner=None):
    """True only when Docker says the container does not exist.

    A first `doup` of a new instance has no container to stop or remove;
    reporting that as two errors made a clean first run look broken. Any
    other answer - running, stopped, or Docker not answering - returns False,
    so the stop/remove steps run as before and report what they find.
    """
    runner = runner or default_runner
    code, out = runner(["docker", "container", "inspect", "-f", "{{.Id}}", name])
    return code != 0 and "no such" in out.lower()


def _odoo_container_down(name, runner):
    """True when the Odoo container is stopped or already removed."""
    sizing = sizing_module()
    state = sizing.container_running(name, runner)
    if state is not None:
        return not state
    # Unknown: after `docker rm` the inspect call fails with "No such object".
    code, out = runner(["docker", "inspect", "-f", "{{.State.Running}}", name])
    return code != 0 and "no such" in out.lower()


def run_sizing_postgres(container, db_user, runner=None, all_containers=None):
    """Write the recommended settings into the database container's postgresql.conf.

    Runs while Odoo is stopped (between the stop block and the build). A database
    container that another entry of docker2update.yaml (active or parked) also
    uses is left alone: only this instance's Odoo is down, and the plan's values
    would fit this instance only.
    Returns (info, warnings, errors). Never raises.
    """
    global SIZING_ERRORS, CURRENT_STEP
    name = container.get('container_name')
    if not isinstance(container.get('sizing'), dict) or name not in SIZING_PLAN:
        return 0, 0, 0
    result, pg_overrides = SIZING_PLAN[name]
    if not result.pg:
        return 0, 0, 0
    info = warnings = errors = 0
    label = "sizing postgresql.conf"
    CURRENT_STEP = label
    try:
        sizing = sizing_module()
        if sizing is None:
            return 0, 0, 0                # the odoo step has already reported it
        runner = runner or default_runner
        db, others = sizing.shared_db_partners(all_containers or [container], name)
        if others:
            warnings += 1
            print_step(label, "skipped")
            _sizing_problem("WARNING", sizing.shared_db_note(db, others))
            return info, warnings, errors
        if not _odoo_container_down(name, runner):
            warnings += 1
            print_step(label, "skipped")
            _sizing_problem("WARNING", "Odoo container still running, PostgreSQL change skipped")
            return info, warnings, errors
        path = expand_path(container['dockerfile_path'])
        state, problem = sizing.load_state(path)
        if problem:
            errors += 1
            print_step(label, "FAILED")
            _sizing_problem("ERROR", f"state file unusable, PostgreSQL settings not changed: {problem}")
            return info, warnings, errors
        pg_state = state.setdefault("pg", {})
        before = json.dumps(pg_state, sort_keys=True)
        sync = sizing.sync_postgres(container.get('db_host'), result.pg, pg_overrides,
                                    pg_state, runner, db_user)
        if json.dumps(pg_state, sort_keys=True) != before:
            problem = sizing.save_state(path, state)
            sizing.ensure_dockerignore(path)
            if problem:
                errors += 1
                _sizing_problem("ERROR", f"state file not saved: {problem}")
        if sync.skipped:
            info += 1
            print_step(label, "skipped")
            _sizing_line(sync.skipped)
        elif sync.error:
            errors += 1
            print_step(label, "FAILED")
            hint = (f"; the refused values are kept as hand values until accepted in "
                    f"dosize --review {name}" if sync.rolled_back else "")
            _sizing_problem("ERROR", f"{sync.error}{hint}; update continues")
        else:
            written = sum(1 for d in sync.decisions if d.action == "write") if sync.changed else 0
            print_step(label, f"{written} written, {len(sync.decisions) - written} unchanged")
            for d in sync.decisions:
                if d.action == "keep" or (d.action == "write" and sync.changed):
                    _sizing_line(sizing.format_decision(d))
                    info += d.action == "keep"
            if sync.restarted and sync.verified:
                _sizing_line("database restarted, new values verified with SHOW")
    except Exception as error:
        errors += 1
        print_step(label, "FAILED")
        _sizing_problem("ERROR", f"sizing postgresql.conf failed ({type(error).__name__}: "
                                 f"{error}); update continues")
    finally:
        CURRENT_STEP = ""
        SIZING_ERRORS += errors
    return info, warnings, errors


def process_container(container, proxy_settings=None, dockerfiles_source=None,
                      log_retention_days=None, run_comment=None, all_containers=None):
    """Process a single container update, with its run log closed on any exit.

    A thin wrapper around _process_container, which returns from a dozen
    different places - a try/finally around the call is the only way to close
    the log on all of them without touching every one.
    """
    try:
        return _process_container(container, proxy_settings, dockerfiles_source,
                                  log_retention_days, run_comment, all_containers)
    finally:
        close_run_log()


def _process_container(container, proxy_settings=None, dockerfiles_source=None,
                       log_retention_days=None, run_comment=None, all_containers=None):
    """Process a single container update.

    Args:
        container: Container configuration dict
        proxy_settings: Optional resolved proxy dict (see resolve_proxy_settings)
        dockerfiles_source: Base directory with the v{version}-odoo script
            sources (default: DEFAULT_DOCKERFILES_SOURCE)
        log_retention_days: Days to keep run logs in the build folder
            (see resolve_log_retention); None uses the built-in default
        run_comment: Optional operator comment for this run, recorded in the
            run log header and the run history (see --comment)
        all_containers: Every container entry of the config, for the sizing
            plan of the whole host (default: only this container)
    """
    # Set default values if missing
    container.setdefault('delay_time', 30)
    container.setdefault('volume', "")
    container.setdefault('odoo_version', "")
    container.setdefault('translate', "N")
    
    # Statistics counters
    total_info = 0
    total_warnings = 0
    total_errors = 0
    
    # Extract configuration values
    update_type = container['type']
    delay_time = int(container['delay_time'])
    container_name = container['container_name']
    db_name = container['database_name']
    port = container['port']
    poll_port = container['longpolling_port']
    path = expand_path(container['dockerfile_path'])  # Ensure path is expanded
    image = container['docker_image_name']
    db_user = container['db_user']
    db_password = container['db_password']
    db_host = container['db_host']

    # Pass the DB password via environment (docker run -e PGPASSWORD) instead
    # of argv when enabled - argv is visible to every local user via ps.
    # Requires an image whose boot script whitelists PGPASSWORD across su
    # (myodoo images built from 11.06.2026 on). Default: secure env mode; set
    # db_password_via_env: false only for legacy images without PGPASSWORD
    # whitelist in bin/boot.
    password_via_env = bool(container.get('db_password_via_env', True))
    if password_via_env:
        os.environ['PGPASSWORD'] = db_password
        db_auth_args = f"--db_user={db_user} --db_host={db_host}"
        env_forward = "-e PGPASSWORD "
    else:
        db_auth_args = f"--db_user={db_user} --db_password={db_password} --db_host={db_host}"
        env_forward = ""
    volume = expand_path(container.get('volume', ""))  # Expand env vars in volume
    version = container['odoo_version']
    translation = container['translate']
    
    # Section header - one line of context, the rest stays behind -v
    container_started = time.time()
    update_label = ('Full update' if update_type == 'F'
                    else 'Module copy' if update_type == 'M'
                    else 'Neutralize and update')
    selection_label = module_selection_label(MODULE_SELECTION)
    if selection_label and update_type in ('F', 'N'):
        update_label = ('Module update' if update_type == 'F'
                        else 'Neutralize and module update') + f" ({selection_label})"
    context_line = (f"  {update_label} · db {db_name} · ports {port}/{poll_port}"
                    + (f" · odoo {version}" if version else ""))
    # Opened before the header so the file holds the section from its first
    # line. The context that only -v puts on screen goes in unconditionally:
    # a log that does not say which image it built from which folder is half
    # a log.
    open_run_log(path, container_name,
                 header_lines=[f"image:     {image}", f"path:      {path}"]
                 + ([f"volume:    {volume}"] if volume else [])
                 + ([f"comment:   {run_comment}"] if run_comment else [])
                 + ([f"modules:   {selection_label}"] if selection_label else []),
                 retention_days=(DEFAULT_LOG_RETENTION_DAYS
                                 if log_retention_days is None
                                 else log_retention_days))
    print_section(container_name)
    print(context_line)
    run_log_write(context_line)
    logger.info(f"Dockerfile path: {path}")
    logger.info(f"Docker image: {image}")
    if volume:
        logger.info(f"Volume: {volume}")
    
    # Change to Dockerfile directory - This is critical for docker build
    try:
        original_dir = os.getcwd()  # Remember original directory
        logger.info(f"Changing to directory: {path}")
        os.chdir(path)
    except Exception as e:
        logger.error(f"Failed to change to directory {path}: {e}")
        return False, total_info, total_warnings, total_errors

    # Copy customer-specific files into the build folder before anything else
    success, info, warn, err = copy_pre_build_files(container, path)
    total_info += info
    total_warnings += warn
    total_errors += err
    if not success:
        logger.error("Aborting container update: pre-build file copy failed")
        try:
            os.chdir(original_dir)
        except Exception:
            pass
        return False, total_info, total_warnings, total_errors

    # Proxy environment for commands that need internet access (wget, docker build)
    # and for the container itself: the update, neutralize and start runs get the
    # same variables via -e, so Odoo reaches services.odoo.com through the proxy.
    # The intranet bypasses it - see augment_no_proxy for what that covers.
    if proxy_settings:
        before = (proxy_settings.get('no_proxy') or '').split(',')
        proxy_settings = augment_no_proxy(proxy_settings, container)
        added = [e for e in proxy_settings['no_proxy'].split(',') if e not in before]
        if added:
            logger.info(f"no_proxy extended for the intranet: {', '.join(added)}")
    proxy_env = build_proxy_env(proxy_settings)
    proxy_run_args = build_proxy_run_args(proxy_settings)
    if proxy_env:
        logger.info("Proxy settings active for downloads, docker build and the container")

    # Backup filestore if no volume is specified
    if not volume:
        # Under a fixed folder name so .dockerignore can exclude it. Previously
        # this landed in the build folder root as <db_name>/, which is not
        # statically nameable — so both this copy and its .bak rotation were
        # shipped to the Docker daemon as build context on every build.
        filestore_root = join(path, "filestore-backup")
        filestore_path = join(filestore_root, db_name)
        logger.info(f"Backing up filestore to {filestore_path}")

        # Create directory for filestore backup
        success, _, info, warn, err = run_command(f"mkdir -p {filestore_root}")
        total_info += info
        total_warnings += warn
        total_errors += err
        if not success:
            logger.error("Failed to create directory for filestore backup")
            return False, total_info, total_warnings, total_errors

        # Copy filestore from container
        success, _, info, warn, err = run_command(f"docker cp {container_name}:/opt/odoo/data/filestore/{db_name} {filestore_root}")
        total_info += info
        total_warnings += warn
        total_errors += err
        if not success:
            logger.warning("Failed to copy filestore from container. This might be normal for a new setup.")
        else:
            logger.info("Filestore saved successfully")
    
    # Get new version of build scripts: prefer syncing from the local
    # myodoo-docker repository (kept current via 'ups'); the legacy wget from
    # the release manager only runs when no local source folder is available.
    if version:
        synced, info, warn, err = sync_build_scripts(
            version, path, dockerfiles_source or DEFAULT_DOCKERFILES_SOURCE)
        total_info += info
        total_warnings += warn
        total_errors += err

        if not synced:
            logger.info("Downloading build scripts...")
            # Use consistent script names
            download_build_script = f"{git_path}{version}{build_script}"
            download_check_script = f"{git_path}{version}{check_script}"

            logger.info(f"Downloading build script from: {download_build_script}")
            success, _, info, warn, err = run_command(f"wget -q -N --timeout=30 --tries=3 {download_build_script}", timeout=60, env=proxy_env)
            total_info += info
            total_warnings += warn
            total_errors += err
            if not success:
                logger.warning(f"Failed to download build script from {download_build_script} - continuing anyway")

            logger.info(f"Downloading check script from: {download_check_script}")
            success, _, info, warn, err = run_command(f"wget -q -N --timeout=30 --tries=3 {download_check_script}", timeout=60, env=proxy_env)
            total_info += info
            total_warnings += warn
            total_errors += err
            if not success:
                logger.warning(f"Failed to download check script from {download_check_script} - continuing anyway")
    

    # Run release manager to get latest Docker image if access file exists
    # Use the correct script name based on what we have in the directory
    check_script_name = "check_dockerimage_odoo.py"
    if not isfile(check_script_name):
        check_script_name = "check_dockerimage_myodoo.py"  # Try alternative name

    access_file_name = "release.txt"
    if not isfile(access_file_name):
        access_file_name = "access_myodoo.txt"  # Try alternative name
        
    if RELEASE_FILE_OVERRIDE:
        # The release was handed over (pull update): no download, no access code.
        started = time.time()
        problem = apply_release_file(RELEASE_FILE_OVERRIDE)
        print_step("release file", "FAILED" if problem else "ok", time.time() - started)
        if problem:
            total_errors += 1
            note_issue("ERROR", problem)
            logger.error(problem)
            print(f"{CR}    {problem}")
            try:
                os.chdir(original_dir)
            except Exception:
                pass
            return False, total_info, total_warnings, total_errors
    elif isfile(check_script_name) and isfile(access_file_name):
        # Forward proxy env: the check script downloads the release CSV via wget
        success, _, info, warn, err = run_step(
            "release manager", f"python3 {check_script_name}", env=proxy_env)
        total_info += info
        total_warnings += warn
        total_errors += err
        if not success:
            # Since check_dockerimage_odoo.py 3.5.0 a failed download leaves the
            # previous release.file in place, so the build below runs on the
            # release the instance already has. Say so in the closing block -
            # a logger.warning alone is invisible under the lean output.
            problem = ("release manager not reachable or check failed - building "
                       "with the previous release.file (see the step output above)")
            total_warnings += 1
            note_issue("WARNING", problem)
            logger.warning(problem)
    else:
        logger.warning(f"Skipping release manager check - files not found: {check_script_name} or {access_file_name}")
        total_warnings += 1

    # The release file is fresh now - the one moment at which it says for
    # certain which Odoo version this instance gets. Checked before anything is
    # stopped or removed, so a wrong odoo_version costs a message, not an outage.
    # (Not earlier: before the download the file is the previous run's, and
    # after a real version upgrade that would be the old version.)
    if version:
        mismatch = release_version_problem(
            version, path, dockerfiles_source or DEFAULT_DOCKERFILES_SOURCE, container_name)
        if mismatch:
            level, problem = mismatch
            note_issue(level, problem)
            if level == "ERROR":
                total_errors += 1
                logger.error(problem)
                print_step("release matches odoo_version", "FAILED")
                print(f"{CR}    {problem}")
                try:
                    os.chdir(original_dir)  # Change back to original directory
                except:
                    pass
                return False, total_info, total_warnings, total_errors
            total_warnings += 1
            logger.warning(problem)

    # Pre-fetch the release archives on the host so the build only downloads
    # what actually changed. Never fatal: whatever is missing from the cache,
    # build_odoo.py fetches itself, exactly as it did before the cache existed.
    #
    # The same step brings the build folder's Dockerfile up to date against the
    # repository copy. sync_build_scripts() above deliberately never overwrites
    # that file - it is the customer's, and may carry its own COPY and RUN
    # steps - so image directives added to the repository later (HEALTHCHECK)
    # would otherwise never reach an existing installation. Only entirely
    # absent directives are inserted; anything else is reported.
    cache_script = join(home_path, "odoo_build_cache.py")
    if isfile(cache_script):
        reference_arg = ""
        if version:
            reference = join(dockerfiles_source or DEFAULT_DOCKERFILES_SOURCE,
                             f"v{version}-odoo", "Dockerfile")
            if isfile(reference):
                reference_arg = f' --reference "{reference}"'
        # -u: the sync's progress lines must arrive as they are printed, not
        # in one block when the pipe buffer flushes at the end
        _, _, info, warn, err = run_step(
            "cache release archives",
            f'python3 -u {cache_script} sync "{path}"{reference_arg}', env=proxy_env,
            show_progress=True, progress_msg="  cache release archives",
            progress_tracker=ArchiveProgress())
        total_info += info
        total_warnings += warn
        total_errors += err
    else:
        logger.debug("odoo_build_cache.py not present - build downloads every archive")

    # Sizing: odoo.conf is settled (http_interface is synced above) before the
    # build copies it into the image. Never fatal.
    info, warn, err = run_sizing_odoo(container, all_containers, path, dockerfiles_source)
    total_info += info
    total_warnings += warn
    total_errors += err

    # Build first, swap afterwards (since v5.27.0). The new image is built under
    # a candidate tag while the old container keeps serving, and only an image
    # that built AND passed verify_built_image() replaces it. Before, the
    # container and its image were removed first, so every failed build - a
    # download dropped for a few seconds is enough, demo server 20.11.2026 -
    # left the instance down until the next successful run.

    # Verify Dockerfile exists
    if not isfile('Dockerfile'):
        logger.error(f"Dockerfile not found in {path}")
        total_errors += 1
        try:
            os.chdir(original_dir)  # Change back to original directory
        except:
            pass
        return False, total_info, total_warnings, total_errors
        
    # Build new image - a full build downloads every module and can easily
    # take 10-20 minutes. Under -v every line is streamed; without it only
    # warnings and errors appear and a spinner shows the build is alive — this
    # was the one long-running step that ignored the verbosity setting, so a
    # plain 'doup' drowned in several hundred 'Downloaded: ...' lines.
    should_filter = logger.getEffectiveLevel() > logging.INFO
    proxy_build_args = build_proxy_build_args(proxy_settings)

    # The Dockerfile bind-mounts zips/ during the build step, which needs
    # BuildKit and a source directory that exists. odoo_build_cache.py creates
    # it, but a server without the cache script must still be able to build.
    try:
        os.makedirs(join(path, "zips"), exist_ok=True)
    except OSError as e:
        logger.warning(f"Could not create the zips directory: {e}")

    build_env = dict(proxy_env or {})
    build_env["DOCKER_BUILDKIT"] = "1"
    cache_arg = "--no-cache " if BUILD_NO_CACHE else ""
    candidate = candidate_image(image)

    # An on-access virus scanner (e.g. Sophos's soapd) watching /var/lib/docker
    # can sporadically produce layers that carry nothing, in two shapes: the
    # build failing because the first RUN finds no /bin/sh, or a "successful"
    # build whose image has no filesystem. Same defect - see HOLLOW_IMAGE_ADVICE
    # for the mechanism and the exclusion that fixes it at the source. On
    # 17.08.2026 a plain rebuild succeeded right after each shape had occurred,
    # so ONE retry is worth its seconds: without it the update is skipped and
    # the instance keeps running on its old image until the next run.
    #
    # The retry hangs off the hollow signature, not off failure in general: a
    # Dockerfile error, a full disk or a timed-out download must not be repeated,
    # that would only burn the same minutes twice before the real message.
    for attempt in (1, 2):
        success, output, info, warn, err = run_stream(
            f"build image {image}" if attempt == 1 else f"rebuild image {image}",
            build_command_for_attempt(candidate, attempt, cache_arg, proxy_build_args),
            timeout=3600, env=build_env,
            filter_output=should_filter,
            show_progress=should_filter,
            progress_msg="  building image")
        total_info += info
        total_warnings += warn
        total_errors += err

        if success:
            # A build reporting success is not proof of a usable image
            started = time.time()
            usable, problem = verify_built_image(candidate)
            print_step(f"verify image {image}", "ok" if usable else "FAILED",
                       time.time() - started)
            if usable:
                break
        elif build_looks_hollow(output):
            usable = False
            problem = (f"The build of {image} failed on a missing /bin/sh.\n"
                       + HOLLOW_IMAGE_ADVICE.replace(
                           "<this script>", os.path.basename(sys.argv[0])))
        else:
            discard_candidate_image(candidate)
            print("ERROR: Failed to build Docker image")
            print("This may be due to:")
            print("- Network timeout while downloading modules")
            print("- Insufficient disk space")
            print("- Build process was interrupted")
            print(BUILD_FAILED_KEPT_ADVICE.format(container=container_name))
            try:
                os.chdir(original_dir)  # Change back to original directory
            except:
                pass
            return False, total_info, total_warnings, total_errors

        if attempt == 1:
            total_warnings += 1
            logger.warning(
                f"{image}: hollow layers, usually an on-access virus scanner "
                "holding BuildKit mounts on /var/lib/docker. Dropping the "
                "builder cache and rebuilding once from scratch (--no-cache "
                "--pull) - leaving the hollow layers in place and merely not "
                "using them was not enough on 26.08.2026. This takes as long as "
                "a full build.")
            info, warn, err = drop_builder_cache_before_retry()
            total_info += info
            total_warnings += warn
            total_errors += err
            continue

        total_errors += 1
        discard_candidate_image(candidate)
        logger.error(problem)
        print(problem)
        print(BUILD_FAILED_KEPT_ADVICE.format(container=container_name))
        try:
            os.chdir(original_dir)  # Change back to original directory
        except:
            pass
        return False, total_info, total_warnings, total_errors

    # --modules / --install: read the modules' states from the database through
    # the new image while the old container still runs. A selection that does
    # not fit stops here, before anything is tagged, stopped or removed.
    if module_names_to_check(MODULE_SELECTION):
        started = time.time()
        problem = check_module_states(candidate, volume, db_host, db_user,
                                      db_password, db_name)
        print_step("check module states", "FAILED" if problem else "ok",
                   time.time() - started)
        if problem:
            total_errors += 1
            discard_candidate_image(candidate)
            note_issue("ERROR", problem)
            logger.error(problem)
            print(f"{CR}    {problem}")
            print(MODULE_CHECK_KEPT_ADVICE.format(container=container_name))
            try:
                os.chdir(original_dir)
            except Exception:
                pass
            return False, total_info, total_warnings, total_errors

    # The candidate is usable: it becomes {image}:latest. The old container
    # keeps running meanwhile - it references its image by ID, not by tag -
    # and the old image, untagged now, is removed by clean_docker_system()
    # once the old container is gone.
    started = time.time()
    promoted, problem = promote_candidate_image(candidate, image)
    print_step(f"tag {image}:latest", "ok" if promoted else "FAILED",
               time.time() - started)
    if not promoted:
        total_errors += 1
        note_issue("ERROR", problem)
        logger.error(problem)
        print(f"{CR}    {problem}")
        print(BUILD_FAILED_KEPT_ADVICE.format(container=container_name))
        try:
            os.chdir(original_dir)
        except Exception:
            pass
        return False, total_info, total_warnings, total_errors

    # Only now is the old container stopped and removed - the outage window
    # shrinks from build + update to the update alone. On a first run there is
    # no old container: both steps are skipped instead of counted as errors.
    first_run = container_missing(container_name)
    for step_label, step_command in (
            (f"stop {container_name}", f"docker stop {container_name}"),
            (f"remove {container_name}", f"docker rm {container_name}")):
        if first_run:
            print_step(step_label, FIRST_RUN_STEP_STATUS)
            continue
        _, _, info, warn, err = run_step(step_label, step_command)
        total_info += info
        total_warnings += warn
        total_errors += err

    # Sizing: Odoo is down from here until the restart, so a PostgreSQL
    # restart costs no extra downtime. Never fatal.
    info, warn, err = run_sizing_postgres(container, db_user, all_containers=all_containers)
    total_info += info
    total_warnings += warn
    total_errors += err

    # The new image's odoo user may carry another UID than the one the data
    # volume was written with (UID pinned to 8069 on 07.10.2026) - fix that
    # before the image's first run, whichever update type follows.
    info, warn, err = align_data_ownership(image, volume)
    total_info += info
    total_warnings += warn
    total_errors += err

    # Set translation parameter
    load_translation = " --i18n-overwrite --load-language=all" if translation.upper() == "Y" else ""

    # --modules / --install: empty without a selection, so the command of an
    # ordinary run is unchanged
    selection_env = module_selection_env(MODULE_SELECTION)
    
    # Perform update based on type
    if update_type == "F":
        # Full update
        update_command = f"docker run --rm {env_forward}{selection_env}{proxy_run_args}-p {port}:8069 -p {poll_port}:8072 --name={container_name} {volume} {image} update --database={db_name} {db_auth_args}{load_translation}"

        # Debug only - the command line can contain database credentials
        if logger.getEffectiveLevel() <= logging.DEBUG:
            logger.info(f"Update command: {update_command}")

        # Without -v only warnings and errors are streamed, with -v every line
        should_filter = logger.getEffectiveLevel() > logging.INFO
        success, update_output, info, warn, err = run_stream(
            "update odoo",
            update_command,
            filter_output=should_filter,
            show_progress=True,
            progress_msg=f"Updating database {db_name}",
            progress_tracker=ModuleProgress(),
            timeout=1800,  # 30 minute timeout
            fail_markers=update_fail_markers()
        )
        total_info += info
        total_warnings += warn
        total_errors += err
        if success:
            unconfirmed = check_module_selection_confirmed(update_output)
            if unconfirmed:
                level, text = unconfirmed
                (logger.error if level == 'ERROR' else logger.warning)(text)
                note_issue(level, text)
                if level == 'ERROR':
                    total_errors += 1
                else:
                    total_warnings += 1
        if not success:
            logger.error("Update failed")
            print(f"{CR}{UPDATE_FAILED_ADVICE.format(container=container_name)}")
            try:
                os.chdir(original_dir)  # Change back to original directory
            except:
                pass
            return False, total_info, total_warnings, total_errors
            
    elif update_type == "N":
        # Neutralize and update
        neutralize_command = f"docker run --rm {env_forward}{proxy_run_args}-p {port}:8069 -p {poll_port}:8072 --name={container_name} {volume} {image} neutralize --database={db_name} {db_auth_args}"

        # Debug only - the command line can contain database credentials
        if logger.getEffectiveLevel() <= logging.DEBUG:
            logger.info(f"Neutralize command: {neutralize_command}")

        # Without -v only warnings and errors are streamed, with -v every line
        should_filter = logger.getEffectiveLevel() > logging.INFO
        success, _, info, warn, err = run_stream(
            "neutralize odoo",
            neutralize_command,
            filter_output=should_filter,
            show_progress=True,
            progress_msg=f"Neutralizing database {db_name}",
            timeout=900,  # 15 minute timeout
            fail_markers=ODOO_LOAD_FAILURE_MARKERS
        )
        total_info += info
        total_warnings += warn
        total_errors += err
        if not success:
            logger.error("Neutralize failed")
            try:
                os.chdir(original_dir)  # Change back to original directory
            except:
                pass
            return False, total_info, total_warnings, total_errors
            
        update_command = f"docker run --rm {env_forward}{selection_env}{proxy_run_args}-p {port}:8069 -p {poll_port}:8072 --name={container_name} {volume} {image} update --database={db_name} {db_auth_args}{load_translation}"

        # Debug only - the command line can contain database credentials
        if logger.getEffectiveLevel() <= logging.DEBUG:
            logger.info(f"Update command: {update_command}")

        # Without -v only warnings and errors are streamed, with -v every line
        should_filter = logger.getEffectiveLevel() > logging.INFO
        success, update_output, info, warn, err = run_stream(
            "update odoo",
            update_command,
            filter_output=should_filter,
            show_progress=True,
            progress_msg=f"Updating database {db_name}",
            progress_tracker=ModuleProgress(),
            timeout=1800,  # 30 minute timeout
            fail_markers=update_fail_markers()
        )
        total_info += info
        total_warnings += warn
        total_errors += err
        if success:
            unconfirmed = check_module_selection_confirmed(update_output)
            if unconfirmed:
                level, text = unconfirmed
                (logger.error if level == 'ERROR' else logger.warning)(text)
                note_issue(level, text)
                if level == 'ERROR':
                    total_errors += 1
                else:
                    total_warnings += 1
        if not success:
            logger.error("Update failed")
            print(f"{CR}{UPDATE_FAILED_ADVICE.format(container=container_name)}")
            try:
                os.chdir(original_dir)  # Change back to original directory
            except:
                pass
            return False, total_info, total_warnings, total_errors
    
    # Restart container
    restart_command = f"docker run -d --restart=always {proxy_run_args}-p {port}:8069 -p {poll_port}:8072 --name={container_name} {volume} {image} start"
    logger.info(f"Restart command: {restart_command}")
    success, _, info, warn, err = run_step(f"restart {container_name}", restart_command)
    total_info += info
    total_warnings += warn
    total_errors += err
    if not success:
        logger.error("Failed to restart container")
        return False, total_info, total_warnings, total_errors
    
    # Show countdown for delay time instead of silent sleep - the live
    # countdown needs a terminal, under cron it would only produce \r noise
    if delay_time > 0:
        try:
            if IS_TTY:
                for remaining in range(delay_time, 0, -1):
                    sys.stdout.write(f"\rWaiting: {remaining} seconds remaining... (Ctrl+C to skip) ")
                    sys.stdout.flush()
                    time.sleep(1)
                sys.stdout.write("\r\033[K")
            else:
                time.sleep(delay_time)
            print_step("wait for startup", "ok", delay_time)
        except KeyboardInterrupt:
            sys.stdout.write("\r\033[K")
            print_step("wait for startup", "skipped by user")
    
    # Run additional scripts if they exist
    remove_menus_script = join(path, "remove_website_menus.py")
    if isfile(remove_menus_script):
        success, _, info, warn, err = run_step(
            "remove website menus", f"python3 {remove_menus_script}")
        total_info += info
        total_warnings += warn
        total_errors += err
        if not success:
            logger.warning("Failed to run remove_website_menus.py script")
            total_warnings += 1
        
        cleanup_script = join(path, "cleanup_odoo.py")
        if isfile(cleanup_script):
            success, _, info, warn, err = run_step(
                "cleanup odoo", f"python3 {cleanup_script}")
            total_info += info
            total_warnings += warn
            total_errors += err
            if not success:
                logger.warning("Failed to run cleanup_odoo.py script")
                total_warnings += 1
    
    # Clean up old filestore backups. Both live under filestore-backup/ so a
    # single .dockerignore entry keeps them out of the build context.
    filestore_root = join(path, "filestore-backup")
    current_filestore = join(filestore_root, db_name)
    backup_path = join(filestore_root, f"{db_name}.bak")
    if isdir(backup_path):
        _, _, info, warn, err = run_step(
            "remove old filestore backup", f"rm -rf {backup_path}")
        total_info += info
        total_warnings += warn
        total_errors += err

    if isdir(current_filestore):
        logger.info(f"Moving current filestore to backup: {current_filestore} -> {backup_path}")
        _, _, info, warn, err = run_step(
            "move filestore to backup", f"mv {current_filestore} {backup_path}")
        total_info += info
        total_warnings += warn
        total_errors += err
    
    # Clean up Docker system
    info, warn, err = clean_docker_system()
    total_info += info
    total_warnings += warn
    total_errors += err
    
    # Change back to original directory at the end
    try:
        os.chdir(original_dir)
    except Exception as e:
        logger.warning(f"Failed to change back to original directory: {e}")
        total_warnings += 1
    
    print_section_summary(db_name, total_warnings, total_errors,
                          time.time() - container_started)
    return True, total_info, total_warnings, total_errors

def main():
    """Main function."""
    # Set start time to measure total execution time
    start_time = time.time()
    
    # Parse command line arguments
    args = parse_arguments()

    global BUILD_NO_CACHE, RELEASE_FILE_OVERRIDE, SIZING_ERRORS, MODULE_SELECTION
    SIZING_ERRORS = 0
    MODULE_SELECTION = None
    SIZING_PLAN.clear()
    BUILD_NO_CACHE = args.no_cache
    RELEASE_FILE_OVERRIDE = os.path.abspath(args.release_file) if args.release_file else None

    # Set logging level based on verbosity
    if args.verbose:
        logger.setLevel(logging.INFO)
        logger.info("Verbose output enabled")

    # First line of every run: a pasted log should say which version produced it.
    mode = "verbose" if logger.getEffectiveLevel() <= logging.INFO else "quiet, -v for details"
    print(f"{CR}update_docker_odoo.py {SCRIPT_VERSION} ({SCRIPT_DATE}) · {mode}")
    sys.stdout.flush()
    
    # Check if PyYAML is installed
    try:
        import yaml
    except ImportError:
        logger.error("PyYAML is not installed. Run 'pip install pyyaml' to install it.")
        return 1

    # --validate is strictly read-only, and delegating before load_config()
    # means broken YAML gets a line number instead of a generic message.
    if args.validate:
        handled, code = run_external_validation(args.config)
        if handled:
            return code

    # Load configuration
    config = load_config(args.config)
    if not config:
        logger.error(f"Failed to load configuration from {args.config}. Exiting.")
        return 1
    
    # Process active containers
    success_count = 0
    failure_count = 0
    validate_count = 0
    total_info_count = 0
    total_warning_count = 0
    total_error_count = 0
    
    # An unknown name is an error, not a silent no-op: a typo in `-s` would
    # otherwise look exactly like a successful run that updated nothing.
    selected = selected_container_names(args)
    known = [c.get('container_name') for c in config['containers']]
    unknown = [name for name in selected if name not in known]
    if unknown:
        logger.error(f"Unknown container(s) in --specific-container: {', '.join(unknown)}")
        logger.error(f"Known containers: {', '.join(n for n in known if n)}")
        return 1

    # A release belongs to one instance: applying it to every selected (or
    # every active) container would install one customer's release everywhere.
    if RELEASE_FILE_OVERRIDE:
        if len(selected) != 1:
            logger.error("--release-file needs exactly one container (-s NAME)")
            return 1
        problem = release_file_problem(RELEASE_FILE_OVERRIDE)
        if problem:
            logger.error(f"--release-file {RELEASE_FILE_OVERRIDE}: {problem}")
            return 1

    # --modules / --install: checked in full before anything is stopped or
    # built, because after the build the old container is already gone.
    selection, problem = module_selection_from_args(args)
    if problem:
        logger.error(problem)
        return 1
    if selection is not None:
        problem = module_selection_problem(config, selected, args.update_type)
        if problem:
            logger.error(problem)
            return 1
        MODULE_SELECTION = selection

    history_retention = resolve_history_retention(config)

    for container in config['containers']:
        container_name = container.get('container_name', 'unknown')

        if not container_matches_selection(container, selected):
            if selected:
                logger.info(f"Skipping container {container_name} (not selected)")
            else:
                logger.info(f"Skipping inactive container: {container_name}")
            continue

        # A copy: the override belongs to this run alone and must not
        # alter the loaded configuration that later steps and the history
        # entry read back.
        if args.update_type:
            container = dict(container, type=args.update_type)

        # Validate container configuration
        if validate_container_config(container):
            validate_count += 1
            logger.info(f"Container configuration is valid: {container_name}")
        else:
            logger.error(f"Invalid configuration for container: {container_name}")
            failure_count += 1
            total_error_count += 1
            continue
        
        # If only validating, skip processing
        if args.validate:
            continue
        
        # Process container
        try:
            # First statement in the try, so the except branch below can always
            # read it: an exception from expand_path() would otherwise leave it
            # holding the previous container's start time - or nothing at all on
            # the first iteration.
            container_started = time.time()
            defaults = config.get('defaults') or {}
            dockerfiles_source = expand_path(
                defaults.get('dockerfiles_source') or DEFAULT_DOCKERFILES_SOURCE)
            # The log path is read by index rather than from the return value:
            # open_run_log() may fail (unwritable folder) and then RUN_LOG_FILES
            # still holds the *previous* container's log, which would be a lie.
            logs_before = len(RUN_LOG_FILES)
            result = process_container(container, resolve_proxy_settings(config, container),
                                       dockerfiles_source,
                                       resolve_log_retention(config, container),
                                       args.comment,
                                       all_containers=config['containers'])
            warning_count = error_count = 0
            if isinstance(result, tuple):
                success, info_count, warning_count, error_count = result
                total_info_count += info_count
                total_warning_count += warning_count
                total_error_count += error_count
            else:
                success = result

            write_history(history_entry(
                container, args.comment, bool(success), warning_count, error_count,
                time.time() - container_started,
                RUN_LOG_FILES[-1] if len(RUN_LOG_FILES) > logs_before else ""),
                retention_days=history_retention)

            if success:
                success_count += 1
            else:
                failure_count += 1
        except Exception as e:
            logger.error(f"Exception processing container {container_name}: {e}")
            failure_count += 1
            total_error_count += 1
            write_history(history_entry(
                container, args.comment, False, 0, 1,
                time.time() - container_started, ""),
                retention_days=history_retention)
    
    # Every warning and error of the run, collected in one place. Printed
    # before the summary so its counts refer to the block right above them.
    print_issue_recap()

    # Closing summary - same step schema as the container sections, marked
    # with a different rune so it stands out from them
    execution_time = time.time() - start_time
    print_section("summary", rune='═')
    if args.validate:
        print_step("configuration validation", "done", execution_time)
        print_step("valid configurations", str(validate_count))
        if failure_count > 0:
            print_step("invalid configurations", str(failure_count))
    else:
        print_step("update process", "done", execution_time)
        print_step("successful updates", str(success_count))
        if failure_count > 0:
            print_step("failed updates", str(failure_count))
        print_step("log statistics",
                   f"{total_info_count} info, {total_warning_count} warning, "
                   f"{total_error_count} error")
        if SIZING_ERRORS > 0:
            print_step("sizing errors", str(SIZING_ERRORS))

        # Final Docker system cleanup after all containers are processed.
        # It prints its own step line, including the space it reclaimed.
        clean_docker_system()
    print()

    # Ensure all output is flushed
    sys.stdout.flush()
    sys.stderr.flush()
    
    # Exit with appropriate code
    return exit_code_for(failure_count, SIZING_ERRORS)

if __name__ == "__main__":
    try:
        exit_code = main()
        if logger.getEffectiveLevel() <= logging.INFO:
            logger.info("Script execution completed. Exiting now.")
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.warning("Script interrupted by user. Exiting now.")
        sys.exit(130)  # Standard exit code for SIGINT
    except Exception as e:
        logger.error(f"Unhandled exception: {str(e)}")
        sys.exit(1)

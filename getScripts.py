#!/usr/bin/python3
# -*- coding: utf-8 -*-
# Script for organizing Docker servers

##############################################################################
#
#    Shell Script for devops
#    Copyright 2014-now Equitania Software GmbH.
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
#    along with this program. If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################
import os
import subprocess
# Optional at import time: the restricted mode (run as an ordinary user, see
# run_restricted_mode()) never downloads anything itself, and on a minimal
# Debian python3-requests may be missing. Without this guard the script died
# with a traceback before it could name the package. The full run checks for
# it at the start of main().
try:
    import requests
except ImportError:
    requests = None  # type: ignore[assignment]
import sys
import logging
import glob
import shutil
import shlex
import ipaddress
from typing import Tuple, Optional, Dict, List, Any, Set, NamedTuple
from functools import wraps, lru_cache
import time
import platform
import re
import socket
import stat
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import json
import hashlib

##############################################################################
# Logging and console verbosity
#
# The console output is deliberately lossy, the same trade-off
# update_docker_odoo.py makes: an `ups` run touches a dozen tools and every one
# of them has something to say, which buries the handful of lines an operator
# actually needs. Without -v the console keeps server-optimization status,
# warnings and errors; every INFO line and all child process output still go to
# ~/getscripts.log, so a lean run stays diagnosable afterwards.
#
# STATUS sits between INFO and WARNING, so one handler level selects it
# together with warnings and errors - no filter needed.
##############################################################################

STATUS = 25
logging.addLevelName(STATUS, "STATUS")

# Set from -v/--verbose (see set_verbosity). run_command() reads it to decide
# whether a child process writes to the terminal or only to the log file.
VERBOSE = False


class ConsoleFormatter(logging.Formatter):
    """Lean console format: the message alone, prefixed only when it is a
    problem.

    The timestamped format stays in the log file, where a pasted excerpt needs
    to say when something happened. On screen the timestamp is the same column
    on every line and carries nothing.
    """

    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        if record.levelno < logging.WARNING:
            return message
        # Many messages start with blank lines for spacing - keep those in
        # front of the marker instead of behind it.
        body = message.lstrip('\n')
        leading = message[:len(message) - len(body)]
        return f"{leading}{record.levelname}: {body}"


# Configure logging - always log to home directory to avoid polluting system dirs
_log_file = os.path.join(os.path.expanduser("~"), "getscripts.log")

# stdout, not the StreamHandler default: the install summary and the readiness
# report are print()ed, so a handler on stderr would put the two halves of the
# same run into two differently buffered streams - `ups > run.log 2>&1` then
# reports things in an order they did not happen in. One stream, one order. The
# level prefix is what marks a problem line now, not the file descriptor.
_console_handler = logging.StreamHandler(sys.stdout)
_console_handler.setFormatter(ConsoleFormatter())
_console_handler.setLevel(STATUS)  # lean by default, lowered by -v

_file_handler = logging.FileHandler(_log_file)
_file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))

logging.basicConfig(
    level=logging.INFO,  # Default to INFO level
    handlers=[_console_handler, _file_handler]
)
logger = logging.getLogger(__name__)


def set_verbosity(verbose: bool = False, debug: bool = False) -> None:
    """Switch the console between lean and full output.

    Only the console handler moves. The file handler is left alone on purpose:
    the log file records the whole run either way, which is what makes dropping
    lines from the screen safe.
    """
    global VERBOSE
    VERBOSE = verbose or debug
    if debug:
        logger.setLevel(logging.DEBUG)
        _console_handler.setLevel(logging.DEBUG)
    elif verbose:
        _console_handler.setLevel(logging.INFO)
    else:
        _console_handler.setLevel(STATUS)


def status(message: str) -> None:
    """Log a line that stays on the console in lean mode.

    Reserved for what an operator needs to see without asking: the outcome of
    a server optimization (DNS, proxy) and the few phase markers that say a run
    is progressing. Everything else belongs on logger.info.
    """
    logger.log(STATUS, message)


# Enable debug logging if environment variable is set
if os.environ.get('GETSCRIPTS_DEBUG', '').lower() in ('1', 'true', 'yes'):
    set_verbosity(debug=True)
    logger.debug("Debug logging enabled")

# Script version and date
SCRIPT_VERSION = "9.43.0"
SCRIPT_DATE = "05.12.2026"

# Branch of myodoo-docker this server tracks - the single source of truth for
# main() (update_repository() call) and self_update_and_reexec() (which must
# resolve the same repository before main() gets there).
SERVER_BRANCH = "2026"

# ─────────────────────────────────────────────────────────────────────────────
# Install report
# ─────────────────────────────────────────────────────────────────────────────
# Records the outcome of key tool installs so a visible summary can be printed
# at the end of the run. Logger errors go to stderr and easily scroll past in a
# long provisioning run — this surfaces failures (e.g. nginx-set-conf not
# installing) where the operator will actually see them.
# Status values: "installed", "updated", "ok", "skipped", "failed".
_install_report: List[Tuple[str, str, str]] = []


def record_install(name: str, status: str, detail: str = "") -> None:
    """Record a tool install outcome for the end-of-run summary."""
    _install_report.append((name, status, detail))


def print_install_report() -> None:
    """Print a visible summary of recorded install outcomes to the console.

    Highlights failures so they are not lost in the scrollback. Colors are used
    only on a TTY.
    """
    if not _install_report:
        return

    use_color = sys.stdout.isatty()
    green = "\033[0;32m" if use_color else ""
    red = "\033[0;31m" if use_color else ""
    yellow = "\033[1;33m" if use_color else ""
    reset = "\033[0m" if use_color else ""

    symbols = {
        "installed": (green, "✓"),
        "updated": (green, "✓"),
        "ok": (green, "✓"),
        "skipped": (yellow, "•"),
        "failed": (red, "✗"),
    }

    print("")
    print("=" * 60)
    print("Install summary")
    print("=" * 60)
    failed = 0
    for name, status, detail in _install_report:
        color, sym = symbols.get(status, ("", "-"))
        if status == "failed":
            failed += 1
        suffix = f" — {detail}" if detail else ""
        print(f"  {color}{sym}{reset} {name}: {status}{suffix}")
    print("=" * 60)
    if failed:
        print(f"{red}{failed} item(s) FAILED — see above and ~/getscripts.log.{reset}")
    print("")

# Pinned fallback 7-Zip version used when the GitHub API is unreachable.
# GitHub keeps release assets permanently, so this fallback cannot 404
# (unlike www.7-zip.org/a/, which only serves the current release).
FALLBACK_7ZIP_VERSION = "26.01"

# Cache settings
CACHE_DIR = os.path.expanduser("~/.cache/getscripts")
CACHE_EXPIRY_HOURS = 24  # Cache version info for 24 hours
_CACHE_KEY_RE = re.compile(r'^[A-Za-z0-9._\-]+$')

# Global cache for version information
version_cache: Dict[str, Dict[str, Any]] = {}

def ensure_cache_dir() -> None:
    """Ensure cache directory exists."""
    os.makedirs(CACHE_DIR, exist_ok=True)

def get_cache_file_path(key: str) -> str:
    """Get the cache file path for a given key.

    Raises:
        ValueError: If the key could escape CACHE_DIR (path-traversal defense).
    """
    if not _CACHE_KEY_RE.match(key):
        raise ValueError(f"Invalid cache key: {key!r}")
    return os.path.join(CACHE_DIR, f"{key}.cache")

def get_cached_version(key: str, allow_stale: bool = False) -> Optional[Dict[str, Any]]:
    """Get cached version information.

    Args:
        key: Cache key
        allow_stale: Return the cached data even when it is older than
            CACHE_EXPIRY_HOURS - used as fallback when the live API query
            fails (a stale version beats aborting the install).

    Returns:
        Optional[Dict[str, Any]]: Cached data if valid, None otherwise
    """
    # Check if caching is disabled
    if getattr(get_cached_version, 'disabled', False):
        return None

    ensure_cache_dir()
    try:
        cache_file = get_cache_file_path(key)
    except ValueError as e:
        logger.error(f"Refusing to read cache: {e}")
        return None

    if not os.path.exists(cache_file):
        return None

    try:
        with open(cache_file, 'r', encoding='utf-8') as f:
            cached_data = json.load(f)

        # Check if cache is expired
        cache_time = datetime.fromtimestamp(os.path.getmtime(cache_file))
        if not allow_stale and datetime.now() - cache_time > timedelta(hours=CACHE_EXPIRY_HOURS):
            logger.debug(f"Cache for {key} is expired")
            os.remove(cache_file)
            return None

        logger.debug(f"Using cached data for {key}")
        return cached_data
    except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
        logger.error(f"Error reading cache for {key}: {e}")
        if os.path.exists(cache_file):
            os.remove(cache_file)
        return None

def cache_version_info(key: str, data: Dict[str, Any]) -> None:
    """Cache version information.

    Args:
        key: Cache key
        data: Data to cache (must be JSON-serializable)
    """
    ensure_cache_dir()
    try:
        cache_file = get_cache_file_path(key)
    except ValueError as e:
        logger.error(f"Refusing to write cache: {e}")
        return

    try:
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        logger.debug(f"Cached data for {key}")
    except (TypeError, OSError) as e:
        logger.error(f"Error caching data for {key}: {e}")

def clear_cache() -> None:
    """Clear all cached data."""
    if os.path.exists(CACHE_DIR):
        import shutil
        shutil.rmtree(CACHE_DIR)
        logger.info("Cache cleared")

def print_header() -> None:
    """Print a nicely formatted header with script version and date."""
    header = f"""
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║    ██████╗ ██╗    ██╗███╗   ██╗███████╗██████╗ ██████╗       ║
║   ██╔═══██╗██║    ██║████╗  ██║██╔════╝██╔══██╗██╔══██╗      ║
║   ██║   ██║██║ █╗ ██║██╔██╗ ██║█████╗  ██████╔╝██████╔╝      ║
║   ██║   ██║██║███╗██║██║╚██╗██║██╔══╝  ██╔══██╗██╔═══╝       ║
║   ╚██████╔╝╚███╔███╔╝██║ ╚████║███████╗██║  ██║██║           ║
║    ╚═════╝  ╚══╝╚══╝ ╚═╝  ╚═══╝╚══════╝╚═╝  ╚═╝╚═╝           ║
║                                                              ║
║                      Docker Server Utility                   ║
║                                                              ║
╠══════════════════════════════════════════════════════════════╣
║    Version: {SCRIPT_VERSION:<12}              Date: {SCRIPT_DATE:<12}     ║
╚══════════════════════════════════════════════════════════════╝
"""
    print(header)
    # First line of every run: a pasted log should say which version produced
    # it and whether anything was left out of the screen.
    mode = "verbose" if VERBOSE else "lean, -v for details"
    print(f"  Mode: {mode}  ·  full log: {_log_file}\n")
    logger.info(f"Running getScripts.py version {SCRIPT_VERSION} ({SCRIPT_DATE})")

def retry_on_exception(retries: int = 3, delay: int = 1):
    """Decorator to retry functions on exception.
    
    Args:
        retries (int): Number of retry attempts
        delay (int): Delay between retries in seconds
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for i in range(retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if i == retries - 1:
                        logger.error(f"Failed after {retries} attempts: {str(e)}")
                        raise
                    logger.warning(f"Attempt {i + 1} failed: {str(e)}")
                    time.sleep(delay)
        return wrapper
    return decorator

def is_fastfetch_installed() -> Tuple[bool, Optional[str]]:
    """Check if fastfetch is installed and get its version.
    
    Returns:
        Tuple[bool, Optional[str]]: Installation status and version if installed
    """
    try:
        result = subprocess.run(
            ["fastfetch", "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False
        )
        if result.returncode == 0:
            output = result.stdout.strip() or result.stderr.strip()
            parts = output.split()
            if len(parts) >= 2:
                version = parts[1]
                logger.info(f"Fastfetch version {version} found")
                return True, version
            logger.warning("Could not parse Fastfetch version")
            return False, None
        logger.error(f"Fastfetch error: {result.stderr.strip()}")
        return False, None
    except FileNotFoundError:
        logger.info("Fastfetch not found")
        return False, None


def normalize_zoxide_version(version: str) -> str:
    """Normalize zoxide version string for comparison.

    Handles version strings like 'v0.4.3-unknown', '0.9.7', 'v0.9.7' etc.
    Removes 'v' prefix and any suffixes like '-unknown', '-dirty'.

    Args:
        version: Raw version string from zoxide --version output

    Returns:
        Normalized version string (e.g., '0.4.3')
    """
    if not version:
        return ""
    # Strip 'v' prefix
    clean_version = version.lstrip('v')
    # Remove common suffixes like '-unknown', '-dirty', etc.
    # Take only the numeric version part (e.g., '0.4.3' from '0.4.3-unknown')
    if '-' in clean_version:
        clean_version = clean_version.split('-')[0]
    return clean_version


# =============================================================================
# FISH SHELL SUPPORT (New in v7.0.0)
# =============================================================================

def probe_output(argv: List[str], timeout: float = 10) -> Optional[str]:
    """Run a `--version`-style probe under the C locale and return its output.

    Why the locale is forced: tools localise their version line. Fish 4.9
    prints „fish, Version 4.9.3“ (capital V) under a German LANG, and until
    27.10.2026 the case-sensitive match here treated a freshly installed Fish
    as missing - the run went on without a word, no configuration was copied
    and no shell change was offered. The operator's locale is not ours to
    choose, so every probe speaks C.

    Returns stdout+stderr on exit 0, "" on a non-zero exit, None when the
    binary is missing or the probe could not run at all.
    """
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    # mcedit --version exits 1 with "The TERM environment variable is unset!"
    # when nothing exported TERM (a container exec, a bare cron) - the probe
    # is not a terminal session and must not depend on one.
    env.setdefault("TERM", "dumb")
    try:
        result = subprocess.run(argv, capture_output=True, text=True,
                                timeout=timeout, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return ""
    return (result.stdout or "") + (result.stderr or "")


def is_fish_installed() -> Tuple[bool, Optional[str]]:
    """Check if Fish shell is installed and get its version.

    Returns:
        Tuple[bool, Optional[str]]: Installation status and version if installed
    """
    output = probe_output(["fish", "--version"])
    if output is None:
        logger.info("Fish shell not found")
        return False, None
    # Fish version output: "fish, version 4.0.0" - or "Version" (see probe_output)
    version_match = re.search(r'version (\d+\.\d+\.\d+)', output, re.IGNORECASE)
    if version_match:
        version = version_match.group(1)
        logger.info(f"Fish shell version {version} found")
        return True, version
    return False, None


def is_zsh_installed() -> Tuple[bool, Optional[str]]:
    """Check if ZSH is installed and get its version.

    Returns:
        Tuple[bool, Optional[str]]: Installation status and version if installed
    """
    output = probe_output(["zsh", "--version"])
    if output is None:
        logger.info("ZSH not found")
        return False, None
    # Output: "zsh 5.9 (x86_64-debian-linux-gnu)"
    match = re.search(r'zsh (\d+\.\d+(?:\.\d+)?)', output, re.IGNORECASE)
    if match:
        version = match.group(1)
        logger.info(f"ZSH version {version} found")
        return True, version
    return False, None


def is_fish_repo_configured() -> bool:
    """Check if the official Fish shell repository is already configured.
    Checks both legacy .list format and modern DEB822 .sources format.

    Returns:
        bool: True if Fish repo is configured
    """
    repo_list = "/etc/apt/sources.list.d/shells:fish:release:4.list"
    # Alternative name (some systems replace : with _)
    repo_list_alt = "/etc/apt/sources.list.d/shells_fish_release_4.list"
    # DEB822 format used by modern Debian (Trixie/13+)
    repo_sources = "/etc/apt/sources.list.d/shells:fish:release:4.sources"
    repo_sources_alt = "/etc/apt/sources.list.d/shells_fish_release_4.sources"
    # PPA list for Ubuntu
    ppa_list = "/etc/apt/sources.list.d/fish-shell-ubuntu-release-4"

    # Check for Debian-style repo (.list or .sources)
    if (os.path.exists(repo_list) or os.path.exists(repo_list_alt) or
            os.path.exists(repo_sources) or os.path.exists(repo_sources_alt)):
        return True

    # Check for Ubuntu PPA (glob pattern for different Ubuntu versions)
    import glob as glob_module
    if glob_module.glob(f"{ppa_list}*.list") or glob_module.glob(f"{ppa_list}*.sources"):
        return True

    return False


def is_fish_repo_key_present() -> bool:
    """Check if the Fish OBS repository signing key is present.

    A .list file without its signing key leaves apt broken system-wide
    (signature verification fails on every 'apt update').

    Returns:
        bool: True if a signing key for the Fish OBS repo exists
    """
    key_files = [
        "/etc/apt/trusted.gpg.d/shells_fish_release_4.asc",
        "/etc/apt/trusted.gpg.d/shells_fish_release_4.gpg",
    ]
    # Empty key files (from failed downloads in earlier versions) count as missing
    return any(os.path.isfile(key) and os.path.getsize(key) > 0 for key in key_files)


def fix_apt_keyring_permissions() -> None:
    """Make the Fish repository signing key readable by apt's '_apt' user.

    apt drops privileges to '_apt' before verifying repository signatures. A
    keyring file without world-read permission is silently ignored, and apt
    warns about it once per configured repository:

        W: ... The key(s) in the keyring /etc/apt/trusted.gpg.d/<key> are
           ignored as the file is not readable by user '_apt'

    The key is staged via tempfile.mkstemp(), which always creates the file
    with 0600 regardless of umask, and 'mv' preserves that mode - so every
    installation using this code path ends up with an unreadable keyring.

    Runs on every invocation, not only on key import, so installations created
    by earlier versions are repaired as well. Never raises - a failed chmod
    leaves cosmetic warnings, it must not abort the Fish setup.
    """
    for key_file in (
        "/etc/apt/trusted.gpg.d/shells_fish_release_4.asc",
        "/etc/apt/trusted.gpg.d/shells_fish_release_4.gpg",
    ):
        try:
            if not os.path.isfile(key_file):
                continue
            # Only touch keys that are actually unreadable for others
            if os.stat(key_file).st_mode & stat.S_IROTH:
                continue
            logger.info(f"Fixing apt keyring permissions: {key_file}")
            run_command(f"sudo chmod 644 {key_file}")
        except OSError as e:
            logger.warning(f"Could not check/fix permissions of {key_file}: {e}")


def cleanup_duplicate_fish_repo() -> None:
    """Remove duplicate Fish repository entries.
    If both .list and .sources files exist, remove the .list file
    since .sources (DEB822 format) is the modern standard.
    """
    list_file = "/etc/apt/sources.list.d/shells:fish:release:4.list"
    sources_file = "/etc/apt/sources.list.d/shells:fish:release:4.sources"

    if os.path.exists(list_file) and os.path.exists(sources_file):
        logger.info("Duplicate Fish repository detected (.list + .sources), removing .list file...")
        try:
            run_command(f"sudo rm -f {list_file}")
            logger.info(f"Removed duplicate {list_file}")
        except Exception as e:
            logger.warning(f"Failed to remove duplicate Fish repo file: {e}")


def install_fish_if_needed() -> Tuple[bool, bool]:
    """Install or upgrade Fish shell from official repository.

    Uses official Fish shell repositories:
    - Debian: OpenSUSE Build Service (shells:fish:release:4)
    - Ubuntu: Launchpad PPA (ppa:fish-shell/release-4)

    Always ensures the official repository is configured and Fish is upgraded
    to the latest available version.

    Returns:
        Tuple[bool, bool]: (is_available, needs_migration)
            - is_available: True if Fish 4.0+ is available after this function
            - needs_migration: True if this is a fresh install or migration from system packages
              (triggers legacy cleanup and shell change prompt)
    """
    installed, current_version = is_fish_installed()
    needs_migration = False
    repo_was_added = False

    # Check if we have sudo privileges
    if not is_root_or_has_sudo():
        logger.warning("Cannot install/upgrade Fish without sudo privileges")
        return installed, False

    # Clean up duplicate repository entries (.list + .sources)
    cleanup_duplicate_fish_repo()

    os_id, os_version = get_os_info()

    # =========================================================================
    # UBUNTU: Use Launchpad PPA
    # =========================================================================
    if os_id == "ubuntu":
        try:
            # Check if PPA needs to be added
            if not is_fish_repo_configured():
                logger.info("Adding official Fish shell PPA repository...")
                run_command("sudo apt-add-repository -y ppa:fish-shell/release-4", check=True)
                repo_was_added = True
                needs_migration = True  # Migration from system packages

            # Always update and upgrade to get latest version
            run_command("sudo apt update", check=True)

            if installed:
                logger.info(f"Fish {current_version} installed, checking for updates...")
                run_command("sudo apt install -y --only-upgrade fish", check=True)
            else:
                logger.info("Installing Fish shell from official PPA...")
                run_command("sudo apt install -y fish", check=True)
                needs_migration = True  # Fresh install

            # Verify installation
            installed, new_version = is_fish_installed()
            if installed:
                _record_fish_outcome(current_version, new_version)
                return True, needs_migration
        except Exception as e:
            logger.error(f"Failed to install/upgrade Fish from PPA: {e}")
            record_install("fish", "failed", f"{e} - see ~/getscripts.log")
            return installed, False

    # =========================================================================
    # DEBIAN: Use OpenSUSE Build Service repository
    # =========================================================================
    elif os_id == "debian":
        # Map Debian version to repository name
        # VERSION_ID: 12 = Bookworm, 13 = Trixie
        debian_repos = {
            "12": "Debian_12",
            "13": "Debian_13",
        }

        # Handle testing/unstable (no VERSION_ID or unusual values)
        if os_version not in debian_repos:
            # Try to detect from VERSION_CODENAME
            try:
                with open("/etc/os-release") as f:
                    content = f.read()
                if "bookworm" in content.lower():
                    os_version = "12"
                elif "trixie" in content.lower():
                    os_version = "13"
                else:
                    # Default to latest stable
                    logger.warning(f"Unknown Debian version '{os_version}', defaulting to Debian 13")
                    os_version = "13"
            except:
                os_version = "13"

        debian_version = debian_repos.get(os_version, "Debian_13")
        repo_url = f"https://download.opensuse.org/repositories/shells:/fish:/release:/4/{debian_version}/"
        key_url = f"https://download.opensuse.org/repositories/shells:fish:release:4/{debian_version}/Release.key"

        repo_list_path = "/etc/apt/sources.list.d/shells:fish:release:4.list"

        try:
            # Repair half-configured state: .list present but signing key missing
            # (e.g. earlier run failed during key import) - breaks every 'apt update'
            key_repair_needed = os.path.exists(repo_list_path) and not is_fish_repo_key_present()

            # Migrate legacy plain-http repo entries to https
            http_repair_needed = False
            if os.path.exists(repo_list_path):
                try:
                    with open(repo_list_path) as repo_file:
                        http_repair_needed = "http://" in repo_file.read()
                except OSError:
                    pass

            # Check if repository needs to be added or repaired
            if not is_fish_repo_configured() or key_repair_needed or http_repair_needed:
                logger.info(f"Adding official Fish shell repository for {debian_version}...")

                # Add repository
                repo_list_content = f"deb {repo_url} /"
                write_system_file(repo_list_path, repo_list_content)

                # Import signing key as ASCII-armored .asc (supported since apt 1.4,
                # Debian 9+) - avoids dependency on gnupg, which minimal images lack.
                # Download to temp file first so a failed download propagates as error
                # instead of leaving an empty key file behind (no pipefail in /bin/sh).
                # Use a securely-created temp path (unpredictable name) instead of a
                # fixed /tmp filename to avoid symlink/race attacks as root.
                logger.info("Importing Fish shell repository signing key...")
                key_tmp_fd, key_tmp_path = tempfile.mkstemp(suffix=".asc")
                os.close(key_tmp_fd)
                try:
                    run_command(
                        f"curl -fsSL --max-time {DOWNLOAD_TIMEOUT} {key_url} -o {key_tmp_path} && "
                        f"sudo mv {key_tmp_path} /etc/apt/trusted.gpg.d/shells_fish_release_4.asc",
                        shell=True, check=True
                    )
                finally:
                    if os.path.exists(key_tmp_path):
                        os.unlink(key_tmp_path)

                repo_was_added = True
                needs_migration = True  # Migration from system packages

            # mkstemp() creates the staged key with 0600 and 'mv' keeps that
            # mode - unreadable for '_apt'. Runs unconditionally so hosts set
            # up by earlier versions are repaired too; they never re-import.
            fix_apt_keyring_permissions()

            # Always update and upgrade to get latest version
            run_command("sudo apt update", check=True)

            if installed:
                logger.info(f"Fish {current_version} installed, checking for updates...")
                run_command("sudo apt install -y --only-upgrade fish", check=True)
            else:
                logger.info("Installing Fish shell from official repository...")
                run_command("sudo apt install -y fish", check=True)
                needs_migration = True  # Fresh install

            # Verify installation
            installed, new_version = is_fish_installed()
            if installed:
                _record_fish_outcome(current_version, new_version)
                return True, needs_migration
        except Exception as e:
            logger.error(f"Failed to install/upgrade Fish from official repository: {e}")

            # Remove the half-configured repo so apt keeps working system-wide
            logger.info("Removing Fish OBS repository files to keep apt functional...")
            run_command(
                f"sudo rm -f {repo_list_path} "
                "/etc/apt/trusted.gpg.d/shells_fish_release_4.asc "
                "/etc/apt/trusted.gpg.d/shells_fish_release_4.gpg",
                shell=True
            )

            # Fallback: install Fish from Debian repos (frozen version, better than
            # none). The OBS repo setup is retried on the next script run.
            try:
                run_command("sudo apt update", check=True)
                if not installed:
                    logger.info("Installing Fish shell from Debian repositories (fallback)...")
                    run_command("sudo apt install -y fish", check=True)
                    needs_migration = True
                installed, new_version = is_fish_installed()
                if installed:
                    logger.warning(
                        f"Fish {new_version} available from Debian repos only - "
                        "official OBS repo setup failed, will retry on next run"
                    )
                    _record_fish_outcome(current_version, new_version)
                    return True, needs_migration
            except Exception as fallback_error:
                logger.error(f"Fallback installation from Debian repositories also failed: {fallback_error}")
            record_install("fish", "failed", f"{e} - see ~/getscripts.log")
            return installed, False

    else:
        logger.warning(f"Unsupported OS: {os_id}. Cannot install Fish shell automatically.")
        return installed, False

    # apt reported success and the probe still found nothing. Until 27.10.2026
    # this was a silent `return False, False` - the run went on, the install
    # report never mentioned the shell, and the operator learned of it from
    # a failing `source ~/.config/fish/config.fish` at the very end.
    record_install("fish", "failed",
                   "apt reported success, but `fish --version` gave no version - see ~/getscripts.log")
    return False, False


def _record_fish_outcome(previous: Optional[str], current: Optional[str]) -> None:
    """One install-report line for the shell: installed/upgraded or already current."""
    if current != previous:
        logger.info(f"Fish shell upgraded: {previous or 'not installed'} → {current}")
        record_install("fish", "installed", f"v{current}")
    else:
        logger.info(f"Fish shell {current} is already the latest version")
        record_install("fish", "ok", f"v{current}")


def is_starship_installed() -> Tuple[bool, Optional[str]]:
    """Check if Starship prompt is installed and get its version.

    Returns:
        Tuple[bool, Optional[str]]: Installation status and version if installed
    """
    output = probe_output(["starship", "--version"])
    if output is None:
        logger.info("Starship not found")
        return False, None
    # Starship version output: "starship 1.17.1"
    match = re.search(r'starship (\S+)', output, re.IGNORECASE)
    if match:
        version = match.group(1)
        logger.info(f"Starship version {version} found")
        return True, version
    return False, None


def install_starship_if_needed() -> bool:
    """Install Starship prompt if not installed.

    Downloads the official release binary from GitHub instead of piping
    the remote install.sh into a root shell.

    Returns:
        bool: True if Starship is available
    """
    installed, current_version = is_starship_installed()

    if installed:
        logger.info(f"Starship {current_version} is already installed")
        return True

    logger.info("Installing Starship prompt...")
    try:
        machine = platform.machine().lower()
        target = "aarch64-unknown-linux-musl" if machine in ("aarch64", "arm64") else "x86_64-unknown-linux-musl"
        tarball_url = f"https://github.com/starship/starship/releases/latest/download/starship-{target}.tar.gz"
        # Securely-created temp path (unpredictable name) instead of a fixed
        # /tmp filename to avoid symlink/race attacks as root.
        tmp_fd, tmp_tarball = tempfile.mkstemp(suffix=".tar.gz")
        os.close(tmp_fd)
        try:
            logger.info(f"Downloading Starship release binary ({target})...")
            run_command(f"curl -fsSL --max-time {DOWNLOAD_TIMEOUT} {tarball_url} -o {tmp_tarball}", shell=True, check=True)
            run_command(f"sudo tar -xzf {tmp_tarball} -C /usr/local/bin starship", shell=True, check=True)
            run_command("sudo chmod 755 /usr/local/bin/starship", shell=True, check=True)
        finally:
            if os.path.exists(tmp_tarball):
                os.remove(tmp_tarball)

        installed, new_version = is_starship_installed()
        if installed:
            logger.info(f"Starship {new_version} installed successfully")
            return True
    except Exception as e:
        logger.error(f"Failed to install Starship: {e}")

    return False


def is_fisher_installed() -> bool:
    """Check if Fisher plugin manager is installed for Fish.

    Returns:
        bool: True if Fisher is installed
    """
    fisher_path = os.path.expanduser("~/.config/fish/functions/fisher.fish")
    return os.path.exists(fisher_path)


def install_fisher_if_needed() -> bool:
    """Install Fisher plugin manager for Fish if not installed.

    Returns:
        bool: True if Fisher is available
    """
    if is_fisher_installed():
        logger.info("Fisher is already installed")
        return True

    # Check if Fish is available
    installed, _ = is_fish_installed()
    if not installed:
        logger.warning("Cannot install Fisher without Fish shell")
        return False

    logger.info("Installing Fisher plugin manager...")
    try:
        # Bootstrap from the latest tagged release instead of the moving
        # main branch (reproducible, no unreviewed HEAD code)
        fisher_ref = "4.4.5"
        try:
            response = requests.get(
                "https://api.github.com/repos/jorgebucaran/fisher/releases/latest", timeout=15
            )
            if response.status_code == 200:
                fisher_ref = response.json().get("tag_name", fisher_ref).lstrip("v")
        except Exception:
            logger.warning(f"Could not resolve latest Fisher release, using {fisher_ref}")
        install_cmd = (
            f'fish -c "curl -sL --max-time {DOWNLOAD_TIMEOUT} https://raw.githubusercontent.com/jorgebucaran/fisher/{fisher_ref}/functions/fisher.fish'
            f' | source && fisher install jorgebucaran/fisher@{fisher_ref}"'
        )
        run_command(install_cmd, shell=True, check=True)

        if is_fisher_installed():
            logger.info("Fisher installed successfully")
            return True
    except Exception as e:
        logger.error(f"Failed to install Fisher: {e}")

    return False


# A personal account whose shell configuration is synchronised by SCCS
# (SkillsCommandsConfigsSync) must not get ours: copy_fish_configuration()
# overwrites every conf.d file of the same name and prunes every other
# NN-name.fish, which on 19.11.2026 deleted a developer's own hooks and PATH
# entries. Only homes NOT owned by root are protected - /root on a customer
# server always gets the ownERP configuration.
SCCS_CONFIG_RELPATH = os.path.join(".config", "sccs", "config.yaml")
SCCS_SKIP_DETAIL = "managed by SCCS (~/.config/sccs/config.yaml), left untouched"
_YAML_FALSE = {"false", "no", "off"}


def sccs_manages(home: str, category: str) -> bool:
    """True when SCCS keeps `category` in sync for this (non-root) home.

    SCCS enables `fish_config` and `starship_config` by default, so a category
    counts as managed unless its block explicitly says `enabled: false`. An
    SCCS config that cannot be read counts as managed too: skipping a copy
    costs an outdated alias, overwriting costs the user's files.
    Line-based on purpose - getScripts.py does not depend on PyYAML.
    """
    try:
        if os.stat(home).st_uid == 0:
            return False
    except OSError:
        return False
    config_path = os.path.join(home, SCCS_CONFIG_RELPATH)
    if not os.path.isfile(config_path):
        return False
    try:
        with open(config_path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except (OSError, UnicodeDecodeError) as e:
        logger.info(f"SCCS config unreadable ({e}), treating {category} as managed")
        return True

    header = re.compile(rf"^(\s*){re.escape(category)}:\s*(#.*)?$")
    enabled = re.compile(r"^\s*enabled:\s*([^\s#]+)")
    for index, line in enumerate(lines):
        match = header.match(line)
        if not match:
            continue
        indent = len(match.group(1))
        for inner in lines[index + 1:]:
            if not inner.strip() or inner.lstrip().startswith("#"):
                continue
            if len(inner) - len(inner.lstrip()) <= indent:
                break
            flag = enabled.match(inner)
            if flag:
                return flag.group(1).strip("'\"").lower() not in _YAML_FALSE
        break
    return True


def copy_fish_configuration(_myhome: str, myodoo_docker: str) -> bool:
    """Copy Fish shell configuration from repository to user's config directory.

    Args:
        _myhome: User's home directory
        myodoo_docker: Path to myodoo-docker repository

    Returns:
        bool: True if configuration was copied successfully
    """
    import shutil

    source_fish_dir = os.path.join(myodoo_docker, "fish")
    target_fish_dir = os.path.join(_myhome, ".config", "fish")

    if not os.path.exists(source_fish_dir):
        logger.warning(f"Fish configuration not found in repository: {source_fish_dir}")
        return False

    try:
        # Create target directory if it doesn't exist
        ensure_directory_exists(target_fish_dir)

        # Backup existing configuration
        if os.path.exists(os.path.join(target_fish_dir, "config.fish")):
            backup_path = os.path.join(target_fish_dir, "config.fish.bak")
            logger.info(f"Backing up existing Fish config to {backup_path}")
            shutil.copy2(os.path.join(target_fish_dir, "config.fish"), backup_path)

        # Copy config.fish
        source_config = os.path.join(source_fish_dir, "config.fish")
        if os.path.exists(source_config):
            shutil.copy2(source_config, os.path.join(target_fish_dir, "config.fish"))
            logger.info("Copied config.fish")

        # Copy conf.d directory
        source_confd = os.path.join(source_fish_dir, "conf.d")
        target_confd = os.path.join(target_fish_dir, "conf.d")
        if os.path.exists(source_confd):
            ensure_directory_exists(target_confd)
            source_confd_names = set()
            for item in os.listdir(source_confd):
                source_item = os.path.join(source_confd, item)
                target_item = os.path.join(target_confd, item)
                if os.path.isfile(source_item):
                    source_confd_names.add(item)
                    shutil.copy2(source_item, target_item)
            logger.info("Copied conf.d/ modules")

            # Prune stale managed conf.d modules left by older script versions
            # (the deploy is otherwise a merge, never a replace). Only files
            # matching our NN-name.fish convention are removed; user-added files
            # and functions/ (fisher.fish, funcsaved) are never touched.
            managed_confd = re.compile(r"^\d{2}-.*\.fish$")
            for item in os.listdir(target_confd):
                if managed_confd.match(item) and item not in source_confd_names:
                    try:
                        os.remove(os.path.join(target_confd, item))
                        logger.info(f"Removing stale managed conf.d file: {item}")
                    except OSError as e:
                        logger.warning(f"Could not remove stale conf.d file {item}: {e}")

        # Copy functions directory (Linux-specific)
        source_functions = os.path.join(source_fish_dir, "functions", "linux")
        target_functions = os.path.join(target_fish_dir, "functions")
        if os.path.exists(source_functions):
            ensure_directory_exists(target_functions)
            for item in os.listdir(source_functions):
                source_item = os.path.join(source_functions, item)
                target_item = os.path.join(target_functions, item)
                if os.path.isfile(source_item):
                    shutil.copy2(source_item, target_item)
            logger.info("Copied functions/")

        logger.info("Fish configuration copied successfully")
        return True

    except Exception as e:
        logger.error(f"Error copying Fish configuration: {e}")
        return False


def copy_starship_configuration(_myhome: str, myodoo_docker: str) -> bool:
    """Copy Starship configuration from repository.

    Args:
        _myhome: User's home directory
        myodoo_docker: Path to myodoo-docker repository

    Returns:
        bool: True if configuration was copied successfully
    """
    import shutil

    source_starship = os.path.join(myodoo_docker, "starship.toml")
    target_starship = os.path.join(_myhome, ".config", "starship.toml")

    if not os.path.exists(source_starship):
        logger.warning(f"Starship configuration not found: {source_starship}")
        return False

    try:
        target_dir = os.path.dirname(target_starship)
        ensure_directory_exists(target_dir)

        if os.path.exists(target_starship):
            backup_path = f"{target_starship}.bak"
            logger.info(f"Backing up existing Starship config to {backup_path}")
            shutil.copy2(target_starship, backup_path)

        shutil.copy2(source_starship, target_starship)
        logger.info("Starship configuration copied successfully")
        return True

    except Exception as e:
        logger.error(f"Error copying Starship configuration: {e}")
        return False



def cleanup_legacy_files(_myhome: str, myodoo_docker: str) -> int:
    """Remove legacy files listed in cleanup_legacy.txt.

    Args:
        _myhome: User's home directory
        myodoo_docker: Path to myodoo-docker repository

    Returns:
        int: Number of files/directories removed
    """
    import glob as glob_module

    cleanup_file = os.path.join(myodoo_docker, "cleanup_legacy.txt")

    if not os.path.exists(cleanup_file):
        logger.warning(f"Cleanup list not found: {cleanup_file}")
        return 0

    removed_count = 0
    skipped_count = 0

    try:
        with open(cleanup_file, 'r') as f:
            lines = f.readlines()

        logger.info("=" * 60)
        logger.info("Cleaning up legacy files...")
        logger.info("=" * 60)

        for line in lines:
            line = line.strip()

            # Skip empty lines and comments
            if not line or line.startswith('#'):
                continue

            # Expand wildcards
            pattern = os.path.join(_myhome, line)
            matches = glob_module.glob(pattern)

            if not matches:
                # No matches found, that's OK - file might already be removed
                continue

            for filepath in matches:
                try:
                    if os.path.isfile(filepath):
                        os.remove(filepath)
                        logger.info(f"  Removed: {os.path.basename(filepath)}")
                        removed_count += 1
                    elif os.path.isdir(filepath):
                        import shutil
                        shutil.rmtree(filepath)
                        logger.info(f"  Removed directory: {os.path.basename(filepath)}")
                        removed_count += 1
                except PermissionError:
                    logger.warning(f"  Permission denied: {filepath}")
                    skipped_count += 1
                except Exception as e:
                    logger.warning(f"  Could not remove {filepath}: {e}")
                    skipped_count += 1

        if removed_count > 0:
            logger.info(f"Cleanup complete: {removed_count} items removed")
        else:
            logger.info("Cleanup complete: No legacy files found")

        if skipped_count > 0:
            logger.warning(f"  {skipped_count} items could not be removed")

        return removed_count

    except Exception as e:
        logger.error(f"Error during cleanup: {e}")
        return 0


def prompt_shell_change(_myhome: str) -> bool:
    """Ask user if they want to change their default shell to Fish.

    Args:
        _myhome: User's home directory

    Returns:
        bool: True if shell was changed
    """
    installed, version = is_fish_installed()
    if not installed:
        return False

    try:
        # Check current shell
        current_shell = os.environ.get('SHELL', '')
        if 'fish' in current_shell:
            logger.info("Fish is already the default shell")
            return True

        # Ask user
        print()
        print("=" * 60)
        print(f"  Fish shell {version} has been installed and configured.")
        print("  Fish is now the recommended shell for this environment.")
        print("=" * 60)
        print()

        response = input("Do you want to set Fish as your default shell? (Y/n): ").strip().lower()

        if response == '' or response == 'y' or response == 'yes':
            # Find fish path
            result = subprocess.run(['which', 'fish'], capture_output=True, text=True)
            if result.returncode == 0:
                fish_path = result.stdout.strip()

                # Check if fish is in /etc/shells
                with open('/etc/shells', 'r') as f:
                    shells = f.read()
                if fish_path not in shells:
                    logger.info(f"Adding {fish_path} to /etc/shells")
                    write_system_file("/etc/shells", f"{fish_path}\n", append=True)

                # Change shell
                logger.info(f"Changing default shell to {fish_path}")
                # interactive: chsh asks for a password when the script is not
                # run as root, and a captured prompt is an invisible prompt.
                run_command(f"chsh -s {fish_path}", check=True, interactive=True)
                logger.info("Default shell changed to Fish!")
                print()
                print("Please log out and log back in for the change to take effect.")
                print("Or start Fish now by typing: fish")
                print()
                return True
        else:
            logger.info("Keeping current shell. You can start Fish manually with: fish")
            return False

    except Exception as e:
        logger.error(f"Error changing shell: {e}")
        return False


def is_zoxide_installed() -> Tuple[bool, Optional[str]]:
    """Check if zoxide is installed and get its version.

    Returns:
        Tuple[bool, Optional[str]]: Installation status and normalized version if installed
    """
    # First try the normal PATH
    try:
        result = subprocess.run(
            ["zoxide", "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False
        )
        if result.returncode == 0:
            output = result.stdout.strip() or result.stderr.strip()
            parts = output.split()
            if len(parts) >= 2:
                raw_version = parts[1]
                version = normalize_zoxide_version(raw_version)
                logger.info(f"zoxide version {raw_version} found (normalized: {version})")
                return True, version
    except FileNotFoundError:
        # Try checking in ~/.local/bin directly
        local_zoxide = os.path.expanduser("~/.local/bin/zoxide")
        if os.path.exists(local_zoxide):
            try:
                result = subprocess.run(
                    [local_zoxide, "--version"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    check=False
                )
                if result.returncode == 0:
                    output = result.stdout.strip() or result.stderr.strip()
                    parts = output.split()
                    if len(parts) >= 2:
                        raw_version = parts[1]
                        version = normalize_zoxide_version(raw_version)
                        logger.info(f"zoxide version {raw_version} found in ~/.local/bin (normalized: {version})")
                        return True, version
            except Exception:
                pass

    logger.info("zoxide not found")
    return False, None

@retry_on_exception(retries=3)
def download_and_install_deb(url: str, filename: str) -> None:
    """Download and install a .deb package with retry mechanism and checksum verification.
    
    Args:
        url (str): URL to download the .deb package from
        filename (str): Name to save the file as
    
    Raises:
        Exception: If download or installation fails
    """
    try:
        response = requests.get(url, stream=True, timeout=30)
        response.raise_for_status()

        # Download file in chunks
        block_size = 1024
        with open(filename, 'wb') as file:
            for data in response.iter_content(block_size):
                file.write(data)

        # Verify file exists and is not empty
        if not os.path.exists(filename) or os.path.getsize(filename) == 0:
            raise Exception("Downloaded file is empty or does not exist")

        logger.info(f"Successfully downloaded {filename}")

        # Install the package - through run_command(), which drops the sudo
        # word as root (a root-only host has no sudo package).
        run_command(f"sudo dpkg -i {filename}", check=True, capture_output=True)
        logger.info(f"Successfully installed {filename}")
        
        # Cleanup
        os.remove(filename)
        logger.info(f"Cleaned up {filename}")
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Download failed: {str(e)}")
        raise
    except subprocess.CalledProcessError as e:
        logger.error(f"Installation failed: {str(e)}")
        if os.path.exists(filename):
            os.remove(filename)
        raise
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        if os.path.exists(filename):
            os.remove(filename)
        raise

def get_latest_fastfetch_version() -> Tuple[Optional[str], Optional[List[Dict]]]:
    """Get the latest version of fastfetch from GitHub releases.
    
    Returns:
        Tuple[Optional[str], Optional[List[Dict]]]: Version and assets if available
    """
    cache_key = "fastfetch_latest"
    try:
        response = requests.get("https://api.github.com/repos/fastfetch-cli/fastfetch/releases/latest", timeout=15)
        if response.status_code == 200:
            data = response.json()
            version = data["tag_name"].lstrip('v')
            assets = data["assets"]
            logger.info(f"Found latest FastFetch version: {version}")

            # Cache the result (fallback for future runs when GitHub is down)
            cache_version_info(cache_key, {"version": version, "assets": assets})
            return version, assets
        logger.error(f"Failed to get latest fastfetch version. Status code: {response.status_code}")
    except Exception as e:
        logger.error(f"Error fetching latest fastfetch version: {str(e)}")

    # Fallback: cached value (even stale) so a GitHub outage never blocks the run
    cached_data = get_cached_version(cache_key, allow_stale=True)
    if cached_data:
        logger.warning(f"GitHub not reachable - using cached FastFetch version {cached_data.get('version')}")
        return cached_data.get("version"), cached_data.get("assets")
    return None, None

def get_fastfetch_download_url(_version: str, os_id: str, assets: Optional[List[Dict]] = None) -> Optional[str]:
    """Get the appropriate download URL for fastfetch based on OS.

    Args:
        _version: Version string (currently unused, reserved for future use)
        os_id: Operating system ID
        assets: Optional list of release assets

    Returns:
        Optional[str]: Download URL if found
    """
    try:
        if not assets:
            # Try to get from cache or fetch again
            _, assets = get_latest_fastfetch_version()
            if not assets:
                logger.error("No release assets found")
                return None

        if os_id == "ubuntu" or os_id == "debian":
            arch = "amd64" if platform.machine() == "x86_64" else "arm64"
            target_package = f"fastfetch-linux-{arch}.deb"
            
            # Log available assets for debugging
            logger.info("Available FastFetch packages:")
            for asset in assets:
                logger.info(f"- {asset['name']}")
                if asset["name"] == target_package:
                    logger.info(f"Found matching package: {asset['name']}")
                    return asset["browser_download_url"]
            
            logger.error(f"Package {target_package} not found in release assets")
    except Exception as e:
        logger.error(f"Error getting fastfetch download URL: {str(e)}")
    return None

def install_fastfetch_if_needed() -> None:
    """Install or update fastfetch to the latest version."""
    try:
        os_id, _ = get_os_info()
        
        # Skip if not on Linux
        if os_id not in ["ubuntu", "debian"]:
            logger.info("Fastfetch auto-update only supported on Ubuntu/Debian")
            return

        # Get current version if installed
        installed, current_version = is_fastfetch_installed()
        logger.info(f"Current FastFetch version: {current_version if installed else 'not installed'}")
        
        # Get latest version from GitHub
        latest_version, assets = get_latest_fastfetch_version()
        if not latest_version:
            logger.error("Could not determine latest fastfetch version")
            return

        # Check if update is needed
        if installed and current_version == latest_version:
            logger.info(f"Fastfetch is already at the latest version ({latest_version})")
            return

        # Get download URL
        download_url = get_fastfetch_download_url(latest_version, os_id, assets)
        if not download_url:
            logger.error("Could not find appropriate fastfetch package")
            return

        # Download and install
        filename = f"fastfetch_{latest_version}.deb"
        logger.info(f"Installing fastfetch version {latest_version} from {download_url}...")
        download_and_install_deb(download_url, filename)
        logger.info("Fastfetch installation completed")

    except Exception as e:
        logger.error(f"Error installing fastfetch: {str(e)}")

def get_latest_zoxide_version() -> Optional[str]:
    """Get the latest version of zoxide from GitHub releases.

    Returns:
        Optional[str]: Version string if available
    """
    cache_key = "zoxide_latest"
    try:
        response = requests.get("https://api.github.com/repos/ajeetdsouza/zoxide/releases/latest", timeout=15)
        if response.status_code == 200:
            data = response.json()
            version = data["tag_name"].lstrip('v')
            logger.info(f"Found latest zoxide version: {version}")

            # Cache the result (fallback for future runs when GitHub is down)
            cache_version_info(cache_key, {"version": version})
            return version
        logger.error(f"Failed to get latest zoxide version. Status code: {response.status_code}")
    except Exception as e:
        logger.error(f"Error fetching latest zoxide version: {str(e)}")

    # Fallback: cached value (even stale) so a GitHub outage never blocks the run
    cached_data = get_cached_version(cache_key, allow_stale=True)
    if cached_data:
        logger.warning(f"GitHub not reachable - using cached zoxide version {cached_data.get('version')}")
        return cached_data.get("version")
    return None

def install_zoxide_if_needed(target_version: Optional[str] = None) -> None:
    """Install zoxide if it's not already installed or if the version is outdated."""
    installed, current_version = is_zoxide_installed()

    # Use target_version if provided, otherwise fetch from GitHub
    if target_version:
        latest_version = target_version
    else:
        latest_version = get_latest_zoxide_version()
    if not latest_version:
        logger.warning("Could not determine latest zoxide version, skipping update check")
        if installed:
            logger.info(f"zoxide version {current_version} is already installed.")
            return
        # Use a fallback version if we can't get the latest
        latest_version = "0.9.9"

    if installed:
        if current_version == latest_version:
            logger.info(f"zoxide version {latest_version} is already installed.")
            # Ensure PATH is set correctly
            local_bin = os.path.expanduser("~/.local/bin")
            if local_bin not in os.environ.get("PATH", ""):
                logger.info(f"Adding {local_bin} to PATH...")
                os.environ["PATH"] = f"{local_bin}:{os.environ.get('PATH', '')}"
            return
        else:
            # Compare versions to decide if update is needed
            try:
                from packaging import version as pkg_version
                if pkg_version.parse(current_version) >= pkg_version.parse(latest_version):
                    logger.info(f"zoxide version {current_version} is already up to date (latest: {latest_version}).")
                    return
            except ImportError:
                # Fallback to simple string comparison if packaging module not available
                logger.debug("packaging module not available, falling back to string comparison")
            except Exception as version_error:
                # Handle invalid version strings gracefully
                logger.warning(f"Could not parse zoxide version '{current_version}': {version_error}")
                logger.info("Proceeding with version update check using string comparison")
            logger.info(f"zoxide version {current_version} is installed, updating to version {latest_version}.")
    else:
        logger.info("zoxide is not installed.")

    logger.info(f"Installing zoxide version {latest_version}...")

    # Try system package manager first (apt for Debian/Ubuntu, apk for Alpine)
    os_id, _ = get_os_info()
    if os_id in ("debian", "ubuntu"):
        logger.info("Using apt to install/update zoxide...")
        try:
            run_command("apt-get update -qq", shell=True, check=True, capture_output=True)
            run_command("apt-get install -y -qq zoxide", shell=True, check=True, capture_output=True)
            logger.info("zoxide installed/updated successfully via apt.")
            return
        except Exception as e:
            logger.warning(f"apt install failed: {e}, trying curl installer as fallback...")
    elif os_id == "alpine" or is_musl_system():
        logger.info("Detected musl/Alpine system, using apk to install zoxide...")
        try:
            run_command("apk add --no-cache zoxide", shell=True, check=True, capture_output=True)
            logger.info("zoxide installed successfully via apk.")
            return
        except Exception as e:
            logger.warning(f"apk install failed: {e}")
            logger.warning("zoxide is optional - continuing without it.")
            return

    # Fallback: install the official .deb release from GitHub (replaces the
    # former `curl install.sh | sh` pipe - no remote shell execution as root)
    try:
        machine = platform.machine().lower()
        deb_arch = "arm64" if machine in ("aarch64", "arm64") else "amd64"
        deb_url = f"https://github.com/ajeetdsouza/zoxide/releases/download/v{latest_version}/zoxide_{latest_version}-1_{deb_arch}.deb"
        # Securely-created temp path (unpredictable name) instead of a fixed
        # /tmp filename to avoid symlink/race attacks as root.
        deb_fd, deb_file = tempfile.mkstemp(suffix=".deb")
        os.close(deb_fd)
        try:
            logger.info(f"Downloading zoxide {latest_version} .deb package...")
            run_command(f"curl -fsSL --max-time {DOWNLOAD_TIMEOUT} {deb_url} -o {deb_file}", shell=True, check=True)
            run_command(f"sudo dpkg -i {deb_file}", shell=True, check=True, capture_output=True)
        finally:
            if os.path.exists(deb_file):
                os.remove(deb_file)
        logger.info(f"zoxide {latest_version} installed successfully.")
    except Exception as e:
        logger.warning(f"zoxide installation failed (this is not critical): {str(e)}")
        if hasattr(e, 'stderr') and e.stderr:
            logger.warning(f"zoxide install stderr: {e.stderr}")
        logger.warning("zoxide is optional - continuing without it. You can install it manually if needed.")

def ensure_directory_exists(directory: str) -> None:
    """Ensure a directory exists, creating it if necessary."""
    os.makedirs(directory, exist_ok=True)
    logger.info(f"Directory '{directory}' was created or already exists.")

class CommandError(Exception):
    """Custom exception for command execution errors."""
    pass

class InstallationError(Exception):
    """Custom exception for installation errors."""
    pass

# Cap for the failure excerpt: a failed `apt install` can emit hundreds of
# lines, and a warning that scrolls is no better than no warning. The full
# output is in the log file either way.
CHILD_OUTPUT_EXCERPT_LINES = 20

# curl's own stall guard for one-shot binary/tarball downloads (Starship, uv,
# zoxide, the Fish repo signing key): abort a transfer that never completes
# instead of hanging the whole run - the same failure mode fixed for git
# network operations (see GIT_NETWORK_TIMEOUT).
DOWNLOAD_TIMEOUT = 120

# Memoized: _may_capture() is consulted for every command and each miss would
# otherwise cost a `sudo -n true` subprocess.
_sudo_capture_ok: Optional[bool] = None


def _decode_stream(raw) -> str:
    """Decode a captured stdout/stderr stream, bytes or str."""
    if not raw:
        return ""
    if isinstance(raw, bytes):
        return raw.decode('utf-8', errors='replace')
    return str(raw)


def _may_capture(command: str) -> bool:
    """Whether a command's output can be swallowed without hiding a prompt.

    A captured password prompt is an invisible prompt: sudo still reads from
    the terminal, so the run only appears to hang. Commands that may ask are
    therefore streamed even in lean mode.
    """
    global _sudo_capture_ok
    if not command.strip().startswith("sudo "):
        return True
    if _sudo_capture_ok is None:
        _sudo_capture_ok = is_root_or_has_sudo()
    return _sudo_capture_ok


def _log_child_output(command: str, result: subprocess.CompletedProcess) -> None:
    """Record a swallowed child's output in the log file.

    Only called when this function did the capturing (lean mode). Under -v the
    child writes to the terminal directly and nothing is captured, so there is
    nothing here to duplicate.
    """
    for name in ("stdout", "stderr"):
        text = _decode_stream(getattr(result, name, None)).strip()
        if text:
            logger.info(f"[{command}] {name}:\n{text}")


def _child_output_excerpt(result: subprocess.CompletedProcess) -> str:
    """The tail of a failed command's output, for the warning that reports it."""
    lines: List[str] = []
    for name in ("stdout", "stderr"):
        lines.extend(_decode_stream(getattr(result, name, None)).strip().splitlines())
    lines = [line for line in lines if line.strip()]
    if not lines:
        return ""
    if len(lines) > CHILD_OUTPUT_EXCERPT_LINES:
        dropped = len(lines) - CHILD_OUTPUT_EXCERPT_LINES
        lines = [f"... {dropped} earlier line(s) in {_log_file}"] + lines[-CHILD_OUTPUT_EXCERPT_LINES:]
    return "\n".join(lines)


# `sudo` in command position: at the start, or right after a shell operator.
# Quoted occurrences ('echo "sudo x"') are preceded by a quote and stay.
_SUDO_PREFIX_RE = re.compile(r"(^|[;&|]\s*)sudo\s+")


def strip_sudo_for_root(command: str) -> str:
    """Drop every command-position `sudo` when this process already is root.

    Every privileged command in this script is spelled `sudo …`, although
    `ups` runs it as root. A minimal Debian installed root-only has no sudo
    package, and on 27.10.2026 such a host failed every apt call and aborted
    in install_packages() - the spelling was the only reason. Nothing is
    stripped for a normal user: there sudo is the privilege, not a word.
    """
    if os.geteuid() != 0:
        return command
    return _SUDO_PREFIX_RE.sub(r"\1", command)


def write_system_file(path: str, content: str, append: bool = False) -> None:
    """Write (or append to) a root-owned file: directly as root, via `sudo tee`
    otherwise. The seven `subprocess.run(["sudo", "tee", …])` calls this
    replaces could not run on a root-only host without the sudo package."""
    if os.geteuid() == 0:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "a" if append else "w", encoding="utf-8") as handle:
            handle.write(content)
        return
    argv = ["sudo", "tee"] + (["-a"] if append else []) + [path]
    subprocess.run(argv, input=content.encode(), check=True, stdout=subprocess.DEVNULL)


def run_command(command: str, check: bool = False, shell: bool = False, capture_output: bool = False,
                 retries: int = 0, interactive: bool = False,
                 timeout: Optional[float] = None, env: Optional[dict] = None) -> subprocess.CompletedProcess:
    """Run a shell command with optional error checking and retry logic.

    Args:
        command: Command to run
        check: Whether to raise exception on non-zero exit
        shell: Whether to run through shell
        capture_output: Whether to capture stdout/stderr
        retries: Number of retry attempts for transient failures
        interactive: Never swallow this command's output, even in lean mode -
            for commands that talk to the operator (chsh)
        timeout: Kill the command after this many seconds and treat it as a
            failure (returncode 124) instead of hanging forever - a stalled
            proxy or an invisible credential prompt with output captured
            would otherwise block the whole run. None (default) keeps the
            previous, unbounded behaviour.
        env: Extra environment variables, merged over a copy of the current
            os.environ (never a replacement), so PATH and friends survive.
            None (default) leaves the environment untouched.

    Returns:
        subprocess.CompletedProcess: Result of the command

    Raises:
        CommandError: If command fails and check=True
    """
    # As root the sudo word is dropped (a root-only host has no sudo package).
    command = strip_sudo_for_root(command)

    # If the command contains shell operators like |, &&, ||, >, <, etc., force shell=True
    if any(op in command for op in ['|', '&&', '||', '>', '<', '>>', '<<']):
        shell = True

    # Child output (apt, git, curl, tar) is the bulk of what an `ups` run puts
    # on screen, and none of it passes through the logger. In lean mode capture
    # it so it lands in the log file instead, and put it back on screen only
    # when the command failed - that is when it is worth reading.
    quiet = (not capture_output and not interactive and not VERBOSE
             and _may_capture(command))
    do_capture = capture_output or quiet

    run_env = None
    if env:
        run_env = os.environ.copy()
        run_env.update(env)

    # Check if we're in a valid directory before running command
    try:
        os.getcwd()
    except FileNotFoundError:
        # If current directory doesn't exist, move to home directory
        logger.warning("Current directory doesn't exist, moving to home directory")
        os.chdir(os.path.expanduser("~"))

    for attempt in range(retries + 1):
        try:
            try:
                if shell:
                    logger.debug(f"Running shell command (attempt {attempt + 1}): {command}")
                    result = subprocess.run(command, shell=True, check=False, capture_output=do_capture,
                                             timeout=timeout, env=run_env)
                else:
                    logger.debug(f"Running command (attempt {attempt + 1}): {command}")
                    result = subprocess.run(command.split(), check=False, capture_output=do_capture,
                                             timeout=timeout, env=run_env)
            except subprocess.TimeoutExpired as timeout_exc:
                logger.warning(f"Command timed out after {timeout}s and was killed: {command}")
                result = subprocess.CompletedProcess(
                    command, 124,
                    stdout=timeout_exc.stdout if timeout_exc.stdout is not None else (b'' if do_capture else None),
                    stderr=timeout_exc.stderr if timeout_exc.stderr is not None else (b'' if do_capture else None),
                )

            if quiet:
                _log_child_output(command, result)

            if result.returncode != 0:
                error_msg = f"Command returned non-zero exit code: {result.returncode}"
                if do_capture:
                    excerpt = _child_output_excerpt(result)
                    if excerpt:
                        error_msg += f"\nOutput:\n{excerpt}"

                if check:
                    raise CommandError(error_msg)
                else:
                    logger.warning(error_msg)

            return result

        except Exception as e:
            if attempt < retries:
                logger.warning(f"Command failed on attempt {attempt + 1}, retrying...")
                time.sleep(2 ** attempt)  # Exponential backoff
            else:
                logger.error(f"Command failed after {retries + 1} attempts: {e}")
                if check:
                    raise CommandError(f"Command failed: {command}") from e
    
    return subprocess.CompletedProcess(command, -1, '', '')  # Return failed result

def is_root_or_has_sudo() -> bool:
    """Check if running as root or has sudo privileges"""
    # Check if running as root
    if os.geteuid() == 0:
        return True

    # Check if sudo is available
    try:
        result = subprocess.run(['sudo', '-n', 'true'],
                              capture_output=True,
                              stderr=subprocess.DEVNULL)
        return result.returncode == 0
    except Exception:
        return False

def is_debian_or_ubuntu() -> bool:
    """Check if the system is Debian or Ubuntu"""
    try:
        with open("/etc/os-release") as f:
            content = f.read().lower()
            return any(os_name in content for os_name in ["debian", "ubuntu"])
    except Exception as e:
        logger.error(f"Error checking OS: {str(e)}")
        return False

def get_os_info():
    """Get operating system information."""
    try:
        with open("/etc/os-release") as f:
            lines = f.readlines()
            info = dict(line.strip().split('=', 1) for line in lines if '=' in line)
            return info.get('ID', '').strip('"'), info.get('VERSION_ID', '').strip('"')
    except:
        return "unknown", ""

def is_musl_system() -> bool:
    """Check if the system uses musl libc (e.g., Alpine Linux).

    Returns:
        bool: True if musl libc is detected, False otherwise
    """
    # Check /etc/os-release for Alpine
    os_id, _ = get_os_info()
    if os_id == "alpine":
        return True
    # Check for musl libc binary
    try:
        result = subprocess.run(
            ["ldd", "--version"],
            capture_output=True, text=True, timeout=5
        )
        output = (result.stdout + result.stderr).lower()
        return "musl" in output
    except Exception:
        return False

def get_pip_version():
    """Get pip version as a tuple of integers."""
    try:
        result = subprocess.run([sys.executable, "-m", "pip", "--version"],
                              capture_output=True, text=True)
        if result.returncode != 0:
            return (0, 0)
        version_str = result.stdout.split()[1]
        return tuple(map(int, version_str.split('.')))
    except:
        return (0, 0)


def is_pip_installed() -> bool:
    """Check if pip module is available for Python."""
    try:
        result = subprocess.run([sys.executable, "-m", "pip", "--version"],
                              capture_output=True, text=True)
        return result.returncode == 0
    except:
        return False


def ensure_pip_installed() -> None:
    """Ensure pip is installed, install via apt if missing."""
    if is_pip_installed():
        logger.info("pip is already installed")
        return

    logger.info("pip is not installed, installing python3-pip via apt...")

    try:
        # Check if we have sudo privileges
        if not is_root_or_has_sudo():
            logger.error("Cannot install python3-pip: no sudo privileges")
            raise RuntimeError("pip is not installed and cannot be installed without sudo")

        # Install python3-pip via apt
        run_command("sudo apt update")
        run_command("sudo apt install -y python3-pip")

        # Verify installation
        if not is_pip_installed():
            raise RuntimeError("Failed to install python3-pip")

        # Show installed version
        version = get_pip_version()
        logger.info(f"pip installed successfully, version: {'.'.join(map(str, version))}")

    except Exception as e:
        logger.error(f"Error installing pip: {str(e)}")
        raise


def get_pip_install_command(package_name: str, upgrade: bool = True) -> str:
    """Generate appropriate pip install command based on system version."""
    os_id, os_version = get_os_info()
    pip_version = get_pip_version()
    
    # Base command
    cmd = [sys.executable, "-m", "pip", "install"]
    
    if upgrade:
        cmd.append("--upgrade")
    
    cmd.extend(["--quiet", "--no-warn-script-location"])
    
    # Add flags based on OS and pip version
    if pip_version >= (23, 1):
        # Newer versions of pip support --break-system-packages
        cmd.append("--break-system-packages")
    elif os_id == "ubuntu" and os_version == "22.04":
        # For Ubuntu 22.04 with older pip, use --user
        cmd.append("--user")
    
    # Only add root-user-action for newer pip versions
    if pip_version >= (21, 3):
        cmd.append("--root-user-action=ignore")
    
    # Add the package name last
    cmd.append(package_name)
    
    return " ".join(cmd)

def get_pip_package_version(package_name: str) -> Optional[str]:
    """Get the installed version of a pip package.
    
    Args:
        package_name: Name of the package
        
    Returns:
        Optional[str]: Version string if installed, None otherwise
    """
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "show", package_name],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            for line in result.stdout.split('\n'):
                if line.startswith('Version:'):
                    return line.split(':', 1)[1].strip()
    except Exception as e:
        logger.error(f"Error getting pip package version for {package_name}: {e}")
    return None

def upgrade_pip_package(package_name: str) -> None:
    """Upgrade a pip package to the latest version only if needed."""
    # Skip packages that should not be upgraded through pip (system-managed)
    system_managed_packages = ["zstd", "pip", "wheel", "setuptools"]

    if package_name in system_managed_packages:
        logger.info(f"Skipping {package_name} upgrade - managed by system package manager.")
        return

    # Check current version
    current_version = get_pip_package_version(package_name)
    
    # Get latest version from PyPI
    latest_version = get_latest_pypi_version(package_name)
    
    if not latest_version:
        logger.warning(f"Could not determine latest version for {package_name}")
        # Install anyway if not installed
        if not current_version:
            cmd = get_pip_install_command(package_name, upgrade=True)
            run_command(cmd)
        return
    
    # Check if update is needed
    if current_version and current_version == latest_version:
        logger.info(f"{package_name} is already at the latest version ({latest_version})")
        return
    
    # Update needed
    logger.info(f"Updating {package_name} from {current_version or 'not installed'} to {latest_version}")
    cmd = get_pip_install_command(package_name, upgrade=True)
    run_command(cmd)

def uninstall_pip_package(package_name: str) -> None:
    """Uninstall a pip package."""
    os_id, os_version = get_os_info()
    pip_version = get_pip_version()
    
    # Base command
    cmd = [sys.executable, "-m", "pip", "uninstall", "-y"]
    
    # Add flags based on OS and pip version
    if pip_version >= (23, 1):
        cmd.append("--break-system-packages")
    elif os_id == "ubuntu" and os_version == "22.04":
        cmd.append("--user")
    
    # Only add root-user-action for newer pip versions
    if pip_version >= (21, 3):
        cmd.append("--root-user-action=ignore")
    
    # Add the package name last
    cmd.append(package_name)
    
    run_command(" ".join(cmd))

def is_pip_package_installed(package_name: str) -> bool:
    """Check if a pip package is installed.
    
    Args:
        package_name (str): Name of the package to check
        
    Returns:
        bool: True if package is installed, False otherwise
    """
    try:
        subprocess.run([sys.executable, "-m", "pip", "show", package_name], 
                      check=True, capture_output=True)
        return True
    except subprocess.CalledProcessError:
        return False

def is_uv_installed() -> bool:
    """Check if uv is installed.

    Checks PATH first, then common installation directories
    (~/.local/bin, ~/.cargo/bin) and adds them to PATH if found.

    Returns:
        bool: True if uv is installed, False otherwise
    """
    # First try uv in current PATH
    try:
        result = subprocess.run(['uv', '--version'], capture_output=True, text=True)
        if result.returncode == 0:
            return True
    except FileNotFoundError:
        pass

    # Check common installation directories
    for bin_dir in [os.path.expanduser("~/.local/bin"), os.path.expanduser("~/.cargo/bin")]:
        uv_path = os.path.join(bin_dir, "uv")
        if os.path.isfile(uv_path) and os.access(uv_path, os.X_OK):
            logger.info(f"Found uv at {uv_path}, adding {bin_dir} to PATH")
            os.environ["PATH"] = f"{bin_dir}:{os.environ.get('PATH', '')}"
            return True

    logger.info("uv is not installed")
    return False

def install_uv() -> bool:
    """Install uv from the official GitHub release tarball.

    Replaces the former `curl https://astral.sh/uv/install.sh | sh` pipe -
    no remote shell execution.

    Returns:
        bool: True if uv is available after installation
    """
    logger.info("Installing uv...")
    try:
        machine = platform.machine().lower()
        target = "aarch64-unknown-linux-gnu" if machine in ("aarch64", "arm64") else "x86_64-unknown-linux-gnu"
        tarball_url = f"https://github.com/astral-sh/uv/releases/latest/download/uv-{target}.tar.gz"
        # Securely-created temp path (unpredictable name) instead of a fixed
        # /tmp filename to avoid symlink/race attacks as root.
        tmp_fd, tmp_tarball = tempfile.mkstemp(suffix=".tar.gz")
        os.close(tmp_fd)
        local_bin = os.path.expanduser("~/.local/bin")
        os.makedirs(local_bin, exist_ok=True)
        try:
            logger.info(f"Downloading uv release tarball ({target})...")
            run_command(f"curl -fsSL --max-time {DOWNLOAD_TIMEOUT} {tarball_url} -o {tmp_tarball}", shell=True, check=True)
            run_command(
                f"tar -xzf {tmp_tarball} -C {local_bin} --strip-components=1 uv-{target}/uv uv-{target}/uvx",
                shell=True, check=True
            )
            run_command(f"chmod 755 {local_bin}/uv {local_bin}/uvx", shell=True, check=True)
        finally:
            if os.path.exists(tmp_tarball):
                os.remove(tmp_tarball)
        # Ensure ~/.local/bin and ~/.cargo/bin are in PATH for current session
        local_bin = os.path.expanduser("~/.local/bin")
        if local_bin not in os.environ.get("PATH", ""):
            os.environ["PATH"] = f"{local_bin}:{os.environ.get('PATH', '')}"
        cargo_bin = os.path.expanduser("~/.cargo/bin")
        if cargo_bin not in os.environ.get("PATH", ""):
            os.environ["PATH"] = f"{cargo_bin}:{os.environ.get('PATH', '')}"
        logger.info("Successfully installed uv")
        return True
    except Exception as e:
        logger.error(f"Failed to install uv: {e}")
        return False

def is_pipx_installed_legacy() -> bool:
    """Check if pipx is still installed (for migration purposes).

    Returns:
        bool: True if pipx is still present
    """
    try:
        result = subprocess.run(['which', 'pipx'], capture_output=True, text=True)
        return result.returncode == 0
    except Exception:
        return False

def migrate_from_pipx() -> None:
    """Migrate from pipx to uv: uninstall pipx tools and remove pipx.
    Non-critical - logs warnings on failure.
    """
    if not is_pipx_installed_legacy():
        return

    logger.info("Migrating from pipx to uv: cleaning up pipx installation...")

    # Uninstall all pipx packages first
    try:
        result = subprocess.run(
            ['pipx', 'list', '--short'],
            capture_output=True, text=True, check=False
        )
        if result.returncode == 0 and result.stdout.strip():
            for line in result.stdout.strip().split('\n'):
                pkg = line.strip().split()[0] if line.strip() else None
                if pkg:
                    logger.info(f"Uninstalling pipx package: {pkg}")
                    try:
                        subprocess.run(['pipx', 'uninstall', pkg], check=False, capture_output=True)
                    except Exception as e:
                        logger.warning(f"Failed to uninstall pipx package {pkg}: {e}")
    except Exception as e:
        logger.warning(f"Failed to list pipx packages: {e}")

    # Remove pipx via apt
    try:
        run_command("sudo apt remove -y pipx")
        logger.info("Successfully removed pipx")
    except Exception as e:
        logger.warning(f"Failed to remove pipx via apt: {e}")

def read_package_versions(filename: str = "packages.txt") -> dict:
    """Read package versions from packages.txt file.
    Supports both '# UV tool packages' and legacy '# PIPX packages' section headers.

    Returns:
        dict: Dictionary containing package types and their versions
    """
    packages = {
        "uv_tools": {},
        "pip": [
            # NOTE: python-dotenv is intentionally NOT here. It is installed via
            # apt (python3-dotenv, see packages.txt # System packages) because
            # modern Debian/Ubuntu mark system python3 externally-managed
            # (PEP 668) and `pip install` as root fails.
        ],
        "system": []
    }

    try:
        with open(filename, 'r') as f:
            current_section = None
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    if "UV tool packages" in line or "PIPX packages" in line:
                        current_section = "uv_tools"
                    elif "PIP packages" in line:
                        current_section = "pip"
                    elif "System packages" in line:
                        current_section = "system"
                    continue

                if current_section == "uv_tools":
                    if "==" in line:
                        name, version = line.split("==")
                        packages["uv_tools"][name.strip()] = version.strip()
                    else:
                        packages["uv_tools"][line.strip()] = None
                elif current_section == "pip":
                    packages["pip"].append(line.strip())
                elif current_section == "system":
                    packages["system"].append(line.strip())

        return packages
    except FileNotFoundError:
        logger.error(f"Package file {filename} not found")
        return packages

def is_package_installed(package_name: str) -> bool:
    """Check if a system package is installed using dpkg."""
    try:
        result = subprocess.run(['dpkg', '-l', package_name], 
                              capture_output=True, 
                              text=True)
        return f"ii  {package_name}" in result.stdout
    except Exception:
        return False

def get_system_package_version(package_name: str) -> Optional[str]:
    """Get the installed version of a system package."""
    try:
        result = subprocess.run(["dpkg-query", "-W", "-f=${Version}", package_name], 
                             capture_output=True, text=True)
        if result.returncode == 0 and result.stdout:
            # Remove Ubuntu/Debian specific version info (e.g., -1ubuntu1)
            version = result.stdout.split('-')[0]
            return version
    except Exception as e:
        logger.error(f"Error getting version for {package_name}: {str(e)}")
    return None

def compare_versions(version1: str, version2: str) -> int:
    """Compare two version strings.
    Returns:
        -1 if version1 < version2
         0 if version1 == version2
         1 if version1 > version2
    """
    def normalize(v):
        return [int(x) for x in v.split('.')]

    try:
        v1 = normalize(version1)
        v2 = normalize(version2)
        
        for i in range(max(len(v1), len(v2))):
            n1 = v1[i] if i < len(v1) else 0
            n2 = v2[i] if i < len(v2) else 0
            if n1 < n2:
                return -1
            elif n1 > n2:
                return 1
        return 0
    except Exception:
        # If version comparison fails, assume versions are different
        return -1

def install_system_package(package: str, version: Optional[str] = None) -> None:
    """Install a system package with version checking and error recovery.

    Args:
        package: Package name
        version: Optional specific version to install

    Raises:
        InstallationError: If installation fails after retries
    """
    # Check if we have sudo privileges
    if not is_root_or_has_sudo():
        logger.warning(f"Skipping system package installation for {package} (no sudo privileges)")
        return

    try:
        current_version = get_system_package_version(package)

        if current_version:
            if version:
                # If specific version is requested, compare versions
                if compare_versions(current_version, version) >= 0:
                    logger.info(f"{package} version {current_version} is already installed (requested: {version})")
                    return
            else:
                # If no specific version requested, just log current version
                logger.info(f"{package} is already installed (version {current_version})")
                return

        # Update package list before installation
        logger.info("Updating package list...")
        try:
            run_command("sudo apt update", check=True, retries=2)
        except CommandError:
            logger.warning("Failed to update package list, continuing anyway...")

        # Install package
        logger.info(f"Installing {package}{f' version {version}' if version else ''}")
        install_cmd = f"sudo apt install -y {package}" + (f"={version}" if version else "")

        try:
            run_command(install_cmd, check=True, retries=1)
        except CommandError as e:
            # Try to fix broken packages
            logger.warning("Installation failed, attempting to fix broken packages...")
            run_command("sudo apt-get -f install -y", check=False)

            # Retry installation
            run_command(install_cmd, check=True)

    except Exception as e:
        raise InstallationError(f"Failed to install {package}: {str(e)}") from e

def ensure_base_packages() -> None:
    """Install curl and ca-certificates when curl is missing.

    git is present by construction - the repository was just cloned - but a
    minimal Debian ships without curl, and the Fish key import, Starship and
    uv all download with it. bootstrap.sh installs the same packages; this is
    the path for a server set up without it.
    """
    if shutil.which("curl"):
        return
    try:
        install_system_package("curl")
        install_system_package("ca-certificates")
        record_install("base packages", "installed", "curl, ca-certificates")
    except InstallationError as e:
        record_install("base packages", "failed", str(e))


def get_bat_version() -> Optional[tuple]:
    """Get installed bat version as tuple (major, minor, patch)"""
    # On Debian/Ubuntu systems, bat is installed as batcat
    output = probe_output(['batcat', '--version'])
    if output:
        # bat output format: "bat 0.22.1"
        match = re.search(r'bat (\d+\.\d+\.\d+)', output, re.IGNORECASE)
        if match:
            return tuple(map(int, match.group(1).split('.')))
    elif output is None:
        # The expected state on a fresh host, and the installer runs next.
        logger.debug("bat (batcat) not installed")
    return None

def check_bat_version() -> bool:
    """Check if bat is installed and up to date"""
    current_version = get_bat_version()
    if not current_version:
        logger.info("bat is not installed")
        return False

    logger.info(f"Current bat version: {'.'.join(map(str, current_version))}")
    return True

@lru_cache(maxsize=128)
def get_latest_bat_version() -> Optional[str]:
    """Get the latest version of bat from GitHub releases with caching.
    
    Returns:
        Optional[str]: Latest version string if available, None otherwise
    """
    cache_key = "bat_latest"
    try:
        response = requests.get("https://api.github.com/repos/sharkdp/bat/releases/latest", timeout=15)
        if response.status_code == 200:
            data = response.json()
            version = data["tag_name"].lstrip('v')
            logger.info(f"Found latest bat version: {version}")

            # Cache the result (fallback for future runs when GitHub is down)
            cache_version_info(cache_key, {"version": version})
            return version
        logger.error(f"Failed to get latest bat version. Status code: {response.status_code}")
    except Exception as e:
        logger.error(f"Error fetching latest bat version: {str(e)}")

    # Fallback: cached value (even stale) so a GitHub outage never blocks the run
    cached_data = get_cached_version(cache_key, allow_stale=True)
    if cached_data:
        logger.warning(f"GitHub not reachable - using cached bat version {cached_data.get('version')}")
        return cached_data.get("version")
    return None

def install_or_update_bat():
    """Install or update bat package with upstream version checking"""
    try:
        current_version = get_bat_version()
        latest_version = get_latest_bat_version()
        
        if current_version:
            current_str = '.'.join(map(str, current_version))
            logger.info(f"Current bat version: {current_str}")
            
            if latest_version:
                logger.info(f"Latest bat version available: {latest_version}")
                if compare_versions(current_str, latest_version) >= 0:
                    logger.info(f"bat is already at or newer than the latest version ({current_str} >= {latest_version})")
                    return
                else:
                    logger.info(f"bat update available: {current_str} -> {latest_version}")
        
        if not check_bat_version():
            logger.info("Installing/updating bat...")
            run_command("sudo apt update")
            run_command("sudo apt install -y bat")
            
            # Verify installation
            if not check_bat_version():
                raise RuntimeError("Failed to install/update bat")
            
            new_version = get_bat_version()
            if new_version:
                new_str = '.'.join(map(str, new_version))
                logger.info(f"bat installation/update completed: {new_str}")
                
                # Check if this is the latest available
                if latest_version and compare_versions(new_str, latest_version) < 0:
                    # apt is the delivery path on these servers; nobody builds
                    # bat from source there, so this is information, not a task.
                    logger.info(f"Installed bat {new_str} is older than latest {latest_version} (apt delivers the Debian build).")
    except Exception as e:
        logger.error(f"Error installing/updating bat: {str(e)}")
        raise RuntimeError("Failed to install/update bat")

def get_zstd_version() -> Optional[tuple]:
    """Get installed zstd version as tuple (major, minor, patch)"""
    try:
        result = subprocess.run(['zstd', '--version'], capture_output=True, text=True)
        if result.returncode == 0:
            # zstd output format: "*** Zstandard CLI (64-bit) v1.5.5, by Yann Collet ***"
            version_str = result.stdout.strip()
            # Find the version number after 'v' and before the comma
            version_match = re.search(r'v(\d+\.\d+\.\d+)', version_str)
            if version_match:
                return tuple(map(int, version_match.group(1).split('.')))
    except Exception as e:
        logger.error(f"Error getting zstd version: {str(e)}")
    return None

def check_zstd_version() -> bool:
    """Check if zstd is installed and meets minimum version requirements"""
    try:
        version = get_zstd_version()
        if not version:
            logger.error("zstd is not installed")
            return False
            
        version_str = '.'.join(map(str, version))
        logger.info(f"Current zstd version: {version_str}")
        
        # For Ubuntu, accept version 1.4.8
        if is_debian_or_ubuntu():
            min_version = "1.4.8"
        else:
            min_version = "1.5.0"
            
        min_version_tuple = tuple(map(int, min_version.split('.')))
        if version < min_version_tuple:
            logger.warning(f"zstd version {version_str} is outdated. Minimum required version is {min_version}")
            return False
        return True
    except Exception as e:
        logger.error(f"Error checking zstd version: {str(e)}")
        return False

def install_or_update_zstd():
    """Install or update zstd package"""
    os_id, os_version = get_os_info()
    
    try:
        if not check_zstd_version():
            logger.info("Installing/updating zstd...")
            if os_id in ["ubuntu", "debian"]:
                # First install python3-dev which is required for building the zstd Python package
                logger.info("Installing python3-dev which is required for building zstd Python package")
                run_command("sudo apt update")
                run_command("sudo apt install -y python3-dev")
                
                # Check OS version to determine installation method
                if os_id == "ubuntu" and os_version.startswith("20.04"):
                    # Ubuntu 20.04 has outdated zstd in repos, need to install from newer source
                    logger.info("Ubuntu 20.04 detected, installing newer zstd version")
                    # Add Ubuntu 22.04 repository for newer zstd
                    run_command("sudo add-apt-repository -y 'deb https://archive.ubuntu.com/ubuntu jammy main universe'")
                    run_command("sudo apt update")
                    # Install specific version that meets requirements
                    run_command("sudo apt install -y -t jammy zstd")
                else:
                    # Standard installation for other versions
                    run_command("sudo apt install -y zstd")
                
                # Try to install zstd with PEP 517 build to avoid deprecation warning
                logger.info("Installing zstd Python package with PEP 517 build")
                run_command(f"{sys.executable} -m pip install --upgrade zstd --use-pep517")
            
            # Verify installation
            if not check_zstd_version():
                raise RuntimeError("Failed to install/update zstd")
            
            logger.info("zstd installation/update completed")
    except Exception as e:
        logger.error(f"Error installing/updating zstd: {str(e)}")
        raise

def upgrade_pip() -> None:
    """Upgrade pip to the latest version. Installs pip first if not available."""
    try:
        # First ensure pip is installed
        ensure_pip_installed()

        logger.info("Checking pip version...")
        current_version = get_pip_version()
        logger.info(f"Current pip version: {'.'.join(map(str, current_version))}")

        if current_version < (23, 0):
            logger.info("Upgrading pip to latest version...")
            # Use a basic command for old pip versions
            run_command(f"{sys.executable} -m pip install --upgrade pip --user")

            # Verify upgrade
            new_version = get_pip_version()
            logger.info(f"Upgraded pip to version {'.'.join(map(str, new_version))}")
    except Exception as e:
        logger.error(f"Error upgrading pip: {str(e)}")

def _extract_7zip_version_line(output: str) -> str:
    """Return the first output line that contains a version-like token.

    Newer 7-Zip releases (e.g. 26.01) emit a leading blank line for
    `7zz --help`, so parsing line 0 unconditionally yields an empty string.
    Scanning for the first line containing a `\\d+.\\d+` token is robust
    against that and future formatting changes.
    """
    for line in output.splitlines():
        if re.search(r'\d+\.\d+', line):
            return line.strip()
    return ""

def get_7zip_version() -> Optional[tuple]:
    """Get installed 7-Zip version as tuple (major, minor, patch).

    Checks multiple locations for the 7zz binary and parses its version output.
    """
    import shutil

    # Try to find 7zz in common locations
    seven_zz_paths = [
        shutil.which('7zz'),
        '/usr/local/bin/7zz',
        os.path.expanduser('~/.local/bin/7zz')
    ]

    seven_zz_cmd = None
    for path in seven_zz_paths:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            seven_zz_cmd = path
            break

    # Try 7zz (new version) using the found path
    if seven_zz_cmd:
        try:
            output = probe_output([seven_zz_cmd, '--help'])
            if output:
                # 7zz output format: "7-Zip (z) [64] 24.08 : Copyright (c) 1999-2024 Igor Pavlov"
                version_line = _extract_7zip_version_line(output)
                version_match = re.search(r'(\d+)\.(\d+)', version_line)
                if version_match:
                    major = int(version_match.group(1))
                    minor = int(version_match.group(2))
                    return (major, minor, 0)
        except Exception as e:
            logger.debug(f"Error running {seven_zz_cmd}: {str(e)}")

    # Fall back to checking old 7z command (p7zip-full)
    try:
        result = subprocess.run(['7z', '--help'], capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            # 7-Zip output format: "7-Zip [64] 16.02"
            lines = result.stdout.split('\n')
            version_line = lines[1].strip() if len(lines) > 1 else lines[0].strip()
            version_match = re.search(r'(\d+)\.(\d+)', version_line)
            if version_match:
                major = int(version_match.group(1))
                minor = int(version_match.group(2))
                return (major, minor, 0)
    except Exception:
        pass  # Old 7z not available, continue

    # Check using dpkg if we're on Debian/Ubuntu
    try:
        if is_debian_or_ubuntu():
            result = subprocess.run(['dpkg', '-s', '7zip'], capture_output=True, text=True)
            if result.returncode == 0:
                version_match = re.search(r'Version: (\d+)\.(\d+)', result.stdout)
                if version_match:
                    major = int(version_match.group(1))
                    minor = int(version_match.group(2))
                    return (major, minor, 0)
    except Exception:
        pass

    return None

_SEVEN_ZZ_MISSING_REPORTED = False


def check_7zip_version() -> bool:
    """Check if 7-Zip is installed and meets minimum version requirements.

    Supports both apt-installed and manually installed 7zz binaries.
    """
    import shutil

    min_version = (21, 0, 0)  # 21.x is newer and preferred

    try:
        # Check common installation paths for 7zz binary
        seven_zz_paths = [
            shutil.which('7zz'),  # Check PATH
            '/usr/local/bin/7zz',  # System-wide installation
            os.path.expanduser('~/.local/bin/7zz')  # User installation
        ]

        seven_zz_path = None
        for path in seven_zz_paths:
            if path and os.path.isfile(path) and os.access(path, os.X_OK):
                seven_zz_path = path
                break

        if not seven_zz_path:
            # Probed three times per run; said once, at INFO - on a fresh host
            # this is the expected state and the installer runs right after.
            global _SEVEN_ZZ_MISSING_REPORTED
            if not _SEVEN_ZZ_MISSING_REPORTED:
                logger.info("7zz command not found. Need to install newer 7-Zip version.")
                _SEVEN_ZZ_MISSING_REPORTED = True
            return False

        # Binary found - get version directly from it
        try:
            output = probe_output([seven_zz_path, '--help'])
            if output:
                # 7zz output format: "7-Zip (z) [64] 24.08 : Copyright (c) 1999-2024 Igor Pavlov"
                version_line = _extract_7zip_version_line(output)
                version_match = re.search(r'(\d+)\.(\d+)', version_line)
                if version_match:
                    major = int(version_match.group(1))
                    minor = int(version_match.group(2))
                    version = (major, minor, 0)
                    version_str = f"{major}.{minor}"
                    logger.info(f"Current 7-Zip version: {version_str} (found at {seven_zz_path})")

                    if version < min_version:
                        logger.warning(f"7-Zip version {version_str} is outdated. "
                                     f"Minimum required: {min_version[0]}.{min_version[1]}")
                        return False
                    return True
                else:
                    # Version not parseable but binary works
                    logger.info(f"7-Zip found at {seven_zz_path} but version not parseable. Assuming valid.")
                    return True
            else:
                logger.warning(f"7zz at {seven_zz_path} returned error code {result.returncode}")
                return False
        except subprocess.TimeoutExpired:
            logger.warning(f"7zz at {seven_zz_path} timed out")
            return False
        except Exception as e:
            logger.warning(f"Error running 7zz at {seven_zz_path}: {str(e)}")
            return False

    except Exception as e:
        logger.error(f"Error checking 7-Zip version: {str(e)}")
        return False

@lru_cache(maxsize=128)
def get_latest_7zip_version() -> Tuple[Optional[str], Optional[List[Dict]]]:
    """Get latest 7-Zip version + assets from the official ip7z/7zip GitHub mirror.

    7-Zip's own server (www.7-zip.org/a/) only keeps the current release, so old
    pinned URLs return 404. The GitHub mirror keeps all release assets permanently.

    Returns:
        Tuple[Optional[str], Optional[List[Dict]]]: (version, assets) on success,
        (None, None) otherwise.
    """
    cache_key = "7zip_latest"
    try:
        response = requests.get("https://api.github.com/repos/ip7z/7zip/releases/latest", timeout=15)
        if response.status_code == 200:
            data = response.json()
            version = data["tag_name"].lstrip("v")  # e.g. "26.01"
            assets = data.get("assets", [])
            logger.info(f"Found latest 7-Zip version: {version}")
            cache_version_info(cache_key, {"version": version, "assets": assets})
            return version, assets
        logger.error(f"Failed to get latest 7-Zip version. Status code: {response.status_code}")
    except Exception as e:
        logger.error(f"Error fetching latest 7-Zip version: {str(e)}")

    # Fallback: cached value (even stale) so a GitHub outage never blocks the run
    cached_data = get_cached_version(cache_key, allow_stale=True)
    if cached_data:
        logger.warning(f"GitHub not reachable - using cached 7-Zip version {cached_data.get('version')}")
        return cached_data.get("version"), cached_data.get("assets")
    return None, None

def install_or_update_7zip():
    """Install or update 7-Zip package with official version that provides 7zz command"""
    try:
        # Check if we have sudo privileges
        has_sudo = is_root_or_has_sudo()

        # First check if p7zip-full is installed and remove it if needed
        if has_sudo and is_package_installed("p7zip-full"):
            logger.info("Removing old p7zip-full package...")
            run_command("sudo apt remove -y p7zip-full")

        # Now check if the new 7zip needs to be installed or updated
        if not check_7zip_version():
            logger.info("Installing/updating 7-Zip to version with 7zz command...")

            # Check if apt package 7zip is available (only if we have sudo)
            apt_install_successful = False
            if has_sudo:
                run_command("sudo apt update")
                result = subprocess.run(['apt-cache', 'show', '7zip'],
                                      capture_output=True, text=True)

                if result.returncode == 0 and '7zip' in result.stdout:
                    # Try to install via apt first (Ubuntu 24.04+)
                    logger.info("Installing 7zip package from repository...")
                    run_command("sudo apt install -y 7zip")

                    # Verify installation - check if 7zz command is now available
                    if check_7zip_version():
                        logger.info("7-Zip installation/update completed successfully via apt")

                        # Show installed version
                        try:
                            result = subprocess.run(['7zz', '--help'], capture_output=True, text=True)
                            version_line = _extract_7zip_version_line(result.stdout)
                            logger.info(f"Installed: {version_line}")
                        except:
                            pass
                        return
                    else:
                        # Debian/Ubuntu apt package doesn't provide 7zz, continue to manual install
                        logger.warning("Repository 7zip package does not provide 7zz command, falling back to official source...")
                        apt_install_successful = False

                        # Remove the repository package to avoid conflicts
                        if is_package_installed("7zip"):
                            logger.info("Removing repository 7zip package to install official version...")
                            run_command("sudo apt remove -y 7zip")

            # Install from official 7-Zip source (works without sudo for user installation)
            if not has_sudo:
                logger.info("No sudo privileges, installing 7-Zip to ~/.local/bin...")
            elif not apt_install_successful:
                logger.info("Installing 7-Zip from official source to get 7zz command...")
            else:
                logger.info("7zip package not available in repository, installing from official source...")

            # Resolve the download URL dynamically from the official ip7z/7zip
            # GitHub mirror. Exact suffix matching avoids confusing linux-x64 with
            # linux-x86 and linux-arm64 with linux-arm.
            arch = platform.machine()
            arch_suffix = {
                "x86_64": "-linux-x64.tar.xz",
                "aarch64": "-linux-arm64.tar.xz",
            }.get(arch)
            if not arch_suffix:
                raise RuntimeError(f"Unsupported architecture for 7-Zip: {arch}")

            download_url = None
            filename = None
            version, assets = get_latest_7zip_version()
            if assets:
                for asset in assets:
                    if asset.get("name", "").endswith(arch_suffix):
                        download_url = asset["browser_download_url"]
                        filename = asset["name"]
                        break

            # Fallback: construct a permanent GitHub asset URL from the pinned
            # version when the API is unreachable or no matching asset was found.
            if not download_url:
                ver = version or FALLBACK_7ZIP_VERSION
                filename = f"7z{ver.replace('.', '')}{arch_suffix}"
                download_url = f"https://github.com/ip7z/7zip/releases/download/{ver}/{filename}"
                logger.warning(f"Using fallback 7-Zip download URL: {download_url}")

            # Download and install - save original working directory
            original_cwd = os.getcwd()
            install_path = '/usr/local/bin/7zz' if has_sudo else os.path.expanduser('~/.local/bin/7zz')

            with tempfile.TemporaryDirectory() as temp_dir:
                os.chdir(temp_dir)

                logger.info(f"Downloading 7-Zip from {download_url}...")
                response = requests.get(download_url, stream=True, timeout=30)
                response.raise_for_status()

                with open(filename, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)

                # Extract the archive
                logger.info("Extracting 7-Zip archive...")
                run_command(f"tar xJf {filename}")

                # Verify extraction produced 7zz
                if not os.path.isfile('7zz'):
                    raise RuntimeError("7zz binary not found after extraction")

                # Install based on privileges
                if has_sudo:
                    # Install to /usr/local/bin (system-wide)
                    logger.info("Installing 7zz to /usr/local/bin...")
                    run_command("sudo install -Dm 755 7zz -t /usr/local/bin")

                    # Create symlink for 7z if it doesn't exist
                    try:
                        run_command("sudo ln -sf /usr/local/bin/7zz /usr/local/bin/7z")
                    except:
                        pass
                else:
                    # Install to ~/.local/bin (user-specific)
                    local_bin = os.path.expanduser("~/.local/bin")
                    ensure_directory_exists(local_bin)
                    logger.info(f"Installing 7zz to {local_bin}...")
                    run_command(f"install -Dm 755 7zz -t {local_bin}")

                    # Create symlink for 7z
                    try:
                        run_command(f"ln -sf {local_bin}/7zz {local_bin}/7z")
                    except:
                        pass


            # Restore original working directory
            try:
                os.chdir(original_cwd)
            except:
                os.chdir(os.path.expanduser("~"))

            # Verify installation - check the installed binary directly
            if not os.path.isfile(install_path) or not os.access(install_path, os.X_OK):
                raise RuntimeError(f"7zz not found at {install_path} after installation")

            # Run version check
            if not check_7zip_version():
                raise RuntimeError("7-Zip version check failed after installation")

            logger.info("7-Zip installation/update completed successfully")

            # Show installed version using absolute path
            try:
                result = subprocess.run([install_path, '--help'], capture_output=True, text=True, timeout=10)
                if result.returncode == 0:
                    version_line = _extract_7zip_version_line(result.stdout)
                    logger.info(f"Installed: {version_line}")
            except:
                pass

    except Exception as e:
        logger.error(f"Error installing/updating 7-Zip: {str(e)}")
        raise

def remove_oxker() -> None:
    """Remove oxker if installed (replaced by ctop)."""
    local_bin = os.path.expanduser("~/.local/bin")
    oxker_path = os.path.join(local_bin, "oxker")

    # Remove from ~/.local/bin
    if os.path.exists(oxker_path):
        os.remove(oxker_path)
        logger.info(f"Removed legacy oxker from {oxker_path}")

    # Warn if oxker is still found elsewhere in PATH
    try:
        result = subprocess.run(['which', 'oxker'], capture_output=True, text=True)
        if result.returncode == 0:
            found_path = result.stdout.strip()
            logger.warning(f"oxker still found at {found_path} — please remove manually")
    except Exception:
        pass


def check_ctop_installed() -> bool:
    """Check if ctop is installed.

    Returns:
        bool: True if ctop is installed, False otherwise
    """
    # First check if it exists in ~/.local/bin
    try:
        local_bin = os.path.expanduser("~/.local/bin")
        ctop_path = os.path.join(local_bin, "ctop")
        if os.path.exists(ctop_path) and os.access(ctop_path, os.X_OK):
            return True
    except Exception as e:
        logger.debug(f"Error checking ctop in local bin: {e}")

    # Then check if it's in the PATH
    try:
        result = subprocess.run(['which', 'ctop'], capture_output=True, text=True)
        if result.returncode == 0:
            return True
    except Exception as e:
        logger.debug(f"Error checking ctop in PATH: {e}")

    return False

def get_ctop_version() -> Optional[str]:
    """Get installed ctop version.

    Returns:
        Optional[str]: Version string if installed, None otherwise
    """
    try:
        # First try with full path
        local_bin = os.path.expanduser("~/.local/bin")
        ctop_path = os.path.join(local_bin, "ctop")

        if os.path.exists(ctop_path):
            try:
                # ctop -v → "ctop version 0.8.0, build abc123 go1.23"
                result = subprocess.run([ctop_path, '-v'],
                                     capture_output=True, text=True)
                if result.returncode == 0:
                    return result.stdout.strip().split()[2].rstrip(',')
            except Exception as e:
                logger.debug(f"Error running ctop with full path: {e}")

        # Then try regular PATH
        try:
            result = subprocess.run(['ctop', '-v'],
                                 capture_output=True, text=True)
            if result.returncode == 0:
                return result.stdout.strip().split()[2].rstrip(',')
        except FileNotFoundError:
            # Not found in PATH, which is expected if not installed
            pass
        except Exception as e:
            logger.debug(f"Error running ctop from PATH: {e}")

        # If we got here, ctop is not installed or not working
        return None
    except Exception as e:
        logger.debug(f"Error in get_ctop_version: {e}")
        return None

@lru_cache(maxsize=128)
def get_latest_ctop_version() -> Optional[str]:
    """Get the latest version of ctop from GitHub releases with caching.

    Returns:
        Optional[str]: Latest version string if available, None otherwise
    """
    cache_key = "ctop_latest"
    try:
        response = requests.get("https://api.github.com/repos/eqms/ctop/releases/latest", timeout=15)
        if response.status_code == 200:
            data = response.json()
            version = data["tag_name"].lstrip('v')
            logger.info(f"Found latest ctop version: {version}")

            # Cache the result (fallback for future runs when GitHub is down)
            cache_version_info(cache_key, {"version": version})
            return version
        logger.error(f"Failed to get latest ctop version. Status code: {response.status_code}")
    except Exception as e:
        logger.error(f"Error fetching latest ctop version: {str(e)}")

    # Fallback: cached value (even stale) so a GitHub outage never blocks the run
    cached_data = get_cached_version(cache_key, allow_stale=True)
    if cached_data:
        logger.warning(f"GitHub not reachable - using cached ctop version {cached_data.get('version')}")
        return cached_data.get("version")
    return None

def install_or_update_ctop() -> None:
    """Install or update ctop (eqms/ctop) to the latest version."""
    try:
        import shutil

        # Remove legacy oxker first
        remove_oxker()

        # Save current working directory
        original_dir = os.getcwd()

        # Check current version if installed
        installed = check_ctop_installed()
        current_version = get_ctop_version() if installed else None

        if installed:
            logger.info(f"Current ctop version: {current_version}")
        else:
            logger.info("ctop is not installed")

        # Get latest version from GitHub
        latest_version = get_latest_ctop_version()
        if not latest_version:
            logger.error("Could not determine latest ctop version")
            return

        # Check if update is needed
        if installed and current_version == latest_version:
            logger.info(f"ctop is already at the latest version ({latest_version})")
            return

        # Install or update
        logger.info(f"{'Updating' if installed else 'Installing'} ctop to version {latest_version}...")

        # Determine OS and architecture
        os_name = platform.system().lower()  # linux or darwin
        if os_name not in ("linux", "darwin"):
            logger.error(f"Unsupported OS for ctop: {os_name}")
            return

        arch = platform.machine()
        if arch in ("x86_64", "amd64"):
            arch_name = "amd64"
        elif arch in ("aarch64", "arm64"):
            arch_name = "arm64"
        else:
            logger.error(f"Unsupported architecture for ctop: {arch}")
            return

        # Create temporary directory for download
        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                # Direct binary download (no tar.gz extraction needed)
                binary_name = f"ctop-{latest_version}-{os_name}-{arch_name}"
                download_url = f"https://github.com/eqms/ctop/releases/download/v{latest_version}/{binary_name}"

                logger.info(f"Downloading ctop from {download_url}")
                response = requests.get(download_url, stream=True, timeout=30)
                response.raise_for_status()

                temp_binary = os.path.join(temp_dir, "ctop")
                with open(temp_binary, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)

                # Install to ~/.local/bin (using shutil.copy2 for macOS compatibility)
                local_bin = os.path.expanduser("~/.local/bin")
                ensure_directory_exists(local_bin)

                dest_path = os.path.join(local_bin, "ctop")
                shutil.copy2(temp_binary, dest_path)
                os.chmod(dest_path, 0o755)

                # Try to set PATH for current process
                if local_bin not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = f"{local_bin}:{os.environ.get('PATH', '')}"
                    logger.info(f"Added {local_bin} to PATH for current process")

                # Verify installation using full path
                ctop_path = os.path.join(local_bin, "ctop")
                if os.path.exists(ctop_path):
                    try:
                        result = subprocess.run([ctop_path, '-v'],
                                            capture_output=True, text=True)
                        if result.returncode == 0:
                            new_version = result.stdout.strip().split()[2].rstrip(',')
                            logger.info(f"ctop {new_version} has been successfully installed to {ctop_path}")
                            return
                    except Exception as e:
                        logger.error(f"Error running {ctop_path}: {str(e)}")

                logger.error(f"Failed to verify ctop installation at {ctop_path}")
                raise RuntimeError(f"Failed to verify ctop installation at {ctop_path}")

            finally:
                # Always try to return to original directory
                try:
                    os.chdir(original_dir)
                except FileNotFoundError:
                    os.chdir(os.path.expanduser("~"))

    except Exception as e:
        logger.error(f"Error installing/updating ctop: {str(e)}")
        # Make sure we're in a valid directory before raising
        try:
            os.getcwd()
        except FileNotFoundError:
            os.chdir(os.path.expanduser("~"))
        raise

def check_mcedit_installed() -> bool:
    """Check if mcedit (Midnight Commander editor) is installed.

    Returns:
        bool: True if mcedit is installed, False otherwise
    """
    try:
        result = subprocess.run(['which', 'mcedit'], capture_output=True, text=True)
        return result.returncode == 0
    except Exception as e:
        logger.error(f"Error checking mcedit installation: {e}")
        return False

def get_mcedit_version() -> Optional[str]:
    """Get installed mcedit/mc version.

    Returns:
        Optional[str]: Version string if installed, None otherwise
    """
    output = probe_output(['mcedit', '--version'])
    if output:
        # The output might be like: "GNU Midnight Commander X.Y.Z"
        match = re.search(r'(\d+\.\d+\.\d+)', output)
        if match:
            return match.group(1)
    return None

def is_mcedit_update_available() -> Tuple[bool, Optional[str], Optional[str]]:
    """Check if an update for mc/mcedit is available.

    Returns:
        Tuple[bool, Optional[str], Optional[str]]: (update_available, current_version, available_version)
    """
    try:
        # Get current installed version
        current_version = get_mcedit_version()
        if not current_version:
            return (True, None, None)  # Not installed, so "update" needed (install)

        # Check available version via apt-cache policy. Under the C locale:
        # a German apt says "Installiert:" / "Installationskandidat:", and
        # the parser below would never see an update.
        output = probe_output(['apt-cache', 'policy', 'mc'])

        if output:
            # Parse output to find installed and candidate versions
            installed_line = None
            candidate_line = None

            for line in output.split('\n'):
                line = line.strip()
                if line.startswith('Installed:'):
                    installed_line = line.split(':', 1)[1].strip()
                elif line.startswith('Candidate:'):
                    candidate_line = line.split(':', 1)[1].strip()

            # Compare versions
            if candidate_line and installed_line:
                # If candidate is different from installed, update is available
                if candidate_line != installed_line and candidate_line != '(none)':
                    return (True, installed_line, candidate_line)

        return (False, current_version, current_version)

    except Exception as e:
        logger.debug(f"Error checking mcedit update availability: {e}")
        return (False, None, None)

def install_or_update_mcedit() -> None:
    """Install or update mcedit (Midnight Commander) using package manager."""
    try:
        # Check if installed
        installed = check_mcedit_installed()

        # Install if not present
        if not installed:
            logger.info("Installing mc (Midnight Commander with mcedit)...")
            run_command("sudo apt update")
            run_command("sudo apt install -y mc")

            # Verify installation
            new_version = get_mcedit_version()
            if new_version:
                logger.info(f"mcedit {new_version} has been successfully installed")
                record_install("mc", "installed", f"v{new_version}")
            else:
                # Visible in the install report, not fatal: an editor that
                # cannot be verified must not abort the run before the report
                # (27.10.2026 - it did, and the report never printed).
                record_install("mc", "failed",
                               "installed via apt, but `mcedit --version` gave no version - see ~/getscripts.log")
            return

        # Check if update is available (silent check)
        update_available, current_version, available_version = is_mcedit_update_available()

        if update_available and available_version:
            logger.info(f"mc/mcedit update available: {current_version} → {available_version}")
            logger.info("Updating mc (Midnight Commander with mcedit)...")
            run_command("sudo apt update")
            run_command("sudo apt install --only-upgrade -y mc")

            # Verify update
            new_version = get_mcedit_version()
            if new_version != current_version:
                logger.info(f"mcedit updated from {current_version} to {new_version}")
            else:
                logger.info(f"mcedit update completed")
        else:
            # Already up to date - no message needed
            logger.debug(f"mcedit is up to date ({current_version})")

    except Exception as e:
        logger.error(f"Error installing/updating mcedit: {str(e)}")
        record_install("mc", "failed", str(e))

def is_dns_already_optimized() -> bool:
    """Check if DNS has already been optimized by getScripts.py

    Also validates actual DNS state: even if a marker exists, DNS is NOT
    considered optimized if resolv.conf has >3 nameservers (MAXNS violation).

    Returns:
        bool: True if DNS appears to be already optimized
    """
    try:
        marker_found = False

        # Check if resolvconf head file exists with our marker
        head_file = "/etc/resolvconf/resolv.conf.d/head"
        if os.path.exists(head_file):
            with open(head_file, "r") as f:
                content = f.read()
                if "managed by getScripts.py" in content:
                    marker_found = True

        # Check if systemd-resolved config exists with our marker
        if not marker_found:
            resolved_config = "/etc/systemd/resolved.conf.d/dns-optimization.conf"
            if os.path.exists(resolved_config):
                marker_found = True

        # Check if direct resolv.conf has our marker
        if not marker_found:
            if os.path.exists("/etc/resolv.conf"):
                with open("/etc/resolv.conf", "r") as f:
                    content = f.read()
                    if "managed by getScripts.py" in content:
                        marker_found = True

        if marker_found:
            # Validate actual DNS state: MAXNS compliance (max 3 nameservers)
            try:
                if os.path.exists("/etc/resolv.conf"):
                    with open("/etc/resolv.conf", "r") as f:
                        ns_count = sum(1 for line in f if line.strip().startswith('nameserver'))
                    if ns_count > 3:
                        logger.debug(f"DNS marker exists but {ns_count} nameservers found (max 3), re-optimization needed")
                        return False
            except Exception:
                pass
            return True

        return False
    except Exception:
        return False

def is_dns_optimization_declined() -> bool:
    """Check if DNS optimization was previously declined by the user.

    Returns:
        bool: True if optimization was declined
    """
    ensure_cache_dir()
    decline_marker = os.path.join(CACHE_DIR, "dns-optimization-declined")
    return os.path.exists(decline_marker)

def mark_dns_optimization_declined() -> None:
    """Mark DNS optimization as declined by the user."""
    ensure_cache_dir()
    decline_marker = os.path.join(CACHE_DIR, "dns-optimization-declined")
    try:
        with open(decline_marker, "w") as f:
            f.write(f"DNS optimization declined on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("To reset this decision, delete this file or run: ./getScripts.py --dns-check\n")
        logger.debug(f"Created DNS optimization decline marker: {decline_marker}")
    except Exception as e:
        logger.error(f"Could not create DNS decline marker: {e}")

def clear_dns_optimization_declined() -> None:
    """Clear the DNS optimization declined marker (when explicitly requested)."""
    ensure_cache_dir()
    decline_marker = os.path.join(CACHE_DIR, "dns-optimization-declined")
    try:
        if os.path.exists(decline_marker):
            os.remove(decline_marker)
            logger.debug("Cleared DNS optimization decline marker")
    except Exception as e:
        logger.error(f"Could not remove DNS decline marker: {e}")

def is_hetzner_server() -> bool:
    """Check if the server is running on Hetzner infrastructure.

    Detection methods:
    1. Hostname patterns (hetzner, your-server, static.hetzner)
    2. Legacy Hetzner DNS in resolv.conf (213.133.x)
    3. Known Hetzner IP ranges

    Returns:
        bool: True if on Hetzner infrastructure
    """
    # Check via hostname patterns
    try:
        hostname = socket.gethostname()
        if any(pattern in hostname.lower() for pattern in ['hetzner', 'your-server', 'static.hetzner']):
            logger.info("🏢 Detected Hetzner server via hostname")
            return True
    except Exception:
        pass

    # Check via /etc/resolv.conf for Hetzner DNS (legacy AND current)
    try:
        if os.path.exists("/etc/resolv.conf"):
            with open("/etc/resolv.conf", "r") as f:
                content = f.read()
            hetzner_dns_patterns = [
                '213.133.100', '213.133.98', '213.133.99',  # legacy Hetzner DNS
                '185.12.64.',                                 # current Hetzner DNS IPv4
                '2a01:4ff:ff00::add:',                       # current Hetzner DNS IPv6
            ]
            if any(pattern in content for pattern in hetzner_dns_patterns):
                logger.info("🏢 Detected Hetzner server via DNS configuration")
                return True
    except Exception:
        pass

    # Check via network configuration for known Hetzner IP ranges
    try:
        result = subprocess.run(['ip', 'addr'], capture_output=True, text=True, check=False)
        if result.returncode == 0:
            hetzner_patterns = ['159.69.', '116.203.', '135.181.', '65.108.', '5.75.']
            for pattern in hetzner_patterns:
                if pattern in result.stdout:
                    logger.info(f"🏢 Detected Hetzner server via IP range {pattern}*")
                    return True
    except Exception:
        pass

    return False


def check_dns_configuration() -> Dict[str, Any]:
    """Check the current DNS configuration on the system.

    Returns:
        Dict[str, Any]: DNS configuration information
    """
    dns_info = {
        "resolv_conf": [],
        "systemd_resolved": False,
        "systemd_resolved_status": None,
        "resolvconf": False,
        "networkmanager": False,
        "dns_performance": {}
    }
    
    try:
        # Check /etc/resolv.conf
        if os.path.exists("/etc/resolv.conf"):
            with open("/etc/resolv.conf", "r") as f:
                content = f.read()
                # Extract nameservers
                for line in content.split('\n'):
                    if line.strip().startswith('nameserver'):
                        nameserver = line.split()[1] if len(line.split()) > 1 else None
                        if nameserver:
                            dns_info["resolv_conf"].append(nameserver)
        
        # Check if systemd-resolved is active
        try:
            result = subprocess.run(["systemctl", "is-active", "systemd-resolved"], 
                                  capture_output=True, text=True)
            dns_info["systemd_resolved"] = result.returncode == 0
            if dns_info["systemd_resolved"]:
                # Get systemd-resolved status
                status_result = subprocess.run(["resolvectl", "status"], 
                                             capture_output=True, text=True)
                if status_result.returncode == 0:
                    dns_info["systemd_resolved_status"] = status_result.stdout
        except Exception:
            pass
        
        # Check if resolvconf is managing DNS
        if os.path.islink("/etc/resolv.conf"):
            link_target = os.readlink("/etc/resolv.conf")
            if "resolvconf" in link_target:
                dns_info["resolvconf"] = True
        
        # Check if NetworkManager is active
        try:
            result = subprocess.run(["systemctl", "is-active", "NetworkManager"], 
                                  capture_output=True, text=True)
            dns_info["networkmanager"] = result.returncode == 0
        except Exception:
            pass
            
        # Test DNS performance
        test_domains = ["google.com", "cloudflare.com", "github.com"]
        test_dns_servers = {
            "current": dns_info["resolv_conf"][0] if dns_info["resolv_conf"] else None,
            "cloudflare": "1.1.1.1",
            "google": "8.8.8.8",
            "quad9": "9.9.9.9"
        }
        
        for server_name, server_ip in test_dns_servers.items():
            if server_ip:
                total_time = 0
                successful_queries = 0
                
                for domain in test_domains:
                    try:
                        start_time = time.time()
                        result = subprocess.run(
                            ["dig", f"@{server_ip}", domain, "+short", "+stats"],
                            capture_output=True, text=True, timeout=5
                        )
                        end_time = time.time()
                        
                        if result.returncode == 0:
                            query_time = (end_time - start_time) * 1000  # Convert to ms
                            total_time += query_time
                            successful_queries += 1
                    except Exception:
                        pass
                
                if successful_queries > 0:
                    avg_time = total_time / successful_queries
                    dns_info["dns_performance"][server_name] = {
                        "server": server_ip,
                        "avg_query_time_ms": round(avg_time, 2),
                        "successful_queries": successful_queries
                    }
        
    except Exception as e:
        logger.error(f"Error checking DNS configuration: {e}")
    
    return dns_info

def optimize_dns_configuration(explicit_request: bool = False) -> bool:
    """Optimize DNS configuration based on detected setup.

    Detects Hetzner infrastructure and prioritizes Hetzner DNS (185.12.64.2)
    for lowest latency on Hetzner servers. Enforces Linux 3-nameserver limit.

    Args:
        explicit_request: True if called with --dns-check flag (always ask user)

    Returns:
        bool: True if optimization was applied, False otherwise
    """
    status("\n" + "="*60)
    status("DNS Configuration Check and Optimization")
    status("="*60)

    # If explicitly requested via --dns-check, clear any previous decline marker
    if explicit_request:
        clear_dns_optimization_declined()

    # Check if optimization was previously declined (unless explicitly requested)
    if not explicit_request and is_dns_optimization_declined():
        status("\n✅ DNS optimization was previously declined")
        status("To reconsider, run: ./getScripts.py --dns-check")
        return False

    # Get current DNS configuration
    dns_info = check_dns_configuration()

    # Detect Hetzner infrastructure and select recommended DNS servers
    on_hetzner = is_hetzner_server()
    if on_hetzner:
        recommended_dns = ["185.12.64.2", "1.1.1.1", "9.9.9.9"]
        status("🏢 Hetzner server detected — using Hetzner DNS as primary (lowest latency)")
    else:
        recommended_dns = ["1.1.1.1", "8.8.8.8", "9.9.9.9"]

    # Display current configuration
    status("\nCurrent DNS Configuration:")
    status(f"- Nameservers: {', '.join(dns_info['resolv_conf']) if dns_info['resolv_conf'] else 'None'}")
    status(f"- systemd-resolved: {'Active' if dns_info['systemd_resolved'] else 'Inactive'}")
    status(f"- resolvconf: {'Active' if dns_info['resolvconf'] else 'Inactive'}")
    status(f"- NetworkManager: {'Active' if dns_info['networkmanager'] else 'Inactive'}")

    # Display DNS performance results
    if dns_info["dns_performance"]:
        status("\nDNS Performance Test Results:")
        for server_name, perf_data in dns_info["dns_performance"].items():
            status(f"- {server_name} ({perf_data['server']}): "
                   f"{perf_data['avg_query_time_ms']}ms avg query time")

    # Check if optimization is needed
    needs_optimization = False

    hetzner_dns = ["185.12.64.1", "185.12.64.2", "2a01:4ff:ff00::add:1", "2a01:4ff:ff00::add:2"]
    current_dns = dns_info['resolv_conf']
    primary_dns = current_dns[0] if current_dns else None

    # Check if DNS was already optimized by our script
    already_optimized = is_dns_already_optimized()

    # Check Linux 3-nameserver limit (MAXNS)
    if len(current_dns) > 3:
        logger.warning(f"\n⚠️  {len(current_dns)} nameservers configured, but Linux uses max 3 (MAXNS limit)")
        needs_optimization = True

    # Hetzner-aware DNS evaluation (only if no optimization needed yet from MAXNS check)
    if not needs_optimization:
        if on_hetzner:
            # On Hetzner: Hetzner DNS as primary is OPTIMAL
            if primary_dns in hetzner_dns and already_optimized:
                status(f"\n✅ DNS is already optimized with Hetzner DNS ({primary_dns}) as primary")
            elif primary_dns in hetzner_dns and not already_optimized:
                status(f"\n✅ Hetzner DNS ({primary_dns}) is already primary (good for Hetzner servers)")
                # Check if secondary/tertiary are public DNS for redundancy
                public_dns_present = any(dns in ["1.1.1.1", "8.8.8.8", "9.9.9.9"] for dns in current_dns[1:3])
                if not public_dns_present:
                    status("ℹ️  Consider adding public DNS (Cloudflare/Quad9) as fallback for redundancy")
                    needs_optimization = True
            elif primary_dns in recommended_dns and already_optimized:
                status(f"\n✅ DNS is already optimized with {primary_dns} as primary")
            elif primary_dns in ["1.1.1.1", "8.8.8.8", "9.9.9.9"]:
                # Public DNS is primary on Hetzner — recommend Hetzner as primary for better latency
                status(f"\nℹ️  Public DNS ({primary_dns}) is primary, but Hetzner DNS would be faster")
                status("   Hetzner DNS (185.12.64.2) has lowest latency on Hetzner infrastructure")
                needs_optimization = True
            else:
                logger.warning("\n⚠️  Non-optimal DNS configuration detected on Hetzner server")
                needs_optimization = True
        else:
            # Not on Hetzner: Hetzner DNS is a problem (e.g. DigitalOcean)
            if primary_dns in recommended_dns and already_optimized:
                status(f"\n✅ DNS is already optimized with {primary_dns} as primary DNS server")
            elif primary_dns in recommended_dns and not already_optimized:
                status(f"\n✅ DNS appears to be manually optimized with {primary_dns} as primary DNS server")
                if any(dns in hetzner_dns for dns in current_dns[:2]):
                    logger.warning("\n⚠️  Detected Hetzner DNS servers in primary/secondary positions")
                    needs_optimization = True
            else:
                if any(dns in hetzner_dns for dns in current_dns):
                    logger.warning("\n⚠️  Detected Hetzner DNS servers which may cause issues with some providers")
                    needs_optimization = True
    else:
        # needs_optimization already True (e.g. MAXNS violation)
        # Provide additional context but skip "already optimized" messages
        if on_hetzner and primary_dns not in ["185.12.64.2"]:
            status("ℹ️  Hetzner DNS (185.12.64.2) would provide lowest latency as primary")

    # Check if current DNS is slow
    if dns_info["dns_performance"]:
        current_perf = dns_info["dns_performance"].get("current", {})
        if current_perf and current_perf.get("avg_query_time_ms", 0) > 50:
            logger.warning(f"\n⚠️  Current DNS response time ({current_perf['avg_query_time_ms']}ms) is slow")
            needs_optimization = True

    # Check if Docker DNS (127.0.0.11) is being used
    if "127.0.0.11" in current_dns:
        status("\n📦 Detected Docker container environment (DNS: 127.0.0.11)")
        status("For Docker containers, DNS should be configured in docker-compose.yml or docker run command")

    if not needs_optimization and "127.0.0.11" not in current_dns:
        status("\n✅ DNS configuration appears to be optimal")
        return False

    # Build DNS description strings for display
    dns_descriptions = {
        "185.12.64.2": "Hetzner (local network, lowest latency)",
        "1.1.1.1": "Cloudflare",
        "8.8.8.8": "Google",
        "9.9.9.9": "Quad9",
    }
    dns_labels = ["Primary", "Secondary", "Tertiary"]

    # Ask user if they want to optimize
    status("\n" + "-"*60)
    status("DNS Optimization Recommended")
    status("-"*60)
    status("\nRecommended DNS servers for better performance:")
    for i, dns in enumerate(recommended_dns[:3]):
        desc = dns_descriptions.get(dns, dns)
        status(f"- {dns_labels[i]}: {dns} ({desc})")

    # Build FallbackDNS based on context
    fallback_dns = "8.8.4.4 1.0.0.1"

    # Build dynamic DNS strings for shell commands
    dns_list = ' '.join(recommended_dns[:3])
    dns_nameservers = '\n'.join([f"nameserver {dns}" for dns in recommended_dns[:3]])

    # Different optimization based on DNS management system
    if dns_info["systemd_resolved"]:
        status("\nOptimization method: systemd-resolved configuration")
        optimization_commands = [
            "sudo mkdir -p /etc/systemd/resolved.conf.d",
            f'''sudo tee /etc/systemd/resolved.conf.d/dns-optimization.conf > /dev/null << EOF
[Resolve]
DNS={dns_list}
FallbackDNS={fallback_dns}
DNSOverTLS=opportunistic
DNSSEC={RESOLVED_DNSSEC}
Cache=yes
CacheFromLocalhost=yes
EOF''',
            "sudo systemctl restart systemd-resolved"
        ]
    elif dns_info["resolvconf"]:
        status("\nOptimization method: resolvconf configuration")
        optimization_commands = [
            f'''sudo tee /etc/resolvconf/resolv.conf.d/head > /dev/null << EOF
# Optimized DNS servers - managed by getScripts.py
{dns_nameservers}
EOF''',
            "sudo resolvconf -u"
        ]
    else:
        status("\nOptimization method: direct resolv.conf modification")
        status("\nNote: /etc/resolv.conf will be made immutable to prevent automatic changes")
        status("To manually edit later, first run: sudo chattr -i /etc/resolv.conf")
        optimization_commands = [
            # Backup existing resolv.conf
            "sudo cp /etc/resolv.conf /etc/resolv.conf.backup.$(date +%Y%m%d_%H%M%S)",
            # Remove immutable attribute if present
            "sudo chattr -i /etc/resolv.conf 2>/dev/null || true",
            # Check if resolv.conf is a symlink and remove it
            "sudo test -L /etc/resolv.conf && sudo rm /etc/resolv.conf || true",
            # Create new resolv.conf with optimized DNS (max 3 nameservers)
            f'''sudo tee /etc/resolv.conf > /dev/null << EOF
# Optimized DNS configuration - managed by getScripts.py
# Date: $(date +%Y-%m-%d)
# To modify this file, first run: sudo chattr -i /etc/resolv.conf
{dns_nameservers}
options timeout:2 attempts:3 rotate
EOF''',
            # Make the file immutable to prevent automatic changes
            "sudo chattr +i /etc/resolv.conf"
        ]

    # Docker-specific instructions
    if "127.0.0.11" in current_dns:
        docker_dns_flags = ' '.join([f"--dns {dns}" for dns in recommended_dns[:3]])
        docker_dns_yaml = '\n'.join([f"      - {dns}" for dns in recommended_dns[:3]])
        status("\n📋 For Docker containers, add this to your docker-compose.yml:")
        status(f"""
services:
  your-service:
    dns:
{docker_dns_yaml}
""")
        status("\n📋 Or use these flags with docker run:")
        status(f"docker run {docker_dns_flags} ...")
        return False

    # Ask for confirmation
    try:
        response = input("\nDo you want to apply DNS optimization? (y/N): ").strip().lower()
        if response != 'y':
            status("DNS optimization skipped")
            # Remember this decision (unless explicitly requested with --dns-check)
            if not explicit_request:
                mark_dns_optimization_declined()
                status("This decision has been saved. To reconsider, run: ./getScripts.py --dns-check")
            return False
    except KeyboardInterrupt:
        status("\nDNS optimization cancelled")
        # Remember this decision (unless explicitly requested with --dns-check)
        if not explicit_request:
            mark_dns_optimization_declined()
            status("\nThis decision has been saved. To reconsider, run: ./getScripts.py --dns-check")
        return False

    # Apply optimization
    status("\nApplying DNS optimization...")
    try:
        for cmd in optimization_commands:
            logger.info(f"Running: {cmd[:50]}...")
            run_command(cmd, shell=True, check=True)

        # Test new configuration
        status("\nTesting new DNS configuration...")
        time.sleep(2)  # Wait for changes to take effect

        new_dns_info = check_dns_configuration()
        if new_dns_info["dns_performance"]:
            new_perf = new_dns_info["dns_performance"].get("current", {})
            if new_perf:
                status(f"New DNS query time: {new_perf['avg_query_time_ms']}ms")

        status("\n✅ DNS optimization completed successfully!")
        status("Note: For containers, remember to add DNS configuration to docker-compose.yml")
        return True

    except Exception as e:
        logger.error(f"Error applying DNS optimization: {e}")
        status("You can manually optimize DNS by editing the appropriate configuration files")
        return False


@lru_cache(maxsize=128)
def get_latest_pypi_version(package_name: str) -> Optional[str]:
    """Get the latest version of a package from PyPI with caching.
    
    Args:
        package_name (str): Name of the package
        
    Returns:
        Optional[str]: Latest version string if available, None otherwise
    """
    cache_key = f"pypi_{package_name}"
    try:
        url = f"https://pypi.org/pypi/{package_name}/json"
        logger.info(f"Checking latest version of {package_name} from PyPI")
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            data = response.json()
            latest_version = data["info"]["version"]
            logger.info(f"Latest {package_name} version on PyPI: {latest_version}")

            # Cache the result (fallback for future runs when PyPI is down)
            cache_version_info(cache_key, {"version": latest_version})
            return latest_version
        logger.error(f"Failed to get latest {package_name} version. Status code: {response.status_code}")
    except Exception as e:
        logger.error(f"Error fetching latest {package_name} version from PyPI: {str(e)}")

    # Fallback: cached value (even stale) so a PyPI outage never blocks the run
    cached_data = get_cached_version(cache_key, allow_stale=True)
    if cached_data:
        logger.warning(f"PyPI not reachable - using cached {package_name} version {cached_data.get('version')}")
        return cached_data.get("version")
    return None

def get_installed_uv_tool_version(package_name: str) -> Optional[str]:
    """Get the installed version of a uv tool package.

    Args:
        package_name (str): Name of the package

    Returns:
        Optional[str]: Installed version string if available, None otherwise
    """
    try:
        result = subprocess.run(['uv', 'tool', 'list'], capture_output=True, text=True, check=False)
        if result.returncode == 0:
            for line in result.stdout.split('\n'):
                # uv tool list format: "package-name v1.2.3" or "package-name 1.2.3".
                # Prefix match only: binary lines ("- package-name") and packages
                # sharing a name prefix must not match.
                if line.strip().startswith(f"{package_name} "):
                    parts = line.strip().split()
                    if len(parts) >= 2:
                        version = parts[1]
                        if version.startswith('v'):
                            version = version[1:]
                        logger.info(f"Installed {package_name} version: {version}")
                        return version
            logger.info(f"{package_name} is not installed with uv tool")
        return None
    except Exception as e:
        logger.error(f"Error getting installed {package_name} version: {str(e)}")
        return None

def install_or_update_uv_tool(package_name: str, pinned_version: Optional[str] = None) -> None:
    """Install or update a uv tool package, driven by packages.txt.

    Without a pin the installed version is compared against the latest PyPI
    release; with a pin (``name==version`` in packages.txt) the exact version
    is installed. Every exit path records its outcome via record_install() so
    the end-of-run summary makes failures visible.

    Args:
        package_name (str): Name of the package to install
        pinned_version (Optional[str]): Exact version to install, or None for latest
    """
    # Hard guard: without uv there is nothing to install with. Make it loud.
    if not is_uv_installed():
        logger.error(
            f"Cannot install {package_name}: uv is not available. "
            f"Install uv first (see install_uv) and re-run."
        )
        record_install(package_name, "failed", "uv not available")
        return

    try:
        # Check if already installed with uv tool
        current_version = get_installed_uv_tool_version(package_name)

        if pinned_version:
            target_version = pinned_version
        else:
            # Get latest version from PyPI (best-effort — used only for the
            # up-to-date short-circuit and log messages). A failed PyPI lookup
            # must NOT abort the install when the tool isn't present yet: uv
            # resolves the latest version itself, so we still attempt the install.
            target_version = get_latest_pypi_version(package_name)

            if not target_version:
                if current_version:
                    logger.warning(
                        f"Could not determine latest {package_name} version from PyPI; "
                        f"{package_name} is installed ({current_version}), keeping it."
                    )
                    record_install(package_name, "ok", f"v{current_version} (PyPI check skipped)")
                    return
                logger.warning(
                    f"Could not determine latest {package_name} version from PyPI; "
                    f"attempting install of the latest available version anyway."
                )

        # Already at the wanted version?
        if current_version and target_version and current_version == target_version:
            logger.info(f"{package_name} is already at version {target_version}")
            record_install(package_name, "ok", f"v{current_version}")
            return

        # Install/update with uv tool
        install_spec = f"{package_name}=={pinned_version}" if pinned_version else package_name
        target = f"version {target_version}" if target_version else "latest version"
        if current_version:
            logger.info(f"Upgrading {package_name} from {current_version} to {target}")
        else:
            logger.info(f"Installing {package_name} {target}")

        result = run_command(f"uv tool install {install_spec}", capture_output=True)

        # If installation fails, retry once with --force.
        if result.returncode != 0:
            logger.warning(
                f"uv tool install {install_spec} failed (rc={result.returncode}); "
                f"retrying with --force"
            )
            result = run_command(f"uv tool install --force {install_spec}", capture_output=True)

        # Verify installation
        new_version = get_installed_uv_tool_version(package_name)
        if new_version:
            status = "updated" if current_version else "installed"
            logger.info(f"Successfully {status} {package_name} version {new_version}")
            record_install(package_name, status, f"v{new_version}")
        else:
            logger.error(
                f"Failed to install/verify {package_name} "
                f"(rc={getattr(result, 'returncode', 'n/a')}). "
                f"Check that uv's tool bin dir is on PATH."
            )
            record_install(package_name, "failed", "install/verify failed")
    except Exception as e:
        logger.error(f"Error installing/updating {package_name}: {str(e)}")
        record_install(package_name, "failed", str(e))

def check_versions_parallel(packages: List[Tuple[str, str]]) -> Dict[str, Dict[str, Any]]:
    """Check package versions in parallel.
    
    Args:
        packages: List of (package_name, package_type) tuples
        
    Returns:
        Dict[str, Dict[str, Any]]: Version information for each package
    """
    results = {}
    
    def check_version(package_name: str, package_type: str) -> Tuple[str, Dict[str, Any]]:
        """Check version for a single package."""
        try:
            if package_type == "pypi":
                latest = get_latest_pypi_version(package_name)
                current = get_pip_package_version(package_name)
                return package_name, {"type": "pypi", "current": current, "latest": latest}
            elif package_type == "system":
                current = get_system_package_version(package_name)
                return package_name, {"type": "system", "current": current}
            elif package_type == "uv_tool":
                current = get_installed_uv_tool_version(package_name)
                latest = get_latest_pypi_version(package_name)
                return package_name, {"type": "uv_tool", "current": current, "latest": latest}
        except Exception as e:
            logger.error(f"Error checking version for {package_name}: {e}")
            return package_name, {"type": package_type, "error": str(e)}
    
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(check_version, name, ptype) for name, ptype in packages]
        for future in as_completed(futures):
            name, info = future.result()
            results[name] = info
    
    return results

def resolve_install_home() -> str:
    """The home directory this run installs into.

    Priority: SUDO_USER (direct 'sudo ./getScripts.py') > current user home.
    Exception: inside an interactive root shell ('sudo su', 'sudo -s',
    'sudo -i') SUDO_USER is still set although the operator now works as
    root — detect this via SUDO_COMMAND (contains the shell, not the
    script) and install for root in that case.

    One resolution for everything that writes into that home: the scripts,
    the Fish configuration, the first-run marker and the hardening .env. The
    first-run dialogue used `~` on its own until 27.10.2026, so a `.env` it
    wrote and the one the hardening offer looked for could have been two
    different files.
    """
    _sudo_shell_names = ('su', 'sh', 'bash', 'zsh', 'fish', 'dash')
    _sudo_command = os.environ.get('SUDO_COMMAND', '')
    _sudo_cmd_base = os.path.basename(_sudo_command.split()[0]) if _sudo_command.strip() else ''
    if os.environ.get('SUDO_USER') and _sudo_cmd_base in _sudo_shell_names:
        # sudo-spawned root shell: the effective user (root) is the target
        _myhome = os.path.expanduser('~')
        logger.info(f"Detected root shell via sudo ({_sudo_cmd_base}), "
                    f"installing for root: {_myhome}")
    elif os.environ.get('SUDO_USER'):
        # Running with sudo - use the real user's home directory
        import pwd
        sudo_user = os.environ['SUDO_USER']
        try:
            _myhome = pwd.getpwnam(sudo_user).pw_dir
            logger.info(f"Running with sudo as user '{sudo_user}', using home: {_myhome}")
        except KeyError:
            # Fallback if user lookup fails
            logger.warning(f"Could not find home for SUDO_USER '{sudo_user}', using current home")
            _myhome = os.path.expanduser('~')
    else:
        # Running as root or normal user without sudo
        _myhome = os.path.expanduser('~')
        current_user = os.environ.get('USER', 'unknown')
        logger.info(f"Running as user '{current_user}', using home: {_myhome}")
    return _myhome


def setup_environment() -> Tuple[str, str]:
    """Setup initial environment and return home and local bin paths."""
    print_header()

    # Check if running on Debian/Ubuntu
    if not is_debian_or_ubuntu():
        logger.error("This script is only supported on Debian and Ubuntu systems")
        sys.exit(1)

    # No privilege prompt here any more: without root or passwordless sudo the
    # run never reaches main() - choose_restricted_mode() either switches to
    # the restricted mode or stops with the sudo command. The old "continue
    # without sudo?" path ran the full setup half-way and failed step by step.

    _myhome = resolve_install_home()

    local_bin = os.path.join(_myhome, ".local", "bin")
    
    # Ensure .local/bin is in PATH
    ensure_directory_exists(local_bin)
    
    # Set timezone
    try:
        run_command("sudo timedatectl set-timezone Europe/Berlin", check=True)
    except CommandError:
        logger.warning("Failed to set timezone")
    
    return _myhome, local_bin

# A proxy-only server can swallow a git network operation completely: no
# error, no credential prompt visible (output is captured), just silence.
# 180s is generous for a clone/pull/fetch of this repository over a working
# connection, and short enough that an operator sees a clear failure instead
# of an "ups" run that never returns.
GIT_NETWORK_TIMEOUT = 180

# GIT_TERMINAL_PROMPT=0: never block on an invisible credential prompt (the
# operator can't see it with output captured, so it looks like a hang).
# http.lowSpeedLimit/http.lowSpeedTime: let git itself abort a connection
# that has stalled below 1000 bytes/s for 30s, on top of the hard timeout.
_GIT_NETWORK_ENV = {"GIT_TERMINAL_PROMPT": "0"}
_GIT_NETWORK_OPTS = "-c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30"


DIRECT_DNS_SERVER = "1.1.1.1"


def direct_dns_query(name: str, server: str = DIRECT_DNS_SERVER,
                     timeout: float = 3.0) -> bool:
    """Ask one DNS server for an A record of `name`, bypassing the host's
    resolver. True when it answers with at least one record.

    Hand-built packet because dig/nslookup are not on every server. Keep it in
    step with the copy in scripts/server-readiness.py - getScripts.py imports
    nothing from the repository it is about to fetch.
    """
    query_id = os.urandom(2)
    question = b"".join(bytes([len(label)]) + label.encode("ascii")
                        for label in name.rstrip(".").split(".")) + b"\x00"
    packet = query_id + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + question + b"\x00\x01\x00\x01"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(packet, (server, 53))
            reply = sock.recv(512)
    except (OSError, UnicodeError):
        return False
    if len(reply) < 12 or reply[:2] != query_id:
        return False
    rcode = reply[3] & 0x0F
    answers = int.from_bytes(reply[6:8], "big")
    return rcode == 0 and answers > 0


DIRECT_TCP_PORT = 443


def direct_tcp_probe(server: str = DIRECT_DNS_SERVER, port: int = DIRECT_TCP_PORT,
                     timeout: float = 3.0) -> bool:
    """True when a TCP connection to `server`:`port` completes.

    The counterpart of direct_dns_query(): when the UDP query times out but
    this succeeds, the network is up and only UDP replies are being dropped
    - the signature of a stateless firewall in front of the server. Only the
    handshake, nothing is sent; a proxy-only host fails both, as before.
    """
    try:
        with socket.create_connection((server, port), timeout=timeout):
            return True
    except OSError:
        return False


def _effective_dnssec(root: str = "/") -> Optional[Tuple[str, str]]:
    """(value, file) of the last DNSSEC= line systemd-resolved reads from
    /etc, or None. Enough for a hint; server-readiness.py does the full order."""
    files = [os.path.join(root, "etc/systemd/resolved.conf")]
    dropins = os.path.join(root, "etc/systemd/resolved.conf.d")
    if os.path.isdir(dropins):
        files += sorted(os.path.join(dropins, n) for n in os.listdir(dropins) if n.endswith(".conf"))
    setting = None
    for path in files:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError:
            continue
        for match in re.finditer(r"^[ \t]*DNSSEC[ \t]*=[ \t]*(\S*)", text, re.MULTILINE):
            setting = (match.group(1), path)
    return setting


def diagnose_dns_failure(host: str, root: str = "/") -> List[str]:
    """Explain a 'Could not resolve host' in one or two lines with a command.

    Compares the host's resolver (which just failed) with a direct query, so
    the operator learns whether the local resolver or the network is at fault.
    Changes nothing.
    """
    if direct_dns_query(host):
        setting = _effective_dnssec(root)
        if setting and setting[0].lower() not in ("no", "false", "0", ""):
            value, path = setting
            return [f"DNS-Diagnose: {DIRECT_DNS_SERVER} beantwortet {host} direkt, der lokale "
                    f"Resolver nicht — systemd-resolved prüft DNSSEC ({value} in {path}).",
                    f"  Behebung: sed -i 's/^DNSSEC=.*/DNSSEC=no/' {path}; "
                    f"and systemctl restart systemd-resolved"]
        return [f"DNS-Diagnose: {DIRECT_DNS_SERVER} beantwortet {host} direkt, der lokale "
                f"Resolver nicht — dessen Konfiguration prüfen.",
                "  Warum: resolvectl status; journalctl -u systemd-resolved -n 30 --no-pager"]
    if direct_tcp_probe():
        # Outgoing TCP works, UDP replies never arrive: a firewall in FRONT of
        # the server that tracks TCP but not UDP (netcup SCP, 29.10.2026 - the
        # Src/Dst port columns there are also easy to swap). UFW on the host
        # cannot be the cause then, its outgoing default is allow.
        return [f"DNS-Diagnose: auch {DIRECT_DNS_SERVER} antwortet nicht per UDP, TCP nach draußen "
                f"geht aber ({DIRECT_DNS_SERVER}:{DIRECT_TCP_PORT} antwortet) — eine Firewall VOR dem "
                f"Server verwirft UDP-Antworten (Provider-Firewall ohne UDP-Tracking, z. B. netcup SCP).",
                "  Behebung dort: eingehend UDP von Quellport 53 (DNS) und 123 (NTP) erlauben, "
                "Zielport 32768-60999.",
                "  Gegenprobe: dig +time=2 github.com @1.1.1.1  vs.  curl -4 -m 3 -o /dev/null -w '%{http_code}\\n' http://1.1.1.1/"]
    return [f"DNS-Diagnose: auch {DIRECT_DNS_SERVER} antwortet nicht direkt — ausgehendes DNS "
            f"(UDP 53) gesperrt oder kein Netz.",
            "  Prüfen: ufw status verbose; hinter einem Proxy: env | grep -i proxy"]


def _run_git_network(command: str, **kwargs) -> subprocess.CompletedProcess:
    """Run a git command that talks to a remote, bounded so it cannot hang.

    Args:
        command: The git command, starting with "git " (e.g. "git pull").
        **kwargs: Passed through to run_command().
    """
    full_command = command.replace("git ", f"git {_GIT_NETWORK_OPTS} ", 1)
    return run_command(full_command, timeout=GIT_NETWORK_TIMEOUT, env=_GIT_NETWORK_ENV, **kwargs)


# Set by update_repository() the first time it actually pulls in a process,
# and consulted on every later call in that same process. self_update_and_
# reexec() (see main()) calls update_repository() before main()'s own call
# site does - without this, the same "ups" run would hit the network twice
# (once for the self-update check, once for the ordinary update) and, once a
# newer script re-execs into a fresh process, print the "Repository updated"
# commit list twice as well. "reported" survives the process, "prev_head"
# does not (a fresh process gets it from GETSCRIPTS_PREV_HEAD instead).
_REPO_PULL_STATE: Dict[str, Any] = {"pulled": False, "prev_head": None, "reported": False}


# Written by the person who rewrites the GitHub history (git filter-repo), as a
# commit on top of the rewritten branch: one line per old commit,
# "<sha256 of the old commit ID> <new commit ID>". The old IDs are hashed so the
# file is no published index of the commits the rewrite removed (GitHub keeps
# them fetchable by ID until its support purges them). Exact where a heuristic
# would guess: a server is moved only when its HEAD is listed.
HISTORY_REWRITE_MAP = "history-rewrite.map"
_ZERO_SHA = "0" * 40


def _git_local(repo: str, *args: str) -> subprocess.CompletedProcess:
    """Run a local (non-network) git command in `repo`, never raising."""
    try:
        return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,  # noqa: S603,S607
                              errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return subprocess.CompletedProcess(args, 1, "", str(exc))


def rewritten_commit_for(repo: str, ref: str, old_sha: str) -> Optional[str]:
    """New ID of `old_sha` according to the rewrite map in `ref`, or None.

    None when the map is missing, the commit is not listed, or filter-repo
    dropped it (mapped to forty zeros).
    """
    shown = _git_local(repo, "show", f"{ref}:{HISTORY_REWRITE_MAP}")
    if shown.returncode != 0 or not old_sha:
        return None
    key = hashlib.sha256(old_sha.strip().encode("ascii", "replace")).hexdigest()
    for line in shown.stdout.split("\n"):
        parts = line.split()
        if len(parts) == 2 and parts[0] == key:
            return None if parts[1] == _ZERO_SHA else parts[1]
    return None


def _git_operation_in_progress(repo: str) -> Optional[str]:
    """Name of an unfinished merge/rebase/cherry-pick/bisect, or None."""
    git_dir = _git_local(repo, "rev-parse", "--absolute-git-dir").stdout.strip()
    if not git_dir:
        return "unbekannt (git-Verzeichnis nicht lesbar)"
    for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG", "rebase-merge", "rebase-apply"):
        if os.path.exists(os.path.join(git_dir, marker)):
            return marker
    return None


def recover_rewritten_history(repo: str, branch: str) -> Tuple[bool, str]:
    """Move a server's checkout onto a branch whose history was rewritten on GitHub.

    Why: the GitHub history of myodoo-docker was rewritten to remove data that
    must not be public (git filter-repo, force-push). Every server's checkout
    then holds the old commits, `git pull` with pull.ff=only fails for good,
    and update_repository() used to keep the old state with a warning - the
    server would never receive an update again.

    The checkout is reset to origin/<branch> only when all of this holds:
      - origin/<branch> is not simply ahead (then nothing was rewritten),
      - HEAD is listed in the rewrite map on origin/<branch>, and its new ID
        is part of origin/<branch>: the server sits exactly on a rewritten
        upstream commit, so it has no commits of its own,
      - HEAD is the branch itself (not detached, not another branch),
      - no merge/rebase/cherry-pick/bisect is in progress,
      - no tracked file is modified, none is hidden with skip-worktree or
        assume-unchanged,
      - no untracked or ignored file sits where origin/<branch> adds a file
        (reset --hard would overwrite it without asking).
    The old HEAD stays reachable under refs/getscripts/before-history-rewrite-<stamp>.

    Returns:
        (True, summary) after a reset; (False, reason) otherwise - reason is
        empty when there was nothing to recover, a German operator hint when a
        reset was refused.
    """
    refspec = f"+refs/heads/{branch}:refs/remotes/origin/{branch}"
    fetch = _run_git_network(f"git -C {shlex.quote(repo)} fetch origin {shlex.quote(refspec)}",
                             capture_output=True)
    if fetch.returncode != 0:
        return False, ""
    remote = f"origin/{branch}"
    if _git_local(repo, "rev-parse", "--verify", "--quiet", remote).returncode != 0:
        return False, ""
    if _git_local(repo, "merge-base", "--is-ancestor", "HEAD", remote).returncode != 1:
        # 0: the remote is ahead (fast-forward was possible), anything else: unknown state.
        return False, ""

    look = f"Ansehen: git -C {repo} log --oneline {remote}..HEAD"
    old_head = _git_local(repo, "rev-parse", "HEAD").stdout.strip()
    new_head = rewritten_commit_for(repo, remote, old_head)
    if new_head is None:
        if _git_local(repo, "cat-file", "-e", f"{remote}:{HISTORY_REWRITE_MAP}").returncode != 0:
            return False, ""
        return False, (f"Lokaler Stand weicht von GitHub ab und ist keinem umgeschriebenen Commit "
                       f"zugeordnet (eigene Commits?) — nicht zurückgesetzt. {look}")
    if _git_local(repo, "merge-base", "--is-ancestor", new_head, remote).returncode != 0:
        return False, (f"Zuordnung zeigt auf {new_head[:9]}, der nicht zu {remote} gehört — "
                       f"nicht zurückgesetzt. {look}")

    refused = "Historie auf GitHub neu geschrieben, aber"
    symbolic = _git_local(repo, "symbolic-ref", "-q", "HEAD").stdout.strip()
    if symbolic != f"refs/heads/{branch}":
        return False, f"{refused} ausgecheckt ist {symbolic or 'kein Branch'} statt {branch} — nicht zurückgesetzt."
    operation = _git_operation_in_progress(repo)
    if operation:
        return False, f"{refused} eine git-Operation läuft noch ({operation}) — nicht zurückgesetzt."
    dirty = _git_local(repo, "status", "--porcelain", "--untracked-files=no")
    if dirty.returncode != 0 or dirty.stdout.strip():
        return False, (f"{refused} versionierte Dateien sind lokal geändert — nicht zurückgesetzt. "
                       f"Prüfen: git -C {repo} status")
    flags = _git_local(repo, "ls-files", "-v")
    hidden = [line[2:] for line in flags.stdout.split("\n") if line[:1].islower() or line[:1] == "S"]
    if flags.returncode != 0 or hidden:
        return False, (f"{refused} {len(hidden)} Datei(en) sind mit skip-worktree/assume-unchanged "
                       f"versteckt — nicht zurückgesetzt. Prüfen: git -C {repo} ls-files -v")
    added = _git_local(repo, "diff", "--name-only", "--no-renames", "--diff-filter=A", "HEAD", remote)
    in_the_way = [path for path in added.stdout.split("\n")
                  if path and os.path.lexists(os.path.join(repo, path))]
    if added.returncode != 0 or in_the_way:
        return False, (f"{refused} {len(in_the_way)} nicht versionierte Datei(en) liegen dort, wo GitHub "
                       f"Dateien neu anlegt ({', '.join(in_the_way[:3])}) — nicht zurückgesetzt.")

    backup_ref = f"refs/getscripts/before-history-rewrite-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    if _git_local(repo, "update-ref", backup_ref, old_head, "").returncode != 0:
        return False, f"{refused} die Sicherung {backup_ref} ließ sich nicht anlegen — nicht zurückgesetzt."
    reset = _git_local(repo, "reset", "--hard", "--quiet", remote)
    if reset.returncode != 0:
        return False, f"{refused} das Zurücksetzen schlug fehl: {reset.stderr.strip()}"
    return True, (f"Historie auf GitHub bereinigt — lokaler Stand auf {remote} gesetzt "
                  f"(alter Stand gesichert als {backup_ref})")


def _report_new_commits_after_rewrite(repo: str, before: str, after: str, limit: int = 10) -> None:
    """List what a rewrite-recovery actually brought in.

    `git log before..after` would list every rewritten commit (hundreds). The
    map gives the rewritten twin of `before`; only commits after it are new.
    """
    twin = rewritten_commit_for(repo, after, before)
    if twin is None:
        status("  Stand neu gesetzt (alte Historie ersetzt)")
        return
    listed = _git_local(repo, "log", "--format=%h %s", f"{twin}..{after}").stdout.strip().split("\n")
    listed = [line for line in listed if line]
    status(f"  {len(listed)} neue Commit(s) seit dem letzten Stand")
    for line in listed[:limit]:
        status(f"  {line}")
    if len(listed) > limit:
        status(f"  … und {len(listed) - limit} weitere")


def update_repository(myodoo_docker: str, server_version: str) -> None:
    """Update or clone the myodoo-docker repository."""
    parent_dir = os.path.dirname(myodoo_docker)

    # Clone repository if it doesn't exist
    if not os.path.exists(myodoo_docker):
        logger.info(f"Repository directory {myodoo_docker} does not exist, cloning...")
        os.chdir(parent_dir)
        clone_url = "https://github.com/equitania/myodoo-docker.git"
        logger.info(f"Cloning {clone_url} into {myodoo_docker}")
        # No existing checkout to fall back on - a failed/timed-out clone
        # stays fatal, but check=True now raises a CommandError instead of
        # hanging silently, which the caller reports clearly.
        _run_git_network(f"git clone -b {server_version} {clone_url}", check=True)
        logger.info("Repository cloned successfully")

        # Clean pyc files after initial clone
        os.chdir(myodoo_docker)
        run_command("find . -name '*.pyc' -type f -delete")
        return

    # Repository exists, update it
    os.chdir(myodoo_docker)

    # Check current branch and switch if needed
    current_branch = subprocess.check_output(["git", "rev-parse", "--abbrev-ref", "HEAD"], text=True).strip()
    if current_branch != server_version:
        logger.info(f"Switching to branch {server_version}")
        run_command(f"git checkout {server_version}")

    # Configure git pull
    run_command("git config pull.ff only", capture_output=True)

    # Check for updates. A stalled proxy or an invisible credential prompt
    # must not hang the whole run: on failure or timeout, keep the existing
    # checkout, warn loudly, and continue with the rest of the update.
    #
    # self_update_and_reexec() may already have pulled this repository seconds
    # ago - either in this same process (_REPO_PULL_STATE["pulled"]) or in the
    # process this one replaced via os.execv (GETSCRIPTS_REEXECED=1; the old
    # HEAD then travels via GETSCRIPTS_PREV_HEAD, since _REPO_PULL_STATE does
    # not survive the exec). Either way, skip the network pull.
    already_pulled = _REPO_PULL_STATE["pulled"] or os.environ.get("GETSCRIPTS_REEXECED") == "1"

    if already_pulled:
        before_pull = (_REPO_PULL_STATE["prev_head"]
                       or os.environ.get("GETSCRIPTS_PREV_HEAD")
                       or subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip())
        after_pull = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    else:
        before_pull = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        pull_result = _run_git_network("git pull", capture_output=True)
        recovered, recovery_note = (False, "")
        if pull_result.returncode not in (0, 124) and \
                "fast-forward" in _decode_stream(pull_result.stderr).lower():
            # The network works, the branches diverged: the history on GitHub
            # may have been rewritten - see recover_rewritten_history().
            recovered, recovery_note = recover_rewritten_history(myodoo_docker, server_version)
        if recovered:
            status(f"ℹ️  {recovery_note}")
            after_pull = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        elif pull_result.returncode != 0:
            if recovery_note:
                status(f"⚠️  {recovery_note}")
            reason = (f"Zeitüberschreitung nach {GIT_NETWORK_TIMEOUT} s"
                      if pull_result.returncode == 124 else
                      f"Exit-Code {pull_result.returncode}")
            status(f"⚠️  git pull fehlgeschlagen ({reason}) — vorhandener Stand wird "
                   f"weiterverwendet. Proxy prüfen: env | grep -i proxy")
            stderr_tail = _decode_stream(pull_result.stderr).strip().splitlines()
            for line in stderr_tail[-5:]:
                status(f"  {line}")
            unresolved = re.search(r"Could not resolve host: (\S+)", "\n".join(stderr_tail))
            if unresolved:
                for line in diagnose_dns_failure(unresolved.group(1)):
                    status(line)
            after_pull = before_pull
        else:
            after_pull = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()

    _REPO_PULL_STATE["pulled"] = True
    _REPO_PULL_STATE["prev_head"] = before_pull

    if before_pull != after_pull and not _REPO_PULL_STATE["reported"]:
        status("Repository updated, new changes downloaded")
        # Kept on screen in lean mode: the commit subjects are what an operator
        # reads to know what this run actually brought in, and there are only
        # ever a handful of them. The range is before..after, not the reflog
        # (HEAD@{1} is missing without a reflog and wrong after a reset). After
        # a history rewrite the old HEAD is no ancestor of the new one and that
        # range would list hundreds of rewritten commits - only the genuinely
        # new ones are listed then; an unknown ancestry lists nothing.
        ancestry = _git_local(myodoo_docker, "merge-base", "--is-ancestor", before_pull, after_pull).returncode
        if ancestry == 1:
            _report_new_commits_after_rewrite(myodoo_docker, before_pull, after_pull)
        elif ancestry == 0:
            log_result = run_command(f"git --no-pager log --oneline --no-decorate {before_pull}..{after_pull}",
                                     capture_output=True)
            for line in _decode_stream(log_result.stdout).strip().splitlines():
                status(f"  {line}")
        _REPO_PULL_STATE["reported"] = True

    # Clean pyc files
    run_command("find . -name '*.pyc' -type f -delete")


# Matches SCRIPT_VERSION = "9.25.0" (single or double quotes) at the start of
# a line - parsed out of raw file text, never imported, since the repository
# copy may be a version this process is not ready to execute yet.
_SCRIPT_VERSION_RE = re.compile(r'^SCRIPT_VERSION\s*=\s*["\']([0-9]+(?:\.[0-9]+){1,3})["\']', re.MULTILINE)


def _version_tuple(version_str: str) -> Optional[Tuple[int, ...]]:
    """Parse a dotted version string into a tuple of ints, or None if it
    cannot be parsed - callers treat None as "do not compare, assume no
    update", never as "older"."""
    try:
        return tuple(int(part) for part in version_str.split('.'))
    except (AttributeError, ValueError):
        return None


def _resolve_target_home_for_self_update() -> str:
    """Resolve the home directory to look for myodoo-docker in, before any of
    setup_environment() has run.

    Mirrors setup_environment()'s SUDO_USER / root-shell detection (see there
    for why), but without its logging, sudo prompt or timezone side effects -
    self_update_and_reexec() must be able to find the repository using only
    what os.environ already carries at process start.
    """
    sudo_shell_names = ('su', 'sh', 'bash', 'zsh', 'fish', 'dash')
    sudo_command = os.environ.get('SUDO_COMMAND', '')
    sudo_cmd_base = os.path.basename(sudo_command.split()[0]) if sudo_command.strip() else ''
    if os.environ.get('SUDO_USER') and sudo_cmd_base in sudo_shell_names:
        return os.path.expanduser('~')
    if os.environ.get('SUDO_USER'):
        import pwd
        try:
            return pwd.getpwnam(os.environ['SUDO_USER']).pw_dir
        except KeyError:
            return os.path.expanduser('~')
    return os.path.expanduser('~')


def self_update_and_reexec() -> None:
    """Pull myodoo-docker, and if the repository's getScripts.py is newer
    than the one currently running, replace this script with it and restart
    the process immediately.

    Without this, a newer getScripts.py only takes effect on the NEXT `ups` -
    this run's own update_repository() call keeps executing the OLD code that
    is already loaded into the interpreter. Must run before any work that
    would otherwise happen twice (pip/uv/apt/tool installation, Fish/Starship
    setup, ...) - see main() for the call site and ordering.

    Skips entirely, without side effects, when:
      - GETSCRIPTS_REEXECED=1 (loop guard - this process IS the restart)
      - ~/myodoo-docker does not exist yet (fresh install: today's clone
        behaviour in update_repository() is untouched)
      - the running file already IS the repository's own copy (e.g. a
        developer or test running getScripts.py straight out of the clone)

    Any failure (repository update, unreadable/unparsable version, file
    replace) is a warning, never fatal - the current process simply continues
    with the code it already has, exactly as before this function existed.
    """
    if os.environ.get("GETSCRIPTS_REEXECED") == "1":
        return

    running_path = os.path.realpath(__file__)
    home = _resolve_target_home_for_self_update()
    myodoo_docker = os.path.join(home, "myodoo-docker")

    if not os.path.exists(myodoo_docker):
        return

    repo_script = os.path.join(myodoo_docker, "getScripts.py")
    if os.path.realpath(repo_script) == running_path:
        return

    try:
        update_repository(myodoo_docker, SERVER_BRANCH)
    except Exception as e:
        logger.warning(f"Selbst-Update übersprungen (Repository-Update fehlgeschlagen: {e})")
        return

    try:
        with open(repo_script, 'r', encoding='utf-8') as f:
            repo_text = f.read()
    except OSError as e:
        logger.warning(f"Selbst-Update übersprungen (getScripts.py im Repository nicht lesbar: {e})")
        return

    version_match = _SCRIPT_VERSION_RE.search(repo_text)
    repo_version = _version_tuple(version_match.group(1)) if version_match else None
    running_version = _version_tuple(SCRIPT_VERSION)
    if repo_version is None or running_version is None or repo_version <= running_version:
        return

    try:
        target_dir = os.path.dirname(running_path)
        fd, tmp_path = tempfile.mkstemp(dir=target_dir, prefix=".getScripts.", suffix=".tmp")
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(repo_text)
            os.chmod(tmp_path, os.stat(running_path).st_mode)
            os.replace(tmp_path, running_path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
    except Exception as e:
        logger.warning(f"Selbst-Update übersprungen (Datei konnte nicht ersetzt werden: {e})")
        return

    new_version_str = ".".join(str(part) for part in repo_version)
    status(f"getScripts {SCRIPT_VERSION} → {new_version_str}: neue Version geladen, starte neu …")

    sys.stdout.flush()
    sys.stderr.flush()
    for handler in logging.getLogger().handlers:
        try:
            handler.flush()
        except Exception:
            pass

    os.environ["GETSCRIPTS_REEXECED"] = "1"
    if _REPO_PULL_STATE.get("prev_head"):
        os.environ["GETSCRIPTS_PREV_HEAD"] = _REPO_PULL_STATE["prev_head"]

    os.execv(sys.executable, [sys.executable, running_path, *sys.argv[1:]])


def read_proxy_marker() -> Dict[str, str]:
    """Read the proxy marker file written by apply_proxy_settings().

    Returns:
        Dict[str, str]: Parsed key=value pairs, empty dict if no marker exists.
    """
    marker = os.path.expanduser("~/.getscripts_proxy")
    settings: Dict[str, str] = {}
    if not os.path.exists(marker):
        return settings
    try:
        with open(marker, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, value = line.split('=', 1)
                settings[key.strip()] = value.strip()
    except Exception as e:
        logger.warning(f"Could not read proxy marker file: {e}")
    return settings


def is_proxy_active() -> bool:
    """Check whether a proxy has been configured via --proxy-check."""
    return bool(read_proxy_marker().get('http_proxy'))


def deploy_fastfetch_config(source: str, target: str) -> None:
    """Deploy the fastfetch config, stripping network-dependent modules on
    proxy hosts.

    fastfetch's publicip module uses raw sockets and ignores http_proxy, so
    behind a corporate proxy it can only fail (or hang on firewalls that drop
    packets silently). On hosts with a configured proxy the module is removed
    entirely instead of showing a failing line on every login.
    """
    if not os.path.exists(source):
        return

    if not is_proxy_active():
        run_command(f"cp {source} {target}")
        return

    try:
        with open(source, 'r', encoding='utf-8') as f:
            # Strip full-line // comments so the JSONC file parses as JSON
            raw = '\n'.join(
                line for line in f.read().splitlines()
                if not line.strip().startswith('//')
            )
        config = json.loads(raw)

        def is_publicip(module: Any) -> bool:
            if isinstance(module, str):
                return module.lower() == "publicip"
            if isinstance(module, dict):
                return str(module.get("type", "")).lower() == "publicip"
            return False

        config["modules"] = [m for m in config.get("modules", []) if not is_publicip(m)]

        with open(target, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
            f.write('\n')
        logger.info("Fastfetch config deployed without publicip module (proxy host)")
    except Exception as e:
        logger.warning(f"Could not filter fastfetch config ({e}) - copying unmodified")
        run_command(f"cp {source} {target}")


def copy_configuration_files(_myhome: str, myodoo_docker: str) -> None:
    """Copy configuration files from repository to home directory."""

    # Copy fastfetch config
    config_directory = os.path.join(_myhome, ".config", "fastfetch")
    ensure_directory_exists(config_directory)

    source_fastfetch = os.path.join(myodoo_docker, "scripts", "fastfetch", "config.jsonc")
    target_fastfetch = os.path.join(config_directory, "config.jsonc")
    deploy_fastfetch_config(source_fastfetch, target_fastfetch)

def copy_scripts(_myhome: str, myodoo_docker: str) -> None:
    """Copy utility scripts to home directory."""
    scripts = [
        "update_docker_odoo.py",
        "ownerp_validate.py",
        "ownerp_wizard.py",
        "ownerp_cron.py",
        "ownerp_migrate.py",
        "ownerp_state.py",
        "ownerp_sizing.py",
        "ownerp_pg_update.py",
        "ownerp_console.py",
        "docker_table.py",
        # ownerp_tui.py was here until 13.08.2026; see RETIRED_SCRIPTS below.
        "cleanup-weblogs.py",
        "container2backup.py",
        # restore-zip.sh was here until 29.09.2026. Withdrawn from the
        # repository because the restore is being redone; deliberately NOT
        # in RETIRED_SCRIPTS - existing copies stay in $HOME until the
        # replacement exists, so operators keep a restore tool meanwhile.
        "ssl-renew.sh",
        "nginx-cert-guard.py",
        "nightly-cleanup.sh",
        "deploy-nginx-base.sh",
        "setup-maintenance-cron.sh",
        "myodoo-maintenance.cron",
        "myodoo-maintenance.logrotate",
        "server-readiness.py",
        "ownerp_mute.py",
        # server_hardening.py reads hardening_config.yaml from its own
        # directory, so both travel together. The documentation always named
        # /root/server_hardening.py; until 9.26.0 nothing put it there.
        "server_hardening.py",
        "hardening_config.yaml",
        "odoo_build_cache.py",
        # The pull-update agent (9.33.0): cron runs it every 5 minutes; it stays
        # idle until the central .env names a release manager and a token.
        "ownerp_pull_update.py",
        "getScripts.py"
    ]

    for script in scripts:
        source = os.path.join(myodoo_docker,
                            "scripts" if script != "getScripts.py" else "",
                            script)
        target = os.path.join(_myhome, script)
        if os.path.exists(source):
            run_command(f"cp {source} {target}")
            _ensure_executable(target)


# Scripts this project used to deliver and no longer does. Removed on EVERY
# run, not through cleanup_legacy.txt — that list only runs on a fresh Fish
# installation, so on a server that already has Fish a withdrawn script would
# sit in $HOME forever, with an alias that may still point at it.
#
# Only ever files THIS project delivered. A customer's own file must never
# appear here: cleanup_legacy.txt once listed the four CSV configurations and
# destroyed them on the very upgrade meant to convert them. The rule that
# keeps the two apart is simple — if copy_scripts() put it there, this may
# take it away again; if the customer wrote it, it is not ours to remove.
RETIRED_SCRIPTS = {
    # 13.08.2026: replaced by ownerp_console.py (`konsole`). The marker made
    # `doup` start the TUI; the alias and that branch are gone with it.
    "ownerp_tui.py": "replaced by ownerp_console.py — start it with `konsole`",
    ".ownerp_tui_default": "the TUI it switched on no longer exists",
}


# The Odoo images create their odoo user with this UID/GID (pinned 07.10.2026,
# see Dockerfiles/v*-odoo/Dockerfile). A host account with the same number makes
# `ls -l` on a data volume show "odoo" instead of a bare 8069 - or, before the
# pin, the name of whichever host user happened to own UID 1000.
ODOO_HOST_USER = "odoo"
ODOO_HOST_UID = 8069


def ensure_odoo_host_user() -> None:
    """Create the host account that matches the image's odoo user. Never fatal.

    Only creates, never changes: an existing 'odoo' with another number may
    belong to a native Odoo installation, and another account holding 8069 is
    someone else's. Both are reported and left alone. The account has no home
    and no login shell - it exists so the number has a name, nothing more.
    """
    import grp
    import pwd

    label = f"host user {ODOO_HOST_USER} ({ODOO_HOST_UID})"
    if os.geteuid() != 0:
        record_install(label, "skipped", "needs root")
        return

    def error_text(result):
        text = result.stderr or b""
        return (text.decode(errors="replace") if isinstance(text, bytes) else text).strip()

    def lookup(function, key):
        try:
            return function(key)
        except KeyError:
            return None

    by_uid = lookup(pwd.getpwuid, ODOO_HOST_UID)
    by_name = lookup(pwd.getpwnam, ODOO_HOST_USER)
    group_by_gid = lookup(grp.getgrgid, ODOO_HOST_UID)
    group_by_name = lookup(grp.getgrnam, ODOO_HOST_USER)

    if by_uid and by_uid.pw_name == ODOO_HOST_USER:
        record_install(label, "ok")
        return
    conflict = None
    if by_uid:
        conflict = f"UID {ODOO_HOST_UID} belongs to '{by_uid.pw_name}'"
    elif by_name:
        conflict = f"'{ODOO_HOST_USER}' exists with UID {by_name.pw_uid}"
    elif group_by_gid and group_by_gid.gr_name != ODOO_HOST_USER:
        conflict = f"GID {ODOO_HOST_UID} belongs to group '{group_by_gid.gr_name}'"
    elif group_by_name and group_by_name.gr_gid != ODOO_HOST_UID:
        conflict = f"group '{ODOO_HOST_USER}' exists with GID {group_by_name.gr_gid}"
    if conflict:
        logger.warning(f"Not creating the host user {ODOO_HOST_USER}: {conflict} - "
                       f"the Odoo data volumes show up as UID {ODOO_HOST_UID} in ls -l")
        record_install(label, "skipped", conflict)
        return

    if not group_by_gid:
        result = run_command(f"groupadd -g {ODOO_HOST_UID} {ODOO_HOST_USER}",
                             shell=True, capture_output=True, timeout=60)
        if result.returncode != 0:
            logger.warning(f"groupadd {ODOO_HOST_USER} failed: {error_text(result)}")
            record_install(label, "failed", "groupadd failed")
            return
    result = run_command(
        f"useradd -u {ODOO_HOST_UID} -g {ODOO_HOST_UID} -M -d /nonexistent "
        f"-s /usr/sbin/nologin -c 'Odoo container user' {ODOO_HOST_USER}",
        shell=True, capture_output=True, timeout=60)
    if result.returncode != 0:
        logger.warning(f"useradd {ODOO_HOST_USER} failed: {error_text(result)}")
        record_install(label, "failed", "useradd failed")
        return
    logger.info(f"Created host user {ODOO_HOST_USER} with UID/GID {ODOO_HOST_UID}")
    record_install(label, "installed")


# The systemd-resolved drop-in the DNS optimisation writes. Ours by name, so a
# later pass may correct it; any other file in resolved.conf.d is not.
RESOLVED_DROPIN = "/etc/systemd/resolved.conf.d/dns-optimization.conf"

# DNSSEC validation in systemd-resolved checks every answer against a root
# trust anchor compiled into systemd. When the root key changed on 11.10.2026
# (KSK-2017 -> KSK-2024), systemd 249 (Ubuntu 22.04) knew only the old key,
# and every host carrying our former 'allow-downgrade' answered SERVFAIL for
# every name - github.com included, so not even `ups` could fetch a fix.
# 'allow-downgrade' never protected anything (an attacker can force the
# downgrade), so the distribution default is the honest setting.
RESOLVED_DNSSEC = "no"


def ensure_resolved_dnssec_off(path: str = RESOLVED_DROPIN) -> None:
    """Switch DNSSEC off in our own resolved drop-in. Never fatal.

    Earlier versions wrote "allow-downgrade"; the setting survives every
    update of the writer, so it is corrected here on every pass. Silent when
    there is nothing to do - only a change or a failure reaches the report.
    """
    label = "DNSSEC in systemd-resolved"
    try:
        with open(path, "r", encoding="utf-8") as handle:
            content = handle.read()
    except FileNotFoundError:
        return
    except OSError as exc:
        record_install(label, "failed", f"cannot read {path}: {exc}")
        return

    pattern = re.compile(r"^[ \t]*DNSSEC[ \t]*=[ \t]*(\S*)[ \t]*$", re.MULTILINE)
    match = pattern.search(content)
    if not match or match.group(1).lower() in ("no", "false", "0"):
        return
    if os.geteuid() != 0:
        record_install(label, "skipped", f"DNSSEC={match.group(1)} in {path}; needs root")
        return

    updated = pattern.sub(f"DNSSEC={RESOLVED_DNSSEC}", content)
    backup = f"{path}.bak_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        shutil.copy2(path, backup)
        tmp = f"{path}.tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(updated)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except OSError as exc:
        record_install(label, "failed", f"cannot write {path}: {exc}")
        return

    result = run_command("systemctl restart systemd-resolved", shell=True,
                         capture_output=True, timeout=60)
    if result.returncode != 0:
        record_install(label, "failed",
                       f"{path} now says DNSSEC=no, but the restart failed - "
                       "run: systemctl restart systemd-resolved")
        return
    logger.info(f"DNSSEC={match.group(1)} -> {RESOLVED_DNSSEC} in {path} (backup {backup})")
    record_install(label, "updated", f"DNSSEC={match.group(1)} -> {RESOLVED_DNSSEC}")


# ─────────────────────────────────────────────────────────────────────────────
# nginx from nginx.org: keep the source alive and the package current
# ─────────────────────────────────────────────────────────────────────────────
# Two things leave nginx.org-nginx behind. unattended-upgrades only allows the
# distribution's own origins, so nothing ever updates it (server_hardening.py
# adds the origin for the nightly run, this step covers `ups`). And
# do-release-upgrade switches third-party sources off: an Ubuntu host upgraded
# 22.04 -> 24.04 kept nginx 1.30.2-1~jammy because the only files left were
# nginx.list.distUpgrade and nginx.list~, which apt never reads. Two HTTP/2
# CVEs (CVSS 9.2, fixed in nginx 1.30.7) made both gaps visible.
#
# The parsing and the decisions are pure functions; the subprocess work sits in
# ensure_nginx_current() so the former can be tested without root or apt.
NGINX_ORG_MARKER = "nginx.org/packages/"
NGINX_KEYRING = "/usr/share/keyrings/nginx-archive-keyring.gpg"
NGINX_KEY_URL = "https://nginx.org/keys/nginx_signing.key"
NGINX_SOURCE_FILE = "/etc/apt/sources.list.d/nginx.list"
NGINX_BACKUP_DIR = "/var/backups/myodoo-docker"
NGINX_APT_TIMEOUT = 1800
_APT_DEB_LINE = re.compile(r"^\s*deb\s+(?:\[[^\]]*\]\s*)?(\S+)\s+(\S+)")
_HTTP2_ACTIVE = re.compile(
    r"^\s*(?:http2\s+on\s*;|listen\b[^;#]*\bhttp2\b[^;#]*;)", re.MULTILINE)


class NginxSource(NamedTuple):
    path: str
    kind: str      # "list" or "deb822"
    suite: str
    uri: str


def parse_os_release(text: str) -> Dict[str, str]:
    """KEY=value lines of /etc/os-release, quotes removed."""
    values: Dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def nginx_sources_in_list(text: str, path: str = "") -> List[NginxSource]:
    """Active nginx.org `deb` lines of a one-line-style file (comments and
    deb-src do not count)."""
    found = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = _APT_DEB_LINE.match(line)
        if match and NGINX_ORG_MARKER in match.group(1):
            found.append(NginxSource(path, "list", match.group(2), match.group(1)))
    return found


def _deb822_paragraphs(text: str) -> List[Dict[str, str]]:
    paragraphs = []
    for block in re.split(r"\n[ \t]*\n", text):
        fields: Dict[str, str] = {}
        last = None
        for line in block.splitlines():
            if line.lstrip().startswith("#") or not line.strip():
                continue
            if line[0] in " \t" and last:
                fields[last] += " " + line.strip()
            elif ":" in line:
                key, _, value = line.partition(":")
                last = key.strip().lower()
                fields[last] = value.strip()
        if fields:
            paragraphs.append(fields)
    return paragraphs


def _deb822_nginx_active(fields: Dict[str, str]) -> bool:
    return (NGINX_ORG_MARKER in fields.get("uris", "")
            and "deb" in fields.get("types", "deb").split()
            and fields.get("enabled", "yes").lower() not in ("no", "false", "0"))


def nginx_sources_in_deb822(text: str, path: str = "") -> List[NginxSource]:
    """Active nginx.org entries of a deb822 .sources file (Enabled: no and
    deb-src-only stanzas are inactive)."""
    found = []
    for fields in _deb822_paragraphs(text):
        if not _deb822_nginx_active(fields):
            continue
        uri = next((u for u in fields["uris"].split() if NGINX_ORG_MARKER in u), "")
        for suite in fields.get("suites", "").split():
            found.append(NginxSource(path, "deb822", suite, uri))
    return found


def collect_nginx_sources(apt_dir: str = "/etc/apt") -> List[NginxSource]:
    """Every active nginx.org source apt would actually read. Only
    sources.list, *.list and *.sources count: apt ignores .distUpgrade, .save,
    ~ and every other suffix, so those files are neither read nor touched."""
    files = [(os.path.join(apt_dir, "sources.list"), "list")]
    parts = os.path.join(apt_dir, "sources.list.d")
    try:
        names = sorted(os.listdir(parts))
    except OSError:
        names = []
    for name in names:
        if name.endswith(".list"):
            files.append((os.path.join(parts, name), "list"))
        elif name.endswith(".sources"):
            files.append((os.path.join(parts, name), "deb822"))
    found: List[NginxSource] = []
    for path, kind in files:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError:
            continue
        parser = nginx_sources_in_list if kind == "list" else nginx_sources_in_deb822
        found.extend(parser(text, path))
    return found


def nginx_repo_line(os_id: str, codename: str) -> str:
    return (f"deb [signed-by={NGINX_KEYRING}] "
            f"https://nginx.org/packages/{os_id} {codename} nginx\n")


def comment_out_nginx_lines(text: str) -> Tuple[str, bool]:
    """Comment out the active nginx.org `deb` lines of a one-line-style file."""
    changed = False
    out = []
    for line in text.splitlines(keepends=True):
        if (not line.lstrip().startswith("#")
                and (m := _APT_DEB_LINE.match(line)) and NGINX_ORG_MARKER in m.group(1)):
            line = "# disabled by ups (wrong release): " + line
            changed = True
        out.append(line)
    return "".join(out), changed


def disable_nginx_deb822(text: str) -> Tuple[str, bool]:
    """Set `Enabled: no` on the active nginx.org stanzas of a .sources file."""
    pieces = re.split(r"(\n[ \t]*\n)", text)
    changed = False
    for i in range(0, len(pieces), 2):
        fields = _deb822_paragraphs(pieces[i])
        if fields and _deb822_nginx_active(fields[0]):
            body = re.sub(r"(?im)^enabled:.*\n?", "", pieces[i]).rstrip("\n")
            pieces[i] = body + "\nEnabled: no\n"
            changed = True
    return "".join(pieces), changed


def decide_nginx_repo_action(installed: str, sources: List[NginxSource],
                             codename: str) -> str:
    """'distro' (no '~' in the version: Debian/Ubuntu package, do not switch),
    'current' (an active nginx.org entry names this release) or 'repair'."""
    if "~" not in installed:
        return "distro"
    if any(s.suite == codename for s in sources):
        return "current"
    return "repair"


def nginx_installed_version(status_line: str) -> Optional[str]:
    """Version out of `dpkg-query -f '${db:Status-Abbrev} ${Version}'`, or None
    unless the package is fully installed ("ii")."""
    parts = status_line.split()
    if len(parts) >= 2 and parts[0].startswith("ii"):
        return parts[1]
    return None


def parse_policy_candidate(output: str) -> Optional[str]:
    """Candidate version out of `apt-cache policy <pkg>`."""
    match = re.search(r"^\s*Candidate:\s*(\S+)", output, re.MULTILINE)
    if not match or match.group(1) == "(none)":
        return None
    return match.group(1)


def version_is_newer(candidate: str, installed: str) -> bool:
    """Debian version order, asked of dpkg itself (never hand-rolled)."""
    return subprocess.run(["dpkg", "--compare-versions", candidate, "gt", installed],
                          capture_output=True).returncode == 0


def nginx_needs_upgrade(installed: str, candidate: Optional[str],
                        newer=version_is_newer) -> bool:
    return bool(candidate) and candidate != installed and newer(candidate, installed)


def nginx_conf_uses_http2(texts: List[str]) -> bool:
    """An ACTIVE `http2 on;` or `listen ... http2` in any of the given files."""
    return any(_HTTP2_ACTIVE.search(t) for t in texts)


def distro_nginx_advice(http2_active: bool) -> str:
    text = ("distro nginx is not patched for the HTTP/2 CVEs "
            "(CVE-2026-123007, CVE-2026-123633) yet")
    if http2_active:
        text += ("; until it is: 'http2 off;' in nginx.conf, then nginx -t and "
                 "reload (listen ... http2 -> listen ...)")
    return text


def nginx_upgrade_command(packages: List[str], downgrade: bool = False) -> List[str]:
    """One apt call for nginx and its modules. The deployed nginx.conf is a
    modified conffile: without the two dpkg options apt would prompt and `ups`
    would hang. `packages` are plain names (upgrade) or name=version (rollback)."""
    return (["apt-get", "install", "-y"]
            + (["--allow-downgrades"] if downgrade else ["--only-upgrade"])
            + ["-o", "Dpkg::Options::=--force-confdef",
               "-o", "Dpkg::Options::=--force-confold"] + packages)


def _nginx_run(argv: List[str], timeout: float = 120,
               input_bytes: Optional[bytes] = None) -> Tuple[int, str]:
    """Run a command, never raise. Non-interactive for apt and dpkg, and in
    the C locale: their output is parsed here, and on a German server
    `apt-cache policy` says "Installationskandidat:" instead of "Candidate:"
    (found on the first live run - every check passed and nothing upgraded)."""
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", LC_ALL="C", LANG="C")
    try:
        result = subprocess.run(argv, capture_output=True, timeout=timeout,
                                env=env, input=input_bytes)
    except FileNotFoundError:
        return 127, f"{argv[0]}: command not found"
    except subprocess.TimeoutExpired:
        return 124, f"{argv[0]}: timed out after {timeout}s"
    except OSError as exc:
        return 1, str(exc)
    out = (result.stdout or b"") + (result.stderr or b"")
    return result.returncode, out.decode(errors="replace").strip()


def _nginx_installed_modules() -> Dict[str, str]:
    """Installed nginx-module-* packages and their versions; they depend on the
    exact nginx version (njs, for one) and must move with it."""
    code, out = _nginx_run(["dpkg-query", "-W", "-f",
                            "${Package} ${Version} ${db:Status-Abbrev}\\n",
                            "nginx-module-*"], timeout=30)
    modules = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2].startswith("ii"):
            modules[parts[0]] = parts[1]
    return modules


def _nginx_backup(path: str) -> None:
    os.makedirs(NGINX_BACKUP_DIR, mode=0o700, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(path, os.path.join(NGINX_BACKUP_DIR, f"{os.path.basename(path)}.bak_{stamp}"))


def _nginx_write_atomic(path: str, content: str) -> None:
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(content)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def _nginx_ensure_keyring() -> Optional[str]:
    """Make sure the signing keyring exists; returns an error text or None."""
    if os.path.isfile(NGINX_KEYRING):
        return None
    if requests is None:
        return "python3-requests missing"
    try:
        response = requests.get(NGINX_KEY_URL, timeout=20)
        response.raise_for_status()
    except Exception as exc:
        return f"cannot fetch {NGINX_KEY_URL}: {exc}"
    code, _ = _nginx_run(["gpg", "--version"], timeout=20)
    if code != 0:
        return "gpg missing (apt-get install gnupg)"
    handle_fd, tmp = tempfile.mkstemp(prefix="nginx-key-")
    os.close(handle_fd)
    try:
        code, out = _nginx_run(["gpg", "--dearmor", "--yes", "-o", tmp], timeout=30,
                               input_bytes=response.content)
        if code != 0:
            return f"gpg --dearmor failed: {out}"
        os.chmod(tmp, 0o644)
        shutil.move(tmp, NGINX_KEYRING)
    except OSError as exc:
        return f"cannot write {NGINX_KEYRING}: {exc}"
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return None


def _nginx_release_exists(os_id: str, codename: str) -> Optional[bool]:
    """True/False for the Release file on nginx.org; None when unreachable.
    requests honours the proxy ensure_proxy_environment() restored."""
    url = f"https://nginx.org/packages/{os_id}/dists/{codename}/Release"
    try:
        response = requests.get(url, timeout=(5, 10))
    except Exception as exc:
        logger.debug(f"nginx.org Release check failed: {exc}")
        return None
    return response.status_code == 200


def _nginx_refresh_command(source: NginxSource) -> Tuple[List[str], Optional[str]]:
    """apt-get update for the nginx.org source only (nothing else is touched,
    nothing is cleaned up). A deb822 file is offered through a temporary
    directory holding a symlink, because sourcelist only reads one-line files."""
    base = ["apt-get", "update", "-o", "APT::Get::List-Cleanup=0"]
    if source.kind == "list":
        return base + ["-o", f"Dir::Etc::sourcelist={source.path}",
                       "-o", "Dir::Etc::sourceparts=-"], None
    tmpdir = tempfile.mkdtemp(prefix="nginx-sources-")
    os.symlink(source.path, os.path.join(tmpdir, os.path.basename(source.path)))
    return base + ["-o", "Dir::Etc::sourcelist=-",
                   "-o", f"Dir::Etc::sourceparts={tmpdir}"], tmpdir


def _nginx_healthy() -> Optional[str]:
    """None when nginx -t passes and the service is active, else what failed."""
    code, out = _nginx_run(["nginx", "-t"], timeout=60)
    if code != 0:
        return f"nginx -t failed: {out.splitlines()[-1] if out else code}"
    if shutil.which("systemctl"):
        code, out = _nginx_run(["systemctl", "is-active", "nginx"], timeout=30)
        if code != 0:
            return f"nginx service is {out or 'not active'}"
    return None


def _nginx_repair_source(os_id: str, codename: str, sources: List[NginxSource]) -> bool:
    """Point apt at the right nginx.org release. True when an entry exists
    afterwards; records its own outcome otherwise."""
    label = "nginx repo"
    old = ", ".join(sorted({s.suite for s in sources})) or "none active"
    exists = _nginx_release_exists(os_id, codename)
    if exists is None:
        record_install(label, "skipped", "nginx.org not reachable, source not checked")
        return False
    if not exists:
        record_install(label, "skipped",
                       f"nginx.org has no repository for {os_id}/{codename}; "
                       "nginx stays on the installed version")
        return False
    error = _nginx_ensure_keyring()
    if error:
        record_install(label, "failed", error)
        return False
    try:
        for path in sorted({s.path for s in sources if s.path != NGINX_SOURCE_FILE}):
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
            kind = next(s.kind for s in sources if s.path == path)
            new_text, changed = (comment_out_nginx_lines(text) if kind == "list"
                                 else disable_nginx_deb822(text))
            if changed:
                _nginx_backup(path)
                _nginx_write_atomic(path, new_text)
        if os.path.exists(NGINX_SOURCE_FILE):
            _nginx_backup(NGINX_SOURCE_FILE)
        os.makedirs(os.path.dirname(NGINX_SOURCE_FILE), exist_ok=True)
        _nginx_write_atomic(NGINX_SOURCE_FILE, nginx_repo_line(os_id, codename))
    except OSError as exc:
        record_install(label, "failed", f"cannot write the source: {exc}")
        return False
    record_install(label, "updated", f"{old} -> {codename}")
    return True


def _nginx_upgrade(installed: str, candidate: str) -> None:
    """Upgrade nginx and its modules in one apt call, check, undo on failure."""
    modules = _nginx_installed_modules()
    previous = dict(modules, nginx=installed)
    code, out = _nginx_run(nginx_upgrade_command(["nginx"] + sorted(modules)),
                           timeout=NGINX_APT_TIMEOUT)
    problem = (f"apt-get install failed: {out.splitlines()[-1] if out else code}"
               if code != 0 else _nginx_healthy())
    if problem is None:
        record_install("nginx", "updated", f"{installed} -> {candidate}")
        return
    logger.warning(f"nginx upgrade to {candidate} failed ({problem}); rolling back")
    pinned = [f"{name}={version}" for name, version in sorted(previous.items())]
    code, out = _nginx_run(nginx_upgrade_command(pinned, downgrade=True),
                           timeout=NGINX_APT_TIMEOUT)
    if code != 0:
        record_install("nginx", "failed",
                       f"upgrade to {candidate} failed ({problem}) AND the rollback to "
                       f"{installed} failed: {out.splitlines()[-1] if out else code}")
        return
    if shutil.which("systemctl"):
        _nginx_run(["systemctl", "restart", "nginx"], timeout=60)
    after = _nginx_healthy()
    record_install("nginx", "failed",
                   f"upgrade to {candidate} failed ({problem}); rolled back to {installed}"
                   + (f", but {after}" if after else ""))


def ensure_nginx_current() -> None:
    """Keep nginx.org-nginx installable and current. Never fatal.

    Silent when there is nothing to do. A distro nginx is never switched to
    nginx.org automatically - it is only reported. See the block comment above.
    """
    try:
        _ensure_nginx_current()
    except Exception as exc:
        logger.debug(f"ensure_nginx_current: {exc}", exc_info=True)
        record_install("nginx", "failed", f"unexpected error: {exc}")


def _ensure_nginx_current() -> None:
    if not shutil.which("dpkg-query"):
        return
    try:
        with open("/etc/os-release", "r", encoding="utf-8") as handle:
            release = parse_os_release(handle.read())
    except OSError:
        return
    os_id, codename = release.get("ID", ""), release.get("VERSION_CODENAME", "")
    if os_id not in ("debian", "ubuntu") or not codename:
        return
    # Only a package in state "ii" counts. A removed nginx keeps a version in
    # dpkg's database ("rc": config files left), and treating that as installed
    # would let the rollback below install nginx on a host that has none.
    code, status = _nginx_run(["dpkg-query", "-W", "-f", "${db:Status-Abbrev} ${Version}",
                               "nginx"], timeout=30)
    installed = nginx_installed_version(status) if code == 0 else None
    if not installed:
        return
    if os.geteuid() != 0:
        record_install("nginx", "skipped", "needs root")
        return

    sources = collect_nginx_sources()
    action = decide_nginx_repo_action(installed, sources, codename)
    if action == "distro":
        texts = []
        for pattern in ("/etc/nginx/nginx.conf", "/etc/nginx/conf.d/*.conf",
                        "/etc/nginx/sites-enabled/*"):
            for path in glob.glob(pattern):
                try:
                    with open(path, "r", encoding="utf-8", errors="replace") as handle:
                        texts.append(handle.read())
                except OSError:
                    pass
        record_install("nginx", "skipped",
                       f"{installed}: " + distro_nginx_advice(nginx_conf_uses_http2(texts)))
        return
    if action == "repair":
        if not _nginx_repair_source(os_id, codename, sources):
            return
        sources = collect_nginx_sources()

    active = next((s for s in sources if s.suite == codename), None)
    if active is None:   # repair wrote it; read it back
        active = next((s for s in collect_nginx_sources() if s.suite == codename), None)
    if active is None:
        record_install("nginx repo", "failed", f"no active nginx.org entry for {codename}")
        return
    command, tmpdir = _nginx_refresh_command(active)
    try:
        code, out = _nginx_run(command, timeout=300)
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)
    if code != 0:
        record_install("nginx", "failed",
                       f"apt-get update for nginx.org failed, version not checked: "
                       f"{out.splitlines()[-1] if out else code}")
        return
    code, policy = _nginx_run(["apt-cache", "policy", "nginx"], timeout=30)
    candidate = parse_policy_candidate(policy)
    if candidate is None:
        record_install("nginx", "failed", "no installable candidate for nginx after the refresh")
        return
    if nginx_needs_upgrade(installed, candidate):
        _nginx_upgrade(installed, candidate)
    else:
        logger.info(f"nginx {installed} is current")


def remove_retired_scripts(_myhome: str) -> None:
    """Delete the scripts this project has withdrawn. Never fatal."""
    for name, reason in RETIRED_SCRIPTS.items():
        target = os.path.join(_myhome, name)
        if not os.path.exists(target):
            continue
        try:
            os.remove(target)
            logger.info(f"Removed {name}: {reason}")
        except OSError as exc:
            logger.warning(f"Could not remove {name}: {exc}")


def warm_console_cache() -> None:
    """Start the console once, here, so `konsole` cannot fail later.

    ownerp_console.py re-executes itself through `uv run --with` when Textual
    is not installed system-wide. uv caches the resolved environment, so only
    the first start touches the network - and that first start should happen
    here, during an `ups` the operator is already waiting through, rather than
    when they open the console to look at a server that is misbehaving.

    This runs `ownerp_console.py --check`, which is the console starting for
    real and reporting that its import worked. Everything else this function
    has been is a lesson from one server that said "ok" here and "Textual is
    not available" thirty seconds later:

    * A rebuilt approximation of the console's command is not the console's
      command. The warm-up passed `python3` while the re-exec passed
      `sys.executable`; uv resolves the first inside the environment it just
      built and starts the system interpreter for the second, which cannot see
      those packages. Both lines looked right. Only one worked, and the one
      that worked was the one being tested.
    * Before that it ran `python3 -c pass`, a check whose command cannot fail.
    * Before that every failure was a logger call, invisible under lean output.

    Still never fatal: a machine without a route to PyPI keeps working, and
    dostat, wiz, docron and doval need none of this.
    """
    if not is_uv_installed() and not install_uv():
        record_install("console (konsole)", "failed",
                       "uv unavailable - install it, then re-run ups")
        return

    console = os.path.join(os.path.expanduser("~"), "ownerp_console.py")
    if not os.path.isfile(console):
        console = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "scripts", "ownerp_console.py")
    if not os.path.isfile(console):
        record_install("console (konsole)", "failed",
                       "ownerp_console.py was not delivered")
        return

    try:
        # Generous timeout: the first run on a fresh server downloads Textual
        # and its dependencies, and being killed halfway leaves a half-warmed
        # cache that fails in exactly the way this exists to prevent.
        result = subprocess.run([sys.executable, console, "--check"],
                                capture_output=True, text=True, timeout=600)
    except Exception as exc:
        record_install("console (konsole)", "failed", f"warm-up error: {exc}")
        return

    if result.returncode != 0:
        record_install("console (konsole)", "failed",
                       "konsole cannot start (no route to PyPI, or a proxy in "
                       "front of it) - dostat and wiz still work")
        logger.warning(f"Console check failed: "
                       f"{(result.stderr or result.stdout or '').strip()}")
        return
    record_install("console (konsole)", "ok", ", ".join(_console_dependencies()))


def _console_dependencies() -> list:
    """The specs ownerp_console.py declares, read from the script itself.

    Parsed rather than duplicated: two copies of a version pin drift, and the
    one here would drift silently - a warm-up for the wrong version looks
    exactly like a successful warm-up.
    """
    source_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "scripts", "ownerp_console.py")
    if not os.path.isfile(source_path):
        source_path = os.path.join(os.path.expanduser("~"), "ownerp_console.py")
    try:
        with open(source_path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return []
    specs = []
    for name in ("TEXTUAL_SPEC", "YAML_SPEC"):
        match = re.search(rf'^{name} = "([^"]+)"', text, re.MULTILINE)
        if match:
            specs.append(match.group(1))
    return specs


def _ensure_executable(path: str) -> None:
    """Give a delivered file the execute bit when it declares an interpreter.

    This is the fix, not a safety net around one. `cp` only takes the source's
    mode when it CREATES the target; onto a file that already exists it
    truncates and writes, leaving the old mode untouched. So a script that once
    landed as 0644 stays 0644 on that server forever, no matter what the
    repository says — correcting the committed mode alone would have fixed
    fresh installs and silently done nothing everywhere it mattered. That is
    what happened to ownerp_cron.py and ownerp_migrate.py: the alias died with
    "exists but is not an executable file", on the customer's terminal, at the
    moment they needed it.

    A shebang is the file saying it is meant to be run, and it is a property of
    the content rather than of whoever last touched the permissions. Data files
    delivered by the same loop (myodoo-maintenance.cron, .logrotate) have none
    and are left at their mode. tests/test_delivered_scripts.py keeps the
    repository side honest so this stays a safety net rather than the fix.
    """
    try:
        with open(path, "rb") as handle:
            if handle.read(2) != b"#!":
                return
        mode = os.stat(path).st_mode
        os.chmod(path, mode | 0o111)
    except OSError as exc:
        logger.warning(f"Could not make {os.path.basename(path)} executable: {exc}")


# server-readiness.py's own HARDENING_TIMEOUT (the hardening --json audit it
# runs internally) is 120s; this outer timeout must stay well above it, or a
# hung audit wipes the entire readiness report instead of just that finding.
READINESS_REPORT_TIMEOUT = 240


def print_readiness_report(_myhome: str) -> None:
    """Run server-readiness.py and pass its output straight through.

    Why this is here: copy_scripts() delivers the maintenance tooling but never
    runs it, so the operator had no way of knowing whether a server was actually
    in the expected state — missing logrotate configs went unnoticed for months.

    Deliberately non-fatal in every direction. The readiness exit code is
    ignored: an `ups` run that installed its packages correctly must not fail
    just because the server is missing a maintenance cron, or existing callers
    would break. A missing script (server never updated before) is skipped
    silently.
    """
    script = os.path.join(_myhome, "server-readiness.py")
    if not os.path.exists(script):
        logger.debug("server-readiness.py not present - skipping readiness report")
        return

    try:
        # No capture_output: the report is meant for the console, and streaming
        # it keeps the colour handling inside server-readiness.py.
        subprocess.run([sys.executable, script, "--brief"], timeout=READINESS_REPORT_TIMEOUT)
    except Exception as e:
        logger.warning(f"Readiness report could not be generated: {e}")


def migrate_legacy_csv(_myhome: str) -> None:
    """Convert leftover CSV configurations to YAML before anything else runs.

    Runs on EVERY update, not only on a fresh Fish install: a server can carry
    CSVs long after Fish arrived, and the conversion is a no-op with no output
    once there is nothing left to convert.

    Ordering is the point. cleanup_legacy_files() used to delete these four
    files, so the run that lifted an old server onto the new stack destroyed
    its configuration before anything could read it. They are off that list now
    and this owns them — but this must still run first, because it also decides
    the fate of files a later step might otherwise touch.

    Non-fatal in every direction, like the readiness report: a failed
    conversion must not fail an `ups` that installed its packages correctly.
    """
    script = os.path.join(_myhome, "ownerp_migrate.py")
    if not os.path.exists(script):
        logger.debug("ownerp_migrate.py not present - skipping CSV migration")
        return

    try:
        # Streamed: the summary is for the operator. --quiet because this runs
        # on every ups: a server with nothing left to convert must not be told
        # so forever, or the block stops being read on the one server where it
        # matters. A real conversion still prints in full.
        subprocess.run([sys.executable, script, "--home", _myhome, "--quiet"],
                       timeout=120)
    except Exception as e:
        logger.warning(f"Legacy CSV migration could not run: {e}")


# Cron job names offer_noconfig_recovery() may switch off. Keys are what
# ownerp_cron.py --disable accepts; values are the "script" field its --json
# output reports (see CronJob.script in ownerp_cron.py).
_NOCONFIG_CRON_JOBS = {
    "container2backup": "container2backup.py",
    "odoo_build_cache": "odoo_build_cache.py",
}


def _active_noconfig_jobs(_myhome: str) -> Optional[Dict[str, bool]]:
    """Read whether the backup and build-cache cron jobs are switched on.

    Returns one bool per job in _NOCONFIG_CRON_JOBS (True if at least one of
    its cron lines is active - container2backup runs twice a day from two
    lines), or None when ownerp_cron.py is missing or its --json output could
    not be read. None means "skip the offer", never "assume active" - a
    misread must not turn into an unwanted prompt or, worse, a disable.
    """
    script = os.path.join(_myhome, "ownerp_cron.py")
    if not os.path.exists(script):
        return None
    try:
        result = subprocess.run([sys.executable, script, "--json"],
                                 capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            return None
        data = json.loads(result.stdout)
    except Exception as e:
        logger.debug(f"Could not read cron state for no-config offer: {e}")
        return None

    active = {name: False for name in _NOCONFIG_CRON_JOBS}
    for job in data.get("jobs", []):
        for name, job_script in _NOCONFIG_CRON_JOBS.items():
            if job.get("script") == job_script and job.get("active"):
                active[name] = True
    return active


def is_fresh_server(_myhome: str) -> bool:
    """Docker installed, no container ever created, no YAML: a server that
    waits for its first Odoo instance - nothing to recover, nothing broken.
    An unreadable Docker daemon (None) is not fresh; it is a finding."""
    if not shutil.which("docker"):
        return False
    for name in ("container2backup.yaml", "docker2update.yaml"):
        if os.path.isfile(os.path.join(_myhome, name)):
            return False
    return _any_containers() is False


def offer_noconfig_recovery(_myhome: str) -> None:
    """Offer a way out for a server with neither backup nor update config.

    migrate_legacy_csv() already names this case on its own console output
    ("this server has no configuration to run on") but, being ownerp_migrate.py
    invoked with --quiet, can only report it - --from-docker is opt-in on
    purpose and never runs unattended. This closes the loop for the operator
    sitting at the terminal, and stays out of the way everywhere else:

    - Nothing to do once either YAML exists, or once both jobs below are
      already switched off (an operator who already decided is not asked
      again on every `ups`).
    - Interactive only when stdin AND stdout are a TTY. Every existing
      non-interactive path (--dns-check, --proxy-check, --first-run,
      --reconfigure) exits before main() is ever called, so there is nothing
      further to special-case here; a piped or cron `ups` still reaches this
      function and gets the one-line, non-interactive form.
    - Every command that talks to the operator (ownerp_migrate.py
      --from-docker prints its results; ownerp_cron.py --disable prints its
      confirmation lines) runs with interactive=True, or a lean `ups` would
      swallow that output and the operator would see nothing happen.
    """
    backup_yaml = os.path.join(_myhome, "container2backup.yaml")
    update_yaml = os.path.join(_myhome, "docker2update.yaml")
    if os.path.isfile(backup_yaml) or os.path.isfile(update_yaml):
        return
    # Option 1 below reads the running containers. Without Docker this is a
    # fresh server, and offer_bootstrap() is the offer that fits it. With
    # Docker but no container at all there is nothing to rebuild from either:
    # main() names the next step (wizup) instead of this dialog (27.10.2026).
    if not shutil.which("docker") or is_fresh_server(_myhome):
        return

    active_jobs = _active_noconfig_jobs(_myhome)
    if not active_jobs or not any(active_jobs.values()):
        return

    later_hint = ("Später: docron --disable container2backup / "
                  "ownerp_migrate.py --from-docker")

    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        status("Dieser Server hat weder Backup- noch Update-Konfiguration. "
               + later_hint)
        return

    print("\nDieser Server hat weder Backup- noch Update-Konfiguration.")
    print("  1) Aus den laufenden Containern wiederherstellen (ownerp_migrate.py --from-docker)")
    print("  2) Dieser Server braucht keine Backups und keine Odoo-Updates → beide Jobs abschalten")
    print("  3) Später entscheiden")

    choice = "3"
    for _attempt in range(3):
        try:
            answer = input("Auswahl [3]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if answer in ("", "3"):
            break
        if answer in ("1", "2"):
            choice = answer
            break
        print("Bitte 1, 2 oder 3 eingeben.")
    else:
        choice = "3"

    migrate_script = os.path.join(_myhome, "ownerp_migrate.py")
    cron_script = os.path.join(_myhome, "ownerp_cron.py")

    if choice == "1":
        run_command(f"{sys.executable} {migrate_script} --from-docker",
                    interactive=True)
    elif choice == "2":
        try:
            confirm = input(
                "Backups und Build-Cache auf diesem Server abschalten? Die "
                "Zeitpläne bleiben erhalten, rückgängig mit docron --enable "
                "… [j/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            confirm = ""
            print()
        if confirm in ("j", "ja", "y", "yes"):
            run_command(f"{sys.executable} {cron_script} --disable container2backup",
                        interactive=True)
            run_command(f"{sys.executable} {cron_script} --disable odoo_build_cache",
                        interactive=True)
        else:
            status(later_hint)
    else:
        status(later_hint)


# ---------------------------------------------------------------------------
# Fresh-server offer: bootstrap.sh
# ---------------------------------------------------------------------------

BOOTSTRAP_RELATIVE = os.path.join("scripts", "bootstrap.sh")
# A declined offer is remembered here: a host that deliberately runs without
# Docker (nginx-only, a utility box) must not be asked on every ups, with a
# default that installs Docker CE on one Enter. Delete the file to be asked
# again, or run bootstrap.sh by hand.
BOOTSTRAP_DECLINED_RELATIVE = os.path.join(".config", "myodoo-docker", "bootstrap-declined")


def offer_bootstrap(_myhome: str, myodoo_docker: str) -> None:
    """Offer to run bootstrap.sh when Docker is missing - the fresh-server case.

    Our installation guide puts bootstrap.sh first (Docker CE, nginx, certbot,
    UFW, fail2ban, unattended-upgrades, python3-yaml/dotenv, curl/git, the
    UTF-8 locale) and lets it run getScripts.py at the end. The README's
    one-liner runs getScripts.py directly, and on 27.10.2026 an operator did
    exactly that on an empty Debian 13: the run recommended `--from-docker`
    on a host without Docker and listed six FAILs, and nothing named the one
    step that was actually missing. "Fresh" here means no `docker` on PATH.

    RUN_GETSCRIPTS=0 is the recursion guard: bootstrap's last step is to clone
    and run getScripts.py, and with the flag off it returns before cloning -
    which also keeps its target-user resolution out of this call. No timeout:
    a Docker install behind a slow proxy takes minutes, and the output is
    streamed (interactive=True) so the operator sees progress. The proxy
    reaches bootstrap through os.environ, restored at the start of the run.
    The run continues whatever bootstrap returns - Fish and the scripts are
    still worth installing - and the install report carries the outcome.
    """
    try:
        if shutil.which("docker"):
            return
        script = os.path.join(myodoo_docker, BOOTSTRAP_RELATIVE)
        if not os.path.isfile(script):
            return
        declined_marker = os.path.join(_myhome, BOOTSTRAP_DECLINED_RELATIVE)
        if os.path.isfile(declined_marker):
            return
        command = f"bash {script}"
        later = f"Frischer Server ohne Docker – Grundausstattung einrichten mit: {command}"
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            status(later)
            return
        print("\nDieser Server hat noch kein Docker. bootstrap.sh richtet die Grundausstattung ein:")
        print("  Docker CE (overlay2), nginx, certbot, UFW (installiert, aus), fail2ban,")
        print("  automatische Sicherheitsupdates, python3-yaml/python3-dotenv, curl/git, UTF-8-Locale.")
        answer = _prompt("Grundausstattung jetzt einrichten? (J/n): ", "j")
        if answer is None or answer.lower() in ("n", "nein", "no"):
            record_install("bootstrap", "skipped", command)
            os.makedirs(os.path.dirname(declined_marker), mode=0o700, exist_ok=True)
            with open(declined_marker, "w", encoding="utf-8") as handle:
                handle.write(f"declined {datetime.now():%d.%m.%Y %H:%M} by getScripts.py {SCRIPT_VERSION}\n")
            status(f"Später: {command}  (ups fragt nicht erneut; zum erneuten Fragen "
                   f"{declined_marker} löschen)")
            return
        result = run_command(command, interactive=True, env={"RUN_GETSCRIPTS": "0"})
        if result.returncode == 0:
            record_install("bootstrap", "installed",
                           "Docker, nginx, certbot, UFW, fail2ban, auto updates, python deps")
        else:
            record_install("bootstrap", "failed",
                           f"exit {result.returncode} – see output above; rerun: {command}")
    except KeyboardInterrupt:
        print()
        status("bootstrap-Angebot übersprungen (Ctrl-C) - ups läuft weiter")
    except Exception as e:
        logger.debug(f"Bootstrap offer skipped: {e}")


# check_id docker_storage_driver reports on: server-readiness.py's
# check_docker_storage_driver() and ownerp_mute.py's mute of the same id.
STORAGE_DRIVER_CHECK_ID = "docker_storage_driver"
STORAGE_DRIVER_MUTES_RELATIVE = os.path.join(".config", "myodoo-docker", "readiness-mutes.conf")


def _muted_check_ids(_myhome: str) -> Set[str]:
    """Every check_id muted on this host, from the file server-readiness.py's
    parse_mutes() reads: '<check_id> | <date> | <reason>', '#' comments and
    blank lines ignored. Unreadable propagates, like before: the callers treat
    it as "skip", never as "nothing muted"."""
    path = os.path.join(_myhome, STORAGE_DRIVER_MUTES_RELATIVE)
    muted: Set[str] = set()
    if not os.path.isfile(path):
        return muted
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("|", 2)
            if len(parts) == 3:
                muted.add(parts[0].strip())
    return muted


def _docker_storage_driver_muted(_myhome: str) -> bool:
    """Whether docker_storage_driver is already muted on this host."""
    return STORAGE_DRIVER_CHECK_ID in _muted_check_ids(_myhome)


# ---------------------------------------------------------------------------
# Security hardening offer: facts and gate (see offer_security_hardening)
# ---------------------------------------------------------------------------

HARDENING_ENV_RELATIVE = os.path.join(".config", "myodoo-docker", ".env")


def _hardening_env_path(_myhome: str) -> Optional[str]:
    """The .env server_hardening.py and container2backup.py will actually
    read: the central file if it exists, else the legacy <home>/.env
    (their own fallback order, e.g. load_env() in server_hardening.py) -
    never a guess of our own that could point ups at a different file than
    the one the applied hardening acts on."""
    central = os.path.join(_myhome, HARDENING_ENV_RELATIVE)
    if os.path.isfile(central):
        return central
    legacy = os.path.join(_myhome, ".env")
    return legacy if os.path.isfile(legacy) else None


def _read_env_file(path: str) -> Dict[str, str]:
    """KEY=VALUE lines of a .env, tolerant of quotes, spaces and CRLF."""
    values: Dict[str, str] = {}
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            values[key.strip()] = value
    return values


def _allowed_ips(env: Dict[str, str]) -> List[str]:
    """ALLOWED_IP_<n> values in slot order, empty slots skipped."""
    slots = []
    for key, value in env.items():
        match = re.match(r"^ALLOWED_IP_(\d+)$", key)
        if match and value.strip():
            slots.append((int(match.group(1)), value.strip()))
    return [ip for _, ip in sorted(slots)]


_ENV_ACTIVE_KEY_RE = re.compile(r"^(SSH_PORT|ALLOWED_IP_(\d+)(_COMMENT)?)=")
# Indentation or a leading "export " must not let a template key slip past
# the comment-out below - either form still activates the variable once the
# shell (or python-dotenv) reads the file.
_ENV_KEY_LINE_RE = re.compile(r"^\s*(export\s+)?[A-Za-z_][A-Za-z0-9_]*=")


UFW_RULES_DIR = "/etc/ufw"


def _port_matches(dport: str, port: int) -> bool:
    """A ufw tuple's dport ('any', '22', '22,80', '2000:3000') covers `port`."""
    if dport == "any":
        return True
    for part in dport.split(","):
        low, _, high = part.partition(":")
        if low.isdigit() and int(low) <= port <= int(high if high.isdigit() else low):
            return True
    return False


def _ufw_admin_sources(port: int, rules_dir: Optional[str] = None
                       ) -> Tuple[List[Tuple[str, str]], List[str]]:
    """Single addresses ufw already lets reach sshd, with their rule comment.

    Read from ufw's own rule files (`### tuple ###` lines, format verified
    against ufw on Debian 13): action proto dport dst sport src direction
    [comment=<hex>]. Only allow/limit rules for incoming tcp to the SSH port
    (or to every port) from one specific source count. Networks cannot go into
    ALLOWED_IP_<n> - they come back as the second list so the operator is told;
    the hardening only adds rules, so they keep working either way.
    """
    rules_dir = rules_dir or UFW_RULES_DIR
    found: List[Tuple[str, str]] = []
    networks: List[str] = []
    for name in ("user.rules", "user6.rules"):
        try:
            with open(os.path.join(rules_dir, name), "r", encoding="utf-8", errors="replace") as handle:
                lines = handle.read().splitlines()
        except OSError:
            continue
        for line in lines:
            if not line.startswith("### tuple ###"):
                continue
            fields = line.split()[3:]
            if len(fields) < 7:
                continue
            action, proto, dport, _dst, _sport, src, direction = fields[:7]
            if action not in ("allow", "limit") or not direction.startswith("in"):
                continue
            if proto not in ("tcp", "any") or not _port_matches(dport, port):
                continue
            try:
                network = ipaddress.ip_network(src, strict=False)
            except ValueError:
                continue
            if network.prefixlen == 0:
                continue  # from anywhere: nothing to name
            if network.num_addresses > 1:
                networks.append(str(network))
                continue
            comment = ""
            for extra in fields[7:]:
                if extra.startswith("comment="):
                    try:
                        comment = bytes.fromhex(extra[8:]).decode("utf-8", errors="replace")
                    except ValueError:
                        comment = ""
            address = str(network.network_address)
            if address not in (ip for ip, _ in found):
                found.append((address, comment))
    return found, sorted(set(networks))


def _env_comment(text: str) -> str:
    """A comment safe to put in a .env value: one line, no quotes or #."""
    cleaned = re.sub(r"[\"'#\\`$\r\n]", "", text).strip()
    return f'"{cleaned}"' if cleaned else ""


def _render_env(template: str, ssh_port: int, ips: List[str],
                comments: Optional[List[str]] = None) -> str:
    """The template with SSH_PORT and the admin IPs filled in.

    Every other KEY=value line is written commented out - BACKUP_PASSWORD
    foremost. scripts/.env.example ships with BACKUP_ENCRYPTION_ENABLED=true
    and a placeholder BACKUP_PASSWORD, and container2backup.py's
    get_encryption_settings() reads this file first: an ups-created .env that
    activated it verbatim would encrypt every backup with a password that is
    sitting in public GitHub history. Only the hardening keys this offer
    actually manages - SSH_PORT, ALLOWED_IP_<n>(_COMMENT) - come out active;
    everything else documents itself, commented, for an operator to enable
    by hand.

    Every ALLOWED_IP_<n> slot not given here is blanked, comments included: a
    template example address left in place would be an open SSH port for it.
    `comments` (same order as `ips`, e.g. from the ufw rules) fill the
    matching ALLOWED_IP_<n>_COMMENT.
    """
    comments = [_env_comment(c) for c in (comments or [])]

    def comment_for(slot: int) -> str:
        return comments[slot - 1] if slot <= len(comments) else ""

    lines, seen = [], set()
    for line in template.splitlines():
        match = _ENV_ACTIVE_KEY_RE.match(line)
        if not match:
            lines.append(f"# {line}" if _ENV_KEY_LINE_RE.match(line) else line)
            continue
        key = match.group(1)
        seen.add(key)
        if key == "SSH_PORT":
            lines.append(f"SSH_PORT={ssh_port}")
        elif match.group(3):
            slot = int(match.group(2))
            lines.append(f"{key}={comment_for(slot) if slot <= len(ips) else ''}")
        else:
            slot = int(match.group(2))
            lines.append(f"{key}={ips[slot - 1] if slot <= len(ips) else ''}")
    if "SSH_PORT" not in seen:
        lines.append(f"SSH_PORT={ssh_port}")
    for slot, ip in enumerate(ips, 1):
        if f"ALLOWED_IP_{slot}" not in seen:
            lines.append(f"ALLOWED_IP_{slot}={ip}")
        if comment_for(slot) and f"ALLOWED_IP_{slot}_COMMENT" not in seen:
            lines.append(f"ALLOWED_IP_{slot}_COMMENT={comment_for(slot)}")
    return "\n".join(lines) + "\n"


def _write_env(path: str, text: str) -> bool:
    """Create the .env (0600, directory 0700) atomically; never overwrite one."""
    if os.path.exists(path):
        return False
    directory = os.path.dirname(path)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    os.chmod(directory, 0o700)
    tmp = f"{path}.tmp-{os.getpid()}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    if os.path.exists(path):
        os.unlink(tmp)
        return False
    os.replace(tmp, path)
    return True


def _peer_host(peer: str) -> str:
    """'192.0.2.1:5000', '[2001:db8::1]:5000', '[::ffff:192.0.2.1]:5000' -> the address."""
    peer = peer.strip()
    if peer.startswith("["):
        host = peer[1:peer.index("]")]
    else:
        host = peer.rsplit(":", 1)[0]
    return host[7:] if host.lower().startswith("::ffff:") else host


def _ssh_listen_ports() -> List[int]:
    """The ports sshd is configured to listen on (`sshd -T`); [] when unknown."""
    try:
        result = subprocess.run(["sshd", "-T"], capture_output=True, text=True, timeout=10)
    except Exception:
        return []
    ports = []
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == "port" and parts[1].isdigit():
            ports.append(int(parts[1]))
    return ports


def _ssh_peers(ports: List[int]) -> Optional[List[str]]:
    """Source addresses of every established connection to sshd.

    Read from the socket table, not from SSH_CONNECTION: sudo strips that, and
    the session that runs `ups` is not the only one that must survive.
    """
    hosts = set()
    for port in ports:
        try:
            result = subprocess.run(["ss", "-tnH", "state", "established",
                                     f"( sport = :{port} )"],
                                    capture_output=True, text=True, timeout=10)
        except Exception:
            return None
        if result.returncode != 0:
            return None
        for line in result.stdout.splitlines():
            columns = line.split()
            # Some ss versions print State as leading column (ESTAB ...), others don't (-H omits it).
            if columns and not columns[0].isdigit():
                columns = columns[1:]
            if len(columns) >= 4:
                hosts.add(_peer_host(columns[3]))
    return sorted(hosts)


def _any_containers() -> Optional[bool]:
    """Whether ANY container exists on this host, running or stopped.

    `docker ps -q` (running only) used to gate the restart: a container
    stopped on purpose still carries --restart=always and comes back on the
    next daemon restart, undoing the operator's own stop. `-a` is the only
    question that matters here - not whether something is running right now,
    but whether restarting the daemon would touch anything at all.
    """
    if not shutil.which("docker"):
        return None
    try:
        result = subprocess.run(["docker", "ps", "-aq"], capture_output=True,
                                text=True, timeout=20)
    except Exception:
        return None
    if result.returncode != 0:
        return None
    return any(line.strip() for line in result.stdout.splitlines())


def _is_port_change(env: Dict[str, str], listen_ports: List[int]) -> bool:
    # Not "SSH_PORT not in listen_ports": a host mid-transition (sshd still on
    # 22 while also listening on the new 16667, SSH_PORT already 16667) used
    # to pass this gate - the ssh module then rewrites every "Port" line to
    # 16667 alone and UFW opens only 16667, locking out anyone still on 22.
    # The only safe state is sshd listening on SSH_PORT and nothing else.
    port = env.get("SSH_PORT", "").strip()
    return port.isdigit() and bool(listen_ports) and set(listen_ports) != {int(port)}


def _lockout_blockers(env: Dict[str, str], listen_ports: List[int],
                      peers: Optional[List[str]]) -> List[str]:
    """Why ufw/fail2ban/ssh must not be touched now; [] means it is safe.

    A port change is no longer a blocker: server_hardening.py carries it as
    a transition (both ports open until a login over the new one is seen),
    and ssh.socket is switched off by that transition. What remains is what
    no automation may decide: an .env without admin addresses, a state that
    cannot be read, and a live session from an address the firewall would
    cut off.
    """
    blockers = []
    ips = _allowed_ips(env)
    if not ips:
        blockers.append("keine ALLOWED_IP_<n> in der .env – UFW würde SSH für niemanden öffnen")
    port = env.get("SSH_PORT", "").strip()
    if not port.isdigit():
        blockers.append("SSH_PORT fehlt in der .env")
    elif not listen_ports:
        blockers.append("sshd-Port nicht lesbar (sshd -T)")
    if peers is None:
        blockers.append("aktive SSH-Verbindungen nicht lesbar (ss)")
    else:
        outside = [peer for peer in peers if peer not in ips]
        if outside:
            blockers.append(f"aktive SSH-Verbindung(en) von {', '.join(outside)} – nicht in "
                            f"der Allowlist; in die .env aufnehmen oder die Sitzung beenden")
    return blockers


def _print_storage_driver_maintenance_steps(driver: str) -> None:
    """The manual switch-over an operator runs by hand. Nothing here is
    executed automatically - see ensure_storage_driver_pin() and
    report_storage_driver() in scripts/bootstrap.sh for where these steps
    come from, and docs/usage/01-provisioning.md for the numbers behind them.
    """
    print(f"\nAktueller Storage-Driver: '{driver}'. Wartungsfenster für den Wechsel auf overlay2:")
    # Never suggest writing the file from scratch: on proxy-only hosts
    # daemon.json carries the proxy and the DNS servers, and a copied
    # one-liner that overwrites it takes both away at the next restart.
    print("  1) Den Schlüssel \"storage-driver\" in /etc/docker/daemon.json ergänzen.")
    print("     Vorhandene Einstellungen (Proxy, DNS, Logs) bleiben erhalten:")
    print("       test -f /etc/docker/daemon.json; and cp -a /etc/docker/daemon.json /etc/docker/daemon.json.bak")
    print("""       python3 -c 'import json, os; p = "/etc/docker/daemon.json"; d = json.load(open(p)) if os.path.exists(p) else {}; d["storage-driver"] = "overlay2"; open(p, "w").write(json.dumps(d, indent=2) + "\\n")'""")
    print("       cat /etc/docker/daemon.json")
    print("  2) sudo systemctl restart docker")
    print("  3) sudo reboot")
    print("     (sonst bleiben verwaiste Mounts des alten Stores bis zum nächsten Neustart aktiv)")
    print("  4) Nach dem Reboot: doup")
    print("     Bestehende Images sind nach der Umstellung nicht mehr sichtbar, bis")
    print("     sie neu gebaut wurden - doup erledigt das. Volumes bleiben erhalten,")
    print("     alle Container starten während des Fensters neu.\n")


def offer_storage_driver_mute(_myhome: str) -> None:
    """Ask once whether a non-overlay2 Docker storage driver is deliberate.

    check_docker_storage_driver() in server-readiness.py reports this as a
    permanent WARN - correct on a host that builds Odoo images, pure noise on
    one that never does (a developers' terminal server, a box nobody wants to
    restart just to switch drivers). Mirrors offer_noconfig_recovery() above:
    silent unless every gate holds, one question per interactive run, and
    every branch that changes something on the host prints what happened.

    Silent - no prompt, no output at all - unless ALL of these hold:
    - docker is installed
    - `docker info` returns a driver, within a bounded timeout, that is
      neither overlay2 nor empty
    - ~/ownerp_mute.py exists
    - docker_storage_driver is not already muted on this host
    - stdin AND stdout are both a TTY (a cron or piped `ups` gets nothing
      extra here - the readiness report already carries the warning)

    Any failure along the way - docker missing, `docker info` erroring or
    timing out, the mutes file being unreadable, anything else - is treated
    as "skip", never as a reason to break `ups`.
    """
    try:
        import shutil
        if not shutil.which("docker"):
            return

        try:
            result = subprocess.run(
                ["docker", "info", "--format", "{{.Driver}}"],
                capture_output=True, text=True, timeout=20,
            )
        except Exception as e:
            logger.debug(f"docker info failed for storage-driver offer: {e}")
            return
        if result.returncode != 0:
            return
        output = result.stdout.strip()
        driver = output.splitlines()[-1].strip() if output else ""
        if not driver or driver == "overlay2":
            return

        mute_script = os.path.join(_myhome, "ownerp_mute.py")
        if not os.path.isfile(mute_script):
            return

        if _docker_storage_driver_muted(_myhome):
            return

        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            return

        later_hint = (
            f'Später: ownerp_mute.py {STORAGE_DRIVER_CHECK_ID} --reason "..." zum '
            f"dauerhaften Stummschalten, oder die Wartungsschritte für die "
            f"Umstellung auf overlay2 anzeigen lassen (ups fragt beim nächsten Mal erneut)"
        )

        print(f"\nDocker läuft mit dem Storage-Driver '{driver}' statt overlay2.")
        print("Folge: langsamere Builds, und der Build-Cache übersteht das Aufräumen nach doup nicht.")
        print("Umstellen bedeutet ein Wartungsfenster: Docker-Neustart (alle Container starten neu) und Neubau der Images.")
        print("  1) Umstellen – Schritte für das Wartungsfenster anzeigen (Warnung bleibt, bis umgestellt ist)")
        print("  2) So lassen – Warnung dauerhaft stummschalten")
        print("  3) Später entscheiden")

        choice = "3"
        for _attempt in range(3):
            try:
                answer = input("Auswahl [3]: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if answer in ("", "3"):
                break
            if answer in ("1", "2"):
                choice = answer
                break
            print("Bitte 1, 2 oder 3 eingeben.")
        else:
            choice = "3"

        if choice == "1":
            _print_storage_driver_maintenance_steps(driver)
        elif choice == "2":
            try:
                confirm = input(
                    "Warnung für den Storage-Driver auf diesem Server dauerhaft "
                    "stummschalten? Rückgängig mit: ownerp_mute.py --unmute "
                    "docker_storage_driver [j/N]: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                confirm = ""
                print()
            if confirm in ("j", "ja", "y", "yes"):
                today = datetime.now().strftime("%d.%m.%Y")
                reason = f"Storage-Driver {driver} bewusst beibehalten (ups, {today})"
                command = (f"{shlex.quote(sys.executable)} {shlex.quote(mute_script)} "
                          f"{STORAGE_DRIVER_CHECK_ID} --reason {shlex.quote(reason)}")
                run_command(command, shell=True, interactive=True)
            else:
                status(later_hint)
        else:
            status(later_hint)
    except Exception as e:
        logger.debug(f"Storage-driver mute offer skipped: {e}")
        return


# ---------------------------------------------------------------------------
# Security hardening offer
# ---------------------------------------------------------------------------

HARDENING_AUDIT_TIMEOUT = 120
HARDENING_CHECK_TITLES = {
    "hardening_firewall": "Firewall (UFW)",
    "hardening_fail2ban": "fail2ban",
    "hardening_ssh": "SSH",
    "hardening_kernel": "Kernel-Parameter und -Module",
    "hardening_docker": "Docker-Daemon",
    "hardening_updates": "Automatische Sicherheitsupdates",
    "hardening_integrity": "auditd / AIDE",
}


def _hardening_audit(script: str) -> Optional[dict]:
    """The JSON audit of server_hardening.py, or None on any failure."""
    try:
        result = subprocess.run([sys.executable, script, "--json"], capture_output=True,
                                text=True, timeout=HARDENING_AUDIT_TIMEOUT)
        data = json.loads(result.stdout)
    except Exception as e:
        logger.debug(f"Hardening audit unavailable: {e}")
        return None
    return data if isinstance(data, dict) else None


def _prompt(text: str, default: str = "") -> Optional[str]:
    """input() with a default; None on EOF/Ctrl-C."""
    try:
        answer = input(text).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None
    return answer or default


def parse_admin_addresses(text: str) -> Tuple[List[str], List[str]]:
    """Split a typed list of admin addresses into (accepted, rejected).

    Commas and whitespace separate; every entry must be a single address
    (`ipaddress.ip_address`) - ALLOWED_IP_<n> takes no networks. IPv4-mapped
    IPv6 (`::ffff:192.0.2.1`, what `ss` shows for an IPv4 peer on a dual-stack
    sshd) is reduced to the IPv4 address. Duplicates collapse, order kept.
    """
    accepted: List[str] = []
    rejected: List[str] = []
    for entry in re.split(r"[,\s]+", text.strip()):
        if not entry:
            continue
        try:
            address = ipaddress.ip_address(entry)
        except ValueError:
            rejected.append(entry)
            continue
        mapped = getattr(address, "ipv4_mapped", None)
        value = str(mapped) if mapped is not None else str(address)
        if value not in accepted:
            accepted.append(value)
    return accepted, rejected


def render_minimal_env(ssh_port: int, ips: List[str], template_path: str) -> str:
    """A .env with only the hardening keys, for a first run before the clone.

    The README path runs the first-run dialogue before the repository exists,
    so scripts/.env.example is not there to render. Every other key stays
    documented in the template this header points at; only SSH_PORT and
    ALLOWED_IP_<n> come out active, for the same reason _render_env()
    comments everything else out.
    """
    lines = [
        f"# Hardening access - written by getScripts.py {SCRIPT_VERSION} on {datetime.now():%d.%m.%Y}",
        "# Every other key (backup encryption, ...) is documented in the template:",
        f"#   {template_path}",
        "# Copy the lines you need from there. This file is read by",
        "# server_hardening.py and container2backup.py; keep it root-only (0600).",
        f"SSH_PORT={ssh_port}",
    ]
    lines += [f"ALLOWED_IP_{slot}={ip}" for slot, ip in enumerate(ips, 1)]
    return "\n".join(lines) + "\n"


def _read_env_access(path: str) -> Tuple[Optional[str], List[str]]:
    """SSH_PORT and the non-empty ALLOWED_IP_<n> values of an existing .env."""
    port: Optional[str] = None
    ips: List[str] = []
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                match = _ENV_ACTIVE_KEY_RE.match(line)
                if not match:
                    continue
                key, value = match.group(1), line.split("=", 1)[1].strip()
                if key == "SSH_PORT":
                    port = value or None
                elif not match.group(3) and value:
                    ips.append(value)
    except OSError:
        pass
    return port, ips


def configure_ssh_access(home: str) -> bool:
    """Third block of the first-run dialogue: SSH port and admin addresses.

    Asked, not derived - the derived-values offer in offer_security_hardening()
    confirmed port 22 and the current session's address with a default "J",
    which is a confirmation, not a question (27.10.2026). Writes the .env right
    here so the hardening offer later in the same run finds it. Returns True
    when a .env was written. Never overwrites: an existing file is shown with
    the edit command. The port is only recorded, never changed - the lockout
    gate of the hardening refuses UFW/SSH until sshd listens on it.
    """
    env_path = os.path.join(home, HARDENING_ENV_RELATIVE)
    template_path = os.path.join(home, "myodoo-docker", "scripts", ".env.example")
    print("\n" + "=" * 60)
    print("SSH-Zugang für die Härtung")
    print("=" * 60)
    if os.path.isfile(env_path):
        port, ips = _read_env_access(env_path)
        print(f"\n.env vorhanden: SSH_PORT={port or '?'}, ALLOWED_IP: "
              f"{', '.join(ips) if ips else '-'} – ändern mit: mcedit {env_path}")
        return False
    later = (f"Später: ups fragt beim nächsten Mal nach den Werten, oder: "
             f"cp {template_path} {env_path}; and mcedit {env_path}")
    print("\nDie Firewall lässt SSH später nur von diesen Adressen auf diesem Port zu.")
    print("Die Härtung am Ende der Installation stellt den Port um und fragt vorher einmal.\n")

    answer = _prompt("Admin-Adressen und Port jetzt festlegen? (J/n): ", "j")
    if answer is None or answer.lower() in ("n", "nein", "no"):
        print(later)
        return False

    listen = _ssh_listen_ports()
    live_port = listen[0] if listen else None
    default_port = live_port or 22
    port: Optional[int] = None
    for _attempt in range(2):
        raw = _prompt(f"SSH-Port [{default_port}]: ", str(default_port))
        if raw is None:
            print(later)
            return False
        if raw.isdigit() and 1 <= int(raw) <= 65535:
            port = int(raw)
            break
        print(f"'{raw}' ist kein gültiger Port (1-65535).")
    if port is None:
        print(later)
        return False

    peers = _ssh_peers(listen) if listen else None
    suggestion = ", ".join(peers or [])
    hint = f" [{suggestion}]" if suggestion else ""
    ips: List[str] = []
    for _attempt in range(3):
        raw = _prompt(f"Admin-IPs, kommagetrennt{hint}: ", suggestion)
        if raw is None:
            print(later)
            return False
        accepted, rejected = parse_admin_addresses(raw)
        if rejected:
            for entry in rejected:
                print(f"'{entry}' ist keine einzelne IP-Adresse (ALLOWED_IP erlaubt "
                      "nur einzelne Adressen, keine Netze).")
            continue
        ips = accepted
        break
    else:
        print(later)
        return False
    if not ips:
        print("Ohne Admin-IP keine .env – UFW würde SSH für niemanden öffnen")
        print(later)
        return False

    if os.path.isfile(template_path):
        with open(template_path, "r", encoding="utf-8") as handle:
            text = _render_env(handle.read(), port, ips)
    else:
        text = render_minimal_env(port, ips, template_path)
    if not _write_env(env_path, text):
        print(f"{env_path} existiert bereits – nichts überschrieben")
        return False
    print(f".env angelegt: {env_path} (nur für root lesbar)")
    if live_port is not None and port != live_port:
        print(f"sshd lauscht derzeit auf {live_port}. Die Härtung am Ende lässt sshd zusätzlich "
              f"auf {port} lauschen; {live_port} schließt sich nach deiner ersten Anmeldung über {port}.")
    return True


def _offer_env_creation(_myhome: str, env_path: str) -> bool:
    """Create the missing .env from the repository template.

    Derived first: SSH_PORT from `sshd -T`, ALLOWED_IP_<n> (with comments)
    from the ufw rules that already admit someone to sshd, plus the addresses
    connected right now. Shown once, confirmed once; "h" falls back to typing
    the values by hand, with the same suggestions."""
    template_path = os.path.join(_myhome, "myodoo-docker", "scripts", ".env.example")
    if not os.path.isfile(template_path):
        status(f"Keine .env und keine Vorlage ({template_path}) – bitte ups erneut ausführen")
        return False
    listen = _ssh_listen_ports()
    peers = _ssh_peers(listen) if listen else None
    later = f"Später: cp {template_path} {env_path}; and mcedit {env_path}"
    print(f"\nDie Härtung braucht {env_path} (SSH-Port und Admin-IPs) – die Datei fehlt.")

    # What this server already says: the port from sshd, the admins from the
    # ufw rules, plus whoever is connected right now. One confirmation instead
    # of typing each address again.
    derived: List[Tuple[str, str]] = []
    networks: List[str] = []
    if listen:
        ufw_sources, networks = _ufw_admin_sources(listen[0])
        derived = [(ip, comment) for ip, comment in ufw_sources]
        for peer in peers or []:
            if peer not in (ip for ip, _ in derived):
                derived.append((peer, ""))
    if derived:
        ufw_ips = {ip for ip, _ in ufw_sources}
        print("\nAus den bestehenden Einstellungen abgeleitet:")
        print(f"  SSH_PORT={listen[0]}  (sshd -T)")
        for slot, (ip, comment) in enumerate(derived, 1):
            origin = "UFW" if ip in ufw_ips else "aktuelle SSH-Sitzung"
            print(f"  ALLOWED_IP_{slot}={ip}  ({origin}{': ' + comment if comment else ''})")
        if networks:
            print(f"  Nicht übernommen (Netze, ALLOWED_IP erlaubt nur einzelne Adressen; "
                  f"die UFW-Regeln bleiben bestehen): {', '.join(networks)}")
        answer = _prompt("Mit diesen Werten anlegen? [J/n/h = von Hand]: ", "j")
        if answer is None or answer.lower() in ("n", "nein", "no"):
            status(later)
            return False
        if answer.lower() not in ("h", "hand"):
            with open(template_path, "r", encoding="utf-8") as handle:
                text = _render_env(handle.read(), listen[0], [ip for ip, _ in derived],
                                   [comment for _, comment in derived])
            if not _write_env(env_path, text):
                status(f"{env_path} existiert bereits – nichts überschrieben")
                return False
            status(f".env angelegt: {env_path} (nur für root lesbar)")
            return True
    else:
        create = _prompt("Jetzt anlegen? [J/n]: ", "j")
        if create is None or create.lower() not in ("j", "ja", "y", "yes"):
            status(later)
            return False
    port = _prompt(f"SSH_PORT [{listen[0] if listen else 22}]: ",
                   str(listen[0] if listen else 22))
    if port is None or not port.isdigit() or not 1 <= int(port) <= 65535:
        status("Ungültiger Port – keine .env angelegt")
        return False
    ips: List[str] = []
    while True:
        suggestion = peers[0] if (not ips and peers) else ""
        hint = f" [{suggestion}]" if suggestion else ""
        ip = _prompt(f"ALLOWED_IP_{len(ips) + 1}{hint} (leer = fertig): ", suggestion)
        # None is Ctrl-C/EOF (_prompt's own signal) - cancel outright, keep no
        # partial IP list. "" is the normal "leer = fertig" done-signal and
        # must stay distinct from it.
        if ip is None:
            status("Abgebrochen – keine .env angelegt")
            return False
        if not ip:
            break
        try:
            ipaddress.ip_address(ip)
        except ValueError:
            print(f"'{ip}' ist keine IP-Adresse.")
            continue
        ips.append(ip)
    if not ips:
        status("Ohne Admin-IP keine .env – UFW würde SSH für niemanden öffnen")
        return False
    with open(template_path, "r", encoding="utf-8") as handle:
        text = _render_env(handle.read(), int(port), ips)
    if not _write_env(env_path, text):
        status(f"{env_path} existiert bereits – nichts überschrieben")
        return False
    status(f".env angelegt: {env_path} (nur für root lesbar)")
    return True


def _hardening_command(script: str, modules: List[str]) -> str:
    # auto_updates always without the nightly reboot: hardening_config.yaml
    # ships auto_reboot: true (03:30) against a 02:00 backup window. Whoever
    # wants the reboot runs the module by hand (the "Später" line says how).
    flags = " --no-reboot" if "auto_updates" in modules else ""
    return (f"{shlex.quote(sys.executable)} {shlex.quote(script)} "
            f"--apply -f{flags} -m {' '.join(shlex.quote(m) for m in modules)}")


def _transition_command(script: str, action: str) -> str:
    return f"{shlex.quote(sys.executable)} {shlex.quote(script)} --ssh-transition {action}"


SSH_TRANSITION_RELATIVE = os.path.join(".config", "myodoo-docker", "ssh-transition")
# Modules whose apply touches the SSH path and therefore passes the gate.
SSH_COUPLED_MODULES = ("ufw", "fail2ban", "ssh")
_MODULE_CLAUSES = {
    "ufw": "Firewall an",
    "fail2ban": "fail2ban",
    "ssh": "SSH-Einstellungen nach Vorgabe",
    "auto_updates": "automatische Sicherheitsupdates (ohne nächtlichen Neustart)",
    "docker": "Docker-Daemon-Einstellungen",
    "sysctl": "Kernel-Parameter",
    "sysctl_persist": None,
    "kernel_modules": None,
    "auditd": "auditd",
    "aide": "AIDE",
}


def _hardening_question(pending: List[dict], env: Dict[str, str], listen: List[int]) -> str:
    """The one text the operator reads before saying j: what deviates, what
    applying means, and what to keep in mind. Pure, so a test can read it."""
    titles = [HARDENING_CHECK_TITLES.get(a["check_id"], a["check_id"]) for a in pending]
    modules = [m for area in pending for m in area["modules"]]
    verb = "weicht" if len(titles) == 1 else "weichen"
    lines = [f"Sicherheits-Härtung: {', '.join(titles)} {verb} ab.", ""]
    port = env.get("SSH_PORT", "").strip()
    ips = _allowed_ips(env)
    port_change = _is_port_change(env, listen)
    clauses = []
    if port_change:
        old = ", ".join(str(p) for p in listen if str(p) != port) or "?"
        clauses.append(f"SSH-Port {port} statt {old}")
    if ips and any(m in ("ufw", "ssh") for m in modules):
        clauses.append(f"Zugriff nur von {', '.join(ips)}")
    for module in modules:
        clause = _MODULE_CLAUSES.get(module, module)
        if clause and clause not in clauses:
            clauses.append(clause)
    lines.append(f"Anwenden heißt: {'; '.join(clauses)}.")
    if not port_change:
        lines.append("Diese Sitzung offen lassen.")
        return "\n".join(lines)
    # A port change happens in three steps; one sentence read as if the new
    # port took over at once (field report 29.10.2026), so it gets a box.
    old = ", ".join(str(p) for p in listen if str(p) != port) or "?"
    lines.append("")
    lines.append(_box("SSH-Portwechsel in drei Schritten", [
        f"1. Bis jetzt:  SSH nur über Port {old} - diese Sitzung.",
        f"2. Nach j:     Port {port} kommt dazu, Port {old} bleibt offen.",
        "               Diese Sitzung offen lassen.",
        f"3. Danach:     neu anmelden über Port {port}, dort ups.",
        f"               Erst dieser ups schließt Port {old}.",
        "",
        "Hat der Anbieter eine eigene Firewall davor",
        f"(z. B. Hetzner Cloud Firewall), muss Port {port} dort offen sein.",
    ]))
    return "\n".join(lines)


def _box(title: str, rows: List[str]) -> str:
    """Frame rows for a terminal; ASCII when stdout cannot carry the box
    characters (C locale on an old server)."""
    try:
        "┌─┐│└┘".encode(sys.stdout.encoding or "ascii")
        tl, hz, tr, vt, bl, br = "┌", "─", "┐", "│", "└", "┘"
    except (LookupError, UnicodeEncodeError):
        tl, hz, tr, vt, bl, br = "+", "-", "+", "|", "+", "+"
    width = max([len(title) + 2] + [len(r) for r in rows])
    out = [f"{tl}{hz} {title} {hz * (width - len(title) - 1)}{tr}"]
    out += [f"{vt} {r.ljust(width)} {vt}" for r in rows]
    out.append(f"{bl}{hz * (width + 2)}{br}")
    return "\n".join(out)


def pending_ssh_transition(_myhome: str) -> Optional[Tuple[str, str]]:
    """(old, new) while a port change waits for its first login, else None.
    The marker holds "old new" and is removed when finish closes the port."""
    try:
        with open(os.path.join(_myhome, SSH_TRANSITION_RELATIVE), encoding="utf-8") as handle:
            parts = handle.read().split()
    except OSError:
        return None
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        return parts[0], parts[1]
    return None


def finish_ssh_transition(_myhome: str) -> None:
    """Close the old SSH port once a login over the new one has been seen.

    server_hardening.py --ssh-transition finish decides and prints one line
    (closed | pending | none | conflict); this only turns it into a report
    line. Runs on every start, terminal or not: it only closes what the
    operator opened with the hardening question.
    """
    marker = os.path.join(_myhome, SSH_TRANSITION_RELATIVE)
    script = os.path.join(_myhome, "server_hardening.py")
    if not (os.path.isfile(marker) and os.path.isfile(script)):
        return
    result = run_command(_transition_command(script, "finish"), shell=True, capture_output=True)
    # run_command() captures without text=True - stdout is bytes.
    out = getattr(result, "stdout", "") or ""
    if isinstance(out, bytes):
        out = out.decode("utf-8", errors="replace")
    line = (out.strip().splitlines() or [""])[0]
    match = re.match(r"^(closed|pending)\s+(\d+)\s*->\s*(\d+)", line)
    if getattr(result, "returncode", 1) == 0 and match and match.group(1) == "closed":
        record_install("ssh port", "updated",
                       f"{match.group(2)} geschlossen, sshd lauscht auf {match.group(3)}")
    elif getattr(result, "returncode", 1) == 0 and match:
        record_install("ssh port", "ok",
                       f"Portwechsel läuft – anmelden über {match.group(3)}, dann ups")
    elif line == "none":
        return
    else:
        record_install("ssh port", "failed",
                       f"{line or 'keine Ausgabe'} – prüfen: {_transition_command(script, 'status')}")


def _apply_hardening(_myhome: str, script: str, pending: List[dict],
                     port_change: bool) -> None:
    """A pending port change goes first and through the transition (which
    applies ufw, fail2ban and ssh with both ports open); otherwise harmless
    modules, then ufw/fail2ban/ssh, then Docker, and AIDE last so its
    database records the finished state."""
    modules = [m for area in pending for m in area["modules"]]
    titles = [HARDENING_CHECK_TITLES.get(a["check_id"], a["check_id"]) for a in pending]
    coupled = [m for m in modules if m in SSH_COUPLED_MODULES]
    if port_change and coupled:
        result = run_command(_transition_command(script, "begin"), shell=True, interactive=True)
        if getattr(result, "returncode", 1) != 0:
            record_install("hardening", "failed",
                           "Portwechsel nicht begonnen (Grund oben) – ups fragt beim "
                           "nächsten Mal erneut")
            return
        coupled = []
    harmless = [m for m in modules
                if m not in SSH_COUPLED_MODULES and m not in ("docker", "aide")]
    if harmless:
        run_command(_hardening_command(script, harmless), shell=True, interactive=True)
    if coupled:
        run_command(_hardening_command(script, coupled), shell=True, interactive=True)
    if "docker" in modules:
        result = run_command(_hardening_command(script, ["docker"]), shell=True, interactive=True)
        applied = getattr(result, "returncode", None) == 0
        if not applied:
            status("Docker-Härtung fehlgeschlagen – kein Neustart")
        elif _any_containers() is False:
            run_command("systemctl restart docker", shell=True, interactive=True)
        else:
            status("daemon.json geschrieben. Docker-Neustart im Wartungsfenster: "
                   "systemctl restart docker (startet alle Container neu)")
    if "aide" in modules:
        run_command(_hardening_command(script, ["aide"]), shell=True, interactive=True)
    record_install("hardening", "installed", ", ".join(titles))


def offer_security_hardening(_myhome: str) -> None:
    """Ask once per interactive run to close the hardening gaps readiness reports.

    Silent unless stdin and stdout are a terminal, ~/server_hardening.py
    exists, its --json audit ran, and at least one area is off and not muted.
    A missing .env is offered first - unless a legacy <home>/.env already
    exists, which server_hardening.py and container2backup.py fall back to
    themselves; creating a central one then would shadow it (and whatever
    real BACKUP_PASSWORD it holds) instead of replacing it. Any failure is
    "skip", never a broken ups - Ctrl-C included.
    """
    try:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            return
        script = os.path.join(_myhome, "server_hardening.py")
        if not os.path.isfile(script):
            return
        status("Prüfe Sicherheits-Härtung …")
        audit = _hardening_audit(script)
        if audit is None:
            return
        muted = _muted_check_ids(_myhome)
        env_path = os.path.join(_myhome, HARDENING_ENV_RELATIVE)
        legacy_env_path = os.path.join(_myhome, ".env")
        offered = False
        if not os.path.isfile(env_path) and "hardening_env" not in muted:
            if os.path.isfile(legacy_env_path):
                status(f"Verwende die bestehende .env: {legacy_env_path}")
            else:
                # Without a template the offer only says so; the hint below
                # is then still the one that tells the operator what to do.
                offered = os.path.isfile(os.path.join(
                    _myhome, "myodoo-docker", "scripts", ".env.example"))
                if _offer_env_creation(_myhome, env_path):
                    audit = _hardening_audit(script) or audit
        if audit.get("error"):
            # A raw validation error ("ssh.port invalid: ''") is what
            # server_hardening.py sees with no SSH_PORT to substitute -
            # correct, but meaningless to an operator who never got asked to
            # create the .env at all (creation declined, or hardening_env
            # muted). Name the real cause instead.
            if offered and not os.path.isfile(env_path):
                pass  # the offer just printed how to create it later
            elif not (os.path.isfile(env_path) or os.path.isfile(legacy_env_path)):
                template = os.path.join(_myhome, "myodoo-docker", "scripts", ".env.example")
                status(f"Härtung braucht {env_path} (SSH-Port und Admin-IPs) – "
                      f"anlegen mit: cp {template} {env_path}; and mcedit {env_path}")
            else:
                status(f"Härtungs-Audit nicht möglich: {audit['error']}")
            return
        pending = [area for area in audit.get("areas", [])
                   if area.get("status") != "ok" and area.get("check_id") not in muted]
        if not pending:
            return

        env_path = _hardening_env_path(_myhome)
        env = _read_env_file(env_path) if env_path else {}
        listen = _ssh_listen_ports()
        # Only a pending (not muted) SSH area may move the port: whoever
        # muted hardening_ssh wants sshd left alone. With the port still
        # differing, ufw/fail2ban would then follow SSH_PORT while sshd sits
        # on the old port - UFW would close the only door. So they wait.
        port_diff = _is_port_change(env, listen)
        ssh_pending = any("ssh" in a["modules"] for a in pending)
        port_change = port_diff and ssh_pending
        coupled = [a for a in pending if set(a["modules"]) & set(SSH_COUPLED_MODULES)]
        if coupled:
            blockers = _lockout_blockers(env, listen, _ssh_peers(listen) if listen else None)
            if port_diff and not ssh_pending:
                blockers.insert(0, f"SSH_PORT={env.get('SSH_PORT', '').strip()} weicht vom "
                                   f"sshd-Port ab, der SSH-Bereich ist stummgeschaltet – Mute "
                                   f"aufheben oder SSH_PORT anpassen")
            if blockers:
                # Firewall/SSH wait; the rest can still be offered.
                names = ", ".join(HARDENING_CHECK_TITLES.get(a["check_id"], a["check_id"])
                                  for a in coupled)
                status(f"{names} warten: {blockers[0]}")
                pending = [a for a in pending if a not in coupled]
                port_change = False
                if not pending:
                    return

        print("\n" + _hardening_question(pending, env, listen))
        choice = _prompt("Härtung jetzt anwenden? (j/N): ", "n")
        if choice is not None and choice.lower() in ("j", "ja", "y", "yes"):
            _apply_hardening(_myhome, script, pending, port_change)
        else:
            status("Später: ups fragt beim nächsten Mal erneut · Details: chk · Befehle: "
                   f"python3 {script} --help · Bereich stummschalten: "
                   f"python3 {os.path.join(_myhome, 'ownerp_mute.py')} <id> · "
                   f"Nächtlicher Neustart bei Updates: python3 {script} --apply -m auto_updates")
    except KeyboardInterrupt:
        print()
        status("Härtungs-Angebot übersprungen (Ctrl-C) - ups läuft weiter")
    except Exception as e:
        logger.debug(f"Security hardening offer skipped: {e}")


def print_cron_overview(_myhome: str) -> None:
    """Show the maintenance cron schedule and when each job last ran.

    The jobs an ownERP server depends on — backup, cert renewal, DNS guard —
    were invisible unless somebody opened /etc/cron.d/myodoo-maintenance. A job
    that was never installed, or switched off months ago, looked exactly like a
    job running nightly, so `ups` now says which it is.

    Read-only and non-interactive by design: `ups` also runs unattended, from
    scripts and from cron, where there is nothing to prompt on. Editing lives in
    the console (`konsole`) and in `ownerp_cron.py` itself.
    """
    script = os.path.join(_myhome, "ownerp_cron.py")
    if not os.path.exists(script):
        logger.debug("ownerp_cron.py not present - skipping cron overview")
        return

    try:
        # Streamed, not captured: the colour handling belongs to ownerp_cron.py,
        # and a missing cron file is its message to deliver, not ours.
        subprocess.run([sys.executable, script, "--brief"], timeout=60)
    except Exception as e:
        logger.warning(f"Cron overview could not be generated: {e}")

# uv builds that cannot self-update (pip wheel, brew, apt, ...) refuse with
# exit code 2 but the message text differs per build - match all known ones.
# Binary location is NOT a reliable indicator: `pip install --user uv` puts a
# non-standalone binary at ~/.local/bin, the standalone installer's path.
UV_NO_SELF_UPDATE_PATTERNS = (
    "self-update is only available",   # pip/wheel build
    "cannot update itself",            # homebrew build
)


def update_uv_via_self_update() -> None:
    """Update uv via `uv self update`, skipping quietly when the installed
    build does not support self-update (only the standalone installer
    binaries do - package manager installs are updated by the package
    manager itself)."""
    logger.info("Updating uv to latest version...")
    try:
        result = subprocess.run(
            ["uv", "self", "update"],
            capture_output=True, text=True, timeout=180
        )
        output = f"{result.stdout}\n{result.stderr}".lower()
        if result.returncode == 0:
            logger.info("uv is up to date")
        elif any(p in output for p in UV_NO_SELF_UPDATE_PATTERNS):
            logger.info("uv build does not support self-update (package manager install) - skipping")
        else:
            logger.warning(f"uv self update failed (exit {result.returncode}): {result.stderr.strip()}")
    except Exception as e:
        logger.warning(f"Failed to update uv: {e}")


MAINTENANCE_CRON_PATH = "/etc/cron.d/myodoo-maintenance"


def ensure_maintenance_cron(_myhome: str) -> None:
    """Install the maintenance cron once, instead of telling the operator to.

    Until 27.10.2026 the readiness report of the very first run said "run
    setup-maintenance-cron.sh first" - a second command for the script that
    had just installed everything else. Runs only on a host with Docker (the
    jobs need it) and only when the file is missing: re-running the setup
    script would reset edits made through docron.
    """
    if not shutil.which("docker") or os.path.exists(MAINTENANCE_CRON_PATH):
        return
    script = os.path.join(_myhome, "setup-maintenance-cron.sh")
    if not os.path.isfile(script):
        return
    result = run_command(f"bash {shlex.quote(script)}", shell=True, capture_output=True)
    if getattr(result, "returncode", 1) == 0:
        record_install("maintenance cron", "installed", MAINTENANCE_CRON_PATH)
        # The setup script neutralises legacy root-crontab lines as part of the
        # install; its output is captured here, so report what it did.
        _record_legacy_cron_moves(getattr(result, "stdout", None))
    else:
        record_install("maintenance cron", "failed",
                       f"exit {getattr(result, 'returncode', '?')} - rerun: bash {script}")


def _record_legacy_cron_moves(output) -> None:
    """Turn the lines setup-maintenance-cron.sh prints into one report entry.

    The script prints `moved <script>: <line>` per neutralised root-crontab
    line and `backup <path>` once. Nothing moved prints nothing, and then
    nothing is recorded: a clean server must not be told so on every ups.
    """
    if isinstance(output, bytes):
        output = output.decode("utf-8", errors="replace")
    moved = []
    backup = ""
    for line in (output or "").splitlines():
        if line.startswith("moved "):
            moved.append(line[len("moved "):].split(":", 1)[0])
        elif line.startswith("backup "):
            backup = line[len("backup "):].strip()
    if moved:
        record_install("cron (legacy root crontab)", "updated",
                       f"{len(moved)} legacy line(s) moved to cron.d: "
                       f"{', '.join(sorted(set(moved)))} (backup: {backup})")


def neutralise_legacy_root_crontab(_myhome: str) -> None:
    """Comment out root-crontab lines that duplicate the managed cron.d jobs.

    Runs on EVERY ups, unlike ensure_maintenance_cron(): on 09.11.2026 a server
    whose cron.d file had existed for days still carried the pre-2026 crontab
    lines, every backup ran twice at the same second and failed, and the disk
    filled while the readiness report showed the FAIL to nobody. The work is
    done by setup-maintenance-cron.sh --neutralise-legacy, the one place that
    knows the job list and the marker: it saves the crontab first, comments
    lines out (never deletes), leaves unrelated lines and other users alone, and
    prints nothing when there is nothing to do. Stray files in /etc/cron.d are
    not touched - that is the readiness FAIL's job.
    """
    if not os.path.exists(MAINTENANCE_CRON_PATH) or not shutil.which("crontab"):
        return
    script = os.path.join(_myhome, "setup-maintenance-cron.sh")
    if not os.path.isfile(script):
        return
    result = run_command(f"bash {shlex.quote(script)} --neutralise-legacy",
                         shell=True, capture_output=True)
    if getattr(result, "returncode", 1) != 0:
        record_install("cron (legacy root crontab)", "failed",
                       f"could not neutralise - see: crontab -l; rerun: bash {script} --neutralise-legacy")
        return
    _record_legacy_cron_moves(getattr(result, "stdout", None))


# The backup lines the cron template shipped until 19.11.2026: a full backup
# at 02:00 and again at 14:00. The second full run doubled the disk use for
# the filestore, and on 19.11.2026 five full archives of one customer left the
# free-space reserve no room. The migration recognises the old template by its
# comment, so a 14:00 line an operator later set back to a full run is not
# rewritten again on the next ups.
OLD_BACKUP_COMMENT = ("# Backup twice daily (02:00 + 14:00) — RPO ~12h. "
                      "Requires /root/container2backup.yaml.")
NEW_BACKUP_COMMENT = (
    "# Backup: full (databases + filestores) at 02:00, databases only at 14:00 —\n"
    "# RPO ~12h for the data, ~24h for attachments. A second full run a day doubled\n"
    "# the disk use for the filestore, which changes little between the two runs.\n"
    "# Requires /root/container2backup.yaml.")
_NOON_FULL_BACKUP_RE = re.compile(
    r"^(?P<prefix>(?:#OWNERP-DISABLED# )?0 14 +\* \* \* root )"
    r"(?P<script>\S*/container2backup\.py)"
    r"(?P<rest> </dev/null >> /var/log/container2backup\.log 2>&1)$")
CRON_BACKUP_DIR = "/var/backups/myodoo-docker"


def migrate_backup_schedule_text(text: str) -> Optional[str]:
    """The cron file with the 14:00 backup switched to --sql-only, or None.

    None means: leave the file alone - it does not carry the old template
    comment, or its 14:00 line is not the untouched old default (a changed
    schedule, extra options, already --sql-only). A parked line keeps its
    #OWNERP-DISABLED# marker and stays parked.
    """
    lines = text.split("\n")
    if OLD_BACKUP_COMMENT not in lines:
        return None
    hits = [i for i, line in enumerate(lines) if _NOON_FULL_BACKUP_RE.match(line)]
    if len(hits) != 1:
        return None
    match = _NOON_FULL_BACKUP_RE.match(lines[hits[0]])
    lines[hits[0]] = (f"{match.group('prefix')}{match.group('script')} --sql-only"
                      f"{match.group('rest')}")
    index = lines.index(OLD_BACKUP_COMMENT)
    lines[index:index + 1] = NEW_BACKUP_COMMENT.split("\n")
    return "\n".join(lines)


def migrate_backup_schedule(cron_path: str = MAINTENANCE_CRON_PATH,
                            backup_dir: str = CRON_BACKUP_DIR) -> None:
    """Switch the 14:00 backup of an existing server to databases only.

    Runs on EVERY ups: setup-maintenance-cron.sh installs the cron file only
    once, so a changed template never reaches the servers that already have
    it. Only the untouched old default is rewritten (see
    migrate_backup_schedule_text()); anything an operator changed stays.
    Backup first (outside /etc/cron.d, where a copy would run as a second
    schedule), then a temp file next to the target, mode 0644 before the
    rename - cron silently ignores a group-writable file.
    """
    try:
        with open(cron_path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return
    new_text = migrate_backup_schedule_text(text)
    if new_text is None:
        return
    temp = ""
    try:
        os.makedirs(backup_dir, mode=0o700, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = os.path.join(backup_dir, f"{os.path.basename(cron_path)}.{stamp}")
        shutil.copy2(cron_path, backup)
        temp = f"{cron_path}.tmp_{os.getpid()}"
        with open(temp, "w", encoding="utf-8") as handle:
            handle.write(new_text)
        os.chmod(temp, 0o644)
        os.replace(temp, cron_path)
    except OSError as e:
        if temp and os.path.exists(temp):
            os.unlink(temp)
        record_install("backup schedule", "failed",
                       f"could not switch the 14:00 backup to --sql-only: {e}")
        return
    record_install("backup schedule", "updated",
                   "14:00 backup now databases only (--sql-only), full backup "
                   f"stays at 02:00 (backup: {backup})")


def run_install_packages(package_info: Dict[str, Any]) -> None:
    """install_packages() as a step that cannot take the rest of the run down.

    Since the offers (migration, no-config, hardening) and the reports moved
    behind the package step (27.10.2026), one apt hiccup there would have
    skipped all of them and the install report with them - the review of the
    change found exactly that. A failed package step is a line in the report;
    the offers handle a missing PyYAML themselves.
    """
    try:
        install_packages(package_info)
    except Exception as e:
        logger.error(f"Package installation failed: {e}")
        record_install("packages", "failed", f"{e} - see ~/getscripts.log; rerun ups")


def install_packages(package_info: Dict[str, Any]) -> None:
    """Install all required packages."""
    # A phase marker, not a detail: in lean mode apt/uv output no longer
    # reaches the screen, and this is the longest silence of the run.
    status("Installing and updating tools and packages...")

    # Install required system packages for Python virtual environments
    if not is_package_installed("python3-venv"):
        logger.info("Installing python3-venv...")
        install_system_package("python3-venv")

    # 1. Ensure uv is installed and up to date
    if not is_uv_installed():
        if not install_uv():
            logger.warning("uv installation failed, skipping uv tool installations")

    # 2. Update uv to latest version
    if is_uv_installed():
        update_uv_via_self_update()

        # 3. Upgrade all existing uv tools
        logger.info("Upgrading all existing uv tools...")
        try:
            run_command("uv tool upgrade --all")
        except Exception as e:
            logger.warning(f"Failed to upgrade uv tools: {e}")

    # 4. Install or update all uv tools declared in packages.txt.
    # Called unconditionally on purpose: the function guards on is_uv_installed()
    # itself and records a visible "failed — uv not available" entry rather than
    # being silently skipped when uv is missing.
    for package, version in package_info.get("uv_tools", {}).items():
        install_or_update_uv_tool(package, version)

    # 5. Migrate from pipx if still present (AFTER uv tools are installed)
    migrate_from_pipx()

    # 6. Warm the console's uv cache, so its first start does not wait on the
    # network at the moment an operator wants to look at something.
    warm_console_cache()
    
    # Collect all packages for parallel version checking
    all_packages = []
    for package in package_info["pip"]:
        all_packages.append((package, "pypi"))
    
    # Check versions in parallel
    logger.info("Checking package versions...")
    version_info = check_versions_parallel(all_packages)
    
    # Upgrade pip packages based on version check
    for package in package_info["pip"]:
        info = version_info.get(package, {})
        if "error" not in info:
            upgrade_pip_package(package)
    
    # Install specific tools
    install_or_update_zstd()
    install_or_update_bat()
    install_or_update_7zip()
    
    # Install system packages
    for package in package_info["system"]:
        if "==" in package:
            name, version = package.split("==")
            if name == "zoxide":
                install_zoxide_if_needed(version)
            elif name == "fastfetch":
                install_fastfetch_if_needed()
            else:
                install_system_package(name, version)
        else:
            # Handle special packages without version
            if package == "zoxide":
                install_zoxide_if_needed()
            elif package == "fastfetch":
                install_fastfetch_if_needed()
            else:
                install_system_package(package)
    
    # Install additional tools
    install_or_update_ctop()
    install_or_update_mcedit()

# =============================================================================
# RESTRICTED MODE (New in v9.27.0)
#
# For a customer who will not run this script as root or through sudo. Such a
# user only wants to keep Debian current and work in Fish: no server tools, no
# hardening, no proxy, no DNS - those stay with root. The script therefore
# installs nothing system-wide. It names the Debian packages the
# administrator has to install - from the Debian archive only, never from a
# third-party repository - and sets up what an ordinary user may set up in
# their own home: the repository checkout, the Fish and Starship configuration,
# fastfetch's config and, with his own password, his login shell.
#
# Debian 13 ships Fish 4.0; the full run installs 4.5+ from the Fish project's
# repository, which is exactly what this mode must not do. 4.0 is enough for
# the configuration delivered here. Debian 12 has Fish 3.6 and no backport of
# 4.x, so it is refused with that reason rather than half set up.
# =============================================================================

# Written on the first restricted run; later runs of the same user (and `ups`)
# go straight into the restricted mode instead of asking again.
RESTRICTED_MARKER = os.path.expanduser("~/.getscripts_restricted")

# Oldest Fish major version the delivered configuration is written for.
RESTRICTED_MIN_FISH_MAJOR = 4

# (Debian package, how to tell it is there). Only packages from the Debian
# archive. python3 is not listed: whoever reads this output already runs it.
RESTRICTED_REQUIRED_PACKAGES = (
    ("fish", "fish"),
    ("git", "git"),
    ("ca-certificates", "/etc/ssl/certs/ca-certificates.crt"),
)
# Optional, each one only improves the shell; all three are in Debian 13.
RESTRICTED_OPTIONAL_PACKAGES = (
    ("starship", "starship", "Prompt mit Git-Status"),
    ("zoxide", "zoxide", "schneller Verzeichniswechsel mit z"),
    ("fastfetch", "fastfetch", "Systemübersicht beim Anmelden"),
)


def _restricted_package_present(probe: str) -> bool:
    """A probe is either an absolute file path or a command name."""
    if probe.startswith("/"):
        return os.path.exists(probe)
    return shutil.which(probe) is not None


def restricted_missing_packages() -> Tuple[List[str], List[Tuple[str, str]]]:
    """(missing required packages, missing optional (package, purpose))."""
    required = [pkg for pkg, probe in RESTRICTED_REQUIRED_PACKAGES
                if not _restricted_package_present(probe)]
    optional = [(pkg, purpose) for pkg, probe, purpose in RESTRICTED_OPTIONAL_PACKAGES
                if not _restricted_package_present(probe)]
    return required, optional


def _debian_major_version() -> Optional[int]:
    """Debian's major version from /etc/os-release, None when not Debian or
    unknown (testing/sid carry no VERSION_ID)."""
    os_id, version_id = get_os_info()
    if os_id != "debian":
        return None
    try:
        return int(version_id.split(".")[0])
    except (ValueError, IndexError):
        return None


def restricted_admin_commands(required: List[str], optional: List[Tuple[str, str]]) -> List[str]:
    """The lines the administrator runs as root. One package list per line,
    so a missing optional package can never make the required install fail."""
    lines = ["apt-get update", "apt-get upgrade"]
    if required:
        lines.append("apt-get install " + " ".join(required))
    if optional:
        lines.append("apt-get install " + " ".join(pkg for pkg, _ in optional))
    return lines


def print_restricted_package_advice(required: List[str], optional: List[Tuple[str, str]]) -> None:
    """Tell the user what his administrator has to install. Silent when
    nothing is missing - a notice on every run trains people to skip it."""
    if not required and not optional:
        return
    print()
    if required:
        print("Diese Debian-Pakete fehlen und werden benötigt:")
        for pkg in required:
            print(f"  - {pkg}")
    if optional:
        print("Empfohlen, aber nicht nötig:")
        for pkg, purpose in optional:
            print(f"  - {pkg:<10} {purpose}")
    print()
    print("Bitte den Administrator, als root auszuführen")
    print("(nur Pakete aus dem Debian-Archiv, keine fremden Quellen):")
    print()
    for line in restricted_admin_commands(required, optional):
        print(f"  {line}")
    print()


def _fish_major(version: Optional[str]) -> Optional[int]:
    try:
        return int((version or "").split(".")[0])
    except ValueError:
        return None


def choose_restricted_mode(explicit: bool) -> bool:
    """Decide whether this run is a restricted one.

    Root and passwordless sudo run the full setup; --restricted is then
    ignored with a note, because a run that could install everything should
    not quietly do less. Without either, the user is asked once (the answer
    is remembered in RESTRICTED_MARKER); a run that cannot ask stops with the
    two ways forward instead of guessing.
    """
    if os.geteuid() == 0 or is_root_or_has_sudo():
        if explicit:
            print("Hinweis: --restricted ignoriert - dieser Lauf hat root-Rechte "
                  "und richtet den Server vollständig ein.")
        return False

    if explicit or os.path.exists(RESTRICTED_MARKER):
        return True

    print()
    print("Dieses Skript läuft ohne root-Rechte und ohne sudo.")
    print("Die vollständige Einrichtung (Pakete, Server-Werkzeuge, Härtung, Proxy,")
    print("DNS) ist so nicht möglich.")
    print()
    print("Im eingeschränkten Modus wird nur Ihre eigene Umgebung eingerichtet:")
    print("Fish-Konfiguration, Prompt und Systemübersicht. Welche Debian-Pakete")
    print("der Administrator dafür installieren muss, wird Ihnen angezeigt.")
    print()

    if not sys.stdin.isatty():
        print("Kein Terminal für die Rückfrage. Entweder")
        print("  python3 ~/getScripts.py --restricted   (eingeschränkter Modus)")
        print("oder als root / mit sudo ausführen       (vollständige Einrichtung)")
        sys.exit(1)

    try:
        answer = input("Im eingeschränkten Modus fortfahren? (J/n): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)
    if answer in ("", "j", "ja", "y", "yes"):
        return True
    print("Abgebrochen. Vollständige Einrichtung: als root oder mit sudo ausführen.")
    sys.exit(0)


def _offer_restricted_shell_change() -> None:
    """Offer Fish as login shell. chsh on one's own account asks for one's own
    password - no root needed, as long as Fish is listed in /etc/shells
    (Debian's fish package registers itself there)."""
    if "fish" in os.environ.get("SHELL", ""):
        return
    fish_path = shutil.which("fish")
    if not fish_path:
        return
    try:
        with open("/etc/shells", encoding="utf-8") as handle:
            registered = fish_path in handle.read().split()
    except OSError:
        registered = False
    if not registered:
        print(f"Fish ({fish_path}) steht nicht in /etc/shells - der Administrator")
        print(f"trägt es ein mit: echo {fish_path} >> /etc/shells")
        return
    if not sys.stdin.isatty():
        print(f"Fish als Login-Shell setzen: chsh -s {fish_path}")
        return
    try:
        answer = input("Fish als Login-Shell setzen? (J/n): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return
    if answer not in ("", "j", "ja", "y", "yes"):
        print(f"Später möglich mit: chsh -s {fish_path}")
        return
    # interactive: chsh asks for the user's password on the terminal.
    result = run_command(f"chsh -s {fish_path}", interactive=True)
    if result.returncode == 0:
        print("Login-Shell ist jetzt Fish - wirksam ab der nächsten Anmeldung.")
    else:
        print(f"chsh ist fehlgeschlagen. Von Hand: chsh -s {fish_path}")


# ── Restricted mode, second tier: a user in the `docker` group (v9.28.0) ──────
#
# Membership of `docker` lets a user drive the Docker daemon, and whoever can
# start a container can mount the host's whole filesystem into it - the group
# is root in all but name. The restricted mode therefore never asks for it; it
# only says what the group would add and what it means. When the user already
# has it, the Odoo tools that need nothing beyond Docker and their own home are
# delivered: doup, dobk, the configuration editors and read-only views.
# Everything that writes system files stays with root: docron (/etc/cron.d),
# nginx, hardening, the build cache in /opt/odoo-build-cache.

RESTRICTED_DOCKER_SCRIPTS = (
    "update_docker_odoo.py",   # doup
    "container2backup.py",     # dobk
    "ownerp_validate.py",      # doval, and the write check of the wizard
    "ownerp_wizard.py",        # wiz / wizup / wizbk
    "ownerp_state.py",         # dostat
    "ownerp_sizing.py",        # dosize, imported by doup
    "ownerp_pg_update.py",     # pgup
    "ownerp_migrate.py",       # --from-docker: YAMLs from the running containers
    "docker_table.py",         # dps / dpsall / dpi
)
# (Debian package, probe). "py:<module>" probes a Python module.
RESTRICTED_DOCKER_PACKAGES = (
    ("mc", "mcedit"),                 # edup / edbk
    ("python3-yaml", "py:yaml"),      # every YAML-reading tool
    ("python3-dotenv", "py:dotenv"),  # container2backup.py (.env credentials)
    ("7zip", "7zz"),                  # dobk: default archive format
    ("zstd", "zstd"),                 # dobk: .tar.zst / streaming
    ("gnupg", "gpg"),                 # dobk: encrypted archives
)
RESTRICTED_DOCKER_HINT_LINE = "docker-group-hint-shown"
RESTRICTED_OPTIONAL_HINT_LINE = "optional-packages-hint-shown"


def _restricted_probe(probe: str) -> bool:
    if probe.startswith("py:"):
        import importlib.util
        return importlib.util.find_spec(probe[3:]) is not None
    return _restricted_package_present(probe)


def restricted_docker_state() -> str:
    """'active' (Docker usable now), 'pending' (in the group, not in this
    session), 'none' (not in the group) or 'absent' (no Docker on the host)."""
    if not shutil.which("docker"):
        return "absent"
    try:
        if subprocess.run(["docker", "info"], capture_output=True, timeout=15).returncode == 0:
            return "active"
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        import grp
        import pwd
        user = pwd.getpwuid(os.getuid()).pw_name
        if user in grp.getgrnam("docker").gr_mem:
            return "pending"
    except (KeyError, ImportError):
        pass
    return "none"


def _restricted_marker_has(line: str) -> bool:
    try:
        with open(RESTRICTED_MARKER, encoding="utf-8") as handle:
            return line in handle.read().split("\n")
    except OSError:
        return False


def _restricted_marker_add(line: str) -> None:
    try:
        with open(RESTRICTED_MARKER, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError as e:
        logger.warning(f"Could not write {RESTRICTED_MARKER}: {e}")


def restricted_docker_tier(home: str, myodoo_docker: str, state: str) -> List[str]:
    """Deliver the Docker-group tools or explain the group. Returns the
    lines for the summary."""
    user = os.environ.get("USER") or os.path.basename(home)
    if state == "pending":
        print("Sie sind in der Gruppe docker, aber nicht in dieser Sitzung.")
        print("Neu anmelden, dann ups - danach kommen doup, dobk und die Editoren dazu.")
        return []
    if state == "none":
        # Once: it is a standing option, not news, and a line repeated on
        # every ups is a line nobody reads when it finally matters.
        if not _restricted_marker_has(RESTRICTED_DOCKER_HINT_LINE):
            print("Odoo-Werkzeuge (doup, dobk, edup, edbk) brauchen die Gruppe docker.")
            print(f"Der Administrator nimmt Sie auf mit: usermod -aG docker {user}")
            print("Achtung: Die Gruppe docker ist gleichbedeutend mit root - wer Docker")
            print("steuert, kann einen Container mit dem ganzen Dateisystem des Hosts starten.")
            print()
            _restricted_marker_add(RESTRICTED_DOCKER_HINT_LINE)
        return []
    if state != "active":
        return []

    missing = [pkg for pkg, probe in RESTRICTED_DOCKER_PACKAGES if not _restricted_probe(probe)]
    if missing:
        print("Für die Odoo-Werkzeuge fehlen diese Debian-Pakete. Der Administrator")
        print("installiert sie als root mit:")
        print()
        print("  apt-get install " + " ".join(missing))
        print()

    delivered = []
    for script in RESTRICTED_DOCKER_SCRIPTS:
        source = os.path.join(myodoo_docker, "scripts", script)
        target = os.path.join(home, script)
        if not os.path.exists(source):
            continue
        try:
            shutil.copyfile(source, target)
            _ensure_executable(target)
            delivered.append(script)
        except OSError as e:
            logger.warning(f"Could not deliver {script}: {e}")

    notes = []
    if not os.path.exists(os.path.join(home, "docker2update.yaml")) or \
            not os.path.exists(os.path.join(home, "container2backup.yaml")):
        notes.append("Konfiguration aus den laufenden Containern: python3 ~/ownerp_migrate.py --from-docker")
    backup_root = "/opt/backups"
    if not (os.path.isdir(backup_root) and os.access(backup_root, os.W_OK)):
        notes.append(f"dobk schreibt nach {backup_root}; der Administrator gibt es frei mit: "
                     f"install -d -o {user} {backup_root}")
    for note in notes:
        print(note)
    if notes:
        print()
    if not delivered:
        return []
    return ["Odoo-Werkzeuge (Gruppe docker): doup, dobk, edup, edbk, dostat, doval, wiz, dps"]


def run_restricted_mode() -> int:
    """The whole restricted run; returns the exit code."""
    print_header()
    print("  Eingeschränkter Modus: keine root-Rechte, nur die eigene Umgebung\n")

    debian_major = _debian_major_version()
    if debian_major is None and get_os_info()[0] != "debian":
        print("Der eingeschränkte Modus ist für Debian gedacht; die Paketnamen")
        print("unten gelten nur dort.")
    if debian_major is not None and debian_major < 13:
        print(f"Debian {debian_major} bringt Fish 3.x mit, und die Debian-Backports")
        print("enthalten kein Fish 4. Der eingeschränkte Modus braucht Debian 13")
        print("oder neuer. Alternativ richtet root den Server vollständig ein.")
        return 1

    # Created once, never rewritten: later lines record which one-time hints
    # were already shown (see _restricted_marker_add()).
    if not os.path.exists(RESTRICTED_MARKER):
        _restricted_marker_add(f"Restricted mode chosen on {datetime.now().isoformat()}")

    required, optional = restricted_missing_packages()
    # Recommended packages are named once; a missing required one every run.
    if optional and not required:
        if _restricted_marker_has(RESTRICTED_OPTIONAL_HINT_LINE):
            optional = []
        else:
            _restricted_marker_add(RESTRICTED_OPTIONAL_HINT_LINE)
    print_restricted_package_advice(required, optional)
    if required:
        print("Danach dieses Skript erneut starten.")
        return 1

    _, fish_version = is_fish_installed()
    fish_major = _fish_major(fish_version)
    if fish_major is not None and fish_major < RESTRICTED_MIN_FISH_MAJOR:
        print(f"Fish {fish_version} ist zu alt; die Konfiguration braucht Fish "
              f"{RESTRICTED_MIN_FISH_MAJOR}.0 oder neuer (Debian 13).")
        return 1

    # The same repository update as the full run. Comes after the package
    # check because it needs git, and a newer getScripts.py restarts here.
    ensure_proxy_environment()
    self_update_and_reexec()

    home = os.path.expanduser("~")
    myodoo_docker = os.path.join(home, "myodoo-docker")
    try:
        update_repository(myodoo_docker, SERVER_BRANCH)
    except Exception as e:
        logger.error(f"Repository konnte nicht geholt werden: {e}")
        print("Netzwerk prüfen (Zugriff auf github.com über HTTPS) und erneut starten.")
        return 1
    finally:
        os.chdir(home)

    done = []
    if sccs_manages(home, "fish_config"):
        done.append("Fish-Konfiguration: von SCCS verwaltet, übersprungen")
    elif copy_fish_configuration(home, myodoo_docker):
        done.append(f"Fish-Konfiguration (Fish {fish_version})")
    else:
        print("Fish-Konfiguration konnte nicht kopiert werden - Details in ~/getscripts.log")
    if is_starship_installed()[0]:
        if sccs_manages(home, "starship_config"):
            done.append("Starship-Prompt: von SCCS verwaltet, übersprungen")
        elif copy_starship_configuration(home, myodoo_docker):
            done.append("Starship-Prompt")
    if is_fastfetch_installed()[0]:
        config_directory = os.path.join(home, ".config", "fastfetch")
        ensure_directory_exists(config_directory)
        deploy_fastfetch_config(
            os.path.join(myodoo_docker, "scripts", "fastfetch", "config.jsonc"),
            os.path.join(config_directory, "config.jsonc"))
        done.append("fastfetch-Konfiguration")

    done += restricted_docker_tier(home, myodoo_docker, restricted_docker_state())

    print()
    for item in done:
        print(f"  ✓ {item}")
    print()
    _offer_restricted_shell_change()
    print()
    print("Nicht eingerichtet (braucht root): docron, nginx, Härtung, Proxy, DNS.")
    print("Aktualisieren: ups   ·   Fish sofort starten: fish")
    return 0


def main() -> None:
    """Main function to execute the script."""
    original_dir = os.getcwd()

    if requests is None:
        logger.error("Python-Modul 'requests' fehlt. Installieren mit: apt-get install python3-requests")
        sys.exit(1)

    try:
        # Must run before any network call this script makes (pip/uv/apt/
        # curl/git/requests): sudo's env_reset can have stripped the proxy
        # variables before we even got here (see docstring).
        ensure_proxy_environment()

        # If the myodoo-docker repository already carries a newer getScripts.py
        # than the one running right now, pull it in, replace this script with
        # it and restart immediately - otherwise the rest of THIS run keeps
        # executing the old code already loaded into the interpreter, and the
        # new one only takes effect on the NEXT `ups`. Must come before the
        # environment setup below and everything after it (pip/uv/apt/tool
        # installation, Fish/Starship setup, ...), none of which should run
        # twice for one `ups`. Does nothing on a fresh install (no repository
        # yet) or when GETSCRIPTS_REEXECED=1 (this process IS the restart).
        self_update_and_reexec()

        # Setup environment
        _myhome, local_bin = setup_environment()

        # First, upgrade pip if needed
        upgrade_pip()

        # Note: DNS configuration is handled in first-run setup
        # For explicit DNS optimization, use: ./getScripts.py --dns-check

        global_server_version = SERVER_BRANCH
        myodoo_docker = os.path.join(_myhome, "myodoo-docker")

        # Update or clone repository
        try:
            update_repository(myodoo_docker, global_server_version)
        except Exception as e:
            logger.error(f"Failed to update or clone repository: {e}")
            logger.error(f"Please check network connectivity and permissions")
            sys.exit(1)

        # A server without Docker is a fresh server: offer bootstrap.sh first.
        # It installs the base packages and the locale the steps below rely on.
        offer_bootstrap(_myhome, myodoo_docker)

        # curl before anything that downloads (Fish key, Starship, uv): a
        # minimal image ships without it, and every step then fails one after
        # another with "curl: not found" in the log.
        ensure_base_packages()

        # =====================================================================
        # FISH SHELL SETUP (New in v7.0.0)
        # =====================================================================
        logger.info("=" * 60)
        status("Setting up Fish shell environment...")
        logger.info("=" * 60)

        # Install Fish shell 4.0+ from official repository
        # Returns (is_available, is_fresh_install)
        fish_installed, fish_is_fresh_install = install_fish_if_needed()

        # Install Starship prompt
        starship_installed = install_starship_if_needed()

        # Install Fisher plugin manager (if Fish is available)
        if fish_installed:
            install_fisher_if_needed()

        # Copy Fish configuration (always update to get latest changes),
        # unless SCCS owns it in a personal (non-root) home.
        if fish_installed:
            if sccs_manages(_myhome, "fish_config"):
                record_install("fish config", "skipped", SCCS_SKIP_DETAIL)
            else:
                copy_fish_configuration(_myhome, myodoo_docker)

        # Copy Starship configuration (always update to get latest changes)
        if starship_installed:
            if sccs_manages(_myhome, "starship_config"):
                record_install("starship config", "skipped", SCCS_SKIP_DETAIL)
            else:
                copy_starship_configuration(_myhome, myodoo_docker)

        # Log ZSH detection (Fish is now the only supported shell)
        zsh_installed, _ = is_zsh_installed()
        if zsh_installed:
            logger.info("ZSH detected — Fish is now the primary shell, ZSH configuration skipped")

        # Copy scripts (without update_docker_myodoo.py - deprecated)
        copy_scripts(_myhome, myodoo_docker)

        # Withdraw what this project no longer delivers. Runs on every pass,
        # unlike cleanup_legacy_files() below, which only fires on a fresh
        # Fish installation - a retired script would otherwise outlive its
        # replacement on every server that already had Fish.
        remove_retired_scripts(_myhome)

        # Give the image's odoo UID a name on the host (see ODOO_HOST_UID).
        ensure_odoo_host_user()

        # Correct the DNSSEC line earlier versions wrote (see RESOLVED_DNSSEC).
        ensure_resolved_dnssec_off()

        # Copy fastfetch config
        config_directory = os.path.join(_myhome, ".config", "fastfetch")
        ensure_directory_exists(config_directory)
        source_fastfetch = os.path.join(myodoo_docker, "scripts", "fastfetch", "config.jsonc")
        target_fastfetch = os.path.join(config_directory, "config.jsonc")
        deploy_fastfetch_config(source_fastfetch, target_fastfetch)

        os.chdir(_myhome)

        # Clean up old packages
        if is_pip_package_installed("nginx-set-conf-equitania"):
            logger.info("Removing nginx-set-conf-equitania...")
            uninstall_pip_package("nginx-set-conf-equitania")

        if is_pip_package_installed("odoo-fast-report-mapper-equitania"):
            logger.info("Removing odoo-fast-report-mapper-equitania...")
            uninstall_pip_package("odoo-fast-report-mapper-equitania")

        # Read package versions from packages.txt
        package_info = read_package_versions(os.path.join(myodoo_docker, "packages.txt"))

        # Install all packages
        run_install_packages(package_info)

        # nginx from nginx.org: repair a source a release upgrade switched off
        # and install a newer package (see ensure_nginx_current()).
        ensure_nginx_current()

        # A pending SSH port transition ends here once a login over the new
        # port exists - before the audit below, which then sees the final state.
        finish_ssh_transition(_myhome)

        # The maintenance schedule, once, on a host with Docker. Before the
        # offers below so the cron overview and readiness see it in place.
        ensure_maintenance_cron(_myhome)

        # Legacy lines in root's crontab would run every managed job twice.
        neutralise_legacy_root_crontab(_myhome)

        # Old default: two full backups a day. Now 14:00 is databases only.
        migrate_backup_schedule()

        # Everything below needs something install_packages() delivers: PyYAML
        # for the migration and the validators, python3-dotenv for the hardening
        # audit, mc for the hints the offers print. Until 27.10.2026 these ran
        # first, and on a fresh host the audit reported `ssh.port invalid: ''`
        # for a .env it had just been handed.
        # Convert leftover CSV configurations to YAML. Must run AFTER
        # copy_scripts (which delivers ownerp_migrate.py) and BEFORE the legacy
        # cleanup below, which is where the CSVs used to be destroyed.
        migrate_legacy_csv(_myhome)

        # Offer a way out when that left the server with no configuration at
        # all. Must run AFTER migrate_legacy_csv (which delivers the verdict)
        # and does not depend on cleanup_legacy_files below.
        offer_noconfig_recovery(_myhome)

        # Same one-question-per-run pattern, for a host that deliberately
        # keeps a non-overlay2 Docker storage driver. Independent of the
        # no-config offer above - both can fire in the same run.
        offer_storage_driver_mute(_myhome)

        # The hardening that bootstrap deliberately leaves off. Runs before the
        # readiness report so the report shows the state after the choice.
        offer_security_hardening(_myhome)

        # Clean up legacy files ONLY on fresh Fish installation
        # This prevents running cleanup on every script execution
        if fish_is_fresh_install:
            logger.info("Fresh Fish installation detected - cleaning up legacy files...")
            cleanup_legacy_files(_myhome, myodoo_docker)

            # Clean up misplaced log file from earlier versions
            misplaced_log = "/etc/apt/sources.list.d/getscripts.log"
            if os.path.exists(misplaced_log):
                logger.info(f"Removing misplaced log file: {misplaced_log}")
                run_command(f"rm -f {misplaced_log}")
        elif fish_installed:
            logger.info("Fish already installed - skipping legacy cleanup")
        else:
            logger.warning("Fish is not installed - skipping legacy cleanup")

        # =====================================================================
        # SHELL SETUP COMPLETION
        # =====================================================================
        logger.info("Setting up shell environment...")
        try:
            if local_bin not in os.environ.get("PATH", ""):
                os.environ["PATH"] = f"{local_bin}:{os.environ.get('PATH', '')}"

            # zoxide is initialized per-shell via fish/conf.d/20-tools.fish on every
            # interactive start; no throwaway `fish -c` priming needed here (it would
            # persist nothing and only emit fish's cd.fish redirect warning).
        except Exception as e:
            logger.error(f"Error setting up shell environment: {e}")

        # Offer to set Fish as the default shell whenever it isn't already.
        # NOT gated on fresh-install: a prior partial run (e.g. aborted mid-setup)
        # can leave Fish installed without ever prompting, so the user would never
        # be asked again. prompt_shell_change() itself skips when Fish is already
        # the default. Require an interactive TTY so non-interactive/CI runs that
        # cannot answer input() do not break.
        if fish_installed and sys.stdin.isatty():
            prompt_shell_change(_myhome)
        elif fish_installed and not fish_is_fresh_install:
            logger.info("Fish is installed. Run this script in an interactive "
                        "terminal to set Fish as your default shell, or run: chsh -s (which fish)")

        # Return to original directory
        try:
            os.chdir(original_dir)
        except FileNotFoundError:
            os.chdir(_myhome)

        # Visible install summary (surfaces failures that only hit the logger).
        print_install_report()

        # Maintenance schedule: what runs when, and when it last ran.
        print_cron_overview(_myhome)

        # Server readiness: what is installed vs. what this server still needs.
        print_readiness_report(_myhome)

        # A host that waits for its first instance gets the next step named,
        # not a list of findings about files no instance has written yet.
        if is_fresh_server(_myhome):
            status("")
            status("Noch keine Odoo-Instanz. Nächster Schritt: wizup")

        status("")
        status("=" * 60)
        status("Script completed successfully!")
        status("=" * 60)

        # The run that opened a port change ends with the one thing left to
        # do, last on screen - the new login also starts the new login shell.
        transition = pending_ssh_transition(_myhome)
        if transition:
            old, new = transition
            status("")
            status(_box("Jetzt neu anmelden", [
                f"Neue SSH-Sitzung über Port {new} öffnen:",
                f"    ssh -p {new} <benutzer>@<server>",
                f"Dort ups ausführen - erst das schließt Port {old}.",
                "Diese Sitzung erst schließen, wenn die neue steht.",
            ]))
        if fish_installed:
            logger.info("Fish shell is now configured. Start it with: fish")
            logger.info("Or log out and back in if you changed your default shell.")
        logger.info("")

    except Exception as e:
        logger.error(f"An error occurred in main: {str(e)}")
        try:
            os.getcwd()
        except FileNotFoundError:
            os.chdir(os.path.expanduser("~"))
        sys.exit(1)

# =============================================================================
# FIRST-RUN AND PROXY CONFIGURATION (New in v8.0.0)
# =============================================================================

# First-run marker file
FIRST_RUN_MARKER_NAME = ".getscripts_configured"
# Where the marker lived before 27.10.2026: the effective user's home, which
# under a plain `sudo ./getScripts.py` is /root while the install home is the
# operator's. Still honoured, so no configured server is asked twice.
LEGACY_FIRST_RUN_MARKER = os.path.expanduser(f"~/{FIRST_RUN_MARKER_NAME}")
PROXY_CONFIG_FILE = os.path.expanduser("~/.getscripts_proxy")

# Module constant so tests can patch the path instead of touching the real
# system file.
ETC_ENVIRONMENT = "/etc/environment"


def _first_run_marker() -> str:
    return os.path.join(resolve_install_home(), FIRST_RUN_MARKER_NAME)


def is_first_run() -> bool:
    """Check if this is the first run of getScripts.py on this system."""
    return not (os.path.exists(_first_run_marker()) or os.path.exists(LEGACY_FIRST_RUN_MARKER))


def mark_configured() -> None:
    """Mark the system as configured after first run."""
    try:
        with open(_first_run_marker(), 'w') as f:
            f.write(f"Configured on {datetime.now().isoformat()}\n")
            f.write(f"Version: {SCRIPT_VERSION}\n")
        logger.info("System marked as configured")
    except Exception as e:
        logger.error(f"Failed to mark system as configured: {e}")


def reset_configuration() -> None:
    """Reset configuration marker to trigger first-run setup again."""
    for marker in (_first_run_marker(), LEGACY_FIRST_RUN_MARKER):
        if os.path.exists(marker):
            try:
                os.remove(marker)
                logger.info("Configuration marker removed")
            except Exception as e:
                logger.error(f"Failed to remove configuration marker: {e}")


def validate_proxy_url(url: str) -> bool:
    """Validate a proxy URL format."""
    pattern = r'^https?://[a-zA-Z0-9.-]+(?::\d+)?/?$'
    return bool(re.match(pattern, url))


# What bypasses the proxy on every host: loopback, mDNS and the three private
# address ranges. Mirrors INTRANET_NO_PROXY in update_docker_odoo.py so a shell,
# a cron job and doup agree on what goes direct. A domain suffix never matches
# an IP address - listing IPs by hand is what failed at a customer on
# 14.09.2026 (FastReport at http://192.168.1.50:8899, '.intra…' listed, 503).
INTRANET_NO_PROXY = ('localhost', '127.0.0.1', '::1', '.local',
                     '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')
RESOLV_CONF_FILES = ('/run/systemd/resolve/resolv.conf', '/etc/resolv.conf')


def host_ipv4_addresses() -> List[str]:
    """The host's own non-loopback IPv4 addresses, or [] when unknown. They go
    into no_proxy verbatim because wget, apt and urllib do not understand CIDR."""
    try:
        result = subprocess.run(['hostname', '-I'], capture_output=True, text=True, timeout=5)
        candidates = result.stdout.split() if result.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        candidates = []
    return [ip for ip in candidates
            if re.fullmatch(r'\d{1,3}(?:\.\d{1,3}){3}', ip) and not ip.startswith('127.')]


def host_search_domains() -> List[str]:
    """DNS search domains of the host; systemd-resolved's real file first."""
    domains: List[str] = []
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


def intranet_no_proxy(entered: str) -> str:
    """The operator's own exceptions first, then the intranet: the fixed
    list, the host's addresses and its search domains as suffixes."""
    entries: List[str] = []

    def add(entry: str) -> None:
        entry = entry.strip()
        if entry and entry not in entries:
            entries.append(entry)

    for entry in (entered or '').split(','):
        add(entry)
    for entry in INTRANET_NO_PROXY:
        add(entry)
    for address in host_ipv4_addresses():
        add(address)
    for domain in host_search_domains():
        add('.' + domain.lstrip('.'))
    return ','.join(entries)


def validate_no_proxy(no_proxy: str) -> bool:
    """Validate a no_proxy value before embedding it in the generated Fish
    config. Unlike validate_proxy_url() this is a comma-separated list of
    hostnames/IPs/CIDR/wildcards, not a URL, and needs its own whitelist -
    a stray '"' here would break out of `set -gx no_proxy "{no_proxy}"` and
    inject commands that run on every shell start.
    """
    pattern = r'^[A-Za-z0-9.,:*_/-]*$'
    return bool(re.match(pattern, no_proxy))


_PROXY_ENV_KEYS = ("http_proxy", "https_proxy", "no_proxy")


def _parse_proxy_kv_lines(path: str, strip_quotes: bool) -> dict:
    """Parse KEY=value lines from a file into a lowercase-keyed dict,
    keeping only http_proxy/https_proxy/no_proxy. Comments and unrelated
    keys are ignored; a missing or unreadable file yields {}."""
    values: dict = {}
    try:
        with open(path, encoding='utf-8') as handle:
            for line in handle:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, _, value = line.partition('=')
                key = key.strip().lower()
                if key not in _PROXY_ENV_KEYS:
                    continue
                value = value.strip()
                if strip_quotes and len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                    value = value[1:-1]
                values[key] = value
    except OSError:
        return {}
    return values


def ensure_proxy_environment() -> None:
    """Restore http(s)_proxy/no_proxy in os.environ when sudo already reset
    them before getScripts could even start.

    On Debian, `Defaults env_reset` strips the proxy variables and
    /etc/pam.d/sudo has no pam_env line, so /etc/environment is not re-read
    under sudo either - a proxy-only server's `git pull` (and every other
    network call this script makes) then goes direct and is silently
    dropped by the firewall. Must run before any of them (pip/uv/apt/curl/
    git/requests).

    Sources, in this order:
      1. The marker file apply_proxy_settings() writes (PROXY_CONFIG_FILE,
         ~/.getscripts_proxy) - already resolved through the sudo-aware
         home at module load time (see setup_environment()'s SUDO_USER
         handling; sudo itself resets HOME to the target user's home by
         default, which is what PROXY_CONFIG_FILE relies on).
      2. /etc/environment (ETC_ENVIRONMENT), KEY=value or KEY="value".

    Values already present in os.environ are never overwritten, and each
    value is validated (validate_proxy_url / validate_no_proxy) before
    being applied - an invalid one is dropped with a warning instead of
    being exported to every child process.
    """
    already_set = any(os.environ.get(name) for name in
                       ('http_proxy', 'HTTP_PROXY', 'https_proxy', 'HTTPS_PROXY'))
    if already_set:
        return

    values = _parse_proxy_kv_lines(PROXY_CONFIG_FILE, strip_quotes=False)
    source = "~/.getscripts_proxy"
    if not values.get('http_proxy') and not values.get('https_proxy'):
        values = _parse_proxy_kv_lines(ETC_ENVIRONMENT, strip_quotes=True)
        source = ETC_ENVIRONMENT

    if not values:
        return

    applied = []

    for key in ('http_proxy', 'https_proxy'):
        value = values.get(key)
        if not value:
            continue
        if not validate_proxy_url(value):
            logger.warning(f"Proxy-Wert aus {source} ignoriert (ungültige URL): {key}={value!r}")
            continue
        for name in (key, key.upper()):
            if not os.environ.get(name):
                os.environ[name] = value
        applied.append(key)

    no_proxy = values.get('no_proxy')
    if no_proxy:
        if validate_no_proxy(no_proxy):
            for name in ('no_proxy', 'NO_PROXY'):
                if not os.environ.get(name):
                    os.environ[name] = no_proxy
            applied.append('no_proxy')
        else:
            logger.warning(f"no_proxy-Wert aus {source} ignoriert (unsichere Zeichen): {no_proxy!r}")

    if applied:
        status(f"Proxy aus {source} übernommen (sudo hatte die Umgebung zurückgesetzt)")


def configure_proxy_settings() -> bool:
    """Interactive proxy configuration."""
    print("\n" + "=" * 60)
    print("Proxy-Konfiguration")
    print("=" * 60)

    try:
        response = input("\nVerwendet dieses Netzwerk einen Proxy? (j/N): ").strip().lower()

        if response not in ('j', 'ja', 'y', 'yes'):
            logger.info("No proxy configuration needed")
            return False

        print("\nProxy-Einstellungen:")
        http_proxy = input("HTTP Proxy (z.B. http://proxy.firma.de:8080): ").strip()

        if not http_proxy:
            logger.info("No proxy URL provided")
            return False

        if not validate_proxy_url(http_proxy):
            print(f"Ungültiges Proxy-URL-Format: {http_proxy}")
            return False

        https_proxy = input("HTTPS Proxy (Enter = wie HTTP): ").strip() or http_proxy
        print("Das Intranet (localhost, private Netze, eigene IPs, DNS-Suchdomänen)")
        print("geht automatisch am Proxy vorbei. Hier nur, was darüber hinausgeht:")
        no_proxy = input("Weitere Ausnahmen (kommagetrennt, Enter = keine): ").strip()

        no_proxy = intranet_no_proxy(no_proxy)
        print(f"no_proxy = {no_proxy}")

        proxy_config = {
            'http_proxy': http_proxy,
            'https_proxy': https_proxy,
            'no_proxy': no_proxy
        }

        return apply_proxy_settings(proxy_config)

    except (EOFError, KeyboardInterrupt):
        print("\nProxy-Konfiguration abgebrochen")
        return False


def apply_proxy_settings(config: dict) -> bool:
    """Apply proxy settings to system and shells."""
    http_proxy = config.get('http_proxy', '')
    https_proxy = config.get('https_proxy', '')
    no_proxy = config.get('no_proxy', 'localhost,127.0.0.1,::1,.local')

    success = True

    # Save proxy configuration to marker file
    try:
        with open(PROXY_CONFIG_FILE, 'w') as f:
            f.write(f"# Proxy configuration - managed by getScripts.py\n")
            f.write(f"http_proxy={http_proxy}\n")
            f.write(f"https_proxy={https_proxy}\n")
            f.write(f"no_proxy={no_proxy}\n")
        status("Proxy configuration saved")
    except Exception as e:
        logger.error(f"Failed to save proxy configuration: {e}")
        success = False

    # Apply to Fish shell
    fish_conf_dir = os.path.expanduser("~/.config/fish/conf.d")
    ensure_directory_exists(fish_conf_dir)

    # no_proxy is not URL-checked like http_proxy/https_proxy above - validate
    # it separately before embedding it in the generated Fish config (see
    # validate_no_proxy() docstring for the injection risk).
    if not validate_no_proxy(no_proxy):
        logger.warning(f"Invalid no_proxy value rejected (unsafe characters): {no_proxy!r} - using empty no_proxy")
        no_proxy = ""

    proxy_fish = os.path.join(fish_conf_dir, "99-proxy.fish")
    fish_content = f'''# Proxy Configuration - managed by getScripts.py
# Remove or edit this file to change proxy settings

set -gx http_proxy "{http_proxy}"
set -gx https_proxy "{https_proxy}"
set -gx HTTP_PROXY "{http_proxy}"
set -gx HTTPS_PROXY "{https_proxy}"
set -gx no_proxy "{no_proxy}"
set -gx NO_PROXY "{no_proxy}"
'''

    try:
        with open(proxy_fish, 'w') as f:
            f.write(fish_content)
        status("Fish proxy configuration applied")
    except Exception as e:
        logger.error(f"Failed to apply Fish proxy configuration: {e}")
        success = False

    # Apply to /etc/environment (system-wide, requires sudo)
    if is_root_or_has_sudo():
        try:
            env_file = "/etc/environment"
            current_content = ""
            if os.path.exists(env_file):
                with open(env_file, 'r') as f:
                    current_content = f.read()

            # Remove existing proxy settings
            lines = []
            for line in current_content.split('\n'):
                if not any(key in line.lower() for key in ['http_proxy', 'https_proxy', 'no_proxy']):
                    lines.append(line)

            # Add new proxy settings
            lines.append(f'http_proxy="{http_proxy}"')
            lines.append(f'https_proxy="{https_proxy}"')
            lines.append(f'HTTP_PROXY="{http_proxy}"')
            lines.append(f'HTTPS_PROXY="{https_proxy}"')
            lines.append(f'no_proxy="{no_proxy}"')
            lines.append(f'NO_PROXY="{no_proxy}"')

            new_content = '\n'.join(line for line in lines if line.strip())

            write_system_file(env_file, new_content)
            status("System environment proxy configuration applied")
        except Exception as e:
            logger.warning(f"Could not apply system-wide proxy: {e}")

    # Apply to Docker daemon via systemd drop-in (image pulls are done by the
    # daemon itself and do not inherit shell environment variables).
    # update_docker_odoo.py documents this drop-in as the daemon proxy source.
    docker_unit_paths = [
        "/lib/systemd/system/docker.service",
        "/usr/lib/systemd/system/docker.service",
        "/etc/systemd/system/docker.service",
    ]
    if is_root_or_has_sudo() and any(os.path.exists(p) for p in docker_unit_paths):
        try:
            dropin_dir = "/etc/systemd/system/docker.service.d"
            dropin_file = os.path.join(dropin_dir, "http-proxy.conf")
            dropin_content = (
                "# Docker daemon proxy - managed by getScripts.py\n"
                "[Service]\n"
                f'Environment="HTTP_PROXY={http_proxy}"\n'
                f'Environment="HTTPS_PROXY={https_proxy}"\n'
                f'Environment="NO_PROXY={no_proxy}"\n'
            )
            run_command(f"sudo mkdir -p {dropin_dir}", check=True)
            write_system_file(dropin_file, dropin_content)
            run_command("sudo systemctl daemon-reload", check=True)
            status("Docker daemon proxy drop-in written")
            # Deliberately no automatic restart: restarting dockerd restarts
            # all containers. The operator must schedule this.
            print("\n⚠️  Docker-Daemon-Proxy geschrieben - wird erst nach")
            print("   'systemctl restart docker' aktiv (startet alle Container neu!)")
        except Exception as e:
            logger.warning(f"Could not apply Docker daemon proxy: {e}")

    # Re-deploy the fastfetch config so network-dependent modules (publicip)
    # are stripped now that a proxy is configured.
    myodoo_docker = os.path.join(os.path.expanduser("~"), "myodoo-docker")
    source_fastfetch = os.path.join(myodoo_docker, "scripts", "fastfetch", "config.jsonc")
    target_fastfetch = os.path.join(os.path.expanduser("~"), ".config", "fastfetch", "config.jsonc")
    if os.path.exists(source_fastfetch) and os.path.exists(os.path.dirname(target_fastfetch)):
        deploy_fastfetch_config(source_fastfetch, target_fastfetch)

    return success


def get_dns_preference() -> List[str]:
    """Interactive DNS server selection with Hetzner awareness.

    Detects Hetzner infrastructure and offers Hetzner-optimized DNS as
    recommended option. Enforces Linux 3-nameserver limit (MAXNS).

    Returns:
        List[str]: Selected DNS servers, empty list if skipped,
                   or ["SKIP"] marker if user chose to skip
    """
    on_hetzner = is_hetzner_server()

    print("\n" + "=" * 60)
    print("DNS Server Konfiguration")
    print("=" * 60)

    if on_hetzner:
        print("\n🏢 Hetzner-Server erkannt!")
        print("\n1. Hetzner-optimiert (Hetzner 185.12.64.2, Cloudflare, Quad9) [empfohlen]")
        print("2. Öffentliche DNS-Server (Cloudflare, Google, Quad9)")
        print("3. Interne DNS-Server verwenden (z.B. Firmen-DNS)")
        print("4. Keine Änderung (DNS-Konfiguration beibehalten)")
        prompt = "\nAuswahl [1/2/3/4]: "
    else:
        print("\n1. Öffentliche DNS-Server optimieren (Cloudflare, Google, Quad9)")
        print("2. Interne DNS-Server verwenden (z.B. Firmen-DNS)")
        print("3. Keine Änderung (DNS-Konfiguration beibehalten)")
        prompt = "\nAuswahl [1/2/3]: "

    try:
        choice = input(prompt).strip()

        if on_hetzner:
            if choice == "1":
                return ["185.12.64.2", "1.1.1.1", "9.9.9.9"]
            elif choice == "2":
                return ["1.1.1.1", "8.8.8.8", "9.9.9.9"]
            elif choice == "3":
                return _get_custom_dns_servers()
            else:
                return ["SKIP"]
        else:
            if choice == "1":
                return ["1.1.1.1", "8.8.8.8", "9.9.9.9"]
            elif choice == "2":
                return _get_custom_dns_servers()
            else:
                return ["SKIP"]

    except (EOFError, KeyboardInterrupt):
        print("\nAbgebrochen.")
        return ["SKIP"]


def _get_custom_dns_servers() -> List[str]:
    """Prompt user for custom DNS servers with 3-server limit enforcement.

    Returns:
        List[str]: Custom DNS servers or ["SKIP"] if cancelled
    """
    print("\nInterne DNS-Server eingeben (max. 3 — Linux MAXNS Limit):")
    dns_servers = []
    primary = input("Primärer DNS-Server (z.B. 192.168.1.1): ").strip()
    if primary:
        dns_servers.append(primary)
    else:
        print("Kein primärer DNS-Server angegeben, Abbruch.")
        return ["SKIP"]

    secondary = input("Sekundärer DNS-Server (optional, Enter für keinen): ").strip()
    if secondary:
        dns_servers.append(secondary)

    tertiary = input("Tertiärer DNS-Server (optional, Enter für keinen): ").strip()
    if tertiary:
        dns_servers.append(tertiary)

    if len(dns_servers) > 3:
        logger.warning("Linux unterstützt max. 3 Nameserver, verwende die ersten 3")
        dns_servers = dns_servers[:3]

    return dns_servers


def apply_dns_servers(dns_servers: List[str]) -> bool:
    """Apply specified DNS servers to the system.

    Enforces Linux 3-nameserver limit (MAXNS) by truncating excess entries.

    Args:
        dns_servers: List of DNS server IPs to configure

    Returns:
        bool: True if successful
    """
    if not dns_servers:
        return False

    # Enforce Linux MAXNS limit of 3 nameservers
    if len(dns_servers) > 3:
        logger.warning(f"Truncating {len(dns_servers)} DNS servers to max 3 (Linux MAXNS limit)")
        dns_servers = dns_servers[:3]

    status(f"\nKonfiguriere DNS-Server: {', '.join(dns_servers)}")

    # Get current DNS configuration to determine method
    dns_info = check_dns_configuration()

    # Build DNS server strings
    dns_list = ' '.join(dns_servers)
    dns_nameservers = '\n'.join([f"nameserver {dns}" for dns in dns_servers])

    try:
        if dns_info["systemd_resolved"]:
            status("Methode: systemd-resolved")
            config_content = f"""[Resolve]
DNS={dns_list}
FallbackDNS=8.8.4.4 1.0.0.1
DNSOverTLS=opportunistic
DNSSEC={RESOLVED_DNSSEC}
Cache=yes
CacheFromLocalhost=yes
"""
            run_command("sudo mkdir -p /etc/systemd/resolved.conf.d", check=True)
            write_system_file("/etc/systemd/resolved.conf.d/dns-optimization.conf", config_content)
            run_command("sudo systemctl restart systemd-resolved", check=True)

        elif dns_info["resolvconf"]:
            status("Methode: resolvconf")
            config_content = f"""# DNS servers - managed by getScripts.py
{dns_nameservers}
"""
            write_system_file("/etc/resolvconf/resolv.conf.d/head", config_content)
            run_command("sudo resolvconf -u", check=True)

        else:
            status("Methode: direkte /etc/resolv.conf Modifikation")
            config_content = f"""# DNS configuration - managed by getScripts.py
# Date: {datetime.now().strftime('%Y-%m-%d')}
# To modify: sudo chattr -i /etc/resolv.conf
{dns_nameservers}
options timeout:2 attempts:3 rotate
"""
            run_command("sudo cp /etc/resolv.conf /etc/resolv.conf.backup.$(date +%Y%m%d_%H%M%S)", shell=True, check=True)
            run_command("sudo chattr -i /etc/resolv.conf 2>/dev/null || true", shell=True, check=True)
            run_command("sudo test -L /etc/resolv.conf && sudo rm /etc/resolv.conf || true", shell=True, check=True)
            write_system_file("/etc/resolv.conf", config_content)
            run_command("sudo chattr +i /etc/resolv.conf", check=True)

        # Mark as optimized
        marker_file = os.path.expanduser("~/.dns_optimized_by_getscripts")
        with open(marker_file, "w") as f:
            f.write(f"DNS optimized on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Servers: {', '.join(dns_servers)}\n")

        status("✅ DNS-Konfiguration erfolgreich angewendet!")
        return True

    except Exception as e:
        logger.error(f"Fehler bei DNS-Konfiguration: {e}")
        return False


def run_first_time_setup() -> bool:
    """Run first-time setup prompts for DNS and proxy."""
    print("\n" + "=" * 60)
    print("Erste Konfiguration von getScripts.py")
    print("=" * 60)
    print("\nDieses Script wird einmalig einige Einstellungen abfragen.")
    print("Sie können diese später mit --reconfigure erneut aufrufen.\n")

    # Proxy Configuration first (network access might depend on it)
    configure_proxy_settings()

    # DNS Configuration
    dns_optimized = is_dns_already_optimized()
    if dns_optimized:
        # Double-check: validate actual MAXNS compliance
        dns_info = check_dns_configuration()
        if len(dns_info['resolv_conf']) > 3:
            logger.info(f"DNS marker found, but {len(dns_info['resolv_conf'])} nameservers configured (max 3)")
            dns_optimized = False

    if not dns_optimized:
        dns_servers = get_dns_preference()
        if dns_servers and dns_servers != ["SKIP"]:
            apply_dns_servers(dns_servers)
        else:
            mark_dns_optimization_declined()
            logger.info("DNS-Konfiguration übersprungen")
    else:
        logger.info("DNS bereits optimiert, überspringe Konfiguration")

    # SSH port and admin addresses for the hardening - asked, not derived.
    configure_ssh_access(resolve_install_home())

    # Mark as configured
    mark_configured()

    print("\n" + "=" * 60)
    print("Erstkonfiguration abgeschlossen!")
    print("=" * 60)

    return True


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Docker Server Utility Script")
    parser.add_argument("--clear-cache", action="store_true",
                       help="Clear all cached version information")
    parser.add_argument("--no-cache", action="store_true",
                       help="Disable cache for this run")
    parser.add_argument("-v", "--verbose", action="store_true",
                       help="Show every step and all command output on the "
                            "console (lean by default; the full run is always "
                            "in ~/getscripts.log)")
    parser.add_argument("--debug", action="store_true",
                       help="Enable debug logging (implies --verbose)")
    parser.add_argument("--dns-check", action="store_true",
                       help="Only check and optimize DNS configuration")
    parser.add_argument("--proxy-check", action="store_true",
                       help="Only configure proxy settings")
    parser.add_argument("--first-run", action="store_true",
                       help="Force first-run setup (DNS + proxy)")
    parser.add_argument("--reconfigure", action="store_true",
                       help="Reset and reconfigure DNS + proxy settings")
    parser.add_argument("--restricted", action="store_true",
                       help="Run without root: set up only your own Fish "
                            "environment and list the Debian packages the "
                            "administrator must install (asked automatically "
                            "when neither root nor passwordless sudo is available)")

    args = parser.parse_args()

    # Verbosity first: everything below already logs, and the header printed by
    # setup_environment() reports which mode the run is in.
    # getEffectiveLevel(), not .level: GETSCRIPTS_DEBUG=1 already switched the
    # logger to DEBUG at import time and must not be reset here.
    set_verbosity(verbose=args.verbose,
                  debug=args.debug or logger.getEffectiveLevel() <= logging.DEBUG)

    if args.clear_cache:
        clear_cache()
        logger.info("Cache cleared successfully")

    if args.no_cache:
        # Disable cache by setting a flag on the function
        get_cached_version.disabled = True  # type: ignore[attr-defined]
        logger.info("Cache disabled for this run")

    # Before everything that needs root: DNS, proxy and the first-run setup
    # write system files, so a restricted run must never reach them.
    if choose_restricted_mode(args.restricted):
        if args.reconfigure or args.first_run or args.dns_check or args.proxy_check:
            print("DNS- und Proxy-Einrichtung brauchen root - im eingeschränkten "
                  "Modus nicht verfügbar.")
            sys.exit(1)
        sys.exit(run_restricted_mode())

    if args.reconfigure:
        # Reset configuration and run first-time setup
        reset_configuration()
        clear_dns_optimization_declined()
        run_first_time_setup()
        sys.exit(0)

    if args.first_run:
        # Force first-run setup
        reset_configuration()
        run_first_time_setup()
        sys.exit(0)

    if args.dns_check:
        # Only run DNS optimization (explicitly requested, always ask user)
        optimize_dns_configuration(explicit_request=True)
        sys.exit(0)

    if args.proxy_check:
        # Only configure proxy settings
        configure_proxy_settings()
        sys.exit(0)

    # Run first-time setup if this is the first run
    if is_first_run():
        run_first_time_setup()

    main()
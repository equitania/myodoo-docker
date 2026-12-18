"""
Tests for the run log of update_docker_odoo.py.

Standard library only, like the rest of the suite. PyYAML is imported at module
level by the script but only used by load_config; none of the functions under
test touch it, so a placeholder module stands in when it is absent (customer
servers and CI have the real one).

Run from the repository root:

    python3 -m unittest tests.test_update_docker_odoo -v
"""

import contextlib
import inspect
import io
import json
import os
import re
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
try:
    import yaml  # noqa: F401
except ImportError:
    sys.modules["yaml"] = types.ModuleType("yaml")
import update_docker_odoo as udo  # noqa: E402

LOG_NAME_PATTERN = re.compile(r"^update_\d{8}_\d{6}\.log$")

# True only when the real PyYAML is on sys.path; the two tests below need it
# to actually load a config file from disk, not just parse argv.
HAS_REAL_YAML = hasattr(sys.modules.get("yaml"), "safe_load")


def read(path):
    with open(path, encoding="utf8") as handle:
        return handle.read()


class RunLogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        udo.RUN_LOG_FILES.clear()
        self.addCleanup(udo.close_run_log)
        self.addCleanup(udo.RUN_LOG_FILES.clear)

    def test_the_log_lands_in_the_build_folder(self):
        path = udo.open_run_log(self.tmp, "ivy-odoo")
        self.assertEqual(os.path.dirname(path), self.tmp)
        self.assertTrue(os.path.isfile(path))

    def test_the_name_carries_date_and_time(self):
        path = udo.open_run_log(self.tmp, "ivy-odoo")
        self.assertRegex(os.path.basename(path), LOG_NAME_PATTERN)

    def test_the_header_names_the_container_and_the_script_version(self):
        path = udo.open_run_log(self.tmp, "ivy-odoo")
        udo.close_run_log()
        content = read(path)
        self.assertIn("ivy-odoo", content)
        self.assertIn(udo.SCRIPT_VERSION, content)

    def test_extra_header_lines_are_written(self):
        path = udo.open_run_log(self.tmp, "ivy-odoo",
                                header_lines=["image: odoo/ivy:latest"])
        udo.close_run_log()
        self.assertIn("image: odoo/ivy:latest", read(path))

    def test_written_lines_reach_the_file(self):
        path = udo.open_run_log(self.tmp, "ivy-odoo")
        udo.run_log_write("build image odoo/ivy ... ok (23s)")
        udo.close_run_log()
        self.assertIn("build image odoo/ivy ... ok (23s)", read(path))

    def test_lines_are_flushed_before_the_log_is_closed(self):
        """A run killed mid-build must still leave its lines behind."""
        path = udo.open_run_log(self.tmp, "ivy-odoo")
        udo.run_log_write("stop ivy-odoo")
        self.assertIn("stop ivy-odoo", read(path))

    def test_carriage_returns_never_reach_the_file(self):
        path = udo.open_run_log(self.tmp, "ivy-odoo")
        udo.run_log_write("\r  spinner residue\r")
        udo.close_run_log()
        self.assertNotIn("\r", read(path))

    def test_writing_without_an_open_log_is_ignored(self):
        udo.close_run_log()
        udo.run_log_write("nothing should happen here")  # must not raise

    def test_the_path_is_collected_for_the_closing_block(self):
        path = udo.open_run_log(self.tmp, "ivy-odoo")
        self.assertIn(path, udo.RUN_LOG_FILES)

    def test_a_second_container_gets_its_own_file(self):
        first = udo.open_run_log(self.tmp, "ivy-odoo")
        udo.close_run_log()
        second_dir = tempfile.mkdtemp()
        second = udo.open_run_log(second_dir, "equitania-odoo")
        udo.close_run_log()
        self.assertNotEqual(first, second)
        self.assertEqual(udo.RUN_LOG_FILES, [first, second])

    def test_an_unwritable_folder_never_stops_the_run(self):
        """The log is a convenience. Losing it must not cost the update."""
        missing = os.path.join(self.tmp, "does", "not", "exist")
        self.assertIsNone(udo.open_run_log(missing, "ivy-odoo"))
        udo.run_log_write("still fine")  # must not raise


def age_log(directory, days, name_only=False):
    """Create a run log whose name puts it `days` days in the past."""
    stamp = time.strftime("%Y%m%d_%H%M%S",
                          time.localtime(time.time() - days * 86400))
    path = os.path.join(directory, f"update_{stamp}.log")
    if not name_only:
        with open(path, "w", encoding="utf8") as handle:
            handle.write("old run\n")
    return path


class PruneRunLogsTest(unittest.TestCase):
    """Deleting files needs a narrower target than a glob. Age comes from the
    name, which is also what proves the file is ours to delete."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(udo.close_run_log)
        self.addCleanup(udo.RUN_LOG_FILES.clear)

    def test_a_log_older_than_the_limit_is_removed(self):
        old = age_log(self.tmp, 120)
        self.assertEqual(udo.prune_run_logs(self.tmp, 90), 1)
        self.assertFalse(os.path.exists(old))

    def test_a_log_within_the_limit_survives(self):
        recent = age_log(self.tmp, 10)
        udo.prune_run_logs(self.tmp, 90)
        self.assertTrue(os.path.exists(recent))

    def test_the_boundary_sits_where_it_was_configured(self):
        """Not testable at exactly N days - the clock moves on between building
        the name and comparing it. A day either side is what matters."""
        just_inside = age_log(self.tmp, 89)
        just_outside = age_log(self.tmp, 91)
        self.assertEqual(udo.prune_run_logs(self.tmp, 90), 1)
        self.assertTrue(os.path.exists(just_inside))
        self.assertFalse(os.path.exists(just_outside))

    def test_only_this_script_s_own_log_names_are_touched(self):
        strangers = []
        for name in ("odoo.conf", "Dockerfile", "build.log", "update.log",
                     "update_2026.log", "update_20260101_120000.log.bak",
                     "release.file"):
            path = os.path.join(self.tmp, name)
            with open(path, "w", encoding="utf8") as handle:
                handle.write("not a run log\n")
            strangers.append(path)
        udo.prune_run_logs(self.tmp, 0.0001)
        for path in strangers:
            self.assertTrue(os.path.exists(path), f"deleted {path}")

    def test_a_directory_with_a_matching_name_is_left_alone(self):
        trap = os.path.join(self.tmp, "update_20200101_120000.log")
        os.makedirs(trap)
        udo.prune_run_logs(self.tmp, 1)
        self.assertTrue(os.path.isdir(trap))

    def test_subfolders_are_not_searched(self):
        nested = os.path.join(self.tmp, "filestore-backup")
        os.makedirs(nested)
        buried = age_log(nested, 999)
        udo.prune_run_logs(self.tmp, 1)
        self.assertTrue(os.path.exists(buried))

    def test_the_log_of_the_running_update_is_never_deleted(self):
        """Its name is minutes old, but a clock skew or a zero limit must not
        be able to delete the file currently being written."""
        current = udo.open_run_log(self.tmp, "ivy-odoo")
        udo.prune_run_logs(self.tmp, 0.0001, keep=current)
        self.assertTrue(os.path.exists(current))

    def test_zero_days_disables_pruning(self):
        old = age_log(self.tmp, 3650)
        self.assertEqual(udo.prune_run_logs(self.tmp, 0), 0)
        self.assertTrue(os.path.exists(old))

    def test_no_setting_disables_pruning(self):
        old = age_log(self.tmp, 3650)
        self.assertEqual(udo.prune_run_logs(self.tmp, None), 0)
        self.assertTrue(os.path.exists(old))

    def test_a_missing_folder_never_stops_the_run(self):
        self.assertEqual(
            udo.prune_run_logs(os.path.join(self.tmp, "gone"), 90), 0)


class LogRetentionSettingTest(unittest.TestCase):
    def test_the_container_setting_wins(self):
        config = {"defaults": {"log_retention_days": 90}}
        container = {"log_retention_days": 7}
        self.assertEqual(udo.resolve_log_retention(config, container), 7)

    def test_the_defaults_block_applies_without_a_container_setting(self):
        config = {"defaults": {"log_retention_days": 30}}
        self.assertEqual(udo.resolve_log_retention(config, {}), 30)

    def test_without_any_setting_the_built_in_default_applies(self):
        self.assertEqual(udo.resolve_log_retention({}, {}),
                         udo.DEFAULT_LOG_RETENTION_DAYS)

    def test_zero_is_kept_rather_than_treated_as_missing(self):
        """0 means 'never delete' - it must not fall through to the default."""
        config = {"defaults": {"log_retention_days": 0}}
        self.assertEqual(udo.resolve_log_retention(config, {}), 0)

    def test_an_unusable_value_falls_back_to_the_default_instead_of_raising(self):
        config = {"defaults": {"log_retention_days": "ninety"}}
        self.assertEqual(udo.resolve_log_retention(config, {}),
                         udo.DEFAULT_LOG_RETENTION_DAYS)

    def test_a_negative_value_is_treated_as_disabled(self):
        config = {"defaults": {"log_retention_days": -5}}
        self.assertEqual(udo.resolve_log_retention(config, {}), 0)


class DockerignoreTest(unittest.TestCase):
    """The build folder is the build context: every log file would otherwise be
    shipped to the daemon on every build."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_a_missing_dockerignore_is_created_with_the_log_pattern(self):
        udo.ensure_log_ignored(self.tmp)
        content = read(os.path.join(self.tmp, ".dockerignore"))
        self.assertIn("*.log", content.split())

    def test_an_existing_dockerignore_only_gains_the_pattern(self):
        path = os.path.join(self.tmp, ".dockerignore")
        with open(path, "w", encoding="utf8") as handle:
            handle.write("filestore-backup/\nrelease.file-*\n")
        udo.ensure_log_ignored(self.tmp)
        lines = read(path).split()
        self.assertIn("filestore-backup/", lines)
        self.assertIn("release.file-*", lines)
        self.assertIn("*.log", lines)

    def test_a_dockerignore_that_already_covers_logs_is_left_alone(self):
        path = os.path.join(self.tmp, ".dockerignore")
        original = "__pycache__/\n*.log\n*.tmp\n"
        with open(path, "w", encoding="utf8") as handle:
            handle.write(original)
        udo.ensure_log_ignored(self.tmp)
        self.assertEqual(read(path), original)

    def test_a_commented_out_pattern_does_not_count_as_covered(self):
        path = os.path.join(self.tmp, ".dockerignore")
        with open(path, "w", encoding="utf8") as handle:
            handle.write("# *.log\n")
        udo.ensure_log_ignored(self.tmp)
        self.assertIn("*.log", read(path).split())

    def test_an_unwritable_folder_never_stops_the_run(self):
        udo.ensure_log_ignored(os.path.join(self.tmp, "nope"))  # must not raise


class RunLogCaptureTest(unittest.TestCase):
    """Child output the quiet console drops must still be in the file - that is
    the entire point of the feature."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(udo.close_run_log)
        self.addCleanup(udo.RUN_LOG_FILES.clear)

    def test_filtered_info_lines_are_still_logged(self):
        path = udo.open_run_log(self.tmp, "ivy-odoo")
        udo.run_command("echo plain-info-line", show_output=False,
                        filter_output=True)
        udo.close_run_log()
        self.assertIn("plain-info-line", read(path))

    def test_warnings_and_errors_are_logged_too(self):
        path = udo.open_run_log(self.tmp, "ivy-odoo")
        udo.run_command("echo 'WARNING something is off' 1>&2",
                        show_output=False, filter_output=True)
        udo.close_run_log()
        self.assertIn("something is off", read(path))


class SelectionTest(unittest.TestCase):
    """The -s flag: repeatable, comma-separated, and stronger than 'active'."""

    def parse(self, argv):
        original = sys.argv
        sys.argv = ["update_docker_odoo.py"] + argv
        try:
            return udo.parse_arguments()
        finally:
            sys.argv = original

    def test_a_single_name_still_works(self):
        args = self.parse(["-s", "live-odoo"])
        self.assertEqual(udo.selected_container_names(args), ["live-odoo"])

    def test_the_flag_can_be_repeated(self):
        args = self.parse(["-s", "live-odoo", "-s", "test-odoo"])
        self.assertEqual(udo.selected_container_names(args),
                         ["live-odoo", "test-odoo"])

    def test_a_comma_separated_list_is_split(self):
        args = self.parse(["-s", "live-odoo,test-odoo"])
        self.assertEqual(udo.selected_container_names(args),
                         ["live-odoo", "test-odoo"])

    def test_whitespace_and_empty_parts_are_dropped(self):
        args = self.parse(["-s", " live-odoo , , test-odoo "])
        self.assertEqual(udo.selected_container_names(args),
                         ["live-odoo", "test-odoo"])

    def test_without_the_flag_the_selection_is_empty(self):
        self.assertEqual(udo.selected_container_names(self.parse([])), [])

    def test_a_named_container_runs_even_when_inactive(self):
        container = {"container_name": "parked-odoo", "active": False}
        self.assertTrue(udo.container_matches_selection(container, ["parked-odoo"]))

    def test_an_unnamed_container_is_skipped_when_a_selection_exists(self):
        container = {"container_name": "other-odoo", "active": True}
        self.assertFalse(udo.container_matches_selection(container, ["parked-odoo"]))

    def test_without_a_selection_active_decides(self):
        self.assertTrue(udo.container_matches_selection(
            {"container_name": "a", "active": True}, []))
        self.assertFalse(udo.container_matches_selection(
            {"container_name": "b", "active": False}, []))

    def test_a_container_without_an_active_key_takes_part(self):
        self.assertTrue(udo.container_matches_selection({"container_name": "a"}, []))


class RuntimeOverrideTest(unittest.TestCase):
    def parse(self, argv):
        original = sys.argv
        sys.argv = ["update_docker_odoo.py"] + argv
        try:
            return udo.parse_arguments()
        finally:
            sys.argv = original

    def test_the_type_override_is_parsed(self):
        self.assertEqual(self.parse(["--type", "F"]).update_type, "F")

    def test_an_invalid_type_is_rejected(self):
        with self.assertRaises(SystemExit):
            self.parse(["--type", "X"])

    def test_the_comment_is_parsed(self):
        self.assertEqual(self.parse(["--comment", "eq_stock"]).comment, "eq_stock")

    def test_both_default_to_none(self):
        args = self.parse([])
        self.assertIsNone(args.update_type)
        self.assertIsNone(args.comment)

    def test_no_cache_is_parsed_and_defaults_to_off(self):
        self.assertTrue(self.parse(["--no-cache"]).no_cache)
        self.assertFalse(self.parse([]).no_cache)


class VerifyBuiltImageTest(unittest.TestCase):
    """A build that reports success is not proof of a usable image.

    A build can export an image whose layers carry nothing (known cause: an
    on-access virus scanner leaking BuildKit mounts under /var/lib/docker):
    the build is a two-second cache hit, the image has a plausible size, and
    every file is missing at runtime. Since v5.27.0 the image is probed under
    its candidate tag while the old container still runs, so a hollow build
    is never promoted and the instance stays up on its previous image.
    """

    def setUp(self):
        self.commands = []
        self.original = udo.run_command

    def tearDown(self):
        udo.run_command = self.original

    def fake_docker(self, entrypoint="/app/bin/boot", probe_ok=True,
                    inspect_ok=True):
        def run_command(command, *_args, **_kwargs):
            self.commands.append(command)
            if "image inspect" in command:
                return (inspect_ok, entrypoint + "\n", 0, 0, 0)
            return (probe_ok, "", 0, 0, 0)
        udo.run_command = run_command

    def test_a_populated_image_passes(self):
        self.fake_docker(probe_ok=True)
        usable, problem = udo.verify_built_image("odoo/staging")
        self.assertTrue(usable)
        self.assertEqual(problem, "")

    def test_a_hollow_image_fails_and_names_the_way_out(self):
        self.fake_docker(probe_ok=False)
        usable, problem = udo.verify_built_image("odoo/staging")
        self.assertFalse(usable)
        self.assertIn("odoo/staging", problem)
        self.assertIn("/app/bin/boot", problem)
        # The daemon restart is the step that actually worked on 17.08.2026,
        # where a builder prune and --no-cache both did not. Asserting on the
        # prune instead would pass on the mere mention of it in the explanation
        # of what did NOT help - which is how this assertion started passing
        # for the wrong reason when the message was rewritten.
        self.assertIn("systemctl restart docker", problem)
        self.assertIn("does NOT prevent", problem,
                      "the message must say the overlay2 pin is no protection")

    def test_the_probe_tests_the_image_entrypoint(self):
        """Both shapes of the fault have to be caught: a hollow image has no
        /bin/sh and `docker run` itself refuses, and an image that merely lost
        its last COPY still has a shell but no entrypoint."""
        self.fake_docker(entrypoint="/app/bin/boot")
        udo.verify_built_image("odoo/staging")
        probe = self.commands[-1]
        self.assertIn("--entrypoint /bin/sh", probe)
        self.assertIn("test -x /app/bin/boot", probe)

    def test_an_image_without_an_entrypoint_is_not_condemned(self):
        """An installation may drive its container through CMD alone. Refusing
        to build that would be a worse failure than the one guarded against."""
        self.fake_docker(entrypoint="")
        usable, _ = udo.verify_built_image("odoo/staging")
        self.assertTrue(usable)
        self.assertEqual(len(self.commands), 1, "no probe should have run")

    def test_an_unreadable_image_inspect_is_not_condemned(self):
        self.fake_docker(inspect_ok=False)
        usable, _ = udo.verify_built_image("odoo/staging")
        self.assertTrue(usable)


class AlignDataOwnershipTest(unittest.TestCase):
    """The odoo user's UID is pinned to 8069 since 07.10.2026. An existing data
    volume still belongs to the old UID (mostly 1000), and bin/boot changes
    ownership only on an empty data directory - so doup hands the volume over
    before the rebuilt image first starts."""

    VOLUME = "--network net -v /opt/odoo/inst:/opt/odoo/data"

    def setUp(self):
        self.commands = []
        self.originals = (udo.run_command, udo.run_stream)
        udo.RUN_ISSUES.clear()

    def tearDown(self):
        udo.run_command, udo.run_stream = self.originals
        udo.RUN_ISSUES.clear()

    def fake_docker(self, probe_output="", probe_ok=True, chown_ok=True):
        def run_command(command, *_args, **_kwargs):
            self.commands.append(command)
            return (probe_ok, probe_output, 0, 0, 0)

        def run_stream(_label, command, **_kwargs):
            self.commands.append(command)
            return (chown_ok, "", 0, 0, 0)
        udo.run_command = run_command
        udo.run_stream = run_stream

    def test_no_volume_means_nothing_to_do(self):
        self.fake_docker()
        self.assertEqual(udo.align_data_ownership("odoo/inst", ""), (0, 0, 0))
        self.assertEqual(self.commands, [])

    def test_a_matching_volume_is_left_alone(self):
        self.fake_docker(probe_output="")
        self.assertEqual(udo.align_data_ownership("odoo/inst", self.VOLUME), (0, 0, 0))
        self.assertEqual(len(self.commands), 1, "only the probe should have run")

    def test_the_probe_runs_in_the_new_image_with_the_instance_volume(self):
        self.fake_docker()
        udo.align_data_ownership("odoo/inst", self.VOLUME)
        probe = self.commands[0]
        self.assertIn("--user 0", probe)
        self.assertIn(self.VOLUME, probe)
        self.assertIn("odoo/inst -c", probe)
        self.assertIn("id -u odoo", probe)

    def test_a_mismatch_is_migrated_to_the_image_uid(self):
        self.fake_docker(probe_output="ownership-mismatch 8069:8069 1000\n")
        self.assertEqual(udo.align_data_ownership("odoo/inst", self.VOLUME), (1, 0, 0))
        self.assertEqual(len(self.commands), 2)
        self.assertIn("chown -R 8069:8069 /opt/odoo/data", self.commands[1])
        self.assertIn(self.VOLUME, self.commands[1])

    def test_a_failed_chown_is_an_error_with_the_manual_command(self):
        self.fake_docker(probe_output="ownership-mismatch 8069:8069 1000\n",
                         chown_ok=False)
        self.assertEqual(udo.align_data_ownership("odoo/inst", self.VOLUME), (0, 0, 1))
        _context, level, text = udo.RUN_ISSUES[-1]
        self.assertEqual(level, "ERROR")
        self.assertIn("--entrypoint chown", text)

    def test_a_failed_probe_is_a_warning_not_an_abort(self):
        self.fake_docker(probe_ok=False)
        self.assertEqual(udo.align_data_ownership("odoo/inst", self.VOLUME), (0, 1, 0))
        self.assertEqual(len(self.commands), 1)


class BuildLooksHollowTest(unittest.TestCase):
    """The retry after a failed build hangs off this predicate, so it has to
    separate the sporadic Docker defect from a real build failure. Retrying a
    Dockerfile error or a full disk would burn the same minutes twice and delay
    the message that actually helps."""

    HOLLOW = ('#16 0.226 runc run failed: unable to start container process: '
              'error during container init: exec: "/bin/sh": stat /bin/sh: '
              'no such file or directory')

    def test_the_missing_shell_is_recognised(self):
        self.assertTrue(udo.build_looks_hollow(self.HOLLOW))

    def test_a_dockerfile_error_is_not(self):
        self.assertFalse(udo.build_looks_hollow(
            "failed to solve: dockerfile parse error on line 12"))

    def test_a_full_disk_is_not(self):
        self.assertFalse(udo.build_looks_hollow(
            "write /var/lib/docker/tmp/x: no space left on device"))

    def test_a_download_timeout_is_not(self):
        self.assertFalse(udo.build_looks_hollow(
            "failed to fetch https://example.invalid/odoo.zip: timeout"))

    def test_no_output_at_all_is_not(self):
        """A build that produced nothing must not be retried on a guess."""
        self.assertFalse(udo.build_looks_hollow(None))
        self.assertFalse(udo.build_looks_hollow(""))

    def test_the_advice_is_shared_by_both_shapes(self):
        """The failed-build path and the hollow-image path must give the same
        instructions - they are the same defect seen from two sides."""
        self.assertIn("systemctl restart docker", udo.HOLLOW_IMAGE_ADVICE)
        self.assertIn("SPORADIC", udo.HOLLOW_IMAGE_ADVICE)
        self.assertIn("does NOT prevent", udo.HOLLOW_IMAGE_ADVICE)

    def test_the_advice_names_the_known_cause_and_its_fix(self):
        """The known cause (found on a customer server) is an on-access
        scanner holding BuildKit mounts open, not a Docker version defect -
        the advice must point at the exclusion, not at moby/moby#52431."""
        self.assertIn("/var/lib/docker/", udo.HOLLOW_IMAGE_ADVICE)
        self.assertIn("av_docker_exclusion", udo.HOLLOW_IMAGE_ADVICE)
        self.assertNotIn("moby", udo.HOLLOW_IMAGE_ADVICE)


class BenignChildNoiseTest(unittest.TestCase):
    """A warning for a correct state, repeated on every build, is how a recap
    stops being read. This one is `openssl rehash` skipping the certificate
    bundle - which it must, since a bundle is not a single certificate."""

    REHASH = ('rehash: warning: skipping ca-certificates.crt, it does not '
              'contain exactly one certificate or CRL')

    def test_the_rehash_notice_is_not_counted_as_a_warning(self):
        level, _ = udo.classify_line(self.REHASH)
        self.assertEqual(level, 'INFO')

    def test_the_line_is_still_shown_verbatim(self):
        """Not counted is not the same as hidden: the build log keeps it."""
        _, display = udo.classify_line(self.REHASH)
        self.assertIn("rehash", display)

    def test_a_real_warning_still_counts(self):
        level, _ = udo.classify_line("warning: certificate has expired")
        self.assertEqual(level, 'WARNING')

    def test_a_real_error_still_counts(self):
        level, _ = udo.classify_line("ERROR: failed to build")
        self.assertEqual(level, 'ERROR')

    def test_the_exemption_list_stays_short(self):
        """Every entry silences a warning forever, so the list may only hold
        lines whose harmlessness is established rather than assumed."""
        self.assertLessEqual(len(udo.BENIGN_CHILD_NOISE), 3)


class CleanDockerSystemTest(unittest.TestCase):
    """`docker system prune -f` removes every STOPPED container on the host, and
    every unused network, with no project filter of any kind.

    On 17.08.2026 that deleted two of a customer's Odoo containers: one had been
    stopped by hand a minute earlier for a test, and the prune following the next
    build took it. A container stopped for any unrelated reason goes the same way.
    This repository's own Docker rule forbids exactly that, so the cleanup is
    limited to what a build actually leaves behind.
    """

    def setUp(self):
        self.commands = []
        self.original = udo.run_command
        udo.run_command = self.record

    def tearDown(self):
        udo.run_command = self.original

    def record(self, command, *_args, **_kwargs):
        self.commands.append(command)
        return (True, "Total reclaimed space: 296.4MB\n", 0, 0, 0)

    def test_no_container_is_ever_pruned(self):
        udo.clean_docker_system()
        self.assertTrue(self.commands, "nothing ran at all")
        for command in self.commands:
            self.assertNotIn("system prune", command)
            self.assertNotIn("container prune", command)

    def test_networks_are_left_alone(self):
        """Pruning one frees no space and can take a network an instance needs."""
        udo.clean_docker_system()
        for command in self.commands:
            self.assertNotIn("network prune", command)

    def test_images_and_build_cache_are_still_reclaimed(self):
        """The point of the call is space. The 296MB of that run were image
        layers, so restricting it to images and cache loses nothing."""
        udo.clean_docker_system()
        joined = " ".join(self.commands)
        self.assertIn("docker image prune -f", joined)
        self.assertIn("docker builder prune -f", joined)

    def test_the_build_cache_is_not_pruned_wholesale(self):
        """`-af` would discard the cache that makes a warm build take a second
        instead of half a minute. Only unreferenced entries go."""
        udo.clean_docker_system()
        for command in self.commands:
            self.assertNotIn("prune -af", command)

    def test_a_failing_prune_stops_instead_of_carrying_on(self):
        def failing(command, *_args, **_kwargs):
            self.commands.append(command)
            return (False, "", 0, 0, 1)
        udo.run_command = failing
        _info, _warn, err = udo.clean_docker_system()
        self.assertEqual(len(self.commands), 1, "the second prune should not run")
        self.assertEqual(err, 1)


@unittest.skipUnless(HAS_REAL_YAML, "needs real PyYAML to load a config file from disk")
class MainAgainstARealConfigFileTest(unittest.TestCase):
    """Drives udo.main() end to end against a real YAML file on disk.

    Skipped without real PyYAML: main() cannot get past load_config() to
    reach any of the code these tests are actually about, so there would be
    nothing left to regress-test.
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dockerfile_dir = os.path.join(self.tmp, "build")
        os.makedirs(self.dockerfile_dir)
        self.config_path = os.path.join(self.tmp, "docker2update.yaml")
        # volume already carries --dns so the always-on DNS optimisation step
        # in main() finds nothing to change and never rewrites the file for
        # a reason unrelated to what is under test here.
        self.config_text = (
            "containers:\n"
            "  - container_name: web1\n"
            "    database_name: web1_db\n"
            "    type: F\n"
            "    active: true\n"
            f"    dockerfile_path: {self.dockerfile_dir}\n"
            "    docker_image_name: myodoo:19\n"
            "    port: 8069\n"
            "    longpolling_port: 8072\n"
            "    db_user: ownerp\n"
            "    db_password: secret\n"
            "    db_host: db\n"
            "    volume: \"-v /vol:/vol --dns 1.1.1.1 --dns 8.8.8.8\"\n"
        )
        with open(self.config_path, "w", encoding="utf8") as handle:
            handle.write(self.config_text)

    def test_a_release_file_needs_exactly_one_container(self):
        release = os.path.join(self.tmp, "job.release")
        with open(release, "w", encoding="utf8") as handle:
            handle.write(ReleaseFileTest.VALID)
        self.assertEqual(self.run_main(["--release-file", release]), 1)

    def test_validate_exit_status_is_unaffected_by_sizing(self):
        self.assertEqual(udo.SIZING_ERRORS, 0)
        self.assertEqual(self.run_main(["--validate"]), 0)

    def run_main(self, argv):
        original = sys.argv
        sys.argv = ["update_docker_odoo.py", "-c", self.config_path] + argv
        try:
            return udo.main()
        finally:
            sys.argv = original

    def test_a_type_override_never_reaches_the_config_file_on_disk(self):
        """--type overrides the YAML value for this run only.

        A regression guard for main()/_process_container() ever writing the
        runtime override back into the customer's config - today the
        override lives on a dict copy (see the comment above the override in
        main()) and the file is never touched for it. This is the test that
        would fail the day that stops being true.
        """
        with open(self.config_path, "rb") as handle:
            before = handle.read()

        exit_code = self.run_main(["--type", "M", "--validate"])

        with open(self.config_path, "rb") as handle:
            after = handle.read()

        self.assertEqual(exit_code, 0)
        self.assertEqual(before, after)

    def test_install_modules_is_ignored_by_doup(self):
        """install_modules belongs to the playbook generator; doup neither
        rejects, warns about nor rewrites it."""
        with open(self.config_path, "w", encoding="utf8") as handle:
            handle.write(self.config_text
                         + "    install_modules: [eq_module_a, eq_module_b]\n")
        with open(self.config_path, "rb") as handle:
            before = handle.read()
        self.assertEqual(self.run_main(["--validate"]), 0)
        config = udo.load_config(self.config_path)
        self.assertTrue(udo.validate_container_config(config["containers"][0]))
        with open(self.config_path, "rb") as handle:
            self.assertEqual(handle.read(), before)
        self.assertNotIn("install_modules", inspect.getsource(udo))

    def test_no_cache_reaches_the_module_flag_the_build_reads(self):
        """The flag travels as a module-level global rather than through six
        call levels, so the wiring from argv to that global is the part that
        can silently rot."""
        original = udo.BUILD_NO_CACHE
        try:
            self.assertEqual(self.run_main(["--no-cache", "--validate"]), 0)
            self.assertTrue(udo.BUILD_NO_CACHE)
            self.assertEqual(self.run_main(["--validate"]), 0)
            self.assertFalse(udo.BUILD_NO_CACHE)
        finally:
            udo.BUILD_NO_CACHE = original

    def test_an_unknown_specific_container_exits_non_zero(self):
        # Drives the real unknown-name check in main() rather than
        # re-implementing it: a typo in -s must not look like a successful
        # run that quietly updated nothing.
        exit_code = self.run_main(["-s", "does-not-exist"])
        self.assertNotEqual(exit_code, 0)


class HistoryEntryTest(unittest.TestCase):
    """The mapping from a finished container run to its history line."""

    CONTAINER = {"container_name": "live-odoo", "database_name": "live_db", "type": "F"}

    def entry(self, **kwargs):
        params = dict(container=self.CONTAINER, comment="eq_stock nachgezogen",
                      success=True, warnings=0, errors=0, duration=812.4,
                      log_path="/opt/odoo/live/update_20260811_143207.log")
        params.update(kwargs)
        return udo.history_entry(**params)

    def test_a_clean_run_is_ok(self):
        self.assertEqual(self.entry()["result"], "ok")

    def test_warnings_are_reported_as_such(self):
        self.assertEqual(self.entry(warnings=3)["result"], "warnings")

    def test_errors_outrank_warnings(self):
        self.assertEqual(self.entry(warnings=3, errors=1)["result"], "errors")

    def test_a_failed_run_is_failed_regardless_of_counts(self):
        self.assertEqual(self.entry(success=False, errors=0)["result"], "failed")

    def test_the_fields_the_tui_reads_are_present(self):
        item = self.entry()
        self.assertEqual(item["container"], "live-odoo")
        self.assertEqual(item["database"], "live_db")
        self.assertEqual(item["mode"], "F")
        self.assertEqual(item["comment"], "eq_stock nachgezogen")
        self.assertEqual(item["duration_s"], 812)
        self.assertEqual(item["script_version"], udo.SCRIPT_VERSION)
        self.assertEqual(item["log"], "/opt/odoo/live/update_20260811_143207.log")

    def test_the_timestamp_round_trips_through_the_history_format(self):
        import time as _time
        _time.strptime(self.entry()["ts"], udo.HISTORY_TS_FORMAT)

    def test_a_missing_comment_becomes_an_empty_string(self):
        # json.dumps of None would be 'null' and every reader would need a
        # special case; the empty string is what "no comment" means here.
        self.assertEqual(self.entry(comment=None)["comment"], "")


class ExternalValidationTest(unittest.TestCase):
    """--validate delegates to ownerp_validate.py, and never writes."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    # NOTE: update_docker_odoo.py does 'from os.path import ... isfile ...',
    # so the name to patch is udo.isfile - patching udo.os.path.isfile would
    # leave the module-level name untouched and the test would pass by
    # accident against the real filesystem.

    def test_it_delegates_when_the_validator_sits_beside_the_script(self):
        import subprocess
        from unittest import mock
        recorded = {}

        def fake_run(argv, **kwargs):
            recorded["argv"] = argv
            return subprocess.CompletedProcess(argv, 0)

        with mock.patch.object(udo, "isfile", return_value=True), \
             mock.patch.object(udo.subprocess, "run", side_effect=fake_run):
            handled, code = udo.run_external_validation("/etc/my.yaml")

        self.assertTrue(handled)
        self.assertEqual(code, 0)
        self.assertIn("--update", recorded["argv"])
        self.assertIn("/etc/my.yaml", recorded["argv"])
        self.assertTrue(recorded["argv"][1].endswith("ownerp_validate.py"))

    def test_it_passes_the_validators_exit_code_through(self):
        import subprocess
        from unittest import mock
        with mock.patch.object(udo, "isfile", return_value=True), \
             mock.patch.object(udo.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], 1)):
            handled, code = udo.run_external_validation("/etc/my.yaml")
        self.assertEqual((handled, code), (True, 1))

    def test_it_falls_back_when_the_validator_is_absent(self):
        from unittest import mock
        with mock.patch.object(udo, "isfile", return_value=False):
            handled, code = udo.run_external_validation("/etc/my.yaml")
        self.assertFalse(handled)

    def test_the_validator_is_looked_for_beside_this_script(self):
        self.assertEqual(
            udo.validator_path(),
            os.path.join(os.path.dirname(os.path.abspath(udo.__file__)),
                         "ownerp_validate.py"))


class BuildRetryCommandTest(unittest.TestCase):
    """The retry exists for hollow layers, which live in the cache the first
    attempt just wrote. On a customer server on 26.08.2026 the retry finished
    in 0 s and produced the same unusable image - twice."""

    def test_the_first_attempt_uses_the_cache(self):
        command = udo.build_command_for_attempt("odoo/test", 1)
        self.assertNotIn("--no-cache", command)
        self.assertNotIn("--pull", command)

    def test_the_retry_builds_from_scratch(self):
        command = udo.build_command_for_attempt("odoo/test", 2)
        self.assertIn("--no-cache", command)
        self.assertIn("--pull", command)

    def test_the_first_attempt_honours_the_configured_cache_flag(self):
        command = udo.build_command_for_attempt("odoo/test", 1, cache_arg="--no-cache ")
        self.assertIn("--no-cache", command)

    def test_the_retry_does_not_duplicate_the_cache_flag(self):
        command = udo.build_command_for_attempt("odoo/test", 2, cache_arg="--no-cache ")
        self.assertEqual(command.count("--no-cache"), 1)

    def test_proxy_build_args_survive_both_attempts(self):
        for attempt in (1, 2):
            with self.subTest(attempt=attempt):
                command = udo.build_command_for_attempt(
                    "odoo/test", attempt, proxy_build_args="--build-arg HTTP_PROXY=x ")
                self.assertIn("--build-arg HTTP_PROXY=x", command)

    def test_the_image_is_tagged_and_the_context_is_the_current_directory(self):
        for attempt in (1, 2):
            with self.subTest(attempt=attempt):
                command = udo.build_command_for_attempt("odoo/test", attempt)
                self.assertIn("-t odoo/test", command)
                self.assertTrue(command.rstrip().endswith(" ."))


class BuildBeforeSwapTest(unittest.TestCase):
    """Build first, swap afterwards (v5.27.0). On the demo server on 20.11.2026
    a download dropped for seconds during the build of kpi18; the container
    and its image had already been removed, so the instance stayed down until
    it was rebuilt by hand. The old container now keeps running until a new
    image has built and passed verification."""

    def setUp(self):
        self.commands = []
        self.original = udo.run_command

    def tearDown(self):
        udo.run_command = self.original

    def fake_docker(self, ok=True):
        def run_command(command, *_args, **_kwargs):
            self.commands.append(command)
            return (ok, "", 0, 0, 0)
        udo.run_command = run_command

    def test_the_candidate_tag_replaces_no_tag(self):
        self.assertEqual(udo.candidate_image("odoo/kpi18"), "odoo/kpi18:doup-candidate")

    def test_the_candidate_tag_replaces_an_existing_tag(self):
        self.assertEqual(udo.candidate_image("odoo/live:18"), "odoo/live:doup-candidate")

    def test_a_registry_port_is_not_taken_for_a_tag(self):
        self.assertEqual(udo.candidate_image("registry:5000/odoo/live"),
                         "registry:5000/odoo/live:doup-candidate")

    def test_promotion_tags_the_image_and_drops_only_the_candidate_name(self):
        self.fake_docker(ok=True)
        promoted, problem = udo.promote_candidate_image(
            "odoo/kpi18:doup-candidate", "odoo/kpi18")
        self.assertTrue(promoted)
        self.assertEqual(problem, "")
        self.assertEqual(self.commands, [
            "docker tag odoo/kpi18:doup-candidate odoo/kpi18",
            "docker rmi odoo/kpi18:doup-candidate",
        ])

    def test_a_failed_tag_keeps_the_candidate_and_says_so(self):
        self.fake_docker(ok=False)
        promoted, problem = udo.promote_candidate_image(
            "odoo/kpi18:doup-candidate", "odoo/kpi18")
        self.assertFalse(promoted)
        self.assertIn("odoo/kpi18", problem)
        self.assertEqual(len(self.commands), 1, "nothing may be removed after a failed tag")

    def source(self):
        return inspect.getsource(udo._process_container)

    def test_the_old_image_is_never_removed_by_name(self):
        self.assertNotIn("docker rmi {image}", self.source())

    def test_build_and_verification_come_before_the_old_container_is_stopped(self):
        source = self.source()
        stop_at = source.index('f"docker stop {container_name}"')
        self.assertLess(source.index("build_command_for_attempt(candidate"), stop_at)
        self.assertLess(source.index("verify_built_image(candidate)"), stop_at)
        self.assertLess(source.index("promote_candidate_image(candidate, image)"), stop_at)

    def test_the_build_targets_the_candidate_not_the_live_tag(self):
        self.assertNotIn("build_command_for_attempt(image", self.source())

    def test_a_failed_build_tells_the_operator_the_instance_was_kept(self):
        self.assertIn("BUILD_FAILED_KEPT_ADVICE", self.source())
        text = udo.BUILD_FAILED_KEPT_ADVICE.format(container="kpi18-odoo")
        self.assertIn("kpi18-odoo", text)
        self.assertIn("NOT updated", text)


class ProxyRunArgsTest(unittest.TestCase):
    """The proxy reached wget and docker build, but never the running Odoo:
    docker run only forwarded PGPASSWORD, so publisher_warranty could not reach
    the maintenance server on a proxy-only host (14.09.2026)."""

    PROXY = {
        "http_proxy": "http://proxy.example:8080",
        "https_proxy": "http://proxy.example:8080",
        "no_proxy": "localhost,127.0.0.1,.example",
    }

    def test_no_proxy_means_no_run_args(self):
        self.assertEqual(udo.build_proxy_run_args(None), "")
        self.assertEqual(udo.build_proxy_run_args({}), "")

    def test_every_variable_goes_in_lower_and_upper_case(self):
        args = udo.build_proxy_run_args(self.PROXY)
        for key, value in self.PROXY.items():
            self.assertIn(f'-e {key}="{value}"', args)
            self.assertIn(f'-e {key.upper()}="{value}"', args)

    def test_the_result_can_be_pasted_before_the_next_flag(self):
        args = udo.build_proxy_run_args(self.PROXY)
        self.assertTrue(args.endswith(" "))
        self.assertFalse(args.startswith(" "))

    def test_options_never_become_environment_variables(self):
        args = udo.build_proxy_run_args(dict(self.PROXY, bypass_intranet=False))
        self.assertNotIn("bypass_intranet", args)
        env = udo.build_proxy_env(dict(self.PROXY, bypass_intranet=False))
        self.assertNotIn("bypass_intranet", env)
        self.assertNotIn("BYPASS_INTRANET", env)


class IntranetNoProxyTest(unittest.TestCase):
    """Everything in the intranet bypasses the proxy, by default.

    A domain suffix in no_proxy does not cover an IP address: at a customer
    the FastReport API is configured as http://192.168.1.50:8899, `.intra…` was
    listed, the IP was not, and every report failed with 503 from the proxy
    (14.09.2026). Listing IPs by hand is the wrong tool - the private ranges,
    the host's own addresses and its DNS search domains are known.
    """

    PROXY = {
        "http_proxy": "http://proxy.example:8080",
        "https_proxy": "http://proxy.example:8080",
        "no_proxy": "localhost,127.0.0.1,.local",
    }

    def setUp(self):
        self._addresses = udo.host_ipv4_addresses
        self._domains = udo.host_search_domains
        udo.host_ipv4_addresses = lambda: ["192.168.1.50", "192.168.1.51"]
        udo.host_search_domains = lambda: ["intra.example"]

    def tearDown(self):
        udo.host_ipv4_addresses = self._addresses
        udo.host_search_domains = self._domains

    def entries(self, settings, container=None):
        return udo.augment_no_proxy(settings, container)["no_proxy"].split(",")

    def test_no_proxy_means_nothing_to_extend(self):
        self.assertIsNone(udo.augment_no_proxy(None, {}))
        self.assertEqual(udo.augment_no_proxy({}, {}), {})

    def test_loopback_and_the_private_ranges_are_added(self):
        kept = self.entries(self.PROXY)
        for entry in ("localhost", "127.0.0.1", "::1", ".local",
                      "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"):
            self.assertIn(entry, kept)

    def test_the_hosts_own_addresses_are_added_explicitly(self):
        # CIDR is understood by requests but not by wget or urllib - the
        # addresses of the machine itself go in verbatim so that the usual
        # "FastReport next to Odoo" case works in every library.
        kept = self.entries(self.PROXY)
        self.assertIn("192.168.1.50", kept)
        self.assertIn("192.168.1.51", kept)

    def test_the_hosts_search_domains_are_added_as_suffixes(self):
        self.assertIn(".intra.example", self.entries(self.PROXY))

    def test_dns_search_from_the_container_volume_string_counts_too(self):
        container = {"volume": "--network net --dns 192.168.1.1 --dns-search intra.example.com -v /a:/b"}
        self.assertIn(".intra.example.com", self.entries(self.PROXY, container))
        container = {"volume": "--dns-search=other.zone"}
        self.assertIn(".other.zone", self.entries(self.PROXY, container))

    def test_yaml_entries_survive_first_and_duplicates_collapse(self):
        settings = dict(self.PROXY, no_proxy="localhost,.intra.example,10.0.0.0/8,fr-server")
        kept = self.entries(settings)
        self.assertEqual(kept[0], "localhost")
        self.assertIn("fr-server", kept)
        self.assertEqual(kept.count("localhost"), 1)
        self.assertEqual(kept.count(".intra.example"), 1)
        self.assertEqual(kept.count("10.0.0.0/8"), 1)

    def test_a_missing_no_proxy_still_gets_the_intranet(self):
        settings = {"http_proxy": "http://proxy.example:8080"}
        self.assertIn("10.0.0.0/8", self.entries(settings))

    def test_bypass_intranet_false_leaves_the_list_alone(self):
        for off in (False, "false", "no", 0):
            with self.subTest(value=off):
                settings = dict(self.PROXY, bypass_intranet=off)
                self.assertEqual(udo.augment_no_proxy(settings, {})["no_proxy"], self.PROXY["no_proxy"])

    def test_the_other_settings_are_untouched(self):
        result = udo.augment_no_proxy(self.PROXY, {})
        self.assertEqual(result["http_proxy"], self.PROXY["http_proxy"])
        self.assertEqual(result["https_proxy"], self.PROXY["https_proxy"])
        self.assertEqual(self.PROXY["no_proxy"], "localhost,127.0.0.1,.local")  # input not mutated

    def test_the_option_is_carried_out_of_the_yaml_block(self):
        config = {"defaults": {"proxy": dict(self.PROXY, bypass_intranet=False)}}
        resolved = udo.resolve_proxy_settings(config, {})
        self.assertIs(resolved.get("bypass_intranet"), False)
        self.assertEqual(resolved["no_proxy"], self.PROXY["no_proxy"])


class DnsSearchFromVolumeTest(unittest.TestCase):
    def test_both_spellings_and_several_zones(self):
        self.assertEqual(
            udo.dns_search_from_volume("--dns-search a.zone --dns-search=b.zone -v /x:/y"),
            ["a.zone", "b.zone"])

    def test_nothing_without_the_flag(self):
        self.assertEqual(udo.dns_search_from_volume("--network net -v /x:/y"), [])
        self.assertEqual(udo.dns_search_from_volume(""), [])
        self.assertEqual(udo.dns_search_from_volume(None), [])


class BuilderCachePruneTest(unittest.TestCase):
    """--no-cache tells Docker not to USE the cache; it does not remove it.
    On 26.08.2026 clearing it first was what made the difference."""

    def setUp(self):
        self.commands = []
        self.result = (True, "Total reclaimed space: 4.2GB\n", 0, 0, 0)
        self.original = udo.run_command
        udo.run_command = self.record

    def tearDown(self):
        udo.run_command = self.original

    def record(self, command, *_args, **_kwargs):
        self.commands.append(command)
        return self.result

    def test_it_prunes_the_whole_builder_cache(self):
        udo.drop_builder_cache_before_retry()
        self.assertEqual(self.commands, ["docker builder prune -af"])

    def test_no_container_or_image_is_touched(self):
        """A build leaves cache behind; a stopped container is someone's work."""
        udo.drop_builder_cache_before_retry()
        for command in self.commands:
            self.assertNotIn("system prune", command)
            self.assertNotIn("container prune", command)
            self.assertNotIn("image prune", command)

    def test_a_failing_prune_does_not_stop_the_retry(self):
        """The retry is the point; the prune only improves its odds."""
        self.result = (False, "permission denied", 0, 0, 1)
        info, warn, err = udo.drop_builder_cache_before_retry()
        self.assertEqual((info, warn, err), (0, 0, 1))

    def test_it_reports_the_counts_for_the_run_statistics(self):
        self.result = (True, "", 3, 2, 1)
        self.assertEqual(udo.drop_builder_cache_before_retry(), (3, 2, 1))


if __name__ == "__main__":
    unittest.main()


class OdooLoadFailureTest(unittest.TestCase):
    """Exit status 0 is not proof that Odoo loaded the database.

    On 30.09.2026 a customer server reported 'update odoo ... ok' and
    'successful updates 1' while the update run had logged 'Failed to
    initialize database': the image's entrypoint dropped Odoo's exit status.
    The entrypoint is fixed (bin/boot 2.5.0 / 2.8.0), but an image built with
    an older one is still out there, so the runner reads the output as well.
    """

    FAILED = ("echo '2026-09-30 13:45:50,149 15 CRITICAL prod odoo.service.server: "
              "Failed to initialize database `prod`.' 1>&2")

    def run_quiet(self, command, **kwargs):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            return udo.run_command(command, show_output=False, filter_output=True, **kwargs)

    def test_a_load_failure_fails_the_step_despite_exit_zero(self):
        result = self.run_quiet(self.FAILED, fail_markers=udo.ODOO_LOAD_FAILURE_MARKERS)
        self.assertFalse(result[0])
        self.assertGreaterEqual(result[4], 1)

    def test_the_registry_message_counts_too(self):
        command = "echo '13:45:50 15 ERROR prod odoo.registry: Failed to load registry'"
        self.assertFalse(self.run_quiet(command, fail_markers=udo.ODOO_LOAD_FAILURE_MARKERS)[0])

    def test_a_clean_run_stays_successful(self):
        command = "echo '13:45:50 15 INFO prod odoo.modules.loading: Modules loaded.'"
        self.assertTrue(self.run_quiet(command, fail_markers=udo.ODOO_LOAD_FAILURE_MARKERS)[0])

    def test_steps_that_did_not_ask_are_not_affected(self):
        # docker build output may quote such a line from a test log; only the
        # Odoo runs are judged by it.
        self.assertTrue(self.run_quiet(self.FAILED)[0])

    def test_a_real_failure_keeps_its_own_path(self):
        result = self.run_quiet("exit 3", fail_markers=udo.ODOO_LOAD_FAILURE_MARKERS)
        self.assertFalse(result[0])

    def test_every_odoo_run_is_judged_by_its_output(self):
        # The neutralize run takes the load markers directly; the two update
        # runs (types F and N) take them through update_fail_markers(), which
        # adds the unknown-module marker when --modules/--install is given.
        with open(udo.__file__, encoding="utf8") as handle:
            source = handle.read()
        self.assertEqual(source.count("fail_markers=ODOO_LOAD_FAILURE_MARKERS"), 1)
        self.assertEqual(source.count("fail_markers=update_fail_markers()"), 2)
        for marker in udo.ODOO_LOAD_FAILURE_MARKERS:
            self.assertIn(marker, udo.update_fail_markers())


class ModuleProgressTest(unittest.TestCase):
    """The quiet update display shows how far the module update is."""

    LINE = "13:45:50    15 INFO  prod odoo.modules.loading: Loading module {} ({}/{})"

    def fed(self, *steps):
        progress = udo.ModuleProgress()
        for name, index, total in steps:
            progress.feed(self.LINE.format(name, index, total))
        return progress

    def test_nothing_is_rendered_before_the_first_module(self):
        progress = udo.ModuleProgress()
        progress.feed("13:45:50    15 INFO  prod odoo.modules.loading: loading 345 modules...")
        self.assertIsNone(progress.render("Updating database prod", "|", 120))

    def test_the_lone_base_pass_is_not_a_full_bar(self):
        progress = self.fed(("base", 1, 1))
        self.assertIsNone(progress.render("Updating database prod", "|", 120))

    def test_counter_module_name_and_bar_are_shown(self):
        progress = self.fed(("base", 1, 1), ("sale", 13, 48))
        text = progress.render("Updating database prod", "/", 120)
        self.assertIn("13/48", text)
        self.assertIn("sale", text)
        # twelve of 48 modules are finished: a quarter of the bar
        self.assertEqual(text.count("█"), udo.ModuleProgress.BAR_WIDTH // 4)
        self.assertEqual(text.count("░"), udo.ModuleProgress.BAR_WIDTH * 3 // 4)

    def test_the_bar_fills_only_when_odoo_reports_the_modules_loaded(self):
        progress = self.fed(("sale", 48, 48))
        self.assertIn("░", progress.render("Updating", "|", 120))
        progress.feed("13:45:50    15 INFO  prod odoo.modules.loading: Modules loaded.")
        text = progress.render("Updating", "|", 120)
        self.assertNotIn("░", text)
        self.assertIn("48/48", text)
        self.assertIn("finishing", text)

    def test_a_grown_module_graph_raises_the_total(self):
        progress = self.fed(("sale", 40, 48), ("late_module", 49, 50))
        self.assertIn("49/50", progress.render("Updating", "|", 120))

    def test_the_line_never_exceeds_the_terminal_width(self):
        progress = self.fed(("a_module_with_a_remarkably_long_technical_name", 13, 48))
        for columns in (200, 80, 60, 45, 30, 12, 1):
            text = progress.render("Updating database production", "|", columns)
            self.assertLessEqual(len(text), max(columns - 1, 1), columns)
        self.assertIn("13/48", progress.render("Updating database production", "|", 50))

    def test_ascii_bar_for_a_terminal_without_unicode(self):
        progress = self.fed(("sale", 13, 48))
        text = progress.render("Updating", "|", 120, unicode_ok=False)
        self.assertTrue(text.isascii())
        self.assertIn("#", text)

    def test_run_command_feeds_the_tracker_from_filtered_info_lines(self):
        import contextlib
        import io
        progress = udo.ModuleProgress()
        command = ("echo '2026-09-30 13:45:50,149 15 INFO prod odoo.modules.loading: "
                   "Loading module sale (13/48)' 1>&2")
        screen = io.StringIO()
        with contextlib.redirect_stdout(screen):
            result = udo.run_command(command, show_output=False, filter_output=True,
                                     progress_tracker=progress)
        self.assertTrue(result[0])
        self.assertEqual((progress.index, progress.total, progress.name), (13, 48, "sale"))
        # the line itself stays off the quiet screen
        self.assertNotIn("Loading module", screen.getvalue())

    def test_both_update_runs_pass_a_tracker(self):
        with open(udo.__file__, encoding="utf8") as handle:
            source = handle.read()
        self.assertEqual(source.count("progress_tracker=ModuleProgress()"), 2)


class ArchiveProgressTest(unittest.TestCase):
    """The cache step shows how many release archives are still to be fetched.

    On a first run the host cache is empty and 'cache release archives' loads
    the whole release; without a display that looked like a hang.
    """

    def fed(self, *steps):
        progress = udo.ArchiveProgress()
        for name, index, total in steps:
            progress.feed(f"Fetching {name} ({index}/{total})")
        return progress

    def test_nothing_is_rendered_while_no_archive_is_fetched(self):
        progress = udo.ArchiveProgress()
        progress.feed("Fetching 12 of 40 archive(s) from the release server")
        progress.feed("Cached: mod_a.zip")
        self.assertIsNone(progress.render("  cache release archives", "|", 120))

    def test_counter_says_how_many_are_left(self):
        progress = self.fed(("mod_a.zip", 1, 12), ("mod_b.zip", 4, 12))
        text = progress.render("  cache release archives", "|", 120)
        self.assertIn("3/12, 9 left", text)
        self.assertIn("mod_b.zip", text)
        # three of twelve archives are in: a quarter of the bar
        self.assertEqual(text.count("█"), udo.ArchiveProgress.BAR_WIDTH // 4)

    def test_a_single_archive_is_shown(self):
        # Unlike Odoo's lone 'base (1/1)' pass, one archive is a real download
        text = self.fed(("odoo-kernel-19.0.zip", 1, 1)).render("  cache", "|", 120)
        self.assertIn("0/1, 1 left", text)

    def test_the_line_never_exceeds_the_terminal_width(self):
        progress = self.fed(("eq_a_module_with_a_remarkably_long_technical_name.zip", 13, 345))
        for columns in (200, 80, 60, 45, 30, 12, 1):
            text = progress.render("  cache release archives", "|", columns)
            self.assertLessEqual(len(text), max(columns - 1, 1), columns)

    def test_run_command_feeds_the_tracker_and_keeps_the_screen_quiet(self):
        import contextlib
        import io
        progress = udo.ArchiveProgress()
        command = "printf 'Fetching mod_a.zip (1/2)\\nCached: mod_a.zip\\nFetching mod_b.zip (2/2)\\n'"
        screen = io.StringIO()
        with contextlib.redirect_stdout(screen):
            result = udo.run_command(command, show_output=False, filter_output=True,
                                     progress_tracker=progress)
        self.assertTrue(result[0])
        self.assertEqual((progress.index, progress.total, progress.name), (2, 2, "mod_b.zip"))
        self.assertNotIn("Fetching", screen.getvalue())

    def test_the_cache_step_shows_progress_and_reads_unbuffered(self):
        with open(udo.__file__, encoding="utf8") as handle:
            source = handle.read()
        step = source[source.index('"cache release archives",'):]
        step = step[:step.index("total_info += info")]
        self.assertIn("python3 -u {cache_script} sync", step)
        self.assertIn("show_progress=True", step)
        self.assertIn("progress_tracker=ArchiveProgress()", step)


class ReleaseVersionTest(unittest.TestCase):
    """odoo_version in docker2update.yaml must match the release it builds.

    The value picks the folder the build scripts are copied from. A v19
    release configured as "18" built with the scripts of version 18, and
    nothing said so (30.09.2026).
    """

    RELEASE_19 = (
        "https://rm.example.com/19.0\n"
        "registry.example.com/odoo-base:19\n"
        "odoo-kernel-19.0.-26.09.29.zip\n"
        "web_19.0.1.8.38.zip\n"
    )

    def setUp(self):
        self.build = tempfile.mkdtemp()
        self.sources = tempfile.mkdtemp()
        for name in ("v16-odoo", "v18-odoo", "v19-odoo"):
            os.makedirs(os.path.join(self.sources, name))

    def release(self, content):
        with open(os.path.join(self.build, "release.file"), "w", encoding="utf8") as handle:
            handle.write(content)

    def problem(self, configured):
        return udo.release_version_problem(configured, self.build, self.sources, "live-odoo")

    def test_the_kernel_archive_names_the_version(self):
        self.release(self.RELEASE_19)
        self.assertEqual(udo.release_odoo_version(self.build), "19")

    def test_the_url_is_the_fallback(self):
        self.release("https://rm.example.com/18.0/\nimage\ncustom-kernel.zip\n")
        self.assertEqual(udo.release_odoo_version(self.build), "18")

    def test_blank_lines_and_spaces_are_tolerated(self):
        self.release("\nhttps://rm.example.com/x , y\n\nimage\n odoo-kernel-16.0.-26.01.02.zip \n")
        self.assertEqual(udo.release_odoo_version(self.build), "16")

    def test_no_statement_without_a_readable_release(self):
        self.assertEqual(udo.release_odoo_version(self.build), "")
        self.release("")
        self.assertEqual(udo.release_odoo_version(self.build), "")
        self.release("False\nimage\nFalse\n")
        self.assertEqual(udo.release_odoo_version(self.build), "")
        self.assertIsNone(self.problem("18"))

    def test_the_wrong_version_is_an_error_when_the_right_scripts_exist(self):
        self.release(self.RELEASE_19)
        level, message = self.problem("18")
        self.assertEqual(level, "ERROR")
        self.assertIn('odoo_version "18"', message)
        self.assertIn("Odoo 19", message)
        self.assertIn("live-odoo", message)

    def test_matching_versions_are_fine_in_every_spelling(self):
        self.release(self.RELEASE_19)
        for configured in ("19", 19, "19.0", " 19 "):
            self.assertIsNone(self.problem(configured), configured)

    def test_a_version_without_its_own_scripts_is_only_a_warning(self):
        # There is no v17-odoo folder: such an instance has to borrow the
        # scripts of a neighbouring version, so a difference is no proof of a mistake.
        self.release("https://rm.example.com/17.0\nimage\nodoo-kernel-17.0.-26.09.29.zip\n")
        level, message = self.problem("16")
        self.assertEqual(level, "WARNING")
        self.assertIn("Odoo 17", message)

    def test_an_unset_version_is_left_alone(self):
        self.release(self.RELEASE_19)
        self.assertIsNone(self.problem(""))
        self.assertIsNone(self.problem(None))

    def test_the_check_runs_before_anything_is_stopped_or_removed(self):
        with open(udo.__file__, encoding="utf8") as handle:
            source = handle.read()
        check = source.index("mismatch = release_version_problem(")
        self.assertLess(source.index('"release manager", f"python3 {check_script_name}"'), check)
        self.assertLess(check, source.index('(f"stop {container_name}", f"docker stop {container_name}")'))


class ReleaseFileTest(unittest.TestCase):
    """--release-file (5.25.0): a release handed over by the pull update."""

    VALID = (
        "https://modules.example.invalid/19.0\n"
        "myodoo/prepare-v19:26.10.13-3.12.15\n"
        "odoo-kernel-19.0.-26.10.11.zip\n"
        "\n"
        "account-19.0.1.2.3.zip\n"
    )

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.release = os.path.join(self.tmp, "job.release")
        self.cwd = os.getcwd()
        os.chdir(self.tmp)
        with open("Dockerfile", "w", encoding="utf8") as handle:
            handle.write("FROM myodoo/prepare-v19:old\n# x\n# y\n# Date 01.01.2026\nRUN true\n")

    def tearDown(self):
        os.chdir(self.cwd)

    def write(self, text):
        with open(self.release, "w", encoding="utf8") as handle:
            handle.write(text)
        return self.release

    def test_a_valid_release_is_accepted(self):
        self.assertIsNone(udo.release_file_problem(self.write(self.VALID)))

    def test_paths_and_bad_lines_are_refused(self):
        bad = {
            "path in a module line": self.VALID + "../../etc/passwd.zip\n",
            "not a zip": self.VALID + "account.tar\n",
            "no base url": self.VALID.replace("https://modules.example.invalid/19.0", "modules"),
            "bad image": self.VALID.replace("myodoo/prepare-v19:26.10.13-3.12.15", "myodoo prepare"),
            "too short": "https://modules.example.invalid/19.0\nmyodoo/x:1\n",
        }
        for label, text in bad.items():
            self.assertIsNotNone(udo.release_file_problem(self.write(text)), label)
        self.assertEqual(udo.release_file_problem(os.path.join(self.tmp, "missing")), "file not found")

    def test_apply_sets_the_image_and_keeps_the_old_release(self):
        with open("release.file", "w", encoding="utf8") as handle:
            handle.write("old\n")
        self.assertIsNone(udo.apply_release_file(self.write(self.VALID)))
        self.assertEqual(read("release.file"), self.VALID)
        dockerfile = read("Dockerfile").split("\n")
        self.assertEqual(dockerfile[0], "FROM myodoo/prepare-v19:26.10.13-3.12.15")
        self.assertEqual(dockerfile[3], "# Date " + time.strftime("%d.%m.%Y"))
        self.assertEqual(dockerfile[4], "RUN true")
        kept = [name for name in os.listdir(".") if name.startswith("release.file-")]
        self.assertEqual(len(kept), 1)
        self.assertEqual(read(kept[0]), "old\n")

    def test_apply_refuses_without_touching_anything(self):
        before = read("Dockerfile")
        self.assertIsNotNone(udo.apply_release_file(self.write(self.VALID + "../evil.zip\n")))
        self.assertEqual(read("Dockerfile"), before)
        self.assertFalse(os.path.exists("release.file"))


CONF_V18 = (
    "[options]\n"
    "workers = 3\n"
    "max_cron_threads = 2\n"
    "limit_memory_soft = 2147483648\n"
    "limit_memory_hard = 2684354560\n"
    "db_maxconn = 64\n"
    "limit_memory_soft_gevent = 2147483648\n"
    "limit_memory_hard_gevent = 2684354560\n"
    "db_maxconn_gevent = 64\n"
)


class FakeDocker:
    """Answers the docker calls of the sizing PostgreSQL step."""

    def __init__(self, pgdata, odoo_running=False, show=None, odoo_inspect=None):
        self.pgdata = pgdata
        self.odoo_running = odoo_running
        self.odoo_inspect = odoo_inspect  # fixed (code, text) for the Odoo container
        self.show = show              # None: echo the value from postgresql.conf
        self.calls = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        if argv[:2] == ["docker", "inspect"]:
            if "{{json .Mounts}}" in argv:
                return 0, json.dumps([{"Destination": "/var/lib/postgresql/data",
                                       "Source": self.pgdata}])
            if argv[-1] == "live-odoo":
                if self.odoo_inspect is not None:
                    return self.odoo_inspect
                return 0, "true" if self.odoo_running else "false"
            return 0, "true"
        if argv[:2] == ["docker", "exec"] and "psql" in argv:
            query = argv[-1]
            if query.startswith("SHOW "):
                key = query[5:]
                if self.show is not None:
                    return 0, self.show
                with open(os.path.join(self.pgdata, "postgresql.conf"), encoding="utf8") as fh:
                    for line in fh:
                        if line.split("=")[0].strip() == key:
                            return 0, line.split("=", 1)[1].split("#")[0].strip().strip("'")
                return 0, ""
            return 0, ""
        return 0, ""

    def restarted(self):
        return [c for c in self.calls if c[:2] == ["docker", "restart"]]


class SizingStepsTest(unittest.TestCase):
    """doup applies the sizing block to odoo.conf and PostgreSQL, and never aborts."""

    HW = None

    def setUp(self):
        self.sizing = udo.sizing_module()
        self.assertIsNotNone(self.sizing)
        self.HW = self.sizing.Hardware(4, 16 * 1024)
        self.tmp = tempfile.mkdtemp()
        self.source = os.path.join(self.tmp, "Dockerfiles")
        os.makedirs(os.path.join(self.source, "v18-odoo"))
        with open(os.path.join(self.source, "v18-odoo", "odoo.conf"), "w", encoding="utf8") as fh:
            fh.write(CONF_V18)
        udo.RUN_ISSUES.clear()
        udo.SIZING_PLAN.clear()
        udo.SIZING_ERRORS = 0
        self.addCleanup(udo.RUN_ISSUES.clear)
        self.addCleanup(udo.SIZING_PLAN.clear)
        self.addCleanup(setattr, udo, "SIZING_ERRORS", 0)

    def container(self, name, sizing=None, active=True, conf=CONF_V18, db_host="live-db"):
        build = os.path.join(self.tmp, name)
        os.makedirs(build, exist_ok=True)
        if conf is not None:
            mode = "wb" if isinstance(conf, bytes) else "w"
            with open(os.path.join(build, "odoo.conf"), mode,
                      **({} if mode == "wb" else {"encoding": "utf8"})) as fh:
                fh.write(conf)
        entry = {"container_name": name, "odoo_version": "18", "dockerfile_path": build,
                 "db_host": db_host, "db_user": "odoo", "active": active}
        if sizing is not None:
            entry["sizing"] = sizing
        return entry

    def conf_of(self, container):
        return read(os.path.join(container["dockerfile_path"], "odoo.conf"))

    def run_odoo(self, container, everything, hardware="default"):
        hardware = self.HW if hardware == "default" else hardware
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            counts = udo.run_sizing_odoo(container, everything, container["dockerfile_path"],
                                         self.source, hardware=hardware)
        return counts, out.getvalue()

    def test_no_sizing_block_prints_nothing_and_changes_nothing(self):
        live = self.container("live-odoo")
        before = self.conf_of(live)
        counts, out = self.run_odoo(live, [live])
        self.assertEqual(counts, (0, 0, 0))
        self.assertEqual(self.conf_of(live), before)
        self.assertEqual(out, "")

    def test_template_values_are_rewritten_for_the_named_instance_only(self):
        live = self.container("live-odoo", {"profile": "live"})
        test = self.container("test-odoo", {"profile": "test"})
        test_before = self.conf_of(test)
        counts, out = self.run_odoo(live, [live, test])
        self.assertEqual(counts[2], 0)
        self.assertIn("workers = 5", self.conf_of(live))
        self.assertEqual(self.conf_of(test), test_before)
        self.assertIn("sizing odoo.conf", out)

    def test_hand_edit_is_reported_and_kept(self):
        live = self.container("live-odoo", {"profile": "live"},
                              conf=CONF_V18.replace("workers = 3", "workers = 8"))
        test = self.container("test-odoo", {"profile": "test"})
        counts, out = self.run_odoo(live, [live, test])
        self.assertEqual(counts[2], 0)
        self.assertEqual(udo.SIZING_ERRORS, 0)
        self.assertIn("workers = 8", self.conf_of(live))
        self.assertIn("workers: hand 8, recommended 5 - unchanged", out)

    def test_over_budget_is_a_warning_and_still_applies(self):
        self.HW = self.sizing.Hardware(2, 4 * 1024)
        live = self.container("live-odoo", {"profile": "live"})
        test = self.container("test-odoo", {"profile": "test"})
        counts, out = self.run_odoo(live, [live, test])
        self.assertEqual(counts[2], 0)
        self.assertEqual(udo.SIZING_ERRORS, 0)
        self.assertIn("workers = 2", self.conf_of(live))
        self.assertIn("over budget", out)
        levels = [level for _, level, _ in udo.RUN_ISSUES]
        self.assertTrue(levels and set(levels) == {"WARNING"})
        self.assertEqual(counts[1], len(levels))

    def test_unreadable_conf_is_an_error_line_not_an_abort(self):
        bad = b"[options]\nworkers = \xff\xfe\n"
        live = self.container("live-odoo", {"profile": "live"}, conf=bad)
        counts, out = self.run_odoo(live, [live])
        self.assertEqual(counts[2], 1)
        self.assertEqual(udo.SIZING_ERRORS, 1)
        with open(os.path.join(live["dockerfile_path"], "odoo.conf"), "rb") as fh:
            self.assertEqual(fh.read(), bad)
        self.assertEqual([level for _, level, _ in udo.RUN_ISSUES], ["ERROR"])

    def test_unreadable_hardware_is_an_error_not_an_exception(self):
        live = self.container("live-odoo", {"profile": "live"})
        before = self.conf_of(live)
        with mock.patch.object(self.sizing, "probe_hardware",
                               side_effect=self.sizing.SizingError("no /proc")):
            counts, _ = self.run_odoo(live, [live], hardware=None)
        self.assertEqual(counts[2], 1)
        self.assertEqual(udo.SIZING_ERRORS, 1)
        self.assertEqual(self.conf_of(live), before)

    def test_missing_odoo_conf_and_missing_module_are_errors_not_exceptions(self):
        live = self.container("live-odoo", {"profile": "live"}, conf=None)
        counts, _ = self.run_odoo(live, [live])
        self.assertEqual(counts[2], 1)
        self.assertEqual(udo.SIZING_ERRORS, 1)
        other = self.container("other-odoo", {"profile": "live"})
        with mock.patch.object(udo, "sizing_module", return_value=None):
            counts, _ = self.run_odoo(other, [other])
        self.assertEqual(counts[2], 1)
        self.assertEqual(udo.SIZING_ERRORS, 2)

    def test_parked_entries_do_not_consume_budget(self):
        live = self.container("live-odoo", {"profile": "live"})
        parked = self.container("test-odoo", {"profile": "test"}, active=False)
        self.run_odoo(live, [live, parked])
        self.assertIn("workers = 8", self.conf_of(live))

    def test_sizing_runs_between_cache_sync_and_stop(self):
        source = inspect.getsource(udo._process_container)
        odoo_at = source.index("run_sizing_odoo(")
        self.assertGreater(odoo_at, source.index('"cache release archives"'))
        self.assertLess(odoo_at, source.index('f"stop {container_name}"'))
        # PostgreSQL restarts only while Odoo is down: after the old container
        # was removed (which since v5.27.0 follows the build) and before the
        # new image's first run.
        pg_at = source.index("run_sizing_postgres(")
        self.assertGreater(pg_at, source.index('f"docker rm {container_name}"'))
        self.assertLess(pg_at, source.index("align_data_ownership(image, volume)"))

    # --- PostgreSQL step ---------------------------------------------------

    def pg_setup(self, **kwargs):
        pgdata = os.path.join(self.tmp, "pgdata")
        os.makedirs(pgdata, exist_ok=True)
        with open(os.path.join(pgdata, "postgresql.conf"), "w", encoding="utf8") as fh:
            fh.write("shared_buffers = 1GB\neffective_cache_size = 3GB\n"
                     "work_mem = 4MB\nmaintenance_work_mem = 512MB\nmax_connections = 100\n")
        live = self.container("live-odoo", {"profile": "live"})
        self.run_odoo(live, [live])
        udo.RUN_ISSUES.clear()
        return live, pgdata, FakeDocker(pgdata, **kwargs)

    def run_pg(self, container, runner, everything=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            counts = udo.run_sizing_postgres(container, "odoo", runner=runner,
                                             all_containers=everything)
        return counts, out.getvalue()

    def test_postgres_step_never_restarts_while_odoo_still_runs(self):
        live, pgdata, docker = self.pg_setup(odoo_running=True)
        counts, _ = self.run_pg(live, docker)
        self.assertEqual(docker.restarted(), [])
        self.assertEqual(counts[1], 1)
        self.assertEqual(counts[2], 0)

    def test_removed_odoo_container_lets_the_postgres_step_proceed(self):
        live, pgdata, docker = self.pg_setup(
            odoo_inspect=(1, "Error: No such object: live-odoo"))
        counts, _ = self.run_pg(live, docker)
        self.assertEqual(counts[1:], (0, 0))
        self.assertIn(["docker", "restart", "-t", "120", "live-db"], docker.restarted())

    def test_unknown_odoo_state_other_than_removed_skips_the_postgres_step(self):
        live, pgdata, docker = self.pg_setup(odoo_inspect=(1, "permission denied"))
        counts, _ = self.run_pg(live, docker)
        self.assertEqual(docker.restarted(), [])
        self.assertEqual(counts[1], 1)

    def test_ignored_override_does_not_overwrite_a_hand_edit(self):
        live = self.container("live-odoo", {"profile": "live", "max_cron_threads": 0},
                              conf=CONF_V18.replace("max_cron_threads = 2", "max_cron_threads = 0"))
        self.run_odoo(live, [live])
        self.assertIn("max_cron_threads = 0", self.conf_of(live))

    def test_applied_override_still_wins_over_a_hand_edit(self):
        live = self.container("live-odoo", {"profile": "live", "workers": 8},
                              conf=CONF_V18.replace("workers = 3", "workers = 7"))
        self.run_odoo(live, [live])
        self.assertIn("workers = 8", self.conf_of(live))

    def test_postgres_step_restarts_verifies_and_reports(self):
        live, pgdata, docker = self.pg_setup()
        counts, out = self.run_pg(live, docker)
        self.assertEqual(counts[2], 0)
        self.assertIn(["docker", "restart", "-t", "120", "live-db"], docker.restarted())
        self.assertIn("sizing postgresql.conf", out)
        self.assertNotIn("shared_buffers = 1GB", read(os.path.join(pgdata, "postgresql.conf")))
        state = self.sizing.load_state(live["dockerfile_path"])[0]
        self.assertIn("shared_buffers", state["pg"])

    def test_postgres_rollback_is_an_error_and_the_run_continues(self):
        live, pgdata, docker = self.pg_setup(show="bogus")
        counts, out = self.run_pg(live, docker)
        self.assertEqual(counts[2], 1)
        self.assertEqual(udo.SIZING_ERRORS, 1)
        self.assertIn("shared_buffers = 1GB", read(os.path.join(pgdata, "postgresql.conf")))
        self.assertEqual([level for _, level, _ in udo.RUN_ISSUES], ["ERROR"])

    def test_postgres_step_without_a_plan_or_block_is_silent(self):
        plain = self.container("plain-odoo")
        counts, out = self.run_pg(plain, FakeDocker(self.tmp))
        self.assertEqual((counts, out), ((0, 0, 0), ""))

    def test_default_runner_never_raises(self):
        code, text = udo.default_runner(["docker-does-not-exist-xyz", "ps"])
        self.assertNotEqual(code, 0)
        self.assertTrue(text)

    # --- final fix wave ----------------------------------------------------

    def test_a_shared_database_container_is_left_unchanged_with_one_warning(self):
        pgdata = os.path.join(self.tmp, "pgdata")
        os.makedirs(pgdata, exist_ok=True)
        with open(os.path.join(pgdata, "postgresql.conf"), "w", encoding="utf8") as fh:
            fh.write("shared_buffers = 1GB\nmax_connections = 100\n")
        for active in (True, False):
            udo.RUN_ISSUES.clear()
            udo.SIZING_PLAN.clear()
            live = self.container("live-odoo", {"profile": "live"})
            test = self.container("test-odoo", {"profile": "test"}, active=active,
                                  db_host="live-db")
            counts, out = self.run_odoo(live, [live, test])
            self.assertEqual(counts[2], 0)
            self.assertIn("written", out)                     # odoo.conf step still runs
            udo.RUN_ISSUES.clear()
            docker = FakeDocker(pgdata)
            counts, out = self.run_pg(live, docker, [live, test])
            self.assertEqual(docker.restarted(), [], active)
            self.assertFalse([c for c in docker.calls if c[:2] == ["docker", "kill"]])
            self.assertEqual(counts, (0, 1, 0))
            self.assertEqual(udo.SIZING_ERRORS, 0)
            self.assertIn("database container live-db is shared with test-odoo - "
                          "PostgreSQL left unchanged", out)
            self.assertEqual([level for _, level, _ in udo.RUN_ISSUES], ["WARNING"])
            self.assertIn("shared_buffers = 1GB", read(os.path.join(pgdata, "postgresql.conf")))

    def test_a_rollback_is_recorded_as_hand_and_the_next_doup_does_not_restart(self):
        live, pgdata, docker = self.pg_setup(show="bogus")
        counts, out = self.run_pg(live, docker)
        self.assertEqual(counts[2], 1)
        self.assertIn("dosize --review live-odoo", out)
        state = self.sizing.load_state(live["dockerfile_path"])[0]
        self.assertEqual(state["pg"]["shared_buffers"], {"status": "hand", "known": ["1GB"]})
        udo.RUN_ISSUES.clear()
        again = FakeDocker(pgdata)
        counts, _ = self.run_pg(live, again)
        self.assertEqual(again.restarted(), [])
        self.assertEqual(counts[2], 0)

    def test_postgres_without_root_is_an_info_line_not_an_error(self):
        live, pgdata, docker = self.pg_setup()
        conf = os.path.join(pgdata, "postgresql.conf")
        real_open = open

        def guarded(path, *args, **kwargs):
            if path == conf:
                raise PermissionError(13, "Permission denied", path)
            return real_open(path, *args, **kwargs)

        with mock.patch("builtins.open", side_effect=guarded):
            counts, out = self.run_pg(live, docker)
        self.assertEqual(counts, (1, 0, 0))
        self.assertEqual(udo.SIZING_ERRORS, 0)
        self.assertIn("PostgreSQL settings need root", out)
        self.assertEqual(udo.RUN_ISSUES, [])

    def test_plan_warnings_are_printed_with_their_own_text(self):
        live = self.container("live-odoo", {"profile": "live", "workers": 40})
        test = self.container("test-odoo", {"profile": "test"})
        counts, out = self.run_odoo(live, [live, test])
        self.assertIn("WARNING: Override exceeds the RAM budget", out)
        self.assertNotIn("minimal staffing", out)
        self.assertIn("WARNING: 43 processes > 9 (2 x CPU + 1)", out)
        self.assertEqual(counts[1], 2)
        self.assertEqual(udo.SIZING_ERRORS, 0)

    def test_a_block_without_a_valid_profile_is_a_warning_pointing_at_doval(self):
        for block in ({"profile": "prod"}, {"users": 20}):
            udo.RUN_ISSUES.clear()
            live = self.container("live-odoo", block)
            before = self.conf_of(live)
            counts, out = self.run_odoo(live, [live])
            self.assertEqual(counts, (0, 1, 0), block)
            self.assertIn("live-odoo", out)
            self.assertIn("doval", out)
            self.assertEqual(self.conf_of(live), before)
            self.assertEqual(udo.SIZING_ERRORS, 0)

    def test_the_template_is_found_for_a_dotted_odoo_version(self):
        live = self.container("live-odoo", {"profile": "live"})
        live["odoo_version"] = "18.0"
        self.run_odoo(live, [live])
        self.assertIn("workers = 8", self.conf_of(live))

    def test_the_postgres_step_receives_all_containers(self):
        source = inspect.getsource(udo._process_container)
        self.assertIn("run_sizing_postgres(container, db_user, all_containers=all_containers)",
                      source)

    def test_a_sizing_error_alone_makes_the_exit_status_one(self):
        self.assertEqual(udo.exit_code_for(0, 1), 1)
        self.assertEqual(udo.exit_code_for(1, 0), 1)
        self.assertEqual(udo.exit_code_for(0, 0), 0)



class FirstRunStopRemoveTest(unittest.TestCase):
    """5.29.0: a first run has no container to stop or remove - no errors for that."""

    def runner(self, code, out):
        calls = []

        def run(argv):
            calls.append(argv)
            return code, out
        return run, calls

    def test_a_missing_container_is_recognised(self):
        run, calls = self.runner(1, "Error response from daemon: No such container: test-odoo\n")
        self.assertTrue(udo.container_missing("test-odoo", run))
        self.assertEqual(calls[0][:3], ["docker", "container", "inspect"])
        self.assertEqual(calls[0][-1], "test-odoo")

    def test_an_existing_container_is_not_missing(self):
        run, _ = self.runner(0, "3f2a\n")
        self.assertFalse(udo.container_missing("live-odoo", run))

    def test_docker_not_answering_is_not_a_first_run(self):
        # Unknown must keep the stop/remove steps, which then report the fault.
        run, _ = self.runner(1, "Cannot connect to the Docker daemon\n")
        self.assertFalse(udo.container_missing("live-odoo", run))
        run, _ = self.runner(127, "cannot run docker: not found")
        self.assertFalse(udo.container_missing("live-odoo", run))

    def test_the_skip_sits_in_the_stop_remove_loop(self):
        source = inspect.getsource(udo._process_container)
        check = source.index("first_run = container_missing(container_name)")
        self.assertLess(check, source.index('(f"stop {container_name}", f"docker stop {container_name}")'))
        self.assertIn("print_step(step_label, FIRST_RUN_STEP_STATUS)", source)

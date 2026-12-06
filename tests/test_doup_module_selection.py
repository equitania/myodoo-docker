"""
Tests for 'doup --modules' / 'doup --install' (update_docker_odoo.py 5.30.0).

The selection travels from the command line into the container as
ODOO_UPDATE_MODULES / ODOO_INSTALL_MODULES; bin/boot turns those into
--update= / --init= (tested in test_boot_script.py). What is pinned here is the
runner's half: parsing, the checks that run before anything is stopped, the
docker run arguments, and how a run is judged afterwards.

Standard library only. Run from the repository root:

    python3 -m unittest tests.test_doup_module_selection -v
"""

import contextlib
import io
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
try:
    import yaml  # noqa: F401
except ImportError:
    sys.modules["yaml"] = types.ModuleType("yaml")

import update_docker_odoo as udo  # noqa: E402

HAS_REAL_YAML = hasattr(sys.modules.get("yaml"), "safe_load")


def parse(argv):
    original = sys.argv
    sys.argv = ["update_docker_odoo.py"] + argv
    try:
        return udo.parse_arguments()
    finally:
        sys.argv = original


def selection(argv):
    return udo.module_selection_from_args(parse(argv))


class SelectionGlobalReset(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, udo, "MODULE_SELECTION", None)


class ParseTest(unittest.TestCase):
    def test_without_the_flags_there_is_no_selection(self):
        self.assertEqual(selection([]), (None, None))

    def test_one_module(self):
        self.assertEqual(selection(["--modules", "eq_stock"]), ((["eq_stock"], []), None))

    def test_repeated_and_comma_separated_names_merge_in_order(self):
        result, problem = selection(["--modules", "eq_b, eq_a", "--modules", "eq_c,eq_b"])
        self.assertIsNone(problem)
        self.assertEqual(result, (["eq_b", "eq_a", "eq_c"], []))

    def test_install_alone_updates_nothing_else(self):
        self.assertEqual(selection(["--install", "eq_new"]), (([], ["eq_new"]), None))

    def test_both_flags(self):
        self.assertEqual(selection(["--modules", "all", "--install", "eq_new"]),
                         ((["all"], ["eq_new"]), None))

    def test_all_swallows_other_names(self):
        self.assertEqual(selection(["--modules", "eq_a,all"])[0], (["all"], []))

    def test_an_empty_list_is_refused(self):
        self.assertIsNotNone(selection(["--modules", " , "])[1])
        self.assertIsNotNone(selection(["--install", ""])[1])

    def test_anything_but_a_module_name_is_refused(self):
        for bad in ("eq_a;rm -rf /", "eq-a", "eq a", "$(id)", "eq_a'"):
            with self.subTest(bad=bad):
                self.assertIsNotNone(selection(["--modules", bad])[1])
                self.assertIsNotNone(selection(["--install", bad])[1])

    def test_install_all_is_refused(self):
        self.assertIn("--install all", selection(["--install", "all"])[1])


class SelectionProblemTest(unittest.TestCase):
    CONFIG = {"containers": [
        {"container_name": "live-odoo", "type": "F"},
        {"container_name": "copy-odoo", "type": "M"},
    ]}

    def test_a_named_container_is_required(self):
        self.assertIn("-s", udo.module_selection_problem(self.CONFIG, [], None))

    def test_type_f_is_fine(self):
        self.assertIsNone(udo.module_selection_problem(self.CONFIG, ["live-odoo"], None))

    def test_type_m_updates_no_database(self):
        problem = udo.module_selection_problem(self.CONFIG, ["copy-odoo"], None)
        self.assertIn("type M", problem)

    def test_a_type_override_decides(self):
        self.assertIsNone(udo.module_selection_problem(self.CONFIG, ["copy-odoo"], "F"))
        self.assertIn("type M",
                      udo.module_selection_problem(self.CONFIG, ["live-odoo"], "M"))


class DockerArgumentsTest(unittest.TestCase):
    def test_no_selection_leaves_the_command_unchanged(self):
        self.assertEqual(udo.module_selection_env(None), "")

    def test_update_list(self):
        # the install list is passed empty, so an ENV in the image cannot
        # install anything behind the operator's back
        self.assertEqual(udo.module_selection_env((["eq_a", "eq_b"], [])),
                         "-e ODOO_UPDATE_MODULES=eq_a,eq_b -e ODOO_INSTALL_MODULES= ")

    def test_install_only_passes_an_empty_update_list(self):
        # bin/boot: unset means all, empty means no --update at all
        self.assertEqual(udo.module_selection_env(([], ["eq_new"])),
                         "-e ODOO_UPDATE_MODULES= -e ODOO_INSTALL_MODULES=eq_new ")

    def test_only_the_update_runs_carry_the_selection(self):
        with open(udo.__file__, encoding="utf8") as handle:
            source = handle.read()
        update_commands = [line for line in source.splitlines()
                           if "update_command = f\"docker run" in line]
        self.assertEqual(len(update_commands), 2)
        for line in update_commands:
            self.assertIn("{selection_env}", line)
        for line in source.splitlines():
            if ("neutralize_command = f\"docker run" in line
                    or "restart_command = f\"docker run" in line):
                self.assertNotIn("selection_env", line)

    def test_label(self):
        self.assertEqual(udo.module_selection_label(None), "")
        self.assertEqual(udo.module_selection_label((["eq_a"], ["eq_b"])),
                         "update eq_a · install eq_b")


class JudgementTest(SelectionGlobalReset):
    INVALID = ("echo '2026-12-06 10:00:00,000 15 WARNING live odoo.modules.loading: "
               "invalid module names, ignored: eq_stokc' 1>&2")

    def run_quiet(self, command, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return udo.run_command(command, show_output=False, filter_output=True, **kwargs)

    def test_without_a_selection_the_markers_are_unchanged(self):
        self.assertEqual(udo.update_fail_markers(), udo.ODOO_LOAD_FAILURE_MARKERS)

    def test_an_unknown_module_name_fails_the_run(self):
        udo.MODULE_SELECTION = (["eq_stokc"], [])
        result = self.run_quiet(self.INVALID, fail_markers=udo.update_fail_markers())
        self.assertFalse(result[0])

    def test_the_verdict_names_the_cause(self):
        self.assertIn("module names", udo.fatal_line_verdict(
            "invalid module names, ignored: eq_x"))
        self.assertIn("could not load the database",
                      udo.fatal_line_verdict("Failed to load registry"))

    def test_the_boot_confirmation_is_read_from_the_output(self):
        udo.MODULE_SELECTION = (["eq_a"], [])
        result = self.run_quiet(
            "echo 'module selection: update=eq_a install=none'",
            fail_markers=udo.update_fail_markers())
        self.assertTrue(result[0])
        self.assertIsNone(udo.check_module_selection_confirmed(result[1]))

    def test_an_old_boot_with_an_update_list_is_a_warning(self):
        udo.MODULE_SELECTION = (["eq_a"], [])
        level, text = udo.check_module_selection_confirmed("update odoo...\n")
        self.assertEqual(level, "WARNING")
        self.assertIn("every module", text)

    def test_an_old_boot_with_modules_to_install_is_an_error(self):
        udo.MODULE_SELECTION = ([], ["eq_new"])
        level, text = udo.check_module_selection_confirmed("update odoo...\n")
        self.assertEqual(level, "ERROR")
        self.assertIn("eq_new", text)

    def test_no_selection_needs_no_confirmation(self):
        self.assertIsNone(udo.check_module_selection_confirmed(""))


class ModuleStateRulesTest(unittest.TestCase):
    STATES = {"eq_done": "installed", "eq_pending": "to upgrade",
              "eq_going": "to remove", "eq_off": "uninstalled",
              "eq_queued": "to install", "eq_broken": "uninstallable"}

    def refusals(self, update, install):
        return udo.module_state_refusals((update, install), self.STATES)

    def test_updating_installed_modules_is_fine(self):
        self.assertEqual(self.refusals(["eq_done", "eq_pending"], []), [])

    def test_all_is_never_checked(self):
        self.assertEqual(self.refusals(["all"], []), [])
        self.assertEqual(udo.module_names_to_check((["all"], ["eq_new"])), ["eq_new"])

    def test_updating_a_module_that_is_not_installed_is_refused(self):
        for name in ("eq_off", "eq_queued", "eq_going", "eq_broken"):
            with self.subTest(name=name):
                lines = self.refusals([name], [])
                self.assertEqual(len(lines), 1)
                self.assertIn(f"--install {name}", lines[0])

    def test_updating_an_unknown_module_is_refused(self):
        lines = self.refusals(["eq_stokc"], [])
        self.assertEqual(len(lines), 1)
        self.assertIn("does not know", lines[0])

    def test_installing_an_installed_module_is_refused(self):
        for name in ("eq_done", "eq_pending", "eq_going"):
            with self.subTest(name=name):
                lines = self.refusals([], [name])
                self.assertEqual(len(lines), 1)
                self.assertIn(f"--modules {name}", lines[0])
                self.assertIn("noupdate", lines[0])

    def test_installing_a_new_or_uninstalled_module_is_fine(self):
        # a new module enters ir_module_module only during the update; a stale
        # 'uninstallable' may be cured by the new image's addons path
        self.assertEqual(self.refusals([], ["eq_brand_new", "eq_off", "eq_queued",
                                            "eq_broken"]), [])

    def test_every_misfit_is_named(self):
        self.assertEqual(len(self.refusals(["eq_off", "eq_x"], ["eq_done"])), 3)

    def test_no_selection_no_refusal(self):
        self.assertEqual(udo.module_state_refusals(None, {}), [])
        self.assertEqual(udo.module_names_to_check(None), [])


class ParseModuleStatesTest(unittest.TestCase):
    def test_the_answer_line_is_read(self):
        output = 'some noise\nMODULE_STATES {"eq_a": "installed"}\n'
        self.assertEqual(udo.parse_module_states(output), ({"eq_a": "installed"}, None))

    def test_an_empty_answer_means_no_module_is_known(self):
        self.assertEqual(udo.parse_module_states("MODULE_STATES {}"), ({}, None))

    def test_no_answer_is_a_problem_naming_the_last_line(self):
        output = ("Traceback (most recent call last):\n"
                  "psycopg2.OperationalError: connection to server failed\n")
        states, problem = udo.parse_module_states(output)
        self.assertIsNone(states)
        self.assertIn("OperationalError", problem)

    def test_broken_or_odd_json_is_a_problem(self):
        for output in ("MODULE_STATES {broken", "MODULE_STATES []", ""):
            with self.subTest(output=output):
                self.assertIsNone(udo.parse_module_states(output)[0])


class ModuleStatesCommandTest(unittest.TestCase):
    def command(self, volume="--network odoo-net -v live:/opt/odoo/data"):
        return udo.module_states_command("myodoo:doup-candidate", volume,
                                         "db", "ownerp", "live_db", ["eq_a", "eq_b"])

    def test_it_neither_names_the_container_nor_publishes_a_port(self):
        command = self.command()
        self.assertNotIn("--name", command)
        self.assertNotIn(" -p ", command)

    def test_it_uses_the_instances_volume_flags_and_the_candidate(self):
        command = self.command()
        self.assertIn("--network odoo-net -v live:/opt/odoo/data", command)
        self.assertIn("--entrypoint python3 myodoo:doup-candidate -c", command)

    def test_the_password_travels_only_by_name(self):
        command = self.command()
        self.assertIn("-e PGPASSWORD ", command)
        self.assertNotIn("PGPASSWORD=", command)

    def test_the_names_and_the_database_are_passed_as_environment(self):
        command = self.command()
        self.assertIn("-e PROBE_MODULES=eq_a,eq_b", command)
        self.assertIn("-e PROBE_DB_NAME=live_db", command)

    def test_no_volume(self):
        self.assertIn("-e PROBE_MODULES=eq_a,eq_b --entrypoint", self.command(volume=""))

    def test_the_probe_survives_single_quoting(self):
        # the command wraps the script in single quotes for the shell
        self.assertNotIn("'", udo.MODULE_STATES_PROBE)
        script = self.command().split(" -c ", 1)[1]
        self.assertEqual(script, f"'{udo.MODULE_STATES_PROBE}'")

    def test_odd_values_reach_the_container_as_one_word_each(self):
        import shlex
        command = udo.module_states_command(
            "img", "", "db host", "own'erp", "live db;rm", ["eq_a"])
        words = shlex.split(command)
        self.assertIn("PROBE_DB_HOST=db host", words)
        self.assertIn("PROBE_DB_USER=own'erp", words)
        self.assertIn("PROBE_DB_NAME=live db;rm", words)
        self.assertEqual(words[-1], udo.MODULE_STATES_PROBE)
        self.assertEqual(words[-2], "-c")

    def test_the_probe_is_valid_python(self):
        compile(udo.MODULE_STATES_PROBE, "<probe>", "exec")


class CheckModuleStatesTest(SelectionGlobalReset):
    def setUp(self):
        super().setUp()
        self.calls = []
        self.answer = (True, 'MODULE_STATES {"eq_a": "installed"}', 0, 0, 0)
        original = udo.run_command

        def fake(command, **kwargs):
            self.calls.append((command, kwargs))
            return self.answer
        udo.run_command = fake
        self.addCleanup(setattr, udo, "run_command", original)

    def check(self):
        return udo.check_module_states("img:doup-candidate", "", "db", "ownerp",
                                       "s3cret", "live_db")

    def test_a_fitting_selection_passes(self):
        udo.MODULE_SELECTION = (["eq_a"], [])
        self.assertIsNone(self.check())
        command, kwargs = self.calls[0]
        self.assertEqual(kwargs["env"], {"PGPASSWORD": "s3cret"})
        self.assertNotIn("s3cret", command)

    def test_installing_an_installed_module_stops_the_run(self):
        udo.MODULE_SELECTION = ([], ["eq_a"])
        problem = self.check()
        self.assertIn("--install eq_a", problem)
        self.assertIn("live_db", problem)

    def test_no_answer_stops_the_run(self):
        udo.MODULE_SELECTION = ([], ["eq_new"])
        self.answer = (False, "psycopg2.OperationalError: could not connect", 0, 0, 1)
        problem = self.check()
        self.assertIn("could not read", problem)
        self.assertIn("could not connect", problem)

    def test_only_all_asks_nothing(self):
        udo.MODULE_SELECTION = (["all"], [])
        self.assertIsNone(self.check())
        self.assertEqual(self.calls, [])


class ModuleCheckPlacementTest(unittest.TestCase):
    """The check sits after the image probe and before anything changes."""

    def test_order_in_the_update_run(self):
        with open(udo.__file__, encoding="utf8") as handle:
            source = handle.read()
        body = source[source.index("def _process_container"):]
        verify = body.index("verify_built_image(candidate)")
        check = body.index("check_module_states(candidate")
        promote = body.index("promote_candidate_image(candidate, image)")
        stop = body.index('f"docker stop {container_name}"')
        self.assertLess(verify, check)
        self.assertLess(check, promote)
        self.assertLess(check, stop)

    def test_it_runs_only_with_a_selection(self):
        with open(udo.__file__, encoding="utf8") as handle:
            source = handle.read()
        call = source.index("check_module_states(candidate")
        guard = source.rindex("if module_names_to_check(MODULE_SELECTION):", 0, call)
        self.assertLess(call - guard, 400)
        # a refusal throws the candidate away and returns before the promotion
        branch = source[call:source.index("promote_candidate_image(candidate, image)", call)]
        self.assertIn("discard_candidate_image(candidate)", branch)
        self.assertIn("return False", branch)


class HistoryTest(SelectionGlobalReset):
    def entry(self):
        return udo.history_entry({"container_name": "live-odoo", "type": "F"},
                                 "", True, 0, 0, 1.0, "")

    def test_an_ordinary_run_has_no_modules_field(self):
        self.assertNotIn("modules", self.entry())

    def test_a_selection_is_recorded(self):
        udo.MODULE_SELECTION = (["eq_a"], ["eq_b"])
        self.assertEqual(self.entry()["modules"], "update eq_a · install eq_b")


@unittest.skipUnless(HAS_REAL_YAML, "needs real PyYAML to load a config file from disk")
class MainRefusesBeforeTouchingAnythingTest(SelectionGlobalReset):
    """Every refusal returns 1 before the first container is processed."""

    def setUp(self):
        super().setUp()
        self.tmp = tempfile.mkdtemp()
        self.config_path = os.path.join(self.tmp, "docker2update.yaml")
        with open(self.config_path, "w", encoding="utf8") as handle:
            handle.write(
                "containers:\n"
                "  - container_name: web1\n"
                "    database_name: web1_db\n"
                "    type: F\n"
                f"    dockerfile_path: {self.tmp}\n"
                "    docker_image_name: myodoo:19\n"
                "    port: 8069\n"
                "    longpolling_port: 8072\n"
                "    db_user: ownerp\n"
                "    db_password: secret\n"
                "    db_host: db\n"
                "  - container_name: copy1\n"
                "    database_name: copy1_db\n"
                "    type: M\n"
                f"    dockerfile_path: {self.tmp}\n"
                "    docker_image_name: myodoo:19\n"
                "    port: 8070\n"
                "    longpolling_port: 8073\n"
                "    db_user: ownerp\n"
                "    db_password: secret\n"
                "    db_host: db\n")
        processed = []
        original = udo.process_container
        udo.process_container = lambda *a, **k: processed.append(a) or True
        self.addCleanup(setattr, udo, "process_container", original)
        self.processed = processed
        # A run that gets through main() ends with the Docker clean-up and a
        # history line in $HOME - neither may reach the developer's machine.
        original_clean = udo.clean_docker_system
        udo.clean_docker_system = lambda: (0, 0, 0)
        self.addCleanup(setattr, udo, "clean_docker_system", original_clean)
        original_history = udo.HISTORY_FILE
        udo.HISTORY_FILE = os.path.join(self.tmp, "update-history.jsonl")
        self.addCleanup(setattr, udo, "HISTORY_FILE", original_history)

    def run_main(self, argv):
        original = sys.argv
        sys.argv = ["update_docker_odoo.py", "-c", self.config_path] + argv
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                return udo.main()
        finally:
            sys.argv = original

    def test_without_s(self):
        self.assertEqual(self.run_main(["--modules", "eq_a"]), 1)
        self.assertEqual(self.processed, [])

    def test_bad_name(self):
        self.assertEqual(self.run_main(["-s", "web1", "--modules", "eq-a"]), 1)
        self.assertEqual(self.processed, [])

    def test_type_m(self):
        self.assertEqual(self.run_main(["-s", "copy1", "--install", "eq_a"]), 1)
        self.assertEqual(self.processed, [])

    def test_a_valid_selection_reaches_the_container_run(self):
        self.assertEqual(self.run_main(["-s", "web1", "--modules", "eq_a"]), 0)
        self.assertEqual(len(self.processed), 1)
        self.assertEqual(udo.MODULE_SELECTION, (["eq_a"], []))


if __name__ == "__main__":
    unittest.main()

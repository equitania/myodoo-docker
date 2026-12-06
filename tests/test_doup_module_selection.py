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

"""
Tests for the container entrypoint Dockerfiles/*/bin/boot.

Standard library only (unittest, subprocess) — the same rule as the rest of the
suite: customer servers run the system Python and carry no test framework.

The script is exercised for real. Each run gets a PATH whose first entry holds
two stand-ins: a 'whoami' that claims to be the odoo user (so the direct branch
runs instead of 'su - odoo') and a 'python3' that records the arguments it was
called with. Nothing else about the script is stubbed out.

Run from the repository root:

    python3 -m unittest tests.test_boot_script -v
"""

import os
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCKERFILES = os.path.join(REPO, "Dockerfiles")

# Odoo 19 warns on every start without http_interface and Odoo 20 will default
# it to 127.0.0.1. The other versions have neither the warning nor the coming
# default change, so their boot scripts stay untouched.
INTERFACE_ARGUMENT = "--http-interface=0.0.0.0"


def boot_path(version):
    return os.path.join(DOCKERFILES, version, "bin", "boot")


def write_executable(path, text):
    with open(path, "w", encoding="utf8") as handle:
        handle.write(text)
    os.chmod(path, 0o755)


def run_boot(version, *arguments):
    """Run a boot script and return the argument list odoo-bin was given."""
    with tempfile.TemporaryDirectory() as tmp:
        fake_bin = os.path.join(tmp, "bin")
        os.makedirs(fake_bin)
        recorded = os.path.join(tmp, "arguments")

        write_executable(os.path.join(fake_bin, "whoami"), "#!/bin/sh\necho odoo\n")
        write_executable(
            os.path.join(fake_bin, "python3"),
            '#!/bin/sh\nprintf "%s\\n" "$@" > "$RECORDED_ARGUMENTS"\n',
        )

        environment = dict(os.environ)
        environment["PATH"] = fake_bin + os.pathsep + environment.get("PATH", "")
        environment["RECORDED_ARGUMENTS"] = recorded

        result = subprocess.run(
            ["bash", boot_path(version)] + list(arguments),
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if not os.path.isfile(recorded):
            raise AssertionError(
                "odoo-bin was never called.\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )
        with open(recorded, encoding="utf8") as handle:
            return [line for line in handle.read().splitlines() if line]


def run_boot_with_configuration(version, configuration, *arguments):
    """Run a boot script against a configuration file of our own.

    The path to odoo.conf is fixed inside the script, so the script is copied
    and the path rewritten in the copy. Nothing in the shipped file changes for
    the sake of the test - what runs here is otherwise the same code the
    container runs, including the sed that reads the value.

    ``configuration`` is the file content, or None for "no file at all".
    """
    with tempfile.TemporaryDirectory() as tmp:
        fake_bin = os.path.join(tmp, "bin")
        os.makedirs(fake_bin)
        recorded = os.path.join(tmp, "arguments")
        conf = os.path.join(tmp, "odoo.conf")
        if configuration is not None:
            with open(conf, "w", encoding="utf8") as handle:
                handle.write(configuration)

        with open(boot_path(version), encoding="utf8") as handle:
            script = handle.read()
        original = 'file="/opt/odoo/etc/odoo.conf"'
        if original not in script:
            raise AssertionError(f"{version}: the configuration path moved")
        copied = os.path.join(tmp, "boot")
        write_executable(copied, script.replace(original, f'file="{conf}"'))

        write_executable(os.path.join(fake_bin, "whoami"), "#!/bin/sh\necho odoo\n")
        write_executable(
            os.path.join(fake_bin, "python3"),
            '#!/bin/sh\nprintf "%s\\n" "$@" > "$RECORDED_ARGUMENTS"\n',
        )

        environment = dict(os.environ)
        environment["PATH"] = fake_bin + os.pathsep + environment.get("PATH", "")
        environment["RECORDED_ARGUMENTS"] = recorded

        result = subprocess.run(
            ["bash", copied] + list(arguments),
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if not os.path.isfile(recorded):
            raise AssertionError(
                "odoo-bin was never called.\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )
        with open(recorded, encoding="utf8") as handle:
            return [line for line in handle.read().splitlines() if line]


class BootUpdateTest(unittest.TestCase):
    """The update run is the one that produced the warning in the doup report."""

    def test_update_sets_the_http_interface(self):
        arguments = run_boot("v19-odoo", "update", "--database=demo")
        self.assertIn(INTERFACE_ARGUMENT, arguments)

    def test_neutralize_sets_the_http_interface(self):
        arguments = run_boot("v19-odoo", "neutralize", "--database=demo")
        self.assertIn(INTERFACE_ARGUMENT, arguments)

    def test_update_still_carries_its_own_flags(self):
        arguments = run_boot("v19-odoo", "update", "--database=demo")
        for flag in ("--update=all", "--workers=0", "--stop-after-init"):
            self.assertIn(flag, arguments)

    def test_update_still_passes_the_callers_arguments_through(self):
        arguments = run_boot("v19-odoo", "update", "--database=demo")
        self.assertIn("--database=demo", arguments)

    def test_update_does_not_read_the_configuration_file(self):
        """Adding -c here would hand the update run the customer's addons_path
        and db_host — a behaviour change the warning does not justify."""
        arguments = run_boot("v19-odoo", "update", "--database=demo")
        self.assertNotIn("-c", arguments)


class BootStartTest(unittest.TestCase):
    """The running container reads odoo.conf, so the flag would be redundant."""

    def test_start_reads_the_configuration_file(self):
        arguments = run_boot("v19-odoo", "start")
        self.assertIn("-c", arguments)
        self.assertIn("/opt/odoo/etc/odoo.conf", arguments)

    def test_start_leaves_the_http_interface_to_the_configuration(self):
        arguments = run_boot("v19-odoo", "start")
        self.assertNotIn(INTERFACE_ARGUMENT, arguments)


class BootDispatchTest(unittest.TestCase):
    def test_an_unknown_command_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = os.path.join(tmp, "bin")
            os.makedirs(fake_bin)
            write_executable(os.path.join(fake_bin, "whoami"), "#!/bin/sh\necho odoo\n")
            environment = dict(os.environ)
            environment["PATH"] = fake_bin + os.pathsep + environment.get("PATH", "")
            result = subprocess.run(
                ["bash", boot_path("v19-odoo"), "rm -rf /"],
                env=environment,
                capture_output=True,
                text=True,
                timeout=60,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("refusing to run unknown command", result.stderr)


class BootOtherVersionsTest(unittest.TestCase):
    """Odoo 16 and 18 emit no such warning — an argument they never needed is a
    change to a customer image for nothing."""

    def test_older_versions_do_not_set_the_http_interface(self):
        for version in ("v16-odoo", "v18-odoo"):
            with self.subTest(version=version):
                with open(boot_path(version), encoding="utf8") as handle:
                    self.assertNotIn("--http-interface", handle.read())


class BootDataDirTest(unittest.TestCase):
    """'update' and 'neutralize' run without -c, which used to drop data_dir too.

    Odoo then wrote to its default under $HOME while the filestore sat under the
    configured directory, so every migration reading an attachment during the
    update saw an empty filestore. Only that one value is carried over -
    addons_path, db_host and worker count stay out, which is the whole point of
    the bare run.
    """

    CONFIGURATION = "[options]\naddons_path = /somewhere/else\ndata_dir = /opt/odoo/data\n"

    def test_update_carries_the_configured_data_dir(self):
        for version in ("v16-odoo", "v18-odoo", "v19-odoo"):
            with self.subTest(version=version):
                arguments = run_boot_with_configuration(
                    version, self.CONFIGURATION, "update", "--database=demo")
                self.assertIn("--data-dir=/opt/odoo/data", arguments)

    def test_neutralize_carries_the_configured_data_dir(self):
        for version in ("v16-odoo", "v18-odoo", "v19-odoo"):
            with self.subTest(version=version):
                arguments = run_boot_with_configuration(
                    version, self.CONFIGURATION, "neutralize", "--database=demo")
                self.assertIn("--data-dir=/opt/odoo/data", arguments)

    def test_nothing_else_leaks_out_of_the_configuration(self):
        arguments = run_boot_with_configuration(
            "v19-odoo", self.CONFIGURATION, "update", "--database=demo")
        self.assertNotIn("-c", arguments)
        self.assertFalse([a for a in arguments if "addons" in a])

    def test_the_callers_argument_still_wins(self):
        arguments = run_boot_with_configuration(
            "v19-odoo", self.CONFIGURATION,
            "update", "--database=demo", "--data-dir=/explicit")
        self.assertLess(arguments.index("--data-dir=/opt/odoo/data"),
                        arguments.index("--data-dir=/explicit"))

    def test_a_commented_out_or_empty_value_is_ignored(self):
        for configuration in ("[options]\n; data_dir = /commented\n", "[options]\ndata_dir =\n"):
            with self.subTest(configuration=configuration):
                arguments = run_boot_with_configuration(
                    "v19-odoo", configuration, "update", "--database=demo")
                self.assertFalse([a for a in arguments if a.startswith("--data-dir")])

    def test_a_missing_configuration_file_does_not_stop_the_run(self):
        arguments = run_boot_with_configuration(
            "v19-odoo", None, "update", "--database=demo")
        self.assertIn("--update=all", arguments)
        self.assertFalse([a for a in arguments if a.startswith("--data-dir")])

    def test_start_does_not_get_the_flag(self):
        """It reads the configuration itself; passing it again says nothing."""
        arguments = run_boot_with_configuration("v19-odoo", self.CONFIGURATION, "start")
        self.assertFalse([a for a in arguments if a.startswith("--data-dir")])


def run_boot_as_root(version, *arguments):
    """Run a boot script as 'root' and return the argument list 'su' was given.

    The container starts the entrypoint as root, so the real code path is the
    'su - odoo' branch, which the other helpers never reach (their whoami says
    odoo). A recorded 'su' shows exactly what the user switch is told to keep.
    """
    with tempfile.TemporaryDirectory() as tmp:
        fake_bin = os.path.join(tmp, "bin")
        os.makedirs(fake_bin)
        recorded = os.path.join(tmp, "arguments")

        write_executable(os.path.join(fake_bin, "whoami"), "#!/bin/sh\necho root\n")
        write_executable(os.path.join(fake_bin, "chown"), "#!/bin/sh\nexit 0\n")
        write_executable(
            os.path.join(fake_bin, "su"),
            '#!/bin/sh\nprintf "%s\\n" "$@" > "$RECORDED_ARGUMENTS"\n',
        )

        environment = dict(os.environ)
        environment["PATH"] = fake_bin + os.pathsep + environment.get("PATH", "")
        environment["RECORDED_ARGUMENTS"] = recorded

        result = subprocess.run(
            ["bash", boot_path(version)] + list(arguments),
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if not os.path.isfile(recorded):
            raise AssertionError(
                "su was never called.\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )
        with open(recorded, encoding="utf8") as handle:
            return [line for line in handle.read().splitlines() if line]


class BootProxyEnvironmentTest(unittest.TestCase):
    """'su -' opens a login shell and drops the environment except for what is
    whitelisted. A proxy that docker run hands to the container therefore never
    reached odoo-bin: publisher_warranty went out directly and the database
    could not be registered (14.09.2026). The sudoers env_keep
    that used to fix this is dead since the switch from sudo to su in 2.1.0.
    """

    PROXY_VARIABLES = (
        "http_proxy", "https_proxy", "no_proxy",
        "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
    )

    def whitelist(self, version, *arguments):
        su_arguments = run_boot_as_root(version, *arguments)
        options = [a for a in su_arguments if a.startswith("--whitelist-environment=")]
        self.assertEqual(len(options), 1, su_arguments)
        return options[0].split("=", 1)[1].split(",")

    def test_start_keeps_the_proxy_variables_across_su(self):
        for version in ("v16-odoo", "v18-odoo", "v19-odoo"):
            with self.subTest(version=version):
                kept = self.whitelist(version, "start")
                for name in self.PROXY_VARIABLES:
                    self.assertIn(name, kept)

    def test_update_and_neutralize_keep_them_too(self):
        for version in ("v16-odoo", "v18-odoo", "v19-odoo"):
            for command in ("update", "neutralize"):
                with self.subTest(version=version, command=command):
                    kept = self.whitelist(version, command, "--database=demo")
                    for name in self.PROXY_VARIABLES:
                        self.assertIn(name, kept)

    def test_the_password_whitelist_survives(self):
        for version in ("v16-odoo", "v18-odoo", "v19-odoo"):
            with self.subTest(version=version):
                self.assertIn("PGPASSWORD", self.whitelist(version, "start"))


if __name__ == "__main__":
    unittest.main()


def run_boot_with_status(version, odoo_status, *arguments):
    """Run a boot script whose odoo-bin exits with ``odoo_status``; return the script's own status."""
    with tempfile.TemporaryDirectory() as tmp:
        fake_bin = os.path.join(tmp, "bin")
        os.makedirs(fake_bin)
        write_executable(os.path.join(fake_bin, "whoami"), "#!/bin/sh\necho odoo\n")
        write_executable(os.path.join(fake_bin, "python3"), f"#!/bin/sh\nexit {odoo_status}\n")

        environment = dict(os.environ)
        environment["PATH"] = fake_bin + os.pathsep + environment.get("PATH", "")
        result = subprocess.run(
            ["bash", boot_path(version)] + list(arguments),
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
        )
        return result.returncode


class BootExitStatusTest(unittest.TestCase):
    """A failed update must not look like a successful one.

    Odoo exits non-zero when it cannot load the database ('Failed to initialize
    database'). The update function ran under 'set +e' and threw that status
    away, so the container exited 0, 'docker run' reported success, and
    update_docker_odoo.py printed 'update odoo ... ok' for an instance that
    answered every request with HTTP 500 (a customer server, 30.09.2026).
    """

    VERSIONS = ("v16-odoo", "v18-odoo", "v19-odoo")

    def test_a_failed_update_fails_the_container(self):
        for version in self.VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(run_boot_with_status(version, 255, "update", "--database=x"), 255)

    def test_a_failed_neutralize_fails_the_container(self):
        for version in self.VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(run_boot_with_status(version, 3, "neutralize", "--database=x"), 3)

    def test_a_successful_update_still_exits_zero(self):
        for version in self.VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(run_boot_with_status(version, 0, "update", "--database=x"), 0)
                self.assertEqual(run_boot_with_status(version, 0, "neutralize", "--database=x"), 0)

    def test_start_keeps_its_behaviour(self):
        # 'start' is the long-running server under --restart=always; what its exit
        # status should be is a separate question and deliberately left alone.
        for version in self.VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(run_boot_with_status(version, 0, "start"), 0)


def run_boot_with_environment(version, extra_environment, *arguments):
    """Run a boot script with extra variables; return (status, stdout, stderr, args).

    args is None when odoo-bin was never called. The two module variables are
    removed from the inherited environment first, so a developer shell that
    happens to carry one cannot decide a test.
    """
    with tempfile.TemporaryDirectory() as tmp:
        fake_bin = os.path.join(tmp, "bin")
        os.makedirs(fake_bin)
        recorded = os.path.join(tmp, "arguments")
        write_executable(os.path.join(fake_bin, "whoami"), "#!/bin/sh\necho odoo\n")
        write_executable(
            os.path.join(fake_bin, "python3"),
            '#!/bin/sh\nprintf "%s\\n" "$@" > "$RECORDED_ARGUMENTS"\n',
        )
        environment = {key: value for key, value in os.environ.items()
                       if key not in ("ODOO_UPDATE_MODULES", "ODOO_INSTALL_MODULES")}
        environment["PATH"] = fake_bin + os.pathsep + environment.get("PATH", "")
        environment["RECORDED_ARGUMENTS"] = recorded
        environment.update(extra_environment)
        result = subprocess.run(
            ["bash", boot_path(version)] + list(arguments),
            env=environment, capture_output=True, text=True, timeout=60,
        )
        called = None
        if os.path.isfile(recorded):
            with open(recorded, encoding="utf8") as handle:
                called = [line for line in handle.read().splitlines() if line]
        return result.returncode, result.stdout, result.stderr, called


class BootModuleSelectionTest(unittest.TestCase):
    """ODOO_UPDATE_MODULES / ODOO_INSTALL_MODULES (2.6.0 / 2.9.0), set by
    'doup --modules' / '--install'. Unset, the update run is what it always was."""

    VERSIONS = ("v16-odoo", "v18-odoo", "v19-odoo")

    def run_update(self, version, **variables):
        return run_boot_with_environment(version, variables, "update", "--database=demo")

    def test_without_the_variables_everything_is_updated(self):
        for version in self.VERSIONS:
            with self.subTest(version=version):
                status, _out, _err, called = self.run_update(version)
                self.assertEqual(status, 0)
                self.assertIn("--update=all", called)
                self.assertFalse(any(a.startswith("--init") for a in called))

    def test_a_module_list_replaces_all(self):
        for version in self.VERSIONS:
            with self.subTest(version=version):
                status, out, _err, called = self.run_update(
                    version, ODOO_UPDATE_MODULES="eq_a,eq_b")
                self.assertEqual(status, 0)
                self.assertIn("--update=eq_a,eq_b", called)
                self.assertNotIn("--update=all", called)
                self.assertIn("--database=demo", called)
                self.assertIn("module selection: update=eq_a,eq_b install=none", out)

    def test_install_only(self):
        for version in self.VERSIONS:
            with self.subTest(version=version):
                status, out, _err, called = self.run_update(
                    version, ODOO_UPDATE_MODULES="", ODOO_INSTALL_MODULES="eq_new")
                self.assertEqual(status, 0)
                self.assertIn("--init=eq_new", called)
                self.assertFalse(any(a.startswith("--update") for a in called))
                self.assertIn("module selection: update=none install=eq_new", out)

    def test_update_and_install(self):
        status, _out, _err, called = self.run_update(
            "v19-odoo", ODOO_UPDATE_MODULES="all", ODOO_INSTALL_MODULES="eq_new")
        self.assertEqual(status, 0)
        self.assertIn("--update=all", called)
        self.assertIn("--init=eq_new", called)

    def test_a_bad_value_is_refused_before_odoo_starts(self):
        for version in self.VERSIONS:
            for variable in ("ODOO_UPDATE_MODULES", "ODOO_INSTALL_MODULES"):
                for bad in ("eq_a;id", "eq_a eq_b", "$(id)", "eq_a,", ",eq_a"):
                    with self.subTest(version=version, variable=variable, bad=bad):
                        status, _out, err, called = self.run_update(
                            version, **{variable: bad})
                        self.assertNotEqual(status, 0)
                        self.assertIsNone(called)
                        self.assertIn(variable, err)

    def test_nothing_to_do_is_refused(self):
        status, _out, err, called = self.run_update("v19-odoo", ODOO_UPDATE_MODULES="")
        self.assertNotEqual(status, 0)
        self.assertIsNone(called)
        self.assertIn("nothing to update", err)

    def test_neutralize_and_start_ignore_the_selection(self):
        for command in ("neutralize", "start"):
            with self.subTest(command=command):
                status, _out, _err, called = run_boot_with_environment(
                    "v19-odoo", {"ODOO_UPDATE_MODULES": "eq_a"}, command)
                self.assertEqual(status, 0)
                self.assertFalse(any(a.startswith("--update") for a in called))

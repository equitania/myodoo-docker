"""Which customer module archives build_odoo.py extracts (build_odoo >= 2.8.0).

build_odoo.py does its work at import time (downloads, extraction, cleanup),
so it cannot be imported here. The selection function and its pattern are
taken out of the source with `ast` and run on their own.

The case behind it: a customer pipeline started naming its packages
xy_custom_modules_test.zip / xy_custom_modules_live.zip. build_odoo.py only
knew names ending in custom_modules.zip, the new packages were never extracted
and the cleanup deleted them - a green build on old code.
"""
import ast
import os
import re
import shutil
import tempfile
import unittest

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
VERSIONS = ("v16-odoo", "v18-odoo", "v19-odoo")


def build_script(version):
    return os.path.join(REPO, "Dockerfiles", version, "build_odoo.py")


def load_selection(version="v18-odoo"):
    """Compile CUSTOM_ARCHIVE_RE and select_custom_archives() alone."""
    with open(build_script(version), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    wanted = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "select_custom_archives":
            wanted.append(node)
        elif isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "CUSTOM_ARCHIVE_RE" for t in node.targets):
            wanted.append(node)
    if len(wanted) != 2:
        raise AssertionError(f"{version}: selection code not found")
    namespace = {"os": os, "re": re}
    exec(compile(ast.Module(body=wanted, type_ignores=[]), build_script(version), "exec"),
         namespace)
    return namespace["select_custom_archives"], namespace["CUSTOM_ARCHIVE_RE"]


class SelectionTest(unittest.TestCase):
    def setUp(self):
        self.select, self.pattern = load_selection()
        self.tmp = tempfile.mkdtemp()
        self.work = os.path.join(self.tmp, "work")
        self.zips = os.path.join(self.tmp, "zips")
        os.makedirs(self.work)
        os.makedirs(self.zips)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _put(self, directory, *names):
        for name in names:
            with open(os.path.join(directory, name), "wb") as handle:
                handle.write(b"x")

    def _names(self):
        archives, skipped, conflicts = self.select((self.work, self.zips))
        return [name for name, _path in archives], skipped, conflicts

    def test_pattern(self):
        for name in ("custom_modules.zip", "xy_custom_modules.zip",
                     "v18_xy_custom_modules_test.zip", "custom_modules_live.zip"):
            self.assertTrue(self.pattern.search(name), name)
        for name in ("custom_modules.zip.bak", "custom_modules_Test.zip",
                     "custom_modules_2.zip", "custom_modules-test.zip", "mod_custom.zip"):
            self.assertFalse(self.pattern.search(name), name)

    def test_unsuffixed_archives_unchanged(self):
        self._put(self.zips, "xy_custom_modules.zip", "custom_modules.zip", "mod_a.zip")
        self.assertEqual(self._names(),
                         (["custom_modules.zip", "xy_custom_modules.zip"], [], {}))

    def test_stage_suffixed_archives_are_extracted(self):
        self._put(self.zips, "v18_custom_modules_test.zip", "v18_xy_custom_modules_test.zip")
        self.assertEqual(self._names(),
                         (["v18_custom_modules_test.zip", "v18_xy_custom_modules_test.zip"],
                          [], {}))

    def test_old_unsuffixed_archive_is_skipped_next_to_a_suffixed_one(self):
        """The stale package from before the rename must not bring back
        modules the new package no longer carries."""
        self._put(self.zips, "v18_xy_custom_modules.zip", "v18_xy_custom_modules_test.zip")
        self.assertEqual(self._names(),
                         (["v18_xy_custom_modules_test.zip"], ["v18_xy_custom_modules.zip"], {}))

    def test_two_stages_of_one_archive_are_a_conflict(self):
        self._put(self.zips, "v18_xy_custom_modules_test.zip",
                  "v18_xy_custom_modules_live.zip", "xy_custom_modules.zip")
        names, _skipped, conflicts = self._names()
        self.assertEqual(conflicts, {"v18_xy_custom_modules.zip": [
            "v18_xy_custom_modules_live.zip", "v18_xy_custom_modules_test.zip"]})
        self.assertEqual(names, ["xy_custom_modules.zip"])

    def test_generic_archive_first_also_when_suffixed(self):
        self._put(self.zips, "aa_custom_modules.zip", "custom_modules_test.zip")
        self.assertEqual(self._names()[0], ["custom_modules_test.zip", "aa_custom_modules.zip"])

    def test_working_directory_wins_over_mount(self):
        self._put(self.work, "xy_custom_modules_test.zip")
        self._put(self.zips, "xy_custom_modules_test.zip")
        archives, _skipped, _conflicts = self.select((self.work, self.zips))
        self.assertEqual(archives, [("xy_custom_modules_test.zip",
                                     os.path.join(self.work, "xy_custom_modules_test.zip"))])

    def test_missing_directory_is_ignored(self):
        archives, skipped, conflicts = self.select((os.path.join(self.tmp, "nope"),))
        self.assertEqual((archives, skipped, conflicts), ([], [], {}))


class ScriptsInStepTest(unittest.TestCase):
    def test_all_versions_carry_the_same_build_script(self):
        with open(build_script(VERSIONS[0]), "rb") as handle:
            reference = handle.read()
        for version in VERSIONS[1:]:
            with open(build_script(version), "rb") as handle:
                self.assertEqual(handle.read(), reference, version)

    def test_cache_links_what_the_build_extracts(self):
        """odoo_build_cache.py must make every archive reachable that
        build_odoo.py would pick, or a suffixed package never enters zips/."""
        _select, build_pattern = load_selection()
        with open(os.path.join(REPO, "scripts", "odoo_build_cache.py"), encoding="utf-8") as handle:
            source = handle.read()
        match = re.search(r'^CUSTOM_ARCHIVE_RE = re\.compile\(r"(.+)"\)$', source, re.M)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), build_pattern.pattern)


if __name__ == "__main__":
    unittest.main()

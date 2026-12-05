"""
Tests for recover_rewritten_history() in getScripts.py (9.43.0).

The GitHub history of myodoo-docker is rewritten with git filter-repo to remove
data that must not be public. Every server's checkout then holds the old
commits, and `git pull` with pull.ff=only fails for good. getScripts resets
the checkout onto the rewritten branch - only when the server sits exactly on
a commit listed in the rewrite map (history-rewrite.map on the new branch) and
nothing local can be lost.

These tests use real git repositories (no mocks for git): a bare "GitHub", a
developer clone that rewrites and force-pushes with a map, and a "server" clone.

Run from the repository root:

    python3 -m unittest discover -s tests -p test_getscripts_history_rewrite.py -v
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

_REAL_HOME = os.environ.get("HOME")
os.environ["HOME"] = tempfile.mkdtemp(prefix="getscripts-test-home-")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
try:
    import requests  # noqa: F401
except ImportError:
    sys.modules["requests"] = types.ModuleType("requests")
import getScripts as gs  # noqa: E402

if _REAL_HOME is not None:
    os.environ["HOME"] = _REAL_HOME

BRANCH = "2026"
IDENTITY = {"GIT_AUTHOR_NAME": "Dev", "GIT_AUTHOR_EMAIL": "dev@example.com",
            "GIT_COMMITTER_NAME": "Dev", "GIT_COMMITTER_EMAIL": "dev@example.com",
            "GIT_CONFIG_NOSYSTEM": "1"}


def git(repo, *args, env=None):
    full_env = {**os.environ, **IDENTITY, **(env or {})}
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=True,
                          env=full_env).stdout.strip()


def commit(repo, text, message, stamp, name="notes.txt"):
    with open(os.path.join(repo, name), "w", encoding="utf-8") as handle:
        handle.write(text)
    git(repo, "add", name)
    date = f"{stamp} +0100"
    git(repo, "commit", "-q", "-m", message, env={"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
    return git(repo, "rev-parse", "HEAD")


@unittest.skipUnless(shutil.which("git"), "git not installed")
class HistoryRewriteTestCase(unittest.TestCase):
    HISTORY = [("one", "first", 1764930000), ("two customer-x", "second customer-x", 1764930100),
               ("three customer-x", "third", 1764930200)]

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gs-rewrite-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.origin = os.path.join(self.tmp, "origin.git")
        self.dev = os.path.join(self.tmp, "dev")
        self.server = os.path.join(self.tmp, "myodoo-docker")
        subprocess.run(["git", "init", "-q", "--bare", self.origin], check=True)
        subprocess.run(["git", "init", "-q", "-b", BRANCH, self.dev], check=True)
        git(self.dev, "remote", "add", "origin", self.origin)
        self.old = [commit(self.dev, *entry) for entry in self.HISTORY]
        git(self.dev, "push", "-q", "origin", BRANCH)
        subprocess.run(["git", "clone", "-q", "-b", BRANCH, self.origin, self.server], check=True,
                       capture_output=True)
        git(self.server, "config", "pull.ff", "only")

    def rewrite_origin(self, extra_commit=False, with_map=True):
        """Recreate the commits with the customer name replaced, add the map, force-push."""
        git(self.dev, "checkout", "-q", "--orphan", "rewritten")
        git(self.dev, "rm", "-q", "-rf", "--cached", ".")
        new = [commit(self.dev, text.replace("customer-x", "a customer"),
                      message.replace("customer-x", "a customer"), stamp)
               for text, message, stamp in self.HISTORY]
        if with_map:
            lines = [f"{hashlib.sha256(o.encode()).hexdigest()} {n}" for o, n in zip(self.old, new)]
            commit(self.dev, "\n".join(lines) + "\n", "add history rewrite map", 1764935000,
                   name=gs.HISTORY_REWRITE_MAP)
        if extra_commit:
            commit(self.dev, "four", "fourth, after the rewrite", 1764940000)
        git(self.dev, "push", "-q", "--force", "origin", f"rewritten:{BRANCH}")
        return new

    def recover(self):
        with mock.patch.object(gs, "status"):
            return gs.recover_rewritten_history(self.server, BRANCH)

    def head(self, repo, ref="HEAD"):
        return git(repo, "rev-parse", ref)

    def assert_untouched(self, before, recovered):
        self.assertFalse(recovered)
        self.assertEqual(self.head(self.server), before)


class RecoverRewrittenHistoryTest(HistoryRewriteTestCase):
    def test_a_rewritten_branch_is_taken_over_and_the_old_head_kept(self):
        old_head = self.head(self.server)
        self.rewrite_origin()

        recovered, note = self.recover()

        self.assertTrue(recovered, note)
        self.assertEqual(self.head(self.server), self.head(self.origin, BRANCH))
        backups = git(self.server, "for-each-ref", "--format=%(objectname)", "refs/getscripts/")
        self.assertEqual(backups, old_head)
        with open(os.path.join(self.server, "notes.txt"), encoding="utf-8") as handle:
            self.assertNotIn("customer-x", handle.read())
        self.assertIn("alter Stand gesichert als refs/getscripts/before-history-rewrite-", note)

    def test_the_map_lookup_hashes_the_old_id_and_ignores_dropped_commits(self):
        new = self.rewrite_origin()
        self.assertEqual(gs.rewritten_commit_for(self.dev, "rewritten", self.old[2]), new[2])
        self.assertIsNone(gs.rewritten_commit_for(self.dev, "rewritten", "f" * 40))
        with open(os.path.join(self.dev, gs.HISTORY_REWRITE_MAP), "a", encoding="utf-8") as handle:
            handle.write(f"{hashlib.sha256(b'dropped').hexdigest()} {'0' * 40}\n")
        git(self.dev, "commit", "-q", "-am", "dropped entry")
        self.assertIsNone(gs.rewritten_commit_for(self.dev, "rewritten", "dropped"))

    def test_a_commit_made_on_the_server_blocks_the_reset(self):
        self.rewrite_origin()
        commit(self.server, "local change", "made on the server", 1764950000)
        before = self.head(self.server)

        recovered, note = self.recover()

        self.assert_untouched(before, recovered)
        self.assertIn("keinem umgeschriebenen Commit zugeordnet", note)

    def test_without_a_map_nothing_is_reset_and_nothing_is_claimed(self):
        self.rewrite_origin(with_map=False)
        before = self.head(self.server)

        recovered, note = self.recover()

        self.assert_untouched(before, recovered)
        self.assertEqual(note, "")

    def test_a_modified_tracked_file_blocks_the_reset(self):
        self.rewrite_origin()
        with open(os.path.join(self.server, "notes.txt"), "a", encoding="utf-8") as handle:
            handle.write("edited by an operator\n")
        before = self.head(self.server)

        recovered, note = self.recover()

        self.assert_untouched(before, recovered)
        self.assertIn("lokal geändert", note)

    def test_a_file_hidden_with_skip_worktree_blocks_the_reset(self):
        self.rewrite_origin()
        git(self.server, "update-index", "--skip-worktree", "notes.txt")
        with open(os.path.join(self.server, "notes.txt"), "a", encoding="utf-8") as handle:
            handle.write("hidden edit\n")
        before = self.head(self.server)

        recovered, note = self.recover()

        self.assert_untouched(before, recovered)
        self.assertIn("skip-worktree", note)

    def test_an_untracked_file_where_github_adds_one_blocks_the_reset(self):
        self.rewrite_origin()
        with open(os.path.join(self.server, gs.HISTORY_REWRITE_MAP), "w", encoding="utf-8") as handle:
            handle.write("operator file that happens to share the name")
        before = self.head(self.server)

        recovered, note = self.recover()

        self.assert_untouched(before, recovered)
        self.assertIn(gs.HISTORY_REWRITE_MAP, note)

    def test_an_untracked_file_elsewhere_survives_the_reset(self):
        self.rewrite_origin()
        stray = os.path.join(self.server, "operator-notes.txt")
        with open(stray, "w", encoding="utf-8") as handle:
            handle.write("keep me")

        recovered, _ = self.recover()

        self.assertTrue(recovered)
        self.assertTrue(os.path.exists(stray))

    def test_a_detached_head_blocks_the_reset(self):
        self.rewrite_origin()
        git(self.server, "checkout", "-q", "--detach", "HEAD")
        before = self.head(self.server)

        recovered, note = self.recover()

        self.assert_untouched(before, recovered)
        self.assertIn("kein Branch", note)

    def test_an_unfinished_merge_blocks_the_reset(self):
        self.rewrite_origin()
        git_dir = git(self.server, "rev-parse", "--absolute-git-dir")
        with open(os.path.join(git_dir, "MERGE_HEAD"), "w", encoding="utf-8") as handle:
            handle.write(self.head(self.server) + "\n")
        before = self.head(self.server)

        recovered, note = self.recover()

        self.assert_untouched(before, recovered)
        self.assertIn("MERGE_HEAD", note)

    def test_a_branch_that_is_simply_ahead_is_left_to_the_ordinary_pull(self):
        git(self.dev, "checkout", "-q", BRANCH)
        commit(self.dev, "four", "fourth", 1764940000)
        git(self.dev, "push", "-q", "origin", BRANCH)
        before = self.head(self.server)

        recovered, note = self.recover()

        self.assert_untouched(before, recovered)
        self.assertEqual(note, "")

    def test_an_unreachable_remote_changes_nothing(self):
        self.rewrite_origin()
        git(self.server, "remote", "set-url", "origin", os.path.join(self.tmp, "missing.git"))
        before = self.head(self.server)

        recovered, note = self.recover()

        self.assert_untouched(before, recovered)
        self.assertEqual(note, "")


class UpdateRepositoryAfterRewriteTest(HistoryRewriteTestCase):
    """update_repository() end to end: the real pull fails, recovery takes over."""

    def run_update(self):
        statuses = []
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        with mock.patch.object(gs, "status", side_effect=statuses.append), \
             mock.patch.dict(gs._REPO_PULL_STATE, {"pulled": False, "prev_head": None, "reported": False}), \
             mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GETSCRIPTS_REEXECED", None)
            os.environ.pop("GETSCRIPTS_PREV_HEAD", None)
            gs.update_repository(self.server, BRANCH)
        return "\n".join(statuses)

    def test_the_server_follows_the_rewrite_and_lists_only_new_commits(self):
        self.rewrite_origin(extra_commit=True)

        output = self.run_update()

        self.assertEqual(self.head(self.server), self.head(self.origin, BRANCH))
        self.assertNotIn("fehlgeschlagen", output)
        self.assertIn("Historie auf GitHub bereinigt", output)
        self.assertIn("2 neue Commit(s)", output)  # the map commit and the fourth
        self.assertIn("fourth, after the rewrite", output)
        self.assertNotIn("second a customer", output)

    def test_a_refused_reset_keeps_the_old_warning_and_names_the_reason(self):
        self.rewrite_origin()
        commit(self.server, "local change", "made on the server", 1764950000)

        output = self.run_update()

        self.assertIn("git pull fehlgeschlagen", output)
        self.assertIn("keinem umgeschriebenen Commit zugeordnet", output)

    def test_an_ordinary_update_lists_its_commits_without_the_reflog(self):
        git(self.dev, "checkout", "-q", BRANCH)
        commit(self.dev, "four", "fourth, plain", 1764940000)
        git(self.dev, "push", "-q", "origin", BRANCH)

        output = self.run_update()

        self.assertIn("fourth, plain", output)
        self.assertNotIn("Historie", output)


if __name__ == "__main__":
    unittest.main()

"""
Tests for the login command overview (fish/functions/linux/ownerp-help.fish).

The panel is curated by hand — an auto-listing of every alias would be forty
lines nobody reads. Curation rots: an alias gets renamed, the panel keeps
advertising the old name, and the operator who trusted it types something that
does not exist. That is what this pins.

Run from the repository root:

    python3 -m unittest tests.test_fish_help -v
"""

import os
import re
import shlex
import unittest

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FISH = os.path.join(REPO, "fish")
HELP = os.path.join(FISH, "functions", "linux", "ownerp-help.fish")
PROMPT = os.path.join(FISH, "conf.d", "50-prompt.fish")

# Commands that are not aliases or functions of this repository: external tools
# delivered by other packages. Naming them here is the point — an unexplained
# gap in the check would be indistinguishable from a typo.
EXTERNAL = {"odoodev", "z", "zi"}  # z/zi: zoxide, restricted-mode panel


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def advertised_commands():
    """Every command the panel names, in order.

    Read from the __ownerp_help_row calls rather than from the rendered output:
    running fish would make this test depend on a shell the CI image may not
    have, and the call arguments are the source of truth either way.
    """
    commands = []
    for line in read(HELP).splitlines():
        line = line.strip()
        if not line.startswith("__ownerp_help_row"):
            continue
        parts = shlex.split(line)
        # func, label, cmd1, desc1, cmd2, desc2
        for index in (2, 4):
            if len(parts) > index and parts[index]:
                commands.append(parts[index])
    return commands


def code(path):
    """The file without its comments.

    A test that asks whether a construct is used must not read the paragraph
    explaining why it is not: the comment above the gate names `status
    is-login` precisely because that was the wrong answer.
    """
    lines = [line for line in read(path).splitlines()
             if not line.lstrip().startswith("#")]
    return "\n".join(lines)


def defined_names():
    """Alias and function names this repository's fish config defines."""
    names = set()
    conf_dir = os.path.join(FISH, "conf.d")
    for entry in os.listdir(conf_dir):
        if not entry.endswith(".fish"):
            continue
        for match in re.finditer(r"^alias\s+'?([^'=\s]+)'?=",
                                 read(os.path.join(conf_dir, entry)), re.MULTILINE):
            names.add(match.group(1))
    functions_dir = os.path.join(FISH, "functions")
    for root, _dirs, files in os.walk(functions_dir):
        for entry in files:
            if not entry.endswith(".fish"):
                continue
            for match in re.finditer(r"^function\s+'?([^'\s]+)'?",
                                     read(os.path.join(root, entry)), re.MULTILINE):
                names.add(match.group(1))
    return names


class AdvertisedCommandsTest(unittest.TestCase):
    def test_the_panel_advertises_something(self):
        self.assertGreater(len(advertised_commands()), 10)

    def test_every_advertised_command_exists(self):
        defined = defined_names()
        missing = [c for c in advertised_commands()
                   if c not in defined and c not in EXTERNAL]
        self.assertEqual(missing, [],
                         f"the login panel names commands that do not exist: {missing}")

    def test_the_commands_this_release_added_are_on_it(self):
        advertised = advertised_commands()
        # `tui` was here until 13.08.2026, when ownerp_tui.py was withdrawn.
        # Its replacements are `konsole` (full screen) and `dostat` (text).
        for command in ("docron", "doval", "konsole", "dostat",
                        "wizup", "wizbk"):
            self.assertIn(command, advertised)

    def test_dosize_is_defined_and_advertised(self):
        self.assertIn("dosize", defined_names())
        self.assertIn("dosize", advertised_commands())

    def test_pgup_is_defined_and_advertised(self):
        self.assertIn("pgup", defined_names())
        self.assertIn("pgup", advertised_commands())

    def test_the_single_module_flags_are_advertised_and_exist(self):
        """The panel names doup's --modules/--install in a footer line. The
        row extractor above does not see footers, so this pins both that the
        line is there and that doup still has the flags it names."""
        panel = code(HELP)
        self.assertIn("doup -s NAME --modules MOD", panel)
        self.assertIn("--install MOD", panel)
        doup = read(os.path.join(REPO, "scripts", "update_docker_odoo.py"))
        self.assertIn("parser.add_argument('--modules'", doup)
        self.assertIn("parser.add_argument('--install'", doup)

    def test_the_withdrawn_tui_is_no_longer_advertised(self):
        """A panel that names a command an operator cannot run is worse than
        one that omits it: they type it at 3am and get 'command not found'."""
        self.assertNotIn("tui", advertised_commands())


class LoginBehaviourTest(unittest.TestCase):
    def test_the_panel_is_shown_once_per_session(self):
        """A tmux session with six panes must not print it six times."""
        text = read(PROMPT)
        self.assertIn("OWNERP_HELP_SHOWN", text)
        self.assertIn("not set -q OWNERP_HELP_SHOWN", text)

    def test_the_marker_is_exported(self):
        """`set -g` would not reach a child shell, so every tmux pane would
        print the panel again — which is the case the gate exists to prevent."""
        self.assertRegex(read(PROMPT), r"set -gx OWNERP_HELP_SHOWN")

    def test_the_gate_is_not_the_login_test(self):
        """`status is-login` was the first gate and never fired on a customer
        server: operators reach root with `sudo su`, and `su` without `-`
        starts an interactive shell that is not a login shell. fastfetch
        appeared, the panel did not."""
        self.assertNotIn("status is-login", code(PROMPT))

    def test_fastfetch_still_runs_on_every_interactive_shell(self):
        self.assertIn("fastfetch", read(PROMPT))

    def test_a_missing_function_does_not_break_the_login(self):
        """An older server gets the file after the config; the guard matters."""
        self.assertIn("functions -q ownerp-help", read(PROMPT))

    def test_the_cron_overview_follows_the_panel(self):
        """`docron --brief` is printed at arrival, inside the once-per-session
        gate — after the panel, never on every pane."""
        text = code(PROMPT)
        gate = text.index("not set -q OWNERP_HELP_SHOWN")
        panel = text.index("ownerp-help", text.index("set -gx OWNERP_HELP_SHOWN"))
        cron = text.index("$HOME/ownerp_cron.py --brief")
        self.assertLess(gate, panel)
        self.assertLess(panel, cron)

    def test_the_cron_overview_stays_quiet_where_it_has_nothing_to_show(self):
        """No script (older server, or restricted mode, which never delivers
        it) or no cron file (fresh server: the script would print an error at
        every login): no output."""
        text = code(PROMPT)
        self.assertIn("test -x $HOME/ownerp_cron.py", text)
        self.assertIn("test -e /etc/cron.d/myodoo-maintenance", text)

    def test_help_is_reachable_by_name(self):
        aliases = read(os.path.join(FISH, "conf.d", "30-aliases-system.fish"))
        self.assertRegex(aliases, r"(?m)^alias help='ownerp-help'")


if __name__ == "__main__":
    unittest.main()

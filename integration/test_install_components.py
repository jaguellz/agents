"""Black-box installer contract tests; every install uses a disposable HOME."""

import errno
from fnmatch import fnmatchcase
import itertools
import os
import pty
import re
import select
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

import yaml

if sys.version_info >= (3, 11):
    import tomllib

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ("instructions", "agents", "skills")
ROLES = (
    "agent-expert", "analyst", "conductor", "critic", "fixer", "judge",
    "reviewer", "scraper", "simplifier", "supervisor", "tester", "worker",
)
SKILLS = (
    "conductor", "coop-plan", "coop-execute", "coop-review", "coop-cycle",
    "task-analyze", "critique-analysis", "make-code-review", "review-implementation",
    "review-contract", "tester", "judge", "diagnose-support", "design-agent-system",
    "antislop",
)
# Public target names and their established installation locations.
TARGETS = (
    ("codex", ".codex", "codex", ".toml", "AGENTS.md"),
    ("claude", ".claude", "claude", ".md", "CLAUDE.md"),
    ("opencode-user", ".config/opencode", "opencode", ".md", "AGENTS.md"),
)

READ_ONLY_ROLES = set(ROLES) - {"conductor", "fixer", "tester", "worker"}
EXTERNAL_ADDON_ROLE = "incident-investigation-addon"
ALLOWED_CHILDREN = {
    "agent-expert": {"scraper", "judge"},
    "analyst": {"scraper", "judge"},
    "conductor": set(ROLES) - {"conductor"},
    "critic": {"scraper", "analyst", "judge"},
    "fixer": {"scraper", "judge"},
    "judge": {"scraper"},
    "reviewer": {"scraper", "analyst", "judge"},
    "scraper": {"scraper", "judge"},
    "simplifier": set(),
    "supervisor": {"scraper", "judge"},
    "tester": {"tester", "scraper", "judge"},
    "worker": {"worker", "scraper", "judge"},
}


def tree_state(root, *, timestamps=True, checkout=None):
    """Record links without following them, including dangling/looping links."""
    result = {}
    for directory, dirs, files in os.walk(root, followlinks=False):
        for name in sorted(dirs + files):
            path = Path(directory) / name
            metadata = path.lstat()
            mode = metadata.st_mode
            if stat.S_ISLNK(mode):
                payload = os.readlink(path)
                if checkout is not None:
                    payload = payload.replace(str(checkout), "<checkout>")
            elif stat.S_ISREG(mode):
                payload = path.read_bytes()
            else:
                payload = None
            result[str(path.relative_to(root))] = (
                stat.S_IFMT(mode), stat.S_IMODE(mode), payload,
                metadata.st_mtime_ns if timestamps else None,
            )
    return result


class InstallComponentsIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="agents-components-")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.checkout = self.base / "checkout"
        self.checkout.mkdir()

        def ignore_cli_skills(directory, entries):
            if Path(directory) == ROOT / "skills":
                return [entry for entry in entries if entry.startswith("openspec-")]
            return []

        # Run the real current CLI in isolation, without importing its internals.
        # Copy installer inputs; OpenSpec CLI skills use fresh fixtures.
        for name in ("scripts", "agents", "skills"):
            shutil.copytree(ROOT / name, self.checkout / name, symlinks=True, ignore=ignore_cli_skills)
        for name in ("MAIN.md", "VERSION", "harness.defaults.yaml"):
            shutil.copy2(ROOT / name, self.checkout / name)
        self.home = self.new_home("home")

    def new_home(self, name):
        home = self.base / name
        home.mkdir()
        return home

    def environment(self, home):
        environment = os.environ.copy()
        environment.update(HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
        # Keep target discovery independent of tools installed on the host.
        environment["PATH"] = str(self.base / "empty-path")
        environment.pop("PYTHONPATH", None)
        return environment

    def command(self, *arguments):
        return [sys.executable, "-B", str(self.checkout / "scripts/agents_sync.py"), *arguments]

    def run_cli(self, *arguments, home=None, expected=0):
        completed = subprocess.run(
            self.command(*arguments), cwd=self.checkout,
            env=self.environment(home or self.home), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, expected, completed.stdout)
        return completed.stdout

    def assert_link(self, path, source):
        self.assertTrue(path.is_symlink(), str(path))
        self.assertEqual(path.resolve(), source.resolve())

    def assert_installed(self, home, selected, targets=TARGETS, extra_skills=()):
        self.assert_link(home / ".local/bin/agents-sync", self.checkout / "scripts/agents_sync.py")
        for _, directory, harness, suffix, instruction in targets:
            destination = home / directory
            if "instructions" in selected:
                installed_instruction = destination / instruction
                self.assert_link(installed_instruction, self.checkout / "MAIN.md")
                self.assertIn("Global Harness Contract", installed_instruction.read_text(encoding="utf-8"))
            else:
                self.assertFalse(os.path.lexists(destination / instruction))
            if "agents" in selected:
                self.assertEqual(
                    {path.name for path in (destination / "agents").iterdir()},
                    {role + suffix for role in ROLES},
                )
                for role in ROLES:
                    path = destination / "agents" / (role + suffix)
                    self.assertFalse(path.is_symlink(), str(path))
                    self.assertEqual(path.read_bytes(), (self.checkout / "agents" / harness / path.name).read_bytes())
            else:
                self.assertFalse(os.path.lexists(destination / "agents"))
            if "skills" in selected:
                self.assertEqual(
                    {path.name for path in (destination / "skills").iterdir()},
                    set(SKILLS) | set(extra_skills),
                )
                for skill in SKILLS:
                    self.assert_link(destination / "skills" / skill, self.checkout / "skills" / skill)
                    if skill == "antislop":
                        # Reading through the installed link catches an invalid
                        # YAML header that generation or link equality alone
                        # would not detect (e.g. an unquoted colon in a scalar).
                        installed = (destination / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
                        lines = installed.splitlines()
                        self.assertEqual(lines[0], "---")
                        self.assertIn("---", lines[1:])
                        header = yaml.safe_load("\n".join(lines[1:lines.index("---", 1)]))
                        self.assertIsInstance(header, dict)
                        self.assertEqual(header.get("name"), skill)
                        self.assertIsInstance(header.get("description"), str)
                        self.assertTrue(header["description"].strip())
            else:
                self.assertFalse(os.path.lexists(destination / "skills"))

    def break_generator(self):
        (self.checkout / "scripts/generate_agents.py").write_text(
            "from pathlib import Path\n"
            "Path(__file__).with_name('GENERATION_WAS_RUN').write_text('unexpected')\n"
            "raise SystemExit(73)\n", encoding="utf-8",
        )

    def test_every_nonempty_subset_installs_and_checks_only_supported_harnesses(self):
        for size in range(1, len(COMPONENTS) + 1):
            for selected in itertools.combinations(COMPONENTS, size):
                with self.subTest(components=selected):
                    home = self.new_home("-".join(selected))
                    arguments = ("--all", "--components", ",".join(selected))
                    output = self.run_cli(*arguments, home=home)
                    self.assert_installed(home, selected)
                    self.assertEqual(
                        {path.name for path in home.iterdir()},
                        {".local", ".codex", ".claude", ".config"},
                    )
                    if "agents" in selected:
                        self.assertIn("restart Codex", output)
                    else:
                        self.assertNotIn("restart Codex", output)
                        self.assertNotIn("role files changed", output)
                    before = (tree_state(home), tree_state(self.checkout))
                    self.run_cli(*arguments, "--check", home=home)
                    self.assertEqual(before, (tree_state(home), tree_state(self.checkout)))

    def test_installed_swarm_roles_keep_read_write_boundaries_and_deliver_child_policy(self):
        # Force real generation on the install path. A stale checked-in copy
        # cannot make the generation/installation scenario pass.
        for _, _, harness, suffix, _ in TARGETS:
            for role in ROLES:
                (self.checkout / "agents" / harness / (role + suffix)).unlink()

        self.run_cli("--all", "--components", "agents,skills")
        self.assert_installed(self.home, ("agents", "skills"))
        self.run_cli("--all", "--components", "agents,skills", "--check")

        for role in ROLES:
            prompt = (self.checkout / "agents/prompts" / (role + ".md")).read_text().strip()
            for _, directory, harness, suffix, _ in TARGETS:
                with self.subTest(role=role, harness=harness):
                    path = self.home / directory / "agents" / (role + suffix)
                    installed = path.read_text()
                    if role == "fixer":
                        self.assertIn("$diagnose-support", installed)
                        installed_skill = self.home / directory / "skills/diagnose-support/SKILL.md"
                        self.assertEqual(
                            installed_skill.read_bytes(),
                            (self.checkout / "skills/diagnose-support/SKILL.md").read_bytes(),
                        )
                    if harness == "codex":
                        self.assert_codex_role(installed, role, prompt)
                        continue
                    _, frontmatter, body = installed.split("---", 2)
                    self.assertEqual(body.strip(), prompt)
                    metadata = yaml.safe_load(frontmatter)
                    if harness == "claude":
                        self.assert_claude_role(metadata, role)
                    else:
                        self.assert_opencode_role(metadata, role)

    def assert_codex_role(self, installed, role, prompt):
        sandbox = "read-only" if role in READ_ONLY_ROLES else "workspace-write"
        model = "gpt-6.2-sol" if role in {"fixer", "scraper"} else "gpt-6.3-astra"
        effort = "medium" if role in {"fixer", "simplifier", "tester", "worker"} else "high"
        if sys.version_info >= (3, 11):
            metadata = tomllib.loads(installed)
            self.assertEqual(metadata["developer_instructions"].strip(), prompt)
            self.assertEqual(metadata["sandbox_mode"], sandbox)
            self.assertEqual(metadata["model"], model)
            self.assertEqual(metadata["model_reasoning_effort"], effort)
        else:
            metadata, opening, body = installed.partition('developer_instructions = """\n')
            self.assertTrue(opening)
            self.assertEqual(body.removesuffix('"""\n').strip(), prompt)
            self.assertIn(f'sandbox_mode = "{sandbox}"', metadata.splitlines())
            self.assertIn(f'model = "{model}"', metadata.splitlines())
            self.assertIn(f'model_reasoning_effort = "{effort}"', metadata.splitlines())

    def assert_claude_role(self, metadata, role):
        tools = metadata["tools"]
        if isinstance(tools, str):
            tools = re.split(r",\s*(?![^()]*\))", tools)
        tools = [tool.strip() for tool in tools]
        names = {tool.partition("(")[0] for tool in tools}
        if role == "simplifier":
            self.assertIn("Read", names)
            self.assertTrue(names <= {"Read", "Grep", "Glob", "Skill"}, tools)
            self.assertFalse(names & {"Agent", "Task"})
            return
        self.assertEqual(metadata["model"], "inherit")
        self.assertEqual(metadata["effort"], "medium" if role in {"fixer", "tester", "worker"} else "high")
        expected = {"Read", "Grep", "Glob", "Bash", "SendMessage"}
        if role not in READ_ONLY_ROLES:
            expected.update({"Edit", "Write"})
        if role in {"fixer", "supervisor"}:
            expected.add("mcp__memory__*")
        self.assertEqual(names - {"Agent", "Task"}, expected)
        spawn_tools = [tool for tool in tools if tool.partition("(")[0] in {"Agent", "Task"}]
        self.assertEqual(len(spawn_tools), 1, spawn_tools)
        if role == "conductor":
            self.assertIn(spawn_tools[0], {"Agent", "Task"})
            return
        # Claude applies type arguments when this role is used as the main agent.
        typed = re.fullmatch(r"(?:Agent|Task)\(([^()]+)\)", spawn_tools[0])
        self.assertIsNotNone(typed, spawn_tools[0])
        children = {child.strip() for child in typed[1].split(",")}
        self.assertNotIn(EXTERNAL_ADDON_ROLE, children)
        self.assertEqual(children, ALLOWED_CHILDREN[role])

    def assert_opencode_role(self, metadata, role):
        self.assertEqual(metadata["mode"], "all" if role == "conductor" else "subagent")
        model = "openai/gpt-6.2-sol" if role in {"fixer", "scraper"} else "openai/gpt-6.3-astra"
        effort = "medium" if role in {"fixer", "simplifier", "tester", "worker"} else "high"
        self.assertEqual(metadata["model"], model)
        self.assertEqual(metadata["effort"], effort)
        if role == "simplifier":
            # The permission-only form avoids legacy tools metadata
            # overriding the ordering of effective permission rules.
            self.assertNotIn("tools", metadata)
        else:
            self.assertEqual({tool: enabled for tool, enabled in metadata["tools"].items() if tool != "task"}, {
                "bash": True, "read": True, "edit": role not in READ_ONLY_ROLES,
                "glob": True, "grep": True, "skill": True,
            })
        permission = metadata.get("permission", {})
        if role == "simplifier":
            self.assertIsInstance(permission, dict)
            self.assertEqual(permission.get("*"), "deny")
            allowed_actions = {
                pattern for pattern, value in permission.items()
                if value == "allow" or isinstance(value, dict) and "allow" in value.values()
            }
            self.assertLessEqual(allowed_actions, {"read", "grep", "glob", "skill"})
            # OpenCode selects the last matching permission. Check effective
            # access, not merely the absence of a Memory-specific allow rule.
            for action, expected in (
                ("read", "allow"),
                ("glob", "allow"),
                ("grep", "allow"),
                ("skill", "allow"),
                ("bash", "deny"),
                ("edit", "deny"),
                ("write", "deny"),
                ("memory_ump_remember", "deny"),
                ("memory_ump_revise", "deny"),
                ("unlisted_writable_mcp_action", "deny"),
            ):
                with self.subTest(action=action):
                    rules = [value for pattern, value in permission.items() if fnmatchcase(action, pattern)]
                    self.assertTrue(rules, f"No permission rule for {action}")
                    effective = rules[-1]
                    if isinstance(effective, dict):
                        effective = effective.get("*")
                    self.assertEqual(effective, expected)
        if role == "fixer":
            # OpenCode prefixes the server name and normalizes the dot in ump.*.
            self.assertIsInstance(permission, dict)
            for operation in ("capabilities", "get", "recall", "remember", "revise"):
                tool = f"memory_ump_{operation}"
                rules = [
                    action for pattern, action in permission.items()
                    if isinstance(action, str) and fnmatchcase(tool, pattern)
                ]
                if rules:
                    self.assertNotEqual(rules[-1], "deny", tool)
        task = permission if isinstance(permission, str) else permission.get("task")
        allowed = ALLOWED_CHILDREN[role]
        if role == "conductor":
            allowed = allowed | {EXTERNAL_ADDON_ROLE}
            candidates = sorted(allowed)
            if task is None:
                legacy = "allow" if metadata["tools"].get("task", True) else "deny"
                task = permission.get("*", legacy)
        else:
            self.assertIsInstance(task, dict)
            if role == "simplifier":
                self.assertEqual(task.get("*"), "deny")
            self.assertEqual({pattern for pattern, action in task.items() if action == "allow"}, allowed)
            candidates = ROLES + ("general", "explore", "unknown-agent", "scraper-shadow", EXTERNAL_ADDON_ROLE)
        for child in candidates:
            with self.subTest(child=child):
                action = task
                if isinstance(task, dict):
                    matches = [action for pattern, action in task.items() if fnmatchcase(child, pattern)]
                    self.assertTrue(matches, f"No explicit task rule for {child}")
                    action = matches[-1]
                self.assertEqual(action, "allow" if child in allowed else "deny")

    def test_each_explicit_target_limits_writes_to_that_harness(self):
        for target in TARGETS:
            with self.subTest(target=target[0]):
                home = self.new_home(target[0])
                self.run_cli("--targets", target[0], "--components", "instructions", home=home)
                self.assert_installed(home, ("instructions",), (target,))
                for other in TARGETS:
                    if other != target:
                        self.assertFalse((home / other[1]).exists())

    def test_skill_install_uses_the_base_catalog_in_a_checkout_with_an_unlisted_skill(self):
        source = self.checkout / "skills/diagnose-support/SKILL.md"
        content = source.read_text(encoding="utf-8").rstrip()
        marker = "Diagnostics packaging fixture: local application diagnostics."
        source.write_text(content + "\n\n" + marker + "\n", encoding="utf-8")

        unlisted = "third-party-diagnostics"
        unlisted_source = self.checkout / "skills" / unlisted / "SKILL.md"
        unlisted_source.parent.mkdir()
        unlisted_source.write_text(
            f"---\nname: {unlisted}\ndescription: Fixture for a separately owned skill.\n---\n"
            "# Third-party diagnostics\n",
            encoding="utf-8",
        )
        checkout_before = tree_state(unlisted_source.parent)
        arguments = ("--all", "--components", "agents,skills")
        self.run_cli(*arguments)
        self.assert_installed(self.home, ("agents", "skills"))
        for target, directory, _, _, _ in TARGETS:
            with self.subTest(target=target):
                skills = self.home / directory / "skills"
                self.assertIn(marker, (skills / "diagnose-support/SKILL.md").read_text(encoding="utf-8"))
                self.assertFalse(os.path.lexists(skills / unlisted))
        self.assertEqual(checkout_before, tree_state(unlisted_source.parent))

        before = (tree_state(self.home), tree_state(self.checkout))
        self.run_cli(*arguments, "--check")
        self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))

    def test_install_and_check_preserve_tool_owned_openspec_skills_on_every_target(self):
        native_skill = "openspec-archive-change"
        external_skills = ("openspec-init", "openspec-install", native_skill)
        plugin = self.base / "plugin/openspec-install"
        plugin.mkdir(parents=True)
        (plugin / "SKILL.md").write_text("plugin-owned installer\n")
        plugin_before = tree_state(plugin)
        for _, directory, _, _, _ in TARGETS:
            skills = self.home / directory / "skills"
            initializer = skills / "openspec-init"
            initializer.mkdir(parents=True)
            (initializer / "SKILL.md").write_text("plugin-owned initialization\n")
            fixture = initializer / "references/keep.md"
            fixture.parent.mkdir()
            fixture.write_text("preserve local adapter details\n")
            fixture.chmod(0o640)
            (skills / "openspec-install").symlink_to(plugin, target_is_directory=True)
            native = skills / native_skill
            native.mkdir()
            (native / "SKILL.md").write_text("OpenSpec CLI archive workflow\n", encoding="utf-8")

        def external_state():
            return {
                target: {
                    path: state
                    for path, state in tree_state(self.home / directory / "skills").items()
                    if path.split("/")[0] in external_skills
                }
                for target, directory, _, _, _ in TARGETS
            }

        original = external_state()
        arguments = ("--all", "--components", "skills")
        for operation in ("install", "repeat install", "check"):
            with self.subTest(operation=operation):
                before = (tree_state(self.home), tree_state(self.checkout))
                extra_arguments = ("--check",) if operation == "check" else ()
                self.run_cli(*arguments, *extra_arguments)
                self.assert_installed(self.home, ("skills",), extra_skills=external_skills)
                for _, directory, _, _, _ in TARGETS:
                    adapter = self.home / directory / "skills/coop-plan/references/openspec.md"
                    self.assertEqual(
                        adapter.read_bytes(),
                        (self.checkout / "skills/coop-plan/references/openspec.md").read_bytes(),
                    )
                self.assertEqual(external_state(), original)
                self.assertEqual(tree_state(plugin), plugin_before)
                if operation == "check":
                    self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))

    def test_generation_is_independent_of_cli_owned_openspec_skills(self):
        native_skill = "openspec-archive-change"
        native = self.checkout / "skills" / native_skill / "SKILL.md"
        native.parent.mkdir()
        unknown = "sample-unknown-workflow"
        native.write_text(
            f"---\nname: {native_skill}\ndescription: Fixture for the native OpenSpec workflow.\n---\n"
            f"Continue with ${unknown}.\n",
            encoding="utf-8",
        )
        original = tree_state(native.parent)
        arguments = ("--all", "--components", "agents,skills")
        self.run_cli(*arguments)
        self.assert_installed(self.home, ("agents", "skills"))
        self.run_cli(*arguments, "--check")

        managed = self.checkout / "skills/coop-plan/SKILL.md"
        self.assertIn(self.checkout.resolve(), managed.resolve().parents)
        with managed.open("a", encoding="utf-8") as skill:
            skill.write(f"\n\nContinue with ${unknown} or ${native_skill}.\n")
        output = self.run_cli(*arguments, "--check", expected=1)
        for reference in (unknown, native_skill):
            self.assertIn(f"{managed.relative_to(self.checkout)}: unknown skill ${reference}", output)
        self.assertNotIn(str(native.relative_to(self.checkout)), output)
        self.assertEqual(tree_state(native.parent), original)

    def test_retired_managed_skill_link_is_reported_and_preserved(self):
        arguments = ("--all", "--components", "skills")
        self.run_cli(*arguments)

        local_skill = "extra-diagnostics"
        retired = self.home / ".codex/skills" / local_skill
        retired.symlink_to(self.checkout / "skills" / local_skill)
        foreign = self.home / ".claude/skills" / local_skill
        foreign_source = self.base / "addons" / local_skill
        foreign_source.mkdir(parents=True)
        (foreign_source / "SKILL.md").write_text("addon-owned diagnostics\n")
        foreign.symlink_to(foreign_source)
        operator = self.home / ".config/opencode/skills" / local_skill
        operator.mkdir()
        (operator / "SKILL.md").write_text("operator-owned skill\n")
        before = (tree_state(self.home), tree_state(self.checkout), tree_state(foreign_source))

        for options, expected in ((("--check",), 1), ((), 0)):
            with self.subTest(check=bool(options)):
                output = self.run_cli(*arguments, *options, expected=expected)
                retired_lines = [
                    line for line in output.splitlines()
                    if "retired" in line.lower() and str(retired) in line
                ]
                self.assertEqual(len(retired_lines), 1, output)
                self.assertNotIn(str(foreign), output)
                self.assertNotIn(str(operator), output)
                self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout), tree_state(foreign_source)))

    def test_omitted_components_equals_explicit_all_components(self):
        default_home = self.new_home("default")
        explicit_home = self.new_home("explicit")
        self.run_cli("--all", home=default_home)
        # Reversed order is still the same valid set.
        self.run_cli("--all", "--components", "skills,agents,instructions", home=explicit_home)
        self.assert_installed(default_home, COMPONENTS)
        self.assertEqual(
            tree_state(default_home, timestamps=False, checkout=self.checkout),
            tree_state(explicit_home, timestamps=False, checkout=self.checkout),
        )

    def test_explicit_target_and_component_combinations_compose(self):
        self.run_cli("--targets", "claude,codex", "--components", "skills,instructions")
        self.assert_installed(self.home, ("skills", "instructions"), TARGETS[:2])
        for other in TARGETS[2:]:
            self.assertFalse((self.home / other[1]).exists())
        before = (tree_state(self.home), tree_state(self.checkout))
        self.run_cli("--targets", "codex,claude", "--components", "instructions,skills", "--check")
        self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))

    def test_invalid_components_are_atomic_even_with_broken_generator(self):
        self.break_generator()
        invalid = ("", " ", "instructions,", ",skills", "agents,,skills", "agents,agents",
                   "instructions, instructions", " skills", "skills ", "unknown", "Agents",
                   "instructions,unknown")
        for value in invalid:
            for check in (False, True):
                with self.subTest(value=value, check=check):
                    before = (tree_state(self.home), tree_state(self.checkout))
                    arguments = ["--all", "--components", value]
                    if check:
                        arguments.append("--check")
                    self.run_cli(*arguments, expected=2)
                    self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))
        self.assertFalse((self.checkout / "scripts/GENERATION_WAS_RUN").exists())

    def test_excluding_agents_skips_generation_and_unselected_conflicts(self):
        self.break_generator()
        for selected in (("instructions",), ("skills",), ("instructions", "skills")):
            with self.subTest(components=selected):
                home = self.new_home("skip-" + "-".join(selected))
                target = home / ".codex"
                target.mkdir()
                # A loop fails if the excluded agent destination is inspected.
                (target / "agents").symlink_to("agents")
                if "instructions" not in selected:
                    (target / "AGENTS.md").write_text("local instructions")
                    (target / "AGENTS.backup.md").write_text("existing backup")
                if "skills" not in selected:
                    (target / "skills").symlink_to("skills")
                original = tree_state(home)
                checkout_before = tree_state(self.checkout)
                arguments = ("--targets", "codex", "--components", ",".join(selected))
                output = self.run_cli(*arguments, home=home)
                self.assertNotIn("restart Codex", output)
                self.assertNotIn("conflict", output)
                after = tree_state(home)
                for path, state in original.items():
                    # The selected installer can add entries to the target directory.
                    if path != ".codex":
                        self.assertEqual(after[path], state)
                self.assertEqual(checkout_before, tree_state(self.checkout))
                before_check = tree_state(home)
                self.run_cli(*arguments, "--check", home=home)
                self.assertEqual(before_check, tree_state(home))

    def test_check_detects_only_selected_drift_without_writes(self):
        self.run_cli("--all")
        for selected in COMPONENTS:
            with self.subTest(selected=selected):
                target = self.home / ".codex"
                if selected == "instructions":
                    path = target / "AGENTS.md"
                    path.unlink()
                    path.write_text("local instruction drift")
                elif selected == "agents":
                    path = target / "agents/worker.toml"
                    path.write_text("stale role copy")
                else:
                    path = target / "skills/tester"
                    path.unlink()
                    path.mkdir()
                before = (tree_state(self.home), tree_state(self.checkout))
                self.run_cli("--targets", "codex", "--components", selected, "--check", expected=1)
                self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))
                for unselected in set(COMPONENTS) - {selected}:
                    # All previous drifts remain. They must be ignored when excluded.
                    if COMPONENTS.index(unselected) > COMPONENTS.index(selected):
                        self.run_cli("--targets", "codex", "--components", unselected, "--check")
                        self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))

    def test_fresh_check_keeps_home_and_checkout_unchanged(self):
        for selected in COMPONENTS:
            with self.subTest(selected=selected):
                before = (tree_state(self.home), tree_state(self.checkout))
                self.run_cli("--all", "--components", selected, "--check", expected=1)
                self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))

    def test_installed_launcher_check_without_bytecode_flags_is_read_only(self):
        self.run_cli("--targets", "codex")
        executable_dir = self.base / "launcher-path"
        executable_dir.mkdir()
        (executable_dir / "python3").symlink_to(sys.executable)
        environment = self.environment(self.home)
        environment.pop("PYTHONDONTWRITEBYTECODE")
        environment["PATH"] = str(executable_dir)
        before = (tree_state(self.home), tree_state(self.checkout))

        result = subprocess.run(
            (str(self.home / ".local/bin/agents-sync"), "--targets", "codex", "--check"),
            cwd=self.checkout, env=environment, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
        )

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))

    def test_agents_selection_regenerates_and_replaces_legacy_links(self):
        source = self.checkout / "agents/codex/worker.toml"
        original = source.read_bytes()
        source.write_text("stale generated output")
        destination = self.home / ".codex/agents/worker.toml"
        destination.parent.mkdir(parents=True)
        destination.symlink_to(source)
        output = self.run_cli("--targets", "codex", "--components", "agents")
        self.assertEqual(source.read_bytes(), original)
        self.assert_installed(self.home, ("agents",), (TARGETS[0],))
        self.assertIn("restart Codex", output)
        self.run_cli("--targets", "codex", "--components", "agents", "--check")
        output = self.run_cli("--targets", "codex", "--components", "agents")
        self.assertNotIn("restart Codex", output)

    def test_instruction_backup_and_skill_conflicts_remain_component_local(self):
        target = self.home / ".codex"
        target.mkdir()
        instruction = target / "AGENTS.md"
        instruction.write_text("operator instructions")
        self.run_cli("--targets", "codex", "--components", "instructions")
        self.assert_link(instruction, self.checkout / "MAIN.md")
        self.assertEqual((target / "AGENTS.backup.md").read_text(), "operator instructions")
        instruction.unlink()
        instruction.write_text("second local instruction")
        conflict = target / "skills/tester"
        conflict.mkdir(parents=True)
        (conflict / "keep").write_text("local skill")
        self.run_cli("--targets", "codex", "--components", "instructions", expected=1)
        self.assertEqual(instruction.read_text(), "second local instruction")
        self.run_cli("--targets", "codex", "--components", "skills", expected=1)
        self.assertEqual((conflict / "keep").read_text(), "local skill")
        self.assertFalse((target / "agents").exists())

    def test_custom_opencode_root_respects_component_selection(self):
        custom = self.home / "custom-opencode"
        self.run_cli("--targets", "opencode-user", "--opencode-user-dir", str(custom),
                     "--components", "skills,instructions")
        self.assert_link(custom / "AGENTS.md", self.checkout / "MAIN.md")
        for skill in SKILLS:
            self.assert_link(custom / "skills" / skill, self.checkout / "skills" / skill)
        self.assertFalse((custom / "agents").exists())
        self.assertFalse((self.home / ".config/opencode").exists())
        self.run_cli("--targets", "opencode-user", "--opencode-user-dir", str(custom),
                     "--components", "skills,instructions", "--check")

    def test_repeat_schema_delivers_group_overrides_only_to_its_targets(self):
        (self.checkout / "harness.yaml").write_text(
            """harness:
  - schema: codex
    targets: ["~/primary", "~/secondary"]
    models:
      worker:
        model: workstation-model
        effort: high
  - schema: codex
    targets: ["~/isolated"]
    models:
      worker:
        model: isolated-model
  - schema: opencode
    targets: ["~/project-opencode"]
""",
            encoding="utf-8",
        )
        sources = tree_state(self.checkout / "agents", timestamps=False)
        arguments = ("--targets", "codex", "--components", "agents")
        self.run_cli(*arguments)
        expected = (
            ("primary", "workstation-model", "high"),
            ("secondary", "workstation-model", "high"),
            ("isolated", "isolated-model", "medium"),
        )
        for directory, model, effort in expected:
            with self.subTest(directory=directory):
                roles = self.home / directory / "agents"
                worker = (roles / "worker.toml").read_text(encoding="utf-8")
                self.assertIn(f'model = "{model}"', worker)
                self.assertIn(f'model_reasoning_effort = "{effort}"', worker)
                self.assertEqual(
                    (roles / "reviewer.toml").read_bytes(),
                    (self.checkout / "agents/codex/reviewer.toml").read_bytes(),
                )
        self.assertFalse((self.home / "project-opencode").exists())
        for _, default_directory, _, _, _ in TARGETS:
            self.assertFalse((self.home / default_directory).exists())
        self.assertEqual(tree_state(self.checkout / "agents", timestamps=False), sources)

        before = (tree_state(self.home), tree_state(self.checkout))
        self.run_cli(*arguments, "--check")
        self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))
        worker = self.home / "isolated/agents/worker.toml"
        worker.write_bytes((self.checkout / "agents/codex/worker.toml").read_bytes())
        before_drift_check = (tree_state(self.home), tree_state(self.checkout))
        self.run_cli(*arguments, "--check", expected=1)
        self.assertEqual(before_drift_check, (tree_state(self.home), tree_state(self.checkout)))

        self.run_cli("--targets", "opencode", "--components", "instructions")
        self.assert_link(self.home / "project-opencode/AGENTS.md", self.checkout / "MAIN.md")

    def test_role_override_cannot_write_through_a_target_alias_to_generated_sources(self):
        agents = self.home / "aliased/agents"
        agents.parent.mkdir()
        canonical = self.checkout / "agents/codex"
        agents.symlink_to(canonical, target_is_directory=True)
        (self.checkout / "harness.yaml").write_text(
            """harness:
  - schema: codex
    targets: ["~/aliased"]
    models:
      worker:
        model: isolated-model
""",
            encoding="utf-8",
        )
        before = tree_state(canonical)

        for options in (("--check",), ()):
            with self.subTest(check=bool(options)):
                self.run_cli("--targets", "codex", "--components", "agents", *options, expected=1)
                self.assertEqual(before, tree_state(canonical))
                self.assert_link(agents, canonical)

    def test_invalid_local_config_fails_without_fallback_or_writes(self):
        self.break_generator()
        valid_entry = '  - schema: codex\n    targets: ["~/shared"]\n'
        invalid = {
            "malformed YAML": "harness: [\n",
            "unknown schema": 'harness:\n  - schema: invalid\n    targets: ["~/shared"]\n',
            "duplicate root": "harness:\n" + valid_entry
            + '  - schema: claude\n    targets: ["~/parent/../shared"]\n',
            "unknown role": "harness:\n" + valid_entry
            + '    models: {unknown-role: {model: "local"}}\n',
            "unknown model fields": "harness:\n" + valid_entry
            + '    models: {worker: {provider: "local"}}\n',
        }
        for reason, content in invalid.items():
            with self.subTest(reason=reason):
                (self.checkout / "harness.yaml").write_text(content, encoding="utf-8")
                before = (tree_state(self.home), tree_state(self.checkout))
                self.run_cli("--all", expected=2)
                self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))

    def test_legacy_opencode_override_rejects_multiple_configured_roots(self):
        (self.checkout / "harness.yaml").write_text(
            'harness:\n  - schema: opencode\n    targets: ["~/one", "~/two"]\n',
            encoding="utf-8",
        )
        before = (tree_state(self.home), tree_state(self.checkout))
        self.run_cli(
            "--targets", "opencode-user",
            "--opencode-user-dir", str(self.home / "legacy-override"),
            expected=2,
        )
        self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))

    def test_configure_requires_a_terminal_and_preserves_files(self):
        before = (tree_state(self.home), tree_state(self.checkout))
        self.run_cli("configure", expected=2)
        self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))

    def test_gui_help_starts_without_a_display_or_writes(self):
        before = (tree_state(self.home), tree_state(self.checkout))
        output = self.run_cli("ui", "--help")
        self.assertIn("agents-sync ui", output)
        self.assertEqual(before, (tree_state(self.home), tree_state(self.checkout)))

    def test_gui_edits_repeated_targets_and_separates_save_check_and_install(self):
        if sys.platform == "darwin" and os.environ.get("AGENTS_RUN_GUI_TESTS") != "1":
            self.skipTest("macOS Tk integration requires AGENTS_RUN_GUI_TESTS=1 in a graphical session")
        self.checkout.joinpath("harness.yaml").write_text(
            "harness:\n"
            '  - schema: claude\n    targets: ["~/gui-default"]\n'
            '  - schema: claude\n    targets: ["~/gui-first", "~/gui-second"]\n',
            encoding="utf-8",
        )
        drive = textwrap.dedent('''
            import sys
            import time
            from pathlib import Path
            from unittest.mock import patch

            try:
                import tkinter as tk
            except ImportError:
                raise SystemExit(77)
            try:
                root = tk.Tk()
            except tk.TclError as error:
                if "display" in str(error).lower():
                    raise SystemExit(77)
                raise
            print("Tk test display initialized", flush=True)
            root.withdraw()

            sys.path.insert(0, str(Path("scripts").resolve()))
            import agents_sync
            from configure_harness_gui import HarnessWindow

            home = Path.home()
            launcher = home / ".local/bin/agents-sync"
            config = Path("harness.yaml")
            original = config.read_bytes()
            groups, defaults, save, synchronize = agents_sync.editor_session()
            group = 1

            def finish():
                deadline = time.monotonic() + 8
                while window.busy and time.monotonic() < deadline:
                    root.update()
                    time.sleep(0.01)
                assert not window.busy, "GUI operation did not finish"
                return window.output.get("1.0", tk.END)

            try:
                with patch("tkinter.messagebox.askyesno", side_effect=(False, True, True)) as approve, \\
                     patch("tkinter.messagebox.showerror"):
                    window = HarnessWindow(
                        root, groups, agents_sync.ROLES, agents_sync.SCHEMAS,
                        defaults, save, synchronize,
                    )
                    window.refresh_groups(index=group)
                    window.role_table.selection_set("worker", "tester")
                    window.model_value.set("GuiSelectedModel")
                    window.effort_value.set("high")
                    window.apply_roles()

                    window.role_table.selection_set("tester")
                    window.model_value.set("")
                    window.effort_value.set("-")
                    window.apply_roles()

                    if root.tk.call("tk", "windowingsystem") == "aqua":
                        with patch("tkinter.messagebox.askyesno", return_value=False) as decline:
                            root.tk.call("::tk::mac::Quit")
                        assert decline.call_count == 1, "macOS Quit skipped confirmation"
                        assert root.winfo_exists(), "declining macOS Quit closed the window"

                    assert config.read_bytes() == original, "editing wrote YAML"
                    assert not launcher.exists()
                    window.save_config()
                    assert config.read_bytes() != original, "Save did not write YAML"
                    assert not launcher.exists()
                    assert not (home / "gui-first").exists(), "Save installed files"

                    window.start_operation(check=True)
                    assert str(home / "gui-first") in finish(), "missing GUI check output"
                    assert not launcher.exists(), "Check installed files"

                    window.start_operation(check=False)
                    finish()
                    assert approve.call_count == 1
                    assert not launcher.exists(), "Declined Install wrote files"

                    window.start_operation(check=False)
                    assert str(home / "gui-first") in finish(), "missing GUI install output"
                    assert approve.call_count == 2
                    assert launcher.exists()

                    installed = (home / "gui-first/agents/worker.md").read_bytes()
                    config.write_text(
                        'harness:\\n  - schema: claude\\n    targets: ["~/gui-unapproved"]\\n',
                        encoding="utf-8",
                    )
                    window.start_operation(check=False)
                    finish()
                    assert not (home / "gui-unapproved").exists(), "Install used unconfirmed YAML"
                    assert (home / "gui-first/agents/worker.md").read_bytes() == installed
            finally:
                root.destroy()
        ''')
        result = subprocess.run(
            (sys.executable, "-B", "-c", drive),
            cwd=self.checkout, env=self.environment(self.home), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False, timeout=30,
        )
        if result.returncode == 77:
            if sys.platform == "darwin":
                self.fail("Tk is unavailable: AGENTS_RUN_GUI_TESTS=1 requires Tk and a graphical macOS session")
            self.skipTest("Tk cannot open a display in this environment")
        self.assertEqual(result.returncode, 0, result.stdout)

        def installed_model(root_name, role):
            filename = self.home / root_name / "agents" / f"{role}.md"
            return yaml.safe_load(filename.read_text(encoding="utf-8").split("---", 2)[1])

        for target in ("gui-first", "gui-second"):
            self.assertEqual(installed_model(target, "worker")["model"], "GuiSelectedModel")
            self.assertEqual(installed_model(target, "worker")["effort"], "high")
            self.assertEqual(installed_model(target, "tester")["model"], "GuiSelectedModel")
            original_tester = self.checkout / "agents/claude/tester.md"
            baseline = yaml.safe_load(original_tester.read_text(encoding="utf-8").split("---", 2)[1])
            self.assertEqual(installed_model(target, "tester")["effort"], baseline["effort"])
        self.assertEqual(installed_model("gui-default", "worker")["model"], "inherit")

    def run_terminal(self, arguments, prompt, keystrokes):
        master, slave = pty.openpty()
        process = subprocess.Popen(
            self.command(*arguments), cwd=self.checkout,
            env=self.environment(self.home), stdin=slave, stdout=slave, stderr=slave,
        )
        os.close(slave)
        output = bytearray()
        sent = False
        deadline = time.monotonic() + 15
        try:
            while time.monotonic() < deadline:
                ready, _, _ = select.select([master], [], [], 0.1)
                if ready:
                    try:
                        chunk = os.read(master, 65536)
                    except OSError as error:
                        if error.errno != errno.EIO:
                            raise
                        break
                    if not chunk:
                        break
                    output.extend(chunk)
                    if not sent and prompt in output:
                        os.write(master, keystrokes)
                        sent = True
                if process.poll() is not None and not ready:
                    break
            try:
                process.wait(timeout=max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                self.fail("terminal command did not finish: " + output.decode(errors="replace"))
            self.assertEqual(process.returncode, 0, output.decode(errors="replace"))
            self.assertTrue(sent, output.decode(errors="replace"))
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            os.close(master)
        return output.decode(errors="replace")

    def test_interactive_target_selection_needs_no_component_prompt(self):
        # Empty PATH means no default targets; select the first.
        self.run_terminal(("--components", "instructions"), b"Q: cancel", b" \n")
        self.assert_installed(self.home, ("instructions",), (TARGETS[0],))
        for other in TARGETS[1:]:
            self.assertFalse((self.home / other[1]).exists())

    def test_configure_saves_batch_edits_before_separate_check_and_install_actions(self):
        before = tree_state(self.home)
        output = self.run_terminal(
            ("configure",), b"Action: ",
            b"a\nclaude\n~/terminal-first\n~/terminal-second\n\nm\n4\n1,2\nLocalBulkModel\ns\nq\n",
        )
        self.assertIn("Configuration saved.", output)
        self.assertEqual(before, tree_state(self.home))
        config = yaml.safe_load((self.checkout / "harness.yaml").read_bytes())
        group = config["harness"][-1]
        self.assertEqual(group["schema"], "claude")
        self.assertEqual(
            [self.home / path[2:] if path.startswith("~/") else Path(path)
             for path in group["targets"]],
            [self.home / "terminal-first", self.home / "terminal-second"],
        )
        self.assertEqual(group["models"], {
            "agent-expert": {"model": "LocalBulkModel"},
            "analyst": {"model": "LocalBulkModel"},
        })

        output = self.run_terminal(
            ("configure",), b"Action: ", b"c\ni\ny\nc\nq\n",
        )
        self.assertIn("Check finished with exit code 1.", output)
        self.assertIn("Install finished with exit code 0.", output)
        self.assertIn("Check finished with exit code 0.", output)
        for name in ("terminal-first", "terminal-second"):
            roles = self.home / name / "agents"
            for role in ("agent-expert", "analyst", "worker"):
                header = (roles / f"{role}.md").read_text(encoding="utf-8").split("---", 2)[1]
                expected = "inherit" if role == "worker" else "LocalBulkModel"
                self.assertEqual(yaml.safe_load(header)["model"], expected)


if __name__ == "__main__":
    unittest.main()

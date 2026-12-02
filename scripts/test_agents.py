#!/usr/bin/env python3

import ast
import importlib.util
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parent.parent


def load_sync_module():
    path = ROOT / "scripts" / "agents_sync.py"
    spec = importlib.util.spec_from_file_location("agents_sync", path)
    module = importlib.util.module_from_spec(spec)
    with (
        mock.patch.object(sys, "path", [str(path.parent), *sys.path]),
        mock.patch.dict(sys.modules, {spec.name: module}),
    ):
        spec.loader.exec_module(module)
    return module


class EnsureLinkTest(unittest.TestCase):
    def setUp(self):
        self.sync = load_sync_module()
        self.tempdir = tempfile.TemporaryDirectory()
        self.base = Path(self.tempdir.name)
        self.source = ROOT / "agents" / "codex" / "worker.toml"
        self.destination = self.base / "agents" / "worker.toml"

    def tearDown(self):
        self.tempdir.cleanup()

    def test_creates_missing_link(self):
        _, success = self.sync.ensure_link(self.source, self.destination, False)

        self.assertTrue(success)
        self.assertTrue(self.destination.is_symlink())
        self.assertEqual(self.destination.resolve(), self.source.resolve())

    def test_skips_regular_file(self):
        self.destination.parent.mkdir(parents=True)
        self.destination.write_text("keep", encoding="utf-8")

        message, success = self.sync.ensure_link(self.source, self.destination, False)

        self.assertFalse(success)
        self.assertIn("conflict", message)
        self.assertEqual(self.destination.read_text(encoding="utf-8"), "keep")

    def test_skips_foreign_symlink(self):
        foreign = self.base / "foreign"
        foreign.write_text("keep", encoding="utf-8")
        self.destination.parent.mkdir(parents=True)
        self.destination.symlink_to(foreign)

        message, success = self.sync.ensure_link(self.source, self.destination, False)

        self.assertFalse(success)
        self.assertIn("foreign symlink", message)
        self.assertEqual(self.destination.resolve(), foreign.resolve())

    def test_updates_managed_symlink(self):
        old_source = ROOT / "agents" / "codex" / "scraper.toml"
        self.destination.parent.mkdir(parents=True)
        self.destination.symlink_to(old_source)

        _, success = self.sync.ensure_link(self.source, self.destination, False)

        self.assertTrue(success)
        self.assertEqual(self.destination.resolve(), self.source.resolve())

    def test_check_does_not_create_link(self):
        _, success = self.sync.ensure_link(self.source, self.destination, True)

        self.assertFalse(success)
        self.assertFalse(self.destination.exists())

    def test_skips_destination_through_source_parent_alias(self):
        source_parent = self.base / "canonical"
        source = source_parent / "skill"
        source.mkdir(parents=True)
        marker = source / "SKILL.md"
        marker.write_text("keep", encoding="utf-8")
        alias_parent = self.base / "alias"
        alias_parent.symlink_to(source_parent, target_is_directory=True)
        destination = alias_parent / "skill"

        message, success = self.sync.ensure_link(source, destination, False)

        self.assertFalse(success)
        self.assertIn("source alias", message)
        self.assertTrue(source.is_dir())
        self.assertFalse(source.is_symlink())
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_skips_self_referential_destination(self):
        source = self.base / "source"
        source.write_text("keep", encoding="utf-8")
        destination = self.base / "self-link"
        destination.symlink_to(destination)

        message, success = self.sync.ensure_link(source, destination, False)

        self.assertFalse(success)
        self.assertIn("conflict", message)
        self.assertTrue(destination.is_symlink())
        self.assertEqual(source.read_text(encoding="utf-8"), "keep")


class EnsureCopyTest(unittest.TestCase):
    def setUp(self):
        self.sync = load_sync_module()
        self.tempdir = tempfile.TemporaryDirectory()
        self.base = Path(self.tempdir.name)
        self.source = self.base / "source.toml"
        self.source.write_text("current\n", encoding="utf-8")
        self.source.chmod(0o640)
        self.destination = self.base / "target" / "worker.toml"

    def tearDown(self):
        self.tempdir.cleanup()

    def test_creates_missing_regular_file_with_source_content_and_metadata(self):
        message, success, changed = self.sync.ensure_copy(
            self.source, self.destination, False
        )

        self.assertTrue(success)
        self.assertTrue(changed)
        self.assertIn("copied", message)
        self.assertTrue(self.destination.is_file())
        self.assertFalse(self.destination.is_symlink())
        self.assertEqual(self.destination.read_bytes(), self.source.read_bytes())
        self.assertEqual(
            self.destination.stat().st_mode & 0o777,
            self.source.stat().st_mode & 0o777,
        )
        self.assertEqual(
            self.destination.stat().st_mtime_ns,
            self.source.stat().st_mtime_ns,
        )

    def test_keeps_byte_identical_regular_file_unchanged(self):
        self.destination.parent.mkdir(parents=True)
        self.destination.write_bytes(self.source.read_bytes())
        original_inode = self.destination.stat().st_ino

        message, success, changed = self.sync.ensure_copy(
            self.source, self.destination, False
        )

        self.assertTrue(success)
        self.assertFalse(changed)
        self.assertIn("ok", message)
        self.assertEqual(self.destination.stat().st_ino, original_inode)

    def test_replaces_stale_regular_file(self):
        self.destination.parent.mkdir(parents=True)
        self.destination.write_text("stale\n", encoding="utf-8")

        message, success, changed = self.sync.ensure_copy(
            self.source, self.destination, False
        )

        self.assertTrue(success)
        self.assertTrue(changed)
        self.assertIn("updated", message)
        self.assertEqual(self.destination.read_bytes(), self.source.read_bytes())

    def test_replaces_managed_symlink_with_regular_file(self):
        managed = ROOT / "agents" / "codex" / "scraper.toml"
        self.destination.parent.mkdir(parents=True)
        self.destination.symlink_to(managed)

        _, success, changed = self.sync.ensure_copy(
            self.source, self.destination, False
        )

        self.assertTrue(success)
        self.assertTrue(changed)
        self.assertTrue(self.destination.is_file())
        self.assertFalse(self.destination.is_symlink())
        self.assertEqual(self.destination.read_bytes(), self.source.read_bytes())

    def test_replaces_foreign_symlink_without_changing_target(self):
        foreign = self.base / "foreign.toml"
        foreign.write_text("keep\n", encoding="utf-8")
        self.destination.parent.mkdir(parents=True)
        self.destination.symlink_to(foreign)

        _, success, changed = self.sync.ensure_copy(
            self.source, self.destination, False
        )

        self.assertTrue(success)
        self.assertTrue(changed)
        self.assertFalse(self.destination.is_symlink())
        self.assertEqual(self.destination.read_bytes(), self.source.read_bytes())
        self.assertEqual(foreign.read_text(encoding="utf-8"), "keep\n")

    def test_check_reports_drift_without_mutation(self):
        cases = ("missing", "regular", "symlink")
        for case in cases:
            with self.subTest(case=case):
                destination = self.base / case / "worker.toml"
                if case == "regular":
                    destination.parent.mkdir(parents=True)
                    destination.write_text("stale\n", encoding="utf-8")
                elif case == "symlink":
                    target = self.base / "foreign.toml"
                    target.write_text("keep\n", encoding="utf-8")
                    destination.parent.mkdir(parents=True)
                    destination.symlink_to(target)

                before = destination.lstat() if destination.exists() else None
                message, success, changed = self.sync.ensure_copy(
                    self.source, destination, True
                )

                self.assertFalse(success)
                self.assertFalse(changed)
                self.assertIn("copy", message)
                if case == "missing":
                    self.assertFalse(destination.exists())
                    self.assertFalse(destination.parent.exists())
                elif case == "regular":
                    self.assertEqual(destination.read_text(encoding="utf-8"), "stale\n")
                    self.assertEqual(destination.stat().st_ino, before.st_ino)
                else:
                    self.assertTrue(destination.is_symlink())
                    self.assertEqual(destination.resolve(), target.resolve())

    def test_rejects_invalid_sources_and_source_alias(self):
        missing = self.base / "missing.toml"
        directory = self.base / "directory"
        directory.mkdir()
        source_symlink = self.base / "source-link.toml"
        source_symlink.symlink_to(self.source)
        alias_parent = self.base / "alias"
        alias_parent.symlink_to(self.base, target_is_directory=True)
        cases = (
            (missing, self.destination, "invalid copy source"),
            (directory, self.destination, "invalid copy source"),
            (source_symlink, self.destination, "invalid copy source"),
            (self.source, alias_parent / self.source.name, "source alias"),
        )

        for source, destination, expected in cases:
            with self.subTest(source=source, destination=destination):
                message, success, changed = self.sync.ensure_copy(
                    source, destination, False
                )
                self.assertFalse(success)
                self.assertFalse(changed)
                self.assertIn(expected, message)

        self.assertEqual(self.source.read_text(encoding="utf-8"), "current\n")

    def test_rejects_destination_directory(self):
        self.destination.mkdir(parents=True)
        marker = self.destination / "keep"
        marker.write_text("keep", encoding="utf-8")

        message, success, changed = self.sync.ensure_copy(
            self.source, self.destination, False
        )

        self.assertFalse(success)
        self.assertFalse(changed)
        self.assertIn("unsupported copy path", message)
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_copy_failure_cleans_temporary_file_and_preserves_destination(self):
        self.destination.parent.mkdir(parents=True)
        self.destination.write_text("keep\n", encoding="utf-8")

        with mock.patch.object(
            self.sync.shutil,
            "copy2",
            side_effect=OSError("copy failed"),
        ):
            message, success, changed = self.sync.ensure_copy(
                self.source, self.destination, False
            )

        self.assertFalse(success)
        self.assertFalse(changed)
        self.assertIn("copy failed", message)
        self.assertEqual(self.destination.read_text(encoding="utf-8"), "keep\n")
        self.assertEqual(list(self.destination.parent.iterdir()), [self.destination])

    def test_replace_failure_cleans_temporary_file_and_preserves_destination(self):
        self.destination.parent.mkdir(parents=True)
        self.destination.write_text("keep\n", encoding="utf-8")

        with mock.patch.object(
            self.sync.os,
            "replace",
            side_effect=OSError("replace failed"),
        ):
            message, success, changed = self.sync.ensure_copy(
                self.source, self.destination, False
            )

        self.assertFalse(success)
        self.assertFalse(changed)
        self.assertIn("replace failed", message)
        self.assertEqual(self.destination.read_text(encoding="utf-8"), "keep\n")
        self.assertEqual(list(self.destination.parent.iterdir()), [self.destination])


class EnsureGlobalInstructionLinkTest(unittest.TestCase):
    def setUp(self):
        self.sync = load_sync_module()
        self.tempdir = tempfile.TemporaryDirectory()
        self.base = Path(self.tempdir.name)
        self.source = ROOT / "MAIN.md"
        self.destination = self.base / ".codex" / "AGENTS.md"
        self.backup = self.destination.with_name("AGENTS.backup.md")

    def tearDown(self):
        self.tempdir.cleanup()

    def test_creates_missing_link(self):
        _, success = self.sync.ensure_global_instruction_link(
            self.source, self.destination, False
        )

        self.assertTrue(success)
        self.assertTrue(self.destination.is_symlink())
        self.assertEqual(self.destination.resolve(), self.source.resolve())

    def test_keeps_correct_link(self):
        self.destination.parent.mkdir(parents=True)
        self.destination.symlink_to(self.source)

        message, success = self.sync.ensure_global_instruction_link(
            self.source, self.destination, False
        )

        self.assertTrue(success)
        self.assertIn("ok", message)
        self.assertFalse(self.backup.exists())

    def test_moves_regular_file_and_warns(self):
        self.destination.parent.mkdir(parents=True)
        self.destination.write_text("keep", encoding="utf-8")
        output = io.StringIO()

        with redirect_stdout(output):
            _, success = self.sync.ensure_global_instruction_link(
                self.source, self.destination, False
            )

        self.assertTrue(success)
        self.assertIn("warning", output.getvalue())
        self.assertTrue(self.destination.is_symlink())
        self.assertEqual(self.destination.resolve(), self.source.resolve())
        self.assertEqual(self.backup.read_text(encoding="utf-8"), "keep")

    def test_moves_foreign_symlink_and_warns(self):
        foreign = self.base / "foreign.md"
        foreign.write_text("keep", encoding="utf-8")
        self.destination.parent.mkdir(parents=True)
        self.destination.symlink_to(foreign)
        output = io.StringIO()

        with redirect_stdout(output):
            _, success = self.sync.ensure_global_instruction_link(
                self.source, self.destination, False
            )

        self.assertTrue(success)
        self.assertIn("warning", output.getvalue())
        self.assertTrue(self.backup.is_symlink())
        self.assertEqual(self.backup.resolve(), foreign.resolve())
        self.assertEqual(self.destination.resolve(), self.source.resolve())

    def test_claude_backup_name_preserves_suffix(self):
        destination = self.base / ".claude" / "CLAUDE.md"
        backup = destination.with_name("CLAUDE.backup.md")
        destination.parent.mkdir(parents=True)
        destination.write_text("keep", encoding="utf-8")

        _, success = self.sync.ensure_global_instruction_link(
            self.source, destination, False
        )

        self.assertTrue(success)
        self.assertTrue(destination.is_symlink())
        self.assertEqual(backup.read_text(encoding="utf-8"), "keep")

    def test_skips_when_backup_exists(self):
        self.destination.parent.mkdir(parents=True)
        self.destination.write_text("current", encoding="utf-8")
        self.backup.write_text("old", encoding="utf-8")

        message, success = self.sync.ensure_global_instruction_link(
            self.source, self.destination, False
        )

        self.assertFalse(success)
        self.assertIn("backup exists", message)
        self.assertEqual(self.destination.read_text(encoding="utf-8"), "current")
        self.assertEqual(self.backup.read_text(encoding="utf-8"), "old")

    def test_skips_existing_destination_when_source_is_missing(self):
        missing_source = self.base / "missing.md"
        self.destination.parent.mkdir(parents=True)
        self.destination.write_text("keep", encoding="utf-8")

        message, success = self.sync.ensure_global_instruction_link(
            missing_source, self.destination, False
        )

        self.assertFalse(success)
        self.assertIn("invalid global instruction source", message)
        self.assertEqual(self.destination.read_text(encoding="utf-8"), "keep")
        self.assertFalse(self.backup.exists())

    def test_skips_existing_destination_when_source_is_directory(self):
        source_directory = self.base / "source"
        source_directory.mkdir()
        self.destination.parent.mkdir(parents=True)
        self.destination.write_text("keep", encoding="utf-8")

        message, success = self.sync.ensure_global_instruction_link(
            source_directory, self.destination, False
        )

        self.assertFalse(success)
        self.assertIn("invalid global instruction source", message)
        self.assertEqual(self.destination.read_text(encoding="utf-8"), "keep")
        self.assertFalse(self.backup.exists())

    def test_skips_destination_directory(self):
        self.destination.mkdir(parents=True)
        marker = self.destination / "keep"
        marker.write_text("keep", encoding="utf-8")

        message, success = self.sync.ensure_global_instruction_link(
            self.source, self.destination, False
        )

        self.assertFalse(success)
        self.assertIn("unsupported global instruction path", message)
        self.assertTrue(self.destination.is_dir())
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")
        self.assertFalse(self.backup.exists())

    def test_check_reports_missing_link_without_mutation(self):
        message, success = self.sync.ensure_global_instruction_link(
            self.source, self.destination, True
        )

        self.assertFalse(success)
        self.assertIn("missing", message)
        self.assertFalse(self.destination.exists())
        self.assertFalse(self.destination.parent.exists())

    def test_check_reports_stale_link_without_mutation(self):
        self.destination.parent.mkdir(parents=True)
        self.destination.write_text("keep", encoding="utf-8")

        message, success = self.sync.ensure_global_instruction_link(
            self.source, self.destination, True
        )

        self.assertFalse(success)
        self.assertIn("must be preserved", message)
        self.assertEqual(self.destination.read_text(encoding="utf-8"), "keep")
        self.assertFalse(self.backup.exists())


class GeneratedFilesTest(unittest.TestCase):
    def test_conductor_evidence_based_continuation_is_generated(self):
        source_path = ROOT / "agents/prompts/conductor.md"
        source = source_path.read_text(encoding="utf-8")
        common = (ROOT / "MAIN.md").read_text(encoding="utf-8") + "\n" + (ROOT / "skills/conductor/SKILL.md").read_text(encoding="utf-8")
        paths = [ROOT / "agents" / harness / f"conductor{suffix}" for harness, suffix in
            {"codex": ".toml", "claude": ".md", "opencode": ".md"}.items()]
        for path in paths:
            content = path.read_text(encoding="utf-8")
            with self.subTest(path=path):
                self.assertIn(source.strip(), content)
                composed = content + "\n" + common
                # The thin role prompt points at the skill; ruling concepts live in MAIN + $conductor.
                self.assertRegex(composed, r"(?i)assess|justif")
                for concept in (
                    r"shared.*workspace|workspace.*shared", r"testing|test work",
                    r"assign(?:ment|ed|s)?", r"(?:bounded|sanitized|scoped).*handoff|handoff.*(?:bounded|sanitized|scoped)",
                    r"disclos", r"supervisor.*advis|advis.*supervisor",
                    r"falsifiable.*hypothesis|hypothesis.*falsifiable", r"recurr",
                    r"oscillat|A.to.B.to.A", r"evidence", r"operator",
                    r"useful|progress|stagnation",
                    r"no (?:default )?(?:overall |task )?(?:wall.clock|time).*(?:cap|limit|budget)",
                ):
                    self.assertRegex(composed, "(?is)" + concept)

    def test_analyst_is_generated_for_every_harness(self):
        suffixes = {"codex": ".toml", "claude": ".md", "opencode": ".md"}

        for harness, suffix in suffixes.items():
            path = ROOT / "agents" / harness / f"analyst{suffix}"
            with self.subTest(path=path):
                self.assertTrue(path.is_file())
                self.assertIn(
                    "Read-only repository analyst",
                    path.read_text(encoding="utf-8"),
                )

    def test_role_registries_include_analyst(self):
        sync = load_sync_module()
        generator_path = ROOT / "scripts" / "generate_agents.py"
        generator = generator_path.read_text(encoding="utf-8")

        self.assertIn("analyst", sync.ROLES)
        expected_roles = (
            "agent-expert", "analyst", "conductor", "critic", "fixer", "judge",
            "reviewer", "scraper", "supervisor", "tester", "worker",
        )
        role_assignments = [
            node.value for node in ast.parse(generator).body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "ROLES"
                    for target in node.targets)
        ]
        self.assertEqual(len(role_assignments), 1)
        self.assertEqual(ast.literal_eval(role_assignments[0]), expected_roles)
        self.assertEqual(tuple(sync.ROLES), expected_roles)

    def test_analyst_templates_are_read_only(self):
        expected = {
            "codex/analyst.toml": 'sandbox_mode = "read-only"',
            "claude/analyst.md": "tools: Read, Grep, Glob, Bash",
            "opencode/analyst.md": "edit: false",
        }

        for relative_path, marker in expected.items():
            path = ROOT / "agents" / "templates" / relative_path
            with self.subTest(path=path):
                self.assertIn(marker, path.read_text(encoding="utf-8"))

    def test_markdown_frontmatter_starts_on_first_line(self):
        for harness in ("claude", "opencode"):
            for path in (ROOT / "agents" / harness).glob("*.md"):
                with self.subTest(path=path):
                    self.assertEqual(path.read_text(encoding="utf-8").splitlines()[0], "---")


class InstalledSkillsTest(unittest.TestCase):
    def test_every_installed_skill_exists(self):
        sync = load_sync_module()

        for skill in sync.SKILLS:
            with self.subTest(skill=skill):
                self.assertTrue((ROOT / "skills" / skill / "SKILL.md").is_file())

    def test_work_recipe_is_outside_the_base_catalog_and_skill_directory(self):
        sync = load_sync_module()

        self.assertNotIn("add-config", sync.SKILLS)
        self.assertFalse((ROOT / "skills/add-config/SKILL.md").exists())

    def test_coop_skills_are_installed(self):
        sync = load_sync_module()

        self.assertTrue(
            {
                "coop-plan",
                "coop-execute",
                "coop-review",
                "coop-cycle",
                "critique-analysis",
                "review-implementation",
                "review-contract",
            }.issubset(
                sync.SKILLS
            )
        )
        self.assertNotIn("coop-protocol", sync.SKILLS)

    def test_coop_skills_use_canonical_conductor_anchor(self):
        for skill in ("coop-plan", "coop-execute", "coop-review", "coop-cycle"):
            content = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
            with self.subTest(skill=skill):
                self.assertIn("$conductor", content)
                self.assertNotIn("$coop-protocol", content)
                self.assertNotIn("~/.config", content)
                self.assertNotIn("../", content)

    def test_no_dead_protocol_anchors(self):
        """New-work files must never point at the frozen protocol or its dead phrasing."""
        allowed = {
            ROOT / "skills/coop-plan/references/protocol-v9.md",
            ROOT / "README.md",
        }
        forbidden = (
            "$HOME/.agents/skills/coop-plan/references/protocol-v9.md",
            "common contract",
        )
        sync_module = load_sync_module()
        paths = [ROOT / "MAIN.md"]
        paths += [ROOT / "skills" / s / "SKILL.md" for s in sync_module.SKILLS]
        paths += [ROOT / "agents/prompts" / f"{r}.md" for r in sync_module.ROLES]
        for path in paths:
            if path in allowed or not path.is_file():
                continue
            content = path.read_text(encoding="utf-8")
            with self.subTest(path=str(path.relative_to(ROOT))):
                for needle in forbidden:
                    self.assertNotIn(needle, content)


class HarnessTargetsTest(unittest.TestCase):
    def test_global_instruction_files_match_harnesses(self):
        sync = load_sync_module()
        targets = sync.harness_targets()

        instruction_files = {
            target.name: target.instruction_file for target in targets
        }

        self.assertEqual(
            instruction_files,
            {
                "codex": "AGENTS.md",
                "claude": "CLAUDE.md",
                "opencode-user": "AGENTS.md",
            },
        )

    def test_opencode_user_dir_override_is_used(self):
        sync = load_sync_module()
        override = Path("/tmp/opencode-test-root")

        targets = sync.harness_targets(override)
        target = next(item for item in targets if item.name == "opencode-user")

        self.assertEqual(target.root, override)

    def test_display_names_hide_internal_target_names(self):
        sync = load_sync_module()
        targets = sync.harness_targets()

        names = [sync.target_display_name(target) for target in targets]

        self.assertEqual(
            names,
            ["codex", "claude", "opencode"],
        )

    def test_available_targets_follow_installed_commands(self):
        sync = load_sync_module()
        targets = sync.harness_targets()

        def executable(name):
            return f"/bin/{name}" if name in {"codex", "opencode"} else None

        with mock.patch.object(sync.shutil, "which", side_effect=executable):
            available = [
                sync.target_display_name(target)
                for target in targets
                if sync.target_is_available(target)
            ]

        self.assertEqual(available, ["codex", "opencode"])

    def test_selector_requires_terminal(self):
        sync = load_sync_module()

        with self.assertRaisesRegex(RuntimeError, "interactive terminal"):
            sync.select_harnesses(
                sync.harness_targets(),
                input_stream=mock.Mock(isatty=lambda: False),
            )


class CliSelectionTest(unittest.TestCase):
    def setUp(self):
        self.sync = load_sync_module()
        self.targets = self.sync.harness_targets(Path("/tmp/opencode-test-root"))

    def test_all_and_targets_are_mutually_exclusive(self):
        with self.assertRaises(SystemExit):
            self.sync.parse_args(["--all", "--targets", "codex"])

    def test_exact_targets_preserve_requested_order(self):
        selected = self.sync.targets_from_names(
            "opencode-user,codex",
            self.targets,
        )

        self.assertEqual([target.name for target in selected], ["opencode-user", "codex"])

    def test_unknown_duplicate_and_empty_targets_are_rejected(self):
        cases = {
            "unknown": "unknown target",
            "codex,codex": "duplicate target",
            "": "non-empty",
            "codex,": "non-empty",
        }
        for value, message in cases.items():
            with self.subTest(value=value):
                with self.assertRaisesRegex(self.sync.SelectionError, message):
                    self.sync.targets_from_names(value, self.targets)

    def test_all_is_noninteractive(self):
        args = self.sync.parse_args(["--all"])

        with mock.patch.object(self.sync, "select_harnesses") as selector:
            selected = self.sync.requested_targets(
                args,
                self.targets,
                input_stream=mock.Mock(isatty=lambda: False),
                output_stream=mock.Mock(isatty=lambda: False),
            )

        selector.assert_not_called()
        self.assertEqual(selected, self.targets)

    def test_targets_check_mode_is_noninteractive_and_propagated(self):
        target = self.targets[0]
        output = io.StringIO()
        with (
            mock.patch.object(self.sync, "harness_targets", return_value=[target]),
            mock.patch.object(self.sync, "run_generation", return_value=True) as generation,
            mock.patch.object(
                self.sync,
                "install_command",
                return_value=("ok", True),
            ) as install_command,
            mock.patch.object(
                self.sync,
                "ensure_global_instruction_link",
                return_value=("ok", True),
            ) as instruction_link,
            mock.patch.object(
                self.sync,
                "ensure_copy",
                return_value=("ok", True, False),
            ) as ensure_copy,
            mock.patch.object(
                self.sync,
                "ensure_link",
                return_value=("ok", True),
            ) as ensure_link,
            redirect_stdout(output),
        ):
            result = self.sync.main(
                ["--targets", "codex", "--check"],
                input_stream=mock.Mock(isatty=lambda: False),
                output_stream=mock.Mock(isatty=lambda: False),
            )

        self.assertEqual(result, 0)
        generation.assert_called_once_with(True)
        install_command.assert_called_once_with(True)
        self.assertTrue(instruction_link.call_args.args[-1])
        self.assertEqual(len(ensure_copy.call_args_list), len(self.sync.ROLES))
        self.assertTrue(all(call.args[-1] for call in ensure_copy.call_args_list))
        self.assertEqual(len(ensure_link.call_args_list), len(self.sync.SKILLS))
        self.assertTrue(all(call.args[-1] for call in ensure_link.call_args_list))

    def test_all_targets_copy_roles_and_link_skills(self):
        # Deliver real skill links only into a disposable target tree; command
        # installation, global links, generation and role copying stay mocked.
        self.assertIn("design-agent-system", self.sync.SKILLS)
        with tempfile.TemporaryDirectory() as target_dir:
            targets = [self.sync.HarnessTarget(target.name, target.source,
                Path(target_dir) / target.name, target.suffix, target.instruction_file)
                for target in self.targets]
            with (
                mock.patch.object(self.sync, "harness_targets", return_value=targets),
                mock.patch.object(self.sync, "run_generation", return_value=True),
                mock.patch.object(self.sync, "install_command", return_value=("ok", True)),
                mock.patch.object(self.sync, "ensure_global_instruction_link", return_value=("ok", True)),
                mock.patch.object(self.sync, "ensure_copy", return_value=("ok", True, False)) as ensure_copy,
                mock.patch.object(self.sync, "ensure_link", wraps=self.sync.ensure_link) as ensure_link,
                redirect_stdout(io.StringIO()),
            ):
                result = self.sync.main(["--all"])
            self.assertEqual(result, 0)
            self.assertEqual(len(ensure_copy.call_args_list), len(targets) * len(self.sync.ROLES))
            self.assertEqual(len(ensure_link.call_args_list), len(targets) * len(self.sync.SKILLS))
            copied_roots = {call.args[1].parents[1] for call in ensure_copy.call_args_list}
            self.assertEqual(copied_roots, {target.root for target in targets})
            self.assertTrue(all(call.args[1].parent.name == "agents" for call in ensure_copy.call_args_list))
            self.assertTrue(all(call.args[1].parent.name == "skills" for call in ensure_link.call_args_list))
            for skill in (
                "design-agent-system",
                "critique-analysis",
                "review-implementation",
                "review-contract",
            ):
                source_skill = ROOT / "skills" / skill
                self.assertTrue((source_skill / "SKILL.md").is_file())
                for target in targets:
                    delivered = target.root / "skills" / skill
                    with self.subTest(target=target.name, skill=skill):
                        self.assertTrue(delivered.is_symlink())
                        self.assertEqual(delivered.resolve(), source_skill.resolve())
                        self.assertEqual((delivered / "SKILL.md").read_bytes(), (source_skill / "SKILL.md").read_bytes())

    def test_codex_role_change_prints_one_restart_notice(self):
        target = self.targets[0]
        output = io.StringIO()
        with (
            mock.patch.object(self.sync, "harness_targets", return_value=[target]),
            mock.patch.object(self.sync, "run_generation", return_value=True),
            mock.patch.object(
                self.sync,
                "install_command",
                return_value=("ok", True),
            ),
            mock.patch.object(
                self.sync,
                "ensure_global_instruction_link",
                return_value=("ok", True),
            ),
            mock.patch.object(
                self.sync,
                "ensure_copy",
                return_value=("updated", True, True),
            ),
            mock.patch.object(
                self.sync,
                "ensure_link",
                return_value=("ok", True),
            ),
            redirect_stdout(output),
        ):
            result = self.sync.main(["--all"])

        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue().count("restart Codex"), 1)

    def test_unchanged_or_check_run_does_not_print_restart_notice(self):
        target = self.targets[0]
        for check, changed in ((False, False), (True, True)):
            with self.subTest(check=check, changed=changed):
                output = io.StringIO()
                with (
                    mock.patch.object(self.sync, "harness_targets", return_value=[target]),
                    mock.patch.object(self.sync, "run_generation", return_value=True),
                    mock.patch.object(
                        self.sync,
                        "install_command",
                        return_value=("ok", True),
                    ),
                    mock.patch.object(
                        self.sync,
                        "ensure_global_instruction_link",
                        return_value=("ok", True),
                    ),
                    mock.patch.object(
                        self.sync,
                        "ensure_copy",
                        return_value=("ok", True, changed),
                    ),
                    mock.patch.object(
                        self.sync,
                        "ensure_link",
                        return_value=("ok", True),
                    ),
                    redirect_stdout(output),
                ):
                    arguments = ["--all"] + (["--check"] if check else [])
                    result = self.sync.main(arguments)

                self.assertEqual(result, 0)
                self.assertNotIn("restart Codex", output.getvalue())

    def test_non_codex_role_change_does_not_print_restart_notice(self):
        targets = [target for target in self.targets if target.name != "codex"]
        output = io.StringIO()
        with (
            mock.patch.object(self.sync, "harness_targets", return_value=targets),
            mock.patch.object(self.sync, "run_generation", return_value=True),
            mock.patch.object(
                self.sync,
                "install_command",
                return_value=("ok", True),
            ),
            mock.patch.object(
                self.sync,
                "ensure_global_instruction_link",
                return_value=("ok", True),
            ),
            mock.patch.object(
                self.sync,
                "ensure_copy",
                return_value=("updated", True, True),
            ),
            mock.patch.object(
                self.sync,
                "ensure_link",
                return_value=("ok", True),
            ),
            redirect_stdout(output),
        ):
            result = self.sync.main(["--all"])

        self.assertEqual(result, 0)
        self.assertNotIn("restart Codex", output.getvalue())

    def test_cli_description_uses_synchronization_wording(self):
        with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()) as output:
            self.sync.parse_args(["--help"])

        self.assertIn("synchronize global agents and skills", output.getvalue())
        self.assertNotIn("Generate and link", output.getvalue())

    def test_invalid_targets_fail_before_mutation(self):
        errors = io.StringIO()
        with (
            mock.patch.object(self.sync, "run_generation") as generation,
            mock.patch.object(self.sync, "install_command") as install_command,
            redirect_stderr(errors),
        ):
            result = self.sync.main(["--targets", "unknown"])

        self.assertEqual(result, 2)
        self.assertIn("unknown target", errors.getvalue())
        generation.assert_not_called()
        install_command.assert_not_called()


class MainInstructionReadTest(unittest.TestCase):
    def test_roles_and_skills_do_not_require_an_extra_main_read(self):
        stale_reference = "~/" + ".agents/MAIN.md"
        paths = list((ROOT / "agents" / "prompts").glob("*.md"))
        for harness in ("codex", "claude", "opencode"):
            paths.extend((ROOT / "agents" / harness).glob("*"))
        paths.extend((ROOT / "skills").glob("*/SKILL.md"))

        for path in paths:
            with self.subTest(path=path):
                self.assertNotIn(
                    stale_reference, path.read_text(encoding="utf-8")
                )


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3

import argparse
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import termios
import tty
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

sys.dont_write_bytecode = True

from configure_harness import configure
from harness_config import SCHEMAS, load_groups, path_identity, save_groups, target_path


ROOT = Path(__file__).resolve().parent.parent
ROLES = ('agent-expert', 'analyst', 'conductor', 'critic', 'fixer', 'judge', 'reviewer', 'scraper', 'simplifier', 'supervisor', 'tester', 'worker')
SKILLS = (
    "conductor",
    "antislop",
    "coop-plan",
    "coop-execute",
    "coop-review",
    "coop-cycle",
    "task-analyze",
    "critique-analysis",
    "make-code-review",
    "review-implementation",
    "review-contract",
    "tester",
    "judge",
    "diagnose-support",
    "design-agent-system",
)
DISPLAY_NAMES = {
    "opencode-user": "opencode",
}
TARGET_NAMES = (
    "codex",
    "claude",
    "opencode-user",
)
TARGET_FORMATS = {
    "codex": ("codex", ".toml", "AGENTS.md"),
    "claude": ("claude", ".md", "CLAUDE.md"),
    "opencode": ("opencode-user", ".md", "AGENTS.md"),
}
COMPONENT_INSTRUCTIONS = "instructions"
COMPONENT_AGENTS = "agents"
COMPONENT_SKILLS = "skills"
COMPONENT_NAMES = (COMPONENT_INSTRUCTIONS, COMPONENT_AGENTS, COMPONENT_SKILLS)


class SelectionError(ValueError):
    pass


@dataclass(frozen=True)
class HarnessTarget:
    name: str
    source: Path
    root: Path
    suffix: str
    instruction_file: str
    models: dict[str, dict[str, str]] = field(default_factory=dict)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate and synchronize global agents and skills, and global instructions",
        epilog="Run agents-sync ui for the graphical editor or agents-sync configure for the terminal editor.",
    )
    parser.add_argument("--check", action="store_true", help="report drift without changing files")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--all",
        action="store_true",
        help="select every harness target without an interactive prompt",
    )
    selection.add_argument(
        "--targets",
        metavar="NAME,...",
        help="select all roots for each comma-separated schema: codex, claude, opencode (opencode-user)",
    )
    parser.add_argument(
        "--components",
        metavar="NAME,...",
        help="select comma-separated exact component names (default: all): "
        + ", ".join(COMPONENT_NAMES),
    )
    parser.add_argument(
        "--opencode-user-dir",
        type=Path,
        help="explicit OpenCode root containing agents and skills directories",
    )
    return parser.parse_args(argv)


def harness_targets(opencode_user_dir: Path | None = None, *, groups=None) -> list[HarnessTarget]:
    if groups is None:
        groups = load_groups(ROOT, ROLES)
    targets = []
    for group in groups:
        schema = group["schema"]
        name, suffix, instruction_file = TARGET_FORMATS[schema]
        for directory in group["targets"]:
            targets.append(
                HarnessTarget(
                    name, ROOT / "agents" / schema, target_path(directory), suffix,
                    instruction_file, group.get("models", {}),
                )
            )

    if opencode_user_dir is not None:
        indexes = [index for index, target in enumerate(targets) if target.name == "opencode-user"]
        if len(indexes) != 1:
            raise SelectionError("--opencode-user-dir requires exactly one configured OpenCode target")
        index = indexes[0]
        current = targets[index]
        override = opencode_user_dir.expanduser()
        if any(path_identity(target.root) == path_identity(override) for target in targets if target is not current):
            raise SelectionError(f"duplicate target path: {override}")
        targets[index] = HarnessTarget(
            current.name, current.source, override, current.suffix, current.instruction_file, current.models,
        )
    return targets


def target_display_name(target: HarnessTarget) -> str:
    return DISPLAY_NAMES.get(target.name, target.name)


def target_is_available(target: HarnessTarget) -> bool:
    return shutil.which(target_display_name(target)) is not None


def read_key(stream) -> str:
    char = stream.read(1)
    if char != "\x1b":
        return char

    sequence = char + stream.read(2)
    return sequence


def render_selector(
    targets: list[HarnessTarget],
    selected: set[int],
    cursor: int,
    output,
    redraw: bool,
) -> None:
    if redraw:
        output.write(f"\x1b[{len(targets) + 3}A")

    output.write("Select harnesses to install\x1b[K\n")
    for index, target in enumerate(targets):
        pointer = ">" if index == cursor else " "
        marker = "x" if index in selected else " "
        detected = " detected" if target_is_available(target) else ""
        output.write(
            f"{pointer} [{marker}] {target_display_name(target)}  {target.root}{detected}\x1b[K\n"
        )
    output.write("Arrows: move  Space: toggle  A: all  Enter: run  Q: cancel\x1b[K\n")
    output.write("\x1b[K\n")
    output.flush()


def select_harnesses(
    targets: list[HarnessTarget],
    input_stream=sys.stdin,
    output_stream=sys.stdout,
) -> list[HarnessTarget] | None:
    if not input_stream.isatty() or not output_stream.isatty():
        raise RuntimeError("interactive terminal is required to select harnesses")

    selected = {
        index for index, target in enumerate(targets) if target_is_available(target)
    }
    cursor = 0
    file_descriptor = input_stream.fileno()
    previous_settings = termios.tcgetattr(file_descriptor)
    redraw = False

    try:
        tty.setcbreak(file_descriptor)
        while True:
            render_selector(targets, selected, cursor, output_stream, redraw)
            redraw = True
            key = read_key(input_stream)

            if key in ("\x1b[A", "k"):
                cursor = (cursor - 1) % len(targets)
            elif key in ("\x1b[B", "j"):
                cursor = (cursor + 1) % len(targets)
            elif key == " ":
                if cursor in selected:
                    selected.remove(cursor)
                else:
                    selected.add(cursor)
            elif key.lower() == "a":
                selected = (
                    set() if len(selected) == len(targets) else set(range(len(targets)))
                )
            elif key in ("\r", "\n"):
                if selected:
                    return [target for index, target in enumerate(targets) if index in selected]
            elif key.lower() == "q":
                return None
    finally:
        termios.tcsetattr(file_descriptor, termios.TCSADRAIN, previous_settings)
        output_stream.write("\n")
        output_stream.flush()


def selection_names(
    value: str,
    allowed_names: tuple[str, ...],
    option: str,
    label: str,
) -> list[str]:
    names = value.split(",")
    if any(not name or name != name.strip() for name in names):
        raise SelectionError(
            f"{option} requires non-empty comma-separated exact {label} names"
        )
    if len(set(names)) != len(names):
        duplicates = sorted({name for name in names if names.count(name) > 1})
        raise SelectionError(f"duplicate {label} name(s): " + ", ".join(duplicates))

    unknown = [name for name in names if name not in allowed_names]
    if unknown:
        raise SelectionError(
            f"unknown {label} name(s): "
            + ", ".join(unknown)
            + "; expected one of: "
            + ", ".join(allowed_names)
        )
    return names


def targets_from_names(
    value: str,
    targets: list[HarnessTarget],
) -> list[HarnessTarget]:
    names = selection_names(value, (*TARGET_NAMES, "opencode"), "--targets", "target")
    normalized = ["opencode-user" if name == "opencode" else name for name in names]
    if len(set(normalized)) != len(normalized):
        raise SelectionError("opencode and opencode-user select the same targets")
    selected = []
    for name in normalized:
        matching = [target for target in targets if target.name == name]
        if not matching:
            raise SelectionError(f"no configured targets for {name}")
        selected.extend(matching)
    return selected


def requested_targets(
    args: argparse.Namespace,
    targets: list[HarnessTarget],
    input_stream=sys.stdin,
    output_stream=sys.stdout,
) -> list[HarnessTarget] | None:
    if args.all:
        return targets
    if args.targets is not None:
        return targets_from_names(args.targets, targets)
    return select_harnesses(targets, input_stream, output_stream)


def is_owned_symlink(path: Path) -> bool:
    if not path.is_symlink():
        return False
    resolved = symlink_target_location(path)
    try:
        resolved.relative_to(canonical_location(ROOT))
    except (OSError, RuntimeError, ValueError):
        return False
    return True


def canonical_location(path: Path) -> Path:
    return path.parent.resolve(strict=False) / path.name


def symlink_target_location(path: Path) -> Path:
    raw_target = Path(os.readlink(path))
    target = raw_target if raw_target.is_absolute() else path.parent / raw_target
    return canonical_location(target)


def ensure_link(source: Path, destination: Path, check: bool) -> tuple[str, bool]:
    try:
        source_location = canonical_location(source)
        destination_location = canonical_location(destination)
    except (OSError, RuntimeError):
        return f"conflict, skipped unresolvable path: {destination}", False

    if destination_location == source_location:
        return f"conflict, skipped source alias: {destination}", False

    if destination.is_symlink():
        try:
            target_location = symlink_target_location(destination)
        except (OSError, RuntimeError):
            return f"conflict, skipped unresolvable symlink: {destination}", False
        if target_location == source_location:
            return f"ok: {destination}", True
        if not is_owned_symlink(destination):
            return f"conflict, skipped foreign symlink: {destination}", False
        if check:
            return f"stale managed symlink: {destination}", False
        destination.unlink()
        destination.symlink_to(source)
        return f"updated: {destination} -> {source}", True

    if destination.exists():
        return f"conflict, skipped existing path: {destination}", False
    if check:
        return f"missing: {destination}", False

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.symlink_to(source)
    return f"linked: {destination} -> {source}", True


def ensure_copy(
    source: Path,
    destination: Path,
    check: bool,
    settings: dict[str, str] | None = None,
) -> tuple[str, bool, bool]:
    try:
        source_location = canonical_location(source)
        destination_location = canonical_location(destination)
        role_tree = (ROOT / "agents").resolve()
        in_role_tree = destination_location.is_relative_to(role_tree) or (
            role_tree.is_dir()
            and any(parent.is_dir() and parent.samefile(role_tree) for parent in destination_location.parents)
        )
    except (OSError, RuntimeError):
        return f"conflict, skipped unresolvable path: {destination}", False, False

    if destination_location == source_location or in_role_tree:
        return f"conflict, skipped source alias: {destination}", False, False

    if source.is_symlink() or not source.is_file():
        return f"conflict, skipped invalid copy source: {source}", False, False

    rendered = None
    if settings:
        try:
            content = source.read_text(encoding="utf-8")
            rendered = apply_role_settings(content, source.parent.name, settings).encode("utf-8")
        except (OSError, ValueError) as error:
            return f"conflict, failed to render {destination}: {error}", False, False

    destination_is_symlink = destination.is_symlink()
    destination_exists = destination.exists() or destination_is_symlink
    if destination_exists and not destination_is_symlink and not destination.is_file():
        return f"conflict, skipped unsupported copy path: {destination}", False, False

    if not destination_exists:
        if check:
            return f"missing copy: {destination}", False, False
        action = "copied"
    elif not destination_is_symlink:
        try:
            identical = (
                filecmp.cmp(source, destination, shallow=False)
                if rendered is None else destination.read_bytes() == rendered
            )
        except OSError as error:
            return f"conflict, failed to compare {destination}: {error}", False, False
        if identical:
            return f"ok: {destination}", True, False
        if check:
            return f"stale copy: {destination}", False, False
        action = "updated"
    else:
        if check:
            return f"stale copy: {destination}", False, False
        action = "updated"

    descriptor = None
    temporary_path = None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
        )
        temporary_path = Path(temporary_name)
        os.close(descriptor)
        descriptor = None
        if rendered is None:
            shutil.copy2(source, temporary_path)
        else:
            temporary_path.write_bytes(rendered)
            shutil.copymode(source, temporary_path)
        os.replace(temporary_path, destination)
        temporary_path = None
    except OSError as error:
        return f"conflict, failed to copy {destination}: {error}", False, False
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass

    return f"{action}: {destination} <- {source}", True, True


def ensure_global_instruction_link(
    source: Path,
    destination: Path,
    check: bool,
    *,
    output=None,
) -> tuple[str, bool]:
    if not source.is_file():
        return f"conflict, skipped invalid global instruction source: {source}", False

    try:
        source_location = canonical_location(source)
        destination_location = canonical_location(destination)
    except (OSError, RuntimeError):
        return f"conflict, skipped unresolvable path: {destination}", False

    if destination_location == source_location:
        return f"conflict, skipped source alias: {destination}", False

    if destination.is_symlink():
        try:
            target_location = symlink_target_location(destination)
        except (OSError, RuntimeError):
            target_location = None
        if target_location == source_location:
            return f"ok: {destination}", True

    destination_exists = destination.exists() or destination.is_symlink()
    if not destination_exists:
        if check:
            return f"missing global instruction link: {destination}", False
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.symlink_to(source)
        return f"linked global instructions: {destination} -> {source}", True

    if not destination.is_symlink() and not destination.is_file():
        return (
            f"conflict, skipped unsupported global instruction path: {destination}",
            False,
        )

    backup = destination.with_name(
        f"{destination.stem}.backup{destination.suffix}"
    )
    if backup.exists() or backup.is_symlink():
        return (
            f"conflict, skipped global instructions because backup exists: {backup}",
            False,
        )
    if check:
        return (
            f"stale global instruction link: {destination}; "
            f"existing path must be preserved as {backup}",
            False,
        )

    print(f"warning: moving existing global instructions: {destination} -> {backup}", file=output)
    destination.rename(backup)
    try:
        destination.symlink_to(source)
    except OSError:
        backup.rename(destination)
        raise
    return (
        f"linked global instructions: {destination} -> {source}; "
        f"previous path saved as {backup}",
        True,
    )


def run_generation(check: bool, output=None) -> bool:
    command = [sys.executable, str(ROOT / "scripts" / "generate_agents.py")]
    if check:
        command.append("--check")
    if output is None:
        return subprocess.run(command, check=False).returncode == 0
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
    output.write(result.stdout)
    return result.returncode == 0


def install_command(check: bool) -> tuple[str, bool]:
    source = ROOT / "scripts" / "agents_sync.py"
    destination = Path.home() / ".local" / "bin" / "agents-sync"
    return ensure_link(source, destination, check)


def retired_skill_links(destination: Path) -> list[Path]:
    if not destination.is_dir():
        return []
    retired = []
    for link in sorted(destination.iterdir()):
        if not link.is_symlink():
            continue
        expected = ROOT / "skills" / link.name
        if (expected / "SKILL.md").exists():
            continue
        try:
            if symlink_target_location(link) == canonical_location(expected):
                retired.append(link)
        except (OSError, RuntimeError):
            continue
    return retired


def role_header(content: str, schema: str) -> tuple[str, str, str]:
    delimiter = "\ndeveloper_instructions =" if schema == "codex" else "\n---\n"
    return content.partition(delimiter)


def role_field(schema: str, name: str) -> str:
    return "model_reasoning_effort" if schema == "codex" and name == "effort" else name


def role_defaults() -> dict[str, dict[str, dict[str, str]]]:
    defaults = {}
    for schema, (_, suffix, _) in TARGET_FORMATS.items():
        defaults[schema] = {}
        for role in ROLES:
            template = ROOT / "agents" / "templates" / schema / f"{role}{suffix}"
            header, _, _ = role_header(template.read_text(encoding="utf-8"), schema)
            settings = {}
            for name in ("model", "effort"):
                key = role_field(schema, name)
                match = re.search(rf"^{key}\s*[:=]\s*(.+)$", header, re.MULTILINE)
                if match:
                    settings[name] = match[1].strip().strip('"')
            defaults[schema][role] = settings
    return defaults


def apply_role_settings(content: str, schema: str, settings: dict[str, str]) -> str:
    header, delimiter, tail = role_header(content, schema)
    if not delimiter:
        raise ValueError(f"cannot find the {schema} role header")

    separator = " = " if schema == "codex" else ": "
    for name, value in settings.items():
        key = role_field(schema, name)
        line = f"{key}{separator}{json.dumps(value, ensure_ascii=False)}"
        updated, count = re.subn(rf"^{key}\s*[:=].*$", lambda match: line, header, flags=re.MULTILINE)
        header = updated if count else f"{header}\n{line}"
    return header + delimiter + tail


def editor_session():
    groups = load_groups(ROOT, ROLES)
    defaults = role_defaults()
    def verify_snapshot():
        if load_groups(ROOT, ROLES) != groups:
            raise ValueError("configuration changed on disk; reopen the editor")

    def save(updated):
        verify_snapshot()
        save_groups(ROOT, updated, ROLES)
        groups[:] = deepcopy(updated)

    def synchronize(check, *, output=None):
        verify_snapshot()
        return synchronize_targets(harness_targets(groups=groups), COMPONENT_NAMES, check, output=output)

    return groups, defaults, save, synchronize


def configure_installation(input_stream, output_stream, *, graphical=False) -> int:
    try:
        groups, defaults, save, synchronize = editor_session()
        if graphical:
            from configure_harness_gui import run_gui

            return run_gui(groups, ROLES, SCHEMAS, defaults, save, synchronize)
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return configure(
        groups, ROLES, SCHEMAS, defaults, save,
        synchronize, input_stream, output_stream,
    )


def main(
    argv: list[str] | None = None,
    input_stream=sys.stdin,
    output_stream=sys.stdout,
) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] in (["configure"], ["ui"]):
        command = argv[0]
        argparse.ArgumentParser(
            prog=f"agents-sync {command}", description="Edit local harness targets and role models"
        ).parse_args(argv[1:])
        if command == "ui":
            return configure_installation(input_stream, output_stream, graphical=True)
        return configure_installation(input_stream, output_stream)
    args = parse_args(argv)
    try:
        selected_components = (
            COMPONENT_NAMES
            if args.components is None
            else selection_names(args.components, COMPONENT_NAMES, "--components", "component")
        )
        selected_targets = requested_targets(
            args,
            harness_targets(args.opencode_user_dir),
            input_stream=input_stream,
            output_stream=output_stream,
        )
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if selected_targets is None:
        print("cancelled")
        return 130
    return synchronize_targets(selected_targets, selected_components, args.check)


def synchronize_targets(
    selected_targets: list[HarnessTarget], selected_components: tuple[str, ...] | list[str], check: bool,
    *, output=None,
) -> int:
    if COMPONENT_AGENTS in selected_components:
        try:
            locations = set()
            for target in selected_targets:
                directory = target.root / "agents"
                location = (path_identity(directory), target.suffix)
                if location in locations:
                    raise SelectionError(f"selected targets share the same role files: {directory}")
                locations.add(location)
        except (OSError, RuntimeError, SelectionError) as error:
            print(f"error: {error}", file=sys.stderr if output is None else output)
            return 2

    print(
        "selected: "
        + ", ".join(target_display_name(target) for target in selected_targets),
        file=output,
    )

    success = True
    if COMPONENT_AGENTS in selected_components:
        success = run_generation(check) if output is None else run_generation(check, output)
    messages = []
    codex_roles_changed = False

    message, linked = install_command(check)
    messages.append(message)
    success = success and linked

    for target in selected_targets:
        if COMPONENT_INSTRUCTIONS in selected_components:
            source = ROOT / "MAIN.md"
            destination = target.root / target.instruction_file
            if output is None:
                message, linked = ensure_global_instruction_link(source, destination, check)
            else:
                message, linked = ensure_global_instruction_link(source, destination, check, output=output)
            messages.append(f"[{target.name}] {message}")
            success = success and linked
        if COMPONENT_AGENTS in selected_components:
            for role in ROLES:
                source = target.source / f"{role}{target.suffix}"
                destination = target.root / "agents" / source.name
                settings = target.models.get(role)
                if settings:
                    message, copied, changed = ensure_copy(source, destination, check, settings)
                else:
                    message, copied, changed = ensure_copy(source, destination, check)
                messages.append(f"[{target.name}] {message}")
                success = success and copied
                if target.name == "codex" and changed:
                    codex_roles_changed = True
        if COMPONENT_SKILLS in selected_components:
            for skill in SKILLS:
                source = ROOT / "skills" / skill
                destination = target.root / "skills" / skill
                message, linked = ensure_link(source, destination, check)
                messages.append(f"[{target.name}] {message}")
                success = success and linked
            try:
                retired_links = retired_skill_links(target.root / "skills")
            except OSError as error:
                messages.append(f"[{target.name}] error: cannot inspect existing skills: {error}")
                success = False
            else:
                for link in retired_links:
                    messages.append(f"[{target.name}] retired skill link: {link}")
                if retired_links and check:
                    success = False

    for message in messages:
        print(message, file=output)
    if codex_roles_changed and not check:
        print("Codex role files changed; restart Codex to load the updates.", file=output)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())

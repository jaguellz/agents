"""Read and write the local harness configuration."""

import os
import tempfile
import unicodedata
from pathlib import Path


SCHEMAS = ("codex", "claude", "opencode")
ROLE_FIELDS = {"model", "effort"}


def yaml_parser():
    try:
        import yaml
    except ImportError as error:
        raise ValueError("PyYAML is required. Install the dependencies from requirements.txt.") from error
    return yaml


def target_path(value):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("target paths must be nonempty strings")
    if not value.startswith(("/", "~/")):
        raise ValueError(f"target path must be absolute or begin with ~/: {value}")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ValueError("target paths cannot contain control characters")
    try:
        return Path(value).expanduser().resolve()
    except (OSError, RuntimeError) as error:
        raise ValueError(f"cannot resolve target path {value}: {error}") from error


def path_identity(path):
    """Identify path aliases, including directories whose spelling differs on macOS."""
    current = path.resolve()
    suffix = []
    while True:
        try:
            metadata = current.stat()
            break
        except FileNotFoundError:
            suffix.append(current.name)
            current = current.parent

    # When the destination does not exist yet, infer case handling from an
    # existing directory on the same filesystem.
    if suffix:
        for candidate in (current, *current.parents):
            if not candidate.name or candidate.parent.stat().st_dev != metadata.st_dev:
                break
            alternate = candidate.name.swapcase()
            if alternate == candidate.name:
                continue
            try:
                case_insensitive = candidate.samefile(candidate.with_name(alternate))
            except FileNotFoundError:
                case_insensitive = False
            if case_insensitive:
                suffix = [unicodedata.normalize("NFC", part.casefold()) for part in suffix]
            break
    return metadata.st_dev, metadata.st_ino, tuple(reversed(suffix))


def validate_groups(groups, roles):
    if not isinstance(groups, list) or not groups:
        raise ValueError("harness must be a nonempty list")

    roots = set()
    for index, group in enumerate(groups, 1):
        if not isinstance(group, dict) or group.keys() - {"schema", "targets", "models"}:
            raise ValueError(f"harness entry {index} accepts schema, targets and models")
        schema = group.get("schema")
        if schema not in SCHEMAS:
            raise ValueError(f"harness entry {index} has an unknown schema: {schema!r}")

        targets = group.get("targets")
        if not isinstance(targets, list) or not targets:
            raise ValueError(f"harness entry {index} requires a nonempty targets list")
        for target in targets:
            root = target_path(target)
            identity = path_identity(root)
            if identity in roots:
                raise ValueError(f"duplicate target path: {root}")
            roots.add(identity)

        models = group.get("models", {})
        if not isinstance(models, dict):
            raise ValueError(f"harness entry {index} models must be a mapping of roles")
        for role, settings in models.items():
            if role not in roles:
                raise ValueError(f"harness entry {index} has an unknown role: {role!r}")
            if not isinstance(settings, dict) or not settings or settings.keys() - ROLE_FIELDS:
                raise ValueError(f"harness entry {index} role {role} accepts model and effort")
            for name, value in settings.items():
                if (
                    not isinstance(value, str)
                    or not value
                    or value != value.strip()
                    or not value.isprintable()
                ):
                    raise ValueError(f"harness entry {index} role {role} {name} must be a nonempty string")


def load_groups(root, roles):
    yaml = yaml_parser()

    class Loader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            self.flatten_mapping(node)
            mapping = super().construct_mapping(node, deep=deep)
            if len(mapping) != len(node.value):
                raise ValueError("duplicate YAML key")
            return mapping

    local = root / "harness.yaml"
    source = local if local.exists() or local.is_symlink() else root / "harness.defaults.yaml"
    try:
        document = yaml.load(source.read_text(encoding="utf-8"), Loader=Loader)
        if not isinstance(document, dict) or document.keys() != {"harness"}:
            raise ValueError("expected a single harness key")
        groups = document["harness"]
        validate_groups(groups, roles)
    except (OSError, RuntimeError, ValueError, yaml.YAMLError) as error:
        raise ValueError(f"{source}: {error}") from error

    # Keep each target group's settings independent when YAML aliases are used.
    return [
        dict(group, targets=list(group["targets"]), **(
            {"models": {role: dict(settings) for role, settings in group["models"].items()}}
            if "models" in group else {}
        ))
        for group in groups
    ]


def save_groups(root, groups, roles):
    validate_groups(groups, roles)
    yaml = yaml_parser()
    destination = root / "harness.yaml"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", prefix=".harness-", dir=root, delete=False
        ) as stream:
            temporary = Path(stream.name)
            yaml.safe_dump({"harness": groups}, stream, sort_keys=False, allow_unicode=True)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

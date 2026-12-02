"""Terminal editor for the local installation configuration."""

from copy import deepcopy


class _Editor:
    def __init__(self, groups, roles, schemas, defaults, input_stream, output_stream):
        self.groups = deepcopy(groups)
        self.roles = roles
        self.schemas = schemas
        self.defaults = defaults
        self.input = input_stream
        self.output = output_stream

    def say(self, message=""):
        print(message, file=self.output, flush=True)

    def ask(self, prompt):
        print(prompt, end="", file=self.output, flush=True)
        answer = self.input.readline()
        if answer == "":
            raise EOFError
        return answer.strip()

    def choose_group(self):
        if not self.groups:
            self.say("Add a group first.")
            return None
        answer = self.ask("Group number (blank to cancel): ")
        if not answer:
            return None
        try:
            index = int(answer) - 1
        except ValueError:
            index = -1
        if 0 <= index < len(self.groups):
            return index
        self.say("Enter a group number from the list.")
        return None

    def choose_schema(self, current=None):
        choices = ", ".join(f"{index} {schema}" for index, schema in enumerate(self.schemas, 1))
        prompt = f"Client ({choices})"
        if current:
            prompt += f" [{current}]"
        answer = self.ask(f"{prompt}: ").lower()
        if not answer:
            return current
        if answer in self.schemas:
            return answer
        try:
            index = int(answer) - 1
        except ValueError:
            index = -1
        if 0 <= index < len(self.schemas):
            return self.schemas[index]
        self.say("Choose a client from the list.")
        return None

    def edit_group(self, index=None):
        current = {} if index is None else self.groups[index]
        schema = self.choose_schema(current.get("schema"))
        if schema is None:
            return
        paths = []
        if current:
            self.say("Current paths:")
            for path in current["targets"]:
                self.say(f"  {path}")
            self.say("Press Enter at the first path to keep the current paths.")
        self.say("Enter one target path per line. A blank line finishes.")
        while path := self.ask("Target path: "):
            paths.append(path)
        if not paths:
            paths = current.get("targets", [])
        if not paths:
            self.say("A group needs at least one target path.")
            return

        updated = {"schema": schema, "targets": paths}
        if current.get("models"):
            if schema == current["schema"]:
                updated["models"] = current["models"]
            elif self.ask("Changing clients clears this group's model overrides. Continue? [y/N] ").lower() != "y":
                return
        if index is None:
            self.groups.append(updated)
        else:
            self.groups[index] = updated

    def edit_models(self, group):
        baseline = self.defaults.get(group["schema"], {})
        overrides = group.get("models", {})
        width = max(map(len, self.roles), default=0)
        self.say("\nRole models")
        self.say(f"    {'Role':<{width}}  Model / effort")
        for index, role in enumerate(self.roles, 1):
            options = baseline.get(role, {}) | overrides.get(role, {})
            model = options.get("model", "client default")
            effort = options.get("effort", "client default")
            self.say(f"{index:>2}. {role:<{width}}  {model} / {effort}")
        answer = self.ask("Role numbers, separated by commas (blank to cancel): ")
        if not answer:
            return
        try:
            numbers = {int(part) for part in answer.split(",")}
        except ValueError:
            numbers = set()
        if not numbers or min(numbers) < 1 or max(numbers) > len(self.roles):
            self.say("Enter one or more role numbers from the list.")
            return
        model = self.ask("Model (- for default, blank to cancel): ")
        if not model:
            return

        for index, role in enumerate(self.roles, 1):
            if index not in numbers:
                continue
            if model == "-":
                settings = overrides.get(role, {})
                settings.pop("model", None)
                if not settings:
                    overrides.pop(role, None)
            else:
                overrides.setdefault(role, {})["model"] = model
        if overrides:
            group["models"] = overrides
        else:
            group.pop("models", None)

    def show_overview(self, dirty):
        status = "unsaved changes" if dirty else "no unsaved changes"
        self.say(f"\nInstallation targets ({status})")
        for index, group in enumerate(self.groups, 1):
            self.say(f"{index}. {group['schema']}")
            for path in group["targets"]:
                self.say(f"   {path}")
        if not self.groups:
            self.say("No groups.")
        self.say("[A] Add  [E] Edit  [D] Delete  [M] Models")
        self.say("[S] Save  [C] Check  [I] Install  [Q] Quit")


def configure(groups, roles, schemas, defaults, save, synchronize, input_stream, output_stream):
    """Edit a draft; run checks and installations against the effective saved configuration."""
    editor = _Editor(groups, roles, schemas, defaults, input_stream, output_stream)
    if not input_stream.isatty() or not output_stream.isatty():
        editor.say("error: an interactive terminal is required to configure installation targets")
        return 2

    saved = deepcopy(groups)
    try:
        while True:
            dirty = editor.groups != saved
            editor.show_overview(dirty)
            action = editor.ask("Action: ").lower()
            if action == "q":
                if not dirty:
                    return 0
                if editor.ask("Discard unsaved changes? [y/N] ").lower() == "y":
                    return 130
            elif action == "a":
                editor.edit_group()
            elif action in {"e", "d", "m"}:
                index = editor.choose_group()
                if index is None:
                    continue
                if action == "e":
                    editor.edit_group(index)
                elif action == "d":
                    del editor.groups[index]
                else:
                    editor.edit_models(editor.groups[index])
            elif action == "s":
                try:
                    save(editor.groups)
                except (OSError, ValueError) as error:
                    editor.say(f"Save failed: {error}")
                else:
                    saved = deepcopy(editor.groups)
                    editor.say("Configuration saved.")
            elif action in {"c", "i"}:
                if dirty:
                    editor.say("Save your changes before checking or installing.")
                    continue
                if action == "i" and editor.ask("Install into the listed targets? [y/N] ").lower() != "y":
                    continue
                check = action == "c"
                label = "Check" if check else "Install"
                try:
                    result = synchronize(check)
                except (OSError, ValueError) as error:
                    editor.say(f"{label} failed: {error}")
                else:
                    editor.say(f"{label} finished with exit code {result}.")
            elif action:
                editor.say("Choose an action from the menu.")
    except (EOFError, KeyboardInterrupt):
        editor.say("\nConfiguration editor closed.")
        return 130 if editor.groups != saved else 0

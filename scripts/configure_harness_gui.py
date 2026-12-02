"""Native editor for the local agent installation configuration."""

from copy import deepcopy
from io import StringIO
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


class HarnessWindow:
    def __init__(self, root, groups, roles, schemas, defaults, save, synchronize):
        self.root = root
        self.groups = deepcopy(groups)
        self.saved = deepcopy(groups)
        self.roles = roles
        self.schemas = schemas
        self.defaults = defaults
        self.save = save
        self.synchronize = synchronize
        self.busy = False
        self.model_value = tk.StringVar(master=root)
        self.effort_value = tk.StringVar(master=root)
        self.status = tk.StringVar(master=root)
        self.paths = tk.StringVar(master=root)
        self.actions = []

        root.title("Agents Config")
        root.geometry("960x690")
        root.minsize(760, 580)
        root.protocol("WM_DELETE_WINDOW", self.close)
        if root.tk.call("tk", "windowingsystem") == "aqua":
            root.createcommand("::tk::mac::Quit", self.close)
        body = ttk.Frame(root, padding=18)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Конфигурация агентов", font="TkHeadingFont").pack(anchor="w", pady=(0, 12))

        workspace = ttk.Frame(body)
        workspace.pack(fill="both", expand=True)
        targets = ttk.LabelFrame(workspace, text="Установки", padding=10)
        targets.pack(side="left", fill="y", padx=(0, 12))
        self.group_list = tk.Listbox(targets, width=24, exportselection=False)
        self.group_list.pack(fill="both", expand=True)
        self.group_list.bind("<<ListboxSelect>>", lambda event: self.refresh_roles())
        self.group_list.bind("<Double-1>", lambda event: self.edit_group())

        target_actions = ttk.Frame(targets)
        target_actions.pack(fill="x", pady=(8, 0))
        self.add_button(target_actions, "Добавить", lambda: self.edit_group(add=True))
        self.add_button(target_actions, "Изменить", self.edit_group)
        self.add_button(target_actions, "Удалить", self.remove_group)

        editor = ttk.LabelFrame(workspace, text="Роли", padding=10)
        editor.pack(side="left", fill="both", expand=True)
        ttk.Label(editor, textvariable=self.paths, wraplength=500, justify="left").pack(anchor="w", pady=(0, 8))
        table_frame = ttk.Frame(editor)
        table_frame.pack(fill="both", expand=True)
        self.role_table = ttk.Treeview(table_frame, columns=("role", "model", "effort"), show="headings")
        for field, label, width in (("role", "Роль", 125), ("model", "Модель", 260), ("effort", "Effort", 80)):
            self.role_table.heading(field, text=label)
            self.role_table.column(field, width=width, stretch=field == "model")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.role_table.yview)
        self.role_table.configure(yscrollcommand=scroll.set)
        self.role_table.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        bulk = ttk.Frame(editor)
        bulk.pack(fill="x", pady=(10, 0))
        ttk.Label(bulk, text="Модель").pack(side="left")
        ttk.Entry(bulk, textvariable=self.model_value, width=22).pack(side="left", padx=(6, 12), fill="x", expand=True)
        ttk.Label(bulk, text="Effort").pack(side="left")
        ttk.Entry(bulk, textvariable=self.effort_value, width=10).pack(side="left", padx=6)
        self.add_button(bulk, "Применить к выбранным", self.apply_roles)
        ttk.Label(editor, text="Пустое поле сохраняет значение. «-» возвращает значение по умолчанию.").pack(
            anchor="w", pady=(4, 0)
        )

        report = ttk.LabelFrame(body, text="Журнал проверки и установки", padding=8)
        report.pack(fill="x", pady=(12, 0))
        self.output = tk.Text(report, height=7, wrap="word", state="disabled", font="TkFixedFont")
        log_scroll = ttk.Scrollbar(report, orient="vertical", command=self.output.yview)
        self.output.configure(yscrollcommand=log_scroll.set)
        self.output.pack(side="left", fill="both", expand=True)
        log_scroll.pack(side="right", fill="y")

        footer = ttk.Frame(body)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Label(footer, textvariable=self.status).pack(side="left")
        self.add_button(footer, "Установить", lambda: self.start_operation(check=False), side="right")
        self.add_button(footer, "Проверить", lambda: self.start_operation(check=True), side="right")
        self.add_button(footer, "Сохранить", self.save_config, side="right")
        self.refresh_groups(index=0)

    def add_button(self, parent, text, command, *, side="left", **options):
        button = ttk.Button(parent, text=text, command=command, **options)
        button.pack(side=side, padx=(0, 4))
        self.actions.append(button)

    def group_index(self):
        selection = self.group_list.curselection()
        return selection[0] if selection else None

    def refresh_groups(self, index):
        self.group_list.delete(0, "end")
        for number, group in enumerate(self.groups, 1):
            self.group_list.insert("end", f"{number}. {group['schema']} · {len(group['targets'])}")
        if self.groups:
            index = min(index, len(self.groups) - 1)
            self.group_list.selection_set(index)
            self.group_list.see(index)
        self.refresh_roles()
        self.show_dirty()

    def refresh_roles(self, selection=()):
        self.role_table.delete(*self.role_table.get_children())
        index = self.group_index()
        if index is None:
            self.paths.set("")
            return
        group = self.groups[index]
        self.paths.set("\n".join(group["targets"]))
        models = group.get("models", {})
        defaults = self.defaults[group["schema"]]
        for role in self.roles:
            settings = defaults.get(role, {}) | models.get(role, {})
            self.role_table.insert(
                "", "end", iid=role, values=(role, settings.get("model", "По умолчанию"), settings.get("effort", "—"))
            )
        self.role_table.selection_set(selection)

    def show_dirty(self):
        self.status.set("Несохранённые изменения" if self.groups != self.saved else "Конфигурация сохранена")

    def edit_group(self, add=False):
        if self.busy:
            return
        index = None if add else self.group_index()
        if not add and index is None:
            return
        current = self.groups[index] if index is not None else {}
        dialog = tk.Toplevel(self.root)
        dialog.title("Установка")
        dialog.transient(self.root)
        dialog.grab_set()
        form = ttk.Frame(dialog, padding=16)
        form.pack(fill="both", expand=True)

        schema = tk.StringVar(master=dialog, value=current.get("schema", self.schemas[0]))
        ttk.Label(form, text="Клиент").pack(anchor="w")
        ttk.Combobox(form, values=self.schemas, textvariable=schema, state="readonly").pack(fill="x", pady=(3, 10))
        ttk.Label(form, text="Каталоги, по одному на строку").pack(anchor="w")
        paths = tk.Text(form, width=57, height=5, wrap="none")
        paths.insert("1.0", "\n".join(current.get("targets", [])))
        paths.pack(fill="both", expand=True, pady=(3, 8))
        actions = ttk.Frame(form)
        actions.pack(fill="x")

        def choose_directory():
            directory = filedialog.askdirectory(parent=dialog)
            if directory:
                existing = paths.get("1.0", "end-1c")
                separator = "\n" if existing and not existing.endswith("\n") else ""
                paths.insert("end-1c", separator + directory)

        def apply():
            roots = [line.strip() for line in paths.get("1.0", "end-1c").splitlines() if line.strip()]
            if not roots:
                messagebox.showerror("Каталоги", "Укажи хотя бы один каталог.", parent=dialog)
                return
            updated = {"schema": schema.get(), "targets": roots}
            if current.get("models"):
                if current["schema"] == schema.get():
                    updated["models"] = current["models"]
                elif not messagebox.askyesno(
                    "Смена клиента", "Сбросить настройки моделей этой установки?", parent=dialog
                ):
                    return
            if index is None:
                self.groups.append(updated)
                self.refresh_groups(len(self.groups) - 1)
            else:
                self.groups[index] = updated
                self.refresh_groups(index)
            dialog.destroy()

        ttk.Button(actions, text="Выбрать папку…", command=choose_directory).pack(side="left")
        ttk.Button(actions, text="Готово", command=apply).pack(side="right")
        ttk.Button(actions, text="Отмена", command=dialog.destroy).pack(side="right", padx=8)

    def remove_group(self):
        index = self.group_index()
        if index is None:
            return
        if len(self.groups) == 1:
            messagebox.showinfo("Установки", "Добавь другую установку перед удалением этой.", parent=self.root)
            return
        del self.groups[index]
        self.refresh_groups(index)

    def apply_roles(self):
        index = self.group_index()
        selected = self.role_table.selection()
        if index is None or not selected:
            messagebox.showinfo("Роли", "Выбери одну или несколько строк.", parent=self.root)
            return
        settings = {"model": self.model_value.get().strip(), "effort": self.effort_value.get().strip()}
        group = self.groups[index]
        models = group.get("models", {})
        for role in selected:
            override = models.get(role, {})
            for field, value in settings.items():
                if value == "-":
                    override.pop(field, None)
                elif value:
                    override[field] = value
            if override:
                models[role] = override
            else:
                models.pop(role, None)
        if models:
            group["models"] = models
        else:
            group.pop("models", None)
        self.model_value.set("")
        self.effort_value.set("")
        self.refresh_roles(selected)
        self.show_dirty()

    def save_config(self):
        try:
            self.save(self.groups)
        except (OSError, RuntimeError, ValueError) as error:
            messagebox.showerror("Сохранение", str(error), parent=self.root)
            return
        self.saved = deepcopy(self.groups)
        self.status.set("Настройки сохранены в harness.yaml")

    def start_operation(self, check):
        if self.busy:
            return
        if self.groups != self.saved:
            messagebox.showinfo("Несохранённые изменения", "Сначала сохрани конфигурацию.", parent=self.root)
            return
        if not check:
            targets = "\n".join(path for group in self.saved for path in group["targets"])
            if not messagebox.askyesno("Установка", f"Установить конфигурацию в эти каталоги?\n\n{targets}", parent=self.root):
                return

        label = "Проверка" if check else "Установка"
        self.status.set(f"{label}…")
        self.busy = True
        self.group_list.configure(state="disabled")
        for button in self.actions:
            button.state(["disabled"])
        result = Queue(maxsize=1)

        def run():
            output = StringIO()
            try:
                status = self.synchronize(check, output=output)
            except (OSError, RuntimeError, ValueError) as error:
                status = 2
                print(error, file=output)
            result.put((status, output.getvalue()))

        def poll():
            try:
                status, output = result.get_nowait()
            except Empty:
                self.root.after(80, poll)
                return
            self.output.configure(state="normal")
            self.output.delete("1.0", "end")
            self.output.insert("1.0", output)
            self.output.configure(state="disabled")
            self.status.set(f"{label}: {'успешно' if status == 0 else f'код {status}'}")
            self.group_list.configure(state="normal")
            for button in self.actions:
                button.state(["!disabled"])
            self.busy = False

        Thread(target=run, daemon=True).start()
        self.root.after(80, poll)

    def close(self):
        if self.busy:
            self.status.set("Дождись завершения операции")
            return
        if self.groups != self.saved and not messagebox.askyesno(
            "Выход", "Закрыть без сохранения?", parent=self.root
        ):
            return
        self.root.destroy()


def run_gui(groups, roles, schemas, defaults, save, synchronize):
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise RuntimeError(f"cannot open the graphical editor: {error}") from error
    HarnessWindow(root, groups, roles, schemas, defaults, save, synchronize)
    root.mainloop()
    return 0

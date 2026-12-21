from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
from tkinterdnd2 import COPY, DND_FILES, TkinterDnD

from light_renamer.engine import (
    FileEntry, PreviewRow, RenameMethod, build_preview, execute_rename, load_methods,
    load_undo_log, make_method, save_methods, save_undo_log, undo_operations,
)
from light_renamer.preview import PreviewTable
from light_renamer.ui import (
    ACCENT, BORDER, FONT, HOVER, ICON, LINK, MUTED, PANEL, READY, RULES, SMALL, TEXT,
    TINT, TITLE, WARNING, WASH, describe_rule, preview_counts,
)

APP_NAME = "Light Renamer"
APP_DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LightRenamer"
UNDO_LOG = APP_DATA_DIR / "last_undo.json"
AUTOSAVE_METHODS = APP_DATA_DIR / "methods.lrpreset"
PREFERENCES = APP_DATA_DIR / "appearance.json"
DROP_HINT = "Drop files or folders here, or use the toolbar above."


class LightRenamerApp(ctk.CTk, TkinterDnD.DnDWrapper):
    def __init__(self) -> None:
        APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        try:
            prefs = json.loads(PREFERENCES.read_text(encoding="utf-8"))
            if not isinstance(prefs, dict):
                prefs = {}
        except (OSError, ValueError):
            prefs = {}
        mode = prefs.get("mode")
        if mode not in ("Light", "Dark", "System"):
            mode = "System"
        ctk.set_appearance_mode(mode)
        super().__init__(fg_color=PANEL)
        self.title(APP_NAME)
        self.minsize(970, 570)
        width = min(1360, int(self.winfo_screenwidth() / self._get_window_scaling()) - 48)
        height = min(820, int(self.winfo_screenheight() / self._get_window_scaling()) - 100)
        self.geometry(f"{max(970, width)}x{max(570, height)}")
        self.mode = tk.StringVar(value=mode)
        self.sidebar_visible = tk.BooleanVar(value=prefs.get("sidebar", True) is not False)
        self.compact = tk.BooleanVar(value=prefs.get("compact") is True)
        self.highlight = tk.BooleanVar(value=prefs.get("highlight", True) is not False)
        self.show_images = tk.BooleanVar(value=prefs.get("show_images", True) is not False)
        self.entries: list[FileEntry] = []
        self.methods = self._load_startup_methods()
        self.preview_rows: list[PreviewRow] = []
        self.selected_method = 0 if self.methods else None
        self._setting_vars: list[tk.Variable] = []
        self._preview_after = self._methods_save_after = None
        self._rename_cooldown = False
        self.collision_var = tk.StringVar(value="Flag conflict")
        self.recursive_var = tk.BooleanVar(value=True)
        self.include_folders_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar()
        self.profile_var = tk.StringVar(value="Auto-saved" if AUTOSAVE_METHODS.exists() else "")
        self.method_count_var = tk.StringVar()
        self.drop_hint_var = tk.StringVar(value=DROP_HINT)
        self.dnd_available = False
        self._restore_cover = self._restore_cover_after = None
        self._was_minimized = False
        self._build_ui()
        self._bind_shortcuts()
        self.render_method_list()
        self.refresh_preview()
        self._enable_drag_drop()
        self._bind_restore_repaint()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _button(self, parent, text, command, width=100, *, flat=False, font=FONT):
        return ctk.CTkButton(
            parent, text=text, command=command, width=width, height=34, font=font,
            corner_radius=7, border_width=0 if flat else 1, border_color=BORDER,
            fg_color="transparent" if flat else PANEL, hover_color=TINT, text_color=TEXT,
        )

    def _menu(self):
        color = self._apply_appearance_mode
        return tk.Menu(self, tearoff=False, bg=color(PANEL), fg=color(TEXT),
                       activebackground=color(TINT), activeforeground=color(LINK),
                       font=("Segoe UI", 10))

    def _popup(self, menu, button, above=False):
        # Windows can dispatch the selected command after tk_popup returns.
        if hasattr(self, "_open_menu"):
            self._open_menu.destroy()
        self._open_menu = menu
        menu.update_idletasks()
        y = button.winfo_rooty() + (-menu.winfo_reqheight() if above else button.winfo_height())
        menu.tk_popup(button.winfo_rootx(), y)

    def preset_menu(self):
        menu = self._menu()
        menu.add_command(label="Load preset…", command=self.load_preset)
        menu.add_command(label="Save preset as…", accelerator="Ctrl+S", command=self.save_preset)
        self._popup(menu, self.preset_button)

    def view_menu(self):
        menu = self._menu()
        for mode in ("System", "Light", "Dark"):
            menu.add_radiobutton(label=mode, value=mode, variable=self.mode, command=self.apply_view)
        menu.add_separator()
        for label, var in [("Show rules", self.sidebar_visible), ("Compact rows", self.compact),
                           ("Highlight changes", self.highlight), ("Image thumbnails", self.show_images)]:
            menu.add_checkbutton(label=label, variable=var, command=self.apply_view)
        self._popup(menu, self.view_button)

    def import_menu(self):
        menu = self._menu()
        menu.add_checkbutton(label="Scan subfolders", variable=self.recursive_var)
        menu.add_checkbutton(label="Include folders for renaming", variable=self.include_folders_var)
        self._popup(menu, self.import_button)

    def rule_menu(self):
        menu = self._menu()
        for key, (label, _) in RULES.items():
            menu.add_command(label=label, command=lambda k=key: self.add_method(k))
        self._popup(menu, self.add_rule_button, above=True)

    def apply_view(self):
        ctk.set_appearance_mode(self.mode.get())
        if self.sidebar_visible.get():
            self.sidebar.grid(row=0, column=0, sticky="nsew")
            self.divider.grid(row=0, column=1, sticky="ns")
            self.sidebar_button.configure(text="\ue76b")
        else:
            self.sidebar.grid_forget()
            self.divider.grid_forget()
            self.sidebar_button.configure(text="\ue76c")
        self.file_tree.compact = self.compact.get()
        self.file_tree.highlight = self.highlight.get()
        self.file_tree.show_images = self.show_images.get()
        self.file_tree.style()
        prefs = dict(mode=self.mode.get(), sidebar=self.sidebar_visible.get(),
                     compact=self.compact.get(), highlight=self.highlight.get(),
                     show_images=self.show_images.get())
        try:
            PREFERENCES.write_text(json.dumps(prefs), encoding="utf-8")
        except OSError:
            self.profile_var.set("View not saved")

    def toggle_sidebar(self):
        self.sidebar_visible.set(not self.sidebar_visible.get())
        self.apply_view()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self._build_top_bar()
        for i in (1, 3):
            ctk.CTkFrame(self, height=1, corner_radius=0, fg_color=BORDER).grid(row=i, column=0, sticky="ew")
        body = ctk.CTkFrame(self, corner_radius=0, fg_color=PANEL)
        body.grid(row=2, column=0, sticky="nsew")
        body.grid_columnconfigure(2, weight=1)
        body.grid_rowconfigure(0, weight=1)
        self.sidebar = ctk.CTkFrame(body, width=336, corner_radius=0, fg_color=WASH)
        self.sidebar.grid_propagate(False)
        self.divider = ctk.CTkFrame(body, width=1, corner_radius=0, fg_color=BORDER)
        self._build_sidebar()
        self._build_preview(body)
        self._build_footer()
        self.apply_view()

    def _build_top_bar(self):
        bar = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0)
        bar.grid(row=0, column=0, sticky="ew", padx=20, pady=14)
        bar.grid_columnconfigure(4, weight=1)
        ctk.CTkLabel(bar, text="\ue70f", font=(ICON, 18), text_color="white", fg_color=ACCENT,
                     corner_radius=8, width=32, height=32).grid(row=0, column=0)
        ctk.CTkLabel(bar, text=APP_NAME, font=("Segoe UI Semibold", 19), text_color=TEXT).grid(
            row=0, column=1, padx=(10, 22))
        ctk.CTkFrame(bar, width=1, height=24, fg_color=BORDER).grid(row=0, column=2)
        self.preset_button = self._button(bar, "Presets  ▾", self.preset_menu, 108, flat=True)
        self.preset_button.grid(row=0, column=3, padx=6)
        ctk.CTkLabel(bar, textvariable=self.profile_var, text_color=MUTED, font=SMALL).grid(
            row=0, column=4, sticky="w")
        self._button(bar, "＋  Add files", self.add_files, 110).grid(row=0, column=5, padx=(0, 8))
        self._button(bar, "＋  Add folder", self.add_folder, 122).grid(row=0, column=6)
        self.import_button = self._button(bar, "▾", self.import_menu, 32)
        self.import_button.grid(row=0, column=7, padx=(3, 10))
        self.view_button = self._button(bar, "View  ▾", self.view_menu, 78, flat=True)
        self.view_button.grid(row=0, column=8)

    def _build_sidebar(self):
        side = self.sidebar
        side.grid_columnconfigure(0, weight=1)
        side.grid_rowconfigure(1, weight=1)
        heading = ctk.CTkFrame(side, fg_color="transparent", height=62)
        heading.grid(row=0, column=0, sticky="ew", padx=20)
        heading.grid_propagate(False)
        heading.grid_columnconfigure(1, weight=1)
        heading.grid_rowconfigure(0, weight=1)
        ctk.CTkLabel(heading, text="Rules", font=TITLE, text_color=TEXT).grid(row=0, column=0)
        ctk.CTkLabel(heading, textvariable=self.method_count_var, font=SMALL,
                     text_color=MUTED).grid(row=0, column=1, sticky="e")
        self.method_list = ctk.CTkScrollableFrame(side, fg_color=WASH, corner_radius=0, width=280)
        self.method_list.grid(row=1, column=0, sticky="nsew", padx=(14, 2))
        self.method_list.grid_columnconfigure(0, weight=1)
        self.add_rule_button = self._button(side, "＋  Add rule", self.rule_menu)
        self.add_rule_button.configure(text_color=LINK, height=38, font=("Segoe UI Semibold", 14))
        self.add_rule_button.grid(row=2, column=0, sticky="ew", padx=16, pady=14)

    def _build_preview(self, body):
        area = ctk.CTkFrame(body, fg_color=PANEL, corner_radius=0)
        area.grid(row=0, column=2, sticky="nsew", padx=20)
        area.grid_columnconfigure(0, weight=1)
        area.grid_rowconfigure(1, weight=1)
        header = ctk.CTkFrame(area, fg_color=PANEL)
        header.grid(row=0, column=0, sticky="ew", pady=14)
        header.grid_columnconfigure(2, weight=1)
        self.sidebar_button = self._button(header, "", self.toggle_sidebar, 30, flat=True, font=(ICON, 14))
        self.sidebar_button.grid(row=0, column=0, padx=(0, 5))
        ctk.CTkLabel(header, text="Live preview", font=TITLE, text_color=TEXT).grid(row=0, column=1)
        self.location = ctk.CTkLabel(header, text="", font=SMALL, text_color=MUTED, width=1, anchor="w")
        self.location.grid(row=0, column=2, sticky="ew", padx=14)
        self.remove_button = self._button(header, "Remove selected", self.remove_selected_entries, 134, flat=True)
        self.clear_button = self._button(header, "Clear list", self.clear_entries, 82, flat=True)
        self.detail_panel = ctk.CTkFrame(area, fg_color=WASH, corner_radius=8)
        self.detail_panel.grid_columnconfigure(1, weight=1)
        detail_image = tk.Label(self.detail_panel, borderwidth=0, highlightthickness=0)
        self.file_tree = PreviewTable(area, self._update_details, self.drop_hint_var, detail_image)
        self.file_tree.grid(row=1, column=0, sticky="nsew")
        self.details = ctk.CTkTextbox(self.detail_panel, height=80, wrap="char", font=SMALL, fg_color=WASH,
                                      text_color=TEXT, border_width=0, corner_radius=8)
        self.details.grid(row=0, column=1, sticky="nsew")
        summary = ctk.CTkFrame(area, fg_color=PANEL)
        summary.grid(row=3, column=0, sticky="ew", pady=9)
        summary.grid_columnconfigure(2, weight=1)
        ctk.CTkLabel(summary, textvariable=self.status_var, font=SMALL, text_color=MUTED).grid(row=0, column=0)
        self.issue_label = ctk.CTkLabel(summary, text="", font=("Segoe UI Semibold", 13), text_color=WARNING)
        self.issue_label.grid(row=0, column=1, padx=14)
        self.drop_message = ctk.CTkLabel(summary, text="", width=1,
                                        font=SMALL, text_color=LINK, anchor="e")
        self.drop_message.grid(row=0, column=2, sticky="ew")
        self.drop_hint_var.trace_add("write", lambda *_: self._show_drop_message())
        self.drop_targets = [self, area, header, self.file_tree, self.file_tree.canvas, self.details, summary]

    def _show_drop_message(self):
        hint = self.drop_hint_var.get()
        self.drop_message.configure(text=hint if self.entries and hint != DROP_HINT else "")

    def _build_footer(self):
        bar = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0)
        bar.grid(row=4, column=0, sticky="ew", padx=20, pady=14)
        bar.grid_columnconfigure(2, weight=1)
        ctk.CTkLabel(bar, text="If name exists", font=FONT, text_color=MUTED).grid(row=0, column=0, padx=(0, 12))
        self._option(bar, self.collision_var, ["Flag conflict", "Append counter", "Skip"],
                     lambda _: self.refresh_preview()).grid(row=0, column=1)
        self.batch_result = ctk.CTkLabel(bar, text="", font=("Segoe UI Semibold", 13), text_color=READY)
        self.batch_result.grid(row=0, column=2, sticky="e", padx=8)
        self.undo_button = self._button(bar, "↶  Undo", self.undo_last_batch, 85, flat=True)
        self.undo_button.grid(row=0, column=3, padx=10)
        self.rename_button = ctk.CTkButton(
            bar, text="", command=self.start_batch, fg_color=ACCENT, hover_color=HOVER, text_color="white",
            font=("Segoe UI Semibold", 15), text_color_disabled=MUTED, height=40, width=176, corner_radius=8)
        self.rename_button.grid(row=0, column=4)

    def _bind_shortcuts(self):
        self.bind("<Control-o>", lambda _: self.add_files())
        self.bind("<Control-s>", lambda _: self.save_preset())
        self.bind("<Control-b>", lambda _: self.toggle_sidebar())
        self.bind("<F5>", self._refresh_files)
        self.file_tree.canvas.bind("<Delete>", lambda _: self.remove_selected_entries())

    def _bind_restore_repaint(self) -> None:
        self.bind("<Unmap>", self._track_minimize, add="+")
        self.bind("<Map>", self._schedule_restore_repaint, add="+")

    def _track_minimize(self, event):
        if event.widget is self:
            self._was_minimized = self.state() == "iconic"

    def _schedule_restore_repaint(self, event: tk.Event) -> None:
        if event.widget is not self or not self._was_minimized:
            return
        self._was_minimized = False
        self.after_idle(self._force_restore_repaint)

    def _force_restore_repaint(self) -> None:
        try:
            self.configure(fg_color=PANEL)
            tk.Tk.configure(self, background=self._apply_appearance_mode(PANEL))
        except tk.TclError:
            pass

        self._show_restore_cover()
        self.update_idletasks()
        if self._restore_cover_after:
            self.after_cancel(self._restore_cover_after)
        self._restore_cover_after = self.after(450, self._hide_restore_cover)

    def _show_restore_cover(self) -> None:
        if self._restore_cover is None:
            self._restore_cover = tk.Frame(self, background=self._apply_appearance_mode(PANEL), highlightthickness=0, borderwidth=0)
            title = tk.Label(
                self._restore_cover,
                text=APP_NAME,
                background=self._apply_appearance_mode(PANEL),
                foreground=self._apply_appearance_mode(TEXT),
                font=("Segoe UI", 16, "bold"),
            )
            title.place(relx=0.5, rely=0.5, anchor="center")
        self._restore_cover.place(x=0, y=0, relwidth=1, relheight=1)
        self._restore_cover.lift()

    def _hide_restore_cover(self) -> None:
        self._restore_cover_after = None
        if self._restore_cover is not None:
            self._restore_cover.destroy()
            self._restore_cover = None

    def _enable_drag_drop(self) -> None:
        try:
            self.TkdndVersion = TkinterDnD._require(self)
        except RuntimeError:
            self.drop_hint_var.set("Drag and drop unavailable. Use Add files or Add folder.")
            return

        self.dnd_available = True
        for widget in getattr(self, "drop_targets", []):
            self._register_drop_target(widget)

    def _register_drop_target(self, widget: tk.Widget) -> None:
        try:
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<DropEnter>>", self._drop_enter)
            widget.dnd_bind("<<DropLeave>>", self._drop_leave)
            widget.dnd_bind("<<Drop>>", self._drop_files)
        except (tk.TclError, AttributeError):
            pass

    def _drop_enter(self, _event: object) -> str:
        self.drop_hint_var.set("Release to add files and folders")
        return COPY

    def _drop_leave(self, _event: object) -> str:
        self.drop_hint_var.set(DROP_HINT)
        return COPY

    def _drop_files(self, event: object) -> str:
        data = getattr(event, "data", "")
        paths = self._paths_from_drop_data(data)
        added = self._add_dropped_paths(paths)
        if added:
            self.drop_hint_var.set(f"Added {added} " + ("item" if added == 1 else "items"))
        else:
            self.drop_hint_var.set("No new files or folders were added")
        self.after(2500, lambda: self.drop_hint_var.set(DROP_HINT))
        return COPY

    def _paths_from_drop_data(self, data: str) -> list[Path]:
        if not data:
            return []
        try:
            raw_paths = self.tk.splitlist(data)
        except tk.TclError:
            raw_paths = data.split()
        return [Path(path) for path in raw_paths if str(path).strip()]

    def _add_dropped_paths(self, paths: list[Path]) -> int:
        expanded: list[Path] = []
        for path in paths:
            if path.is_dir():
                expanded.extend(self._paths_from_folder(path))
            else:
                expanded.append(path)
        return self._add_paths(expanded)

    def _paths_from_folder(self, folder: Path) -> list[Path]:
        paths: list[Path] = []
        if self.include_folders_var.get():
            paths.append(folder)
        candidates = sorted(folder.rglob("*")) if self.recursive_var.get() else sorted(folder.iterdir())
        for candidate in candidates:
            if candidate.is_file() or (self.include_folders_var.get() and candidate.is_dir()):
                paths.append(candidate)
        return paths

    def _load_startup_methods(self) -> list[RenameMethod]:
        for preset_path in self._startup_preset_candidates():
            if not preset_path.exists():
                continue
            try:
                methods = load_methods(preset_path)
            except (OSError, ValueError):
                continue
            if methods or preset_path == AUTOSAVE_METHODS:
                if preset_path != AUTOSAVE_METHODS:
                    try:
                        save_methods(AUTOSAVE_METHODS, methods)
                    except OSError:
                        pass
                return methods
        return [make_method("replace")]

    def _startup_preset_candidates(self) -> list[Path]:
        return [
            AUTOSAVE_METHODS,
            self._resource_path("backup.lrpreset"),
            Path.cwd() / "backup.lrpreset",
            Path(__file__).resolve().parents[1] / "backup.lrpreset",
        ]

    @staticmethod
    def _resource_path(name: str) -> Path:
        base_path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
        return base_path / name

    def schedule_methods_save(self) -> None:
        self.profile_var.set("Saving…")
        if self._methods_save_after:
            self.after_cancel(self._methods_save_after)
        self._methods_save_after = self.after(400, self.persist_methods_now)

    def persist_methods_now(self) -> None:
        if self._methods_save_after:
            self.after_cancel(self._methods_save_after)
            self._methods_save_after = None
        try:
            save_methods(AUTOSAVE_METHODS, self.methods)
            self.profile_var.set("Auto-saved")
        except OSError:
            self.profile_var.set("Auto-save failed")

    def on_close(self) -> None:
        if self._preview_after:
            self.after_cancel(self._preview_after)
            self._preview_after = None
        self.persist_methods_now()
        self.destroy()

    def add_files(self) -> None:
        paths = filedialog.askopenfilenames(title="Add files")
        if paths:
            self._add_paths([Path(path) for path in paths])

    def add_folder(self) -> None:
        selected = filedialog.askdirectory(title="Add folder")
        if not selected:
            return
        folder = Path(selected)
        self._add_paths(self._paths_from_folder(folder))

    def _add_paths(self, paths: list[Path]) -> int:
        existing = {os.path.normcase(os.path.abspath(str(entry.path))) for entry in self.entries}
        added = 0
        for path in paths:
            key = os.path.normcase(os.path.abspath(str(path)))
            if key in existing or not path.exists():
                continue
            self.entries.append(FileEntry.from_path(path))
            existing.add(key)
            added += 1
        if added:
            self.refresh_preview()
        return added

    def remove_selected_entries(self) -> None:
        selected = self.file_tree.selected
        if not selected:
            return
        self.entries = [entry for index, entry in enumerate(self.entries) if index not in selected]
        self.refresh_preview()

    def clear_entries(self) -> None:
        self.entries.clear()
        self.refresh_preview()

    def _counts(self):
        active = sum(m.enabled for m in self.methods)
        self.method_count_var.set(f"{active} of {len(self.methods)} active")

    def select_method(self, index):
        previous = self.selected_method
        self.selected_method = None if previous == index else index
        if previous is not None:
            self._render_rule(previous)
        if self.selected_method is not None:
            self._render_rule(index)
        self._show_rule(index)

    def _show_rule(self, index):
        # The scrollable frame recalculates its content bounds after the editor opens.
        self.update_idletasks()
        canvas = self.method_list._parent_canvas
        row = self.cards[index]
        top = row.winfo_y()
        bottom = top + row.winfo_height() + 8
        start, height = canvas.canvasy(0), canvas.winfo_height()
        if top < start or bottom > start + height:
            position = top if top < start else min(top, bottom-height)
            canvas.yview_moveto(position / max(self.method_list.winfo_height(), 1))

    def _rules_changed(self):
        self.render_method_list()
        if self.selected_method is not None:
            self._show_rule(self.selected_method)
        self.refresh_preview()
        self.schedule_methods_save()

    def add_method(self, method_type):
        self.methods.append(make_method(method_type))
        self.selected_method = len(self.methods) - 1
        self._rules_changed()

    def toggle_method(self, index):
        rule = self.methods[index]
        rule.enabled = not rule.enabled
        self._counts()
        self.refresh_preview()
        self.schedule_methods_save()

    def move_selected_method(self, direction):
        i = self.selected_method
        if i is None or not 0 <= i + direction < len(self.methods):
            return
        self.methods.insert(i + direction, self.methods.pop(i))
        self.selected_method = i + direction
        self._rules_changed()

    def delete_selected_method(self):
        index = self.selected_method
        if index is None:
            return
        del self.methods[index]
        self.selected_method = min(index, len(self.methods)-1) if self.methods else None
        self._rules_changed()

    def render_method_list(self):
        for child in self.method_list.winfo_children():
            child.destroy()
        self._counts()
        self.cards = {}
        for i in range(len(self.methods)):
            self._render_rule(i)
        if not self.methods:
            ctk.CTkLabel(self.method_list, text="Add a rule to get started", font=FONT,
                         text_color=MUTED).grid(row=0, column=0, pady=24)

    def _render_rule(self, i):
        if i in self.cards:
            self.cards[i].destroy()
        method = self.methods[i]
        expanded = self.selected_method == i
        card = ctk.CTkFrame(self.method_list, fg_color=PANEL, corner_radius=10, border_width=1,
                            border_color=LINK if expanded else BORDER)
        self.cards[i] = card
        card.grid(row=i, column=0, sticky="ew", padx=(1, 4), pady=(0, 8))
        card.grid_columnconfigure(0, weight=1)
        title, icon = RULES.get(method.method_type, (method.label, "\ue70f"))
        head = ctk.CTkFrame(card, fg_color=PANEL, corner_radius=0, height=40 if expanded else 53)
        head.grid(row=0, column=0, sticky="ew", padx=10, pady=6)
        head.grid_propagate(False)
        head.grid_columnconfigure(1, weight=1)
        head.grid_rowconfigure(0, weight=1)
        color = LINK if expanded else MUTED
        symbol = ctk.CTkLabel(head, text=icon, font=(ICON, 17), text_color=color, width=30)
        symbol.grid(row=0, column=0, rowspan=2, padx=(0, 6))
        label = ctk.CTkLabel(head, text=f"{i+1}.  {title}", font=("Segoe UI Semibold", 14),
                             anchor="w", height=22, text_color=LINK if expanded else TEXT)
        label.grid(row=0, column=1, sticky="ew")
        clickable = [head, symbol, label]
        if not expanded:
            desc = str(describe_rule(method)).replace("\n", " ")
            summary = ctk.CTkLabel(head, text=desc if len(desc) < 30 else desc[:28]+"…",
                                   font=SMALL, text_color=MUTED, height=20, width=1, anchor="w")
            summary.grid(row=1, column=1, sticky="ew", pady=(0, 4))
            clickable.append(summary)
        for widget in clickable:
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", lambda _, index=i: self.select_method(index))
        switch = ctk.CTkSwitch(head, text="", width=40, switch_width=36, switch_height=20,
                               border_width=0,
                               fg_color=("#aab6c8", "#546178"), progress_color=ACCENT,
                               button_color="#e0e8f6", button_hover_color="#c9daff",
                               command=lambda: self.toggle_method(i))
        if method.enabled:
            switch.select()
        switch.grid(row=0, column=2, rowspan=2, padx=(4, 0))
        if expanded:
            self._editor(card, method, i)

    def _editor(self, card, method, i):
        ctk.CTkFrame(card, height=1, fg_color=BORDER).grid(row=1, column=0, sticky="ew", padx=1)
        self.settings_frame = ctk.CTkFrame(card, fg_color=PANEL, corner_radius=0)
        self.settings_frame.grid(row=2, column=0, sticky="ew", padx=14, pady=(9, 4))
        self.settings_frame.grid_columnconfigure(1, weight=1)
        self._setting_vars.clear()
        self._conditional_fields = {}
        row = 0
        if method.method_type == "new_name":
            row = self._text_setting(row, method, "Pattern", "pattern")
            row = self._apply_to_setting(row, method)
            row = self._check_setting(row, method, "Keep extension", "keep_extension")
            row = self._text_setting(row, method, "Start", "start")
            row = self._text_setting(row, method, "Step", "step")
            row = self._text_setting(row, method, "Padding", "pad")
        elif method.method_type == "replace":
            row = self._text_setting(row, method, "Find", "find")
            row = self._text_setting(row, method, "Replace with", "replace")
            row = self._combo_setting(row, method, "Occurrence", "occurrence", ["All", "First", "Last", "Nth"])
            row = self._text_setting(row, method, "Nth", "nth")
            row = self._check_setting(row, method, "Case sensitive", "case_sensitive")
            row = self._check_setting(row, method, "Regular expression", "regex")
            row = self._apply_to_setting(row, method)
        elif method.method_type == "add":
            row = self._text_setting(row, method, "Text", "text")
            row = self._combo_setting(row, method, "Position", "position", ["Prefix", "Suffix", "Index"])
            row = self._text_setting(row, method, "Index", "index")
            row = self._text_setting(row, method, "Start", "start")
            row = self._text_setting(row, method, "Step", "step")
            row = self._text_setting(row, method, "Padding", "pad")
            row = self._apply_to_setting(row, method)
        elif method.method_type == "remove":
            row = self._text_setting(row, method, "Start", "start")
            row = self._text_setting(row, method, "Count", "count")
            row = self._check_setting(row, method, "From end", "from_end")
            row = self._apply_to_setting(row, method)
        elif method.method_type == "renumber":
            row = self._combo_setting(row, method, "Position", "position", ["Prefix", "Suffix", "Index"])
            row = self._text_setting(row, method, "Separator", "separator")
            row = self._text_setting(row, method, "Start", "start")
            row = self._text_setting(row, method, "Step", "step")
            row = self._text_setting(row, method, "Padding", "pad")
            row = self._text_setting(row, method, "Index", "index")
            row = self._apply_to_setting(row, method)
        elif method.method_type == "case":
            row = self._combo_setting(row, method, "Case", "case", ["Title", "Lower", "Upper", "Sentence"])
            row = self._apply_to_setting(row, method)
        elif method.method_type == "trim":
            row = self._combo_setting(row, method, "Mode", "mode", ["Edges", "Collapse spaces", "Edges and collapse spaces"])
            row = self._text_setting(row, method, "Characters", "characters")
            row = self._apply_to_setting(row, method)

        self._show_fields(method)
        tools = ctk.CTkFrame(card, fg_color="transparent")
        tools.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 8))
        tools.grid_columnconfigure(2, weight=1)
        for col, (glyph, direction) in enumerate([("\ue74a", -1), ("\ue74b", 1)]):
            button = self._button(tools, glyph, lambda d=direction: self.move_selected_method(d),
                                  36, flat=True, font=(ICON, 15))
            button.grid(row=0, column=col)
            if not 0 <= i + direction < len(self.methods):
                button.configure(state="disabled")
        self._button(tools, "\ue74d", self.delete_selected_method, 36, flat=True,
                     font=(ICON, 15)).grid(row=0, column=3)

    def _option(self, parent, var, values, command):
        return ctk.CTkOptionMenu(
            parent, variable=var, values=values, command=command, width=160, height=32,
            corner_radius=7, dynamic_resizing=False, fg_color=WASH, text_color=TEXT,
            button_color=WASH, button_hover_color=TINT, font=SMALL, dropdown_font=SMALL,
            dropdown_fg_color=PANEL, dropdown_text_color=TEXT, dropdown_hover_color=TINT)

    def _field_label(self, row, label):
        ctk.CTkLabel(self.settings_frame, text=label, font=SMALL, text_color=MUTED).grid(
            row=row, column=0, sticky="w", padx=(0, 10))

    def _text_setting(self, row, method, label, key):
        self._field_label(row, label)
        var = tk.StringVar(value=str(method.params.get(key, "")))
        self._setting_vars.append(var)
        entry = ctk.CTkEntry(self.settings_frame, textvariable=var, height=32, width=100,
                             corner_radius=7, border_width=1, border_color=BORDER, fg_color=PANEL,
                             text_color=TEXT, font=FONT)
        entry.grid(row=row, column=1, sticky="ew", pady=4)
        if key in ("nth", "index"):
            self._conditional_fields[key] = self.settings_frame.grid_slaves(row=row)
        var.trace_add("write", lambda *_: self._update_param(method, key, var.get()))
        return row + 1

    def _combo_setting(self, row, method, label, key, values):
        if key != "mode":
            self._field_label(row, label)
        var = tk.StringVar(value=method.params.get(key) or values[0])
        self._setting_vars.append(var)
        combo = self._option(self.settings_frame, var, values, lambda v: self._update_param(method, key, v))
        if key == "mode":
            combo.grid(row=row, column=0, columnspan=2, sticky="ew", pady=4)
        else:
            combo.grid(row=row, column=1, sticky="ew", pady=4)
        return row + 1

    def _check_setting(self, row, method, label, key):
        var = tk.BooleanVar(value=bool(method.params.get(key, False)))
        self._setting_vars.append(var)
        check = ctk.CTkCheckBox(
            self.settings_frame, text=label, variable=var, font=SMALL, text_color=TEXT,
            checkbox_width=17, checkbox_height=17, corner_radius=4, border_width=1,
            fg_color=ACCENT, hover_color=HOVER, border_color=MUTED,
            command=lambda: self._update_param(method, key, var.get()))
        check.grid(row=row, column=0, columnspan=2, sticky="w", pady=4)
        return row + 1

    def _apply_to_setting(self, row: int, method: RenameMethod) -> int:
        return self._combo_setting(row, method, "Apply to", "apply_to", ["Name", "Extension", "Full filename"])

    def _show_fields(self, method):
        conditions = {"nth": method.params.get("occurrence") == "Nth",
                      "index": method.params.get("position") == "Index"}
        for key, widgets in self._conditional_fields.items():
            for widget in widgets:
                if conditions[key]:
                    widget.grid()
                else:
                    widget.grid_remove()

    def _update_param(self, method: RenameMethod, key: str, value: object) -> None:
        method.params[key] = value
        if key in ("occurrence", "position"):
            self._show_fields(method)
        self.schedule_preview()
        self.schedule_methods_save()

    def schedule_preview(self) -> None:
        if self._preview_after:
            self.after_cancel(self._preview_after)
        self._preview_after = self.after(180, self.refresh_preview)

    def _refresh_files(self, _event=None):
        self.file_tree.thumbnails.clear()
        self.refresh_preview()

    def refresh_preview(self):
        self.batch_result.configure(text="")
        if self._preview_after:
            self.after_cancel(self._preview_after)
            self._preview_after = None
        collision = self.collision_var.get()
        self.preview_rows = build_preview(self.entries, self.methods, "Fail" if collision == "Flag conflict" else collision)
        self.file_tree.set_rows(self.preview_rows)
        self._show_drop_message()
        summary, issues, action = preview_counts(self.preview_rows)
        self.status_var.set(summary)
        self.issue_label.configure(text=issues)
        self.rename_button.configure(text=action + "   →")
        self._update_rename_button()
        self.undo_button.configure(state="normal" if UNDO_LOG.exists() else "disabled")
        parents = {entry.path.parent for entry in self.entries}
        location = ""
        if len(parents) == 1:
            path = next(iter(parents))
            location = path.name or str(path)
        elif parents:
            location = f"{len(parents)} locations"
        self.location.configure(text=location[:30] + ("…" if len(location) > 30 else ""))
        if self.entries:
            self.clear_button.grid(row=0, column=4)
        else:
            self.clear_button.grid_forget()

    def _update_details(self):
        selected = self.file_tree.selected
        if not selected:
            self.remove_button.grid_forget()
            self.detail_panel.grid_forget()
            return
        self.remove_button.grid(row=0, column=3)
        row = self.preview_rows[self.file_tree.current]
        info = f"{row.entry.kind.capitalize()}  ·  {row.status}"
        if len(selected) > 1:
            info = f"{len(selected)} selected  ·  {info}"
        self.detail_panel.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", f"{info}\n{row.original_path}\n→  {row.new_name}")
        self.details.configure(state="disabled")

    def save_preset(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Save preset",
            defaultextension=".lrpreset",
            filetypes=[("Light Renamer preset", "*.lrpreset"), ("JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            save_methods(path, self.methods)
            self.persist_methods_now()
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Could not save preset:\n{exc}")

    def load_preset(self) -> None:
        path = filedialog.askopenfilename(
            title="Load preset",
            filetypes=[
                ("Supported presets", "*.lrpreset *.aren *.json"),
                ("Light Renamer preset", "*.lrpreset"),
                ("Advanced Renamer preset", "*.aren"),
                ("JSON", "*.json"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        try:
            self.methods = load_methods(path)
        except (OSError, ValueError) as exc:
            messagebox.showerror(APP_NAME, f"Could not load preset:\n{exc}")
            return
        self.selected_method = 0 if self.methods else None
        self.persist_methods_now()
        self.render_method_list()
        self.method_list._parent_canvas.yview_moveto(0)
        self.refresh_preview()

    def _update_rename_button(self):
        ready = not self._rename_cooldown and any(row.changed and not row.error for row in self.preview_rows)
        self.rename_button.configure(state="normal" if ready else "disabled",
                                     fg_color=ACCENT if ready else WASH)

    def _end_rename_cooldown(self):
        self._rename_cooldown = False
        self._update_rename_button()

    def start_batch(self) -> None:
        if self._rename_cooldown:
            return
        self.refresh_preview()
        if not any(row.changed and not row.error for row in self.preview_rows):
            self.batch_result.configure(text="Nothing ready to rename", text_color=MUTED)
            return

        skipped = sum(1 for row in self.preview_rows if row.error)
        result = execute_rename(self.preview_rows)
        if result.operations:
            save_undo_log(UNDO_LOG, result.operations)
            self._update_entries_after_batch(result.operations)
            self.file_tree.thumbnails.clear()

        # A double-click must not apply an additive rule twice and replace the undo log.
        self._rename_cooldown = True
        self.after(500, self._end_rename_cooldown)
        self.refresh_preview()
        kinds = {op["kind"] for op in result.operations}
        noun = next(iter(kinds)) if len(kinds) == 1 else "item"
        message = f"Renamed {result.renamed_count} {noun}" + ("" if result.renamed_count == 1 else "s")
        if skipped:
            message += f"   ·   {skipped} skipped"
        if result.errors:
            message += f"   ·   {len(result.errors)} failed"
        self.batch_result.configure(text=message, text_color=WARNING if skipped or result.errors else READY)

    def _update_entries_after_batch(self, operations: list[dict[str, str]]) -> None:
        for operation in operations:
            self._apply_operation_to_entries(operation, reverse=False)

    def undo_last_batch(self) -> None:
        operations = load_undo_log(UNDO_LOG)
        if not operations:
            messagebox.showinfo(APP_NAME, "There is no saved batch to undo.")
            return
        if not messagebox.askyesno(APP_NAME, f"Undo the last batch of {len(operations)} rename(s)?"):
            return

        result = undo_operations(operations)
        if result.operations:
            self.file_tree.thumbnails.clear()
            for operation in result.operations:
                self._apply_operation_to_entries(operation, reverse=True)
        if not result.errors and UNDO_LOG.exists():
            UNDO_LOG.unlink()

        self.refresh_preview()
        if result.errors:
            messagebox.showwarning(APP_NAME, f"Undid {result.renamed_count} item(s).\n{len(result.errors)} item(s) failed.")
        else:
            messagebox.showinfo(APP_NAME, f"Undid {result.renamed_count} item(s).")

    def _apply_operation_to_entries(self, operation: dict[str, str], reverse: bool) -> None:
        if reverse:
            old_candidates = [Path(operation["new"])]
            new_base = Path(operation["old"])
        else:
            old_candidates = [Path(operation.get("requested_old", operation["old"])), Path(operation["old"])]
            new_base = Path(operation["new"])

        for entry in self.entries:
            for old_base in old_candidates:
                relative = self._relative_to_entry(entry.path, old_base)
                if relative is None:
                    continue
                if operation.get("kind") != "folder" and str(relative) != ".":
                    continue
                entry.path = new_base if str(relative) == "." else new_base / relative
                break

    @staticmethod
    def _relative_to_entry(path: Path, parent: Path) -> Path | None:
        absolute_path = os.path.abspath(str(path))
        absolute_parent = os.path.abspath(str(parent))
        path_key = os.path.normcase(absolute_path)
        parent_key = os.path.normcase(absolute_parent)
        if path_key == parent_key:
            return Path(".")
        prefix = parent_key.rstrip("\\/") + os.sep
        if not path_key.startswith(prefix):
            return None
        return Path(os.path.relpath(absolute_path, absolute_parent))


def main() -> None:
    app = LightRenamerApp()
    app.mainloop()


if __name__ == "__main__":
    main()

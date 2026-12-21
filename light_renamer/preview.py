"""Virtualized, selectable comparison table for the live preview."""
import tkinter as tk
from tkinter import font
from math import ceil

import customtkinter as ctk

from light_renamer.engine import PreviewRow
from light_renamer.thumbnails import IMAGE_SUFFIXES, ThumbnailCache
from light_renamer.ui import (
    ALERT_BG, BORDER, ERROR, ICON, LINK, MUTED, PANEL, READY, REMOVED, TEXT,
    TINT, WARNING, WASH, changes, status_label,
)


class PreviewTable(ctk.CTkFrame):
    def __init__(self, parent, on_select, hint, detail_image):
        super().__init__(parent, fg_color=PANEL, corner_radius=0)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.on_select = on_select
        self.hint = hint
        self.rows: list[PreviewRow] = []
        self.selected: set[int] = set()
        self.anchor = self.current = self.first = 0
        self.compact = False
        self.highlight = True
        self.show_images = True
        self.thumbnails = ThumbnailCache(self, self.draw)
        self.detail_image = detail_image
        self.detail_photo = None
        self._paint_pending = False
        self._reveal_selection = False
        self.canvas = tk.Canvas(self, width=1, height=1, bd=0, highlightthickness=0, takefocus=True)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scroll = ctk.CTkScrollbar(self, width=12, command=self.scroll_to, fg_color=PANEL)
        self.scroll.grid(row=0, column=1, sticky="ns")
        self.canvas.bind("<Configure>", self.draw)
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<MouseWheel>", self.wheel)
        self.canvas.bind("<Control-a>", self.select_all)
        for key in ("Up", "Down", "Home", "End", "Prior", "Next", "Escape"):
            self.canvas.bind(f"<{key}>", self.navigate)
        self.hint.trace_add("write", lambda *_: self.draw())
        self.style()

    def px(self, size):
        return round(self._apply_widget_scaling(size))

    def destroy(self):
        self.thumbnails.close()
        self.detail_photo = None
        super().destroy()

    def style(self):
        self.font = font.Font(self, family="Segoe UI", size=-self.px(14))
        self.small = font.Font(self, family="Segoe UI Semibold", size=-self.px(13))
        self.title = font.Font(self, family="Segoe UI Semibold", size=-self.px(19))
        self.icon = font.Font(self, family=ICON, size=-self.px(16))
        self.large_icon = font.Font(self, family=ICON, size=-self.px(38))
        self.header = self.px(36)
        self.height = self.px(34 if self.compact else 44)
        self.canvas.configure(background=self._apply_appearance_mode(PANEL))
        self.detail_image.configure(background=self._apply_appearance_mode(WASH))
        if not self.show_images:
            self.thumbnails.clear()
        self.draw()

    def _set_scaling(self, *args):
        super()._set_scaling(*args)
        if hasattr(self, "canvas"):
            self.style()

    def _set_appearance_mode(self, mode):
        super()._set_appearance_mode(mode)
        if hasattr(self, "canvas"):
            self.style()

    def set_rows(self, rows):
        keep = len(self.rows) == len(rows) and all(a.entry is b.entry for a, b in zip(self.rows, rows))
        self.rows = rows
        if not keep:
            self.selected.clear()
            self.current = self.anchor = 0
        if not rows:
            self.thumbnails.clear()
        self.draw()
        self.on_select()

    def page_size(self):
        return max(1, (self.canvas.winfo_height() - self.header) // self.height)

    def scroll_to(self, command, value, unit=None):
        if command == "moveto":
            self.first = round(float(value) * len(self.rows))
        else:
            self.first += int(value) * (self.page_size() if unit == "pages" else 1)
        self.draw()

    def wheel(self, event):
        self.scroll_to("scroll", -int(event.delta / 40) or (-1 if event.delta > 0 else 1))
        return "break"

    def click(self, event):
        self.canvas.focus_set()
        i = self.first + (event.y - self.header) // self.height
        if event.y >= self.header and i < len(self.rows):
            self.select(i, event.state)
        else:
            self.selected.clear()
            self.draw()
            self.on_select()

    def select(self, i, state):
        self.current = i
        if state & 1:
            self.selected = set(range(min(i, self.anchor), max(i, self.anchor) + 1))
        else:
            self.anchor = i
            if state & 4:
                self.selected.symmetric_difference_update({i})
            else:
                self.selected = {i}
        if self.selected and self.current not in self.selected:
            self.current = min(self.selected)
        self.on_select()
        self._reveal_selection = True
        self.draw()

    def select_all(self, _event):
        self.selected = set(range(len(self.rows)))
        self.draw()
        self.on_select()
        return "break"

    def navigate(self, event):
        if not self.rows:
            return
        last = len(self.rows) - 1
        destinations = {
            "Up": self.current - 1, "Down": self.current + 1 if self.selected else 0,
            "Home": 0, "End": last, "Prior": self.current - self.page_size(),
            "Next": self.current + self.page_size(),
        }
        if event.keysym == "Escape":
            self.selected.clear()
            self.draw()
            self.on_select()
        else:
            self.select(max(0, min(last, destinations[event.keysym])), event.state & 1)
        return "break"

    def _label(self, x, y, text, color, face, anchor="w"):
        self.canvas.create_text(x, y, text=text, anchor=anchor, fill=self._apply_appearance_mode(color), font=face)

    def _box(self, x, y, right, bottom, color):
        self.canvas.create_rectangle(x, y, right, bottom, fill=self._apply_appearance_mode(color), outline="")

    def _filename(self, x, y, width, parts, original):
        normal = MUTED if original else TEXT
        end = x + width
        clipped = sum(self.font.measure(s) for s, _ in parts) > width
        if clipped:
            end -= self.font.measure("…")
        for s, edited in parts:
            s = s.replace("\n", "↵").replace("\r", "↵").replace("\t", "⇥")
            if x + self.font.measure(s) > end:
                lo, hi = 0, len(s)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if self.font.measure(s[:mid]) <= end - x:
                        lo = mid
                    else:
                        hi = mid - 1
                s = s[:lo]
                stop = True
            else:
                stop = False
            if edited and s:
                self._box(x, y-self.px(10), x+self.font.measure(s), y+self.px(10), REMOVED if original else TINT)
            self._label(x, y, s, (ERROR if original else LINK) if edited else normal, self.font)
            x += self.font.measure(s)
            if stop:
                break
        if clipped:
            self._label(x, y, "…", normal, self.font)

    def draw(self, _event=None):
        # Layout can trigger another Configure while Tk measures text. Finish
        # sizing the scrollbar before painting a single frame at idle.
        if not self._paint_pending:
            self._paint_pending = True
            self.after_idle(self._paint)

    def _photo(self, row, side):
        if self.show_images and row.entry.kind == "file" and row.original_path.suffix.lower() in IMAGE_SUFFIXES:
            return self.thumbnails.get(row.original_path, self.px(side))
        return None

    def _paint_detail(self):
        photo = self._photo(self.rows[self.current], 96) if self.selected else None
        if self.detail_photo is photo:
            return
        self.detail_image.configure(image=photo or "")
        self.detail_photo = photo
        if photo:
            self.detail_image.grid(row=0, column=0, padx=(self.px(8), 0), pady=self.px(6))
        else:
            self.detail_image.grid_remove()

    def _paint(self):
        c, p = self.canvas, self.px
        n = len(self.rows)
        if self._reveal_selection:
            self._reveal_selection = False
            if self.selected:
                self.first = min(self.current, max(self.first, self.current - self.page_size() + 1))
        self.first = max(0, min(self.first, n - self.page_size()))
        if n > self.page_size():
            if not self.scroll.winfo_manager():
                self.scroll.grid(row=0, column=1, sticky="ns")
            self.scroll.set(self.first / n, min(1, (self.first + self.page_size()) / n))
        elif self.scroll.winfo_manager():
            self.scroll.grid_remove()
        self._paint_pending = False
        w, h = c.winfo_width(), c.winfo_height()
        c.delete("all")
        self._paint_detail()
        if w < p(180):
            return
        if not n:
            y = h // 2 - p(10)
            self._label(w//2, y-p(45), "\ue8da", LINK, self.large_icon, "center")
            self._label(w//2, y+p(5), "Add files to preview changes", TEXT, self.title, "center")
            self._label(w//2, y+p(36), self.hint.get(), MUTED, self.font, "center")
            return
        status = w - p(120)
        split = status // 2
        self._box(0, 0, w, self.header, WASH)
        for x, label in [(p(12), "Original name"), (split+p(24), "New name"), (status, "Status")]:
            self._label(x, self.header//2, label, MUTED, self.small)
        visible = ceil((h - self.header) / self.height)
        for i in range(self.first, min(n, self.first + visible)):
            r = self.rows[i]
            top = self.header + (i - self.first) * self.height
            y = top + self.height // 2
            if i in self.selected:
                self._box(0, top, w, top+self.height, TINT)
                self._box(0, top, p(3), top+self.height, LINK)
            elif r.error:
                self._box(0, top, w, top+self.height, ALERT_BG)
            self._box(0, top+self.height-1, w, top+self.height, BORDER)
            photo = self._photo(r, 26 if self.compact else 36)
            if photo:
                c.create_image(p(27), y, image=photo, tags=("thumbnail",))
            else:
                glyph = "\ue8da" if r.entry.kind == "folder" else "\ue7c3"
                self._label(p(27), y, glyph, MUTED, self.icon, "center")
            if self.highlight and r.original_name != r.new_name:
                old, new = changes(r.original_name, r.new_name)
            else:
                old, new = [(r.original_name, False)], [(r.new_name, False)]
            self._filename(p(54), y, split-p(73), old, True)
            self._label(split, y, "\ue72a", MUTED, self.icon, "center")
            self._filename(split+p(24), y, status-split-p(42), new, False)
            label = status_label(r)
            glyph, color = {
                "Ready": ("\ue930", READY), "Unchanged": ("\ue738", MUTED),
                "Conflict": ("\ue7ba", WARNING), "Invalid": ("\ue783", ERROR),
                "Skipped": ("\ue711", MUTED),
            }[label]
            self._label(status, y, glyph, color, self.icon)
            self._label(status+p(23), y, label, color, self.small)

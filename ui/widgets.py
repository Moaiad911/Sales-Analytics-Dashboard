# ui/widgets.py
"""
Reusable styled widgets shared between app.py and relationships.py.

These are thin factory functions / small classes that all assume
apply_styles() has already been called on the root window.
"""
import tkinter as tk
from tkinter import ttk

from ui.theme import COLORS, lighten_color


# ═══════════════════════════════════════════
# StyledButton — rounded canvas button with hover
# ═══════════════════════════════════════════
class StyledButton(tk.Canvas):
    """Rounded, colored button drawn on a Canvas with a hover effect."""

    def __init__(self, parent, text="", icon="", command=None,
                 color=None, width=140, height=40, **kwargs):
        super().__init__(
            parent, width=width, height=height,
            bg=COLORS["bg_card"], highlightthickness=0, **kwargs,
        )
        self.command = command
        self.color = color or COLORS["accent_blue"]
        self.text = f"{icon} {text}" if icon else text
        self._width = width
        self._height = height

        self._draw(self.color)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_click)

    def _draw(self, color):
        self.delete("all")
        r = 8
        self._rounded_rect(2, 2, self._width - 2, self._height - 2, r, fill=color, outline="")
        self.create_text(
            self._width // 2, self._height // 2, text=self.text,
            fill="white", font=("Segoe UI", 10, "bold"),
        )

    def _rounded_rect(self, x1, y1, x2, y2, r, **kwargs):
        points = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return self.create_polygon(points, smooth=True, **kwargs)

    def _on_enter(self, _e):
        self.config(cursor="hand2")
        self._draw(lighten_color(self.color))

    def _on_leave(self, _e):
        self._draw(self.color)

    def _on_click(self, _e):
        if self.command:
            self.command()


# ═══════════════════════════════════════════
# Section header (title + subtitle)
# ═══════════════════════════════════════════
def make_section_header(parent, title, subtitle, color, *,
                        title_size=14, pad=(15, 5)):
    """Bold colored title with a smaller dim subtitle below it."""
    frame = tk.Frame(parent, bg=COLORS["bg_dark"])
    frame.pack(fill="x", padx=20, pady=pad)

    tk.Label(
        frame, text=title, font=("Segoe UI", title_size, "bold"),
        bg=COLORS["bg_dark"], fg=color,
    ).pack(anchor="w")

    tk.Label(
        frame, text=subtitle, font=("Segoe UI", 10),
        bg=COLORS["bg_dark"], fg=COLORS["text_dim"],
    ).pack(anchor="w")

    return frame


# ═══════════════════════════════════════════
# Info card (small stat tile)
# ═══════════════════════════════════════════
def make_info_card(parent, title, value, color):
    """Small card with a label and a big colored value."""
    card = tk.Frame(
        parent, bg=COLORS["bg_card"], padx=20, pady=12,
        highlightbackground=color, highlightthickness=2,
    )
    card.pack(side="left", expand=True, fill="x", padx=8)

    tk.Label(
        card, text=title, font=("Segoe UI", 9),
        bg=COLORS["bg_card"], fg=COLORS["text_dim"],
    ).pack()
    value_label = tk.Label(
        card, text=str(value), font=("Segoe UI", 16, "bold"),
        bg=COLORS["bg_card"], fg=color,
    )
    value_label.pack()

    return value_label  # caller can update text later


# ═══════════════════════════════════════════
# Header stat (compact, used in main app header)
# ═══════════════════════════════════════════
def make_header_stat(parent, label, value):
    """Compact stat for the top header bar (value above, label below)."""
    frame = tk.Frame(parent, bg=COLORS["bg_card"], padx=15)
    frame.pack(side="left", padx=5)

    val_label = tk.Label(
        frame, text=value, font=("Segoe UI", 14, "bold"),
        bg=COLORS["bg_card"], fg=COLORS["accent_blue"],
    )
    val_label.pack()
    tk.Label(
        frame, text=label, font=("Segoe UI", 9),
        bg=COLORS["bg_card"], fg=COLORS["text_dim"],
    ).pack()

    return val_label


# ═══════════════════════════════════════════
# Table (Treeview wrapped with border + scrollbars)
# ═══════════════════════════════════════════
def make_table(parent, columns, widths=None, height=10, *,
               horizontal_scroll=False, anchor="center"):
    """
    Create a styled Treeview table with vertical (and optional horizontal)
    scrollbar inside a 1-pixel border frame.

    Returns the Treeview widget (caller can insert rows / configure tags).
    """
    border = tk.Frame(parent, bg=COLORS["border"], padx=1, pady=1)
    border.pack(fill="both", expand=True, padx=20, pady=10)

    tree = ttk.Treeview(
        border, columns=columns, show="headings",
        height=height, style="Custom.Treeview",
    )

    for i, col in enumerate(columns):
        tree.heading(col, text=col)
        w = widths[i] if widths and i < len(widths) else 150
        tree.column(col, width=w, minwidth=60, anchor=anchor)

    tree.tag_configure("even", background=COLORS["row_even"])
    tree.tag_configure("odd", background=COLORS["row_odd"])

    # Scrollbars
    sb_y = ttk.Scrollbar(
        border, orient="vertical", command=tree.yview,
        style="Custom.Vertical.TScrollbar",
    )
    tree.configure(yscrollcommand=sb_y.set)
    sb_y.pack(side="right", fill="y")

    if horizontal_scroll:
        sb_x = ttk.Scrollbar(
            border, orient="horizontal", command=tree.xview,
            style="Custom.Horizontal.TScrollbar",
        )
        tree.configure(xscrollcommand=sb_x.set)
        sb_x.pack(side="bottom", fill="x")

    tree.pack(fill="both", expand=True)
    return tree


# ═══════════════════════════════════════════
# Code block (syntax-highlight-ish read-only Text)
# ═══════════════════════════════════════════
def make_code_block(parent, code_text, label="Document Structure"):
    """Read-only monospace code block with a header label."""
    frame = tk.Frame(
        parent, bg=COLORS["code_bg"], padx=15, pady=10,
        highlightbackground=COLORS["border"], highlightthickness=1,
    )
    frame.pack(fill="x", padx=20, pady=5)

    tk.Label(
        frame, text=label, font=("Segoe UI", 9, "bold"),
        bg=COLORS["code_bg"], fg=COLORS["accent_orange"],
    ).pack(anchor="w")

    text = tk.Text(
        frame, font=("Courier New", 10), bg=COLORS["code_bg"],
        fg=COLORS["accent_green"],
        height=min(code_text.count("\n") + 2, 12),
        wrap="none", relief="flat", borderwidth=0,
    )
    text.insert("1.0", code_text)
    text.config(state="disabled")
    text.pack(fill="x", pady=(5, 0))

    return text


# ═══════════════════════════════════════════
# Status bar (bottom of window)
# ═══════════════════════════════════════════
def make_status_bar(parent, version_text="v1.0  |  Big Data Project"):
    """
    Standard bottom status bar. Returns a dict with handles:
      - 'frame'      → the bar Frame
      - 'dot'        → status dot Label (set fg to indicate state)
      - 'text'       → main status Label (set text to show messages)
      - 'version'    → right-side version Label
    """
    frame = tk.Frame(parent, bg=COLORS["bg_card"], height=35)
    frame.pack(fill="x", side="bottom")
    frame.pack_propagate(False)

    dot = tk.Label(
        frame, text="●", font=("Segoe UI", 8),
        bg=COLORS["bg_card"], fg=COLORS["accent_green"],
    )
    dot.pack(side="left", padx=(15, 5), pady=8)

    text = tk.Label(
        frame, text="Ready", font=("Segoe UI", 10),
        bg=COLORS["bg_card"], fg=COLORS["text_gray"],
    )
    text.pack(side="left", pady=8)

    version = tk.Label(
        frame, text=version_text, font=("Segoe UI", 9),
        bg=COLORS["bg_card"], fg=COLORS["text_dim"],
    )
    version.pack(side="right", padx=15, pady=8)

    return {"frame": frame, "dot": dot, "text": text, "version": version}


# ═══════════════════════════════════════════
# Form entry (consistent dark-themed input)
# ═══════════════════════════════════════════
def make_form_entry(parent, default="", *, accent=None, width=28):
    """Dark-themed Entry widget that matches the rest of the UI."""
    accent = accent or COLORS["accent_blue"]
    entry = tk.Entry(
        parent, font=("Segoe UI", 11), width=width,
        bg=COLORS["bg_input"], fg=COLORS["text_white"],
        insertbackground=COLORS["text_white"],
        relief="flat", highlightthickness=1,
        highlightbackground=COLORS["border"],
        highlightcolor=accent,
    )
    if default:
        entry.insert(0, default)
    return entry
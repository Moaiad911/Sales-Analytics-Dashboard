# ui/theme.py
"""
Shared dark-theme palette and ttk styling for all GUI windows.

Both app.py and relationships.py import from here so the look
stays consistent and we don't duplicate ~80 lines of style code.
"""
from tkinter import ttk

# ═══════════════════════════════════════════
# COLOR PALETTE
# ═══════════════════════════════════════════
COLORS = {
    # Backgrounds
    "bg_dark":      "#0f0f1a",
    "bg_card":      "#1a1a2e",
    "bg_input":     "#16213e",
    "bg_table":     "#0a0a15",

    # Accents
    "accent_blue":   "#0ea5e9",
    "accent_green":  "#22c55e",
    "accent_red":    "#ef4444",
    "accent_orange": "#f59e0b",
    "accent_purple": "#a855f7",
    "accent_cyan":   "#06b6d4",
    "accent_pink":   "#ec4899",

    # Text
    "text_white": "#f8fafc",
    "text_gray":  "#94a3b8",
    "text_dim":   "#475569",

    # Misc
    "border":    "#1e293b",
    "hover":     "#334155",
    "row_even":  "#111827",
    "row_odd":   "#0f172a",
    "highlight": "#1e3a5f",

    # Code blocks
    "code_bg": "#0d1117",
}


# ═══════════════════════════════════════════
# TTK STYLE SETUP
# ═══════════════════════════════════════════
def apply_styles(root, tab_selected_color=None):
    """
    Apply all custom ttk styles. Call once per Tk root window.

    tab_selected_color: optional override for the notebook's
    selected-tab color (app uses blue, relationships uses purple).
    """
    style = ttk.Style(root)
    style.theme_use("clam")

    if tab_selected_color is None:
        tab_selected_color = COLORS["accent_blue"]

    # ── Treeview (tables) ──
    style.configure(
        "Custom.Treeview",
        background=COLORS["bg_table"],
        foreground=COLORS["text_white"],
        fieldbackground=COLORS["bg_table"],
        borderwidth=0,
        rowheight=32,
        font=("Segoe UI", 10),
    )
    style.configure(
        "Custom.Treeview.Heading",
        background=COLORS["bg_card"],
        foreground=COLORS["accent_blue"],
        borderwidth=0,
        font=("Segoe UI", 11, "bold"),
        padding=(10, 8),
    )
    style.map(
        "Custom.Treeview",
        background=[("selected", COLORS["highlight"])],
        foreground=[("selected", COLORS["text_white"])],
    )
    style.map(
        "Custom.Treeview.Heading",
        background=[("active", COLORS["hover"])],
    )

    # ── Combobox ──
    style.configure(
        "Custom.TCombobox",
        fieldbackground=COLORS["bg_input"],
        background=COLORS["bg_card"],
        foreground=COLORS["text_white"],
        borderwidth=0,
        padding=8,
    )

    # ── Scrollbars ──
    style.configure(
        "Custom.Vertical.TScrollbar",
        background=COLORS["bg_card"],
        troughcolor=COLORS["bg_dark"],
        borderwidth=0,
        arrowsize=0,
    )
    style.configure(
        "Custom.Horizontal.TScrollbar",
        background=COLORS["bg_card"],
        troughcolor=COLORS["bg_dark"],
        borderwidth=0,
        arrowsize=0,
    )

    # ── Notebook (tabs) ──
    style.configure(
        "Custom.TNotebook",
        background=COLORS["bg_dark"],
        borderwidth=0,
    )
    style.configure(
        "Custom.TNotebook.Tab",
        background=COLORS["bg_card"],
        foreground=COLORS["text_gray"],
        padding=(20, 10),
        font=("Segoe UI", 10, "bold"),
    )
    style.map(
        "Custom.TNotebook.Tab",
        background=[("selected", tab_selected_color)],
        foreground=[("selected", COLORS["text_white"])],
    )

    return style


# ═══════════════════════════════════════════
# COLOR UTILITIES
# ═══════════════════════════════════════════
def lighten_color(hex_color, amount=30):
    """Lighten a #rrggbb color by a fixed amount per channel (clamped)."""
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    r = min(255, r + amount)
    g = min(255, g + amount)
    b = min(255, b + amount)
    return f"#{r:02x}{g:02x}{b:02x}"
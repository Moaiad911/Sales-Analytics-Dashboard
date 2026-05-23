import json
import time
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime

from bson import json_util

from db_connection import orders_col, test_connection, close_connection
from data_loader import run_loader
from indexes import create_all_indexes
from config import MAX_DISPLAY_ROWS, PROGRESS_REPORT_EVERY, APP_VERSION

import crud_operations as crud
import aggregation_pipelines as pipelines

from ui.theme import COLORS, apply_styles
from ui.widgets import (
    StyledButton,
    make_section_header,
    make_info_card,
    make_header_stat,
    make_table,
    make_status_bar,
    make_form_entry,
)


STATUS_OPTIONS = [
    "All", "Shipped", "Cancelled", "Pending",
    "Shipped - Delivered to Buyer",
    "Shipped - Returned to Seller",
    "Shipped - Returning to Seller",
]

class AmazonSalesApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Amazon Sales Analytics Dashboard")
        self.root.geometry("1400x800")
        self.root.configure(bg=COLORS["bg_dark"])
        self.root.minsize(1200, 700)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.sort_reverse = False
        self.id_map = {}                 # tree item id → Mongo _id
        self._busy = False               # blocks overlapping background ops

        apply_styles(self.root, tab_selected_color=COLORS["accent_blue"])
        self._build_ui()

        # Verify DB connection AFTER the window is shown
        self.root.after(100, self._verify_connection_then_load)

    def _build_ui(self):
        self._build_header()
        tk.Frame(self.root, bg=COLORS["accent_blue"], height=2).pack(fill="x")
        self._build_toolbar()
        self._build_info_bar()
        self._build_table()
        self._build_status_bar()

    def _build_header(self):
        header = tk.Frame(self.root, bg=COLORS["bg_card"], height=70)
        header.pack(fill="x")
        header.pack_propagate(False)

        # Logo + title
        title_frame = tk.Frame(header, bg=COLORS["bg_card"])
        title_frame.pack(side="left", padx=25, pady=10)

        tk.Label(title_frame, text="◆", font=("Segoe UI", 24),
                 bg=COLORS["bg_card"], fg=COLORS["accent_blue"]
                 ).pack(side="left")
        tk.Label(title_frame, text="Amazon Sales",
                 font=("Segoe UI", 18, "bold"),
                 bg=COLORS["bg_card"], fg=COLORS["text_white"]
                 ).pack(side="left", padx=(8, 0))
        tk.Label(title_frame, text="Analytics Dashboard",
                 font=("Segoe UI", 18),
                 bg=COLORS["bg_card"], fg=COLORS["text_gray"]
                 ).pack(side="left", padx=(8, 0))

        # Header stats
        self.stats_frame = tk.Frame(header, bg=COLORS["bg_card"])
        self.stats_frame.pack(side="right", padx=25)

        self.stat_total   = make_header_stat(self.stats_frame, "Total Orders",   "0")
        self.stat_showing = make_header_stat(self.stats_frame, "Showing",        "0")
        self.stat_revenue = make_header_stat(self.stats_frame, "Total Revenue",  "₹0")

    def _build_toolbar(self):
        toolbar = tk.Frame(self.root, bg=COLORS["bg_dark"], height=70)
        toolbar.pack(fill="x", padx=20, pady=(15, 5))

        # Action buttons
        btn_left = tk.Frame(toolbar, bg=COLORS["bg_dark"])
        btn_left.pack(side="left")

        buttons = [
            ("Load CSV",   "📂", self.load_csv,         COLORS["accent_green"]),
            ("Search",     "🔍", self.search_orders,    COLORS["accent_blue"]),
            ("Filter",     "⚡", self.filter_orders,    COLORS["accent_orange"]),
            ("Add",        "✚", self.add_order,        COLORS["accent_cyan"]),
            ("Edit",       "✎", self.edit_order,       COLORS["accent_purple"]),
            ("Delete",     "✕", self.delete_order,     COLORS["accent_red"]),
            ("Analytics",  "◈", self.run_aggregations, COLORS["accent_pink"]),
            ("Schema",     "🔗", self.open_relationships, COLORS["accent_purple"]),
            ("Console",    "🖥", self.open_query_console, COLORS["accent_cyan"]),
            ("Refresh",    "↻", self.refresh_data,     COLORS["accent_cyan"]),
        ]
        for text, icon, cmd, color in buttons:
            StyledButton(btn_left, text=text, icon=icon, command=cmd,
                        color=color, width=120, height=38).pack(side="left", padx=4)

        # Keep the StringVar so filter_orders() can still read the last choice.
        # Default = "All".
        self.status_var = tk.StringVar(value="All")

    def _build_info_bar(self):
        info_bar = tk.Frame(self.root, bg=COLORS["bg_dark"])
        info_bar.pack(fill="x", padx=25, pady=(10, 5))

        self.info_label = tk.Label(
            info_bar, text="⏳ Loading data...",
            font=("Segoe UI", 10),
            bg=COLORS["bg_dark"], fg=COLORS["text_dim"],
        )
        self.info_label.pack(side="left")

        self.search_info = tk.Label(
            info_bar, text="",
            font=("Segoe UI", 10),
            bg=COLORS["bg_dark"], fg=COLORS["accent_blue"],
        )
        self.search_info.pack(side="right")

    def _build_table(self):
        table_container = tk.Frame(self.root, bg=COLORS["border"], padx=1, pady=1)
        table_container.pack(fill="both", expand=True, padx=20, pady=(0, 10))

        self.columns = ("order_id", "date", "status", "fulfilment",
                        "amount", "city", "state", "service", "b2b")
        col_config = {
            "order_id":   ("ORDER ID",   180),
            "date":       ("DATE",       110),
            "status":     ("STATUS",     200),
            "fulfilment": ("FULFILMENT", 110),
            "amount":     ("AMOUNT",     120),
            "city":       ("CITY",       140),
            "state":      ("STATE",      140),
            "service":    ("SERVICE",    110),
            "b2b":        ("B2B",         70),
        }

        self.tree = make_table(
            table_container, self.columns,
            widths=[col_config[c][1] for c in self.columns],
            height=20, horizontal_scroll=True, anchor="w",
        )
        for col in self.columns:
            name, _ = col_config[col]
            self.tree.heading(col, text=name,
                              command=lambda c=col: self.sort_column(c))

    def _build_status_bar(self):
        self.status = make_status_bar(
            self.root, version_text=f"v{APP_VERSION}  |  Big Data Project"
        )
        self.status["text"].config(text="Connecting to MongoDB...")
        self.status["dot"].config(fg=COLORS["accent_orange"])

    def _verify_connection_then_load(self):
        ok, msg = test_connection()
        if not ok:
            self.status["text"].config(text=msg)
            self.status["dot"].config(fg=COLORS["accent_red"])
            messagebox.showerror(
                "MongoDB Connection Failed",
                f"{msg}\n\nMake sure MongoDB is running, then restart the app.",
            )
            return
        self.status["text"].config(text="Connected to MongoDB")
        self.status["dot"].config(fg=COLORS["accent_green"])
        self.refresh_data()

    def _on_close(self):
        close_connection()
        self.root.destroy()

    def clear_table(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        self.id_map.clear()

    def sort_column(self, col):
        data = [(self.tree.set(child, col), child)
                for child in self.tree.get_children("")]
        data.sort(reverse=self.sort_reverse)
        for i, (_, child) in enumerate(data):
            self.tree.move(child, "", i)
            self.tree.item(child, tags=("even" if i % 2 == 0 else "odd",))
        self.sort_reverse = not self.sort_reverse

    def insert_order_to_table(self, order, row_num=0):
        ship = order.get("shipping", {}) or {}
        date_str = ""
        date_val = order.get("date")
        if isinstance(date_val, datetime):
            date_str = date_val.strftime("%Y-%m-%d")
        elif date_val:
            date_str = str(date_val)

        tag = "even" if row_num % 2 == 0 else "odd"
        item_id = self.tree.insert("", "end", values=(
            order.get("order_id", ""),
            date_str,
            order.get("status", ""),
            order.get("fulfilment", ""),
            f"₹{order.get('total_amount', 0):,.2f}",
            ship.get("city", ""),
            ship.get("state", ""),
            order.get("ship_service_level", ""),
            "Yes" if order.get("is_b2b") else "No",
        ), tags=(tag,))

        if "_id" in order:
            self.id_map[item_id] = order["_id"]

    def _run_query_into_table(self, query, *, info_text_fmt,
                              search_info_text="", on_done=None):
        if self._busy:
            return  # silently ignore overlapping triggers
        self._busy = True

        self.clear_table()
        self.status["text"].config(text="⏳ Loading...")
        self.status["dot"].config(fg=COLORS["accent_orange"])
        self.search_info.config(text=search_info_text)

        def worker():
            try:
                cursor = (orders_col
                          .find(query)
                          .sort("total_amount", -1)
                          .limit(MAX_DISPLAY_ROWS))
                # Materialize so we can show count / drive progress on UI thread
                docs = list(cursor)
                total = orders_col.count_documents({"deleted_at": None})
                self.root.after(0, lambda: render(docs, total))
            except Exception as e:
                self.root.after(0, lambda: error(e))

        def render(docs, total):
            count = 0
            total_revenue = 0
            for o in docs:
                self.insert_order_to_table(o, count)
                total_revenue += o.get("total_amount", 0) or 0
                count += 1
                if count % PROGRESS_REPORT_EVERY == 0:
                    self.status["text"].config(text=f"⏳ Loading... {count:,} rows")
                    self.root.update_idletasks()

            self.stat_total.config(text=f"{total:,}")
            self.stat_showing.config(text=f"{count:,}")
            self.stat_revenue.config(text=f"₹{total_revenue:,.0f}")
            self.info_label.config(text=info_text_fmt.format(count=count, total=total))
            self.status["text"].config(text="Ready")
            self.status["dot"].config(fg=COLORS["accent_green"])
            self._busy = False
            if on_done:
                on_done(count)

        def error(e):
            self.status["text"].config(text=f"Error: {e}")
            self.status["dot"].config(fg=COLORS["accent_red"])
            self._busy = False
            messagebox.showerror("Query Error", str(e))

        threading.Thread(target=worker, daemon=True).start()

    def refresh_data(self):
        self._run_query_into_table(
            query={"deleted_at": None},
            info_text_fmt="Displaying {count:,} of {total:,} total orders",
            search_info_text="",
        )

    def filter_orders(self):
        """Open a dialog to choose filters, then run the query."""
        win = tk.Toplevel(self.root)
        win.title("Filter Orders")
        win.geometry("480x420")
        win.configure(bg=COLORS["bg_dark"])
        win.resizable(False, False)
        win.transient(self.root)

        # Header
        hdr = tk.Frame(win, bg=COLORS["bg_card"], height=60)
        hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text="⚡ Filter Orders",
                font=("Segoe UI", 16, "bold"),
                bg=COLORS["bg_card"], fg=COLORS["text_white"]
                ).pack(side="left", padx=20, pady=15)
        tk.Frame(win, bg=COLORS["accent_orange"], height=2).pack(fill="x")

        # Body
        body = tk.Frame(win, bg=COLORS["bg_dark"], padx=30, pady=20)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="Choose filter criteria below.",
                font=("Segoe UI", 10),
                bg=COLORS["bg_dark"], fg=COLORS["text_dim"]
                ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        # ── Status filter ──
        tk.Label(body, text="Status:", bg=COLORS["bg_dark"],
                fg=COLORS["text_gray"], font=("Segoe UI", 10, "bold"),
                anchor="w").grid(row=1, column=0, padx=(0, 15), pady=8, sticky="w")

        local_status = tk.StringVar(value=self.status_var.get())
        status_combo = ttk.Combobox(
            body, textvariable=local_status,
            values=STATUS_OPTIONS, width=32, state="readonly",
            style="Custom.TCombobox",
        )
        status_combo.grid(row=1, column=1, pady=8, sticky="w")

        # ── Fulfilment filter ──
        tk.Label(body, text="Fulfilment:", bg=COLORS["bg_dark"],
                fg=COLORS["text_gray"], font=("Segoe UI", 10, "bold"),
                anchor="w").grid(row=2, column=0, padx=(0, 15), pady=8, sticky="w")

        local_fulfil = tk.StringVar(value="All")
        fulfil_combo = ttk.Combobox(
            body, textvariable=local_fulfil,
            values=["All", "Amazon", "Merchant"], width=32, state="readonly",
            style="Custom.TCombobox",
        )
        fulfil_combo.grid(row=2, column=1, pady=8, sticky="w")

        # ── B2B filter ──
        tk.Label(body, text="B2B:", bg=COLORS["bg_dark"],
                fg=COLORS["text_gray"], font=("Segoe UI", 10, "bold"),
                anchor="w").grid(row=3, column=0, padx=(0, 15), pady=8, sticky="w")

        local_b2b = tk.StringVar(value="All")
        b2b_combo = ttk.Combobox(
            body, textvariable=local_b2b,
            values=["All", "Yes", "No"], width=32, state="readonly",
            style="Custom.TCombobox",
        )
        b2b_combo.grid(row=3, column=1, pady=8, sticky="w")

        # Hint
        tk.Label(body,
                text="💡 Choose 'All' on a field to ignore it.",
                font=("Segoe UI", 9), bg=COLORS["bg_dark"],
                fg=COLORS["text_dim"]
                ).grid(row=4, column=0, columnspan=2, pady=(15, 0), sticky="w")

        # ── Buttons ──
        def do_apply():
            status   = local_status.get()
            fulfil   = local_fulfil.get()
            b2b      = local_b2b.get()

            # Persist status choice so the rest of the app keeps in sync
            self.status_var.set(status)

            query = {"deleted_at": None}
            info_bits = []

            if status != "All":
                query["status"] = status
                info_bits.append(f"status='{status}'")
            if fulfil != "All":
                query["fulfilment"] = fulfil
                info_bits.append(f"fulfilment='{fulfil}'")
            if b2b != "All":
                query["is_b2b"] = (b2b == "Yes")
                info_bits.append(f"B2B={b2b}")

            summary = ", ".join(info_bits) if info_bits else "no filters"

            win.destroy()
            self._run_query_into_table(
                query=query,
                info_text_fmt=f"Filtered ({summary}): {{count:,}} orders",
                search_info_text=f"⚡ Filter: {summary}",
            )

        def do_reset():
            local_status.set("All")
            local_fulfil.set("All")
            local_b2b.set("All")

        btn_frame = tk.Frame(body, bg=COLORS["bg_dark"])
        btn_frame.grid(row=5, column=0, columnspan=2, pady=20)

        for text, cmd, color in [
            ("⚡ Apply Filter", do_apply,     COLORS["accent_orange"]),
            ("🧹 Reset",        do_reset,     COLORS["accent_blue"]),
            ("✖ Cancel",       win.destroy, COLORS["accent_red"]),
        ]:
            tk.Button(btn_frame, text=text, command=cmd,
                    font=("Segoe UI", 11, "bold"), bg=color, fg="white",
                    relief="flat", width=14, pady=6, cursor="hand2",
                    activebackground=color).pack(side="left", padx=6)

        # Make modal AFTER it's visible (same fix pattern as the delete dialog)
        win.update_idletasks()
        win.wait_visibility()
        win.grab_set()
        win.focus_set()

    def load_csv(self):
        if self._busy:
            return

        confirm = messagebox.askyesno(
            "⚠️  Confirm CSV Load",
            "This will REPLACE all data in MongoDB:\n\n"
            "  • orders\n"
            "  • products\n"
            "  • categories\n"
            "  • locations\n"
            "  • order_items\n\n"
            "All existing documents in those collections will be dropped.\n\n"
            "Continue?",
            icon="warning",
        )
        if not confirm:
            return

        file_path = filedialog.askopenfilename(filetypes=[("CSV Files", "*.csv")])
        if not file_path:
            return

        self._busy = True
        self.status["text"].config(text="⏳ Loading CSV into MongoDB...")
        self.status["dot"].config(fg=COLORS["accent_orange"])

        def progress_cb(stage, current, total):
            # Called from worker thread; marshal to UI thread
            self.root.after(0, lambda: self.status["text"].config(
                text=f"⏳ Loading {stage}: {current:,}/{total:,}"
            ))

        def worker():
            try:
                run_loader(file_path, progress_cb=progress_cb)
                create_all_indexes(verbose=False)
                self.root.after(0, done)
            except Exception as e:
                self.root.after(0, lambda: failed(e))

        def done():
            self._busy = False
            self.status["dot"].config(fg=COLORS["accent_green"])
            messagebox.showinfo("Success", "✅ CSV loaded into MongoDB!")
            self.refresh_data()

        def failed(e):
            self._busy = False
            self.status["dot"].config(fg=COLORS["accent_red"])
            self.status["text"].config(text=f"Load failed: {e}")
            messagebox.showerror("Load Error", f"❌ {e}")

        threading.Thread(target=worker, daemon=True).start()

    def search_orders(self):
        win = tk.Toplevel(self.root)
        win.title("Search Orders")
        win.geometry("550x600")
        win.configure(bg=COLORS["bg_dark"])
        win.resizable(False, False)

        # Header
        hdr = tk.Frame(win, bg=COLORS["bg_card"], height=60)
        hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text="◆ Advanced Search",
                 font=("Segoe UI", 16, "bold"),
                 bg=COLORS["bg_card"], fg=COLORS["text_white"]
                 ).pack(side="left", padx=20, pady=15)
        tk.Frame(win, bg=COLORS["accent_blue"], height=2).pack(fill="x")

        # Form
        form = tk.Frame(win, bg=COLORS["bg_dark"], padx=30, pady=15)
        form.pack(fill="both", expand=True)

        tk.Label(form, text="Leave fields empty to skip them",
                 font=("Segoe UI", 9), bg=COLORS["bg_dark"],
                 fg=COLORS["text_dim"]).grid(row=0, column=0, columnspan=2, pady=(0, 10))

        field_defs = [
            ("Order ID", "order_id"), ("Date (YYYY-MM-DD)", "date"),
            ("Status", "status"),     ("Fulfilment", "fulfilment"),
            ("Amount (min-max)", "amount"),
            ("City", "city"),         ("State", "state"),
            ("Service Level", "service"),
            ("B2B (yes/no)", "b2b"),
        ]
        fields = {}
        for i, (label, key) in enumerate(field_defs, 1):
            tk.Label(form, text=label, bg=COLORS["bg_dark"],
                     fg=COLORS["text_gray"], font=("Segoe UI", 10),
                     anchor="w").grid(row=i, column=0, padx=(0, 15), pady=6, sticky="w")
            entry = make_form_entry(form, accent=COLORS["accent_blue"])
            entry.grid(row=i, column=1, pady=6, ipady=4)
            fields[key] = entry

        hint_row = len(field_defs) + 1
        tk.Label(form,
                 text="💡 Amount: '500-1000' for range | Text: partial match works",
                 font=("Segoe UI", 9), bg=COLORS["bg_dark"],
                 fg=COLORS["text_dim"]
                 ).grid(row=hint_row, column=0, columnspan=2, pady=(10, 0))

        def do_search():
            try:
                query = self._build_search_query(fields)
            except ValueError as e:
                messagebox.showwarning("Invalid Input", str(e))
                return
            win.destroy()
            self._run_query_into_table(
                query=query,
                info_text_fmt="Search results: {count:,} orders found",
                search_info_text="🔍 Filtered results",
            )

        def clear_fields():
            for e in fields.values():
                e.delete(0, "end")

        btn_frame = tk.Frame(form, bg=COLORS["bg_dark"])
        btn_frame.grid(row=hint_row + 1, column=0, columnspan=2, pady=20)
        for text, cmd, color in [
            ("🔍 Search",  do_search,    COLORS["accent_blue"]),
            ("🧹 Clear",   clear_fields, COLORS["accent_orange"]),
            ("✖ Cancel",  win.destroy,  COLORS["accent_red"]),
        ]:
            tk.Button(btn_frame, text=text, command=cmd,
                      font=("Segoe UI", 11, "bold"), bg=color, fg="white",
                      relief="flat", width=14, pady=6, cursor="hand2",
                      activebackground=color).pack(side="left", padx=6)

    @staticmethod
    def _build_search_query(fields):
        """Translate the search dialog fields into a Mongo query.
        Raises ValueError on malformed inputs."""
        query = {"deleted_at": None}
        conditions = []

        getv = lambda k: fields[k].get().strip()

        if v := getv("order_id"):
            conditions.append({"order_id": {"$regex": v, "$options": "i"}})

        if v := getv("date"):
            try:
                d = datetime.strptime(v, "%Y-%m-%d")
                end = d.replace(hour=23, minute=59, second=59)
                conditions.append({"date": {"$gte": d, "$lte": end}})
            except ValueError:
                raise ValueError("Use date format: YYYY-MM-DD")

        for fld, key in [("status", "status"), ("fulfilment", "fulfilment"),
                         ("ship_service_level", "service")]:
            if v := getv(key):
                conditions.append({fld: {"$regex": v, "$options": "i"}})

        if v := getv("amount"):
            try:
                if "-" in v:
                    lo, hi = (float(p.strip()) for p in v.split("-", 1))
                    conditions.append({"total_amount": {"$gte": lo, "$lte": hi}})
                else:
                    conditions.append({"total_amount": float(v)})
            except ValueError:
                raise ValueError("Amount must be a number or range like '500-1000'")

        if v := getv("city"):
            conditions.append({"shipping.city": {"$regex": v, "$options": "i"}})
        if v := getv("state"):
            conditions.append({"shipping.state": {"$regex": v, "$options": "i"}})

        b2b = getv("b2b").lower()
        if b2b in ("yes", "true", "1"):
            conditions.append({"is_b2b": True})
        elif b2b in ("no", "false", "0"):
            conditions.append({"is_b2b": False})

        if conditions:
            query["$and"] = conditions
        return query

    def add_order(self):
        win = tk.Toplevel(self.root)
        win.title("Add New Order")
        win.geometry("550x550")
        win.configure(bg=COLORS["bg_dark"])
        win.resizable(False, False)

        hdr = tk.Frame(win, bg=COLORS["bg_card"], height=60)
        hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text="✚ Add New Order",
                 font=("Segoe UI", 16, "bold"),
                 bg=COLORS["bg_card"], fg=COLORS["text_white"]
                 ).pack(side="left", padx=20, pady=15)
        tk.Frame(win, bg=COLORS["accent_green"], height=2).pack(fill="x")

        form = tk.Frame(win, bg=COLORS["bg_dark"], padx=30, pady=15)
        form.pack(fill="both", expand=True)

        field_defs = [
            ("Order ID",            "order_id",           ""),
            ("Date (YYYY-MM-DD)",   "date",               ""),
            ("Status",              "status",             "Pending"),
            ("Fulfilment",          "fulfilment",         "Merchant"),
            ("Amount",              "total_amount",       "0"),
            ("City",                "ship_city",          ""),
            ("State",               "ship_state",         ""),
            ("Service Level",       "ship_service_level", "Standard"),
            ("B2B (yes/no)",        "is_b2b",             "no"),
        ]
        fields = {}
        for i, (label, key, default) in enumerate(field_defs):
            tk.Label(form, text=label, bg=COLORS["bg_dark"],
                     fg=COLORS["text_gray"], font=("Segoe UI", 10),
                     anchor="w").grid(row=i, column=0, padx=(0, 15), pady=6, sticky="w")
            entry = make_form_entry(form, default=default,
                                    accent=COLORS["accent_green"])
            entry.grid(row=i, column=1, pady=6, ipady=4)
            fields[key] = entry

        def save():
            try:
                payload = {k: e.get().strip() for k, e in fields.items()}
                if not payload["order_id"] or not payload["date"]:
                    messagebox.showwarning("Missing", "Order ID and Date are required!")
                    return

                # Reject duplicate order_id up-front (clearer than a Mongo error)
                if orders_col.find_one({"order_id": payload["order_id"]}):
                    messagebox.showwarning(
                        "Duplicate",
                        f"Order ID '{payload['order_id']}' already exists.",
                    )
                    return

                # Map flat dict to crud_operations contract
                order_data = {
                    "order_id":           payload["order_id"],
                    "date":               payload["date"],
                    "status":             payload["status"],
                    "fulfilment":         payload["fulfilment"],
                    "total_amount":       float(payload["total_amount"]),
                    "ship_service_level": payload["ship_service_level"],
                    "ship_city":          payload["ship_city"],
                    "ship_state":         payload["ship_state"],
                    "ship_postal_code":   0,
                    "is_b2b":             payload["is_b2b"].lower() in ("yes", "true", "1"),
                    "promotions":         [],
                }
                crud.create_order(order_data)
                messagebox.showinfo("Success", f"✅ Order {payload['order_id']} added!")
                win.destroy()
                self.refresh_data()

            except ValueError:
                messagebox.showerror("Error", "❌ Check date (YYYY-MM-DD) and amount!")
            except Exception as e:
                messagebox.showerror("Error", f"❌ {e}")

        btn_frame = tk.Frame(form, bg=COLORS["bg_dark"])
        btn_frame.grid(row=len(field_defs), column=0, columnspan=2, pady=20)
        tk.Button(btn_frame, text="💾 Save Order", command=save,
                  font=("Segoe UI", 12, "bold"), bg=COLORS["accent_green"],
                  fg="white", relief="flat", width=18, pady=8,
                  cursor="hand2").pack(side="left", padx=6)
        tk.Button(btn_frame, text="✖ Cancel", command=win.destroy,
                  font=("Segoe UI", 12, "bold"), bg=COLORS["accent_red"],
                  fg="white", relief="flat", width=12, pady=8,
                  cursor="hand2").pack(side="left", padx=6)
        
    def edit_order(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Edit", "Select an order to edit!")
            return

        item = selected[0]
        values = self.tree.item(item)["values"]
        order_id = values[0]
        mongo_id = self.id_map.get(item)
        if not mongo_id:
            messagebox.showerror("Error", "Cannot find document ID!")
            return

        order = orders_col.find_one({"_id": mongo_id})
        if not order:
            messagebox.showerror("Error", "Order not found in database!")
            return

        win = tk.Toplevel(self.root)
        win.title(f"Edit Order: {order_id}")
        win.geometry("550x450")
        win.configure(bg=COLORS["bg_dark"])
        win.resizable(False, False)

        hdr = tk.Frame(win, bg=COLORS["bg_card"], height=60)
        hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text=f"✎ Edit Order: {order_id}",
                 font=("Segoe UI", 14, "bold"),
                 bg=COLORS["bg_card"], fg=COLORS["text_white"]
                 ).pack(side="left", padx=20, pady=15)
        tk.Frame(win, bg=COLORS["accent_purple"], height=2).pack(fill="x")

        form = tk.Frame(win, bg=COLORS["bg_dark"], padx=30, pady=15)
        form.pack(fill="both", expand=True)

        ship = order.get("shipping") or {}
        editable = [
            ("Status",        "status",             order.get("status", "")),
            ("Fulfilment",    "fulfilment",         order.get("fulfilment", "")),
            ("Amount",        "total_amount",       str(order.get("total_amount", 0))),
            ("City",          "ship_city",          ship.get("city", "")),
            ("State",         "ship_state",         ship.get("state", "")),
            ("Service Level", "ship_service_level", order.get("ship_service_level", "")),
        ]
        fields = {}
        for i, (label, key, default) in enumerate(editable):
            tk.Label(form, text=label, bg=COLORS["bg_dark"],
                     fg=COLORS["text_gray"], font=("Segoe UI", 10),
                     anchor="w").grid(row=i, column=0, padx=(0, 15), pady=8, sticky="w")
            entry = make_form_entry(form, default=default,
                                    accent=COLORS["accent_purple"])
            entry.grid(row=i, column=1, pady=8, ipady=4)
            fields[key] = entry

        def save():
            try:
                update_fields = {
                    "status":             fields["status"].get(),
                    "fulfilment":         fields["fulfilment"].get(),
                    "total_amount":       float(fields["total_amount"].get()),
                    "ship_service_level": fields["ship_service_level"].get(),
                    "shipping.city":      fields["ship_city"].get().upper(),
                    "shipping.state":     fields["ship_state"].get().upper(),
                }

                result = crud.update_order_fields(
                    mongo_id, update_fields, by_mongo_id=True,
                )

                if result.modified_count > 0:
                    # Update the visible row in place
                    self.tree.item(item, values=(
                        order_id,
                        values[1],
                        update_fields["status"],
                        update_fields["fulfilment"],
                        f"₹{update_fields['total_amount']:,.2f},",
                        update_fields["shipping.city"],
                        update_fields["shipping.state"],
                        update_fields["ship_service_level"],
                        values[8],   # b2b column unchanged
                    ))
                    messagebox.showinfo("Success", f"✅ Order {order_id} updated!")
                else:
                    messagebox.showwarning("Warning", "No changes were made.")
                win.destroy()
            except ValueError:
                messagebox.showerror("Error", "❌ Amount must be a number!")
            except Exception as e:
                messagebox.showerror("Error", f"❌ {e}")

        btn_frame = tk.Frame(form, bg=COLORS["bg_dark"])
        btn_frame.grid(row=len(editable), column=0, columnspan=2, pady=20)
        tk.Button(btn_frame, text="💾 Save Changes", command=save,
                  font=("Segoe UI", 12, "bold"), bg=COLORS["accent_purple"],
                  fg="white", relief="flat", width=18, pady=8,
                  cursor="hand2").pack(side="left", padx=6)
        tk.Button(btn_frame, text="✖ Cancel", command=win.destroy,
                  font=("Segoe UI", 12, "bold"), bg=COLORS["accent_red"],
                  fg="white", relief="flat", width=12, pady=8,
                  cursor="hand2").pack(side="left", padx=6)

    def delete_order(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Delete", "Select an order to delete!")
            return

        item = selected[0]
        values = self.tree.item(item)["values"]
        order_id = values[0]
        mongo_id = self.id_map.get(item)
        if not mongo_id:
            messagebox.showerror("Error", "Cannot find document ID!")
            return

        choice = self._ask_delete_choice(order_id)
        if choice is None:
            return

        try:
            if choice == "soft":
                crud.soft_delete_order(mongo_id, by_mongo_id=True)
                messagebox.showinfo("Deleted", f"🗑️ Order {order_id} soft-deleted")
            else:  # "hard"
                crud.hard_delete_order(mongo_id, by_mongo_id=True)
                messagebox.showinfo("Deleted", f"❌ Order {order_id} permanently deleted")

            self.tree.delete(item)
            self.id_map.pop(item, None)

            self.stat_showing.config(text=f"{len(self.tree.get_children()):,}")
            self.stat_total.config(
                text=f"{orders_col.count_documents({'deleted_at': None}):,}"
            )
        except Exception as e:
            messagebox.showerror("Error", f"❌ {e}")

    def _ask_delete_choice(self, order_id):
        """Modal dialog returning 'soft', 'hard', or None."""
        dlg = tk.Toplevel(self.root)
        dlg.title("Delete Order")
        dlg.configure(bg=COLORS["bg_dark"])
        dlg.resizable(False, False)
        dlg.transient(self.root)

        result = {"choice": None}

        tk.Label(dlg, text=f"Delete order {order_id}?",
                font=("Segoe UI", 12, "bold"),
                bg=COLORS["bg_dark"], fg=COLORS["text_white"]
                ).pack(padx=30, pady=(20, 5))
        tk.Label(dlg,
                text="• Soft delete keeps the record but hides it.\n"
                    "• Hard delete removes it permanently.",
                font=("Segoe UI", 10), justify="left",
                bg=COLORS["bg_dark"], fg=COLORS["text_gray"]
                ).pack(padx=30, pady=5)

        btns = tk.Frame(dlg, bg=COLORS["bg_dark"])
        btns.pack(padx=30, pady=15)

        def pick(c):
            result["choice"] = c
            dlg.destroy()

        tk.Button(btns, text="🗑️ Soft Delete", command=lambda: pick("soft"),
                font=("Segoe UI", 10, "bold"), bg=COLORS["accent_orange"],
                fg="white", relief="flat", width=14, pady=6,
                cursor="hand2").pack(side="left", padx=4)
        tk.Button(btns, text="❌ Hard Delete", command=lambda: pick("hard"),
                font=("Segoe UI", 10, "bold"), bg=COLORS["accent_red"],
                fg="white", relief="flat", width=14, pady=6,
                cursor="hand2").pack(side="left", padx=4)
        tk.Button(btns, text="Cancel", command=dlg.destroy,
                font=("Segoe UI", 10), bg=COLORS["bg_card"],
                fg=COLORS["text_white"], relief="flat", width=10, pady=6,
                cursor="hand2").pack(side="left", padx=4)

        # --- Make the window visible BEFORE grabbing ---
        dlg.update_idletasks()                       # compute requested size
        # Center it over the main window
        w = dlg.winfo_reqwidth()
        h = dlg.winfo_reqheight()
        x = self.root.winfo_rootx() + (self.root.winfo_width()  - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dlg.geometry(f"{w}x{h}+{x}+{y}")

        dlg.wait_visibility()                        # <-- key line
        dlg.grab_set()                               # now safe
        dlg.focus_set()

        self.root.wait_window(dlg)
        return result["choice"]
    
    def open_relationships(self):
        try:
            from relationships import RelationshipsApp
            win = tk.Toplevel(self.root)
            RelationshipsApp(win)
        except Exception as e:
            messagebox.showerror("Error", f"Could not open Schema window:\n{e}")

    # ─────────────────────────────────────────────
    # MongoDB Query Console
    # ─────────────────────────────────────────────
    def open_query_console(self):
        import subprocess
        from config import MONGO_URI, DB_NAME

        uri = MONGO_URI
        if not uri.endswith("/"):
            uri += "/"
        db_uri = f"{uri}{DB_NAME}"

        EXAMPLES = {
            "find — shipped orders": 'db.orders.find({"status": "Shipped"}).limit(5)',
            "find — amount > 1000": 'db.orders.find({"total_amount": {"$gt": 1000}}).limit(5)',
            "aggregate — revenue": 'db.orders.aggregate([\n  {"$match": {"deleted_at": null}},\n  {"$group": {"_id": "$status", "total": {"$sum": "$total_amount"}}},\n  {"$sort": {"total": -1}}\n])',
            "count — active orders": 'db.orders.countDocuments({"deleted_at": null})',
            "show collections": 'show collections',
            "distinct — statuses": 'db.orders.distinct("status")',
        }

        win = tk.Toplevel(self.root)
        win.title("MongoDB Query Console (mongosh)")
        win.geometry("1050x750")
        win.configure(bg=COLORS["bg_dark"])
        win.minsize(800, 550)

        # ── Header ──
        hdr = tk.Frame(win, bg=COLORS["bg_card"], height=60)
        hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text="🖥 MongoDB Query Console (mongosh)",
                 font=("Segoe UI", 16, "bold"),
                 bg=COLORS["bg_card"], fg=COLORS["text_white"]
                 ).pack(side="left", padx=20, pady=15)
        tk.Button(hdr, text="✖ Close", command=win.destroy,
                  font=("Segoe UI", 10), bg=COLORS["accent_red"], fg="white",
                  relief="flat", cursor="hand2").pack(side="right", padx=20, pady=15)
        tk.Frame(win, bg=COLORS["accent_cyan"], height=2).pack(fill="x")

        # ── Controls row ──
        ctl = tk.Frame(win, bg=COLORS["bg_dark"], pady=10)
        ctl.pack(fill="x", padx=20)

        tk.Label(ctl, text="Examples:", bg=COLORS["bg_dark"],
                 fg=COLORS["text_gray"], font=("Segoe UI", 10, "bold")
                 ).pack(side="left", padx=(0, 5))
        ex_var = tk.StringVar(value="Select...")
        ex_combo = ttk.Combobox(ctl, textvariable=ex_var,
                                values=list(EXAMPLES), width=40,
                                state="readonly", style="Custom.TCombobox")
        ex_combo.pack(side="left")

        # ── Query input ──
        inp_frame = tk.Frame(win, bg=COLORS["bg_dark"])
        inp_frame.pack(fill="x", padx=20, pady=(5, 0))
        tk.Label(inp_frame, text="📝 MongoDB Shell Query:",
                 font=("Segoe UI", 10, "bold"),
                 bg=COLORS["bg_dark"], fg=COLORS["accent_cyan"]
                 ).pack(anchor="w")

        q_border = tk.Frame(inp_frame, bg=COLORS["border"], padx=1, pady=1)
        q_border.pack(fill="x", pady=5)
        query_input = tk.Text(
            q_border, font=("Courier New", 11),
            bg=COLORS["code_bg"], fg=COLORS["accent_green"],
            insertbackground=COLORS["text_white"],
            height=6, wrap="word", relief="flat", borderwidth=5,
            selectbackground=COLORS["highlight"],
            selectforeground=COLORS["text_white"],
        )
        query_input.insert("1.0", 'db.orders.find().limit(5)')
        query_input.pack(fill="x")

        # ── Action buttons ──
        btn_frame = tk.Frame(win, bg=COLORS["bg_dark"])
        btn_frame.pack(fill="x", padx=20, pady=8)

        # ── Results area ──
        res_frame = tk.Frame(win, bg=COLORS["bg_dark"])
        res_frame.pack(fill="both", expand=True, padx=20, pady=(0, 10))

        res_label = tk.Label(res_frame, text="📊 Results:",
                             font=("Segoe UI", 10, "bold"),
                             bg=COLORS["bg_dark"], fg=COLORS["accent_orange"])
        res_label.pack(anchor="w")

        r_border = tk.Frame(res_frame, bg=COLORS["border"], padx=1, pady=1)
        r_border.pack(fill="both", expand=True, pady=5)

        results_out = tk.Text(
            r_border, font=("Courier New", 10),
            bg=COLORS["code_bg"], fg=COLORS["text_white"],
            wrap="word", relief="flat", borderwidth=5,
            state="disabled",
            selectbackground=COLORS["highlight"],
            selectforeground=COLORS["text_white"],
        )
        r_sb = ttk.Scrollbar(r_border, orient="vertical",
                             command=results_out.yview,
                             style="Custom.Vertical.TScrollbar")
        results_out.configure(yscrollcommand=r_sb.set)
        r_sb.pack(side="right", fill="y")
        results_out.pack(fill="both", expand=True)

        # ── Helpers ──
        def _set_results(text, color=COLORS["text_white"]):
            results_out.config(state="normal")
            results_out.delete("1.0", "end")
            results_out.config(fg=color)
            results_out.insert("1.0", text)
            results_out.config(state="disabled")

        def _on_example(_e):
            name = ex_var.get()
            if name in EXAMPLES:
                query_input.delete("1.0", "end")
                query_input.insert("1.0", EXAMPLES[name])
        ex_combo.bind("<<ComboboxSelected>>", _on_example)

        def run_query():
            raw = query_input.get("1.0", "end").strip()
            if not raw:
                _set_results("⚠️ Please enter a query.", COLORS["accent_orange"])
                return

            _set_results("⏳ Running query via mongosh...", COLORS["text_gray"])
            win.update_idletasks()

            def worker():
                try:
                    t0 = time.perf_counter()
                    cmd = ["mongosh", db_uri, "--quiet", "--eval", raw]
                    res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
                    elapsed = time.perf_counter() - t0

                    def ui_update():
                        if res.returncode == 0:
                            _set_results(res.stdout.strip() or "Success (no output)", COLORS["accent_green"])
                            res_label.config(text=f"📊 Results: ({elapsed:.3f}s)")
                        else:
                            _set_results(f"❌ mongosh Error:\n{res.stderr.strip() or res.stdout.strip()}", COLORS["accent_red"])
                            res_label.config(text="📊 Results: ❌ Error")
                            
                    win.after(0, ui_update)
                except subprocess.TimeoutExpired:
                    win.after(0, lambda: _set_results("❌ Query timed out after 15 seconds.", COLORS["accent_red"]))
                    win.after(0, lambda: res_label.config(text="📊 Results: ❌ Timeout"))
                except FileNotFoundError:
                    win.after(0, lambda: _set_results("❌ mongosh not found! Please install the MongoDB shell.", COLORS["accent_red"]))
                    win.after(0, lambda: res_label.config(text="📊 Results: ❌ Error"))
                except Exception as e:
                    win.after(0, lambda: _set_results(f"❌ Unexpected Error:\n{e}", COLORS["accent_red"]))
                    win.after(0, lambda: res_label.config(text="📊 Results: ❌ Error"))

            import threading
            threading.Thread(target=worker, daemon=True).start()

        def clear_all():
            query_input.delete("1.0", "end")
            _set_results("")
            res_label.config(text="📊 Results:")

        for txt, cmd, clr in [
            ("▶ Run Query", run_query, COLORS["accent_green"]),
            ("🧹 Clear",    clear_all, COLORS["accent_orange"]),
        ]:
            tk.Button(btn_frame, text=txt, command=cmd,
                      font=("Segoe UI", 11, "bold"), bg=clr, fg="white",
                      relief="flat", width=14, pady=6, cursor="hand2",
                      activebackground=clr).pack(side="left", padx=6)

        tk.Label(btn_frame,
                 text="💡 Uses standard MongoDB shell syntax (db.collection.find) · Ctrl+Enter to run",
                 font=("Segoe UI", 9),
                 bg=COLORS["bg_dark"], fg=COLORS["text_dim"]
                 ).pack(side="right")

        query_input.bind("<Control-Return>", lambda _e: (run_query(), "break")[-1])
    def run_aggregations(self):
        win = tk.Toplevel(self.root)
        win.title("Analytics Dashboard")
        win.geometry("1100x700")
        win.configure(bg=COLORS["bg_dark"])

        hdr = tk.Frame(win, bg=COLORS["bg_card"], height=60)
        hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text="◈ Analytics Dashboard",
                 font=("Segoe UI", 16, "bold"),
                 bg=COLORS["bg_card"], fg=COLORS["text_white"]
                 ).pack(side="left", padx=20, pady=15)
        tk.Button(hdr, text="✖ Close", command=win.destroy,
                  font=("Segoe UI", 10), bg=COLORS["accent_red"], fg="white",
                  relief="flat", cursor="hand2").pack(side="right", padx=20, pady=15)
        tk.Frame(win, bg=COLORS["accent_pink"], height=2).pack(fill="x")

        notebook = ttk.Notebook(win, style="Custom.TNotebook")
        notebook.pack(fill="both", expand=True, padx=15, pady=15)

        # Each tab = (label, color, builder, pipeline_fn, kwargs, columns, row_fn)
        tabs_spec = [
            self._spec_revenue_by_status(),
            self._spec_top_cities(),
            self._spec_monthly_sales(),
            self._spec_top_promotions(),
            self._spec_b2b_vs_b2c(),
        ]

        for spec in tabs_spec:
            self._build_analytics_tab(notebook, spec)

        self.status["text"].config(text="Analytics loaded")

    def _build_analytics_tab(self, notebook, spec):
        tab = tk.Frame(notebook, bg=COLORS["bg_dark"])
        notebook.add(tab, text=spec["tab_label"])

        make_section_header(tab, spec["title"], spec["subtitle"], spec["color"])

        tree = make_table(tab, spec["columns"],
                          widths=spec.get("widths"),
                          height=spec.get("height", 12))

        try:
            results = list(orders_col.aggregate(spec["pipeline"]))
            for i, doc in enumerate(results):
                tag = "even" if i % 2 == 0 else "odd"
                tree.insert("", "end",
                            values=spec["row_fn"](doc, i + 1),
                            tags=(tag,))
            # Optional extra rendering (e.g., B2B cards)
            if spec.get("after_render"):
                spec["after_render"](tab, results)
        except Exception as e:
            tk.Label(tab, text=f"❌ Error: {e}", fg="red",
                     bg=COLORS["bg_dark"]).pack()

    # ── Tab specs ──
    @staticmethod
    def _spec_revenue_by_status():
        return {
            "tab_label": "  💰 Revenue by Status  ",
            "title":     "Revenue Analysis by Order Status",
            "subtitle":  "Excluding cancelled orders",
            "color":     COLORS["accent_green"],
            "columns":   ("Status", "Total Revenue", "Avg Order",
                          "Orders", "Max", "Min"),
            "pipeline":  pipelines.revenue_by_status(),
            "row_fn": lambda d, _i: (
                d["status"],
                f"₹{d['total_revenue']:,.2f}",
                f"₹{d['avg_order_value']:,.2f}",
                f"{d['order_count']:,}",
                f"₹{d['max_order']:,.2f}",
                f"₹{d['min_order']:,.2f}",
            ),
        }

    @staticmethod
    def _spec_top_cities():
        return {
            "tab_label": "  🏙️ Top Cities  ",
            "title":     "Top 10 Cities by Order Volume",
            "subtitle":  "Ranked by number of orders",
            "color":     COLORS["accent_blue"],
            "columns":   ("Rank", "City", "Orders", "Revenue", "Avg Order"),
            "pipeline":  pipelines.top_cities(limit=10),
            "row_fn": lambda d, i: (
                f"#{i}",
                d["city"],
                f"{d['total_orders']:,}",
                f"₹{d['total_revenue']:,.2f}",
                f"₹{d['avg_order_value']:,.2f}",
            ),
        }

    @staticmethod
    def _spec_monthly_sales():
        months = {1: "January", 2: "February", 3: "March", 4: "April",
                  5: "May", 6: "June", 7: "July", 8: "August",
                  9: "September", 10: "October", 11: "November", 12: "December"}
        return {
            "tab_label": "  📅 Monthly Sales  ",
            "title":     "Monthly Revenue Trend",
            "subtitle":  "Revenue and order count by month",
            "color":     COLORS["accent_orange"],
            "columns":   ("Year", "Month", "Revenue", "Orders", "Avg Order"),
            "pipeline":  pipelines.monthly_sales(),
            "row_fn": lambda d, _i: (
                d.get("year", "N/A"),
                months.get(d.get("month", 0), "N/A"),
                f"₹{d['monthly_revenue']:,.2f}",
                f"{d['order_count']:,}",
                f"₹{d['avg_order_value']:,.2f}",
            ),
        }

    @staticmethod
    def _spec_top_promotions():
        return {
            "tab_label": "  🏷️ Promotions  ",
            "title":     "Top 10 Most Used Promotions",
            "subtitle":  "Ranked by usage frequency",
            "color":     COLORS["accent_purple"],
            "columns":   ("Rank", "Promotion", "Times Used", "Revenue"),
            "pipeline":  pipelines.top_promotions(limit=10),
            "row_fn": lambda d, i: (
                f"#{i}",
                (d["promotion"][:45] + "...")
                if len(d["promotion"]) > 45 else d["promotion"],
                f"{d['times_used']:,}",
                f"₹{d['total_revenue']:,.2f}",
            ),
        }

    def _spec_b2b_vs_b2c(self):
        def after_render(tab, results):
            # Summary cards under the table
            cards = tk.Frame(tab, bg=COLORS["bg_dark"])
            cards.pack(pady=20, fill="x", padx=30)
            total_orders = sum(d["total_orders"] for d in results) or 1
            for d in results:
                ctype = d["customer_type"]
                icon  = "🏢" if d.get("is_b2b") else "🛒"
                color = (COLORS["accent_orange"] if d.get("is_b2b")
                         else COLORS["accent_green"])
                pct   = (d["total_orders"] / total_orders) * 100

                card = tk.Frame(cards, bg=COLORS["bg_card"],
                                padx=30, pady=20,
                                highlightbackground=color, highlightthickness=2)
                card.pack(side="left", expand=True, fill="x", padx=10)

                tk.Label(card, text=f"{icon} {ctype}",
                         font=("Segoe UI", 18, "bold"),
                         bg=COLORS["bg_card"], fg=color).pack(pady=(0, 5))
                tk.Label(card,
                         text=f"{d['total_orders']:,} orders ({pct:.1f}%)",
                         font=("Segoe UI", 12),
                         bg=COLORS["bg_card"], fg=COLORS["text_white"]).pack()
                tk.Label(card, text=f"Revenue: ₹{d['total_revenue']:,.2f}",
                         font=("Segoe UI", 11),
                         bg=COLORS["bg_card"], fg=COLORS["text_gray"]).pack()
                tk.Label(card, text=f"Avg: ₹{d['avg_order_value']:,.2f}",
                         font=("Segoe UI", 11),
                         bg=COLORS["bg_card"], fg=COLORS["text_dim"]).pack()

        return {
            "tab_label":    "  🏢 B2B vs B2C  ",
            "title":        "B2B vs B2C Performance",
            "subtitle":     "Business vs Consumer comparison",
            "color":        COLORS["accent_cyan"],
            "columns":      ("Type", "Orders", "Revenue", "Avg Order",
                             "Max Order", "Min Order"),
            "pipeline":     pipelines.b2b_vs_b2c(),
            "height":       4,
            "row_fn": lambda d, _i: (
                ("🏢 B2B (Business)" if d.get("is_b2b")
                 else "🛒 B2C (Consumer)"),
                f"{d['total_orders']:,}",
                f"₹{d['total_revenue']:,.2f}",
                f"₹{d['avg_order_value']:,.2f}",
                f"₹{d['max_order']:,.2f}",
                f"₹{d['min_order']:,.2f}",
            ),
            "after_render": after_render,
        }

if __name__ == "__main__":
    root = tk.Tk()
    AmazonSalesApp(root)
    root.mainloop()
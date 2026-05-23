import tkinter as tk
from tkinter import ttk

from db_connection import (
    orders_col, products_col, categories_col,
    locations_col, order_items_col,
)
from config import APP_VERSION
from ui.theme import COLORS, apply_styles
from ui.widgets import (
    make_section_header,
    make_info_card,
    make_table,
    make_code_block,
    make_status_bar,
)


SAMPLE_LIMIT = 50          # how many sample rows each tab shows
LOOKUP_LIMIT = 50          # rows for $lookup demos
TOP_LOCATIONS_LIMIT = 20   # tab 3 ranking


class RelationshipsApp:
    def __init__(self, root):
        self.root = root
        self.root.title("MongoDB Relationships — Big Data Project")
        self.root.geometry("1200x750")
        self.root.configure(bg=COLORS["bg_dark"])
        self.root.minsize(1100, 650)

        # Shared theme (purple selected tabs to match the original look)
        apply_styles(self.root, tab_selected_color=COLORS["accent_purple"])

        self._build_chrome()

        # Show window first, then load data so the UI feels responsive
        self.root.update()
        self.root.after(200, self.load_all_tabs)

    def _build_chrome(self):
        # Header
        header = tk.Frame(self.root, bg=COLORS["bg_card"], height=65)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(header, text="◆", font=("Segoe UI", 22),
                 bg=COLORS["bg_card"], fg=COLORS["accent_purple"]
                 ).pack(side="left", padx=(20, 5))
        tk.Label(header, text="MongoDB Relationships",
                 font=("Segoe UI", 18, "bold"),
                 bg=COLORS["bg_card"], fg=COLORS["text_white"]
                 ).pack(side="left")
        tk.Label(header, text="4 Relationships · 5 Collections",
                 font=("Segoe UI", 12),
                 bg=COLORS["bg_card"], fg=COLORS["text_dim"]
                 ).pack(side="left", padx=15)

        tk.Frame(self.root, bg=COLORS["accent_purple"], height=2).pack(fill="x")

        # Loading label (replaced by the notebook once data is ready)
        self.loading_label = tk.Label(
            self.root, text="⏳ Loading data from MongoDB...",
            font=("Segoe UI", 14),
            bg=COLORS["bg_dark"], fg=COLORS["accent_orange"],
        )
        self.loading_label.pack(pady=20)

        # Notebook
        self.notebook = ttk.Notebook(self.root, style="Custom.TNotebook")
        self.notebook.pack(fill="both", expand=True, padx=15, pady=(0, 10))

        # Status bar
        self.status = make_status_bar(
            self.root,
            version_text=f"v{APP_VERSION}  |  Relationships Demo",
        )
        self.status["text"].config(text="● Loading...")
        self.status["dot"].config(fg=COLORS["accent_orange"])
        
    def load_all_tabs(self):
        steps = [
            ("One-to-One",         self._build_tab_one_to_one),
            ("Category→Products",  self._build_tab_category_products),
            ("Location→Orders",    self._build_tab_location_orders),
            ("Many-to-Many",       self._build_tab_many_to_many),
            ("$lookup JOINs",      self._build_tab_lookups),
            ("Summary",            self._build_tab_summary),
        ]

        def step(i):
            if i >= len(steps):
                self.loading_label.config(
                    text="✅ All data loaded!",
                    fg=COLORS["accent_green"],
                )
                self.status["text"].config(text="● Connected — All data loaded")
                self.status["dot"].config(fg=COLORS["accent_green"])
                return

            name, fn = steps[i]
            try:
                fn()
            except Exception as e:
                print(f"❌ Tab '{name}' failed: {e}")
                import traceback; traceback.print_exc()
            self.loading_label.config(
                text=f"⏳ Loading... ({i + 1}/{len(steps)})"
            )
            self.root.after(50, lambda: step(i + 1))

        step(0)

    @staticmethod
    def _insert_rows(tree, rows):
        for i, values in enumerate(rows):
            tag = "even" if i % 2 == 0 else "odd"
            tree.insert("", "end", values=values, tags=(tag,))

    def _build_tab_one_to_one(self):
        tab = tk.Frame(self.notebook, bg=COLORS["bg_dark"])
        self.notebook.add(tab, text="  🔗 One-to-One  ")

        make_section_header(
            tab,
            "Relationship 1: One-to-One (Embedded Sub-Document)",
            "Order → Shipping Address | The address is embedded directly inside the order",
            COLORS["accent_green"],
        )

        # Stat cards
        cards = tk.Frame(tab, bg=COLORS["bg_dark"])
        cards.pack(fill="x", padx=20, pady=10)

        make_info_card(cards, "Orders with Shipping",
                       f"{orders_col.count_documents({'shipping': {'$exists': True}}):,}",
                       COLORS["accent_green"])
        make_info_card(cards, "Mumbai Orders",
                       f"{orders_col.count_documents({'shipping.city': 'MUMBAI'}):,}",
                       COLORS["accent_blue"])
        make_info_card(cards, "Delhi Orders",
                       f"{orders_col.count_documents({'shipping.city': 'DELHI'}):,}",
                       COLORS["accent_orange"])

        # Table
        cols = ("Order ID", "Status", "Amount", "City", "State", "Postal Code", "Country")
        widths = [180, 150, 100, 120, 130, 100, 80]
        tree = make_table(tab, cols, widths, height=7)

        rows = []
        for o in orders_col.find(
            {"shipping": {"$exists": True}},
            {"order_id": 1, "status": 1, "total_amount": 1, "shipping": 1, "_id": 0},
        ).limit(SAMPLE_LIMIT):
            s = o.get("shipping", {})
            rows.append((
                o.get("order_id", ""), o.get("status", ""),
                f"₹{o.get('total_amount', 0):,.2f}",
                s.get("city", ""), s.get("state", ""),
                s.get("postal_code", ""), s.get("country", ""),
            ))
        self._insert_rows(tree, rows)

        make_code_block(tab, '''{
    "order_id": "405-8078784-5731545",
    "status": "Shipped",
    "shipping": {                    ← One-to-One (embedded)
        "city": "MUMBAI",
        "state": "MAHARASHTRA",
        "postal_code": 400081
    }
}''')

    def _build_tab_category_products(self):
        tab = tk.Frame(self.notebook, bg=COLORS["bg_dark"])
        self.notebook.add(tab, text="  📁 Category → Products  ")

        make_section_header(
            tab,
            "Relationship 2: One-to-Many (Reference)",
            "Category → Products | One category has many products via category_id",
            COLORS["accent_blue"],
        )

        # Split view (left: categories, right: products)
        body = tk.Frame(tab, bg=COLORS["bg_dark"])
        body.pack(fill="both", expand=True)

        left = tk.Frame(body, bg=COLORS["bg_dark"])
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(body, bg=COLORS["bg_dark"])
        right.pack(side="right", fill="both", expand=True)

        # ── Left: categories ──
        tk.Label(left, text="📁 Categories (with product count)",
                 font=("Segoe UI", 11, "bold"),
                 bg=COLORS["bg_dark"], fg=COLORS["accent_orange"]
                 ).pack(padx=20, anchor="w", pady=(10, 0))

        tree_cat = make_table(left, ("Category", "Description", "Products"),
                              [120, 180, 100], height=8)

        # Single aggregation with $lookup is faster than N count_documents calls
        cat_pipeline = [
            {"$lookup": {
                "from": "products",
                "localField": "_id",
                "foreignField": "category_id",
                "as": "products",
            }},
            {"$project": {
                "name": 1,
                "description": 1,
                "product_count": {"$size": "$products"},
            }},
            {"$sort": {"product_count": -1}},
        ]
        rows = [
            (c["name"], c.get("description", ""), f"{c['product_count']:,}")
            for c in categories_col.aggregate(cat_pipeline)
        ]
        self._insert_rows(tree_cat, rows)

        # ── Right: products ──
        tk.Label(right, text="🛍️ Products (Sample)",
                 font=("Segoe UI", 11, "bold"),
                 bg=COLORS["bg_dark"], fg=COLORS["accent_cyan"]
                 ).pack(padx=20, anchor="w", pady=(10, 0))

        tree_prod = make_table(right, ("SKU", "Style", "Category", "Size"),
                               [160, 100, 100, 60], height=8)

        rows = [
            (p.get("sku", ""), p.get("style", ""),
             p.get("category_name", ""), p.get("size", ""))
            for p in products_col.find(
                {}, {"sku": 1, "style": 1, "category_name": 1, "size": 1, "_id": 0},
            ).limit(SAMPLE_LIMIT)
        ]
        self._insert_rows(tree_prod, rows)

        make_code_block(tab, '''// categories: { "_id": ObjectId("..."), "name": "Set" }
// products:   { "sku": "SET389", "category_id": ObjectId("...") ← Reference }''')

    def _build_tab_location_orders(self):
        tab = tk.Frame(self.notebook, bg=COLORS["bg_dark"])
        self.notebook.add(tab, text="  📍 Location → Orders  ")

        make_section_header(
            tab,
            "Relationship 3: One-to-Many (Reference)",
            "Location → Orders | One location has many orders via location_id",
            COLORS["accent_cyan"],
        )

        # Stat cards
        cards = tk.Frame(tab, bg=COLORS["bg_dark"])
        cards.pack(fill="x", padx=20, pady=10)

        make_info_card(cards, "Total Locations",
                       f"{locations_col.count_documents({}):,}",
                       COLORS["accent_cyan"])
        make_info_card(cards, "Total Orders",
                       f"{orders_col.count_documents({}):,}",
                       COLORS["accent_blue"])
        make_info_card(cards, "Unique States",
                       f"{len(locations_col.distinct('state')):,}",
                       COLORS["accent_orange"])

        # Top locations
        tk.Label(tab, text=f"📍 Top {TOP_LOCATIONS_LIMIT} Locations by Order Count",
                 font=("Segoe UI", 11, "bold"),
                 bg=COLORS["bg_dark"], fg=COLORS["accent_green"]
                 ).pack(padx=20, anchor="w", pady=(10, 0))

        tree = make_table(tab, ("Rank", "City", "State", "Order Count"),
                          [60, 180, 180, 120], height=10)

        # Aggregate on orders.shipping (fast, no $lookup needed)
        pipeline = [
            {"$group": {
                "_id": {"city": "$shipping.city", "state": "$shipping.state"},
                "order_count": {"$sum": 1},
            }},
            {"$sort": {"order_count": -1}},
            {"$limit": TOP_LOCATIONS_LIMIT},
        ]
        rows = [
            (f"#{i}", doc["_id"].get("city", ""),
             doc["_id"].get("state", ""), f"{doc['order_count']:,}")
            for i, doc in enumerate(orders_col.aggregate(pipeline), 1)
        ]
        self._insert_rows(tree, rows)

        make_code_block(tab, '''// locations: { "_id": ObjectId("..."), "city": "MUMBAI", "state": "MAHARASHTRA" }
// orders:    { "order_id": "405-xxx", "location_id": ObjectId("...") ← Reference }''')

    def _build_tab_many_to_many(self):
        tab = tk.Frame(self.notebook, bg=COLORS["bg_dark"])
        self.notebook.add(tab, text="  🔄 Many-to-Many  ")

        make_section_header(
            tab,
            "Relationship 4: Many-to-Many (Junction Collection)",
            "Orders ↔ Products | Connected through order_items junction table",
            COLORS["accent_pink"],
        )

        # Stats — use $group instead of distinct() for speed on big collections
        stats = next(order_items_col.aggregate([
            {"$group": {
                "_id": None,
                "total_items":     {"$sum": 1},
                "unique_orders":   {"$addToSet": "$order_id"},
                "unique_products": {"$addToSet": "$product_id"},
            }},
            {"$project": {
                "total_items": 1,
                "unique_orders":   {"$size": "$unique_orders"},
                "unique_products": {"$size": "$unique_products"},
            }},
        ]), {"total_items": 0, "unique_orders": 0, "unique_products": 0})

        cards = tk.Frame(tab, bg=COLORS["bg_dark"])
        cards.pack(fill="x", padx=20, pady=10)
        make_info_card(cards, "Total Order Items",
                       f"{stats['total_items']:,}", COLORS["accent_pink"])
        make_info_card(cards, "Unique Orders",
                       f"{stats['unique_orders']:,}", COLORS["accent_blue"])
        make_info_card(cards, "Unique Products",
                       f"{stats['unique_products']:,}", COLORS["accent_green"])

        # Sample
        tk.Label(tab, text="🔗 Order Items — Junction Table (Sample)",
                 font=("Segoe UI", 11, "bold"),
                 bg=COLORS["bg_dark"], fg=COLORS["accent_orange"]
                 ).pack(padx=20, anchor="w", pady=(10, 0))

        tree = make_table(tab, ("Order ID", "SKU", "Qty", "Amount"),
                          [200, 200, 80, 120], height=10)

        rows = [
            (i.get("order_id", ""), i.get("sku", ""),
             i.get("qty", 0), f"₹{i.get('amount', 0):,.2f}")
            for i in order_items_col.find(
                {}, {"order_id": 1, "sku": 1, "qty": 1, "amount": 1, "_id": 0},
            ).limit(SAMPLE_LIMIT)
        ]
        self._insert_rows(tree, rows)

        make_code_block(tab, '''// order_items (JUNCTION TABLE)
{
    "order_id": "405-xxx",          ← Reference to orders
    "product_id": ObjectId("..."),  ← Reference to products
    "sku": "SET389-KR-NP-S",
    "qty": 1, "amount": 647.62
}''')

    def _build_tab_lookups(self):
        tab = tk.Frame(self.notebook, bg=COLORS["bg_dark"])
        self.notebook.add(tab, text="  🔍 $lookup JOINs  ")

        make_section_header(
            tab,
            "Bonus: $lookup (JOIN) Queries",
            "Cross-collection queries using aggregation $lookup",
            COLORS["accent_orange"],
        )

        sub = ttk.Notebook(tab, style="Custom.TNotebook")
        sub.pack(fill="both", expand=True, padx=15, pady=10)

        self._build_lookup_products_categories(sub)
        self._build_lookup_items_products(sub)
        self._build_lookup_orders_locations(sub)

    def _build_lookup_products_categories(self, parent):
        sub = tk.Frame(parent, bg=COLORS["bg_dark"])
        parent.add(sub, text="  Products + Categories  ")

        tree = make_table(sub,
            ("SKU", "Style", "Size", "Category", "Description"),
            [160, 100, 60, 100, 250], height=12)

        # ✅ $limit BEFORE $lookup so we don't join the entire products collection
        results = products_col.aggregate([
            {"$limit": LOOKUP_LIMIT},
            {"$lookup": {
                "from": "categories",
                "localField": "category_id",
                "foreignField": "_id",
                "as": "cat",
            }},
            {"$unwind": {"path": "$cat", "preserveNullAndEmptyArrays": True}},
            {"$project": {
                "sku": 1, "style": 1, "size": 1,
                "category":    "$cat.name",
                "description": "$cat.description",
                "_id": 0,
            }},
        ])
        rows = [
            (r.get("sku", ""), r.get("style", ""), r.get("size", ""),
             r.get("category", "N/A"), r.get("description", "N/A"))
            for r in results
        ]
        self._insert_rows(tree, rows)

    def _build_lookup_items_products(self, parent):
        sub = tk.Frame(parent, bg=COLORS["bg_dark"])
        parent.add(sub, text="  Order Items + Products  ")

        tree = make_table(sub,
            ("Order ID", "SKU", "Style", "Category", "Qty", "Amount"),
            [180, 160, 100, 100, 60, 100], height=12)

        results = order_items_col.aggregate([
            {"$limit": LOOKUP_LIMIT},
            {"$lookup": {
                "from": "products",
                "localField": "product_id",
                "foreignField": "_id",
                "as": "product",
            }},
            {"$unwind": {"path": "$product", "preserveNullAndEmptyArrays": True}},
            {"$project": {
                "order_id": 1, "qty": 1, "amount": 1,
                "sku":      "$product.sku",
                "style":    "$product.style",
                "category": "$product.category_name",
                "_id": 0,
            }},
        ])
        rows = [
            (r.get("order_id", ""), r.get("sku", "N/A"),
             r.get("style", "N/A"), r.get("category", "N/A"),
             r.get("qty", 0), f"₹{r.get('amount', 0):,.2f}")
            for r in results
        ]
        self._insert_rows(tree, rows)

    def _build_lookup_orders_locations(self, parent):
        sub = tk.Frame(parent, bg=COLORS["bg_dark"])
        parent.add(sub, text="  Orders + Locations  ")

        tree = make_table(sub,
            ("Order ID", "Amount", "Status", "City", "State"),
            [180, 100, 150, 130, 150], height=12)

        results = orders_col.aggregate([
            {"$match": {"deleted_at": None}},
            {"$limit": LOOKUP_LIMIT},
            {"$lookup": {
                "from": "locations",
                "localField": "location_id",
                "foreignField": "_id",
                "as": "loc",
            }},
            {"$unwind": {"path": "$loc", "preserveNullAndEmptyArrays": True}},
            {"$project": {
                "order_id": 1, "total_amount": 1, "status": 1,
                "city":  "$loc.city",
                "state": "$loc.state",
                "_id": 0,
            }},
        ])
        rows = [
            (r.get("order_id", ""), f"₹{r.get('total_amount', 0):,.2f}",
             r.get("status", ""), r.get("city", "N/A"), r.get("state", "N/A"))
            for r in results
        ]
        self._insert_rows(tree, rows)

    def _build_tab_summary(self):
        tab = tk.Frame(self.notebook, bg=COLORS["bg_dark"])
        self.notebook.add(tab, text="  📋 Summary  ")
        canvas = tk.Canvas(tab, bg=COLORS["bg_dark"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(
            tab, orient="vertical", command=canvas.yview,
            style="Custom.Vertical.TScrollbar",
        )
        body = tk.Frame(canvas, bg=COLORS["bg_dark"])

        body.bind("<Configure>",
                  lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=body, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        # ✅ Scoped mousewheel — only when cursor is over this canvas
        def _wheel(e):     canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        def _wheel_up(_e): canvas.yview_scroll(-1, "units")
        def _wheel_dn(_e): canvas.yview_scroll(1, "units")

        canvas.bind("<Enter>", lambda _e: (
            canvas.bind_all("<MouseWheel>", _wheel),
            canvas.bind_all("<Button-4>", _wheel_up),
            canvas.bind_all("<Button-5>", _wheel_dn),
        ))
        canvas.bind("<Leave>", lambda _e: (
            canvas.unbind_all("<MouseWheel>"),
            canvas.unbind_all("<Button-4>"),
            canvas.unbind_all("<Button-5>"),
        ))

        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        # ── Title ──
        make_section_header(
            body,
            "Relationship Summary",
            "Overview of all collections and relationships",
            COLORS["accent_purple"],
            title_size=16,
        )

        # ── Relationship cards ──
        rels_frame = tk.Frame(body, bg=COLORS["bg_dark"])
        rels_frame.pack(fill="x", padx=20, pady=10)

        relationships = [
            ("One-to-One",   "Embedded",  "Order → Shipping Address",
             COLORS["accent_green"],
             "Shipping address embedded directly inside order document"),
            ("One-to-Many",  "Reference", "Category → Products",
             COLORS["accent_blue"],
             "category_id in products references categories collection"),
            ("One-to-Many",  "Reference", "Location → Orders",
             COLORS["accent_cyan"],
             "location_id in orders references locations collection"),
            ("Many-to-Many", "Junction",  "Orders ↔ Products",
             COLORS["accent_pink"],
             "order_items collection links orders and products"),
        ]
        for rel_type, impl, name, color, desc in relationships:
            self._summary_relationship_card(rels_frame, rel_type, impl, name, color, desc)

        # ── Collection statistics ──
        tk.Label(body, text="📊 Collection Statistics",
                 font=("Segoe UI", 14, "bold"),
                 bg=COLORS["bg_dark"], fg=COLORS["accent_orange"]
                 ).pack(padx=20, anchor="w", pady=(20, 5))

        collections_info = [
            ("orders",      orders_col,
             "Main collection with embedded shipping",
             "order_id, status, total_amount, shipping{}, location_id"),
            ("products",    products_col,
             "References categories via category_id",
             "sku, style, asin, category_id, category_name, size"),
            ("categories",  categories_col,
             "Parent collection for products",
             "name, description"),
            ("locations",   locations_col,
             "Parent collection for orders",
             "city, state, postal_code, country"),
            ("order_items", order_items_col,
             "Junction table (orders ↔ products)",
             "order_id, product_id, sku, qty, amount"),
        ]
        palette = [COLORS["accent_blue"], COLORS["accent_green"],
                   COLORS["accent_orange"], COLORS["accent_cyan"],
                   COLORS["accent_pink"]]
        for i, (name, col, role, fields) in enumerate(collections_info):
            self._summary_collection_card(body, name, col, role, fields, palette[i])

        # ── Diagram ──
        tk.Label(body, text="🗺️ Relationship Diagram",
                 font=("Segoe UI", 14, "bold"),
                 bg=COLORS["bg_dark"], fg=COLORS["accent_orange"]
                 ).pack(padx=20, anchor="w", pady=(20, 5))

        diagram_frame = tk.Frame(
            body, bg=COLORS["code_bg"], padx=20, pady=15,
            highlightbackground=COLORS["border"], highlightthickness=1,
        )
        diagram_frame.pack(fill="x", padx=20, pady=(0, 20))

        diagram = """  categories ──(One-to-Many)──→ products
                                      │
                                 (Many-to-Many)
                                      │
  locations ──(One-to-Many)──→ orders ←── order_items (junction)
                                  │
                             (One-to-One)
                                  │
                             shipping {} (embedded)"""

        text = tk.Text(
            diagram_frame, font=("Courier New", 12),
            bg=COLORS["code_bg"], fg=COLORS["accent_cyan"],
            height=8, wrap="none", relief="flat", borderwidth=0,
        )
        text.insert("1.0", diagram)
        text.config(state="disabled")
        text.pack(fill="x")

        tk.Frame(body, bg=COLORS["bg_dark"], height=30).pack(fill="x")

    @staticmethod
    def _summary_relationship_card(parent, rel_type, impl, name, color, desc):
        card = tk.Frame(
            parent, bg=COLORS["bg_card"], padx=20, pady=12,
            highlightbackground=color, highlightthickness=2,
        )
        card.pack(fill="x", pady=4)

        top = tk.Frame(card, bg=COLORS["bg_card"])
        top.pack(fill="x")

        tk.Label(top, text=f"🔗 {name}", font=("Segoe UI", 12, "bold"),
                 bg=COLORS["bg_card"], fg=COLORS["text_white"]
                 ).pack(side="left")
        tk.Label(top, text=f" {rel_type} ", font=("Segoe UI", 9, "bold"),
                 bg=color, fg="white", padx=8, pady=2
                 ).pack(side="right", padx=(0, 5))
        tk.Label(top, text=f" {impl} ", font=("Segoe UI", 9),
                 bg=COLORS["bg_input"], fg=COLORS["text_gray"],
                 padx=8, pady=2).pack(side="right")

        tk.Label(card, text=desc, font=("Segoe UI", 10),
                 bg=COLORS["bg_card"], fg=COLORS["text_dim"]
                 ).pack(anchor="w", pady=(5, 0))

    @staticmethod
    def _summary_collection_card(parent, name, col, role, fields, color):
        try:
            count = col.count_documents({})
        except Exception:
            count = 0

        card = tk.Frame(
            parent, bg=COLORS["bg_card"], padx=20, pady=12,
            highlightbackground=color, highlightthickness=1,
        )
        card.pack(fill="x", padx=20, pady=3)

        row1 = tk.Frame(card, bg=COLORS["bg_card"])
        row1.pack(fill="x")
        tk.Label(row1, text=f"📦 {name}",
                 font=("Segoe UI", 13, "bold"),
                 bg=COLORS["bg_card"], fg=COLORS["text_white"]
                 ).pack(side="left")
        tk.Label(row1, text=f" {count:,} documents ",
                 font=("Segoe UI", 11, "bold"),
                 bg=color, fg="white", padx=10, pady=2
                 ).pack(side="right")

        tk.Label(card, text=f"Role: {role}",
                 font=("Segoe UI", 10),
                 bg=COLORS["bg_card"], fg=COLORS["text_gray"]
                 ).pack(anchor="w", pady=(5, 0))
        tk.Label(card, text=f"Fields: {fields}",
                 font=("Segoe UI", 10),
                 bg=COLORS["bg_card"], fg=COLORS["text_dim"]
                 ).pack(anchor="w", pady=(2, 0))

if __name__ == "__main__":
    root = tk.Tk()
    RelationshipsApp(root)
    root.mainloop()
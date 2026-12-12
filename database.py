import sqlite3
from pathlib import Path
from datetime import date, timedelta

DB_PATH = Path(__file__).resolve().parent / "passport.db"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db(reset=False):
    db = get_db()
    if reset:
        db.executescript("DROP TABLE IF EXISTS lifecycle_events; DROP TABLE IF EXISTS products;")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        product_code TEXT NOT NULL UNIQUE,
        category TEXT NOT NULL,
        manufacturer TEXT NOT NULL,
        origin TEXT NOT NULL,
        manufacturing_date TEXT NOT NULL,
        materials TEXT DEFAULT '',
        recycled_percent REAL NOT NULL DEFAULT 0,
        carbon_footprint REAL NOT NULL DEFAULT 0,
        warranty TEXT DEFAULT '',
        description TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'Manufactured',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS lifecycle_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        event_type TEXT NOT NULL,
        event_date TEXT NOT NULL,
        location TEXT DEFAULT '',
        notes TEXT DEFAULT '',
        FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
    );
    """)
    db.commit()
    db.close()

def seed_demo_data():
    db = get_db()
    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0]:
        db.close()
        return
    today = date.today()
    sample = [
        ("EcoSip Steel Bottle", "ESP-1001", "Reusable Bottle", "GreenTrail Industries", "India", (today-timedelta(days=260)).isoformat(), "Stainless steel, silicone", 32, 1.8, "2 years", "Reusable insulated bottle designed for long life.", "In Use"),
        ("NovaBook Air 14", "NBA-2042", "Electronics", "NovaTech", "Taiwan", (today-timedelta(days=420)).isoformat(), "Aluminium, glass, lithium-ion battery", 18, 210.0, "1 year", "Lightweight laptop for everyday work.", "Under Repair"),
        ("Everyday Cotton Tee", "ECT-3308", "Clothing", "ThreadKind Apparel", "India", (today-timedelta(days=190)).isoformat(), "Organic cotton, recycled polyester", 45, 4.2, "6 months", "Basic T-shirt made with recycled blend.", "Reused"),
        ("Luma Desk Lamp", "LDL-5003", "Home & Living", "LumaWorks", "Vietnam", (today-timedelta(days=310)).isoformat(), "Aluminium, LED, ABS plastic", 12, 8.6, "2 years", "Repairable LED desk lamp.", "Delivered"),
        ("Pulse Wireless Earbuds", "PWE-7710", "Electronics", "Pulse Audio", "China", (today-timedelta(days=500)).isoformat(), "ABS plastic, copper, lithium-ion", 8, 16.5, "1 year", "Compact wireless earbuds.", "Recycled"),
        ("Loop Travel Mug", "LTM-6124", "Reusable Bottle", "Loop Living", "India", (today-timedelta(days=95)).isoformat(), "Recycled stainless steel, silicone", 60, 1.2, "18 months", "Travel mug made with recycled steel.", "Manufactured"),
    ]
    ids = []
    for item in sample:
        cur = db.execute("""INSERT INTO products
        (name, product_code, category, manufacturer, origin, manufacturing_date, materials,
         recycled_percent, carbon_footprint, warranty, description, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", item)
        ids.append(cur.lastrowid)
    for pid, item in zip(ids, sample):
        name, code, category, manufacturer, origin, mdate, materials, recycled, carbon, warranty, desc, status = item
        events = [
            ("Manufactured", mdate, origin, "Product created and registered by manufacturer"),
            ("Quality Checked", (date.fromisoformat(mdate)+timedelta(days=3)).isoformat(), origin, "Quality inspection completed"),
        ]
        if status in ("In Use", "Under Repair", "Reused", "Delivered", "Recycled"):
            events.append(("Delivered" if status != "Recycled" else "In Use",
                           (date.fromisoformat(mdate)+timedelta(days=20)).isoformat(), "Distribution centre", "Product delivered into the supply chain"))
        if status in ("Under Repair", "Reused", "Recycled", "In Use"):
            events.append(("In Use", (date.fromisoformat(mdate)+timedelta(days=35)).isoformat(), "Customer location", "Product is in customer use"))
        if status in ("Under Repair", "Reused", "Recycled"):
            event_date = (date.fromisoformat(mdate)+timedelta(days=80)).isoformat()
            events.append((status, event_date, "Service / recovery centre", f"Lifecycle status updated to {status}"))
        if status in ("Delivered", "Manufactured"):
            events.append((status, today.isoformat(), origin, "Latest demo status"))
        for event in events:
            db.execute("INSERT INTO lifecycle_events (product_id, event_type, event_date, location, notes) VALUES (?, ?, ?, ?, ?)",
                       (pid, *event))
    db.commit()
    db.close()

import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from config import DB_PATH


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create all tables and indexes. Safe to call multiple times."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = get_connection()
    c = conn.cursor()

    c.executescript("""
        CREATE TABLE IF NOT EXISTS shops (
            shop_id           TEXT PRIMARY KEY,
            shop_name         TEXT NOT NULL,
            owner_name        TEXT,
            phone             TEXT,
            location          TEXT,
            gstin             TEXT,
            tagline           TEXT,
            subscription_tier TEXT DEFAULT 'basic',
            created_at        TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS items (
            item_id         TEXT PRIMARY KEY,
            shop_id         TEXT NOT NULL REFERENCES shops(shop_id),
            name_hindi      TEXT,
            name_english    TEXT NOT NULL,
            hsn_code        TEXT,
            unit            TEXT DEFAULT 'piece',
            purchase_rate   REAL DEFAULT 0,
            selling_rate    REAL DEFAULT 0,
            current_stock   REAL DEFAULT 0,
            min_stock       REAL DEFAULT 0,
            is_perishable   INTEGER DEFAULT 0,
            created_at      TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS customers (
            customer_id   TEXT PRIMARY KEY,
            shop_id       TEXT NOT NULL REFERENCES shops(shop_id),
            name          TEXT NOT NULL,
            phone         TEXT,
            gstin         TEXT,
            credit_limit  REAL DEFAULT 0,
            total_udhaar  REAL DEFAULT 0,
            customer_type TEXT DEFAULT 'retail',
            created_at    TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS invoices (
            invoice_id       TEXT PRIMARY KEY,
            shop_id          TEXT NOT NULL REFERENCES shops(shop_id),
            customer_id      TEXT REFERENCES customers(customer_id),
            invoice_number   TEXT NOT NULL,
            date             TEXT NOT NULL,
            bill_type        TEXT DEFAULT 'kachha',
            subtotal         REAL DEFAULT 0,
            cgst             REAL DEFAULT 0,
            sgst             REAL DEFAULT 0,
            bargain_discount REAL DEFAULT 0,
            grand_total      REAL DEFAULT 0,
            payment_status   TEXT DEFAULT 'pending',
            notes            TEXT
        );

        CREATE TABLE IF NOT EXISTS invoice_line_items (
            line_id    TEXT PRIMARY KEY,
            invoice_id TEXT NOT NULL REFERENCES invoices(invoice_id),
            item_id    TEXT NOT NULL REFERENCES items(item_id),
            quantity   REAL NOT NULL,
            rate       REAL NOT NULL,
            amount     REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS udhaar_ledger (
            entry_id          TEXT PRIMARY KEY,
            shop_id           TEXT NOT NULL REFERENCES shops(shop_id),
            customer_id       TEXT NOT NULL REFERENCES customers(customer_id),
            date              TEXT NOT NULL,
            debit_amount      REAL DEFAULT 0,
            credit_amount     REAL DEFAULT 0,
            balance_after     REAL DEFAULT 0,
            linked_invoice_id TEXT REFERENCES invoices(invoice_id),
            notes             TEXT
        );

        CREATE TABLE IF NOT EXISTS payments (
            payment_id        TEXT PRIMARY KEY,
            shop_id           TEXT NOT NULL REFERENCES shops(shop_id),
            amount            REAL NOT NULL,
            mode              TEXT DEFAULT 'cash',
            reference_number  TEXT,
            date              TEXT NOT NULL,
            linked_invoice_id TEXT REFERENCES invoices(invoice_id),
            is_bohani         INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS vendors (
            vendor_id           TEXT PRIMARY KEY,
            shop_id             TEXT NOT NULL REFERENCES shops(shop_id),
            name                TEXT NOT NULL,
            phone               TEXT,
            gstin               TEXT,
            outstanding_payable REAL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS stock_movements (
            movement_id TEXT PRIMARY KEY,
            item_id     TEXT NOT NULL REFERENCES items(item_id),
            shop_id     TEXT NOT NULL REFERENCES shops(shop_id),
            type        TEXT NOT NULL,
            quantity    REAL NOT NULL,
            date        TEXT NOT NULL,
            reason      TEXT
        );

        CREATE TABLE IF NOT EXISTS aarya_conversations (
            conversation_id  TEXT PRIMARY KEY,
            shop_id          TEXT NOT NULL REFERENCES shops(shop_id),
            date             TEXT NOT NULL,
            user_audio_path  TEXT,
            transcribed_text TEXT,
            aarya_response   TEXT,
            action_taken     TEXT,
            linked_table     TEXT,
            linked_id        TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_items_shop         ON items(shop_id);
        CREATE INDEX IF NOT EXISTS idx_customers_shop     ON customers(shop_id);
        CREATE INDEX IF NOT EXISTS idx_invoices_shop      ON invoices(shop_id);
        CREATE INDEX IF NOT EXISTS idx_invoices_customer  ON invoices(customer_id);
        CREATE INDEX IF NOT EXISTS idx_invoices_date      ON invoices(date);
        CREATE INDEX IF NOT EXISTS idx_udhaar_customer    ON udhaar_ledger(customer_id);
        CREATE INDEX IF NOT EXISTS idx_udhaar_shop        ON udhaar_ledger(shop_id);
        CREATE INDEX IF NOT EXISTS idx_payments_shop      ON payments(shop_id);
        CREATE INDEX IF NOT EXISTS idx_payments_date      ON payments(date);
        CREATE INDEX IF NOT EXISTS idx_stock_item         ON stock_movements(item_id);
        CREATE INDEX IF NOT EXISTS idx_stock_shop         ON stock_movements(shop_id);
        CREATE INDEX IF NOT EXISTS idx_conv_shop          ON aarya_conversations(shop_id);
        CREATE INDEX IF NOT EXISTS idx_conv_date          ON aarya_conversations(date);
    """)

    conn.commit()
    conn.close()
    return DB_PATH


# ─── Helper functions ────────────────────────────────────────────────────────

def create_shop(shop_name, owner_name="", phone="", location="",
                gstin="", tagline="", subscription_tier="basic"):
    conn = get_connection()
    shop_id = str(uuid.uuid4())
    conn.execute(
        """INSERT INTO shops
           (shop_id, shop_name, owner_name, phone, location, gstin,
            tagline, subscription_tier, created_at)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (shop_id, shop_name, owner_name, phone, location, gstin,
         tagline, subscription_tier, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()
    return shop_id


def add_item(shop_id, name_english, name_hindi="", hsn_code="",
             unit="piece", purchase_rate=0.0, selling_rate=0.0,
             current_stock=0.0, min_stock=0.0, is_perishable=False):
    conn = get_connection()
    item_id = str(uuid.uuid4())
    conn.execute(
        """INSERT INTO items
           (item_id, shop_id, name_hindi, name_english, hsn_code, unit,
            purchase_rate, selling_rate, current_stock, min_stock,
            is_perishable, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (item_id, shop_id, name_hindi, name_english, hsn_code, unit,
         purchase_rate, selling_rate, current_stock, min_stock,
         int(is_perishable), datetime.now().isoformat())
    )
    conn.commit()
    conn.close()
    return item_id


def add_customer(shop_id, name, phone="", gstin="",
                 credit_limit=0.0, customer_type="retail"):
    # TODO Day 13: Add duplicate detection before INSERT — fuzzy-match (Levenshtein < 2
    # or Soundex/phonetic) against existing customer names and ask for confirmation
    # before creating a new row. Prevents ghost duplicates from Whisper mishearings.
    conn = get_connection()
    customer_id = str(uuid.uuid4())
    conn.execute(
        """INSERT INTO customers
           (customer_id, shop_id, name, phone, gstin, credit_limit,
            total_udhaar, customer_type, created_at)
           VALUES (?,?,?,?,?,?,0,?,?)""",
        (customer_id, shop_id, name, phone, gstin, credit_limit,
         customer_type, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()
    return customer_id


def create_invoice(shop_id, line_items, customer_id=None,
                   bill_type="kachha", bargain_discount=0.0,
                   payment_status="pending", notes=""):
    """
    line_items: list of dicts with keys item_id, quantity, rate
    Returns invoice_id and invoice_number.
    """
    conn = get_connection()

    # Auto-generate invoice number
    row = conn.execute(
        "SELECT COUNT(*) FROM invoices WHERE shop_id=?", (shop_id,)
    ).fetchone()
    invoice_number = f"AARYA-{row[0] + 1:03d}"
    invoice_id = str(uuid.uuid4())
    now = datetime.now().isoformat()

    subtotal = sum(li["quantity"] * li["rate"] for li in line_items)
    cgst = sgst = 0.0
    if bill_type == "pakka":
        cgst = round(subtotal * 0.09, 2)
        sgst = round(subtotal * 0.09, 2)
    grand_total = round(subtotal + cgst + sgst - bargain_discount, 2)

    conn.execute(
        """INSERT INTO invoices
           (invoice_id, shop_id, customer_id, invoice_number, date,
            bill_type, subtotal, cgst, sgst, bargain_discount,
            grand_total, payment_status, notes)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (invoice_id, shop_id, customer_id, invoice_number, now,
         bill_type, subtotal, cgst, sgst, bargain_discount,
         grand_total, payment_status, notes)
    )

    for li in line_items:
        conn.execute(
            """INSERT INTO invoice_line_items
               (line_id, invoice_id, item_id, quantity, rate, amount)
               VALUES (?,?,?,?,?,?)""",
            (str(uuid.uuid4()), invoice_id, li["item_id"],
             li["quantity"], li["rate"],
             round(li["quantity"] * li["rate"], 2))
        )

    conn.commit()
    conn.close()
    return {
        "invoice_id": invoice_id,
        "invoice_number": invoice_number,
        "grand_total": grand_total,
        "subtotal": subtotal,
    }


def add_udhaar_entry(shop_id, customer_id, debit=0.0, credit=0.0,
                     linked_invoice_id=None, notes=""):
    """Debit = customer owes more. Credit = customer pays back."""
    conn = get_connection()

    row = conn.execute(
        "SELECT total_udhaar FROM customers WHERE customer_id=?",
        (customer_id,)
    ).fetchone()
    current_balance = row["total_udhaar"] if row else 0.0
    balance_after = round(current_balance + debit - credit, 2)

    entry_id = str(uuid.uuid4())
    conn.execute(
        """INSERT INTO udhaar_ledger
           (entry_id, shop_id, customer_id, date, debit_amount,
            credit_amount, balance_after, linked_invoice_id, notes)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (entry_id, shop_id, customer_id, datetime.now().isoformat(),
         debit, credit, balance_after, linked_invoice_id, notes)
    )
    conn.execute(
        "UPDATE customers SET total_udhaar=? WHERE customer_id=?",
        (balance_after, customer_id)
    )
    conn.commit()
    conn.close()
    return balance_after


def get_customer_balance(customer_id):
    conn = get_connection()
    row = conn.execute(
        "SELECT name, total_udhaar FROM customers WHERE customer_id=?",
        (customer_id,)
    ).fetchone()
    conn.close()
    if row:
        return {"name": row["name"], "balance": row["total_udhaar"]}
    return None


def get_or_create_customer(shop_id, name, phone=""):
    """Find customer by name with fuzzy matching; create if not found.

    Match priority:
    1. Exact name match
    2. Case-insensitive partial match (handles 'Ramesh Kumar' vs 'रमेश')
    3. Hindi→English transliteration lookup
    4. Create new customer
    """
    if not name:
        return None

    name_clean = name.strip()
    conn = get_connection()

    # 1. Exact match
    row = conn.execute(
        "SELECT customer_id FROM customers WHERE shop_id=? AND name=?",
        (shop_id, name_clean)
    ).fetchone()
    if row:
        conn.close()
        return row["customer_id"]

    # 2. Case-insensitive partial match
    rows = conn.execute(
        """SELECT customer_id FROM customers
           WHERE shop_id=?
           AND (LOWER(name) LIKE LOWER(?) OR LOWER(name) LIKE LOWER(?))""",
        (shop_id, f"%{name_clean}%", f"{name_clean}%")
    ).fetchall()
    if rows:
        conn.close()
        return rows[0]["customer_id"]

    # 3. Hindi→English transliteration
    # Maps voice-spoken names to canonical DB name (first-name prefix or full name).
    # Full-name values like "Suresh Thakur" pin to one specific customer row.
    HINDI_TO_ENGLISH = {
        "रमेश": "Ramesh", "महेश": "Mahesh",
        "गणेश": "Ganesh", "मुकेश": "Mukesh", "राकेश": "Rakesh",
        "दिनेश": "Dinesh", "विजय": "Vijay", "अमित": "Amit",
        "रोहित": "Rohit", "संजय": "Sanjay", "धनराज": "Dhanraj",
        "सुरेश": "Suresh", "सुरेस": "Suresh",
    }
    english = HINDI_TO_ENGLISH.get(name_clean)
    if english:
        row = conn.execute(
            "SELECT customer_id FROM customers WHERE shop_id=? AND name LIKE ?",
            (shop_id, f"{english}%")
        ).fetchone()
        if row:
            conn.close()
            return row["customer_id"]

    conn.close()
    return add_customer(shop_id, name_clean, phone)


def _item_word_match_clause(item_name):
    """Return (WHERE clause fragment, params) matching all words in item_name against Hindi+English names."""
    words = item_name.split()
    clause = " AND ".join(
        ["(name_hindi LIKE ? OR name_english LIKE ?)"] * len(words)
    )
    params = [p for w in words for p in (f"%{w}%", f"%{w}%")]
    return clause, params


def find_item_by_name(shop_id, item_name):
    """Return first item matching item_name. Tries full-phrase LIKE first, then all-words-AND."""
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM items WHERE shop_id=? AND (name_hindi LIKE ? OR name_english LIKE ?)",
        (shop_id, f"%{item_name}%", f"%{item_name}%")
    ).fetchone()
    if not row and len(item_name.split()) > 1:
        clause, params = _item_word_match_clause(item_name)
        row = conn.execute(
            f"SELECT * FROM items WHERE shop_id=? AND {clause}",
            [shop_id] + params
        ).fetchone()
    conn.close()
    return dict(row) if row else None


def find_items_by_name(shop_id, item_name):
    """Return ALL items matching item_name. Tries full-phrase LIKE first, then all-words-AND."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM items WHERE shop_id=? AND (name_hindi LIKE ? OR name_english LIKE ?) ORDER BY name_english",
        (shop_id, f"%{item_name}%", f"%{item_name}%")
    ).fetchall()
    if not rows and len(item_name.split()) > 1:
        clause, params = _item_word_match_clause(item_name)
        rows = conn.execute(
            f"SELECT * FROM items WHERE shop_id=? AND {clause} ORDER BY name_english",
            [shop_id] + params
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_shop_id_by_name(shop_name):
    """Return shop_id for the first shop matching shop_name."""
    conn = get_connection()
    row = conn.execute(
        "SELECT shop_id FROM shops WHERE shop_name=?", (shop_name,)
    ).fetchone()
    conn.close()
    return row["shop_id"] if row else None


def update_stock(shop_id, item_id, quantity_delta, movement_type="purchase", reason=""):
    """Increment item stock by quantity_delta and log a stock_movement. Returns new stock level."""
    conn = get_connection()
    conn.execute(
        "UPDATE items SET current_stock = current_stock + ? WHERE item_id=? AND shop_id=?",
        (quantity_delta, item_id, shop_id)
    )
    new_stock = conn.execute(
        "SELECT current_stock FROM items WHERE item_id=?", (item_id,)
    ).fetchone()["current_stock"]
    conn.execute(
        """INSERT INTO stock_movements
           (movement_id, item_id, shop_id, type, quantity, date, reason)
           VALUES (?,?,?,?,?,?,?)""",
        (str(uuid.uuid4()), item_id, shop_id, movement_type,
         quantity_delta, datetime.now().isoformat(), reason)
    )
    conn.commit()
    conn.close()
    return new_stock


def update_selling_rate(shop_id, item_id, new_rate):
    """Update item selling_rate. Returns old rate."""
    conn = get_connection()
    old_rate = conn.execute(
        "SELECT selling_rate FROM items WHERE item_id=? AND shop_id=?",
        (item_id, shop_id)
    ).fetchone()["selling_rate"]
    conn.execute(
        "UPDATE items SET selling_rate=? WHERE item_id=? AND shop_id=?",
        (new_rate, item_id, shop_id)
    )
    conn.commit()
    conn.close()
    return old_rate


def remove_item(shop_id, item_id):
    """Delete item from catalog. Returns True on success."""
    conn = get_connection()
    conn.execute(
        "DELETE FROM items WHERE item_id=? AND shop_id=?",
        (item_id, shop_id)
    )
    conn.commit()
    conn.close()
    return True

"""Seed a fully synthetic demo database so a stranger can run the pipeline.

All values below are fictional (shop, owner, GSTIN, phones in the reserved
90000000xx fake block). The pilot deployment used a real shop profile via
the AARYA_* environment variables instead — see src/config.py.
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from config import SHOP_NAME, DB_PATH
from db import (
    init_db, create_shop, add_item, add_customer,
    create_invoice, add_udhaar_entry, get_customer_balance,
    get_shop_id_by_name, get_connection,
)


def seed():
    init_db()
    print(f"✅ Database at {DB_PATH}")

    if get_shop_id_by_name(SHOP_NAME):
        print(f"⚠️  Shop '{SHOP_NAME}' already seeded — nothing to do.")
        return

    shop_id = create_shop(
        shop_name=SHOP_NAME,
        owner_name="Demo Owner",
        phone="9000000001",
        location="Demo City",
        gstin="00AAAAA0000A1Z5",   # syntactically shaped, deliberately invalid
        tagline="Demo steel shop",
        subscription_tier="basic",
    )
    print(f"✅ Shop added: {SHOP_NAME}  (id: {shop_id[:8]}...)")

    items_data = [
        dict(name_english="2 inch MS Pipe",   name_hindi="2 इंच पाइप",   hsn_code="7306", unit="foot",  purchase_rate=45, selling_rate=55, current_stock=500,  min_stock=50),
        dict(name_english="1 inch Angle",     name_hindi="1 इंच एंगल",   hsn_code="7216", unit="kg",    purchase_rate=62, selling_rate=72, current_stock=300,  min_stock=30),
        dict(name_english="10mm Round Bar",   name_hindi="10मिमी सरिया",  hsn_code="7214", unit="kg",    purchase_rate=58, selling_rate=68, current_stock=800,  min_stock=100),
        dict(name_english="MS Flat 40x5",     name_hindi="फ्लैट बार",     hsn_code="7216", unit="foot",  purchase_rate=38, selling_rate=46, current_stock=200,  min_stock=20),
        dict(name_english="Welding Rod 3.15", name_hindi="वेल्डिंग रॉड",  hsn_code="8311", unit="piece", purchase_rate=12, selling_rate=15, current_stock=1000, min_stock=100),
        # Non-steel items the pilot shop also stocked; the intent regression
        # tests (tests/test_day11.py, test_day12.py) exercise these.
        dict(name_english="Ultratech cement", name_hindi="अल्ट्राटेक सीमेंट", hsn_code="2523", unit="bag",   purchase_rate=380, selling_rate=450, current_stock=100, min_stock=10),
        dict(name_english="teflon tape",      name_hindi="टेफलन टेप",      hsn_code="3919", unit="piece", purchase_rate=8,   selling_rate=12,  current_stock=200, min_stock=20),
        dict(name_english="TMT 10mm",         name_hindi="टीएमटी 10मिमी",  hsn_code="7214", unit="kg",    purchase_rate=58,  selling_rate=68,  current_stock=600, min_stock=100),
    ]
    item_ids = [add_item(shop_id, **it) for it in items_data]
    print(f"✅ Items added: {len(item_ids)}")

    customers_data = [
        dict(name="Ramesh Kumar",     phone="9000000002", credit_limit=10000, customer_type="retail"),
        dict(name="Suresh Thakur",    phone="9000000003", credit_limit=25000, customer_type="wholesale"),
        dict(name="Vijay Contractor", phone="9000000004", credit_limit=50000, customer_type="contractor"),
    ]
    customer_ids = [add_customer(shop_id, **cu) for cu in customers_data]
    print(f"✅ Customers added: {len(customer_ids)}")

    # One sample invoice + matching udhaar entry (Ramesh buys pipe + angle)
    inv = create_invoice(
        shop_id=shop_id,
        customer_id=customer_ids[0],
        line_items=[
            {"item_id": item_ids[0], "quantity": 10, "rate": 55},
            {"item_id": item_ids[1], "quantity": 5,  "rate": 72},
        ],
        bill_type="kachha",
        bargain_discount=10.0,
        payment_status="pending",
        notes="Demo walk-in purchase",
    )
    add_udhaar_entry(
        shop_id=shop_id,
        customer_id=customer_ids[0],
        debit=inv["grand_total"],
        linked_invoice_id=inv["invoice_id"],
        notes=f"Invoice {inv['invoice_number']}",
    )
    print(f"✅ Invoice created: {inv['invoice_number']}")

    balance = get_customer_balance(customer_ids[0])
    conn = get_connection()
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("shops", "items", "customers", "invoices",
                        "invoice_line_items", "udhaar_ledger")}
    conn.close()
    assert counts == {"shops": 1, "items": 8, "customers": 3, "invoices": 1,
                      "invoice_line_items": 2, "udhaar_ledger": 1}, counts
    assert balance["balance"] == inv["grand_total"]
    print(f"   Demo udhaar balance: ₹{balance['balance']}")
    print("✅ Demo database ready")


if __name__ == "__main__":
    seed()

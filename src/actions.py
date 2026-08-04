import sys
sys.stdout.reconfigure(encoding='utf-8')
from db import (
    create_invoice,
    add_udhaar_entry,
    get_customer_balance,
    get_or_create_customer,
    find_item_by_name,
    find_items_by_name,
    get_shop_id_by_name,
    add_item as db_add_item,
    update_stock,
    update_selling_rate,
    remove_item,
)

_SHOP_ID = None


def _get_shop_id():
    global _SHOP_ID
    if _SHOP_ID is None:
        from config import SHOP_NAME
        _SHOP_ID = get_shop_id_by_name(SHOP_NAME)
    return _SHOP_ID


def handle_intent(intent_data):
    """Route parsed intent to the right database action.
    Returns a result dict with 'success' and 'message', or None for general_chat."""
    intent = intent_data.get("intent")
    if intent == "create_invoice":
        return _handle_create_invoice(intent_data)
    if intent == "add_udhaar":
        return _handle_add_udhaar(intent_data)
    if intent == "check_balance":
        return _handle_check_balance(intent_data)
    if intent == "add_stock":
        return _handle_add_stock(intent_data)
    if intent == "check_stock":
        return _handle_check_stock(intent_data)
    if intent == "update_price":
        return _handle_update_price(intent_data)
    if intent == "add_item":
        return _handle_add_item(intent_data)
    if intent == "delete_item":
        return _handle_delete_item(intent_data)
    return None  # general_chat — caller falls back to LLM


def _handle_create_invoice(data):
    shop_id = _get_shop_id()
    if not shop_id:
        return {"success": False, "message": "दुकान नहीं मिली जी, admin से संपर्क करें"}

    customer_name = data.get("customer_name")
    items = data.get("items", [])
    bill_type = data.get("bill_type", "kachha")

    customer_id = None
    if customer_name:
        customer_id = get_or_create_customer(shop_id, customer_name)

    line_items = []
    for item in items:
        db_item = find_item_by_name(shop_id, item["item_name"])
        if not db_item:
            return {
                "success": False,
                "message": f"{item['item_name']} स्टॉक में नहीं मिला जी",
            }
        line_items.append({
            "item_id": db_item["item_id"],
            "quantity": item["quantity"],
            "rate": db_item["selling_rate"],
        })

    if not line_items:
        return {"success": False, "message": "कोई आइटम नहीं मिला जी"}

    inv = create_invoice(
        shop_id=shop_id,
        customer_id=customer_id,
        line_items=line_items,
        bill_type=bill_type,
    )
    return {
        "success": True,
        "invoice_number": inv["invoice_number"],
        "total": inv["grand_total"],
        "message": f"बिल नंबर {inv['invoice_number']}, कुल ₹{inv['grand_total']} जी",
    }


def _handle_add_udhaar(data):
    shop_id = _get_shop_id()
    customer_name = data.get("customer_name")
    amount = data.get("amount", 0)

    if not customer_name or amount <= 0:
        return {"success": False, "message": "कृपया ग्राहक का नाम और रकम बताइए जी"}

    customer_id = get_or_create_customer(shop_id, customer_name)
    balance = add_udhaar_entry(shop_id, customer_id, debit=amount)
    return {
        "success": True,
        "balance": balance,
        "message": f"{customer_name} जी के खाते में ₹{amount} जोड़ दिया, कुल बकाया ₹{balance} जी",
    }


def _handle_check_balance(data):
    shop_id = _get_shop_id()
    customer_name = data.get("customer_name")
    if not customer_name:
        return {"success": False, "message": "कृपया ग्राहक का नाम बताइए जी"}

    customer_id = get_or_create_customer(shop_id, customer_name)
    result = get_customer_balance(customer_id)
    balance = result["balance"] if result else 0.0
    return {
        "success": True,
        "balance": balance,
        "message": f"{customer_name} जी का कुल बकाया ₹{balance} है जी",
    }


def _handle_add_stock(data):
    shop_id = _get_shop_id()
    item_name = data.get("item_name", "").strip()
    quantity = float(data.get("quantity", 0))
    unit = data.get("unit", "piece")
    rate = float(data.get("rate", 0))

    if not item_name or quantity <= 0:
        return {"success": False, "message": "आइटम का नाम और मात्रा बताइए"}

    db_item = find_item_by_name(shop_id, item_name)
    if db_item:
        new_stock = update_stock(shop_id, db_item["item_id"], quantity,
                                 movement_type="purchase",
                                 reason=f"stock added at rate {rate}")
        return {
            "success": True,
            "message": f"{db_item['name_english']} का स्टॉक अपडेट — अब {new_stock} {db_item['unit']} available",
        }
    else:
        item_id = db_add_item(shop_id, name_english=item_name, unit=unit,
                              selling_rate=rate, current_stock=0)
        new_stock = update_stock(shop_id, item_id, quantity,
                                 movement_type="purchase",
                                 reason=f"first stock entry at rate {rate}")
        return {
            "success": True,
            "message": f"नया आइटम '{item_name}' add हुआ — {quantity} {unit} स्टॉक में",
        }


def _handle_check_stock(data):
    shop_id = _get_shop_id()
    item_name = data.get("item_name", "").strip()
    if not item_name:
        return {"success": False, "message": "कौन सा आइटम check करना है?"}

    matches = find_items_by_name(shop_id, item_name)
    if not matches:
        return {"success": True, "message": f"{item_name} स्टॉक में नहीं है"}

    if len(matches) == 1:
        db_item = matches[0]
        stock = db_item["current_stock"]
        name = db_item["name_english"]
        unit = db_item["unit"]
        if stock <= 0:
            return {"success": True, "message": f"{name} — स्टॉक खत्म है"}
        return {"success": True, "message": f"{name} — {stock} {unit} available"}

    parts = []
    for db_item in matches:
        stock = db_item["current_stock"]
        name = db_item["name_english"]
        unit = db_item["unit"]
        parts.append(f"{name}: {stock} {unit}" if stock > 0 else f"{name}: स्टॉक खत्म")
    return {"success": True, "message": " | ".join(parts)}


def _handle_update_price(data):
    shop_id = _get_shop_id()
    item_name = data.get("item_name", "").strip()
    new_price = float(data.get("new_price", 0))

    if not item_name or new_price <= 0:
        return {"success": False, "message": "आइटम का नाम और नया rate बताइए"}

    db_item = find_item_by_name(shop_id, item_name)
    if not db_item:
        return {"success": False, "message": f"{item_name} catalog में नहीं मिला"}

    old_rate = update_selling_rate(shop_id, db_item["item_id"], new_price)
    return {
        "success": True,
        "message": f"{db_item['name_english']} का rate ₹{old_rate} → ₹{new_price}",
    }


def _handle_add_item(data):
    shop_id = _get_shop_id()
    item_name = data.get("item_name", "").strip()
    unit = data.get("unit", "piece")
    selling_rate = float(data.get("selling_rate", 0))
    initial_stock = float(data.get("initial_stock", 0))

    if not item_name:
        return {"success": False, "message": "नए आइटम का नाम बताइए"}

    if find_item_by_name(shop_id, item_name):
        return {"success": False, "message": f"{item_name} पहले से catalog में है"}

    db_add_item(shop_id, name_english=item_name, unit=unit,
                selling_rate=selling_rate, current_stock=initial_stock)
    return {
        "success": True,
        "message": f"{item_name} catalog में add हो गया — ₹{selling_rate}/{unit}",
    }


def _handle_delete_item(data):
    shop_id = _get_shop_id()
    item_name = data.get("item_name", "").strip()
    if not item_name:
        return {"success": False, "message": "कौन सा आइटम हटाना है?"}

    db_item = find_item_by_name(shop_id, item_name)
    if not db_item:
        return {"success": False, "message": f"{item_name} catalog में नहीं मिला"}

    remove_item(shop_id, db_item["item_id"])
    return {
        "success": True,
        "message": f"{db_item['name_english']} catalog से हटा दिया",
    }

"""Idempotent synthetic fixtures; no real phone numbers are contacted."""

import json, argparse, getpass
from datetime import timedelta
from .store import Store, now, uid, digest
from .identity import credential
from .contracts import Checkout

FIXTURES = [("demo-a", "+966500000001", "246810"), ("demo-b", "+966500000002", "135790")]
PROFILES = {"demo-a": ("Layan Allhidaan", "Riyadh"), "demo-b": ("Omar Alqahtani", "Jeddah")}

# Curated orders, so every support situation exists once: not yet prepared (cancellable),
# being prepared for store pickup (cancellable), on the way, recently delivered (return window
# open) and delivered two months ago (warranty only). Lines are (product_id, colour, option, qty);
# colour and option are indexes into the catalog record.
ORDERS = {
    "demo-a": [
        ("received", "delivery", 1, [("iphone-18-pro", 3, 1, 1), ("airpods-pro-3", 0, 0, 1)]),
        ("preparing", "pickup", 2, [("galaxy-s26-ultra", 1, 0, 1)]),
        ("dispatched", "delivery", 3, [("pixel-11-pro", 0, 0, 1)]),
        ("completed", "delivery", 3, [("macbook-air-m5", 2, 0, 1), ("mx-master-4", 0, 0, 1)]),
        ("completed", "delivery", 60, [("zenbook-a14-ux3407na", 0, 0, 1)]),
    ],
    "demo-b": [
        ("completed", "delivery", 5, [("apple-watch-series-12", 3, 1, 1)]),
        ("dispatched", "pickup", 2, [("sony-wh-1000xm6", 1, 0, 1)]),
    ],
}


def seed(store):
    available = {p.id for p in store.catalog().products if p.available}
    if not available:
        return
    for customer, mobile, code in FIXTURES:
        name, city = PROFILES[customer]
        with store.db() as c:
            c.execute("INSERT OR IGNORE INTO customers VALUES (?,?)", (customer, mobile))
            c.execute("INSERT OR IGNORE INTO profiles(customer,name,city) VALUES (?,?,?)", (customer, name, city))
            # Databases seeded by older versions get the current demo name and curated orders.
            c.execute("UPDATE profiles SET name=?, city=? WHERE customer=?", (name, city, customer))
            old = [r[0] for r in c.execute(
                "SELECT id FROM orders WHERE customer=? AND request_id LIKE 'demo-fixture-_-%'", (customer,))]
            for order_id in old:
                c.execute("DELETE FROM claims WHERE order_id=?", (order_id,))
                c.execute("DELETE FROM orders WHERE id=?", (order_id,))
            if old:
                c.execute("DELETE FROM histories WHERE customer=?", (customer,))
            c.execute("INSERT OR IGNORE INTO credentials VALUES (?,?,?)", (customer, *credential(code)))
            token = uid()
            c.execute(
                "INSERT INTO sessions VALUES (?,?,?)",
                (digest(token), customer, (now() + timedelta(minutes=2)).isoformat()),
            )
        for i, (status, delivery, days, lines) in enumerate(ORDERS[customer]):
            key = f"demo-fixture-{customer}-{i:04d}"
            with store.db() as c:
                existing = c.execute(
                    "SELECT id,payload FROM orders WHERE customer=? AND request_id=?", (customer, key)
                ).fetchone()
                if existing:
                    # Keep demo dates relative to today on every start, so a database
                    # created days ago still shows "arriving in 2 days" and "delivered 3 days ago".
                    # An order the tester changed (for example cancelled) keeps its own dates.
                    order = json.loads(existing["payload"])
                    if order.get("status") == status:
                        _anchor_dates(order, status, days)
                        _add_payment(order)
                        c.execute(
                            "UPDATE orders SET payload=? WHERE id=?",
                            (json.dumps(order, ensure_ascii=False), existing["id"]),
                        )
                    continue
            lines = [l for l in lines if l[0] in available]
            if not lines:
                continue
            order = store.checkout(
                token,
                Checkout(
                    lines=[{"id": pid, "color": color, "option": option, "qty": qty} for pid, color, option, qty in lines],
                    delivery=delivery,
                    request_id=key,
                ),
            )
            order["status"] = status
            _anchor_dates(order, status, days)
            _add_payment(order)
            with store.db() as c:
                c.execute(
                    "UPDATE orders SET payload=? WHERE id=?",
                    (json.dumps(order, ensure_ascii=False), order["id"]),
                )
        store.logout(token)


def _add_payment(order):
    # Simulated payment, so demo orders read like real ones and a cancellation shows a refund.
    if order.get("payment"):
        return
    pay_later = order["delivery"] == "pickup" and order["status"] != "completed"
    order["payment"] = {
        "method": "on_pickup" if pay_later else "online",
        "status": "pending" if pay_later else "paid",
        "amount": sum(l["unitPrice"] * l["qty"] for l in order["lines"]),
        "reference": "PAY-" + order["id"].removeprefix("VX-"),
        "simulated": True,
    }


def _anchor_dates(order, status, days):
    if status == "completed":
        order["created"] = (now() - timedelta(days=days + 3)).isoformat()
        order["delivered_at"] = (now() - timedelta(days=days)).isoformat()
        order.pop("estimated_delivery_at", None)
    else:
        order["created"] = (now() - timedelta(days=days)).isoformat()
        order["estimated_delivery_at"] = (
            now() + timedelta(days=2 if status == "dispatched" else 4)
        ).isoformat()


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument(
        "--session", help="Issue a local session for a synthetic account after code verification"
    )
    options = args.parse_args()
    store = Store()
    seed(store)
    if options.session:
        guest = store.guest()
        challenge = store.start_recovery(guest, options.session)
        token, _ = store.verify_recovery(guest, challenge, getpass.getpass("Synthetic recovery code: "))
        print("Local test token; keep private: " + token)
        return
    print("Synthetic accounts: 0500000001 / 246810; 0500000002 / 135790. Demo only; never dial or send SMS.")


if __name__ == "__main__":
    main()

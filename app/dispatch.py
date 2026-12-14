"""Dispatch rules for a small delivery business: orders, drivers, the run.

Everything works on a plain sqlite3 connection so the rules can be tested
without a web request. Money is in cents; times are ISO strings.
"""

from datetime import date, datetime

NEW = "new"
ASSIGNED = "assigned"
PICKED_UP = "picked_up"
DELIVERED = "delivered"
FAILED = "failed"

STATUSES = (NEW, ASSIGNED, PICKED_UP, DELIVERED, FAILED)
OPEN_STATUSES = (ASSIGNED, PICKED_UP)

NEXT = {NEW: (ASSIGNED, FAILED), ASSIGNED: (PICKED_UP, FAILED), PICKED_UP: (DELIVERED, FAILED)}


class DispatchError(ValueError):
    """Raised when an order or a driver cannot be moved on."""


class DriverBusy(DispatchError):
    """Raised when a driver already has a delivery in hand."""


def iso(moment):
    if isinstance(moment, datetime):
        return moment.isoformat(timespec="minutes")
    if isinstance(moment, date):
        return moment.isoformat()
    return str(moment)


def add_order(db, customer, phone, pickup, dropoff, fee_cents, at=None):
    for label, value in (("customer", customer), ("phone", phone), ("pickup", pickup), ("dropoff", dropoff)):
        if not (value or "").strip():
            raise DispatchError("An order needs a %s." % label)
    if int(fee_cents) < 0:
        raise DispatchError("A delivery fee cannot be negative.")
    moment = at if isinstance(at, datetime) else (at or datetime.now())
    cur = db.execute(
        "INSERT INTO orders (customer, phone, pickup, dropoff, fee_cents, status, placed_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            customer.strip(),
            phone.strip(),
            pickup.strip(),
            dropoff.strip(),
            int(fee_cents),
            NEW,
            moment.isoformat(timespec="minutes"),
        ),
    )
    db.commit()
    return cur.lastrowid


def order(db, order_id):
    return db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()


def add_driver(db, name, phone):
    if not (name or "").strip():
        raise DispatchError("A driver needs a name.")
    if not (phone or "").strip():
        raise DispatchError("A driver needs a phone number.")
    cur = db.execute(
        "INSERT INTO drivers (name, phone) VALUES (?, ?)", (name.strip(), phone.strip())
    )
    db.commit()
    return cur.lastrowid


def drivers(db):
    return db.execute("SELECT * FROM drivers ORDER BY name").fetchall()


def driver(db, driver_id):
    return db.execute("SELECT * FROM drivers WHERE id = ?", (driver_id,)).fetchone()


def open_orders_for(db, driver_id):
    return db.execute(
        "SELECT * FROM orders WHERE driver_id = ? AND status IN ('assigned', 'picked_up')"
        " ORDER BY placed_at",
        (driver_id,),
    ).fetchall()


def assign(db, order_id, driver_id):
    row = order(db, order_id)
    if row is None:
        raise DispatchError("Unknown order.")
    if row["status"] != NEW:
        raise DispatchError("That order is already %s." % row["status"].replace("_", " "))
    if driver(db, driver_id) is None:
        raise DispatchError("Unknown driver.")
    busy = open_orders_for(db, driver_id)
    if busy:
        raise DriverBusy(
            "%s is still on order %d." % (driver(db, driver_id)["name"], busy[0]["id"])
        )
    db.execute(
        "UPDATE orders SET driver_id = ?, status = ?, assigned_at = ? WHERE id = ?",
        (driver_id, ASSIGNED, datetime.now().isoformat(timespec="minutes"), order_id),
    )
    db.commit()
    return ASSIGNED


def advance(db, order_id, to_status, at=None):
    row = order(db, order_id)
    if row is None:
        raise DispatchError("Unknown order.")
    allowed = NEXT.get(row["status"], ())
    if to_status not in allowed:
        raise DispatchError(
            "An order that is %s cannot be marked %s."
            % (row["status"].replace("_", " "), to_status.replace("_", " "))
        )
    moment = at if isinstance(at, datetime) else (at or datetime.now())
    column = {
        PICKED_UP: "picked_up_at",
        DELIVERED: "delivered_at",
        FAILED: "failed_at",
    }[to_status]
    db.execute(
        "UPDATE orders SET status = ?, %s = ? WHERE id = ?" % column,
        (to_status, moment.isoformat(timespec="minutes"), order_id),
    )
    db.commit()
    return to_status


def reopen(db, order_id):
    """Put a failed order back in the queue, with no driver on it."""
    row = order(db, order_id)
    if row is None:
        raise DispatchError("Unknown order.")
    if row["status"] != FAILED:
        raise DispatchError("Only a failed order can go back in the queue.")
    db.execute(
        "UPDATE orders SET status = ?, driver_id = NULL, failed_at = NULL WHERE id = ?",
        (NEW, order_id),
    )
    db.commit()


def board(db):
    rows = db.execute(
        "SELECT o.*, d.name AS driver_name FROM orders o LEFT JOIN drivers d ON d.id = o.driver_id"
        " ORDER BY o.placed_at"
    ).fetchall()
    columns = {status: [] for status in (NEW, ASSIGNED, PICKED_UP, DELIVERED, FAILED)}
    for row in rows:
        columns[row["status"]].append(row)
    return columns


def orders_on(db, day):
    return db.execute(
        "SELECT o.*, d.name AS driver_name FROM orders o LEFT JOIN drivers d ON d.id = o.driver_id"
        " WHERE o.placed_at >= ? AND o.placed_at <= ? ORDER BY o.placed_at",
        (iso(day) + "T00:00", iso(day) + "T23:59"),
    ).fetchall()


def driver_cash(db, driver_id, day):
    """What a driver took on delivered cash-on-delivery orders that day."""
    row = db.execute(
        "SELECT COALESCE(SUM(fee_cents), 0) AS total, COUNT(*) AS n FROM orders"
        " WHERE driver_id = ? AND status = ? AND delivered_at >= ? AND delivered_at <= ?",
        (driver_id, DELIVERED, iso(day) + "T00:00", iso(day) + "T23:59"),
    ).fetchone()
    return {"cash_cents": row["total"], "deliveries": row["n"]}


def summary(db, day):
    rows = orders_on(db, day)
    delivered = [row for row in rows if row["status"] == DELIVERED]
    failed = [row for row in rows if row["status"] == FAILED]
    return {
        "orders": len(rows),
        "delivered": len(delivered),
        "failed": len(failed),
        "open": len([row for row in rows if row["status"] in (NEW,) + OPEN_STATUSES]),
        "unassigned": len([row for row in rows if row["status"] == NEW]),
        "fees_cents": sum(row["fee_cents"] for row in delivered),
    }

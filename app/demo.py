"""Sample day for the dispatch demo: four drivers and a morning of orders.

Order times are relative to the day it is seeded, so the board always has
something waiting, something on the road and something delivered.
"""

from datetime import date, datetime, timedelta

from app import dispatch

DRIVERS = [
    ("Hossam Adel", "0100 111 2233"),
    ("Ramy Said", "0100 222 3344"),
    ("Aya Nabil", "0100 333 4455"),
    ("Fady Samir", "0100 444 5566"),
]

# customer, phone, pickup, dropoff, fee EGP, hour, state, driver index
ORDERS = [
    ("Nadia Riad", "0100 555 6677", "Zaki Grocery, Mohandessin", "12 El Batal St, Dokki", 35, 8, "delivered", 0),
    ("Omar Fouad", "0100 666 7788", "Fouad Restaurant, Zamalek", "4 Brazil St, Zamalek", 40, 8, "delivered", 1),
    ("Salma Adel", "0100 777 8899", "Cairo Fresh Market, Giza", "22 Gamaet El Dowal, Mohandessin", 45, 9, "picked_up", 2),
    ("Karim Mostafa", "0100 888 9900", "Kamal Pharmacy, Dokki", "7 Tahrir St, Dokki", 30, 9, "assigned", 3),
    ("Dina Samir", "0100 999 0011", "Hany Sweet Shop, Agouza", "18 Nawal St, Agouza", 25, 10, "new", None),
    ("Tarek Ezzat", "0100 000 1122", "Nabil Hardware, Faisal", "31 King Faisal St", 50, 10, "new", None),
    ("Yasmin Fouad", "0100 121 3141", "Adel Salon, Mohandessin", "9 Shehab St, Mohandessin", 30, 11, "new", None),
    ("Hassan Nabil", "0100 151 6171", "Ibrahim Clinic, Dokki", "5 Mosaddak St, Dokki", 35, 11, "failed", 1),
]


def seed_demo(db, as_of=None):
    day = as_of or date.today()
    if db.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"]:
        return
    driver_ids = [dispatch.add_driver(db, name, phone) for name, phone in DRIVERS]
    for customer, phone, pickup, dropoff, fee, hour, state, driver_index in ORDERS:
        placed = datetime(day.year, day.month, day.day, hour, 0)
        order_id = dispatch.add_order(db, customer, phone, pickup, dropoff, fee * 100, placed)
        if state == "new":
            continue
        dispatch.assign(db, order_id, driver_ids[driver_index])
        if state in ("picked_up", "delivered"):
            dispatch.advance(db, order_id, dispatch.PICKED_UP, placed + timedelta(minutes=20))
        if state == "delivered":
            dispatch.advance(db, order_id, dispatch.DELIVERED, placed + timedelta(minutes=50))
        if state == "failed":
            dispatch.advance(db, order_id, dispatch.FAILED, placed + timedelta(minutes=35))

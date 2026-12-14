from datetime import date

from app import dispatch

TODAY = date.today()


def test_the_board_shows_the_lanes_and_counts(client):
    html = client.get("/").get_data(as_text=True)
    assert "Waiting" in html
    assert "On the road" in html
    assert "8 orders" in html
    assert "2 delivered" in html
    assert "3 waiting for a driver" in html


def test_the_board_lists_the_waiting_orders(client):
    html = client.get("/").get_data(as_text=True)
    assert "Dina Samir" in html
    assert "Tarek Ezzat" in html


def test_busy_drivers_are_marked_in_the_assign_box(client):
    html = client.get("/").get_data(as_text=True)
    assert "(busy)" in html


def test_assigning_from_the_board(client, db):
    order_id = db.execute("SELECT id FROM orders WHERE customer = 'Dina Samir'").fetchone()["id"]
    driver_id = db.execute("SELECT id FROM drivers WHERE name = 'Hossam Adel'").fetchone()["id"]
    response = client.post(
        f"/orders/{order_id}/assign",
        data={"driver_id": driver_id, "next": "/"},
        follow_redirects=True,
    )
    html = response.get_data(as_text=True)
    assert "Driver assigned." in html
    assert dispatch.order(db, order_id)["status"] == dispatch.ASSIGNED


def test_assigning_a_busy_driver_from_the_board_is_refused(client, db):
    order_id = db.execute("SELECT id FROM orders WHERE customer = 'Dina Samir'").fetchone()["id"]
    driver_id = db.execute("SELECT id FROM drivers WHERE name = 'Aya Nabil'").fetchone()["id"]
    response = client.post(
        f"/orders/{order_id}/assign",
        data={"driver_id": driver_id, "next": "/"},
        follow_redirects=True,
    )
    assert "is still on order" in response.get_data(as_text=True)


def test_moving_an_order_on_from_the_board(client, db):
    order_id = db.execute("SELECT id FROM orders WHERE customer = 'Karim Mostafa'").fetchone()["id"]
    response = client.post(
        f"/orders/{order_id}/status", data={"status": "picked_up", "next": "/"}, follow_redirects=True
    )
    assert "Order updated." in response.get_data(as_text=True)
    assert dispatch.order(db, order_id)["status"] == dispatch.PICKED_UP


def test_moving_an_order_too_far_is_refused(client, db):
    order_id = db.execute("SELECT id FROM orders WHERE customer = 'Karim Mostafa'").fetchone()["id"]
    response = client.post(
        f"/orders/{order_id}/status", data={"status": "delivered", "next": "/"}, follow_redirects=True
    )
    assert "cannot be marked delivered" in response.get_data(as_text=True)


def test_order_page_shows_the_run_and_the_driver(client, db):
    order_id = db.execute("SELECT id FROM orders WHERE customer = 'Salma Adel'").fetchone()["id"]
    html = client.get(f"/orders/{order_id}").get_data(as_text=True)
    assert "Salma Adel" in html
    assert "Cairo Fresh Market, Giza" in html
    assert "Aya Nabil" in html
    assert "Mark delivered" in html


def test_unknown_order_is_a_404(client):
    assert client.get("/orders/999").status_code == 404


def test_adding_an_order(client, db):
    response = client.post(
        "/orders/new",
        data={
            "customer": "Test Buyer",
            "phone": "0100 000 0000",
            "pickup": "Shop",
            "dropoff": "Home",
            "fee": "30",
        },
        follow_redirects=True,
    )
    html = response.get_data(as_text=True)
    assert "Order on the board." in html
    assert "Test Buyer" in html
    row = db.execute("SELECT * FROM orders WHERE customer = 'Test Buyer'").fetchone()
    assert row["fee_cents"] == 3000
    assert row["status"] == "new"


def test_adding_an_order_without_an_address_is_refused(client, db):
    before = db.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"]
    response = client.post(
        "/orders/new",
        data={"customer": "Test Buyer", "phone": "0100", "pickup": "Shop", "dropoff": "", "fee": "30"},
        follow_redirects=True,
    )
    assert "needs a dropoff" in response.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"] == before


def test_reopening_a_failed_order_from_the_page(client, db):
    order_id = db.execute("SELECT id FROM orders WHERE customer = 'Hassan Nabil'").fetchone()["id"]
    response = client.post(f"/orders/{order_id}/reopen", follow_redirects=True)
    assert "Back in the queue." in response.get_data(as_text=True)
    assert dispatch.order(db, order_id)["status"] == dispatch.NEW


def test_drivers_page_shows_load_and_cash(client):
    html = client.get("/drivers").get_data(as_text=True)
    assert "Hossam Adel" in html
    assert "EGP 35.00" in html
    assert "Salma Adel" in html


def test_adding_a_driver_from_the_page(client, db):
    response = client.post(
        "/drivers", data={"name": "New Driver", "phone": "0100 000 0000"}, follow_redirects=True
    )
    assert "Driver added." in response.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) AS n FROM drivers").fetchone()["n"] == 5


def test_health(client):
    assert client.get("/health").get_json()["today"] == TODAY.isoformat()

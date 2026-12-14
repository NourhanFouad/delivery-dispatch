from datetime import date, datetime

import pytest

from app import dispatch

TODAY = date.today()
NOW = datetime.combine(TODAY, datetime.min.time()).replace(hour=13)


def did(db, name):
    return db.execute("SELECT id FROM drivers WHERE name = ?", (name,)).fetchone()["id"]


def oid(db, customer):
    return db.execute("SELECT id FROM orders WHERE customer = ?", (customer,)).fetchone()["id"]


def test_a_new_order_waits_for_a_driver(db):
    order_id = dispatch.add_order(db, "Test Buyer", "0100", "Shop", "Home", 3000, NOW)
    row = dispatch.order(db, order_id)
    assert row["status"] == dispatch.NEW
    assert row["driver_id"] is None
    assert row["fee_cents"] == 3000


def test_an_order_needs_every_address_and_a_customer(db):
    with pytest.raises(dispatch.DispatchError):
        dispatch.add_order(db, " ", "0100", "Shop", "Home", 0, NOW)
    with pytest.raises(dispatch.DispatchError):
        dispatch.add_order(db, "Test", "0100", "", "Home", 0, NOW)
    with pytest.raises(dispatch.DispatchError):
        dispatch.add_order(db, "Test", "0100", "Shop", " ", 0, NOW)


def test_a_negative_fee_is_refused(db):
    with pytest.raises(dispatch.DispatchError):
        dispatch.add_order(db, "Test", "0100", "Shop", "Home", -100, NOW)


def test_assigning_a_free_driver(db):
    order_id = oid(db, "Dina Samir")
    dispatch.assign(db, order_id, did(db, "Hossam Adel"))
    row = dispatch.order(db, order_id)
    assert row["status"] == dispatch.ASSIGNED
    assert row["driver_id"] == did(db, "Hossam Adel")


def test_a_busy_driver_cannot_take_a_second_order(db):
    with pytest.raises(dispatch.DriverBusy) as error:
        dispatch.assign(db, oid(db, "Dina Samir"), did(db, "Aya Nabil"))
    assert "Aya Nabil" in str(error.value)
    assert "order 3" in str(error.value)


def test_an_order_cannot_be_assigned_twice(db):
    order_id = oid(db, "Dina Samir")
    dispatch.assign(db, order_id, did(db, "Hossam Adel"))
    with pytest.raises(dispatch.DispatchError):
        dispatch.assign(db, order_id, did(db, "Ramy Said"))


def test_assigning_to_an_unknown_driver(db):
    with pytest.raises(dispatch.DispatchError):
        dispatch.assign(db, oid(db, "Dina Samir"), 9999)


def test_the_run_moves_forward_only(db):
    order_id = oid(db, "Karim Mostafa")
    assert dispatch.order(db, order_id)["status"] == dispatch.ASSIGNED
    with pytest.raises(dispatch.DispatchError):
        dispatch.advance(db, order_id, dispatch.DELIVERED, NOW)
    dispatch.advance(db, order_id, dispatch.PICKED_UP, NOW)
    dispatch.advance(db, order_id, dispatch.DELIVERED, NOW)
    assert dispatch.order(db, order_id)["status"] == dispatch.DELIVERED


def test_a_delivered_order_cannot_be_moved_again(db):
    order_id = oid(db, "Nadia Riad")
    with pytest.raises(dispatch.DispatchError):
        dispatch.advance(db, order_id, dispatch.FAILED, NOW)


def test_a_failed_order_can_go_back_in_the_queue(db):
    order_id = oid(db, "Hassan Nabil")
    dispatch.reopen(db, order_id)
    row = dispatch.order(db, order_id)
    assert row["status"] == dispatch.NEW
    assert row["driver_id"] is None
    assert row["failed_at"] is None


def test_only_a_failed_order_can_be_reopened(db):
    with pytest.raises(dispatch.DispatchError):
        dispatch.reopen(db, oid(db, "Dina Samir"))


def test_an_order_can_fail_from_the_road(db):
    order_id = oid(db, "Salma Adel")
    dispatch.advance(db, order_id, dispatch.FAILED, NOW)
    assert dispatch.order(db, order_id)["status"] == dispatch.FAILED


def test_the_board_groups_the_orders(db):
    columns = dispatch.board(db)
    assert len(columns[dispatch.NEW]) == 3
    assert len(columns[dispatch.ASSIGNED]) == 1
    assert len(columns[dispatch.PICKED_UP]) == 1
    assert len(columns[dispatch.DELIVERED]) == 2
    assert len(columns[dispatch.FAILED]) == 1
    assert columns[dispatch.ASSIGNED][0]["driver_name"] == "Fady Samir"


def test_a_drivers_load_is_only_open_orders(db):
    load = dispatch.open_orders_for(db, did(db, "Ramy Said"))
    assert [row["customer"] for row in load] == []
    load = dispatch.open_orders_for(db, did(db, "Aya Nabil"))
    assert [row["customer"] for row in load] == ["Salma Adel"]


def test_the_day_summary(db):
    summary = dispatch.summary(db, TODAY)
    assert summary["orders"] == 8
    assert summary["delivered"] == 2
    assert summary["failed"] == 1
    assert summary["unassigned"] == 3
    assert summary["fees_cents"] == 3500 + 4000


def test_driver_cash_counts_delivered_orders(db):
    cash = dispatch.driver_cash(db, did(db, "Hossam Adel"), TODAY)
    assert cash == {"cash_cents": 3500, "deliveries": 1}
    cash = dispatch.driver_cash(db, did(db, "Aya Nabil"), TODAY)
    assert cash == {"cash_cents": 0, "deliveries": 0}


def test_a_driver_needs_a_name_and_phone(db):
    with pytest.raises(dispatch.DispatchError):
        dispatch.add_driver(db, " ", "0100")
    with pytest.raises(dispatch.DispatchError):
        dispatch.add_driver(db, "New Driver", " ")


def test_adding_a_driver(db):
    driver_id = dispatch.add_driver(db, "New Driver", "0100 000 0000")
    assert dispatch.driver(db, driver_id)["name"] == "New Driver"
    assert len(dispatch.drivers(db)) == 5

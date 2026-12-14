# Delivery dispatch

A board for a small delivery business: orders come in, a driver takes one, and
the order moves from waiting to on the road to delivered, with what each driver
took in cash.

**This is a demonstration build, not a production system.** It runs on SQLite,
has no logins, no maps, no driver phone app and no live tracking, and ships with
sample orders. Read "What is not real" before showing it to a business.

## What it does

- **Board** (`/`) - five lanes: waiting, assigned, on the road, delivered,
  failed. Each ticket shows the customer, the route, the fee and the driver.
  A waiting order can be assigned to a driver from the ticket; the next step is
  one button.
- **Assigning** - a driver with a delivery in hand cannot take a second one, and
  the picker marks busy drivers so you can see why.
- **An order** - the route, the fee, the timestamps for each step, the driver,
  and the buttons for whatever the order can do next.
- **Drivers** (`/drivers`) - who is on the road with which order, how many
  deliveries each finished today, and the cash they are holding from those.
- **Failures** - an order can fail from assigned or on the road, and a failed
  order can go back in the queue with its driver cleared.

The run is enforced, not just drawn: an order cannot be delivered before it is
picked up, a delivered order cannot move again, and an order cannot be assigned
twice.

## What is not real

- No accounts or logins: anyone who can reach the app can move any order.
- No maps, no distance or time estimates, no live driver location.
- No driver app: the dispatcher taps the buttons.
- No customer messages, no proof of delivery photo or signature, no accounting.
- The orders, addresses, drivers and fees are sample data.

## Run it

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
flask --app app seed-demo
flask --app app run
```

Then open http://127.0.0.1:5000.

## Tests

```bash
python3 -m pytest -q
```

33 tests: order rules, the busy-driver refusal, the forward-only run, failures
and reopening, the board grouping, driver cash, and the pages that show them.

## Layout

```
app/__init__.py      Flask app, schema, routes
app/dispatch.py      orders, drivers, the run and the daily numbers
app/demo.py          four drivers and a morning of orders
app/templates/       board, order, drivers, new order
app/static/style.css shared stylesheet plus the board lanes
tests/               rules and page tests
```

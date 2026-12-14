"""A small delivery dispatch board: orders, drivers and the run.

The demo build runs on SQLite and is started with `flask --app app run`.
"""

import os
import sqlite3
from datetime import date, datetime
from pathlib import Path

from flask import Flask, flash, g, redirect, render_template, request, url_for

from app import dispatch

SCHEMA = """
CREATE TABLE IF NOT EXISTS drivers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    customer TEXT NOT NULL,
    phone TEXT NOT NULL,
    pickup TEXT NOT NULL,
    dropoff TEXT NOT NULL,
    fee_cents INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'new',
    driver_id INTEGER REFERENCES drivers(id),
    placed_at TEXT NOT NULL,
    assigned_at TEXT,
    picked_up_at TEXT,
    delivered_at TEXT,
    failed_at TEXT
);
"""


def get_db():
    if "db" not in g:
        from flask import current_app

        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def today():
    from flask import current_app

    pinned = current_app.config.get("TODAY")
    if pinned:
        return pinned if isinstance(pinned, date) else date.fromisoformat(str(pinned))
    return date.today()


def now():
    from flask import current_app

    pinned = current_app.config.get("NOW")
    if pinned:
        return pinned if isinstance(pinned, datetime) else datetime.fromisoformat(str(pinned))
    return datetime.now()


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "demo-only-not-a-secret"),
        DATABASE=os.environ.get("DATABASE", str(Path(app.instance_path) / "dispatch.sqlite")),
    )
    if test_config:
        app.config.update(test_config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    app.teardown_appcontext(close_db)

    with app.app_context():
        db = get_db()
        db.executescript(SCHEMA)
        db.commit()

    @app.get("/")
    def board():
        db = get_db()
        day = today()
        columns = dispatch.board(db)
        return render_template(
            "board.html",
            columns=columns,
            drivers=[{"driver": row, "load": dispatch.open_orders_for(db, row["id"])} for row in dispatch.drivers(db)],
            summary=dispatch.summary(db, day),
            today=day,
        )

    @app.route("/orders/new", methods=("GET", "POST"))
    def new_order():
        db = get_db()
        if request.method == "POST":
            try:
                order_id = dispatch.add_order(
                    db,
                    request.form.get("customer", ""),
                    request.form.get("phone", ""),
                    request.form.get("pickup", ""),
                    request.form.get("dropoff", ""),
                    int(round(float(request.form.get("fee") or 0) * 100)),
                    now(),
                )
            except dispatch.DispatchError as error:
                flash(str(error), "error")
            except ValueError:
                flash("The delivery fee could not be read.", "error")
            else:
                flash("Order on the board.", "success")
                return redirect(url_for("order", order_id=order_id))
        return render_template("new_order.html")

    @app.get("/orders/<int:order_id>")
    def order(order_id):
        db = get_db()
        row = dispatch.order(db, order_id)
        if row is None:
            return ("No such order", 404)
        driver_row = dispatch.driver(db, row["driver_id"]) if row["driver_id"] else None
        return render_template(
            "order.html",
            order=row,
            driver=driver_row,
            drivers=dispatch.drivers(db),
            next_statuses=dispatch.NEXT.get(row["status"], ()),
        )

    @app.post("/orders/<int:order_id>/assign")
    def assign(order_id):
        db = get_db()
        try:
            dispatch.assign(db, order_id, int(request.form.get("driver_id") or 0))
        except dispatch.DispatchError as error:
            flash(str(error), "error")
        else:
            flash("Driver assigned.", "success")
        return redirect(request.form.get("next") or url_for("order", order_id=order_id))

    @app.post("/orders/<int:order_id>/status")
    def set_status(order_id):
        db = get_db()
        try:
            dispatch.advance(db, order_id, request.form.get("status", ""), now())
        except dispatch.DispatchError as error:
            flash(str(error), "error")
        else:
            flash("Order updated.", "success")
        return redirect(request.form.get("next") or url_for("order", order_id=order_id))

    @app.post("/orders/<int:order_id>/reopen")
    def reopen(order_id):
        db = get_db()
        try:
            dispatch.reopen(db, order_id)
        except dispatch.DispatchError as error:
            flash(str(error), "error")
        else:
            flash("Back in the queue.", "success")
        return redirect(url_for("order", order_id=order_id))

    @app.route("/drivers", methods=("GET", "POST"))
    def drivers():
        db = get_db()
        day = today()
        if request.method == "POST":
            try:
                dispatch.add_driver(db, request.form.get("name", ""), request.form.get("phone", ""))
            except dispatch.DispatchError as error:
                flash(str(error), "error")
            else:
                flash("Driver added.", "success")
                return redirect(url_for("drivers"))
        return render_template(
            "drivers.html",
            rows=[
                {
                    "driver": row,
                    "load": dispatch.open_orders_for(db, row["id"]),
                    "cash": dispatch.driver_cash(db, row["id"], day),
                }
                for row in dispatch.drivers(db)
            ],
            today=day,
        )

    @app.cli.command("seed-demo")
    def seed_demo_command():
        from app.demo import seed_demo

        seed_demo(get_db())
        print("Seeded sample orders and drivers.")

    @app.get("/health")
    def health():
        return {"status": "ok", "today": today().isoformat()}

    return app

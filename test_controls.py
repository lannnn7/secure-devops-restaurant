# Tests for the controls from our weeks
import sqlite3
from datetime import date, timedelta

from app import app, limiter
from init_db import make_database

TOMORROW = str(date.today() + timedelta(days=1))


def setup_function():
    # pytest runs this before every test: a fresh test database
    app.config["DB"] = "test.db"
    app.config["RBAC_ON"] = True
    app.config["WTF_CSRF_ENABLED"] = False   # tested in test_concepts.py
    app.config["RATE_LIMIT_ON"] = True
    make_database()
    limiter.reset()


def login(name, password):
    client = app.test_client()
    client.post("/login", data={"username": name, "password": password})
    return client


def test_customer_can_book_a_table():
    sara = login("sara", "green-tiger-lake")
    sara.post("/book", data={"table_id": "3", "date": TOMORROW, "time": "18:00"})
    assert b"table 3" in sara.get("/bookings").data


def test_same_table_cannot_be_booked_twice():
    ali = login("ali", "yellow-piano-road")
    r = ali.post("/book", data={"table_id": "1", "date": TOMORROW, "time": "18:00"})
    assert r.status_code == 400


def test_bad_input_is_rejected():
    sara = login("sara", "green-tiger-lake")
    assert sara.post("/book", data={"table_id": "1x", "date": TOMORROW, "time": "18:00"}).status_code == 400
    assert sara.get("/tables?date=2026-99-99&time=18:00").status_code == 400
    assert sara.get("/tables?date=2020-01-01&time=18:00").status_code == 400
    assert sara.get("/tables?date=" + TOMORROW + "&time=03:00").status_code == 400


def test_sql_injection_does_not_log_in():
    client = app.test_client()
    r = client.post("/login", data={"username": "manager' --", "password": "x"})
    assert r.status_code == 400
    r = client.post("/login", data={"username": "manager", "password": "' OR '1'='1"})
    assert r.status_code == 400


def test_user_sees_only_own_bookings():
    sara = login("sara", "green-tiger-lake")
    r = sara.get("/bookings")
    assert b"Booking 1" in r.data
    assert b"Booking 2" not in r.data


def test_user_cannot_cancel_other_booking():
    sara = login("sara", "green-tiger-lake")
    assert sara.post("/cancel", data={"booking_id": "2"}).status_code == 403
    ali = login("ali", "yellow-piano-road")
    assert b"Booking 2" in ali.get("/bookings").data


def test_password_is_hashed_and_phone_is_encrypted():
    db = sqlite3.connect("test.db")
    row = db.execute("SELECT password, phone FROM users WHERE username = 'sara'").fetchone()
    db.close()
    assert row[0].startswith("scrypt:")
    assert "07500000001" not in row[1]


def test_logout_ends_the_session():
    sara = login("sara", "green-tiger-lake")
    assert sara.get("/bookings").status_code == 200
    sara.post("/logout")
    assert sara.get("/bookings").status_code == 302


def test_error_page_does_not_leak():
    app.config["DB"] = "no-such-folder/x.db"   # make the app crash on purpose
    r = app.test_client().post("/login", data={"username": "sara", "password": "x"})
    assert r.status_code == 500
    assert b"Something went wrong" in r.data
    assert b"sqlite" not in r.data

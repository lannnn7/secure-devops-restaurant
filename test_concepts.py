# The 3 new concepts: each attack with the defence OFF, then ON
import re

from app import app, limiter
from init_db import make_database


def setup_function():
    app.config["DB"] = "test.db"
    app.config["RBAC_ON"] = True
    app.config["WTF_CSRF_ENABLED"] = True
    app.config["RATE_LIMIT_ON"] = True
    make_database()
    limiter.reset()


def get_token(client, page):
    html = client.get(page).data.decode()
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def login(name, password):
    client = app.test_client()
    token = get_token(client, "/login")
    client.post("/login", data={"username": name, "password": password, "csrf_token": token})
    return client


# 1. Role-based access control

def test_rbac_off_customer_opens_manager_page():
    app.config["RBAC_ON"] = False
    sara = login("sara", "green-tiger-lake")
    r = sara.get("/manager")
    assert r.status_code == 200
    assert b"07500000002" in r.data       # Ali's phone number leaks


def test_rbac_on_customer_is_blocked():
    sara = login("sara", "green-tiger-lake")
    token = get_token(sara, "/")
    assert sara.get("/manager").status_code == 403
    assert sara.post("/manager/add", data={"seats": "4", "csrf_token": token}).status_code == 403
    assert sara.post("/manager/remove", data={"table_id": "3", "csrf_token": token}).status_code == 403


def test_rbac_on_manager_still_works():
    boss = login("manager", "welcome-to-restaurant")
    assert boss.get("/manager").status_code == 200


# 2. CSRF protection (the evil page sends the form without a token)

def test_csrf_off_booking_is_cancelled():
    app.config["WTF_CSRF_ENABLED"] = False
    sara = login("sara", "green-tiger-lake")
    sara.post("/cancel", data={"booking_id": "1"})
    assert b"Booking 1" not in sara.get("/bookings").data


def test_csrf_on_booking_is_safe():
    sara = login("sara", "green-tiger-lake")
    r = sara.post("/cancel", data={"booking_id": "1"})
    assert r.status_code == 400
    assert b"Booking 1" in sara.get("/bookings").data


def test_csrf_on_real_form_still_works():
    sara = login("sara", "green-tiger-lake")
    token = get_token(sara, "/bookings")
    sara.post("/cancel", data={"booking_id": "1", "csrf_token": token})
    assert b"Booking 1" not in sara.get("/bookings").data


# 3. Rate limiting on login

def guess(times):
    client = app.test_client()
    token = get_token(client, "/login")
    codes = []
    for n in range(times):
        r = client.post("/login", data={"username": "manager", "password": "wrong" + str(n),
                                        "csrf_token": token})
        codes.append(r.status_code)
    return codes


def test_rate_limit_off_guessing_never_stops():
    app.config["RATE_LIMIT_ON"] = False
    assert guess(8) == [400] * 8


def test_rate_limit_on_sixth_try_is_blocked():
    assert guess(6) == [400, 400, 400, 400, 400, 429]


def test_rate_limit_on_normal_login_still_works():
    sara = login("sara", "green-tiger-lake")
    assert sara.get("/bookings").status_code == 200


def test_csrf_on_every_form_needs_a_token():
    boss = login("manager", "welcome-to-restaurant")
    for page in ["/register", "/login", "/logout", "/book", "/cancel",
                 "/manager/add", "/manager/remove"]:
        r = boss.post(page)
        assert r.status_code == 400
        assert b"Bad request." in r.data
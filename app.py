import logging
import os
import re
import sqlite3
from datetime import date, timedelta

from cryptography.fernet import Fernet
from dotenv import load_dotenv
from flask import Flask, redirect, render_template, request, session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.logger.setLevel(logging.INFO)

# Secrets come from .env, never from the code (Week 5)
load_dotenv()
SECRET_KEY = os.environ.get("SECRET_KEY")
PHONE_KEY = os.environ.get("PHONE_KEY")
if not SECRET_KEY or not PHONE_KEY:
    raise SystemExit("Missing secrets: check your .env file")
box = Fernet(PHONE_KEY)

# Secure session cookie (Week 6)
app.config["SECRET_KEY"] = SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(minutes=30)

app.config["DB"] = "restaurant.db"
TIMES = ["12:00", "14:00", "16:00", "18:00", "20:00", "22:00"]

# The 3 new concepts. For the demo: change True to False, then restart.
app.config["RBAC_ON"] = True
app.config["WTF_CSRF_ENABLED"] = True
app.config["RATE_LIMIT_ON"] = True

csrf = CSRFProtect(app)
limiter = Limiter(get_remote_address, app=app, storage_uri="memory://")


# ---------- small helper functions ----------

def run_sql(sql, values=[]):
    db = sqlite3.connect(app.config["DB"])
    db.row_factory = sqlite3.Row
    try:
        rows = db.execute(sql, values).fetchall()
        db.commit()
        return rows
    finally:
        db.close()


def error_page(code, message):
    return render_template("error.html", code=code, message=message), code


def good_date(text):
    # shape first, then meaning (Week 3)
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        return False
    try:
        return date.fromisoformat(text) >= date.today()
    except ValueError:
        return False


def is_blocked():
    # Role-based access control: only a manager may pass
    if app.config["RBAC_ON"] and session["role"] != "manager":
        app.logger.warning("DENIED: %s asked for a manager page", session["user"])
        return True
    return False


# ---------- one error page for everything (Week 4) ----------

@app.errorhandler(400)
def bad_request(e):
    return error_page(400, "Bad request.")


@app.errorhandler(404)
def not_found(e):
    return error_page(404, "Page not found.")


@app.errorhandler(405)
def wrong_method(e):
    return error_page(405, "This page cannot be opened like that.")


@app.errorhandler(429)
def too_many(e):
    app.logger.warning("Too many login tries")
    return error_page(429, "Too many tries. Wait one minute.")


@app.errorhandler(500)
def server_error(e):
    return error_page(500, "Something went wrong.")


# ---------- register, login, logout ----------

@app.route("/")
def home():
    return render_template("home.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    phone = request.form.get("phone", "")
    if not re.fullmatch(r"[a-z0-9]{3,20}", username):
        return error_page(400, "Username: 3 to 20 small letters or digits.")
    if not 15 <= len(password) <= 64:
        return error_page(400, "Password: 15 to 64 characters.")
    if not re.fullmatch(r"07[0-9]{9}", phone):
        return error_page(400, "Phone: 11 digits, starting with 07.")
    try:
        run_sql("INSERT INTO users VALUES (?, ?, ?, ?)",
                [username, generate_password_hash(password),
                 box.encrypt(phone.encode()).decode(), "customer"])
    except sqlite3.IntegrityError:
        return error_page(400, "Please choose another username.")
    app.logger.info("New customer: %s", username)
    return redirect("/login")


@app.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"],
               exempt_when=lambda: not app.config["RATE_LIMIT_ON"])
def login():
    if request.method == "GET":
        return render_template("login.html")
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    if not re.fullmatch(r"[a-z0-9]{3,20}", username) or len(password) > 64:
        return error_page(400, "Wrong username or password.")
    rows = run_sql("SELECT * FROM users WHERE username = ?", [username])
    if not rows or not check_password_hash(rows[0]["password"], password):
        app.logger.warning("Login failed for %s", username)
        return error_page(400, "Wrong username or password.")
    session.clear()
    session.permanent = True
    session["user"] = username
    session["role"] = rows[0]["role"]
    app.logger.info("Login: %s", username)
    return redirect("/")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect("/")


# ---------- customer pages ----------

@app.route("/tables")
def tables():
    if "user" not in session:
        return redirect("/login")
    day = request.args.get("date", str(date.today()))
    time = request.args.get("time", "18:00")
    if not good_date(day) or time not in TIMES:
        return error_page(400, "Choose a correct date and time.")
    free = run_sql("SELECT * FROM dining_tables WHERE id NOT IN "
                   "(SELECT table_id FROM bookings WHERE date = ? AND time = ?)",
                   [day, time])
    return render_template("tables.html", free=free, day=day, time=time, times=TIMES)


@app.route("/book", methods=["POST"])
def book():
    if "user" not in session:
        return redirect("/login")
    table_id = request.form.get("table_id", "")
    day = request.form.get("date", "")
    time = request.form.get("time", "")
    if not re.fullmatch(r"[0-9]{1,4}", table_id):
        return error_page(400, "Wrong table number.")
    if not good_date(day) or time not in TIMES:
        return error_page(400, "Choose a correct date and time.")
    if not run_sql("SELECT id FROM dining_tables WHERE id = ?", [table_id]):
        return error_page(404, "No such table.")
    try:
        run_sql("INSERT INTO bookings (username, table_id, date, time) VALUES (?, ?, ?, ?)",
                [session["user"], table_id, day, time])
    except sqlite3.IntegrityError:
        return error_page(400, "This table is already booked.")
    app.logger.info("Table %s booked by %s", table_id, session["user"])
    return redirect("/bookings")


@app.route("/bookings")
def bookings():
    if "user" not in session:
        return redirect("/login")
    rows = run_sql("SELECT * FROM bookings WHERE username = ?", [session["user"]])
    return render_template("bookings.html", rows=rows)


@app.route("/cancel", methods=["POST"])
def cancel():
    if "user" not in session:
        return redirect("/login")
    booking_id = request.form.get("booking_id", "")
    if not re.fullmatch(r"[0-9]{1,6}", booking_id):
        return error_page(400, "Wrong booking number.")
    rows = run_sql("SELECT * FROM bookings WHERE id = ?", [booking_id])
    if not rows:
        return error_page(404, "No such booking.")
    # Does this user own this booking? (Week 2) A manager may cancel any booking.
    if rows[0]["username"] != session["user"] and session["role"] != "manager":
        app.logger.warning("DENIED: %s asked for booking %s", session["user"], booking_id)
        return error_page(403, "Forbidden.")
    run_sql("DELETE FROM bookings WHERE id = ?", [booking_id])
    app.logger.info("Booking %s cancelled by %s", booking_id, session["user"])
    if session["role"] == "manager":
        return redirect("/manager")
    return redirect("/bookings")


# ---------- manager pages ----------

@app.route("/manager")
def manager():
    if "user" not in session:
        return redirect("/login")
    if is_blocked():
        return error_page(403, "Forbidden.")
    tables = run_sql("SELECT * FROM dining_tables")
    rows = run_sql("SELECT bookings.*, users.phone FROM bookings "
                   "JOIN users ON users.username = bookings.username")
    all_bookings = []
    for r in rows:
        phone = box.decrypt(r["phone"]).decode()
        all_bookings.append({"id": r["id"], "username": r["username"], "phone": phone,
                             "table_id": r["table_id"], "date": r["date"], "time": r["time"]})
    return render_template("manager.html", tables=tables, bookings=all_bookings)


@app.route("/manager/add", methods=["POST"])
def add_table():
    if "user" not in session:
        return redirect("/login")
    if is_blocked():
        return error_page(403, "Forbidden.")
    seats = request.form.get("seats", "")
    if not re.fullmatch(r"[0-9]{1,2}", seats) or not 1 <= int(seats) <= 20:
        return error_page(400, "Seats must be 1 to 20.")
    run_sql("INSERT INTO dining_tables (seats) VALUES (?)", [seats])
    app.logger.info("Table added by %s", session["user"])
    return redirect("/manager")


@app.route("/manager/remove", methods=["POST"])
def remove_table():
    if "user" not in session:
        return redirect("/login")
    if is_blocked():
        return error_page(403, "Forbidden.")
    table_id = request.form.get("table_id", "")
    if not re.fullmatch(r"[0-9]{1,4}", table_id):
        return error_page(400, "Wrong table number.")
    if run_sql("SELECT id FROM bookings WHERE table_id = ?", [table_id]):
        return error_page(400, "This table has bookings. Cancel them first.")
    run_sql("DELETE FROM dining_tables WHERE id = ?", [table_id])
    app.logger.info("Table %s removed by %s", table_id, session["user"])
    return redirect("/manager")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

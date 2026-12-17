import sqlite3
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

from app import app, box


def make_database():
    db = sqlite3.connect(app.config["DB"])
    db.execute("DROP TABLE IF EXISTS users")
    db.execute("DROP TABLE IF EXISTS dining_tables")
    db.execute("DROP TABLE IF EXISTS bookings")
    db.execute("CREATE TABLE users (username TEXT PRIMARY KEY, password, phone, role)")
    db.execute("CREATE TABLE dining_tables (id INTEGER PRIMARY KEY, seats INTEGER)")
    # UNIQUE: the same table cannot be booked twice at the same date and time
    db.execute("CREATE TABLE bookings (id INTEGER PRIMARY KEY, username, "
               "table_id INTEGER, date, time, UNIQUE (table_id, date, time))")

    # Invented people and phone numbers
    users = [
        ("sara", "green-tiger-lake", "07500000001", "customer"),
        ("ali", "yellow-piano-road", "07500000002", "customer"),
        ("manager", "welcome-to-restaurant", "07500000003", "manager"),
    ]
    for name, password, phone, role in users:
        db.execute("INSERT INTO users VALUES (?, ?, ?, ?)",
                   [name, generate_password_hash(password),
                    box.encrypt(phone.encode()).decode(), role])

    db.executemany("INSERT INTO dining_tables (seats) VALUES (?)", [(2,), (4,), (4,), (6,)])

    tomorrow = str(date.today() + timedelta(days=1))
    db.execute("INSERT INTO bookings VALUES (1, 'sara', 1, ?, '18:00')", [tomorrow])
    db.execute("INSERT INTO bookings VALUES (2, 'ali', 2, ?, '20:00')", [tomorrow])
    db.commit()
    db.close()


if __name__ == "__main__":
    make_database()
    print("restaurant.db is ready.")

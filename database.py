# database.py
import sqlite3
import logging
import json

DATABASE_NAME = "shop_bot.db"

def db_connect():
    return sqlite3.connect(DATABASE_NAME, check_same_thread=False)

def create_tables():
    conn = db_connect()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE NOT NULL, username TEXT,
            language_code TEXT DEFAULT 'en', referral_code TEXT UNIQUE,
            referred_by INTEGER, discount REAL DEFAULT 0
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT, category_id INTEGER NOT NULL,
            name TEXT NOT NULL, description TEXT, price REAL NOT NULL, photo_id TEXT,
            FOREIGN KEY (category_id) REFERENCES categories (id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cart (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL, quantity INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (user_id),
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
    """)
    cursor.execute("CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY)")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            cart_details TEXT NOT NULL, total_price REAL NOT NULL,
            cheque_photo_id TEXT, status TEXT NOT NULL DEFAULT 'pending'
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS promo_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE NOT NULL,
            discount_percent REAL NOT NULL, uses_left INTEGER NOT NULL
        )
    """)
    conn.commit()
    conn.close()
    logging.info("Database tables created or verified successfully.")

def get_user_lang(user_id):
    conn = db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT language_code FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result[0] if result else 'en'

def set_user_lang(user_id, lang_code):
    conn = db_connect()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET language_code = ? WHERE user_id = ?", (lang_code, user_id))
    conn.commit()
    conn.close()

def get_multilang_text(json_text, lang_code):
    try:
        data = json.loads(json_text)
        return data.get(lang_code, data.get('en', ''))
    except (json.JSONDecodeError, TypeError):
        return ""

def get_admins():
    conn = db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM admins")
    admins = cursor.fetchall()
    conn.close()
    return [admin[0] for admin in admins]

def is_admin(user_id: int) -> bool:
    return user_id in get_admins()
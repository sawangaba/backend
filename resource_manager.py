import sqlite3
import json
import datetime

import os
import hashlib
import shutil

STORAGE_DIR = "storage"
USERS_DB = "users.db"

class ResourceManager:
    def __init__(self):
        if not os.path.exists(STORAGE_DIR):
            os.makedirs(STORAGE_DIR)
        self.init_global_db()

    def init_global_db(self):
        conn = sqlite3.connect(USERS_DB)
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS users
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE, password TEXT)''')
        try:
            c.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'employee'")
        except sqlite3.OperationalError:
            pass # Column already exists
        conn.commit()
        conn.close()

    def get_user_db_path(self, user_id):
        user_dir = os.path.join(STORAGE_DIR, f"user_{user_id}")
        if not os.path.exists(user_dir):
            os.makedirs(user_dir)
        return os.path.join(user_dir, "data.db")

    def init_user_db(self, user_id):
        db_path = self.get_user_db_path(user_id)
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS bookings
                     (id INTEGER PRIMARY KEY, name TEXT, time TEXT, guests INTEGER, status TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS staff
                     (id INTEGER PRIMARY KEY, name TEXT, role TEXT, status TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS posts
                     (id INTEGER PRIMARY KEY, content TEXT, platform TEXT, status TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        c.execute('''CREATE TABLE IF NOT EXISTS user_data
                     (id INTEGER PRIMARY KEY, business_name TEXT, location TEXT, menu_items TEXT, staff_list TEXT, monthly_expenses TEXT, additional_info TEXT)''')
        conn.commit()
        conn.close()
        self.seed_user_data(user_id)

    def seed_user_data(self, user_id):
        db_path = self.get_user_db_path(user_id)
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        c.execute("SELECT count(*) FROM bookings")
        if c.fetchone()[0] == 0:
            bookings = [
                ("John Doe", "19:00", 4, "Confirmed"),
                ("Alice Smith", "20:30", 2, "Pending")
            ]
            c.executemany("INSERT INTO bookings (name, time, guests, status) VALUES (?, ?, ?, ?)", bookings)
            conn.commit()
        conn.close()

    # --- Auth ---
    def create_user(self, email, password, role="employee"):
        conn = sqlite3.connect(USERS_DB)
        c = conn.cursor()
        try:
            hashed = hashlib.sha256(password.encode()).hexdigest()
            c.execute("INSERT INTO users (email, password, role) VALUES (?, ?, ?)", (email, hashed, role))
            user_id = c.lastrowid
            conn.commit()
            self.init_user_db(user_id)
            return {"id": user_id, "email": email, "role": role}
        except sqlite3.IntegrityError:
            return None
        finally:
            conn.close()

    def verify_user(self, email, password):
        conn = sqlite3.connect(USERS_DB)
        c = conn.cursor()
        hashed = hashlib.sha256(password.encode()).hexdigest()
        c.execute("SELECT id, email, role FROM users WHERE email=? AND password=?", (email, hashed))
        row = c.fetchone()
        conn.close()
        if row:
            return {"id": row[0], "email": row[1], "role": row[2]}
        return None

    # --- Data Access ---
    def get_bookings(self, user_id):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        c = conn.cursor()
        c.execute("SELECT * FROM bookings")
        rows = c.fetchall()
        conn.close()
        return [{"id": r[0], "name": r[1], "time": r[2], "guests": r[3], "status": r[4]} for r in rows]

    def get_staff(self, user_id):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        c = conn.cursor()
        c.execute("SELECT * FROM staff")
        rows = c.fetchall()
        conn.close()
        return [{"id": r[0], "name": r[1], "role": r[2], "status": r[3]} for r in rows]

    def create_post(self, user_id, content, platform="Instagram"):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        c = conn.cursor()
        c.execute("INSERT INTO posts (content, platform, status) VALUES (?, ?, ?)", (content, platform, "Published"))
        conn.commit()
        conn.close()
        return True

    def save_user_data(self, user_id, data):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        c = conn.cursor()
        c.execute("SELECT id FROM user_data LIMIT 1")
        row = c.fetchone()
        
        if row:
            c.execute("""UPDATE user_data 
                         SET business_name=?, location=?, menu_items=?, staff_list=?, monthly_expenses=?, additional_info=?
                         WHERE id=?""", 
                      (data.get('business_name'), data.get('location'), data.get('menu_items'), 
                       data.get('staff_list'), data.get('monthly_expenses'), data.get('additional_info'), row[0]))
        else:
            c.execute("""INSERT INTO user_data 
                         (business_name, location, menu_items, staff_list, monthly_expenses, additional_info)
                         VALUES (?, ?, ?, ?, ?, ?)""",
                      (data.get('business_name'), data.get('location'), data.get('menu_items'), 
                       data.get('staff_list'), data.get('monthly_expenses'), data.get('additional_info')))
        conn.commit()
        conn.close()
        return True

    def get_user_data(self, user_id):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT * FROM user_data LIMIT 1")
        row = c.fetchone()
        conn.close()
        return dict(row) if row else {}

    # --- Admin Methods ---
    def get_all_users(self):
        conn = sqlite3.connect(USERS_DB)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT id, email, role FROM users")
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def update_user(self, user_id, email, password, role):
        conn = sqlite3.connect(USERS_DB)
        c = conn.cursor()
        if password:
            hashed_pw = hashlib.sha256(password.encode()).hexdigest()
            c.execute("UPDATE users SET email = ?, password = ?, role = ? WHERE id = ?", (email, hashed_pw, role, user_id))
        else:
            c.execute("UPDATE users SET email = ?, role = ? WHERE id = ?", (email, role, user_id))
        conn.commit()
        conn.close()

    def delete_user(self, user_id):
        # 1. Delete from global DB
        conn = sqlite3.connect(USERS_DB)
        c = conn.cursor()
        c.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        conn.close()

        # 2. Delete storage directory
        user_dir = os.path.join(STORAGE_DIR, f"user_{user_id}")
        if os.path.exists(user_dir):
            try:
                shutil.rmtree(user_dir)
            except Exception as e:
                print(f"Error deleting user directory: {e}")

    # --- DB Viewer ---
    def get_all_tables(self, user_id):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        c = conn.cursor()
        c.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [r[0] for r in c.fetchall()]
        conn.close()
        return tables

    def get_table_data(self, user_id, table_name):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        try:
            c.execute(f"SELECT * FROM {table_name}")
            rows = [dict(row) for row in c.fetchall()]
            return rows
        except:
            return []
        finally:
            conn.close()

    def empty_table(self, user_id, table_name):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        c = conn.cursor()
        try:
            c.execute(f"DELETE FROM {table_name}")
            conn.commit()
            return True
        except:
            return False
        finally:
            conn.close()

    def insert_row(self, user_id, table_name, row_data):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        c = conn.cursor()
        cols = ", ".join(row_data.keys())
        placeholders = ", ".join(["?"] * len(row_data))
        values = tuple(row_data.values())
        try:
            c.execute(f"INSERT INTO {table_name} ({cols}) VALUES ({placeholders})", values)
            conn.commit()
            return True
        except Exception as e:
            print("Insert error:", e)
            return False
        finally:
            conn.close()

    def update_row(self, user_id, table_name, row_id, row_data):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        c = conn.cursor()
        if "id" in row_data:
            del row_data["id"]
        set_clause = ", ".join([f"{k}=?" for k in row_data.keys()])
        values = tuple(row_data.values()) + (row_id,)
        try:
            c.execute(f"UPDATE {table_name} SET {set_clause} WHERE id=?", values)
            conn.commit()
            return True
        except Exception as e:
            print("Update error:", e)
            return False
        finally:
            conn.close()

    def delete_row(self, user_id, table_name, row_id):
        conn = sqlite3.connect(self.get_user_db_path(user_id))
        c = conn.cursor()
        try:
            c.execute(f"DELETE FROM {table_name} WHERE id=?", (row_id,))
            conn.commit()
            return True
        except Exception as e:
            print("Delete error:", e)
            return False
        finally:
            conn.close()

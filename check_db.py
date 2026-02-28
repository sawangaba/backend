import sqlite3
import traceback

try:
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute("PRAGMA table_info(users)")
    print("Schema:", c.fetchall())
    
    # Try adding role if missing
    try:
        c.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'employee'")
        print("Column added successfully.")
    except Exception as e:
        print("Alter error:", e)
        
    conn.commit()
    conn.close()
except Exception as e:
    traceback.print_exc()

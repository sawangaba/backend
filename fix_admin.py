import sqlite3

try:
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute("UPDATE users SET role='manager' WHERE email='admin'")
    conn.commit()
    print("Admin updated.")
except Exception as e:
    print(e)
finally:
    conn.close()

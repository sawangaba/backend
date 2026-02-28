import sqlite3
import json
import datetime

def init_db():
    conn = sqlite3.connect('ai_manager.db')
    c = conn.cursor()

    # Clear old tables if they exist to start fresh
    c.executescript('''
        DROP TABLE IF EXISTS notifications;
        DROP TABLE IF EXISTS tasks;
        DROP TABLE IF EXISTS inventory;
        DROP TABLE IF EXISTS messages;
        DROP TABLE IF EXISTS employees;
    ''')

    # Create tables based on schema request
    c.executescript('''
        CREATE TABLE employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            role TEXT NOT NULL
        );

        CREATE TABLE messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            thread_id TEXT NOT NULL,
            sender_id INTEGER NOT NULL,
            message_text TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(sender_id) REFERENCES employees(id)
        );

        CREATE TABLE inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assignee_id INTEGER,
            title TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            priority TEXT DEFAULT 'normal',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(assignee_id) REFERENCES employees(id)
        );

        CREATE TABLE notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target_user TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            is_read BOOLEAN DEFAULT 0,
            urgency TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    
    # 1. Fill employees table using the 'employees' array and 'roles' setup dictionary
    # The setup references 'sawan' and 'kiran'
    employees_data = [
        ("sawan", "employee"),
        ("kiran", "employee"),
        ("Manager User", "manager"),
        ("Owner User", "owner")
    ]
    c.executemany("INSERT INTO employees (name, role) VALUES (?, ?)", employees_data)
    
    # Get Employee IDs for FK mapping
    c.execute("SELECT id, name FROM employees")
    emp_map = {name: emp_id for emp_id, name in c.fetchall()}

    # 2. Add some dummy inventory based on the "memory node for stock" concept
    # "collector-1772250286350" asks "is anything running low?" regarding "stock"
    inventory_data = [
        ("tomatoes", 15, datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("beef patties", 30, datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("lettuce", 5, datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")), # running low simulation
        ("buns", 50, datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    ]
    c.executemany("INSERT INTO inventory (item_name, quantity, last_updated) VALUES (?, ?, ?)", inventory_data)

    # 3. Add an example message memory simulation
    # Based on trigger-1772250576399: "employee wants something" routed into Memory
    messages_data = [
        ("thread_stock_check", emp_map["sawan"], "We are running low on lettuce.", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    ]
    c.executemany("INSERT INTO messages (thread_id, sender_id, message_text, timestamp) VALUES (?, ?, ?, ?)", messages_data)

    # 4. Add Tasks mapping
    # action-1772250053226 Ask sawan, collector-1772250286350 "is anything running low" target sawan
    tasks_data = [
        (emp_map["sawan"], "Check stock inventory - Daily 9 pm", "pending", "high", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    ]
    c.executemany("INSERT INTO tasks (assignee_id, title, status, priority, created_at) VALUES (?, ?, ?, ?, ?)", tasks_data)

    # 5. Add Notification
    # As per decision node (if something running low) -> action (inform Business Owner) -> channel (Critical Notification)
    notifications_data = [
        ("Business Owner", "Stock Alert", "Lettuce is running critically low!", False, "Critical", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    ]
    c.executemany("INSERT INTO notifications (target_user, title, message, is_read, urgency, timestamp) VALUES (?, ?, ?, ?, ?, ?)", notifications_data)

    conn.commit()
    conn.close()
    print("Successfully initialized ai_manager.db with requested schema and data mapping!")

if __name__ == "__main__":
    init_db()

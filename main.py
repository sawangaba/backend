from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from ai_service import AIService
from resource_manager import ResourceManager
import sqlite3
import hashlib
import re

app = FastAPI()

# 2️⃣ Add CORS middleware BEFORE defining routes
origins = [
    "https://frontend-umber-nu-83.vercel.app/",  # Vercel frontend
    "http://localhost:3000",             # local dev
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,      # allowed origins
    allow_credentials=True,     
    allow_methods=["*"],        # allow all HTTP methods: GET, POST, etc.
    allow_headers=["*"],        # allow all headers
)


ai_service = AIService()
resource_manager = ResourceManager()

class ChatRequest(BaseModel):
    message: str

class EmployeeMessageRequest(BaseModel):
    sender_name: str
    message_text: str
    thread_id: str = "general_chat"

class AdRequest(BaseModel):
    prompt: str

class AuthRequest(BaseModel):
    email: str
    password: str
    role: str = "employee"

class UserData(BaseModel):
    business_name: str
    location: str
    menu_items: str
    staff_list: str
    monthly_expenses: str
    additional_info: str

class UpdateUserRequest(BaseModel):
    email: str
    password: str = ""
    role: str = "employee"

@app.post("/api/signup")
def signup(request: AuthRequest):
    user = resource_manager.create_user(request.email, request.password, request.role)
    if not user:
        raise HTTPException(status_code=400, detail="Email already exists")
    return user

@app.post("/api/login")
def login(request: AuthRequest):
    user = resource_manager.verify_user(request.email, request.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return user

@app.post("/api/chat")
async def chat(request: ChatRequest, user_id: int = 1): # Default to 1 for now if not sent
    # AI decides what panels to show
    response = await ai_service.generate_agent_plan(request.message)
    
    # Enrich panel data from DB if needed
    if "panels" in response:
        for panel in response["panels"]:
            if panel["type"] == "bookings":
                panel["data"] = resource_manager.get_bookings(user_id)
            elif panel["type"] == "staff":
                panel["data"] = resource_manager.get_staff(user_id)
                
    return response

@app.post("/api/employee/chat")
async def employee_chat(request: ChatRequest):
    # This will receive more complex instructions later
    try:
        # Placeholder for AI logic
        # For now, we just return a static response as requested
        return {
            "message": "I am having difficulty connecting to my main processing unit, but I can still assist with localized tasks.",
            "status": "partial_offline"
        }
    except Exception:
        return {
            "message": "i am having difficulty connecting",
            "status": "error"
        }

@app.post("/api/employee/message")
async def process_employee_message(request: EmployeeMessageRequest):
    conn = sqlite3.connect('ai_manager.db')
    c = conn.cursor()
    
    # Resolve the sender_id from the submitted string name
    c.execute("SELECT id FROM employees WHERE name COLLATE NOCASE = ?", (request.sender_name,))
    row = c.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Employee '{request.sender_name}' not found in registry.")
    
    sender_id = row[0]
    
    # 1. Store the message physically in memory
    c.execute("INSERT INTO messages (thread_id, sender_id, message_text) VALUES (?, ?, ?)",
              (request.thread_id, sender_id, request.message_text))
    
    msg_lower = request.message_text.lower()
    response_msg = "Message routed."

    # 2. Dynamic AI Logic check
    # Fetch all inventory items to dynamically match tokens
    c.execute("SELECT item_name FROM inventory")
    inventory_items = [row[0].lower() for row in c.fetchall()]
    
    matched_item = None
    for item in inventory_items:
        if item in msg_lower:
            matched_item = item
            break
            
    if matched_item:
        # Extract numerical quantity using regex
        numbers = re.findall(r'\d+', msg_lower)
        qty = int(numbers[0]) if numbers else 0
        
        # Action 1: Update Memory (Inventory Node) dynamically
        c.execute("UPDATE inventory SET quantity = ?, last_updated = CURRENT_TIMESTAMP WHERE item_name COLLATE NOCASE = ?", (qty, matched_item))
        
        # Action 2: Trigger Notification (Channel Node -> Owner)
        c.execute("INSERT INTO notifications (target_user, title, message, is_read, urgency) VALUES (?, ?, ?, ?, ?)",
                  ("owner", "System Stock Alert", f"Low stock alert: {matched_item.capitalize()} at {qty}", False, "Critical"))
        
        # Action 3: Generate System Task (Action Node)
        # Find an owner or manager to assign the task to
        c.execute("SELECT id FROM employees WHERE role IN ('owner', 'manager') ORDER BY id ASC LIMIT 1")
        mgr_row = c.fetchone()
        mgr_id = mgr_row[0] if mgr_row else sender_id # fallback to sender
        
        c.execute("INSERT INTO tasks (assignee_id, title, status, priority) VALUES (?, ?, ?, ?)",
                  (mgr_id, f"Order more {matched_item.capitalize()}", "pending", "high"))
        
        response_msg = f"Understood {request.sender_name}. I have updated the inventory for {matched_item}, triggered a critical alert to the owner, and created a high priority restock task."

    # Direct messaging to owner check
    elif "message owner" in msg_lower or "notify owner" in msg_lower:
        # Check if priority is stated
        urgency = "High" # Default if none matched
        if "critical" in msg_lower:
            urgency = "Critical"
        elif "normal" in msg_lower:
            urgency = "Normal"
        elif "low" in msg_lower:
            urgency = "Low"
            
        c.execute("INSERT INTO notifications (target_user, title, message, is_read, urgency) VALUES (?, ?, ?, ?, ?)",
                  ("owner", f"Message from {request.sender_name}", request.message_text, False, urgency))
                  
        response_msg = f"Message sent directly to the owner with {urgency} priority."

    # 3. Store AI reply
    c.execute("INSERT INTO employees (name, role) SELECT 'AI Manager', 'system' WHERE NOT EXISTS (SELECT 1 FROM employees WHERE name = 'AI Manager')")
    c.execute("SELECT id FROM employees WHERE name = 'AI Manager'")
    sys_id = c.fetchone()[0]
    c.execute("INSERT INTO messages (thread_id, sender_id, message_text) VALUES (?, ?, ?)",
              (request.thread_id, sys_id, response_msg))

    conn.commit()
    conn.close()
    
    return {"status": "success", "message": response_msg}

@app.get("/api/employee/messages")
async def get_employee_messages(thread_id: str = "general_chat", limit: int = 50):
    conn = sqlite3.connect('ai_manager.db')
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute('''
        SELECT m.id, m.thread_id, e.name as sender_name, m.message_text, m.timestamp
        FROM messages m
        JOIN employees e ON m.sender_id = e.id
        WHERE m.thread_id = ?
        ORDER BY m.timestamp ASC
        LIMIT ?
    ''', (thread_id, limit))
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]


@app.post("/api/generate-ad")
async def generate_ad(request: AdRequest):
    content = await ai_service.generate_ad_content(request.prompt)
    return {"content": content}

@app.post("/api/publish-ad")
def publish_ad(request: AdRequest, user_id: int = 1):
    resource_manager.create_post(user_id, request.prompt)
    return {"status": "success"}

@app.post("/api/user-data")
def save_user_data(data: UserData, user_id: int):
    resource_manager.save_user_data(user_id, data.dict())
    return {"status": "success"}

@app.get("/api/user-data")
def get_user_data(user_id: int):
    return resource_manager.get_user_data(user_id)

# --- AI Manager / Tasks / Notifications Endpoints ---
@app.get("/api/owner/tasks")
async def get_owner_tasks():
    conn = sqlite3.connect('ai_manager.db')
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute('''
        SELECT t.id, t.title, t.status, t.priority, t.created_at, e.name as assignee
        FROM tasks t
        LEFT JOIN employees e ON t.assignee_id = e.id
        ORDER BY t.created_at DESC
    ''')
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.get("/api/employee/tasks")
async def get_employee_tasks(employee_name: str = "sawan"):
    conn = sqlite3.connect('ai_manager.db')
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute('''
        SELECT t.id, t.title, t.status, t.priority, t.created_at, e.name as assignee
        FROM tasks t
        JOIN employees e ON t.assignee_id = e.id
        WHERE e.name COLLATE NOCASE = ?
        ORDER BY t.created_at DESC
    ''', (employee_name,))
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

class TaskUpdateRequest(BaseModel):
    status: str

@app.put("/api/tasks/{task_id}")
async def update_task_status(task_id: int, request: TaskUpdateRequest):
    conn = sqlite3.connect('ai_manager.db')
    c = conn.cursor()
    c.execute("UPDATE tasks SET status = ? WHERE id = ?", (request.status, task_id))
    conn.commit()
    conn.close()
    return {"status": "success"}

@app.get("/api/owner/notifications")
async def get_owner_notifications():
    conn = sqlite3.connect('ai_manager.db')
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute('''
        SELECT id, target_user, title, message, is_read, urgency, timestamp
        FROM notifications
        WHERE target_user COLLATE NOCASE = 'owner'
        ORDER BY timestamp DESC
    ''')
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.put("/api/owner/notifications/{notif_id}/read")
async def mark_notification_read(notif_id: int):
    conn = sqlite3.connect('ai_manager.db')
    c = conn.cursor()
    c.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
    conn.commit()
    conn.close()
    return {"status": "success"}

# --- Admin Endpoints ---
@app.get("/api/admin/users")
async def get_all_users():
    return resource_manager.get_all_users()

@app.put("/api/admin/user/{user_id}")
async def update_user(user_id: int, request: UpdateUserRequest):
    try:
        resource_manager.update_user(user_id, request.email, request.password, request.role)
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/admin/user/{user_id}")
async def delete_user(user_id: int):
    try:
        resource_manager.delete_user(user_id)
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- DB Viewer Endpoints ---
@app.get("/api/db/tables")
def get_tables(user_id: int):
    return resource_manager.get_all_tables(user_id)

@app.get("/api/db/table/{name}")
def get_table_data(name: str, user_id: int):
    return resource_manager.get_table_data(user_id, name)

@app.delete("/api/db/table/{name}")
def empty_table(name: str, user_id: int):
    success = resource_manager.empty_table(user_id, name)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to empty table")
    return {"status": "success"}

@app.post("/api/db/table/{name}/row")
def insert_table_row(name: str, user_id: int, row_data: dict):
    success = resource_manager.insert_row(user_id, name, row_data)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to insert row")
    return {"status": "success"}

@app.put("/api/db/table/{name}/row/{row_id}")
def update_table_row(name: str, row_id: int, user_id: int, row_data: dict):
    success = resource_manager.update_row(user_id, name, row_id, row_data)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to update row")
    return {"status": "success"}

@app.delete("/api/db/table/{name}/row/{row_id}")
def delete_table_row(name: str, row_id: int, user_id: int):
    success = resource_manager.delete_row(user_id, name, row_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete row")
    return {"status": "success"}

# Seed Admin User
@app.on_event("startup")
async def startup_event():
    # Check if admin exists, if not create
    conn = sqlite3.connect("users.db")
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE email='admin'")
    if not c.fetchone():
        hashed = hashlib.sha256("admin".encode()).hexdigest()
        c.execute("INSERT INTO users (email, password, role) VALUES (?, ?, ?)", ("admin", hashed, "manager"))
        conn.commit()
    conn.close()

@app.get("/")
def read_root():
    return {"message": "Jarvis AI Backend Running"}

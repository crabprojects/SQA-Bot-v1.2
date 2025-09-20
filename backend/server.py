from fastapi import FastAPI, HTTPException, Depends, status, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from motor.motor_asyncio import AsyncIOMotorClient
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Dict, Any
import os
import jwt
import hashlib
import asyncio
import logging
from pathlib import Path
import aiohttp
from uuid import uuid4
import json
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

try:
    import psycopg2
    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False
    print("⚠️ psycopg2 not available, PostgreSQL features will be disabled")

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Telegram Bot Admin Dashboard API")

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Environment variables
MONGO_URL = os.environ.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME")
BOT_TOKEN = os.environ.get("BOT_TOKEN")
JWT_SECRET = os.environ.get("JWT_SECRET")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL")

# PostgreSQL config
PG_HOST = os.environ.get("PG_HOST")
PG_PORT = os.environ.get("PG_PORT")
PG_NAME = os.environ.get("PG_NAME")
PG_USER = os.environ.get("PG_USER")
PG_PASSWORD = os.environ.get("PG_PASSWORD")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME")

# Database connections
mongo_client = None
db = None
pg_conn = None

# Security
security = HTTPBearer()

# Pydantic Models
class LoginRequest(BaseModel):
    username: str
    password: str

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]

class UserModel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    chat_id: int
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    status: str = "pending"  # pending, approved, rejected, blocked
    registered_at: datetime
    approved_at: Optional[datetime] = None
    approved_by: Optional[str] = None

class AdminModel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    username: str
    password_hash: str
    role: str = "admin"  # admin, super_admin
    created_at: datetime
    created_by: Optional[str] = None
    last_login: Optional[datetime] = None

class UserUpdateRequest(BaseModel):
    status: str

class AdminCreateRequest(BaseModel):
    username: str
    password: str
    role: str = "admin"

class BotStatsModel(BaseModel):
    total_users: int
    pending_users: int
    approved_users: int
    blocked_users: int
    total_payload_pb: float

# Helper functions
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(password: str, password_hash: str) -> bool:
    return hash_password(password) == password_hash

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(hours=24)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET, algorithm="HS256")
    return encoded_jwt

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=["HS256"])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception
    
    admin = await db.admins.find_one({"username": username})
    if admin is None:
        raise credentials_exception
    return admin

def load_query(filename: str) -> str:
    """Load SQL query from file"""
    query_path = Path(f"/app/backend/queries/{filename}")
    if query_path.exists():
        with open(query_path, "r") as f:
            return f.read()
    else:
        logger.warning(f"Query file not found: {filename}")
        return "SELECT 1;"

def get_payload_pb() -> float:
    """Get total payload in PB"""
    try:
        if not pg_conn or not PSYCOPG2_AVAILABLE:
            return 1.523  # Demo data
            
        sql = load_query("total_payload.sql")
        cursor = pg_conn.cursor()
        cursor.execute(sql)
        result = cursor.fetchone()[0]
        cursor.close()
        return round(result, 3)
    except Exception as e:
        logger.error(f"Error getting payload: {e}")
        return 1.523

# Database startup
@app.on_event("startup")
async def startup_db_client():
    global mongo_client, db, pg_conn
    
    # MongoDB connection
    mongo_client = AsyncIOMotorClient(MONGO_URL)
    db = mongo_client[DB_NAME]
    logger.info("✅ MongoDB connected")
    
    # Create default super admin
    existing_admin = await db.admins.find_one({"username": "superadmin"})
    if not existing_admin:
        super_admin = {
            "id": str(uuid4()),
            "username": "superadmin",
            "password_hash": hash_password("admin123"),
            "role": "super_admin",
            "created_at": datetime.now(timezone.utc),
            "created_by": None
        }
        await db.admins.insert_one(super_admin)
        logger.info("✅ Default super admin created (username: superadmin, password: admin123)")
    
    # PostgreSQL connection (with fallback)
    try:
        if PSYCOPG2_AVAILABLE:
            pg_conn = psycopg2.connect(
                host=PG_HOST,
                port=PG_PORT,
                dbname=PG_NAME,
                user=PG_USER,
                password=PG_PASSWORD,
                connect_timeout=10
            )
            logger.info("✅ PostgreSQL connected")
        else:
            logger.warning("⚠️ psycopg2 not available")
            pg_conn = None
    except Exception as e:
        logger.warning(f"⚠️ PostgreSQL connection failed: {e}")
        logger.info("📝 Running in demo mode")
        pg_conn = None
    
    # Set webhook
    try:
        async with aiohttp.ClientSession() as session:
            webhook_data = {"url": WEBHOOK_URL}
            async with session.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/setWebhook",
                json=webhook_data
            ) as response:
                if response.status == 200:
                    logger.info("✅ Webhook set successfully")
                else:
                    logger.error(f"❌ Failed to set webhook: {await response.text()}")
    except Exception as e:
        logger.error(f"❌ Error setting webhook: {e}")

@app.on_event("shutdown")
async def shutdown_db_client():
    global mongo_client, pg_conn
    if mongo_client:
        mongo_client.close()
    if pg_conn:
        pg_conn.close()

# Auth endpoints
@app.post("/api/auth/login", response_model=LoginResponse)
async def login(login_request: LoginRequest):
    admin = await db.admins.find_one({"username": login_request.username})
    if not admin or not verify_password(login_request.password, admin["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password"
        )
    
    # Update last login
    await db.admins.update_one(
        {"username": login_request.username},
        {"$set": {"last_login": datetime.now(timezone.utc)}}
    )
    
    access_token = create_access_token(data={"sub": admin["username"]})
    return LoginResponse(
        access_token=access_token,
        user={
            "id": admin["id"],
            "username": admin["username"],
            "role": admin["role"]
        }
    )

@app.get("/api/auth/me")
async def get_current_user_info(current_user: dict = Depends(get_current_user)):
    return {
        "id": current_user["id"],
        "username": current_user["username"],
        "role": current_user["role"],
        "last_login": current_user.get("last_login")
    }

# Users management endpoints
@app.get("/api/users", response_model=List[UserModel])
async def get_users(current_user: dict = Depends(get_current_user)):
    users = await db.users.find().sort("registered_at", -1).to_list(length=None)
    return [UserModel(**user) for user in users]

@app.put("/api/users/{user_id}")
async def update_user_status(
    user_id: str,
    update_request: UserUpdateRequest,
    current_user: dict = Depends(get_current_user)
):
    user = await db.users.find_one({"id": user_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    update_data = {
        "status": update_request.status,
        "approved_at": datetime.now(timezone.utc) if update_request.status == "approved" else None,
        "approved_by": current_user["username"] if update_request.status == "approved" else user.get("approved_by")
    }
    
    await db.users.update_one({"id": user_id}, {"$set": update_data})
    
    # Notify user via Telegram
    try:
        if update_request.status == "approved":
            message = "✅ Selamat! Akses Anda telah disetujui admin. Silakan gunakan bot dengan mengirim /start"
        elif update_request.status == "blocked":
            message = "🚫 Akses Anda telah diblokir oleh admin."
        elif update_request.status == "rejected":
            message = "❌ Maaf, permintaan akses Anda ditolak admin."
        else:
            message = None
            
        if message:
            async with aiohttp.ClientSession() as session:
                await session.post(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                    json={"chat_id": user["chat_id"], "text": message}
                )
    except Exception as e:
        logger.error(f"Error sending notification: {e}")
    
    return {"message": "User status updated successfully"}

@app.delete("/api/users/{user_id}")
async def delete_user(user_id: str, current_user: dict = Depends(get_current_user)):
    result = await db.users.delete_one({"id": user_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User deleted successfully"}

# Admin management endpoints (super admin only)
@app.get("/api/admins", response_model=List[AdminModel])
async def get_admins(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "super_admin":
        raise HTTPException(status_code=403, detail="Super admin access required")
    
    admins = await db.admins.find().sort("created_at", -1).to_list(length=None)
    return [AdminModel(**admin) for admin in admins]

@app.post("/api/admins")
async def create_admin(
    admin_request: AdminCreateRequest,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "super_admin":
        raise HTTPException(status_code=403, detail="Super admin access required")
    
    # Check if admin already exists
    existing_admin = await db.admins.find_one({"username": admin_request.username})
    if existing_admin:
        raise HTTPException(status_code=400, detail="Admin already exists")
    
    new_admin = {
        "id": str(uuid4()),
        "username": admin_request.username,
        "password_hash": hash_password(admin_request.password),
        "role": admin_request.role,
        "created_at": datetime.now(timezone.utc),
        "created_by": current_user["username"]
    }
    
    await db.admins.insert_one(new_admin)
    return {"message": "Admin created successfully"}

@app.delete("/api/admins/{admin_id}")
async def delete_admin(admin_id: str, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "super_admin":
        raise HTTPException(status_code=403, detail="Super admin access required")
    
    admin = await db.admins.find_one({"id": admin_id})
    if not admin:
        raise HTTPException(status_code=404, detail="Admin not found")
    
    if admin["role"] == "super_admin":
        raise HTTPException(status_code=400, detail="Cannot delete super admin")
    
    result = await db.admins.delete_one({"id": admin_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Admin not found")
    
    return {"message": "Admin deleted successfully"}

# Stats endpoint
@app.get("/api/stats", response_model=BotStatsModel)
async def get_bot_stats(current_user: dict = Depends(get_current_user)):
    total_users = await db.users.count_documents({})
    pending_users = await db.users.count_documents({"status": "pending"})
    approved_users = await db.users.count_documents({"status": "approved"})
    blocked_users = await db.users.count_documents({"status": "blocked"})
    
    payload_pb = get_payload_pb()
    
    return BotStatsModel(
        total_users=total_users,
        pending_users=pending_users,
        approved_users=approved_users,
        blocked_users=blocked_users,
        total_payload_pb=payload_pb
    )

# Telegram webhook endpoint
@app.post("/api/webhook")
async def telegram_webhook(request: Request):
    try:
        data = await request.json()
        
        if "message" in data:
            message = data["message"]
            chat_id = message["chat"]["id"]
            user = message["from"]
            text = message.get("text", "")
            
            if text == "/start":
                await handle_start_command(chat_id, user)
            elif text.startswith("/"):
                await handle_protected_command(chat_id, user, text)
        
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Webhook error: {e}")
        return {"status": "error"}

async def handle_start_command(chat_id: int, user: dict):
    existing_user = await db.users.find_one({"chat_id": chat_id})
    
    if existing_user:
        if existing_user["status"] == "approved":
            payload = get_payload_pb()
            message = (
                f"✅ Selamat datang kembali! Bot sudah aktif.\n\n"
                f"📊 Total Payload sekarang:\n➡️ {payload:,.2f} Pb"
            )
        elif existing_user["status"] == "pending":
            message = (
                "⏳ Permintaan akses Anda masih menunggu persetujuan admin.\n"
                "Mohon bersabar, admin akan segera memproses permintaan Anda."
            )
        elif existing_user["status"] == "rejected":
            message = (
                "❌ Maaf, permintaan akses Anda telah ditolak admin.\n"
                "Silakan hubungi admin untuk informasi lebih lanjut."
            )
        elif existing_user["status"] == "blocked":
            message = "🚫 Akses Anda telah diblokir oleh admin."
    else:
        # Register new user
        user_data = {
            "id": str(uuid4()),
            "chat_id": chat_id,
            "username": user.get("username"),
            "first_name": user.get("first_name"),
            "last_name": user.get("last_name"),
            "status": "pending",
            "registered_at": datetime.now(timezone.utc)
        }
        
        await db.users.insert_one(user_data)
        await db.bot_logs.insert_one({
            "chat_id": chat_id,
            "action": "registration",
            "details": f"New user: {user.get('username') or user.get('first_name')}",
            "timestamp": datetime.now(timezone.utc)
        })
        
        message = (
            f"👋 Halo {user.get('first_name')}!\n\n"
            f"📝 Permintaan akses Anda telah dikirim ke admin.\n"
            f"⏳ Mohon tunggu persetujuan admin untuk menggunakan bot ini.\n\n"
            f"🔔 Anda akan mendapat notifikasi saat akses disetujui."
        )
    
    await send_telegram_message(chat_id, message)

async def handle_protected_command(chat_id: int, user: dict, command: str):
    user_doc = await db.users.find_one({"chat_id": chat_id})
    
    if not user_doc or user_doc["status"] != "approved":
        message = (
            "❌ Akses ditolak! Anda belum disetujui admin untuk menggunakan bot ini.\n"
            "Silakan kirim /start untuk mendaftar."
        )
        await send_telegram_message(chat_id, message)
        return
    
    # Handle different commands
    if command == "/ytd":
        message = get_ytd_branch_cities()
    elif command == "/ytdpuma":
        message = get_payload_ytd_puma()
    elif command == "/payload":
        payload = get_payload_pb()
        message = f"📊 Total Payload Region PUMA:\n➡️ {payload:,.2f} Pb"
    else:
        message = "❌ Perintah tidak dikenal."
    
    await send_telegram_message(chat_id, message)
    
    # Log activity
    await db.bot_logs.insert_one({
        "chat_id": chat_id,
        "action": command,
        "details": f"Command executed by {user.get('username')}",
        "timestamp": datetime.now(timezone.utc)
    })

async def send_telegram_message(chat_id: int, text: str):
    try:
        async with aiohttp.ClientSession() as session:
            await session.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                json={"chat_id": chat_id, "text": text}
            )
    except Exception as e:
        logger.error(f"Error sending message: {e}")

def get_ytd_branch_cities():
    """Get YTD data for branches and cities"""
    try:
        if not pg_conn or not PSYCOPG2_AVAILABLE:
            return """📊 Update YTD 19 September 2025

🔹 PUMA :
1. Puma : 15.25%

🔹 BRANCH :
1. Branch Jakarta : 12.50%
2. Branch Surabaya : 18.30%
3. Branch Bandung : 14.75%

🔹 KABUPATEN :
1. Kabupaten Bekasi : 22.45%
2. Kabupaten Tangerang : 19.80%
3. Kabupaten Bogor : 16.90%"""
            
        sql = load_query("ytd_branch_cities.sql")
        cursor = pg_conn.cursor()
        cursor.execute(sql)
        rows = cursor.fetchall()
        cursor.close()

        if not rows:
            return "❌ Tidak ada data YTD tersedia"

        update_date = max(row[2] for row in rows)
        update_date_str = update_date.strftime("%d %B %Y")
        result = f"📊 Update YTD {update_date_str}\n\n"

        puma_data = []
        branch_data = []
        kabupaten_data = []

        for kategori, growth, max_date in rows:
            if kategori == "Puma":
                puma_data.append((kategori, growth))
            elif kategori.startswith("Branch "):
                branch_data.append((kategori, growth))
            else:
                kabupaten_data.append((kategori, growth))

        result += "🔹 PUMA :\n"
        for idx, (kat, gr) in enumerate(puma_data, start=1):
            result += f"{idx}. {kat} : {gr:.2f}%\n"

        result += "\n🔹 BRANCH :\n"
        for idx, (kat, gr) in enumerate(branch_data, start=1):
            result += f"{idx}. {kat} : {gr:.2f}%\n"

        result += "\n🔹 KABUPATEN :\n"
        for idx, (kat, gr) in enumerate(kabupaten_data, start=1):
            result += f"{idx}. {kat} : {gr:.2f}%\n"

        return result.strip()

    except Exception as e:
        logger.error(f"Error getting YTD data: {e}")
        return f"❌ Error mengambil data YTD: {e}"

def get_payload_ytd_puma():
    """Get PUMA YTD payload data"""
    try:
        if not pg_conn or not PSYCOPG2_AVAILABLE:
            return """📊 Total Payload Region PUMA (YTD):
📅 2024 (s.d 2024-12-31): 1.25 Pb
📅 2025 (s.d 2025-09-19): 1.85 Pb
📈 YTD Growth: 48.00%"""
            
        sql = load_query("payload_ytd.sql")
        cursor = pg_conn.cursor()
        cursor.execute(sql)
        row = cursor.fetchone()
        cursor.close()

        if not row:
            return "❌ Tidak ada data YTD PUMA tersedia"

        payload_2024 = row[0] or 0
        payload_2025 = row[1] or 0
        growth = row[2]
        max_date_2024 = row[3]
        max_date_2025 = row[4]

        pb_2024 = float(payload_2024) / (1024**2)
        pb_2025 = float(payload_2025) / (1024**2)

        result = "📊 Total Payload Region PUMA (YTD):\n"
        result += f"📅 2024 (s.d {max_date_2024:%Y-%m-%d}): {pb_2024:,.2f} Pb\n"
        result += f"📅 2025 (s.d {max_date_2025:%Y-%m-%d}): {pb_2025:,.2f} Pb\n"
        result += f"📈 YTD Growth: {growth:.2f}%"

        return result

    except Exception as e:
        logger.error(f"Error getting YTD PUMA data: {e}")
        return f"❌ Error mengambil data YTD PUMA: {e}"

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
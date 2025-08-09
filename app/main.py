import os
import time
import json
import math
import uuid
import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, Field, EmailStr

# Database adapters: Motor (MongoDB Atlas) OR Mongita (in-notebook fallback)
USE_MOTOR = bool(os.getenv("MONGODB_URI"))
DB_NAME = os.getenv("DATABASE_NAME", "babysitter_booking")

if USE_MOTOR:
    from motor.motor_asyncio import AsyncIOMotorClient
    motor_client = AsyncIOMotorClient(os.getenv("MONGODB_URI"))
    mongo_db = motor_client[DB_NAME]
    users_col = mongo_db["users"]
    bookings_col = mongo_db["bookings"]
else:
    from mongita import MongitaClientMemory
    mongita_client = MongitaClientMemory()
    mongo_db = mongita_client[DB_NAME]
    users_col = mongo_db["users"]
    bookings_col = mongo_db["bookings"]

    # Ensure indexes exist for common fields (Mongita will ignore unsupported ones)
    users_col.create_index("email", unique=True)
    users_col.create_index("role")
    users_col.create_index("online")
    bookings_col.create_index("parent_id")
    bookings_col.create_index("babysitter_id")

# Async wrappers to unify Motor (async) and Mongita (sync)
import anyio

async def col_find_one(col, query: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if USE_MOTOR:
        return await col.find_one(query)
    return await anyio.to_thread.run_sync(col.find_one, query)

async def col_insert_one(col, doc: Dict[str, Any]) -> Any:
    if USE_MOTOR:
        res = await col.insert_one(doc)
        return res
    return await anyio.to_thread.run_sync(col.insert_one, doc)

async def col_update_one(col, query: Dict[str, Any], update: Dict[str, Any]) -> Any:
    if USE_MOTOR:
        return await col.update_one(query, update)
    return await anyio.to_thread.run_sync(col.update_one, query, update)

async def col_find_many(col, query: Dict[str, Any]) -> List[Dict[str, Any]]:
    if USE_MOTOR:
        cur = col.find(query)
        return [doc async for doc in cur]
    # Mongita
    def _find_all():
        return list(col.find(query))
    return await anyio.to_thread.run_sync(_find_all)

async def col_replace_one(col, query: Dict[str, Any], replacement: Dict[str, Any], upsert: bool=False) -> Any:
    if USE_MOTOR:
        return await col.replace_one(query, replacement, upsert=upsert)
    return await anyio.to_thread.run_sync(col.replace_one, query, replacement, upsert)

# Security and JWT setup
SECRET_KEY = os.getenv("SECRET_KEY", os.urandom(32).hex())
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 24 * 60

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

# FastAPI app
app = FastAPI(title="Babysitter Booking API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models
class Location(BaseModel):
    lat: float
    lng: float

class UserCreate(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str

class Profile(BaseModel):
    name: Optional[str] = None
    job: Optional[str] = None
    location: Optional[Location] = None
    phone: Optional[str] = None

class SitterStatusUpdate(BaseModel):
    online: bool
    location: Optional[Location] = None

class BookingPublic(BaseModel):
    id: str = Field(..., alias="_id")
    parent_id: str
    babysitter_id: str
    status: str
    created_at: float
    updated_at: float
    location: Optional[Location] = None
    rating: Optional[float] = None

class RatingRequest(BaseModel):
    rating: float = Field(ge=1.0, le=5.0)
    comment: Optional[str] = None

# Utilities

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(tz=timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def get_current_user(token: str = Depends(oauth2_scheme)) -> Dict[str, Any]:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    user = await col_find_one(users_col, {"_id": user_id})
    if not user:
        raise credentials_exception
    return user

# Haversine distance in km
EARTH_RADIUS_KM = 6371.0

def haversine_km(lat1, lon1, lat2, lon2) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi/2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return EARTH_RADIUS_KM * c

# In-memory websocket registries
active_parent_sockets: Dict[str, WebSocket] = {}
active_sitter_sockets: Dict[str, WebSocket] = {}

# Pending request futures: request_id -> future and metadata
class PendingRequest:
    def __init__(self, request_id: str, parent_id: str, sitter_id: str):
        self.request_id = request_id
        self.parent_id = parent_id
        self.sitter_id = sitter_id
        self.future: asyncio.Future = asyncio.get_event_loop().create_future()

pending_requests: Dict[str, PendingRequest] = {}

MATCH_PER_SITTER_TIMEOUT_SEC = int(os.getenv("MATCH_TIMEOUT_SEC", "12"))

# Helper to sanitize user

def public_user(user: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "_id": user["_id"],
        "email": user["email"],
        "role": user["role"],
        "name": user.get("name"),
        "job": user.get("job"),
        "location": user.get("location"),
        "phone": user.get("phone"),
        "online": user.get("online", False),
        "rating_avg": user.get("rating_avg", 0.0),
        "rating_count": user.get("rating_count", 0),
    }

# Auth endpoints
@app.post("/auth/register-parent", response_model=TokenResponse)
async def register_parent(payload: UserCreate):
    existing = await col_find_one(users_col, {"email": payload.email})
    if existing:
        raise HTTPException(400, "Email already registered")
    user_id = str(uuid.uuid4())
    user_doc = {
        "_id": user_id,
        "email": payload.email,
        "password_hash": get_password_hash(payload.password),
        "role": "parent",
        "created_at": time.time(),
        "online": False,
    }
    await col_insert_one(users_col, user_doc)
    token = create_access_token({"sub": user_id, "role": "parent"})
    return TokenResponse(access_token=token, role="parent")


@app.post("/auth/register-babysitter", response_model=TokenResponse)
async def register_babysitter(payload: UserCreate):
    existing = await col_find_one(users_col, {"email": payload.email})
    if existing:
        raise HTTPException(400, "Email already registered")
    user_id = str(uuid.uuid4())
    user_doc = {
        "_id": user_id,
        "email": payload.email,
        "password_hash": get_password_hash(payload.password),
        "role": "babysitter",
        "created_at": time.time(),
        "online": False,
        "rating_avg": 0.0,
        "rating_count": 0,
    }
    await col_insert_one(users_col, user_doc)
    token = create_access_token({"sub": user_id, "role": "babysitter"})
    return TokenResponse(access_token=token, role="babysitter")


class LoginPayload(BaseModel):
    email: EmailStr
    password: str

@app.post("/auth/login", response_model=TokenResponse)
async def login(payload: LoginPayload):
    user = await col_find_one(users_col, {"email": payload.email})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(401, "Invalid credentials")
    token = create_access_token({"sub": user["_id"], "role": user["role"]})
    return TokenResponse(access_token=token, role=user["role"]) 

# Profile endpoints
@app.get("/me", response_model=Dict[str, Any])
async def me(current_user: Dict[str, Any] = Depends(get_current_user)):
    return public_user(current_user)

@app.get("/me/profile", response_model=Dict[str, Any])
async def get_profile(current_user: Dict[str, Any] = Depends(get_current_user)):
    return public_user(current_user)

@app.put("/me/profile", response_model=Dict[str, Any])
async def update_profile(payload: Profile, current_user: Dict[str, Any] = Depends(get_current_user)):
    update_doc = {k: v.dict() if isinstance(v, BaseModel) else v for k, v in payload.dict(exclude_unset=True).items()}
    if update_doc:
        await col_update_one(users_col, {"_id": current_user["_id"]}, {"$set": update_doc})
        current_user.update(update_doc)
    return public_user(current_user)

# Babysitter status
@app.post("/sitter/status")
async def update_sitter_status(payload: SitterStatusUpdate, current_user: Dict[str, Any] = Depends(get_current_user)):
    if current_user["role"] != "babysitter":
        raise HTTPException(403, "Only babysitters can update status")
    update_doc: Dict[str, Any] = {"online": payload.online}
    if payload.location:
        update_doc["location"] = payload.location.dict()
    await col_update_one(users_col, {"_id": current_user["_id"]}, {"$set": update_doc})
    return {"ok": True}

# Bookings
@app.get("/bookings/my", response_model=List[BookingPublic])
async def my_bookings(current_user: Dict[str, Any] = Depends(get_current_user)):
    query = {"parent_id": current_user["_id"]} if current_user["role"] == "parent" else {"babysitter_id": current_user["_id"]}
    docs = await col_find_many(bookings_col, query)
    # Normalize id field and location structure
    for d in docs:
        d.setdefault("_id", str(d.get("_id", str(uuid.uuid4()))))
        if isinstance(d.get("location"), dict) and "lat" in d["location"] and "lng" in d["location"]:
            pass
        elif d.get("location") is None:
            pass
    return docs

@app.post("/bookings/{booking_id}/rate")
async def rate_booking(booking_id: str, payload: RatingRequest, current_user: Dict[str, Any] = Depends(get_current_user)):
    booking = await col_find_one(bookings_col, {"_id": booking_id})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking.get("parent_id") != current_user["_id"]:
        raise HTTPException(403, "Only the parent can rate this booking")
    if booking.get("status") not in ("accepted", "completed"):
        raise HTTPException(400, "Cannot rate a non-completed booking")
    # Update booking with rating
    await col_update_one(bookings_col, {"_id": booking_id}, {"$set": {"rating": float(payload.rating), "comment": payload.comment, "updated_at": time.time()}})
    # Update sitter aggregate
    sitter_id = booking["babysitter_id"]
    sitter = await col_find_one(users_col, {"_id": sitter_id})
    if sitter:
        new_count = int(sitter.get("rating_count", 0)) + 1
        new_avg = ((sitter.get("rating_avg", 0.0) * sitter.get("rating_count", 0)) + float(payload.rating)) / new_count
        await col_update_one(users_col, {"_id": sitter_id}, {"$set": {"rating_avg": new_avg, "rating_count": new_count}})
    return {"ok": True}

# WebSocket endpoints
async def ws_authenticate_token(token: str) -> Dict[str, Any]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if not user_id:
            raise ValueError("No sub")
        user = await col_find_one(users_col, {"_id": user_id})
        if not user:
            raise ValueError("User not found")
        return user
    except Exception:
        raise

@app.websocket("/ws/parent")
async def ws_parent(websocket: WebSocket):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401)
        return
    try:
        user = await ws_authenticate_token(token)
    except Exception:
        await websocket.close(code=4401)
        return
    if user.get("role") != "parent":
        await websocket.close(code=4403)
        return
    await websocket.accept()
    user_id = user["_id"]
    active_parent_sockets[user_id] = websocket
    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            if msg.get("type") == "ping":
                await websocket.send_json({"type": "pong", "ts": time.time()})
            elif msg.get("type") == "book_any":
                payload = msg.get("payload", {})
                loc = payload.get("location") or {}
                radius_km = float(payload.get("radius_km", 10.0))
                per_timeout = int(payload.get("timeout_seconds", MATCH_PER_SITTER_TIMEOUT_SEC))
                await websocket.send_json({"type": "search_started"})
                await handle_booking_search(user, websocket, loc, radius_km, per_timeout)
            else:
                await websocket.send_json({"type": "error", "message": "Unknown message type"})
    except WebSocketDisconnect:
        pass
    finally:
        active_parent_sockets.pop(user_id, None)

@app.websocket("/ws/sitter")
async def ws_sitter(websocket: WebSocket):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401)
        return
    try:
        user = await ws_authenticate_token(token)
    except Exception:
        await websocket.close(code=4401)
        return
    if user.get("role") != "babysitter":
        await websocket.close(code=4403)
        return
    await websocket.accept()
    user_id = user["_id"]
    active_sitter_sockets[user_id] = websocket
    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            if msg.get("type") == "ping":
                await websocket.send_json({"type": "pong", "ts": time.time()})
            elif msg.get("type") == "respond_request":
                request_id = msg.get("request_id")
                decision = msg.get("decision")
                pr = pending_requests.get(request_id)
                if pr and pr.sitter_id == user_id and not pr.future.done():
                    pr.future.set_result(decision)
            else:
                await websocket.send_json({"type": "error", "message": "Unknown message type"})
    except WebSocketDisconnect:
        pass
    finally:
        active_sitter_sockets.pop(user_id, None)

async def handle_booking_search(parent_user: Dict[str, Any], parent_ws: WebSocket, parent_loc: Dict[str, Any], radius_km: float, per_timeout: int):
    # Get online sitters with websockets connected
    connected_sitter_ids = set(active_sitter_sockets.keys())
    if not connected_sitter_ids:
        await parent_ws.send_json({"type": "no_sitters", "reason": "no_online_connected"})
        return
    # Fetch all online sitters from DB
    sitters = await col_find_many(users_col, {"role": "babysitter", "online": True})
    # Filter by connected and within radius
    candidates: List[Dict[str, Any]] = []
    plat = float(parent_loc.get("lat")) if parent_loc and "lat" in parent_loc else None
    plng = float(parent_loc.get("lng")) if parent_loc and "lng" in parent_loc else None
    for s in sitters:
        sid = s["_id"]
        if sid not in connected_sitter_ids:
            continue
        sloc = s.get("location") or {}
        if plat is not None and plng is not None and "lat" in sloc and "lng" in sloc:
            dist = haversine_km(plat, plng, float(sloc["lat"]), float(sloc["lng"]))
        else:
            dist = float("inf")
        if math.isfinite(dist) and dist <= radius_km:
            candidates.append({"user": s, "distance": dist})
    candidates.sort(key=lambda x: x["distance"])
    if not candidates:
        await parent_ws.send_json({"type": "no_sitters", "reason": "no_candidates_in_radius"})
        return

    # Try each candidate sequentially until accepted
    for cand in candidates:
        sitter = cand["user"]
        sitter_id = sitter["_id"]
        sitter_ws = active_sitter_sockets.get(sitter_id)
        if not sitter_ws:
            continue
        request_id = str(uuid.uuid4())
        pr = PendingRequest(request_id, parent_user["_id"], sitter_id)
        pending_requests[request_id] = pr
        try:
            # Send request to sitter
            await parent_ws.send_json({"type": "request_sent", "sitter": public_user(sitter), "request_id": request_id})
            await sitter_ws.send_json({
                "type": "booking_request",
                "request_id": request_id,
                "parent": public_user(parent_user),
                "location": parent_loc,
                "radius_km": radius_km,
            })
            # Wait for sitter response
            try:
                decision = await asyncio.wait_for(pr.future, timeout=per_timeout)
            except asyncio.TimeoutError:
                decision = "timeout"
            if decision == "accept":
                # Create booking
                booking_id = str(uuid.uuid4())
                booking_doc = {
                    "_id": booking_id,
                    "parent_id": parent_user["_id"],
                    "babysitter_id": sitter_id,
                    "status": "accepted",
                    "created_at": time.time(),
                    "updated_at": time.time(),
                    "location": parent_loc,
                }
                await col_insert_one(bookings_col, booking_doc)
                # Notify both
                await parent_ws.send_json({"type": "confirmed", "booking": booking_doc})
                if sitter_ws.application_state.value == 1:  # connected
                    await sitter_ws.send_json({"type": "confirmed", "booking": booking_doc})
                return
            else:
                await parent_ws.send_json({"type": "rejected", "sitter": public_user(sitter), "reason": decision})
                # Continue to next candidate
        finally:
            pending_requests.pop(request_id, None)
    # If loop completes without return
    await parent_ws.send_json({"type": "no_sitters", "reason": "all_rejected_or_timeout"})

# Health
@app.get("/")
async def root():
    return {"ok": True, "service": "babysitter-booking", "docs": "/docs"}
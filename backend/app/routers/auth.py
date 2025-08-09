from datetime import timedelta
from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import OAuth2PasswordRequestForm
from bson import ObjectId
from ..database import get_db
from ..schemas import UserCreate, UserPublic, Token
from ..auth import get_password_hash, verify_password, create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup/parent", response_model=UserPublic)
async def signup_parent(user: UserCreate):
    if user.role != "parent":
        raise HTTPException(status_code=400, detail="Role must be parent for this endpoint")
    return await _signup(user)


@router.post("/signup/babysitter", response_model=UserPublic)
async def signup_babysitter(user: UserCreate):
    if user.role != "babysitter":
        raise HTTPException(status_code=400, detail="Role must be babysitter for this endpoint")
    return await _signup(user)


async def _signup(user: UserCreate):
    db = get_db()
    if await db.users.find_one({"email": user.email}):
        raise HTTPException(status_code=400, detail="Email already registered")
    hashed = get_password_hash(user.password)
    doc = {
        "email": user.email,
        "password_hash": hashed,
        "role": user.role,
        "name": user.name,
        "job": user.job,
        "location": user.location,
        "phone": user.phone,
        "online": False,
    }
    res = await db.users.insert_one(doc)
    doc["_id"] = str(res.inserted_id)
    return doc


@router.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    db = get_db()
    user = await db.users.find_one({"email": form_data.username})
    if not user:
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    if not verify_password(form_data.password, user.get("password_hash", "")):
        raise HTTPException(status_code=400, detail="Incorrect email or password")

    access_token = create_access_token(
        data={"sub": str(user["_id"]), "role": user["role"]},
        expires_delta=timedelta(minutes=60),
    )
    return {"access_token": access_token, "token_type": "bearer"}
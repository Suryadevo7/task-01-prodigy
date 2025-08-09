from datetime import datetime
from typing import List
import asyncio
from fastapi import APIRouter, Depends, HTTPException
from bson import ObjectId
from ..auth import get_current_user, require_role
from ..database import get_db
from ..schemas import BookingStartRequest, RatingRequest
from ..websocket_manager import manager

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post("/start")
async def start_booking(req: BookingStartRequest, parent=Depends(require_role("parent"))):
    db = get_db()
    origin = {"type": "Point", "coordinates": [req.lng, req.lat]}
    # find nearest online babysitters via geospatial index
    candidates: List[str] = []
    async for u in db.users.find({
        "role": "babysitter",
        "online": True,
        "location": {"$near": {"$geometry": origin}}
    }, {"_id": 1}).limit(20):
        candidates.append(str(u["_id"]))

    if not candidates:
        raise HTTPException(status_code=404, detail="No online babysitters nearby")

    booking_doc = {
        "parent_id": parent["_id"],
        "babysitter_id": None,
        "status": "searching",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "origin": origin,
        "rating": None,
        "review": None,
    }
    res = await db.bookings.insert_one(booking_doc)
    booking_id = str(res.inserted_id)

    # launch async matching flow
    await manager.start_booking_flow(booking_id, parent["_id"], candidates, req.timeout_seconds)

    return {"booking_id": booking_id, "status": "searching"}


@router.post("/babysitter/online/{is_online}")
async def set_online(is_online: bool, babysitter=Depends(require_role("babysitter"))):
    db = get_db()
    await db.users.update_one({"_id": ObjectId(babysitter["_id"])}, {"$set": {"online": is_online}})
    return {"online": is_online}


@router.get("/history/me")
async def my_history(user=Depends(get_current_user)):
    db = get_db()
    query = {"$or": [{"parent_id": user["_id"]}, {"babysitter_id": user["_id"]}]}
    items = []
    async for b in db.bookings.find(query).sort("created_at", -1):
        b["_id"] = str(b["_id"])  # normalize
        items.append(b)
    return items


@router.post("/{booking_id}/rate")
async def rate_booking(booking_id: str, req: RatingRequest, parent=Depends(require_role("parent"))):
    db = get_db()
    booking = await db.bookings.find_one({"_id": ObjectId(booking_id)})
    if not booking or booking.get("parent_id") != parent["_id"]:
        raise HTTPException(status_code=404, detail="Booking not found")
    await db.bookings.update_one({"_id": ObjectId(booking_id)}, {"$set": {"rating": req.rating, "review": req.review}})
    return {"ok": True}
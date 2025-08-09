from fastapi import APIRouter, Depends
from bson import ObjectId
from ..auth import get_current_user
from ..database import get_db
from ..schemas import ProfileUpdate

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("/me")
async def get_me(user=Depends(get_current_user)):
    return user


@router.put("/me")
async def update_me(update: ProfileUpdate, user=Depends(get_current_user)):
    db = get_db()
    update_doc = {}
    if update.name is not None:
        update_doc["name"] = update.name
    if update.job is not None:
        update_doc["job"] = update.job
    if update.phone is not None:
        update_doc["phone"] = update.phone
    if update.lat is not None and update.lng is not None:
        update_doc["location"] = {"type": "Point", "coordinates": [update.lng, update.lat]}

    if update_doc:
        await db.users.update_one({"_id": ObjectId(user["_id"])}, {"$set": update_doc})
        user.update(update_doc)
    return user
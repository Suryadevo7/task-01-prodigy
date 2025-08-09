from datetime import datetime, timedelta
from typing import Optional, List, Literal, Any
from pydantic import BaseModel, EmailStr, Field

Role = Literal["parent", "babysitter"]

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    user_id: str
    role: Role

class UserBase(BaseModel):
    email: EmailStr
    name: Optional[str] = None
    job: Optional[str] = None
    location: Optional[dict] = None  # GeoJSON Point { type: "Point", coordinates: [lng, lat] }
    phone: Optional[str] = None

class UserCreate(UserBase):
    password: str
    role: Role

class UserPublic(UserBase):
    id: str = Field(alias="_id")
    role: Role
    online: bool = False

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    job: Optional[str] = None
    phone: Optional[str] = None
    # expects lat/lng; backend will convert to GeoJSON Point
    lat: Optional[float] = None
    lng: Optional[float] = None

class BookingStartRequest(BaseModel):
    lat: float
    lng: float
    timeout_seconds: int = 20

class BookingPublic(BaseModel):
    id: str = Field(alias="_id")
    parent_id: str
    babysitter_id: Optional[str] = None
    status: Literal["searching", "pending", "confirmed", "rejected", "timeout", "canceled", "completed"]
    created_at: datetime
    updated_at: datetime
    origin: dict
    rating: Optional[int] = None
    review: Optional[str] = None

class RatingRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    review: Optional[str] = None

# WebSocket message schemas
class WSBase(BaseModel):
    type: str
    payload: Any | None = None

class WSBookingRequest(BaseModel):
    type: Literal["booking_request"] = "booking_request"
    payload: dict

class WSBookingResponse(BaseModel):
    type: Literal["booking_response"] = "booking_response"
    payload: dict  # { booking_id: str, decision: "accept"|"reject" }

class WSStatusUpdate(BaseModel):
    type: Literal["status_update"] = "status_update"
    payload: dict
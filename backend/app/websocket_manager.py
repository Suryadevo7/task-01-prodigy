import asyncio
from typing import Dict, Optional, Any, List
from fastapi import WebSocket
from bson import ObjectId
from .database import get_db

class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.booking_waiters: Dict[str, asyncio.Future] = {}
        self.user_lock = asyncio.Lock()

    async def connect(self, user_id: str, websocket: WebSocket):
        await websocket.accept()
        async with self.user_lock:
            self.active_connections[user_id] = websocket

    async def disconnect(self, user_id: str):
        async with self.user_lock:
            self.active_connections.pop(user_id, None)
            # mark user offline if babysitter
            db = get_db()
            await db.users.update_one({"_id": ObjectId(user_id)}, {"$set": {"online": False}})

    async def send_to_user(self, user_id: str, message: dict):
        ws = self.active_connections.get(user_id)
        if ws:
            await ws.send_json(message)

    async def broadcast(self, user_ids: List[str], message: dict):
        await asyncio.gather(*(self.send_to_user(uid, message) for uid in user_ids))

    async def start_booking_flow(self, booking_id: str, parent_id: str, candidate_ids: List[str], timeout_seconds: int):
        db = get_db()
        # sequentially try candidates
        for babysitter_id in candidate_ids:
            # create waiter
            waiter: asyncio.Future = asyncio.get_event_loop().create_future()
            self.booking_waiters[booking_id] = waiter

            # mark pending with this babysitter
            await db.bookings.update_one(
                {"_id": ObjectId(booking_id)},
                {"$set": {"status": "pending", "babysitter_id": babysitter_id}}
            )

            # send request to babysitter
            await self.send_to_user(
                babysitter_id,
                {
                    "type": "booking_request",
                    "payload": {
                        "booking_id": booking_id,
                        "parent_id": parent_id,
                        "timeout_seconds": timeout_seconds,
                    },
                },
            )

            try:
                decision = await asyncio.wait_for(waiter, timeout=timeout_seconds)
            except asyncio.TimeoutError:
                decision = {"decision": "timeout"}

            # clean waiter
            self.booking_waiters.pop(booking_id, None)

            if decision and decision.get("decision") == "accept":
                # confirm booking
                await db.bookings.update_one(
                    {"_id": ObjectId(booking_id)},
                    {"$set": {"status": "confirmed"}}
                )
                # notify both
                await self.send_to_user(parent_id, {"type": "booking_update", "payload": {"status": "confirmed", "booking_id": booking_id, "babysitter_id": babysitter_id}})
                await self.send_to_user(babysitter_id, {"type": "booking_update", "payload": {"status": "confirmed", "booking_id": booking_id}})
                return
            else:
                # reject or timeout -> move to next
                await db.bookings.update_one(
                    {"_id": ObjectId(booking_id)},
                    {"$set": {"status": "searching", "babysitter_id": None}}
                )
                await self.send_to_user(parent_id, {"type": "booking_update", "payload": {"status": "retrying", "booking_id": booking_id}})
                continue

        # no candidates left
        await db.bookings.update_one(
            {"_id": ObjectId(booking_id)},
            {"$set": {"status": "timeout"}}
        )
        await self.send_to_user(parent_id, {"type": "booking_update", "payload": {"status": "timeout", "booking_id": booking_id}})

    async def handle_ws_receive(self, user_id: str, data: dict):
        msg_type = data.get("type")
        payload = data.get("payload", {})
        if msg_type == "booking_response":
            booking_id = payload.get("booking_id")
            decision = payload.get("decision")
            # fulfill waiter if exists
            waiter = self.booking_waiters.get(booking_id)
            if waiter and not waiter.done():
                waiter.set_result({"decision": decision})

manager = ConnectionManager()
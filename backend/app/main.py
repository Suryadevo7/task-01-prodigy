from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends
from fastapi.middleware.cors import CORSMiddleware
from jose import jwt, JWTError
from .config import settings
from .database import ensure_indexes
from .routers import auth as auth_router
from .routers import profile as profile_router
from .routers import bookings as bookings_router
from .websocket_manager import manager

app = FastAPI(title="Babysitter Booking API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(profile_router.router)
app.include_router(bookings_router.router)


@app.on_event("startup")
async def on_startup():
    await ensure_indexes()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    # Expect token in query params: /ws?token=...
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401)
        return
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        user_id: str = payload.get("sub")
        if not user_id:
            await websocket.close(code=4401)
            return
    except JWTError:
        await websocket.close(code=4401)
        return

    await manager.connect(user_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            await manager.handle_ws_receive(user_id, data)
    except WebSocketDisconnect:
        await manager.disconnect(user_id)
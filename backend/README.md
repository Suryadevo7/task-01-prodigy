# Babysitter Booking API (FastAPI)

Prereqs:
- Python 3.11+
- MongoDB Atlas connection string

Setup:
1. Copy `.env.example` to `.env` and fill values
2. (Optional) Create venv and install deps
   - If venv not available, install directly: `pip install -r backend/requirements.txt`
3. Run server

```bash
export PYTHONPATH=backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

API:
- POST `/auth/signup/parent`
- POST `/auth/signup/babysitter`
- POST `/auth/login`
- GET `/profile/me`
- PUT `/profile/me`
- POST `/bookings/start`
- POST `/bookings/babysitter/online/{true|false}`
- GET `/bookings/history/me`
- POST `/bookings/{booking_id}/rate`

WebSocket:
- `ws://<host>:8000/ws?token=<JWT>`
- Messages sent to babysitter: `{ type: "booking_request", payload: { booking_id, parent_id, timeout_seconds } }`
- Babysitter reply: `{ type: "booking_response", payload: { booking_id, decision: "accept" | "reject" } }`

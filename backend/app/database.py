from motor.motor_asyncio import AsyncIOMotorClient
from .config import settings

client: AsyncIOMotorClient | None = None

def get_client() -> AsyncIOMotorClient:
    global client
    if client is None:
        client = AsyncIOMotorClient(settings.mongodb_uri)
    return client


def get_db():
    return get_client()[settings.mongodb_db]


async def ensure_indexes():
    db = get_db()
    # Users collection indexes
    await db.users.create_index("email", unique=True)
    await db.users.create_index([("location", "2dsphere")])
    await db.users.create_index("role")
    await db.users.create_index("online")

    # Bookings collection indexes
    await db.bookings.create_index("status")
    await db.bookings.create_index("created_at")
    await db.bookings.create_index("parent_id")
    await db.bookings.create_index("babysitter_id")
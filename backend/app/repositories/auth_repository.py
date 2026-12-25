"""MongoDB repository and indexes for Stage 2 Auth, Profiles, Measurements, Sessions, Relationships, and Audit Events."""
from pymongo import AsyncMongoClient
from app.core.config import get_settings

_client = None


def db():
    global _client
    if _client is None:
        s = get_settings()
        _client = AsyncMongoClient(s.mongo_uri, serverSelectionTimeoutMS=1500, tz_aware=True)
    return _client[get_settings().mongo_db]


async def ensure_auth_indexes(database=None) -> None:
    d = database if database is not None else db()
    await d.users.create_index("email", unique=True)
    # "sparse" still indexes explicit nulls, which allowed only one account without a username.
    if hasattr(d.users, "index_information"):
        old = (await d.users.index_information()).get("username_1")
        if old and "partialFilterExpression" not in old:
            await d.users.drop_index("username_1")
    await d.users.create_index("username", unique=True, partialFilterExpression={"username": {"$type": "string"}})
    await d.users.create_index([("role", 1), ("status", 1)])
    await d.sessions.create_index("session_id", unique=True)
    await d.sessions.create_index([("user_id", 1), ("revoked", 1)])
    await d.sessions.create_index("expires_at", expireAfterSeconds=0)
    await d.refresh_tokens.create_index("token_hash", unique=True)
    await d.refresh_tokens.create_index([("session_id", 1), ("family_id", 1)])
    await d.refresh_tokens.create_index("expires_at", expireAfterSeconds=0)
    await d.email_verification_tokens.create_index("token_hash", unique=True)
    await d.email_verification_tokens.create_index("expires_at", expireAfterSeconds=0)
    await d.password_reset_tokens.create_index("token_hash", unique=True)
    await d.password_reset_tokens.create_index("expires_at", expireAfterSeconds=0)
    await d.login_attempts.create_index("key", unique=True)
    await d.login_attempts.create_index("expires_at", expireAfterSeconds=0)
    await d.audit_events.create_index([("user_id", 1), ("created_at", -1)])
    await d.audit_events.create_index([("event_type", 1), ("created_at", -1)])
    await d.athlete_profiles.create_index("user_id", unique=True)
    await d.athlete_measurements.create_index([("user_id", 1), ("measured_at", -1)])
    await d.coach_profiles.create_index("user_id", unique=True)
    await d.relationships.create_index("relationship_id", unique=True)
    await d.relationships.create_index([("coach_id", 1), ("athlete_id", 1), ("status", 1)])
    await d.relationships.create_index([("athlete_email", 1), ("status", 1)])
    await d.privacy_consents.create_index([("user_id", 1), ("recorded_at", -1)])
    await d.users.create_index([("status", 1), ("delete_after", 1)])
    await d.export_jobs.create_index([("user_id", 1), ("created_at", -1)])

"""Test-only database access for browser tests. Refuses any database whose name does not end in _e2e."""
import os, sys
from datetime import datetime, timedelta, timezone
from pymongo import MongoClient

name = os.environ["MONGO_DB"]
assert name.endswith("_e2e"), "refusing to touch a non-test database"
client = MongoClient(os.environ["MONGO_URI"])
if sys.argv[1] == "reset-data":
    for collection in client[name].list_collection_names():
        client[name][collection].delete_many({})
elif sys.argv[1] == "expire-reset-tokens":
    db = client[name]
    user = db.users.find_one({"email": sys.argv[2]})
    result = db.password_reset_tokens.update_many(
        {"user_id": user["_id"]}, {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    assert result.modified_count, "no reset token to expire"

"""Usage: python -m scripts.retry_deletion [USER_ID]. Lists failed account deletions, or requeues one."""
import asyncio, sys
from app.repositories import auth_repository as repo
from app.services.deletion_worker import requeue_failed_deletion


async def main():
    if len(sys.argv) > 1:
        print("requeued" if await requeue_failed_deletion(sys.argv[1]) else "no failed deletion for that user")
        return
    async for u in repo.db().users.find({"status": "deletion_failed"}, {"deletion_last_error": 1, "deletion_progress": 1}):
        print(u)

asyncio.run(main())

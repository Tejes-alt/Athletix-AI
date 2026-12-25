"""Usage: python -m scripts.reconcile_vector_ownership [--dry-run]
       python -m scripts.reconcile_vector_ownership --doc ID (--shared | --owner USER_ID)"""
import argparse, asyncio
from app.rag import ownership

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--dry-run", action="store_true")
p.add_argument("--doc")
g = p.add_mutually_exclusive_group()
g.add_argument("--shared", action="store_true")
g.add_argument("--owner", default="")
a = p.parse_args()
if a.doc:
    print({"chunks_updated": asyncio.run(ownership.assign(a.doc, owner_id=a.owner, shared=a.shared))})
else:
    print(asyncio.run(ownership.reconcile(dry_run=a.dry_run)))

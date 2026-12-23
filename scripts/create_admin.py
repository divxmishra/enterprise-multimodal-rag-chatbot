"""Create (or promote) the platform Super Admin.

The password is read from the SUPERADMIN_PASSWORD environment variable, or prompted for,
so it never appears in shell history or chat.

    docker compose exec api python -m scripts.create_admin --email you@company.com --name "Your Name"

On Render, open the web service Shell and run the same command (without `docker compose exec api`).
"""
import argparse
import asyncio
import getpass
import os
import sys

from sqlalchemy import select

from backend.database import AsyncSessionLocal, engine
from backend.models.organization import Organization
from backend.models.user import User
from backend.services.authorization import RoleName, load_roles
from backend.utils.security import hash_password

PLATFORM_SLUG = "platform"


async def main(email: str, name: str) -> int:
    email = email.strip().lower()
    async with AsyncSessionLocal() as db:
        org = (await db.execute(select(Organization).where(Organization.slug == PLATFORM_SLUG))).scalar_one_or_none()
        if org is None:
            org = Organization(name="Platform Administration", slug=PLATFORM_SLUG)
            db.add(org)
            await db.flush()

        user = (await db.execute(select(User).where(User.email == email))).unique().scalar_one_or_none()
        super_role = await load_roles(db, [RoleName.SUPER_ADMIN])
        if user is not None:
            if RoleName.SUPER_ADMIN.value not in user.role_names:
                user.roles = list(user.roles) + super_role
            print(f"Existing user {email} now has the super_admin role.")
        else:
            password = os.environ.get("SUPERADMIN_PASSWORD") or getpass.getpass("New super admin password: ")
            if len(password) < 12:
                print("Password must be at least 12 characters.", file=sys.stderr)
                return 1
            db.add(
                User(
                    organization_id=org.id,
                    name=name,
                    email=email,
                    hashed_password=hash_password(password),
                    designation="Platform Administrator",
                    is_active=True,
                    is_verified=True,
                    roles=super_role,
                )
            )
            print(f"Created super admin {email}.")
        await db.commit()
    await engine.dispose()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--email", default=os.environ.get("SUPERADMIN_EMAIL"), required=not os.environ.get("SUPERADMIN_EMAIL"))
    parser.add_argument("--name", default=os.environ.get("SUPERADMIN_NAME", "Super Admin"))
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.email, args.name)))

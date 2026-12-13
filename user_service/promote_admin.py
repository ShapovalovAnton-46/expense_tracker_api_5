import sys
from sqlalchemy import select
from .database import SessionLocal
from .models import User

def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m user_service.promote_admin <username>")
    with SessionLocal() as db:
        user=db.scalar(select(User).where(User.username==sys.argv[1].lower()))
        if user is None: raise SystemExit("User not found")
        user.role="admin"
        db.commit()
        print(f"User {user.username} promoted to admin. Log in again to receive a token with the new role.")
if __name__=="__main__": main()

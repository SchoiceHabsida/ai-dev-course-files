import re
import sys
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import hash_password
from database import engine
from models import User
from target import confirm


def main():
    if sys.argv[1:] not in ([], ["--admin"]):
        raise SystemExit("Use: python new_user.py [--admin]")
    role = "admin" if sys.argv[1:] else "member"
    confirm()
    email = input(f"Email of the new {role}: ").strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 200:
        raise SystemExit("This is no email address. Nothing was saved.")
    name = input("Full name: ").strip()
    password = getpass("Password, 12 characters or more: ")
    if not 1 <= len(name) <= 200 or len(password) < 12 or len(password.encode()) > 72:
        raise SystemExit("Use a name, and a password with 12 characters or more and at most 72 bytes. Nothing was saved.")
    if getpass("The password again: ") != password:
        raise SystemExit("The two passwords are different. Nothing was saved.")
    with Session(engine) as session:
        if session.scalar(select(User).where(User.email == email)) is not None:
            raise SystemExit("A user with this email exists. Nothing was saved.")
        session.add(User(email=email, full_name=name, hashed_password=hash_password(password), role=role))
        session.commit()
    print("saved:", role, email)


if __name__ == "__main__":
    main()

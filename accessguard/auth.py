"""Signed tokens carry only a user id. The role always comes from the database."""
import sys
import time

import jwt

from .config import JWT_SECRET
from .corpus import BY_NAME


def make_token(user_id: int, ttl: int = 3600) -> str:
    return jwt.encode({"sub": str(user_id), "exp": int(time.time()) + ttl}, JWT_SECRET, algorithm="HS256")


def read_token(token: str) -> int:
    """Raises jwt.InvalidTokenError or ValueError if the token can't be trusted."""
    claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    return int(claims["sub"])


if __name__ == "__main__":  # python -m accessguard.auth alice
    if len(sys.argv) != 2 or sys.argv[1] not in BY_NAME:
        sys.exit(f"Usage: python -m accessguard.auth <{'|'.join(BY_NAME)}>")
    print(make_token(BY_NAME[sys.argv[1]].id))

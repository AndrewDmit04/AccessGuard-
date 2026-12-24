from contextlib import asynccontextmanager
from pathlib import Path

import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from .answer import answer
from .auth import make_token, read_token
from .config import APP_DSN, DEMO_MODE
from .corpus import USERS
from .retrieval import as_user, search

pool = ConnectionPool(APP_DSN, min_size=1, max_size=5, open=False)


@asynccontextmanager
async def lifespan(_):
    pool.open()
    yield
    pool.close()


app = FastAPI(title="AccessGuard", lifespan=lifespan)
bearer = HTTPBearer(auto_error=False)


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> int:
    if cred is None:
        raise HTTPException(401, "Missing token")
    try:
        return read_token(cred.credentials)
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(401, "Invalid token")


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


@app.post("/ask")
def ask(body: Ask, user_id: int = Depends(current_user)):
    with pool.connection() as conn, as_user(conn, user_id):
        chunks = search(conn, body.question)
    # The transaction is closed before any (slow) LLM call.
    return {
        "answer": answer(body.question, chunks),
        "sources": [{"n": i, "document_id": c.document_id, "title": c.title}
                    for i, c in enumerate(chunks, 1)],
    }


@app.get("/health")
def health():
    return {"ok": True}


if DEMO_MODE:  # hands out tokens without a password: local demos only

    @app.get("/", include_in_schema=False)
    def page():
        return FileResponse(Path(__file__).parent / "static" / "index.html")

    @app.get("/demo/users")
    def demo_users():
        return [{"name": u.name, "role": u.role, "token": make_token(u.id)} for u in USERS]

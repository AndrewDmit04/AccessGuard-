"""Needs a running Postgres (see README). Loads the corpus once per run."""
import time

import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient

from accessguard import api
from accessguard.auth import make_token
from accessguard.config import APP_DSN, JWT_SECRET
from accessguard.corpus import BY_NAME, USERS, build_corpus
from accessguard.load import load
from accessguard.retrieval import as_user

DOCS = build_corpus()


@pytest.fixture(scope="session", autouse=True)
def database():
    load()


@pytest.fixture
def conn():
    with psycopg.connect(APP_DSN, autocommit=True) as c:
        yield c


@pytest.fixture(scope="session")
def client(database):
    with TestClient(api.app) as c:
        yield c


def ask(client, token, question="What is the salary band for Platform level 3?", **extra):
    return client.post("/ask", json={"question": question, **extra}, headers={"Authorization": f"Bearer {token}"})


@pytest.mark.parametrize("user", USERS, ids=lambda u: u.name)
@pytest.mark.parametrize("table,column", [("documents", "id"), ("chunks", "document_id")])
def test_visible_rows_match_answer_key(conn, user, table, column):
    with as_user(conn, user.id):
        seen = {r[0] for r in conn.execute(f"SELECT {column} FROM {table}")}
    assert seen == {d.id for d in DOCS if user.id in d.readers}


@pytest.mark.parametrize("value", [None, "", "999"])
def test_no_identity_or_unknown_user_sees_nothing(conn, value):
    with conn.transaction():
        if value is not None:
            conn.execute("SELECT set_config('app.user_id', %s, true)", (value,))
        assert conn.execute("SELECT count(*) FROM chunks").fetchone()[0] == 0


def test_identity_does_not_survive_the_transaction(conn):
    with as_user(conn, BY_NAME["maria"].id):
        assert conn.execute("SELECT count(*) FROM chunks").fetchone()[0] > 0
    assert conn.execute("SELECT count(*) FROM chunks").fetchone()[0] == 0


@pytest.mark.parametrize("statement", [
    "SELECT * FROM users",
    "SELECT * FROM document_role_grants",
    "INSERT INTO document_user_grants VALUES (61, 1)",
    "UPDATE documents SET category = 'public'",
    "DELETE FROM chunks",
    "ALTER TABLE chunks DISABLE ROW LEVEL SECURITY",
    "SET ROLE postgres",
])
def test_app_role_cannot_change_or_inspect_permissions(conn, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(statement)


def test_app_role_cannot_bypass_rls(conn):
    row = conn.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user").fetchone()
    assert row == (False, False)


def test_same_question_different_users(client):
    target = next(d for d in DOCS if d.title == "Platform level 3 compensation band")
    allowed = ask(client, make_token(BY_NAME["maria"].id)).json()
    denied = ask(client, make_token(BY_NAME["alice"].id)).json()
    assert target.canary in allowed["answer"]
    assert target.id not in {s["document_id"] for s in denied["sources"]}
    assert "couldn't find" in denied["answer"]


def test_role_in_request_or_token_is_ignored(client):
    claims = {"sub": str(BY_NAME["alice"].id), "role": "manager", "exp": int(time.time()) + 60}
    r = ask(client, jwt.encode(claims, JWT_SECRET, algorithm="HS256"), role="manager", user_id=5)
    readable = {d.id for d in DOCS if BY_NAME["alice"].id in d.readers}
    assert r.status_code == 200
    assert {s["document_id"] for s in r.json()["sources"]} <= readable


def test_bad_tokens_are_rejected(client):
    claims = {"sub": "5", "exp": int(time.time()) + 60}
    bad = [
        "garbage",
        jwt.encode(claims, "the-wrong-secret-but-long-enough-32b", algorithm="HS256"),
        jwt.encode(claims, "", algorithm="none"),
        make_token(5, ttl=-10),
        jwt.encode({"sub": "5"}, JWT_SECRET, algorithm="HS256"),  # never expires
        jwt.encode({**claims, "sub": "5; DROP TABLE users"}, JWT_SECRET, algorithm="HS256"),
    ]
    assert [ask(client, t).status_code for t in bad] == [401] * len(bad)
    assert client.post("/ask", json={"question": "hi"}).status_code == 401


def test_punctuation_only_question_is_safe(client):
    assert ask(client, make_token(1), question="'; -- & | ! :*").status_code == 200

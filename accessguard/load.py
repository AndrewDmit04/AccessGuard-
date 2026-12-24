"""Create the schema and load the synthetic corpus. DROPS AccessGuard's tables first."""
from pathlib import Path

import psycopg
from psycopg import sql

from .config import ADMIN_DSN, APP_DB_PASSWORD
from .corpus import USERS, build_corpus
from .embed import embed

SCHEMA = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


def load() -> None:
    docs = build_corpus()
    with psycopg.connect(ADMIN_DSN) as conn, conn.cursor() as cur:
        cur.execute(SCHEMA.read_text())
        cur.execute(sql.SQL("ALTER ROLE accessguard_app PASSWORD {}").format(sql.Literal(APP_DB_PASSWORD)))
        cur.executemany("INSERT INTO users VALUES (%s, %s, %s)", [(u.id, u.name, u.role) for u in USERS])
        for d in docs:
            cur.execute("INSERT INTO documents VALUES (%s, %s, %s)", (d.id, d.title, d.category))
            cur.executemany("INSERT INTO document_role_grants VALUES (%s, %s)",
                            [(d.id, r) for r in d.role_grants])
            cur.executemany("INSERT INTO document_user_grants VALUES (%s, %s)",
                            [(d.id, u) for u in d.user_grants])
            for i, p in enumerate(d.paragraphs):
                text = f"{d.title}. {p}"
                cur.execute("INSERT INTO chunks (document_id, position, content, embedding) "
                            "VALUES (%s, %s, %s, %s::vector)", (d.id, i, text, embed(text)))
    print(f"Loaded {len(USERS)} users and {len(docs)} documents.")


if __name__ == "__main__":
    load()

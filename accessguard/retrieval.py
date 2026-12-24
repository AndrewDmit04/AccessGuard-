"""Hybrid search. There is deliberately no permission filter in this file:
the database decides which rows exist for the current user."""
from contextlib import contextmanager
from dataclasses import dataclass

from .config import TOP_K
from .embed import embed


@dataclass
class Chunk:
    document_id: int
    title: str
    content: str


@contextmanager
def as_user(conn, user_id: int):
    """Run a transaction as one user. The third argument (is_local=true) makes the
    setting vanish at commit/rollback, so a pooled connection can't carry one
    user's identity into another user's request."""
    with conn.transaction():
        conn.execute("SELECT set_config('app.user_id', %s, true)", (str(user_id),))
        yield conn


# Vector and keyword rankings merged with reciprocal rank fusion.
SEARCH = """
WITH q AS (
    SELECT %(vec)s::vector AS vec,
           replace(plainto_tsquery('english', %(text)s)::text, '&', '|')::tsquery AS tsq
), semantic AS (
    SELECT c.id, row_number() OVER (ORDER BY c.embedding <=> q.vec, c.id) AS rank
    FROM chunks c, q ORDER BY rank LIMIT 30
), keyword AS (
    SELECT c.id, row_number() OVER (ORDER BY ts_rank_cd(c.tsv, q.tsq) DESC, c.id) AS rank
    FROM chunks c, q WHERE c.tsv @@ q.tsq ORDER BY rank LIMIT 30
), fused AS (
    SELECT id, sum(1.0 / (60 + rank)) AS score
    FROM (SELECT * FROM semantic UNION ALL SELECT * FROM keyword) r GROUP BY id
)
SELECT c.document_id, d.title, c.content
FROM fused f JOIN chunks c USING (id) JOIN documents d ON d.id = c.document_id
ORDER BY f.score DESC, c.id LIMIT %(k)s
"""


def search(conn, question: str, k: int = TOP_K) -> list[Chunk]:
    rows = conn.execute(SEARCH, {"vec": embed(question), "text": question, "k": k}).fetchall()
    return [Chunk(*r) for r in rows]

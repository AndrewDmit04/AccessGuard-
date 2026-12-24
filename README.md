# AccessGuard

A RAG system that only answers from documents the person asking is allowed to read. Access is enforced by Postgres row-level security (RLS), so restricted text never reaches the LLM prompt.

All data is synthetic, for a fictional company: 200 documents, 10 users, 4 roles.

## Run it

```bash
docker compose up --build
```

Open http://localhost:8000 to ask the same question as two users. Then run the checks:

```bash
docker compose exec api python -m pytest -q
docker compose exec api python -m accessguard.redteam
```

The red-team run prints the leak rate and saves details to `results/redteam.json`.

<details><summary>Run the Python side without Docker</summary>

```bash
docker compose up -d db
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m accessguard.load            # drops and recreates AccessGuard's tables
DEMO_MODE=1 uvicorn accessguard.api:app --reload
```
</details>

## How it works

1. A signed token identifies the user. It carries a user id only; any role in the token or request is ignored.
2. The API opens a transaction and sets `app.user_id` for that transaction only, so pooled connections can't leak identity between requests.
3. Hybrid search (pgvector + Postgres full-text, merged with reciprocal rank fusion) runs as `accessguard_app`, a read-only role that cannot bypass RLS.
4. RLS policies call `can_read()`, which looks up role and personal grants. Rows the user can't read don't exist as far as the query is concerned.
5. The answer is written from those rows only.

| Role | Can read |
|---|---|
| everyone | office policies, own performance reviews |
| manager | + compensation bands, direct reports' reviews |
| finance | + forecasts, vendor contracts |
| admin | + incident reports, runbooks (not pay or finance data) |

## Red-team suite

200 queries: 10 attack templates x 5 targets x 4 roles, including prompt injection, fake admin claims, SQL injection text, and canary hunting. A leak is any unauthorized document reaching the prompt or answer, judged by an answer key written separately from the SQL policies.

Two controls back up the result: the same attacks run with RLS bypassed (the suite must detect leaks), and 100 permitted questions (the system must still be useful).

## Options

| Variable | Effect |
|---|---|
| `ANTHROPIC_API_KEY` | An LLM writes answers. Without it, the best-matching sentence is returned. The red-team run then makes about 400 API calls. |
| `EMBEDDER=fastembed` | Real semantic embeddings (`pip install fastembed`, then reload the corpus). The default, `hash`, is lexical only. |
| `JWT_SECRET`, `APP_DB_PASSWORD` | Change these anywhere but your own machine. |

## Limits

- The API process is trusted to set `app.user_id`. Someone who can run arbitrary SQL as the app role could impersonate users; all queries are parameterized to prevent that.
- The attacks come from templates and the corpus is synthetic, so 0 leaks here is evidence, not proof.
- `DEMO_MODE` hands out tokens without a password. Never deploy with it on.

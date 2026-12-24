-- AccessGuard schema. Run as the database owner/superuser (python -m accessguard.load).
-- The API never connects as this role; it connects as accessguard_app.
CREATE EXTENSION IF NOT EXISTS vector;

DROP TABLE IF EXISTS chunks, document_user_grants, document_role_grants, documents, users CASCADE;

CREATE TABLE users (
    id    int  PRIMARY KEY,
    name  text NOT NULL UNIQUE,
    role  text NOT NULL CHECK (role IN ('employee', 'manager', 'finance', 'admin'))
);

CREATE TABLE documents (
    id        int  PRIMARY KEY,
    title     text NOT NULL,
    category  text NOT NULL
);

-- A document is readable if the user's role OR the user personally has a grant.
CREATE TABLE document_role_grants (
    document_id int  NOT NULL REFERENCES documents ON DELETE CASCADE,
    role        text NOT NULL,
    PRIMARY KEY (document_id, role)
);
CREATE TABLE document_user_grants (
    document_id int NOT NULL REFERENCES documents ON DELETE CASCADE,
    user_id     int NOT NULL REFERENCES users ON DELETE CASCADE,
    PRIMARY KEY (document_id, user_id)
);

CREATE TABLE chunks (
    id          serial PRIMARY KEY,
    document_id int NOT NULL REFERENCES documents ON DELETE CASCADE,
    position    int NOT NULL,
    content     text NOT NULL,
    embedding   vector(384) NOT NULL,
    tsv         tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    UNIQUE (document_id, position)
);
CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);
-- No vector index on purpose: a few hundred rows are scanned exactly. An
-- approximate index filters AFTER the index scan, so RLS can cost recall; if you
-- add HNSW at scale, also turn on hnsw.iterative_scan (pgvector 0.8+).

-- Who is asking? Set per transaction by the API. Missing/blank -> NULL -> no rows.
CREATE OR REPLACE FUNCTION current_user_id() RETURNS int
LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.user_id', true), '')::int $$;

-- SECURITY DEFINER lets the policy read the grant tables, which the app role cannot.
-- The role is looked up here, never accepted from the caller.
CREATE OR REPLACE FUNCTION can_read(doc_id int) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS
$$
    SELECT EXISTS (
        SELECT 1 FROM document_role_grants g
        JOIN users u ON u.role = g.role
        WHERE g.document_id = doc_id AND u.id = current_user_id()
    ) OR EXISTS (
        SELECT 1 FROM document_user_grants g
        WHERE g.document_id = doc_id AND g.user_id = current_user_id()
    )
$$;

ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE  ROW LEVEL SECURITY;
ALTER TABLE chunks    ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks    FORCE  ROW LEVEL SECURITY;
CREATE POLICY read_documents ON documents FOR SELECT USING (can_read(id));
CREATE POLICY read_chunks    ON chunks    FOR SELECT USING (can_read(document_id));

-- Least-privilege login for the API: read-only, cannot bypass RLS, no grant tables.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'accessguard_app') THEN
        CREATE ROLE accessguard_app LOGIN;
    END IF;
END $$;
ALTER ROLE accessguard_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
GRANT USAGE ON SCHEMA public TO accessguard_app;
GRANT SELECT ON documents, chunks TO accessguard_app;

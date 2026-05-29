BEGIN;

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE SCHEMA rag;
REVOKE ALL ON SCHEMA rag FROM PUBLIC;

CREATE ROLE rag_api NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE rag_acl_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;

CREATE TABLE rag.principals (
    issuer text NOT NULL,
    subject text NOT NULL,
    tenant_id text NOT NULL,
    PRIMARY KEY (issuer, subject, tenant_id)
);

CREATE TABLE rag.role_memberships (
    issuer text NOT NULL,
    subject text NOT NULL,
    tenant_id text NOT NULL,
    role_name text NOT NULL,
    PRIMARY KEY (issuer, subject, tenant_id, role_name),
    FOREIGN KEY (issuer, subject, tenant_id)
        REFERENCES rag.principals (issuer, subject, tenant_id) ON DELETE CASCADE
);

CREATE TABLE rag.documents (
    tenant_id text NOT NULL,
    document_id text NOT NULL,
    title text NOT NULL,
    source text NOT NULL,
    PRIMARY KEY (tenant_id, document_id)
);

CREATE TABLE rag.document_roles (
    tenant_id text NOT NULL,
    document_id text NOT NULL,
    role_name text NOT NULL,
    PRIMARY KEY (tenant_id, document_id, role_name),
    FOREIGN KEY (tenant_id, document_id)
        REFERENCES rag.documents (tenant_id, document_id) ON DELETE CASCADE
);

CREATE TABLE rag.chunks (
    tenant_id text NOT NULL,
    document_id text NOT NULL,
    chunk_id text NOT NULL,
    body text NOT NULL,
    embedding public.vector(384) NOT NULL,
    PRIMARY KEY (tenant_id, document_id, chunk_id),
    FOREIGN KEY (tenant_id, document_id)
        REFERENCES rag.documents (tenant_id, document_id) ON DELETE CASCADE
);

GRANT USAGE ON SCHEMA rag TO rag_api, rag_acl_reader;
GRANT SELECT ON rag.role_memberships, rag.document_roles TO rag_acl_reader;

-- The function owner can read ACLs. The API role can only evaluate its own request context.
CREATE FUNCTION rag.can_read_document(candidate_tenant text, candidate_document text)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog
AS $policy$
    SELECT EXISTS (
        SELECT 1
        FROM rag.role_memberships AS membership
        JOIN rag.document_roles AS grant_row
          ON grant_row.tenant_id = membership.tenant_id
         AND grant_row.role_name = membership.role_name
        WHERE membership.issuer = current_setting('rag.issuer', true)
          AND membership.subject = current_setting('rag.subject', true)
          AND grant_row.tenant_id = candidate_tenant
          AND grant_row.document_id = candidate_document
    );
$policy$;

ALTER FUNCTION rag.can_read_document(text, text) OWNER TO rag_acl_reader;
REVOKE ALL ON FUNCTION rag.can_read_document(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION rag.can_read_document(text, text) TO rag_api;

ALTER TABLE rag.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE rag.documents FORCE ROW LEVEL SECURITY;
CREATE POLICY document_access ON rag.documents FOR SELECT TO rag_api
    USING (rag.can_read_document(tenant_id, document_id));

ALTER TABLE rag.chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE rag.chunks FORCE ROW LEVEL SECURITY;
CREATE POLICY chunk_access ON rag.chunks FOR SELECT TO rag_api
    USING (rag.can_read_document(tenant_id, document_id));

GRANT SELECT ON rag.documents, rag.chunks TO rag_api;

COMMIT;

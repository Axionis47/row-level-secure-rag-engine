# Row-Level Secure RAG Engine

An internal knowledge assistant needs to search company documents with the same access rules as the source system. This API retrieves relevant passages and prepares an answer using only passages that PostgreSQL permits the caller to read. The demo uses two tenants, three identities, a public SEC filing, and two synthetic acquisition memos.

## Why it matters now

Enterprise IT teams need to let employees use an assistant without exposing restricted material. Microsoft’s published Copilot architecture puts document permissions before grounding and generation. This demo verifies that a junior employee and an executive can ask the same question and receive results that reflect their document access. [Microsoft Copilot data protection](https://learn.microsoft.com/en-us/copilot/plan/architecture-data-protection-auditing)

## Run the local demo

From this directory, use Python 3.11 or newer, Docker with Compose, and a dedicated local database. The Compose file binds the PostgreSQL port to loopback. These commands generate local-only passwords and a test token key in memory.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt

export RAG_ADMIN_PASSWORD="$(python -c 'import secrets; print(secrets.token_hex(24))')"
export RAG_READER_PASSWORD="$(python -c 'import secrets; print(secrets.token_hex(24))')"
export RAG_JWT_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export RAG_ADMIN_DSN="host=127.0.0.1 port=55404 dbname=rag user=postgres password=$RAG_ADMIN_PASSWORD"
export RAG_DATABASE_URL="host=127.0.0.1 port=55404 dbname=rag user=rag_demo password=$RAG_READER_PASSWORD"

docker compose up -d --wait
python -m rag_engine.demo setup
env -u RAG_ADMIN_DSN -u RAG_ADMIN_PASSWORD -u RAG_READER_PASSWORD \
    python -m uvicorn rag_engine.bootstrap:create_app --factory --port 8004 &
```

Keep the same shell so the demo tokens use the same test key. The database volume retains the initial administrator password across container restarts.

```sh
TOKEN="$(python -m rag_engine.demo token junior)"
curl -sS http://127.0.0.1:8004/search \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is Project Night Heron acquisition target?"}'
```

Expected response for `junior`:

```json
{"answer":"No matching sources.","sources":[]}
```

Repeat with `python -m rag_engine.demo token executive` to get the permitted M&A memo and its source.

```sh
python -m unittest discover -s tests -v
python -m rag_engine.demo verify
```

The second command uses the seeded test administrator to temporarily remove the executive role, checks that the change takes effect on the next request, then restores the role. Stop the API job and run `docker compose stop` when finished.

## Follow the request through the code

1. [`search_documents`](rag_engine/adapters/inbound/http.py) verifies the signature, issuer, audience, expiry, and subject of the Bearer token. The client sends a question and a limit. Company and role membership come from stored grants.
2. [`SearchRequest`](rag_engine/domain/search.py) validates the domain inputs, and [`SecureSearch.run`](rag_engine/application/search.py) asks the search port for passages using the verified principal.
3. [`PostgresChunkSearch.retrieve`](rag_engine/adapters/outbound/postgres.py) sets the verified issuer and subject for the current transaction. PostgreSQL applies the [row policies](db/schema.sql) on both documents and chunks. The rules join role assignments to document grants scoped to the same tenant. The query orders visible chunks using pgvector cosine distance.
4. [The answer adapter](rag_engine/adapters/outbound/answers.py) receives only the permitted passages. A request with zero visible matches returns before calling the answer adapter.

The API uses a dedicated read-only login and checks that row security is active at startup. PostgreSQL secrets for that login belong to the trusted API because the API sets transaction identity after verifying the JWT. Access changes are visible on the next request because the database rechecks current memberships each time and the application has no result cache. [PostgreSQL row security](https://www.postgresql.org/docs/16/ddl-rowsecurity.html)

## Engineering decisions

Apply document access policies in PostgreSQL before retrieval returns passages. This keeps restricted text out of the answer generator. Set the caller identity inside the retrieval transaction. This confines the identity to that database operation. The demo checks an exact query for a restricted memo and tests role removal.

## Adjacent use cases

An HR assistant could answer questions about internal policies. Reuse the retrieval checks. Provision access rules for regions, roles, and HR groups.

## Verification and live integrations

Verified three core unit tests and twelve checks against a running HTTP API, PostgreSQL 16, and pgvector 0.8.1 on the local machine. They cover anonymous and invalid identities, allowed and denied retrieval, two-way tenant isolation, direct SQL access without identity, and role removal. The local run used a temporary PostgreSQL installation with pgvector because Docker’s daemon was unavailable.

The demo uses deterministic word vectors and an extractive answer. This keeps the database authorization test independent of a model download. Set `RAG_MODEL_BASE_URL` to a trusted vLLM endpoint including `/v1`, and set `RAG_MODEL_NAME` and optionally `RAG_MODEL_API_KEY` to use generated answers. For live identities, set `RAG_JWKS_URL`, `RAG_JWT_ISSUER`, and `RAG_JWT_AUDIENCE` for an RS256 issuer, clear the demo secret, and provision the issuer and subject memberships in PostgreSQL. The live generation endpoint and external issuer were outside the local verification.

The realistic sample passage is attributed in [the corpus](fixtures/corpus.json). The names, organizations, acquisition memos, and access rules used in the isolation tests are synthetic. [SEC Form 10-K](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm)

## Project record

The local implementation was first verified on November 25, 2026. The initial commit uses May 29, 2026 as a retrospective portfolio date.

"""Provision and verify the synthetic corpus on a dedicated local database."""

import argparse
import json
import os
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import jwt
import psycopg2

from rag_engine.adapters.outbound.embeddings import HashedWordEmbeddings


PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_ISSUER = "https://identity.rag.test"
MERIDIAN_QUERY = "What is Project Night Heron acquisition target?"
JUNIPER_QUERY = "What is Project Cedar Current acquisition target?"


def setup() -> None:
    corpus = json.loads((PROJECT_ROOT / "fixtures" / "corpus.json").read_text())
    password = os.environ["RAG_READER_PASSWORD"]
    embeddings = HashedWordEmbeddings()
    with closing(psycopg2.connect(os.environ["RAG_ADMIN_DSN"])) as connection:
        with connection, connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass('rag.chunks')")
            if cursor.fetchone()[0] is None:
                cursor.execute((PROJECT_ROOT / "db" / "schema.sql").read_text())

            cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = 'rag_demo'")
            if cursor.fetchone() is None:
                cursor.execute(
                    "CREATE ROLE rag_demo LOGIN IN ROLE rag_api PASSWORD %s", (password,)
                )
            else:
                cursor.execute("ALTER ROLE rag_demo PASSWORD %s", (password,))

            for subject, tenant, role in corpus["memberships"]:
                principal = (corpus["issuer"], subject, tenant)
                cursor.execute(
                    "INSERT INTO rag.principals VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                    principal,
                )
                cursor.execute(
                    "INSERT INTO rag.role_memberships VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                    (*principal, role),
                )
            for document in corpus["documents"]:
                key = (document["tenant"], document["id"])
                cursor.execute(
                    """
                    INSERT INTO rag.documents VALUES (%s, %s, %s, %s)
                    ON CONFLICT (tenant_id, document_id)
                    DO UPDATE SET title = EXCLUDED.title, source = EXCLUDED.source
                    """,
                    (*key, document["title"], document["source"]),
                )
                for role in document["roles"]:
                    cursor.execute(
                        "INSERT INTO rag.document_roles VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                        (*key, role),
                    )
                for number, body in enumerate(document["chunks"], start=1):
                    cursor.execute(
                        """
                        INSERT INTO rag.chunks VALUES (%s, %s, %s, %s, %s::public.vector)
                        ON CONFLICT (tenant_id, document_id, chunk_id)
                        DO UPDATE SET body = EXCLUDED.body, embedding = EXCLUDED.embedding
                        """,
                        (*key, str(number), body, embeddings.embed(body)),
                    )
    print("Seeded the sample corpus and restricted rag_demo login.")


def test_token(subject: str, audience: str = "rag-api") -> str:
    return jwt.encode(
        {
            "sub": subject,
            "iss": FIXTURE_ISSUER,
            "aud": audience,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        os.environ["RAG_JWT_SECRET"],
        algorithm="HS256",
    )


def search(
    question: str, subject: str | None, audience: str = "rag-api"
) -> tuple[int, dict]:
    endpoint = os.getenv("RAG_API_URL", "http://127.0.0.1:8004").rstrip("/") + "/search"
    headers = {"Content-Type": "application/json"}
    if subject is not None:
        headers["Authorization"] = f"Bearer {test_token(subject, audience)}"
    request = Request(
        endpoint, data=json.dumps({"question": question}).encode(), headers=headers
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def set_executive_access(enabled: bool) -> None:
    with closing(psycopg2.connect(os.environ["RAG_ADMIN_DSN"])) as connection:
        with connection, connection.cursor() as cursor:
            if enabled:
                cursor.execute(
                    """
                    INSERT INTO rag.role_memberships VALUES (%s, 'executive', 'meridian', 'executive')
                    ON CONFLICT DO NOTHING
                    """,
                    (FIXTURE_ISSUER,),
                )
            else:
                cursor.execute(
                    """
                    DELETE FROM rag.role_memberships
                    WHERE issuer = %s AND subject = 'executive'
                      AND tenant_id = 'meridian' AND role_name = 'executive'
                    """,
                    (FIXTURE_ISSUER,),
                )


def verify() -> None:
    empty = (200, {"answer": "No matching sources.", "sources": []})
    assert search(MERIDIAN_QUERY, None)[0] == 401, "Authentication required"
    assert search(MERIDIAN_QUERY, "executive", "other-api")[0] == 401, "Audience mismatch"
    assert search(MERIDIAN_QUERY, "unknown") == empty, "Unknown identity"
    assert search(MERIDIAN_QUERY, "junior") == empty, "Junior access to the M&A memo"
    for question, subject, forbidden_name in (
        (JUNIPER_QUERY, "executive", "Mariner Labs"),
        (MERIDIAN_QUERY, "partner", "Alderlake Robotics"),
    ):
        status, body = search(question, subject)
        assert status == 200 and forbidden_name not in json.dumps(body), "Cross-tenant access"
    assert search(MERIDIAN_QUERY, " ")[0] == 401, "Blank identity subject"
    for question, subject, document in (
        (MERIDIAN_QUERY, "executive", "fixture:meridian/m-and-a"),
        (JUNIPER_QUERY, "partner", "fixture:juniper/m-and-a"),
        ("Which smartphones and computers does the company sell?", "junior", "apple-2025"),
    ):
        status, body = search(question, subject)
        assert status == 200 and any(
            document in (item["source"], item["document_id"]) for item in body["sources"]
        ), f"Expected authorized source {document}"

    with closing(psycopg2.connect(os.environ["RAG_DATABASE_URL"])) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM rag.chunks")
            assert cursor.fetchone() == (0,), "Missing DB identity must deny all rows"

    set_executive_access(False)
    try:
        assert search(MERIDIAN_QUERY, "executive") == empty, "Role removal must apply immediately"
    finally:
        set_executive_access(True)
    print("Passed 12 checks for authentication, access, tenant isolation, and revocation.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("setup", "token", "verify"))
    parser.add_argument("subject", nargs="?", choices=("junior", "executive", "partner"))
    args = parser.parse_args()
    if args.action == "setup":
        setup()
    elif args.action == "verify":
        verify()
    elif args.subject is None:
        parser.error("token requires a subject")
    else:
        print(test_token(args.subject))


if __name__ == "__main__":
    main()

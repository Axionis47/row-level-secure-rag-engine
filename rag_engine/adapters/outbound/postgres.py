from collections.abc import Sequence
from contextlib import closing

import psycopg2

from rag_engine.application.search import RetrievalUnavailable
from rag_engine.domain.search import Chunk, Principal


class PostgresChunkSearch:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def verify_read_role(self) -> None:
        with closing(psycopg2.connect(self.dsn, connect_timeout=5)) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT row_security_active('rag.documents'::regclass),
                           row_security_active('rag.chunks'::regclass),
                           pg_has_role(current_user, 'rag_api', 'USAGE'),
                           pg_has_role(current_user, 'rag_acl_reader', 'MEMBER')
                    """
                )
                if cursor.fetchone() != (True, True, True, False):
                    raise RuntimeError("Use a restricted database login that inherits rag_api.")

    def retrieve(
        self, principal: Principal, embedding: Sequence[float], limit: int
    ) -> tuple[Chunk, ...]:
        try:
            with closing(psycopg2.connect(self.dsn, connect_timeout=5)) as connection:
                with connection, connection.cursor() as cursor:
                    # Local GUCs expire with the transaction before a connection can be reused.
                    cursor.execute(
                        """
                        SELECT set_config('rag.issuer', %s, true),
                               set_config('rag.subject', %s, true)
                        """,
                        (principal.issuer, principal.subject),
                    )
                    cursor.execute(
                        """
                        WITH ranked AS (
                            SELECT chunks.document_id, documents.title, documents.source,
                                   chunks.body, chunks.tenant_id, chunks.chunk_id,
                                   chunks.embedding OPERATOR(public.<=>) %s::public.vector AS distance
                            FROM rag.chunks AS chunks
                            JOIN rag.documents AS documents USING (tenant_id, document_id)
                        )
                        SELECT document_id, title, source, body
                        FROM ranked
                        WHERE distance < 0.75
                        ORDER BY distance, tenant_id, document_id, chunk_id
                        LIMIT %s
                        """,
                        (list(embedding), limit),
                    )
                    return tuple(Chunk(*row) for row in cursor.fetchall())
        except psycopg2.Error as error:
            raise RetrievalUnavailable("Search is temporarily unavailable.") from error

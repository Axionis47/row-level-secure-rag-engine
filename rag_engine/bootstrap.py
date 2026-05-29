import os

from rag_engine.adapters.inbound.http import SignedIdentity, create_api
from rag_engine.adapters.outbound.answers import ExtractiveAnswer, VllmAnswer
from rag_engine.adapters.outbound.embeddings import HashedWordEmbeddings
from rag_engine.adapters.outbound.postgres import PostgresChunkSearch
from rag_engine.application.search import SecureSearch


def create_app():
    identity = SignedIdentity(
        issuer=os.getenv("RAG_JWT_ISSUER", "https://identity.rag.test"),
        audience=os.getenv("RAG_JWT_AUDIENCE", "rag-api"),
        secret=os.getenv("RAG_JWT_SECRET", ""),
        jwks_url=os.getenv("RAG_JWKS_URL", ""),
    )
    chunks = PostgresChunkSearch(os.environ["RAG_DATABASE_URL"])
    chunks.verify_read_role()
    model_url = os.getenv("RAG_MODEL_BASE_URL")
    writer = (
        VllmAnswer(model_url, os.environ["RAG_MODEL_NAME"], os.getenv("RAG_MODEL_API_KEY", ""))
        if model_url
        else ExtractiveAnswer()
    )
    return create_api(SecureSearch(HashedWordEmbeddings(), chunks, writer), identity)

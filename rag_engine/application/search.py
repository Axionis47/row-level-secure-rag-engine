from collections.abc import Sequence
from typing import Protocol

from rag_engine.domain.search import Chunk, Principal, SearchRequest, SearchResult


class Embeddings(Protocol):
    def embed(self, text: str) -> Sequence[float]: ...


class ChunkSearch(Protocol):
    def retrieve(
        self, principal: Principal, embedding: Sequence[float], limit: int
    ) -> tuple[Chunk, ...]: ...


class AnswerWriter(Protocol):
    def answer(self, question: str, chunks: tuple[Chunk, ...]) -> str: ...


class RetrievalUnavailable(Exception):
    pass


class GenerationUnavailable(Exception):
    pass


class SecureSearch:
    def __init__(
        self, embeddings: Embeddings, chunks: ChunkSearch, writer: AnswerWriter
    ) -> None:
        self.embeddings = embeddings
        self.chunks = chunks
        self.writer = writer

    def run(self, principal: Principal, request: SearchRequest) -> SearchResult:
        embedding = self.embeddings.embed(request.question)
        if not any(embedding):
            return SearchResult("No matching sources.", ())

        chunks = self.chunks.retrieve(principal, embedding, request.limit)
        if not chunks:
            return SearchResult("No matching sources.", ())

        return SearchResult(self.writer.answer(request.question, chunks), chunks)

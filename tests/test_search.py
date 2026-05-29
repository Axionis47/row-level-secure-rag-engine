import unittest

from rag_engine.application.search import SecureSearch
from rag_engine.domain.search import Chunk, Principal, SearchRequest


class EmbeddingStub:
    def embed(self, text: str) -> list[float]:
        return [1.0, 0.0]


class RecordingSearch:
    def __init__(self, chunks: tuple[Chunk, ...]) -> None:
        self.chunks = chunks
        self.calls = []

    def retrieve(self, principal, embedding, limit):
        self.calls.append((principal, embedding, limit))
        return self.chunks


class RecordingWriter:
    def __init__(self) -> None:
        self.calls = []

    def answer(self, question, chunks):
        self.calls.append((question, chunks))
        return "Grounded answer"


class SecureSearchTests(unittest.TestCase):
    def test_uses_verified_identity_and_forwards_only_retrieved_chunks(self):
        principal = Principal("https://identity.rag.test", "executive")
        allowed = (Chunk("m-and-a", "Memo", "fixture:meridian", "Authorized content"),)
        database = RecordingSearch(allowed)
        writer = RecordingWriter()
        result = SecureSearch(EmbeddingStub(), database, writer).run(
            principal, SearchRequest("Query", limit=2)
        )
        self.assertEqual(database.calls, [(principal, [1.0, 0.0], 2)])
        self.assertEqual(writer.calls, [("Query", allowed)])
        self.assertEqual(result.sources, allowed)

    def test_empty_retrieval_never_calls_the_model(self):
        writer = RecordingWriter()
        result = SecureSearch(EmbeddingStub(), RecordingSearch(()), writer).run(
            Principal("https://identity.rag.test", "junior"), SearchRequest("Query")
        )
        self.assertEqual(result.answer, "No matching sources.")
        self.assertEqual(writer.calls, [])

    def test_rejects_blank_questions_and_excessive_limits(self):
        with self.assertRaises(ValueError):
            SearchRequest("   ")
        with self.assertRaises(ValueError):
            SearchRequest("Query", limit=11)

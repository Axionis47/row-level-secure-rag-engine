from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    issuer: str
    subject: str


@dataclass(frozen=True)
class SearchRequest:
    question: str
    limit: int = 3

    def __post_init__(self) -> None:
        question = self.question.strip()
        if not question or len(question) > 2000:
            raise ValueError("Question must contain 1 to 2000 characters.")
        if not 1 <= self.limit <= 10:
            raise ValueError("Limit must be between 1 and 10.")
        object.__setattr__(self, "question", question)


@dataclass(frozen=True)
class Chunk:
    document_id: str
    title: str
    source: str
    body: str


@dataclass(frozen=True)
class SearchResult:
    answer: str
    sources: tuple[Chunk, ...]

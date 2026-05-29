from dataclasses import asdict
from typing import Annotated

import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.application.search import GenerationUnavailable, RetrievalUnavailable, SecureSearch
from rag_engine.domain.search import Principal, SearchRequest


class SignedIdentity:
    def __init__(self, issuer: str, audience: str, secret: str = "", jwks_url: str = "") -> None:
        if bool(secret) == bool(jwks_url):
            raise ValueError("Configure exactly one JWT key source.")
        if secret and len(secret.encode()) < 32:
            raise ValueError("The local demo secret must contain at least 32 bytes.")
        self.issuer = issuer
        self.audience = audience
        self.secret = secret
        self.jwks = jwt.PyJWKClient(jwks_url, timeout=5) if jwks_url else None

    def verify(self, token: str) -> Principal:
        if self.jwks is None:
            key, algorithm = self.secret, "HS256"
        else:
            key, algorithm = self.jwks.get_signing_key_from_jwt(token).key, "RS256"
        claims = jwt.decode(
            token,
            key,
            algorithms=[algorithm],
            issuer=self.issuer,
            audience=self.audience,
            options={"require": ["sub", "iss", "aud", "exp"]},
        )
        if not isinstance(claims["sub"], str) or not claims["sub"].strip():
            raise jwt.InvalidTokenError("Subject must be a nonempty string.")
        return Principal(self.issuer, claims["sub"])


class SearchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(max_length=2000)
    limit: int = Field(default=3, ge=1, le=10, strict=True)


def create_api(search: SecureSearch, identity: SignedIdentity) -> FastAPI:
    app = FastAPI(title="Row-Level Secure RAG")
    bearer = HTTPBearer(auto_error=False)

    @app.post("/search")
    def search_documents(
        body: SearchBody,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> dict:
        if credentials is None:
            raise HTTPException(401, "Bearer token required.", {"WWW-Authenticate": "Bearer"})
        try:
            principal = identity.verify(credentials.credentials)
        except jwt.PyJWTError as error:
            raise HTTPException(401, "Invalid identity token.", {"WWW-Authenticate": "Bearer"}) from error
        try:
            request = SearchRequest(body.question, body.limit)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        try:
            return asdict(search.run(principal, request))
        except (RetrievalUnavailable, GenerationUnavailable) as error:
            raise HTTPException(503, str(error)) from error

    return app

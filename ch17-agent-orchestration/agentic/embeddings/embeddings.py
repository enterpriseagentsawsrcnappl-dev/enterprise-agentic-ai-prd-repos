"""Embedding providers (PRD-007), exposed through LangChain's Embeddings interface.

* AzureOpenAIEmbedder: production path. Azure OpenAI deployment of text-embedding-3-small
  (1536 dimensions) via langchain-openai.
* LocalHashEmbedder: deterministic, offline feature-hashing embedder used for local
  development, CI and the demo seed. It is lexical-semantic (unigram + bigram hashing),
  not a neural model, and it is labelled as such in /v1/meta/build and the UI.

Both produce L2-normalised vectors of the same dimensionality, so the pgvector cosine
index and the collection-level dimension check behave identically.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

from langchain_core.embeddings import Embeddings

from agentic.core.config import Settings

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    "a an and are as at be by for from has have in is it its of on or that the this to was were will with".split()
)


class LocalHashEmbedder(Embeddings):
    model_name = "local-hash-v1"

    def __init__(self, dimensions: int = 1536) -> None:
        self.dimensions = dimensions

    def _features(self, text: str) -> Counter[str]:
        tokens = [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]
        feats: Counter[str] = Counter(tokens)
        feats.update(f"{a}_{b}" for a, b in zip(tokens, tokens[1:]))
        return feats

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        for feature, count in self._features(text).items():
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vec[index] += sign * (1.0 + math.log(count))
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class AzureOpenAIEmbedder(Embeddings):
    def __init__(self, settings: Settings) -> None:
        from langchain_openai import AzureOpenAIEmbeddings

        if not settings.azure_openai_endpoint or not settings.azure_openai_api_key:
            raise RuntimeError("EMBEDDING_PROVIDER=azure_openai requires AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY")
        self.model_name = settings.azure_openai_embedding_deployment
        self.dimensions = settings.embedding_dimensions
        self._client = AzureOpenAIEmbeddings(
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key.get_secret_value(),
            api_version=settings.azure_openai_api_version,
            azure_deployment=settings.azure_openai_embedding_deployment,
            dimensions=settings.embedding_dimensions,
            max_retries=2,
            timeout=20,
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._client.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._client.embed_query(text)


def build_embedder(settings: Settings) -> Embeddings:
    if settings.embedding_provider == "azure_openai":
        return AzureOpenAIEmbedder(settings)
    return LocalHashEmbedder(settings.embedding_dimensions)


def embedder_model_name(embedder: Embeddings) -> str:
    return getattr(embedder, "model_name", type(embedder).__name__)


def vector_literal(vec: list[float]) -> str:
    """pgvector text input format, e.g. [0.1,0.2,...]."""
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"

"""Embedding abstraction.

HashingEmbedder is a LOCAL, dependency-free *lexical* embedder (hashed bag-of-words, crude
prefix stemming). It is NOT a semantic model: it matches shared words, not meaning. Replace it
with a real embedding model behind `Embedder` for semantic retrieval (see README).
"""
import hashlib
import math
import re
from abc import ABC, abstractmethod

from app.core.config import Settings
from app.core.exceptions import ConfigurationError

_STOP = set("a an and are as at be by for from has have in is it of on or that the this to was were with what which who how do does can should may might given about into per".split())


def tokenize(text: str) -> list[str]:
    toks = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP and len(t) > 1]
    return [t[:6] for t in toks]  # crude stemming: glycemic/glycemia -> glycem


class Embedder(ABC):
    dim: int

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashingEmbedder(Embedder):
    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for tok in tokenize(text):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            vec[h % self.dim] += 1.0 if (h >> 64) & 1 else -1.0
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else vec


def build_embedder(settings: Settings) -> Embedder:
    if settings.embedding_model == "hashing":
        return HashingEmbedder(settings.embedding_dim)
    raise ConfigurationError(f"Embedding model '{settings.embedding_model}' is not implemented; only 'hashing' is.")

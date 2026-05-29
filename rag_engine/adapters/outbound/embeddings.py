import re
from hashlib import blake2b


class HashedWordEmbeddings:
    """Repeatable offline demo vectors with no model download."""

    dimensions = 384

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for word in re.findall(r"[^\W_]+", text.lower()):
            value = int.from_bytes(blake2b(word.encode(), digest_size=8).digest(), "big")
            vector[(value >> 1) % self.dimensions] += 1.0 if value & 1 else -1.0
        return vector

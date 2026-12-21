"""Vector search over knowledge passages, in a local ChromaDB.

It stores only passage IDs and vectors. PostgreSQL holds the text and decides what may be shown,
so a deleted document can never be quoted even if its vectors were left behind.
"""

import threading
import uuid
from collections.abc import Callable
from pathlib import Path

Embedder = Callable[[list[str]], list]
_BATCH = 64


class KnowledgeIndex:
    def __init__(self, directory: Path, embed: Embedder | None = None):
        self._directory = directory
        self._embed = embed
        self._collection = None
        self._lock = threading.Lock()

    def _open(self):
        """Opened on first use: ChromaDB is slow to import, and most requests do not need it."""
        with self._lock:
            if self._collection is None:
                import chromadb
                from chromadb.config import Settings as ChromaSettings

                if self._embed is None:
                    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

                    # Runs on this machine. Downloads the model (about 80 MB) the first time.
                    self._embed = ONNXMiniLM_L6_V2()
                self._directory.mkdir(parents=True, exist_ok=True)
                client = chromadb.PersistentClient(
                    str(self._directory), ChromaSettings(anonymized_telemetry=False)
                )
                self._collection = client.get_or_create_collection(
                    "passages",
                    embedding_function=None,
                    configuration={"hnsw": {"space": "cosine"}},
                )
            return self._collection

    def add(self, passages: list[tuple[uuid.UUID, str]], *, is_demo: bool) -> None:
        collection = self._open()
        for start in range(0, len(passages), _BATCH):
            batch = passages[start : start + _BATCH]
            collection.upsert(
                ids=[str(key) for key, _ in batch],
                embeddings=self._embed([text for _, text in batch]),
                metadatas=[{"is_demo": is_demo}] * len(batch),
            )

    def remove(self, keys: list[uuid.UUID]) -> None:
        if keys:
            self._open().delete(ids=[str(k) for k in keys])

    def remove_all_except(self, keys: set[uuid.UUID]) -> None:
        stored = self._open().get(include=[])["ids"]
        self.remove([uuid.UUID(k) for k in stored if uuid.UUID(k) not in keys])

    def search(self, text: str, *, is_demo: bool, limit: int) -> list[tuple[uuid.UUID, float]]:
        """The closest passages with their cosine similarity, best first."""
        found = self._open().query(
            query_embeddings=self._embed([text]),
            n_results=limit,
            where={"is_demo": is_demo},
            include=["distances"],
        )
        return [
            (uuid.UUID(key), 1 - distance)
            for key, distance in zip(found["ids"][0], found["distances"][0], strict=True)
        ]

    def count(self) -> int:
        return self._open().count()

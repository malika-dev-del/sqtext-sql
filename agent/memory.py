"""Conversation memory backed by ChromaDB for semantic (vector) retrieval."""
from __future__ import annotations
import os
import uuid
from datetime import datetime, timezone

import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
CHROMA_PATH = os.path.join(_DATA_DIR, "chroma")


class ConversationMemory:
    """Persist Q&A pairs and retrieve them by semantic similarity."""

    def __init__(self, path: str = CHROMA_PATH) -> None:
        os.makedirs(path, exist_ok=True)
        self._client = chromadb.PersistentClient(path=path)
        self._ef = DefaultEmbeddingFunction()
        self._col = self._client.get_or_create_collection(
            name="conversation_memory",
            embedding_function=self._ef,
        )

    def add(self, question: str, answer: str) -> None:
        """Store a Q&A pair; embeds the combined text for later retrieval."""
        doc_id = str(uuid.uuid4())
        document = f"Q: {question}\nA: {answer}"
        self._col.add(
            ids=[doc_id],
            documents=[document],
            metadatas=[{
                "question": question[:500],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }],
        )

    def retrieve(self, query: str, n_results: int = 3) -> list[dict]:
        """Return the n most semantically relevant past Q&A pairs."""
        total = self._col.count()
        if total == 0:
            return []
        n = min(n_results, total)
        results = self._col.query(
            query_texts=[query],
            n_results=n,
            include=["documents", "metadatas", "distances"],
        )
        out = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            out.append({
                "document": doc,
                "timestamp": meta.get("timestamp", ""),
                "similarity": round(1.0 - dist, 4),
            })
        return out

    def count(self) -> int:
        return self._col.count()

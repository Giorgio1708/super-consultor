import os

import chromadb
from dotenv import load_dotenv

from bot.embedder import model as _embedder

load_dotenv(override=True)

CHROMA_PATH = os.getenv("CHROMA_PATH", "./data/chroma_db")
COLLECTION_NAME = "master_escala"
TOP_K = int(os.getenv("RAG_TOP_K", "5"))
MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.35"))

_client = chromadb.PersistentClient(path=CHROMA_PATH)


def _get_collection() -> chromadb.Collection:
    return _client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def retrieve(query: str) -> str:
    """
    Busca en ChromaDB los chunks más relevantes para la pregunta.

    Retorna un string con el contexto concatenado listo para inyectar
    en el prompt de Claude. Si ningún chunk supera MIN_SCORE, retorna "".
    Un contexto vacío activa el mensaje de fallback en llm.py (no inventa).
    """
    embedding = _embedder.encode(query).tolist()
    collection = _get_collection()

    if collection.count() == 0:
        return ""

    results = collection.query(
        query_embeddings=[embedding],
        n_results=min(TOP_K, collection.count()),
        include=["documents", "distances"],
    )

    docs = results["documents"][0]
    distances = results["distances"][0]

    # ChromaDB cosine distance: 0 = idéntico, 2 = opuesto.
    # Convertimos a similitud [0, 1]: sim = 1 - dist/2
    filtered = [
        doc
        for doc, dist in zip(docs, distances)
        if (1 - dist / 2) >= MIN_SCORE
    ]

    return "\n\n---\n\n".join(filtered)

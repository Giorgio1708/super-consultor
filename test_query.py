"""Busca contenido específico en ChromaDB y muestra el texto completo de los chunks relevantes."""
import os
os.environ["CHROMA_PATH"] = "./data/chroma_db"

import chromadb
from sentence_transformers import SentenceTransformer

embedder = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
client = chromadb.PersistentClient(path="./data/chroma_db")
collection = client.get_collection("master_escala")

queries = [
    "me gaste 50mil y no he vendido que hago",
    "apagar campana 30 mil pesos sin ventas",
    "cuando apagar una campana publicitaria",
]

for q in queries:
    print(f"\n{'='*60}")
    print(f"QUERY: {q}")
    print('='*60)
    emb = embedder.encode(q).tolist()
    results = collection.query(
        query_embeddings=[emb],
        n_results=3,
        include=["documents", "distances", "metadatas"],
    )
    for doc, dist, meta in zip(
        results["documents"][0],
        results["distances"][0],
        results["metadatas"][0],
    ):
        sim = 1 - dist / 2
        print(f"\n[score={sim:.3f}] {meta['source']}")
        print(doc[:500])
        print("---")

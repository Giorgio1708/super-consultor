"""Diagnóstico: muestra los scores reales del RAG para una pregunta."""
import os
os.environ["CHROMA_PATH"] = "./data/chroma_db"

import chromadb
from sentence_transformers import SentenceTransformer

QUERY = "me gaste 50mil y no he vendido, que hago?"

embedder = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
client = chromadb.PersistentClient(path="./data/chroma_db")
collection = client.get_collection("master_escala")

print(f"Query: {QUERY}")
print(f"Total chunks en DB: {collection.count()}")
print()

emb = embedder.encode(QUERY).tolist()
results = collection.query(
    query_embeddings=[emb],
    n_results=8,
    include=["documents", "distances", "metadatas"],
)

for i, (doc, dist, meta) in enumerate(zip(
    results["documents"][0],
    results["distances"][0],
    results["metadatas"][0],
)):
    sim = 1 - dist / 2
    print(f"[{i+1}] score={sim:.3f} | fuente={meta['source']}")
    print(f"     {doc[:150]}")
    print()

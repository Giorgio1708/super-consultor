"""Verifica si el texto almacenado en ChromaDB tiene problemas de encoding."""
import os
os.environ["CHROMA_PATH"] = "./data/chroma_db"

import chromadb
from sentence_transformers import SentenceTransformer

embedder = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
client = chromadb.PersistentClient(path="./data/chroma_db")
collection = client.get_collection("master_escala")

emb = embedder.encode("me gaste dinero y no he vendido").tolist()
results = collection.query(query_embeddings=[emb], n_results=2, include=["documents"])

# Mostrar el texto real (en UTF-8, no cp1252)
for doc in results["documents"][0]:
    # Contar caracteres de reemplazo
    bad_chars = doc.count("�")
    total = len(doc)
    print(f"Chars totales: {total} | Chars invalidos: {bad_chars} ({bad_chars/total*100:.1f}%)")
    print(repr(doc[:200]))
    print()

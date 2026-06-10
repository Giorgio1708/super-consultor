"""
Singleton del modelo de embeddings — compartido por rag.py y videos.py
para evitar cargarlo dos veces en memoria.
"""

from sentence_transformers import SentenceTransformer

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"

# Se carga una sola vez al importar cualquier módulo que use este archivo
model = SentenceTransformer(MODEL_NAME)

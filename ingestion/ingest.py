"""
Ingestion pipeline: convierte los archivos del programa → ChromaDB.

Formatos soportados: .txt, .docx, .pdf
Escanea recursivamente la carpeta TRANSCRIPTIONS_PATH.

Usage:
    python -m ingestion.ingest

Re-ejecutar es idempotente — los chunks existentes se reemplazan via upsert.
"""

import os
import sys
from pathlib import Path

import chromadb
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer

load_dotenv(override=True)

CHROMA_PATH = os.getenv("CHROMA_PATH", "./data/chroma_db")
TRANS_PATH = os.getenv("TRANSCRIPTIONS_PATH", "./data/transcriptions")
COLLECTION_NAME = "master_escala"
EMBEDDING_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150


# ── Extractores de texto ──────────────────────────────────────────────────────

def extract_txt(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def extract_docx(path: Path) -> str:
    from docx import Document
    doc = Document(str(path))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return "\n\n".join(paragraphs)


def extract_pdf(path: Path) -> str:
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            pages.append(text.strip())
    return "\n\n".join(pages)


EXTRACTORS = {
    ".txt":  extract_txt,
    ".docx": extract_docx,
    ".pdf":  extract_pdf,
}


# ── Chunking ──────────────────────────────────────────────────────────────────

def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        start += size - overlap
    return chunks


# ── Pipeline principal ────────────────────────────────────────────────────────

def ingest() -> None:
    # Busca recursivamente todos los archivos soportados
    all_files = [
        f for f in Path(TRANS_PATH).rglob("*")
        if f.is_file() and f.suffix.lower() in EXTRACTORS
    ]

    if not all_files:
        print(f"[ERROR] No se encontraron archivos .txt/.docx/.pdf en: {TRANS_PATH}")
        sys.exit(1)

    # Prefiere DOCX sobre PDF cuando existen ambos con el mismo stem
    # (evita indexar el mismo contenido dos veces)
    by_stem: dict[str, Path] = {}
    priority = {".docx": 0, ".txt": 1, ".pdf": 2}
    for f in all_files:
        key = f.stem.lower()
        if key not in by_stem or priority[f.suffix.lower()] < priority[by_stem[key].suffix.lower()]:
            by_stem[key] = f

    selected_files = sorted(by_stem.values(), key=lambda f: f.name)
    skipped = len(all_files) - len(selected_files)
    if skipped:
        print(f"[INFO] {skipped} archivo(s) omitido(s) por duplicado (se usa el DOCX sobre el PDF).\n")

    print(f"Cargando modelo de embeddings '{EMBEDDING_MODEL}'...")
    print("(La primera vez descarga ~420 MB — puede tardar unos minutos)\n")
    embedder = SentenceTransformer(EMBEDDING_MODEL)

    client = chromadb.PersistentClient(path=CHROMA_PATH)
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    total_chunks = 0
    for filepath in selected_files:
        ext = filepath.suffix.lower()
        # Nombre seguro para terminales Windows que no soportan emojis (cp1252)
        enc = sys.stdout.encoding or "utf-8"
        safe_name = filepath.name.encode(enc, errors="replace").decode(enc)
        print(f"[{ext.upper()[1:]}] {safe_name}")
        try:
            text = EXTRACTORS[ext](filepath)
        except Exception as e:
            print(f"  [ERROR] No se pudo leer: {e}")
            continue

        if not text.strip():
            print("  [SKIP] Archivo vacio, ignorado.")
            continue

        chunks = chunk_text(text)
        embeddings = embedder.encode(chunks, show_progress_bar=True).tolist()
        ids = [f"{filepath.stem}_chunk_{i}" for i in range(len(chunks))]
        metadatas = [{"source": filepath.name, "chunk": i} for i in range(len(chunks))]

        collection.upsert(ids=ids, embeddings=embeddings, documents=chunks, metadatas=metadatas)
        total_chunks += len(chunks)
        print(f"  [OK] {len(chunks)} chunks indexados\n")

    print(f"-------------------------------------")
    print(f"Listo. Colección '{COLLECTION_NAME}': {collection.count()} chunks en total.")
    print(f"Añadidos esta sesión: {total_chunks}")


if __name__ == "__main__":
    ingest()

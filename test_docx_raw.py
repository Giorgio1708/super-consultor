"""Lee el DOCX directamente y muestra si los acentos están bien o corruptos."""
from docx import Document
from pathlib import Path

# Busca el primer docx disponible
docx_files = list(Path("data/transcriptions").rglob("*.docx"))
print(f"DOCX encontrados: {[str(f) for f in docx_files[:3]]}")

path = docx_files[0]
print(f"\nLeyendo: {path}")
doc = Document(str(path))

for i, para in enumerate(doc.paragraphs[:20]):
    if para.text.strip():
        bad = para.text.count("�")
        print(f"[p{i}] bad_chars={bad} | {repr(para.text[:120])}")

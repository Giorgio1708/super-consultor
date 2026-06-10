"""
Recomendador de videos del programa Master Escala.

Dos funciones públicas:

  find_exact_match(question)
      Busca palabras de la pregunta que aparezcan literalmente en un título
      de video (nombres de herramientas: "Releasit", "Dropi", "Shopify"…).
      Alta confianza — se muestra incluso cuando el bot deriva al consultor,
      porque el estudiante está buscando ese recurso específicamente.

  find_relevant_video(question)
      Búsqueda semántica conservadora (umbral 0.65).
      Solo se muestra cuando el bot respondió con contenido propio.
"""

import json
import os
import re as _re
from pathlib import Path

import numpy as np

from bot.embedder import model as _embedder

# Ruta al catálogo de videos
_VIDEOS_PATH = Path(os.getenv("VIDEOS_PATH", "./data/videos.json"))

# Umbral mínimo de similitud semántica para find_relevant_video (0–1)
_MIN_VIDEO_SCORE = float(os.getenv("VIDEO_MIN_SCORE", "0.65"))

# Módulos que no deben recomendarse (contenido privado / sin acceso)
_SKIP_MODULES = {
    "etapa 4 (private course)",
    "etapa 5 (private course)",
    "módulo avanzado - empresarios dropshipping (private)",
    "módulo avanzado - growth partner (private)",
}

# Títulos genéricos que no aportan como recomendación
_SKIP_TITLES = {
    "módulo privado - sin acceso",
    "advertencia de plagio o distribución",
    "bienvenido al máster escala",
    "recorrido por la plataforma",
    "beneficios de la comunidad",
}

# Palabras muy comunes que no son nombres de herramientas aunque tengan ≥5 chars
_COMMON_WORDS = {
    "como", "para", "este", "esta", "esto", "pero", "porque", "cuando", "donde",
    "tiene", "tengo", "hacer", "hago", "ahora", "puedo", "debo", "quiero",
    "todo", "todos", "cada", "algo", "parte", "tanto", "mismo", "bien", "solo",
    "hasta", "desde", "entre", "sobre", "antes", "siempre", "nunca", "nada",
    "nadie", "otros", "otras", "estos", "estas", "alguna", "algun",
    "pagina", "tienda", "video", "videos", "curso", "modulo", "clase",
    "enlace", "linea", "punto", "forma", "manera", "lugar", "tiempo",
    "precio", "valor", "numero", "cuenta", "dinero", "pesos", "plata",
    "cliente", "clientes", "pedido", "pedidos", "orden", "ordenes",
    "producto", "productos", "venta", "ventas", "anuncio", "anuncios",
    "problema", "problemas", "gracias", "bueno", "buena", "buenisimo",
    "perfecto", "entrega", "entrego", "entrega", "inicio", "iniciar",
}


def _load_catalog() -> list[dict]:
    if not _VIDEOS_PATH.exists():
        return []
    with open(_VIDEOS_PATH, encoding="utf-8") as f:
        all_videos = json.load(f)
    return [
        v for v in all_videos
        if v.get("enlace", "").startswith("http")
        and v.get("titulo", "").strip().lower() not in _SKIP_TITLES
        and v.get("modulo", "").strip().lower() not in _SKIP_MODULES
    ]


# ── Inicialización al importar ────────────────────────────────────────────────

_catalog: list[dict] = _load_catalog()

# Embeddings de los títulos: matriz (N, dim), normalizada para coseno
_title_embeddings: np.ndarray | None = None

if _catalog:
    _titles = [v["titulo"] for v in _catalog]
    _title_embeddings = _embedder.encode(_titles, show_progress_bar=False)
    norms = np.linalg.norm(_title_embeddings, axis=1, keepdims=True)
    _title_embeddings = _title_embeddings / np.maximum(norms, 1e-9)


# ── API pública ───────────────────────────────────────────────────────────────

def find_exact_match(question: str) -> dict | None:
    """
    Busca palabras de la pregunta que aparezcan LITERALMENTE en un título de video.

    Diseñado para nombres de herramientas y plataformas:
      "cual es el enlace de releasit" → "Instalando y configurando Releasit"
      "como instalo dropify"          → "Instalando App Dropify"
      "donde configuro el pixel"      → "8. Crea y configura tu Pixel."

    Filtra palabras comunes (stopwords ampliadas) para evitar falsos positivos.
    Entre los videos que hacen match, retorna el de mayor score semántico.

    Alta confianza: se puede mostrar incluso cuando el bot deriva al consultor.
    """
    if _title_embeddings is None or len(_catalog) == 0:
        return None

    # Extraer palabras ≥5 chars que no sean términos comunes
    words = _re.findall(r"[a-záéíóúüña-z0-9]+", question.lower())
    keywords = [w for w in words if len(w) >= 5 and w not in _COMMON_WORDS]

    if not keywords:
        return None

    # Videos cuyo título contiene alguna de esas palabras literalmente
    matches = [
        v for v in _catalog
        if any(kw in v["titulo"].lower() for kw in keywords)
    ]

    if not matches:
        return None

    # Entre los matches, el de mayor similitud semántica con la pregunta
    q_emb = _embedder.encode(question, show_progress_bar=False)
    q_norm = np.linalg.norm(q_emb)
    if q_norm < 1e-9:
        return matches[0]
    q_emb = q_emb / q_norm

    best = max(
        matches,
        key=lambda v: float(_title_embeddings[_catalog.index(v)] @ q_emb),
    )
    return best


def find_relevant_video(question: str) -> dict | None:
    """
    Búsqueda semántica conservadora (score ≥ _MIN_VIDEO_SCORE = 0.65).

    Retorna None si ningún título supera el umbral.
    Solo se usa cuando el bot respondió con contenido propio (no consultor).
    """
    if _title_embeddings is None or len(_catalog) == 0:
        return None

    q_emb = _embedder.encode(question, show_progress_bar=False)
    q_norm = np.linalg.norm(q_emb)
    if q_norm < 1e-9:
        return None
    q_emb = q_emb / q_norm

    scores = _title_embeddings @ q_emb
    best_idx = int(np.argmax(scores))
    best_score = float(scores[best_idx])

    if best_score >= _MIN_VIDEO_SCORE:
        return _catalog[best_idx]

    return None

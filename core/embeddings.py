"""Thin wrapper around Gemini embeddings (works with Vertex AI or an API key,
depending on the environment variables in .env.example)."""
from __future__ import annotations

import os

EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-001")
EMBED_DIM = int(os.getenv("EMBED_DIM", "768"))  # smaller vectors keep the index file small

_client = None


def _get_client():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client()
    return _client


def embed(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    from google.genai import types
    client = _get_client()
    vectors = []
    for t in texts:
        resp = client.models.embed_content(
            model=EMBED_MODEL, contents=t,
            config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBED_DIM),
        )
        vectors.append(list(resp.embeddings[0].values))
    return vectors
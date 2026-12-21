"""Gemini embedding client with batching and exponential retry."""
from __future__ import annotations

import logging
import random
import time
from typing import Sequence

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

class GeminiEmbedder:
    def __init__(self, api_key: str, model: str, dimensions: int, batch_size: int = 64, max_retries: int = 5):
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.dimensions = dimensions
        self.batch_size = batch_size
        self.max_retries = max_retries

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            for attempt in range(self.max_retries + 1):
                try:
                    response = self.client.models.embed_content(
                        model=self.model,
                        contents=list(batch),
                        config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT", output_dimensionality=self.dimensions),
                    )
                    vectors.extend([list(item.values) for item in response.embeddings])
                    break
                except Exception as exc:
                    if attempt >= self.max_retries:
                        logger.exception("Embedding batch failed after retries (%s items)", len(batch))
                        raise
                    delay = min(60.0, 2 ** attempt) + random.uniform(0, 0.5)
                    logger.warning("Embedding API error (attempt %s/%s); retry in %.1fs: %s", attempt + 1, self.max_retries, delay, exc)
                    time.sleep(delay)
        return vectors

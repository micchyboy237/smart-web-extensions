"""Turftopic encoder backed by the llama.cpp embedding server."""

import logging
from typing import Iterable

import numpy as np
from jet.adapters.llama_cpp.config import EMBED_MODEL_LG
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from turftopic.encoders.base import ExternalEncoder

logger = logging.getLogger(__name__)


class LlamaCppEncoder(ExternalEncoder):
    """Uses the SAME model (and no prefix) as ingest, so that word vectors
    are comparable with the title vectors already stored in Qdrant."""

    def __init__(self, model: str = EMBED_MODEL_LG, batch_size: int = 192):
        self.model = model
        self.batch_size = batch_size

    def encode(self, sentences: Iterable[str]) -> np.ndarray:
        texts = list(sentences)
        logger.info("Embedding %d texts with %s", len(texts), self.model)
        return jet_embed(
            texts,
            model=self.model,
            return_format="numpy",
            show_progress=True,
            use_cache=False,
            batch_size=self.batch_size,
        )

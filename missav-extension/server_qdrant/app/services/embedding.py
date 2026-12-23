from typing import List

from app.config import settings

try:
    # Attempt to import LG specific config if available in your jet lib structure
    # Otherwise fallback to standard EMBED_MODEL which we set to LG in config.py
    from jet.adapters.llama_cpp.config import EMBED_MODEL_LG

    MODEL_TO_USE = EMBED_MODEL_LG
except ImportError:
    from app.config import settings

    MODEL_TO_USE = settings.EMBED_MODEL

try:
    from jet.adapters.llama_cpp.embed_utils import embed as jet_embed

    HAS_JET_LIBS = True
except ImportError:
    HAS_JET_LIBS = False
    print(
        "Warning: jet libraries not found. Embedding functionality will be mocked or disabled."
    )


class EmbeddingService:
    def embed_query(self, query: str) -> List[float]:
        """Embeds a query string using the configured LG model."""
        if not HAS_JET_LIBS:
            import random

            return [random.uniform(-1, 1) for _ in range(settings.EMBED_DIMS)]

        # Note: nomic-embed-text-v1.5 usually handles search/document prefixes internally
        # or via the prompt. If your jet_lib requires explicit prefixes, add them here.
        result_batch = jet_embed(
            text=[query], model=MODEL_TO_USE, return_format="list", show_progress=False
        )

        if not result_batch:
            raise ValueError("Embedding function returned empty result")

        result = result_batch[0]
        if hasattr(result, "tolist"):
            result = result.tolist()

        return [float(x) for x in result]

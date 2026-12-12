from typing import List

from app.config import settings

try:
    from jet.adapters.llama_cpp.config import EMBED_MODEL, EMBED_QUERY_PREFIX
    from jet.adapters.llama_cpp.embed_utils import embed as jet_embed

    HAS_JET_LIBS = True
except ImportError:
    HAS_JET_LIBS = False
    print(
        "Warning: jet libraries not found. Embedding functionality will be mocked or disabled."
    )


class EmbeddingService:
    def embed_query(self, query: str) -> List[float]:
        """Embeds a query string using the configured model."""
        if not HAS_JET_LIBS:
            import random

            return [random.uniform(-1, 1) for _ in range(settings.EMBED_DIMS)]

        if EMBED_QUERY_PREFIX:
            query = f"{EMBED_QUERY_PREFIX}{query}"

        result_batch = jet_embed(
            text=[query], model=EMBED_MODEL, return_format="list", show_progress=False
        )
        if not result_batch:
            raise ValueError("Embedding function returned empty result")

        result = result_batch[0]
        if hasattr(result, "tolist"):
            result = result.tolist()
        return [float(x) for x in result]

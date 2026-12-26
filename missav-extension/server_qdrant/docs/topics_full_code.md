# Topic extraction and search: full code

All paths are inside `server_qdrant/`.

## New files

- `app/services/topic_encoder.py`
- `app/services/topics.py`
- `app/services/topic_search.py`
- `app/models/topics.py`
- `app/routes/topics.py`
- `app/cli/extract_topics.py`

## Updated files

- `app/config.py`
- `app/models/search.py`
- `app/services/filters.py`
- `app/services/query.py`
- `app/services/video.py`
- `app/routes/search.py`
- `app/server.py`

# New files

## `app/services/topic_encoder.py`

```python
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

    def __init__(self, model: str = EMBED_MODEL_LG):
        self.model = model

    def encode(self, sentences: Iterable[str]) -> np.ndarray:
        texts = list(sentences)
        logger.info("Embedding %d texts with %s", len(texts), self.model)
        # use_cache: words repeat across codes, so later codes get much faster
        return jet_embed(
            texts,
            model=self.model,
            return_format="numpy",
            show_progress=False,
            use_cache=True,
        )
```

## `app/services/topics.py`

```python
"""Per-code topic extraction with Turftopic KeyNMF."""

import logging
import math
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np
from app.config import settings
from qdrant_client import QdrantClient
from qdrant_client.http import models
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer
from turftopic import KeyNMF, load_model
from turftopic.encoders.base import ExternalEncoder

logger = logging.getLogger(__name__)


@dataclass
class CodeDocs:
    ids: List[str]
    texts: List[str]
    vectors: np.ndarray


class TopicExtractor:
    def __init__(self, client: QdrantClient, encoder: ExternalEncoder):
        self.client = client
        self.encoder = encoder
        self.videos = settings.COLLECTION_NAME
        self.topics = settings.TOPICS_COLLECTION

    # ---------- setup ----------
    def ensure_schema(self) -> None:
        if not self.client.collection_exists(self.topics):
            logger.info("Creating collection %s", self.topics)
            self.client.create_collection(
                self.topics,
                vectors_config={
                    "label_dense": models.VectorParams(
                        size=settings.EMBED_DIMS, distance=models.Distance.COSINE
                    )
                },
                sparse_vectors_config={
                    "keywords_sparse": models.SparseVectorParams(
                        modifier=models.Modifier.IDF
                    )
                },
            )
        for collection, field in ((self.videos, "topic_ids"), (self.topics, "code")):
            self.client.create_payload_index(
                collection, field, models.PayloadSchemaType.KEYWORD
            )

    # ---------- load ----------
    def load_docs(self, code: str, only_unassigned: bool = False) -> CodeDocs:
        must = [models.FieldCondition(key="code", match=models.MatchValue(value=code))]
        if only_unassigned:
            must.append(
                models.IsEmptyCondition(is_empty=models.PayloadField(key="topic_ids"))
            )
        ids, texts, vectors, offset = [], [], [], None
        while True:
            points, offset = self.client.scroll(
                self.videos,
                scroll_filter=models.Filter(must=must),
                limit=512,
                offset=offset,
                with_payload=["title", "genres"],
                with_vectors=[settings.TITLE_DENSE_VECTOR],
            )
            for point in points:
                payload = point.payload or {}
                # Same text that ingest used to build title_vector
                text = f"{payload.get('title') or ''} {', '.join(payload.get('genres') or [])}".strip()
                vector = (point.vector or {}).get(settings.TITLE_DENSE_VECTOR)
                if text and vector and any(vector):
                    ids.append(point.id)
                    texts.append(text)
                    vectors.append(vector)
            if offset is None:
                break
        logger.info("[%s] loaded %d usable videos", code, len(ids))
        return CodeDocs(ids, texts, np.asarray(vectors, dtype=np.float32))

    # ---------- fit ----------
    def build_model(self, code: str, n_docs: int, n_topics: Optional[int]) -> KeyNMF:
        # Turftopic's default min_df=10 would empty the vocabulary of small codes
        vectorizer = CountVectorizer(
            min_df=max(2, min(10, n_docs // 200)),
            max_df=0.5,
            ngram_range=(1, 2),
            stop_words=list(ENGLISH_STOP_WORDS | {code}),
            token_pattern=r"(?u)\b[^\W\d_]{2,}\b",
        )
        k = n_topics or max(3, min(25, round(math.sqrt(n_docs / 2))))
        logger.info("[%s] KeyNMF topics=%d min_df=%d", code, k, vectorizer.min_df)
        return KeyNMF(
            k, encoder=self.encoder, vectorizer=vectorizer, top_n=15, random_state=42
        )

    def extract(
        self,
        code: str,
        n_topics: Optional[int] = None,
        min_docs: int = 30,
        dry_run: bool = False,
    ) -> int:
        """Fit one model for a code. Returns the number of topics (0 = skipped)."""
        code = code.lower()
        docs = self.load_docs(code)
        if len(docs.ids) < min_docs:
            logger.warning(
                "[%s] skipped: %d < %d videos", code, len(docs.ids), min_docs
            )
            return 0
        model = self.build_model(code, len(docs.ids), n_topics)
        doc_topic = model.fit_transform(docs.texts, embeddings=docs.vectors)
        assigned = self.assign(code, doc_topic)
        topics = self.describe(code, model, assigned)
        for topic in topics:
            logger.info(
                "[%s] %s size=%d %s",
                code,
                topic["topic_id"],
                topic["size"],
                topic["keywords"],
            )
        unassigned = sum(not row for row in assigned)
        logger.info(
            "[%s] videos without a topic: %d/%d", code, unassigned, len(docs.ids)
        )
        if dry_run:
            logger.info("[%s] dry run: nothing written", code)
            return len(topics)
        self._write_videos(docs.ids, assigned)
        self._write_catalog(code, topics)
        path = self.model_path(code)
        path.parent.mkdir(parents=True, exist_ok=True)
        model.to_disk(path)
        logger.info("[%s] model saved to %s", code, path)
        return len(topics)

    def assign_new(self, code: str) -> int:
        """Label newly ingested videos with the saved model (no refit)."""
        code = code.lower()
        path = self.model_path(code)
        if not path.is_dir():
            logger.warning("[%s] no saved model, run a full extract first", code)
            return 0
        docs = self.load_docs(code, only_unassigned=True)
        if not docs.ids:
            return 0
        model = load_model(path)  # pickle: only load files you created
        doc_topic = model.transform(docs.texts, embeddings=docs.vectors)
        self._write_videos(docs.ids, self.assign(code, doc_topic))
        return len(docs.ids)

    # ---------- shape results ----------
    @staticmethod
    def model_path(code: str) -> Path:
        # "code_" prefix avoids Windows reserved names such as CON or AUX
        return (
            Path(settings.TOPIC_MODEL_DIR) / f"code_{re.sub(r'[^a-z0-9_-]', '_', code)}"
        )

    @staticmethod
    def assign(
        code: str, doc_topic: np.ndarray, min_share: float = 0.25, max_topics: int = 3
    ) -> List[dict]:
        """One {topic_id: share} dict per video, strongest first."""
        totals = doc_topic.sum(axis=1, keepdims=True)
        shares = np.divide(
            doc_topic, totals, out=np.zeros_like(doc_topic), where=totals > 0
        )
        return [
            {
                f"{code}:{i}": round(float(row[i]), 3)
                for i in np.argsort(-row)[:max_topics]
                if row[i] >= min_share
            }
            for row in shares
        ]

    @staticmethod
    def describe(code: str, model: KeyNMF, assigned: List[dict]) -> List[dict]:
        vocab = model.get_vocab()
        topics = []
        for i, weights in enumerate(model.components_):
            top = [j for j in np.argsort(-weights)[:10] if weights[j] > 0]
            words = [str(vocab[j]) for j in top]
            topic_id = f"{code}:{i}"
            size = sum(topic_id in row for row in assigned)
            if words and size:
                topics.append(
                    {
                        "topic_id": topic_id,
                        "code": code,
                        "label": " / ".join(words[:3]),
                        "keywords": words,
                        "size": size,
                    }
                )
        return topics

    # ---------- save ----------
    def _write_videos(self, ids: list, assigned: List[dict], batch: int = 500) -> None:
        operations = [
            models.SetPayloadOperation(
                set_payload=models.SetPayload(
                    payload={"topic_ids": list(row), "topic_scores": row},
                    points=[point_id],
                )
            )
            for point_id, row in zip(ids, assigned)
        ]
        for start in range(0, len(operations), batch):
            self.client.batch_update_points(
                self.videos, operations[start : start + batch]
            )
        logger.info("Updated topic payload on %d videos", len(operations))

    def _write_catalog(self, code: str, topics: List[dict]) -> None:
        run_id = uuid.uuid4().hex
        texts = [", ".join(t["keywords"]) for t in topics]
        vectors = self.encoder.encode(texts)
        self.client.upsert(
            self.topics,
            points=[
                models.PointStruct(
                    id=str(uuid.uuid5(uuid.NAMESPACE_URL, topic["topic_id"])),
                    vector={
                        "label_dense": vector.tolist(),
                        "keywords_sparse": models.Document(
                            text=text, model="Qdrant/bm25"
                        ),
                    },
                    payload={**topic, "run_id": run_id},
                )
                for topic, text, vector in zip(topics, texts, vectors)
            ],
        )
        # Remove topics of this code left over from an older run
        self.client.delete(
            self.topics,
            points_selector=models.Filter(
                must=[
                    models.FieldCondition(
                        key="code", match=models.MatchValue(value=code)
                    )
                ],
                must_not=[
                    models.FieldCondition(
                        key="run_id", match=models.MatchValue(value=run_id)
                    )
                ],
            ),
        )
        logger.info("[%s] catalog updated: %d topics", code, len(topics))
```

## `app/services/topic_search.py`

```python
"""Read side: list and search the topic catalog. Does not import Turftopic."""

import logging
from typing import List, Optional

from app.config import settings
from app.services.embedding import EmbeddingService
from qdrant_client import QdrantClient
from qdrant_client.http import models

logger = logging.getLogger(__name__)


class TopicSearchService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.collection_name = settings.TOPICS_COLLECTION

    @staticmethod
    def _code_filter(codes: Optional[List[str]]) -> Optional[models.Filter]:
        if not codes:
            return None
        match = models.MatchAny(any=[c.lower() for c in codes])
        return models.Filter(must=[models.FieldCondition(key="code", match=match)])

    def list_topics(self, codes: List[str], limit: int = 200) -> List[dict]:
        points, _ = self.client.scroll(
            self.collection_name,
            scroll_filter=self._code_filter(codes),
            limit=limit,
            with_payload=True,
        )
        logger.info("list_topics codes=%s -> %d", codes, len(points))
        return sorted((p.payload for p in points), key=lambda t: -t["size"])

    def search_topics(
        self, query: str, codes: Optional[List[str]] = None, limit: int = 10
    ) -> List[dict]:
        """Hybrid (meaning + keyword) search over topics."""
        code_filter = self._code_filter(codes)
        dense = EmbeddingService().embed_query(query)
        sparse = models.Document(text=query, model="Qdrant/bm25")
        result = self.client.query_points(
            self.collection_name,
            prefetch=[
                models.Prefetch(
                    query=vector, using=name, filter=code_filter, limit=limit * 4
                )
                for vector, name in (
                    (dense, "label_dense"),
                    (sparse, "keywords_sparse"),
                )
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )
        logger.info(
            "search_topics query=%r codes=%s -> %d", query, codes, len(result.points)
        )
        return [{**p.payload, "score": p.score} for p in result.points]
```

## `app/models/topics.py`

```python
from typing import List, Optional

from pydantic import BaseModel


class Topic(BaseModel):
    topic_id: str
    code: str
    label: str
    keywords: List[str]
    size: int
    score: float = 0.0


class TopicSearchRequest(BaseModel):
    query: str
    codes: Optional[List[str]] = None
    limit: int = 10
```

## `app/routes/topics.py`

```python
from typing import List

from app.db import get_qdrant_client
from app.models.topics import Topic, TopicSearchRequest
from app.services.topic_search import TopicSearchService
from fastapi import APIRouter, Depends, Query
from qdrant_client import QdrantClient

router = APIRouter(prefix="/topics", tags=["Topics"])


@router.get("/", response_model=List[Topic])
def list_topics(
    code: List[str] = Query(...), client: QdrantClient = Depends(get_qdrant_client)
):
    return TopicSearchService(client).list_topics(code)


@router.post("/search", response_model=List[Topic])
def search_topics(
    request: TopicSearchRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    return TopicSearchService(client).search_topics(
        request.query, request.codes, request.limit
    )
```

## `app/cli/extract_topics.py`

```python
"""Run from server_qdrant:  python -m app.cli.extract_topics --codes hodv --dry-run"""

import argparse
import logging

from app.db import get_qdrant_client
from app.services.facets import FacetService
from app.services.topic_encoder import LlamaCppEncoder
from app.services.topics import TopicExtractor

logger = logging.getLogger("extract_topics")


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract topics per video code")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--codes", nargs="+")
    target.add_argument("--all", action="store_true")
    parser.add_argument(
        "--topics", type=int, help="fixed topic count (default: by size)"
    )
    parser.add_argument("--min-docs", type=int, default=30)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="print topics, write nothing"
    )
    mode.add_argument(
        "--assign-only", action="store_true", help="label new videos only"
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s | %(message)s"
    )

    client = get_qdrant_client()
    extractor = TopicExtractor(client, LlamaCppEncoder())
    codes = args.codes or [h["value"] for h in FacetService(client).get_code_facets()]
    if not args.dry_run:
        extractor.ensure_schema()
    failed = []
    for n, code in enumerate(codes, 1):
        logger.info("(%d/%d) code=%s", n, len(codes), code)
        try:
            if args.assign_only:
                extractor.assign_new(code)
            else:
                extractor.extract(code, args.topics, args.min_docs, args.dry_run)
        except Exception:
            logger.exception("[%s] failed", code)
            failed.append(code)
    logger.info("Done. failed=%d %s", len(failed), failed[:20])


if __name__ == "__main__":
    main()
```

# Updated files

## `app/config.py`

```python
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    QDRANT_URL: str = os.getenv("QDRANT_URL", "http://localhost:6333")
    QDRANT_API_KEY: str | None = os.getenv("QDRANT_API_KEY", None)
    COLLECTION_NAME: str = os.getenv("COLLECTION_NAME", "jav_videos_v2")
    TITLE_DENSE_VECTOR: str = "title_vector"
    DETAILS_DENSE_VECTOR: str = "details_vector"
    TITLE_SPARSE_VECTOR: str = "title_sparse"
    DETAILS_SPARSE_VECTOR: str = "details_sparse"
    EMBED_MODEL: str = os.getenv("EMBED_MODEL", "nomic-embed-text-v1.5")
    EMBED_DIMS: int = 768
    DEFAULT_SEARCH_LIMIT: int = 10
    TOPICS_COLLECTION: str = os.getenv("TOPICS_COLLECTION", "jav_topics_v1")
    TOPIC_MODEL_DIR: str = os.getenv("TOPIC_MODEL_DIR", "data/topic_models")


settings = Settings()
```

## `app/models/search.py`

```python
from typing import List, Literal, Optional
from pydantic import BaseModel


class MmrParams(BaseModel):
    """Parameters for Maximal Marginal Relevance (MMR) reranking."""

    enabled: bool = False
    diversity: float = 0.5
    candidates_limit: int = 100


class VectorWeights(BaseModel):
    """Weights for different vector fields."""

    title_dense: float = 0.4
    details_dense: float = 0.2
    title_sparse: float = 0.2
    details_sparse: float = 0.2


class BaseSearchRequest(BaseModel):
    """Base request model for all search operations."""

    limit: int = 10
    include_codes: Optional[List[str]] = None
    exclude_codes: Optional[List[str]] = None
    payload_fields: Optional[List[str]] = None
    mmr: Optional[MmrParams] = None
    offset: Optional[int] = None
    weights: Optional[VectorWeights] = None
    genres: Optional[List[str]] = None
    genres_mode: Literal["any", "all"] = "any"
    topic_ids: Optional[List[str]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    completion_filter: Literal["all", "complete", "incomplete", "no_release_date"] = (
        "all"
    )


class SearchRequest(BaseSearchRequest):
    """Text-based search request."""

    query: str
    mode: Literal["hybrid", "dense", "sparse"] = "hybrid"


class SimilaritySearchRequest(BaseSearchRequest):
    """Video ID-based similarity search request."""

    video_id: str


class VideoResponse(BaseModel):
    id: str
    score: float = 0.0
    code: Optional[str] = None
    episode: Optional[str] = None
    title: Optional[str] = None
    genres: Optional[List[str]] = None
    release_date: Optional[str] = None
    thumbnail: Optional[str] = None
    url: Optional[str] = None

    class Config:
        extra = "allow"


class SearchResponse(BaseModel):
    results: List[VideoResponse]
    next_offset: Optional[int] = None
    total_results_in_page: int
```

## `app/services/filters.py`

```python
from datetime import datetime
from typing import List, Optional
from qdrant_client.http import models


class FilterBuilder:
    @staticmethod
    def build(
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
        genres: Optional[List[str]] = None,
        genres_mode: str = "any",
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        completion_filter: str = "all",
        topic_ids: Optional[List[str]] = None,
    ) -> Optional[models.Filter]:
        must_conditions = []
        must_not_conditions = []
        if include_codes:
            normalized_include = [c.lower() for c in include_codes]
            must_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchAny(any=normalized_include)
                )
            )
        if exclude_codes:
            normalized_exclude = [c.lower() for c in exclude_codes]
            must_not_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchAny(any=normalized_exclude)
                )
            )
        if genres:
            normalized_genres = [g.strip() for g in genres if g.strip()]
            if normalized_genres:
                if genres_mode == "all":
                    for genre in normalized_genres:
                        must_conditions.append(
                            models.FieldCondition(
                                key="genres", match=models.MatchValue(value=genre)
                            )
                        )
                else:
                    must_conditions.append(
                        models.FieldCondition(
                            key="genres", match=models.MatchAny(any=normalized_genres)
                        )
                    )
        if topic_ids:
            must_conditions.append(
                models.FieldCondition(
                    key="topic_ids", match=models.MatchAny(any=topic_ids)
                )
            )
        if date_from:
            try:
                dt_from = datetime.fromisoformat(date_from.replace("Z", "+00:00"))
                must_conditions.append(
                    models.FieldCondition(
                        key="release_date", range=models.DatetimeRange(gte=dt_from)
                    )
                )
            except ValueError:
                pass
        if date_to:
            try:
                dt_to = datetime.fromisoformat(date_to.replace("Z", "+00:00"))
                if "T" not in date_to:
                    dt_to = dt_to.replace(hour=23, minute=59, second=59)
                must_conditions.append(
                    models.FieldCondition(
                        key="release_date", range=models.DatetimeRange(lte=dt_to)
                    )
                )
            except ValueError:
                pass
        if completion_filter == "complete":
            must_not_conditions.append(
                models.IsEmptyCondition(
                    is_empty=models.PayloadField(key="release_date")
                )
            )
        elif completion_filter == "incomplete":
            must_conditions.append(
                models.IsEmptyCondition(
                    is_empty=models.PayloadField(key="release_date")
                )
            )
        elif completion_filter == "no_release_date":
            must_conditions.append(
                models.IsEmptyCondition(
                    is_empty=models.PayloadField(key="release_date")
                )
            )
        if not must_conditions and not must_not_conditions:
            return None
        return models.Filter(
            must=must_conditions if must_conditions else None,
            must_not=must_not_conditions if must_not_conditions else None,
        )
```

## `app/services/query.py`

```python
from typing import Dict, List, Optional, Tuple
from app.config import settings
from app.services.embedding import EmbeddingService
from app.services.filters import FilterBuilder
from qdrant_client import QdrantClient
from qdrant_client.http import models
from rich.console import Console

console = Console()


class QueryService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.collection_name = settings.COLLECTION_NAME
        self.embedding_service = EmbeddingService()

    def _get_point_id_by_video_id(self, video_id: str) -> Optional[str]:
        """Retrieve the Qdrant point ID using the video_id from payload."""
        try:
            normalized_video_id = video_id.lower()
            results = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="video_id",
                            match=models.MatchValue(value=normalized_video_id),
                        )
                    ]
                ),
                limit=1,
                with_payload=False,
                with_vectors=False,
            )
            if results and results[0]:
                point = results[0][0] if isinstance(results[0], list) else results[0]
                return str(point.id)
            return None
        except Exception as e:
            console.print(
                f"[red]Error fetching point ID for video_id {video_id}: {e}[/red]"
            )
            return None

    def search_videos(
        self,
        query: str,
        limit: int = 10,
        mode: str = "hybrid",
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
        payload_fields: Optional[List[str]] = None,
        mmr_params: Optional[Dict] = None,
        offset: Optional[int] = None,
        weights: Optional[Dict] = None,
        genres: Optional[List[str]] = None,
        genres_mode: str = "any",
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        completion_filter: str = "all",
        topic_ids: Optional[List[str]] = None,
    ) -> Tuple[List[Dict], Optional[int]]:
        """Search videos using text query with split vector support and custom weights."""
        search_filter = FilterBuilder.build(
            include_codes=include_codes,
            exclude_codes=exclude_codes,
            genres=genres,
            genres_mode=genres_mode,
            date_from=date_from,
            date_to=date_to,
            completion_filter=completion_filter,
            topic_ids=topic_ids,
        )
        with_payload = True
        if payload_fields:
            with_payload = models.PayloadSelectorInclude(include=payload_fields)
        dense_vector = self.embedding_service.embed_query(query)
        sparse_query = models.Document(text=query, model="Qdrant/bm25")
        prefetches = []
        final_query = None
        using_vector = None
        default_weights = {
            "title_dense": 0.4,
            "details_dense": 0.2,
            "title_sparse": 0.2,
            "details_sparse": 0.2,
        }
        if weights:
            w = {**default_weights, **weights}
        else:
            w = default_weights
        base_prefetch_limit = (limit + (offset or 0)) * 2
        if mode == "dense":
            if w.get("title_dense", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=dense_vector,
                        using=settings.TITLE_DENSE_VECTOR,
                        limit=int(base_prefetch_limit * w["title_dense"] * 2),
                        filter=search_filter,
                    )
                )
            if w.get("details_dense", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=dense_vector,
                        using=settings.DETAILS_DENSE_VECTOR,
                        limit=int(base_prefetch_limit * w["details_dense"] * 2),
                        filter=search_filter,
                    )
                )
            if len(prefetches) == 1:
                final_query = prefetches[0].query
                using_vector = prefetches[0].using
                prefetches = []
            else:
                final_query = models.FusionQuery(fusion=models.Fusion.RRF)
                using_vector = None
        elif mode == "sparse":
            if w.get("title_sparse", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=sparse_query,
                        using=settings.TITLE_SPARSE_VECTOR,
                        limit=int(base_prefetch_limit * w["title_sparse"] * 2),
                        filter=search_filter,
                    )
                )
            if w.get("details_sparse", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=sparse_query,
                        using=settings.DETAILS_SPARSE_VECTOR,
                        limit=int(base_prefetch_limit * w["details_sparse"] * 2),
                        filter=search_filter,
                    )
                )
            if len(prefetches) == 1:
                final_query = prefetches[0].query
                using_vector = prefetches[0].using
                prefetches = []
            else:
                final_query = models.FusionQuery(fusion=models.Fusion.RRF)
                using_vector = None
        elif mode == "hybrid":
            if w.get("title_dense", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=dense_vector,
                        using=settings.TITLE_DENSE_VECTOR,
                        limit=int(base_prefetch_limit * w["title_dense"] * 2),
                        filter=search_filter,
                    )
                )
            if w.get("details_dense", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=dense_vector,
                        using=settings.DETAILS_DENSE_VECTOR,
                        limit=int(base_prefetch_limit * w["details_dense"] * 2),
                        filter=search_filter,
                    )
                )
            if w.get("title_sparse", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=sparse_query,
                        using=settings.TITLE_SPARSE_VECTOR,
                        limit=int(base_prefetch_limit * w["title_sparse"] * 2),
                        filter=search_filter,
                    )
                )
            if w.get("details_sparse", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=sparse_query,
                        using=settings.DETAILS_SPARSE_VECTOR,
                        limit=int(base_prefetch_limit * w["details_sparse"] * 2),
                        filter=search_filter,
                    )
                )
            final_query = models.FusionQuery(fusion=models.Fusion.RRF)
            using_vector = None
        if mmr_params and mmr_params.get("enabled"):
            diversity = mmr_params.get("diversity", 0.5)
            candidates_limit = mmr_params.get("candidates_limit", 100)
            mmr_query = models.NearestQuery(
                nearest=dense_vector,
                mmr=models.Mmr(diversity=diversity, candidates_limit=candidates_limit),
            )
            final_query = mmr_query
            using_vector = settings.TITLE_DENSE_VECTOR
            prefetches = []
        if isinstance(final_query, models.FusionQuery):
            # Apply the request weights to the ranking itself
            vector_weights = {
                settings.TITLE_DENSE_VECTOR: w["title_dense"],
                settings.DETAILS_DENSE_VECTOR: w["details_dense"],
                settings.TITLE_SPARSE_VECTOR: w["title_sparse"],
                settings.DETAILS_SPARSE_VECTOR: w["details_sparse"],
            }
            rrf_weights = [vector_weights[p.using] for p in prefetches]
            console.log(f"Weighted RRF weights={rrf_weights} topic_ids={topic_ids}")
            final_query = models.RrfQuery(rrf=models.Rrf(weights=rrf_weights))
        search_limit = limit + 1
        results = self.client.query_points(
            collection_name=self.collection_name,
            prefetch=prefetches if prefetches else None,
            query=final_query,
            using=using_vector,
            query_filter=search_filter,
            limit=search_limit,
            offset=offset,
            with_payload=with_payload,
            with_vectors=False,
        )
        return self._process_results(results, limit, offset)

    def search_by_video_id(
        self,
        video_id: str,
        limit: int = 10,
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
        payload_fields: Optional[List[str]] = None,
        mmr_params: Optional[Dict] = None,
        offset: Optional[int] = None,
        weights: Optional[Dict] = None,
        genres: Optional[List[str]] = None,
        genres_mode: str = "any",
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        completion_filter: str = "all",
        topic_ids: Optional[List[str]] = None,
    ) -> Tuple[List[Dict], Optional[int]]:
        """Search for similar items using a video_id."""
        point_id = self._get_point_id_by_video_id(video_id)
        if not point_id:
            raise ValueError(f"Video ID '{video_id}' not found in collection")
        search_filter = FilterBuilder.build(
            include_codes=include_codes,
            exclude_codes=exclude_codes,
            genres=genres,
            genres_mode=genres_mode,
            date_from=date_from,
            date_to=date_to,
            completion_filter=completion_filter,
            topic_ids=topic_ids,
        )
        with_payload = True
        if payload_fields:
            with_payload = models.PayloadSelectorInclude(include=payload_fields)
        if mmr_params and mmr_params.get("enabled"):
            diversity = mmr_params.get("diversity", 0.5)
            candidates_limit = mmr_params.get("candidates_limit", 100)
            final_query = models.NearestQuery(
                nearest=point_id,
                mmr=models.Mmr(diversity=diversity, candidates_limit=candidates_limit),
            )
        else:
            final_query = models.NearestQuery(nearest=point_id)
        search_limit = limit + 1
        results = self.client.query_points(
            collection_name=self.collection_name,
            query=final_query,
            using=settings.TITLE_DENSE_VECTOR,
            query_filter=search_filter,
            limit=search_limit,
            offset=offset,
            with_payload=with_payload,
            with_vectors=False,
        )
        return self._process_results(results, limit, offset)

    def _process_results(
        self, results, limit: int, offset: Optional[int]
    ) -> Tuple[List[Dict], Optional[int]]:
        """Process Qdrant results into standardized format."""
        processed_results = []
        next_offset = None
        points = results.points
        if len(points) > limit:
            next_offset = (offset or 0) + limit
            points = points[:limit]
        for point in points:
            payload = point.payload.copy() if point.payload else {}
            payload["score"] = point.score
            payload["id"] = str(point.id)
            processed_results.append(payload)
        return processed_results, next_offset

    def get_facets(
        self,
        key: str,
        limit: int = 10,
        exact: bool = False,
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
    ) -> List[Dict]:
        facet_filter = FilterBuilder.build(include_codes, exclude_codes)
        response = self.client.facet(
            collection_name=self.collection_name,
            key=key,
            limit=limit,
            facet_filter=facet_filter,
            exact=exact,
        )
        return [{"value": hit.value, "count": hit.count} for hit in response.hits]
```

## `app/services/video.py`

```python
import uuid
from typing import Any, Dict, List, Optional
from app.config import settings
from app.models.video import VideoIngestItem
from jet.adapters.llama_cpp.chunking_utils import truncate_texts
from jet.adapters.llama_cpp.config import EMBED_MODEL_LG
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from qdrant_client import QdrantClient
from qdrant_client.http import models


class VideoManagementService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.collection_name = settings.COLLECTION_NAME

    def list_videos(
        self,
        code: Optional[List[str]] = None,
        completion_filter: str = "all",
        limit: Optional[int] = 5000,
        offset: int = 0,
        fields: str = "summary",
        video_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Implements GET /videos logic.
        """
        must_conditions = []
        if code:
            normalized_codes = [c.lower() for c in code]
            if len(normalized_codes) == 1:
                must_conditions.append(
                    models.FieldCondition(
                        key="code", match=models.MatchValue(value=normalized_codes[0])
                    )
                )
            else:
                must_conditions.append(
                    models.FieldCondition(
                        key="code", match=models.MatchAny(any=normalized_codes)
                    )
                )
        if video_ids:
            must_conditions.append(
                models.FieldCondition(
                    key="video_id", match=models.MatchAny(any=video_ids)
                )
            )
        query_filter = models.Filter(must=must_conditions) if must_conditions else None
        all_points = []
        next_offset = offset
        limit_param = limit if limit else 1000
        while True:
            results = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=query_filter,
                limit=limit_param,
                offset=next_offset,
                with_payload=True,
                with_vectors=False,
            )
            points, next_offset_id = results
            if not points:
                break
            for point in points:
                payload = point.payload or {}
                has_release_date = bool(payload.get("release_date"))
                if completion_filter == "complete" and not has_release_date:
                    continue
                if completion_filter == "incomplete" and has_release_date:
                    continue
                if completion_filter == "no_release_date" and has_release_date:
                    continue
                item = {"id": str(point.id)}
                if fields == "full":
                    item.update(payload)
                    item["_qdrant_id"] = str(point.id)
                elif fields == "summary":
                    item["code"] = payload.get("code")
                    item["episode"] = payload.get("episode")
                    item["title"] = payload.get("title")
                    item["video_id"] = payload.get("video_id")
                    item["complete"] = has_release_date
                all_points.append(item)
            if not next_offset_id:
                break
            next_offset = next_offset_id
            if limit and len(all_points) >= limit:
                all_points = all_points[:limit]
                break
        return {"items": all_points, "count": len(all_points)}

    def _get_existing_point_by_video_id(
        self, video_id: str
    ) -> Optional[Dict[str, Any]]:
        """Retrieve existing point payload by video_id."""
        try:
            normalized_video_id = video_id.lower()
            results = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="video_id",
                            match=models.MatchValue(value=normalized_video_id),
                        )
                    ]
                ),
                limit=1,
                with_payload=True,
                with_vectors=False,
            )
            if results and results[0]:
                points = results[0] if isinstance(results[0], list) else results[0]
                if points:
                    point = points[0] if isinstance(points, list) else points
                    return {"id": str(point.id), "payload": point.payload or {}}
            return None
        except Exception as e:
            print(f"Error fetching existing point for video_id {video_id}: {e}")
            return None

    def _merge_payloads(
        self, existing_payload: Dict[str, Any], new_item: VideoIngestItem
    ) -> Dict[str, Any]:
        """Merge new item data with existing payload."""
        merged = existing_payload.copy()
        field_mapping = {
            "url": "url",
            "code": "code",
            "episode": "episode",
            "video_id": "video_id",
            "title": "title",
            "thumbnail": "thumbnail",
            "preview": "preview",
            "details": "details",
            "release_date": "release_date",
            "genres": "genres",
            "url_engsub": "url_engsub",
            "url_uncnsrd": "url_uncnsrd",
        }
        for item_field, payload_key in field_mapping.items():
            value = getattr(new_item, item_field, None)
            if value is not None:
                if payload_key in ["video_id", "code"]:
                    merged[payload_key] = value.lower()
                else:
                    merged[payload_key] = value
        return merged

    def ingest_videos(
        self, items: List[VideoIngestItem], upsert: bool = True
    ) -> Dict[str, int]:
        """
        Implements POST /ingest logic.
        Embeds title and details separately into V2 vectors.
        """
        inserted = 0
        updated = 0
        skipped = 0
        points_to_upsert = []
        for item in items:
            title_part = item.title or ""
            genres_part = ", ".join(item.genres) if item.genres else ""
            title_text = f"{title_part} {genres_part}".strip()
            details_text = item.details or ""
            if not title_text and not details_text:
                skipped += 1
                continue
            try:
                truncated_details = (
                    truncate_texts(
                        [details_text],
                        model=EMBED_MODEL_LG,
                        max_tokens=500,
                        strict_sentences=True,
                    )[0]
                    if details_text
                    else ""
                )
                title_vec = (
                    jet_embed(
                        [title_text],
                        model=EMBED_MODEL_LG,
                        return_format="list",
                        show_progress=False,
                    )[0]
                    if title_text
                    else [0.0] * settings.EMBED_DIMS
                )
                details_vec = (
                    jet_embed(
                        [truncated_details],
                        model=EMBED_MODEL_LG,
                        return_format="list",
                        show_progress=False,
                    )[0]
                    if truncated_details
                    else [0.0] * settings.EMBED_DIMS
                )
                existing_point = None
                if upsert:
                    existing_point = self._get_existing_point_by_video_id(item.video_id)
                if existing_point:
                    merged_payload = self._merge_payloads(
                        existing_point["payload"], item
                    )
                    point_id = existing_point["id"]
                    updated += 1
                else:
                    point_id = item.id if item.id else str(uuid.uuid4())
                    merged_payload = item.dict(exclude_none=True)
                    if merged_payload.get("video_id"):
                        merged_payload["video_id"] = merged_payload["video_id"].lower()
                    if merged_payload.get("code"):
                        merged_payload["code"] = merged_payload["code"].lower()
                    inserted += 1
                vectors = {
                    settings.TITLE_DENSE_VECTOR: title_vec,
                    settings.DETAILS_DENSE_VECTOR: details_vec,
                }
                # Qdrant rejects None values, so add sparse vectors only when text exists
                for name, text in (
                    (settings.TITLE_SPARSE_VECTOR, title_text),
                    (settings.DETAILS_SPARSE_VECTOR, details_text),
                ):
                    if text:
                        vectors[name] = models.Document(text=text, model="Qdrant/bm25")
                points_to_upsert.append(
                    models.PointStruct(
                        id=point_id, vector=vectors, payload=merged_payload
                    )
                )
            except Exception as e:
                print(f"Error processing item {item.video_id}: {e}")
                skipped += 1
        if points_to_upsert:
            self.client.upsert(
                collection_name=self.collection_name, points=points_to_upsert
            )
        return {"inserted": inserted, "updated": updated, "skipped": skipped}
```

## `app/routes/search.py`

```python
from app.db import get_qdrant_client
from app.models.search import SearchRequest, SearchResponse, SimilaritySearchRequest
from app.services.query import QueryService
from fastapi import APIRouter, Depends, HTTPException
from qdrant_client import QdrantClient

router = APIRouter(prefix="/search", tags=["Search"])


@router.post("/", response_model=SearchResponse)
async def search_videos(
    request: SearchRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    service = QueryService(client)
    try:
        mmr_dict = request.mmr.dict() if request.mmr else None
        weights_dict = request.weights.dict() if request.weights else None
        results, next_offset = service.search_videos(
            query=request.query,
            limit=request.limit,
            mode=request.mode,
            include_codes=request.include_codes,
            exclude_codes=request.exclude_codes,
            payload_fields=request.payload_fields,
            mmr_params=mmr_dict,
            offset=request.offset,
            weights=weights_dict,
            genres=request.genres,
            genres_mode=request.genres_mode,
            date_from=request.date_from,
            date_to=request.date_to,
            completion_filter=request.completion_filter,
            topic_ids=request.topic_ids,
        )
        return SearchResponse(
            results=results, next_offset=next_offset, total_results_in_page=len(results)
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/similarity", response_model=SearchResponse)
async def search_by_similarity(
    request: SimilaritySearchRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    service = QueryService(client)
    try:
        mmr_dict = request.mmr.dict() if request.mmr else None
        weights_dict = request.weights.dict() if request.weights else None
        results, next_offset = service.search_by_video_id(
            video_id=request.video_id,
            limit=request.limit,
            include_codes=request.include_codes,
            exclude_codes=request.exclude_codes,
            payload_fields=request.payload_fields,
            mmr_params=mmr_dict,
            offset=request.offset,
            weights=weights_dict,
            genres=request.genres,
            genres_mode=request.genres_mode,
            date_from=request.date_from,
            date_to=request.date_to,
            completion_filter=request.completion_filter,
            topic_ids=request.topic_ids,
        )
        return SearchResponse(
            results=results, next_offset=next_offset, total_results_in_page=len(results)
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```

## `app/server.py`

```python
from app.routes import facets, search, topics, video
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


def create_app() -> FastAPI:
    app = FastAPI(
        title="MissAV Qdrant API", description="API for JAV Videos Qdrant Collection"
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(search.router)
    app.include_router(facets.router)
    app.include_router(video.router)
    app.include_router(topics.router)

    @app.get("/")
    def read_root():
        return {"message": "Welcome to MissAV Qdrant API"}

    return app


app = create_app()
```

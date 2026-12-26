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

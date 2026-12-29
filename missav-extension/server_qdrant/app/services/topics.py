"""Per-code topic extraction with Turftopic KeyNMF."""

import json
import logging
import math
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import numpy as np
from app.config import settings
from app.models.topics import TOPIC_PAYLOAD_FIELDS
from qdrant_client import QdrantClient
from qdrant_client.http import models
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer
from turftopic import KeyNMF, load_model
from turftopic.encoders.base import ExternalEncoder

logger = logging.getLogger(__name__)


META_FILE = "topic_meta.json"  # settings of the fit, saved next to the model


@dataclass
class CodeDocs:
    ids: List[str]
    video_ids: List[str]
    titles: List[str]
    texts: List[str]
    vectors: np.ndarray


@dataclass
class Assignment:
    shares: dict  # topic_id -> share of this video (0 to 1)
    weights: dict  # topic_id -> raw strength (comparable within one model only)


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
    @staticmethod
    def _code_filter(code: str, *extra: models.Condition) -> models.Filter:
        match = models.FieldCondition(key="code", match=models.MatchValue(value=code))
        return models.Filter(must=[match, *extra])

    @staticmethod
    def _doc_input(payload: dict, vectors: dict, use_details: bool) -> tuple:
        """Returns (text, vector, used_details). The text and vector must match."""
        # Title + genres is the same text that ingest used to build title_vector
        genres = ", ".join(payload.get("genres") or [])
        text = f"{payload.get('title') or ''} {genres}".strip()
        vector = vectors.get(settings.TITLE_DENSE_VECTOR)
        details = payload.get("details")
        extra = vectors.get(settings.DETAILS_DENSE_VECTOR)
        # Missing details are stored as an all-zero vector, so check with any()
        if not (use_details and details and vector and extra):
            return text, vector, False
        if not (any(vector) and any(extra)):
            return text, vector, False
        parts = np.asarray([vector, extra], dtype=np.float32)
        parts /= np.linalg.norm(parts, axis=1, keepdims=True)
        return f"{text} {details}", parts.mean(axis=0).tolist(), True

    def load_docs(
        self, code: str, use_details: bool = True, only_unassigned: bool = False
    ) -> CodeDocs:
        extra = []
        if only_unassigned:
            extra.append(
                models.IsEmptyCondition(is_empty=models.PayloadField(key="topic_ids"))
            )
        fields = ["video_id", "title", "genres"]
        names = [settings.TITLE_DENSE_VECTOR]
        if use_details:
            fields.append("details")
            names.append(settings.DETAILS_DENSE_VECTOR)
        ids, video_ids, titles, texts, vectors = [], [], [], [], []
        with_details, offset = 0, None
        while True:
            points, offset = self.client.scroll(
                self.videos,
                scroll_filter=self._code_filter(code, *extra),
                limit=512,
                offset=offset,
                with_payload=fields,
                with_vectors=names,
            )
            for point in points:
                payload = point.payload or {}
                text, vector, used = self._doc_input(
                    payload, point.vector or {}, use_details
                )
                if text and vector and any(vector):
                    ids.append(point.id)
                    video_ids.append(str(payload.get("video_id") or point.id))
                    titles.append(payload.get("title") or "")
                    texts.append(text)
                    vectors.append(vector)
                    with_details += used
            if offset is None:
                break
        logger.info(
            "[%s] loaded %d usable videos, %d with details",
            code,
            len(ids),
            with_details,
        )
        return CodeDocs(
            ids, video_ids, titles, texts, np.asarray(vectors, dtype=np.float32)
        )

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

    def is_done(self, code: str) -> bool:
        """True if a full extract of this code finished successfully."""
        # META_FILE is written last, so a half-finished run does not count
        return (self.model_path(code.lower()) / META_FILE).is_file()

    def extract(
        self,
        code: str,
        n_topics: Optional[int] = None,
        min_docs: int = 30,
        dry_run: bool = False,
        use_details: bool = True,
    ) -> int:
        """Fit one model for a code. Returns the number of topics (0 = skipped)."""
        code = code.lower()
        docs = self.load_docs(code, use_details)
        if len(docs.ids) < min_docs:
            logger.warning(
                "[%s] skipped: %d < %d videos", code, len(docs.ids), min_docs
            )
            return 0
        model = self.build_model(code, len(docs.ids), n_topics)
        doc_topic = model.fit_transform(docs.texts, embeddings=docs.vectors)
        assigned = self.assign(code, doc_topic)
        topics = self.describe(code, model, docs, assigned)
        unassigned = sum(not a.shares for a in assigned)
        run = {
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "n_docs": len(docs.ids),
            "n_unassigned": unassigned,
            "n_topics": len(topics),
            "min_df": model.vectorizer.min_df,
            "encoder_model": getattr(
                self.encoder, "model", type(self.encoder).__name__
            ),
            "use_details": use_details,
        }
        for topic in topics:
            topic.update(run)
            words = [
                f"{k['term']}({k['score']}, n={k['doc_count']})"
                for k in topic["keywords"]
            ]
            examples = [r["video_id"] for r in topic["representatives"]]
            logger.info(
                "[%s] %s size=%d %s", code, topic["topic_id"], topic["size"], words
            )
            logger.info("[%s] %s examples=%s", code, topic["topic_id"], examples)
        logger.info("[%s] run %s", code, run)
        if dry_run:
            logger.info("[%s] dry run: nothing written", code)
            return len(topics)
        # Remove labels of the previous run, also from videos not loaded this time
        self._clear_videos(code)
        self._write_videos(docs.ids, assigned)
        self._write_catalog(code, topics)
        path = self.model_path(code)
        path.parent.mkdir(parents=True, exist_ok=True)
        model.to_disk(path)
        (path / META_FILE).write_text(json.dumps(run), encoding="utf-8")
        logger.info("[%s] model saved to %s", code, path)
        return len(topics)

    def assign_new(self, code: str) -> int:
        """Label videos that have no topics with the saved model (no refit)."""
        code = code.lower()
        path = self.model_path(code)
        if not path.is_dir():
            logger.warning("[%s] no saved model, run a full extract first", code)
            return 0
        meta = path / META_FILE
        # New videos must be prepared the same way as at fit time.
        # Models saved without this file were fitted on titles only.
        use_details = meta.is_file() and json.loads(
            meta.read_text(encoding="utf-8")
        ).get("use_details", False)
        logger.info("[%s] assigning with use_details=%s", code, use_details)
        docs = self.load_docs(code, use_details, only_unassigned=True)
        if docs.ids:
            model = load_model(path)  # pickle: only load files you created
            doc_topic = model.transform(docs.texts, embeddings=docs.vectors)
            self._write_videos(docs.ids, self.assign(code, doc_topic))
        # Recount even with nothing new: ingest may have cleared some labels
        self.refresh_sizes(code)
        return len(docs.ids)

    def refresh_sizes(self, code: str) -> None:
        """Sets each topic's size to the number of videos that carry it now."""
        offset = None
        while True:
            points, offset = self.client.scroll(
                self.topics,
                scroll_filter=self._code_filter(code),
                offset=offset,
                with_payload=["topic_id", "size"],
            )
            for point in points:
                topic_id = point.payload["topic_id"]
                match = models.FieldCondition(
                    key="topic_ids", match=models.MatchValue(value=topic_id)
                )
                size = self.client.count(
                    self.videos, count_filter=self._code_filter(code, match)
                ).count
                if size != point.payload["size"]:
                    logger.info(
                        "[%s] %s size %d -> %d",
                        code,
                        topic_id,
                        point.payload["size"],
                        size,
                    )
                    self.client.set_payload(
                        self.topics, payload={"size": size}, points=[point.id]
                    )
            if offset is None:
                break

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
    ) -> List[Assignment]:
        """Up to max_topics per video, strongest first."""
        totals = doc_topic.sum(axis=1, keepdims=True)
        shares = np.divide(
            doc_topic, totals, out=np.zeros_like(doc_topic), where=totals > 0
        )
        result = []
        for share, raw in zip(shares, doc_topic):
            top = [i for i in np.argsort(-share)[:max_topics] if share[i] >= min_share]
            result.append(
                Assignment(
                    shares={f"{code}:{i}": round(float(share[i]), 3) for i in top},
                    weights={f"{code}:{i}": round(float(raw[i]), 6) for i in top},
                )
            )
        return result

    @staticmethod
    def describe(
        code: str,
        model: KeyNMF,
        docs: CodeDocs,
        assigned: List[Assignment],
        n_keywords: int = 10,
        n_representatives: int = 5,
    ) -> List[dict]:
        vocab = model.get_vocab()
        # Which videos literally contain each term
        present = (model.vectorizer.transform(docs.texts) > 0).tocsc()
        columns = model.vectorizer.vocabulary_
        topics = []
        for i, component in enumerate(model.components_):
            topic_id = f"{code}:{i}"
            members = [n for n, a in enumerate(assigned) if topic_id in a.shares]
            top = [j for j in np.argsort(-component)[:n_keywords] if component[j] > 0]
            if not (top and members):
                continue
            keywords = [
                {
                    "term": str(vocab[j]),
                    "score": round(float(component[j]), 4),
                    "doc_count": int(present[:, columns[vocab[j]]][members].nnz),
                }
                for j in top
            ]
            best = sorted(members, key=lambda n: -assigned[n].weights[topic_id])
            topics.append(
                {
                    "topic_id": topic_id,
                    "code": code,
                    "label": " / ".join(k["term"] for k in keywords[:3]),
                    "keywords": keywords,
                    "size": len(members),
                    "representatives": [
                        {
                            "video_id": docs.video_ids[n],
                            "title": docs.titles[n],
                            "score": assigned[n].weights[topic_id],
                        }
                        for n in best[:n_representatives]
                    ],
                }
            )
        return topics

    # ---------- save ----------
    def _clear_videos(self, code: str) -> None:
        self.client.delete_payload(
            self.videos,
            keys=list(TOPIC_PAYLOAD_FIELDS),
            points=self._code_filter(code),
        )
        logger.info("[%s] cleared old topic fields", code)

    def _write_videos(
        self, ids: list, assigned: List[Assignment], batch: int = 500
    ) -> None:
        operations = [
            models.SetPayloadOperation(
                set_payload=models.SetPayload(
                    payload=dict(
                        zip(
                            TOPIC_PAYLOAD_FIELDS,
                            (list(a.shares), a.shares, a.weights),
                        )
                    ),
                    points=[point_id],
                )
            )
            for point_id, a in zip(ids, assigned)
        ]
        for start in range(0, len(operations), batch):
            self.client.batch_update_points(
                self.videos, operations[start : start + batch]
            )
        logger.info("Updated topic payload on %d videos", len(operations))

    def _write_catalog(self, code: str, topics: List[dict]) -> None:
        run_id = uuid.uuid4().hex
        if topics:
            texts = [", ".join(k["term"] for k in t["keywords"]) for t in topics]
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

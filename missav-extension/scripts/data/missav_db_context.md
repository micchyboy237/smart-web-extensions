================================================================================
POSTGRESQL DATABASE SCHEMA & METADATA CONTEXT
Generated: 2026-12-13T12:20:16.598908
================================================================================

## DATABASE OVERVIEW
Available Schemas: public
Target Schema: public
Total Tables: 6
Tables: document_topic_assignments, topic_representative_docs, topic_runs, topic_words, topics, videos

## TABLE SCHEMAS
--------------------------------------------------------------------------------

### Table: public.document_topic_assignments (11121 rows)
```sql
CREATE TABLE "public"."document_topic_assignments" (
    "id" uuid NOT NULL DEFAULT gen_random_uuid(),
    "run_id" uuid NOT NULL,
    "source_index" integer NOT NULL,
    "topic_id" integer NOT NULL,
    "topic_name" text NULL,
    "scores" double precision[] NULL,
    "content" text NULL,
    "video_id" text NULL,
    PRIMARY KEY ("id")
);
```

**Columns:**
- `id`: uuid [PK]
- `run_id`: uuid
- `source_index`: integer
- `topic_id`: integer
- `topic_name`: text (nullable)
- `scores`: double precision[] (nullable)
- `content`: text (nullable)
- `video_id`: text (nullable)

**Foreign Keys:**
- `run_id` → `public.topic_runs.id`
- `video_id` → `public.videos.video_id`

**Indexes:**
- `document_topic_assignments_pkey` [UNIQUE] [PRIMARY]: CREATE UNIQUE INDEX document_topic_assignments_pkey ON public.document_topic_assignments USING btree (id)
- `idx_doc_topic_assignments_run_id`: CREATE INDEX idx_doc_topic_assignments_run_id ON public.document_topic_assignments USING btree (run_id)
- `idx_doc_topic_assignments_topic_id`: CREATE INDEX idx_doc_topic_assignments_topic_id ON public.document_topic_assignments USING btree (run_id, topic_id)
- `idx_doc_topic_assignments_video_id`: CREATE INDEX idx_doc_topic_assignments_video_id ON public.document_topic_assignments USING btree (video_id)

### Table: public.topic_representative_docs (26812 rows)
```sql
CREATE TABLE "public"."topic_representative_docs" (
    "id" uuid NOT NULL DEFAULT gen_random_uuid(),
    "topic_id" uuid NOT NULL,
    "content" text NULL,
    "membership_score" double precision NULL,
    "video_id" text NULL,
    PRIMARY KEY ("id")
);
```

**Columns:**
- `id`: uuid [PK]
- `topic_id`: uuid
- `content`: text (nullable)
- `membership_score`: double precision (nullable)
- `video_id`: text (nullable)

**Foreign Keys:**
- `video_id` → `public.videos.video_id`
- `topic_id` → `public.topics.id`

**Indexes:**
- `idx_topic_rep_docs_topic_id`: CREATE INDEX idx_topic_rep_docs_topic_id ON public.topic_representative_docs USING btree (topic_id)
- `idx_topic_rep_docs_video_id`: CREATE INDEX idx_topic_rep_docs_video_id ON public.topic_representative_docs USING btree (video_id)
- `topic_representative_docs_pkey` [UNIQUE] [PRIMARY]: CREATE UNIQUE INDEX topic_representative_docs_pkey ON public.topic_representative_docs USING btree (id)

### Table: public.topic_runs (129 rows)
```sql
CREATE TABLE "public"."topic_runs" (
    "id" uuid NOT NULL DEFAULT gen_random_uuid(),
    "code" text NOT NULL,
    "n_topics" integer NOT NULL,
    "n_docs" integer NOT NULL,
    "top_k" integer NOT NULL,
    "no_llm" boolean NOT NULL DEFAULT false,
    "created_at" timestamp with time zone NOT NULL DEFAULT now(),
    "model_params" jsonb NULL,
    PRIMARY KEY ("id")
);
```

**Columns:**
- `id`: uuid [PK]
- `code`: text
- `n_topics`: integer
- `n_docs`: integer
- `top_k`: integer
- `no_llm`: boolean
- `created_at`: timestamp with time zone
- `model_params`: jsonb (nullable)

**Indexes:**
- `topic_runs_pkey` [UNIQUE] [PRIMARY]: CREATE UNIQUE INDEX topic_runs_pkey ON public.topic_runs USING btree (id)

### Table: public.topic_words (6450 rows)
```sql
CREATE TABLE "public"."topic_words" (
    "id" uuid NOT NULL DEFAULT gen_random_uuid(),
    "topic_id" uuid NOT NULL,
    "word" text NOT NULL,
    "score" double precision NOT NULL,
    "rank" integer NOT NULL,
    PRIMARY KEY ("id")
);
```

**Columns:**
- `id`: uuid [PK]
- `topic_id`: uuid
- `word`: text
- `score`: double precision
- `rank`: integer

**Foreign Keys:**
- `topic_id` → `public.topics.id`

**Indexes:**
- `idx_topic_words_topic_id`: CREATE INDEX idx_topic_words_topic_id ON public.topic_words USING btree (topic_id)
- `topic_words_pkey` [UNIQUE] [PRIMARY]: CREATE UNIQUE INDEX topic_words_pkey ON public.topic_words USING btree (id)

### Table: public.topics (645 rows)
```sql
CREATE TABLE "public"."topics" (
    "id" uuid NOT NULL DEFAULT gen_random_uuid(),
    "run_id" uuid NOT NULL,
    "topic_id" integer NOT NULL,
    "name" text NULL,
    "representative_doc_count" integer NULL,
    "embedding" vector(768) NULL,
    "search_vector" tsvector NULL,
    PRIMARY KEY ("id")
);
```

**Columns:**
- `id`: uuid [PK]
- `run_id`: uuid
- `topic_id`: integer
- `name`: text (nullable)
- `representative_doc_count`: integer (nullable)
- `embedding`: vector(768) (nullable)
- `search_vector`: tsvector (nullable)

**Foreign Keys:**
- `run_id` → `public.topic_runs.id`

**Indexes:**
- `idx_topics_embedding`: CREATE INDEX idx_topics_embedding ON public.topics USING hnsw (embedding vector_cosine_ops)
- `idx_topics_search`: CREATE INDEX idx_topics_search ON public.topics USING gin (search_vector)
- `topics_pkey` [UNIQUE] [PRIMARY]: CREATE UNIQUE INDEX topics_pkey ON public.topics USING btree (id)
- `topics_run_id_topic_id_key` [UNIQUE]: CREATE UNIQUE INDEX topics_run_id_topic_id_key ON public.topics USING btree (run_id, topic_id)

### Table: public.videos (230027 rows)
```sql
CREATE TABLE "public"."videos" (
    "id" text NOT NULL,
    "embedding" vector(768) NULL,
    "url" text NOT NULL,
    "code" text NOT NULL,
    "episode" text NOT NULL,
    "video_id" text NOT NULL,
    "title" text NULL,
    "thumbnail" text NULL,
    "preview" text NULL,
    "details" text NULL,
    "release_date" timestamp with time zone NULL,
    "created_at" timestamp with time zone NULL DEFAULT now(),
    "updated_at" timestamp with time zone NULL DEFAULT now(),
    "genres" text[] NULL,
    PRIMARY KEY ("id")
);
```

**Columns:**
- `id`: text [PK]
- `embedding`: vector(768) (nullable)
- `url`: text
- `code`: text
- `episode`: text
- `video_id`: text
- `title`: text (nullable)
- `thumbnail`: text (nullable)
- `preview`: text (nullable)
- `details`: text (nullable)
- `release_date`: timestamp with time zone (nullable)
- `created_at`: timestamp with time zone (nullable)
- `updated_at`: timestamp with time zone (nullable)
- `genres`: text[] (nullable)

**Indexes:**
- `idx_videos_genres_gin`: CREATE INDEX idx_videos_genres_gin ON public.videos USING gin (genres)
- `uq_videos_video_id` [UNIQUE]: CREATE UNIQUE INDEX uq_videos_video_id ON public.videos USING btree (video_id)
- `videos_embedding_cosine_hnsw_idx`: CREATE INDEX videos_embedding_cosine_hnsw_idx ON public.videos USING hnsw (embedding vector_cosine_ops)
- `videos_pkey` [UNIQUE] [PRIMARY]: CREATE UNIQUE INDEX videos_pkey ON public.videos USING btree (id)
- `videos_title_fts_idx`: CREATE INDEX videos_title_fts_idx ON public.videos USING gin (to_tsvector('english'::regconfig, title))

## COLUMN STATISTICS SUMMARY
--------------------------------------------------------------------------------

### Table: document_topic_assignments
| Column | Type | Distinct Values | Null % |
|--------|------|-----------------|--------|
| `id` | uuid | 11121 | 0.0% |
| `run_id` | uuid | 129 | 0.0% |
| `source_index` | integer | 100 | 0.0% |
| `topic_id` | integer | 5 | 0.0% |
| `topic_name` | text | 562 | 0.0% |
| `scores` | double precision[] | 11120 | 0.0% |
| `content` | text | 10153 | 0.0% |
| `video_id` | text | 10153 | 0.0% |

### Table: topic_representative_docs
| Column | Type | Distinct Values | Null % |
|--------|------|-----------------|--------|
| `id` | uuid | 26812 | 0.0% |
| `topic_id` | uuid | 645 | 0.0% |
| `content` | text | 10152 | 0.0% |
| `membership_score` | double precision | 26809 | 0.0% |
| `video_id` | text | 10152 | 0.0% |

### Table: topic_runs
| Column | Type | Distinct Values | Null % |
|--------|------|-----------------|--------|
| `id` | uuid | 129 | 0.0% |
| `code` | text | 119 | 0.0% |
| `n_topics` | integer | 1 | 0.0% |
| `n_docs` | integer | 1 | 0.0% |
| `top_k` | integer | 1 | 0.0% |
| `no_llm` | boolean | 1 | 0.0% |
| `created_at` | timestamp with time zone | 129 | 0.0% |

### Table: topic_words
| Column | Type | Distinct Values | Null % |
|--------|------|-----------------|--------|
| `id` | uuid | 6450 | 0.0% |
| `topic_id` | uuid | 645 | 0.0% |
| `word` | text | 3330 | 0.0% |
| `score` | double precision | 6450 | 0.0% |
| `rank` | integer | 10 | 0.0% |

### Table: topics
| Column | Type | Distinct Values | Null % |
|--------|------|-----------------|--------|
| `id` | uuid | 645 | 0.0% |
| `run_id` | uuid | 129 | 0.0% |
| `topic_id` | integer | 5 | 0.0% |
| `name` | text | 562 | 0.0% |
| `representative_doc_count` | integer | 81 | 0.0% |
| `search_vector` | tsvector | 0 | 100.0% |

## JSONB COLUMN METADATA
--------------------------------------------------------------------------------

### JSONB Columns in public.topic_runs

**`model_params`**:
- Type: Object
- Keys & Types: encoder (text), vectorizer (text)
- Sample Structure:
```json
{
  "encoder": "LlamaCppEncoder",
  "vectorizer": "NounPhraseCountVectorizer"
}
```

## SAMPLE DATA
--------------------------------------------------------------------------------

### Table: document_topic_assignments (first 3 rows)
| id | run_id | source_index | topic_id | topic_name | scores | content | video_id |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2b264520-b917-4eba-9d11-23b438a7f787 | 715f26eb-8b1b-4f08-bb5c-5322cce9c7d3 | 0 | 3 | Wife and Mistress | {0,0,0,0.4198223488282685,0} | Beautiful Breasts Married Woman's Dirty Pet Sayaka… | jukd-756 |
| dcbb8049-23a9-4aba-af37-f2f24fceaedf | 715f26eb-8b1b-4f08-bb5c-5322cce9c7d3 | 1 | 4 | Beautiful Mature Woman Series | {0,0,0.23426785144448795,0,0.26230155559988755} | Relatives White Paper Mother Disqualification 11 -… | jukd-308 |
| 5b01bbac-27b9-40f4-8d14-cdf67a071fea | 715f26eb-8b1b-4f08-bb5c-5322cce9c7d3 | 2 | 0 | Unfaithful Wife | {0.11373192895172289,0.014580290290747503,0,0.0107… | This Madonna Singles Dormitory Is Full Now The Bea… | jukd-940 |

### Table: topic_representative_docs (first 3 rows)
| id | topic_id | content | membership_score | video_id |
| --- | --- | --- | --- | --- |
| 5db9ad58-5c64-4a0a-a795-8531aa5ae144 | cb14597f-98cd-460b-a6f2-c23444073c6b | Married Women Who Live In The Housing Complex Thir… | 0.3605915359913795 | jukd-345 |
| df61050c-7bc8-4d3e-9541-60f6ac85abcf | cb14597f-98cd-460b-a6f2-c23444073c6b | Beautiful Breasts Married Woman Obscene Pet Yuki S… | 0.33862642015164823 | jukd-631 |
| c26b5781-414f-4dc8-adfd-8b54ac67817e | cb14597f-98cd-460b-a6f2-c23444073c6b | Busty Married Woman's Dirty Pet Shizuka Wakasa - W… | 0.3154797013365172 | jukd-673 |

### Table: topic_runs (first 3 rows)
| id | code | n_topics | n_docs | top_k | no_llm | created_at | model_params |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 715f26eb-8b1b-4f08-bb5c-5322cce9c7d3 | jukd | 5 | 100 | 10 | false | 2026-11-27 13:02:40.031302+08 | {"encoder": "LlamaCppEncoder", "vectorizer": "Noun… |
| c296bc6d-2b7b-49c1-8f90-cc8f4db8d46a | juc | 5 | 100 | 10 | false | 2026-11-27 13:04:14.778496+08 | {"encoder": "LlamaCppEncoder", "vectorizer": "Noun… |
| 464c1e74-a65f-4543-9a94-30fc3b5b084f | jur | 5 | 100 | 10 | false | 2026-11-27 14:27:21.900483+08 | {"encoder": "LlamaCppEncoder", "vectorizer": "Noun… |

### Table: topic_words (first 3 rows)
| id | topic_id | word | score | rank |
| --- | --- | --- | --- | --- |
| 5ef4ad90-3845-40ac-bfb1-58247d50a746 | cb14597f-98cd-460b-a6f2-c23444073c6b | husband | 1.4633831274698088 | 0 |
| 12ec0da8-dfa0-406c-a9ce-f4fcdbfce144 | cb14597f-98cd-460b-a6f2-c23444073c6b | married women | 0.4204637216857207 | 1 |
| 074b69ba-f1fa-468c-ae3c-9f4088887192 | cb14597f-98cd-460b-a6f2-c23444073c6b | obscene pet | 0.3741344382844136 | 2 |

### Table: topics (first 3 rows)
| id | run_id | topic_id | name | representative_doc_count | embedding | search_vector |
| --- | --- | --- | --- | --- | --- | --- |
| cb14597f-98cd-460b-a6f2-c23444073c6b | 715f26eb-8b1b-4f08-bb5c-5322cce9c7d3 | 0 | Unfaithful Wife | 51 | [0.021718355,0.045406524,-0.0037071623,0.02289725,… | NULL |
| 319c7b1c-3bcf-4a9a-8fd7-022c59208fd9 | 715f26eb-8b1b-4f08-bb5c-5322cce9c7d3 | 1 | 40s Sex | 54 | [0.015500356,-0.0057245805,-0.013027847,0.01329592… | NULL |
| 7a90ffc3-49dc-4fb5-8d2f-e88af337a197 | 715f26eb-8b1b-4f08-bb5c-5322cce9c7d3 | 2 | Mother-Son Love | 47 | [0.016290443,0.044057596,-0.007776737,-0.040829763… | NULL |

### Table: videos (first 3 rows)
| id | embedding | url | code | episode | video_id | title | thumbnail | preview | details | release_date | created_at | updated_at | genres |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| jav-jaf999 | [0.022387685,0.016445179,-0.039257996,0.0197911,0.… | https://missav.ws/en/rct-646-uncensored-leak | rct | 646 | rct-646-uncensored-leak | The target is a busty sister in a bikini! Little p… | https://d.surrit.com/rct-646-uncensored-leak/cover… | https://d.surrit.com/rct-646-uncensored-leak/previ… | It's summer! Bikini! Little child sexual harassmen… | 2014-08-21 12:00:24+08 | 2026-12-03 10:13:43.744776+08 | 2026-12-03 10:18:10.413606+08 | {"Uncensored leak",Sister,"Big Breasts",Swimsuit,P… |
| jav-ueq98 | [0.061324324,0.0016840626,-0.039703686,0.0508137,0… | https://missav.ws/dm12/en/rct-638 | rct | 638 | rct-638 | A Mother Turns Into A Virgin Son Instructs Her Vir… | https://d.surrit.com/rct-638/cover-n.jpg | https://d.surrit.com/rct-638/preview.mp4 | Popular masturbation instruction and incest are un… | 2014-08-07 12:00:05+08 | 2026-12-03 10:13:43.744776+08 | 2026-12-03 10:18:10.413606+08 | {Mother,Incest,Virgin,Masturbate,"Dirty Talk",Hd} |
| jav-4o48r | [0.04317768,0.03926159,-0.051679377,0.06281535,0.0… | https://missav.ws/dm19/en/rct-634 | rct | 634 | rct-634 | Daughter and father play with intercrural sex | https://d.surrit.com/rct-634/cover-n.jpg | https://d.surrit.com/rct-634/preview.mp4 | Intercrural sex gaman tournament is conceived and… | 2014-07-24 12:00:21+08 | 2026-12-03 10:13:43.744776+08 | 2026-12-03 10:18:10.413606+08 | {Incest,Planning,Creampie,Hd} |
================================================================================
Here are sample `curl` commands to interact with the FastAPI backend we designed. These commands cover searching, faceting, video listing, and ingestion with advanced features like MMR diversity and cursor-based pagination.

### 1. Search Endpoints

**Basic Hybrid Search (Default)**
Searches for "wife cuckold" using both dense semantic vectors and sparse keyword matching.

```bash
curl -X 'POST' \
  'http://localhost:8000/search/' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "wife cuckold",
    "limit": 5,
    "mode": "hybrid"
  }'
```

**Dense Vector Search Only**
Performs a semantic search for "amateur".

```bash
curl -X 'POST' \
  'http://localhost:8000/search/' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "amateur",
    "limit": 10,
    "mode": "dense"
  }'
```

**Sparse Keyword Search Only**
Performs a BM25 keyword search for "slim".

```bash
curl -X 'POST' \
  'http://localhost:8000/search/' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "slim",
    "limit": 10,
    "mode": "sparse"
  }'
```

**Filtered Search (Include/Exclude Codes)**
Searches for "amateur" but only within specific studios (`siro`, `heyzo`) and excludes `fc2`.

```bash
curl -X 'POST' \
  'http://localhost:8000/search/' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "amateur",
    "limit": 5,
    "mode": "hybrid",
    "include_codes": ["siro", "heyzo"],
    "exclude_codes": ["fc2"]
  }'
```

**Specific Payload Fields**
Retrieves only specific fields to reduce payload size.

```bash
curl -X 'POST' \
  'http://localhost:8000/search/' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "mother son",
    "limit": 3,
    "payload_fields": ["code", "title", "thumbnail"]
  }'
```

**MMR Diversity Search**
Retrieves diverse results that balance relevance with variety. Useful for avoiding duplicate-looking items.

```bash
curl -X 'POST' \
  'http://localhost:8000/search/' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "wife cuckold",
    "limit": 10,
    "mode": "hybrid",
    "mmr": {
      "enabled": true,
      "diversity": 0.5,
      "candidates_limit": 100
    }
  }'
```

**Paginated Search (First Page)**
Retrieves the first page of results.

```bash
curl -X 'POST' \
  'http://localhost:8000/search/' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "amateur",
    "limit": 5,
    "mode": "hybrid"
  }'
```

**Paginated Search (Next Page)**
Use the `next_offset` value from the previous response to fetch the next page.

```bash
curl -X 'POST' \
  'http://localhost:8000/search/' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "amateur",
    "limit": 5,
    "mode": "hybrid",
    "offset": 5
  }'
```

**Similarity Search by Video ID**
Find videos similar to a specific video using its video_id (e.g., 'hodv-21117').

```bash
curl -X 'POST' \
  'http://localhost:8000/search/similarity' \
  -H 'Content-Type: application/json' \
  -d '{
    "video_id": "hodv-21117",
    "limit": 10
  }'
```

**Similarity Search with MMR Diversity**
Find diverse similar videos to avoid near-duplicates.

```bash
curl -X 'POST' \
  'http://localhost:8000/search/similarity' \
  -H 'Content-Type: application/json' \
  -d '{
    "video_id": "hodv-21117",
    "limit": 10,
    "mmr": {
      "enabled": true,
      "diversity": 0.7,
      "candidates_limit": 50
    }
  }'
```

**Similarity Search with Code Filtering**
Find similar videos but only from specific studios.

```bash
curl -X 'POST' \
  'http://localhost:8000/search/similarity' \
  -H 'Content-Type: application/json' \
  -d '{
    "video_id": "aldn-181",
    "limit": 5,
    "include_codes": ["aldn", "sdnm"],
    "payload_fields": ["code", "title", "thumbnail", "genres"]
  }'
```

---

### 2. Facet Endpoints

**Top Studios by Video Count**
Gets the top 10 most frequent studio codes.

```bash
curl -X 'POST' \
  'http://localhost:8000/facets/' \
  -H 'Content-Type: application/json' \
  -d '{
    "key": "code",
    "limit": 10,
    "exact": true
  }'
```

**Popular Genres**
Gets the top 15 genres.

```bash
curl -X 'POST' \
  'http://localhost:8000/facets/' \
  -H 'Content-Type: application/json' \
  -d '{
    "key": "genres",
    "limit": 15,
    "exact": false
  }'
```

**Faceted Navigation (Contextual)**
Gets top genres specifically for the studio `siro`.

```bash
curl -X 'POST' \
  'http://localhost:8000/facets/' \
  -H 'Content-Type: application/json' \
  -d '{
    "key": "genres",
    "limit": 10,
    "include_codes": ["siro"],
    "exact": true
  }'
```

**Release Date Facets**
Gets distribution of videos by release date.

```bash
curl -X 'POST' \
  'http://localhost:8000/facets/' \
  -H 'Content-Type: application/json' \
  -d '{
    "key": "release_date",
    "limit": 20,
    "exact": false
  }'
```

**Episode Number Facets with Exclusion**
Gets episode distributions excluding certain studios.

```bash
curl -X 'POST' \
  'http://localhost:8000/facets/' \
  -H 'Content-Type: application/json' \
  -d '{
    "key": "episode",
    "limit": 10,
    "exclude_codes": ["fc2"],
    "exact": true
  }'
```

---

### 3. Video Management Endpoints

**List All Videos (Summary View)**
Retrieves a list of videos with summary fields (code, episode, title, video_id, complete status).

```bash
curl -X 'GET' \
  'http://localhost:8000/videos/?limit=20&offset=0&fields=summary'
```

**List Videos Filtered by Studio Code**
Gets all videos from specific studios.

```bash
curl -X 'GET' \
  'http://localhost:8000/videos/?code=hodv&code=aldn&limit=50&fields=summary'
```

**List Complete Videos Only**
Filters to show only videos with complete metadata (title, details, release_date, genres).

```bash
curl -X 'GET' \
  'http://localhost:8000/videos/?completion_filter=complete&limit=30&fields=summary'
```

**List Incomplete Videos**
Shows videos missing some metadata fields.

```bash
curl -X 'GET' \
  'http://localhost:8000/videos/?completion_filter=incomplete&limit=20&fields=summary'
```

**List Videos with Full Payload**
Retrieves all available fields for each video including URLs, thumbnails, previews, etc.

```bash
curl -X 'GET' \
  'http://localhost:8000/videos/?limit=10&offset=0&fields=full'
```

**List Specific Videos by Video IDs**
Retrieves specific videos by their video_id values.

```bash
curl -X 'GET' \
  'http://localhost:8000/videos/?video_ids=hodv-21117&video_ids=aldn-181&fields=full'
```

**List Videos with Pagination**
Uses offset-based pagination for large datasets.

```bash
curl -X 'GET' \
  'http://localhost:8000/videos/?limit=100&offset=200&fields=summary'
```

**Ingest New Videos**
Upserts video records into the collection with automatic embedding generation.

```bash
curl -X 'POST' \
  'http://localhost:8000/videos/ingest' \
  -H 'Content-Type: application/json' \
  -d '{
    "items": [
      {
        "url": "https://missav.ws/dm13/en/hodv-21117",
        "code": "hodv",
        "episode": "21117",
        "video_id": "hodv-21117",
        "title": "Beloved Cum Swallowing Idol Cute Girl",
        "thumbnail": "https://d.surrit.com/hodv-21117/cover-n.jpg",
        "preview": "https://d.surrit.com/hodv-21117/preview.mp4",
        "details": "This time, Ayane Suzukawa...",
        "release_date": "2015-11-06T11:00:48+08:00",
        "genres": ["Bukkake", "Hd", "Individual", "Swallow Sperm"]
      },
      {
        "url": "https://missav.ws/en/aldn-181-uncensored-leak",
        "code": "aldn",
        "episode": "181",
        "video_id": "aldn-181",
        "title": "You Excited Aunt Like Me",
        "thumbnail": "https://fourhoi.com/aldn-181/cover-n.jpg",
        "details": "One day, Kinta, who works at a liquor store...",
        "release_date": "2023-06-24T10:00:00+08:00",
        "genres": ["4K", "Adultery", "Creampie", "Mature Woman"]
      }
    ],
    "upsert": true
  }'
```

**Ingest Minimal Video Data**
Adds videos with minimal required fields (URL, code, episode, video_id). Other fields are optional.

```bash
curl -X 'POST' \
  'http://localhost:8000/videos/ingest' \
  -H 'Content-Type: application/json' \
  -d '{
    "items": [
      {
        "url": "https://missav.ws/dm53/en/sdnm-497",
        "code": "sdnm",
        "episode": "497",
        "video_id": "sdnm-497"
      }
    ],
    "upsert": true
  }'
```

**Batch Ingest with Custom IDs**
Optionally specify custom point IDs for Qdrant storage.

```bash
curl -X 'POST' \
  'http://localhost:8000/videos/ingest' \
  -H 'Content-Type: application/json' \
  -d '{
    "items": [
      {
        "id": "custom-id-001",
        "url": "https://missav.ws/en/example-001",
        "code": "exam",
        "episode": "001",
        "video_id": "exam-001",
        "title": "Example Video Title"
      }
    ],
    "upsert": true
  }'
```

---

### Notes:

- **Base URL**: Assumes the server is running on `http://localhost:8000`. Change this if your host/port differs.
- **Embedding Dependencies**: The search endpoints rely on the `jet` libraries for embedding. If these are not available in your environment, the embedding service has a mock fallback that generates random vectors for testing purposes.
- **Pagination**:
  - Search endpoints use cursor-based pagination via `offset` parameter. Always use the `next_offset` provided in the response for subsequent requests.
  - Video listing uses offset-based pagination with `limit` and `offset` query parameters.
- **MMR**: Maximal Marginal Relevance (MMR) is best used with `dense` or `hybrid` modes. It requires a `candidates_limit` higher than the final `limit` to effectively rerank for diversity.
- **Video Ingestion**: The `upsert` flag controls whether existing videos are updated (true) or skipped (false). Embeddings are automatically generated from title, details, code, and genres.
- **Completion Filter**: The `completion_filter` parameter in video listing checks for presence of title, details, release_date, and genres to determine completeness.
- **Field Selection**: Use `fields=summary` for lightweight responses or `fields=full` for complete payload data including all URLs and metadata.

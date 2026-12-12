Here are sample `curl` commands to interact with the FastAPI backend we designed. These commands cover searching and faceting with advanced features like MMR diversity and cursor-based pagination.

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

### Notes:

- **Base URL**: Assumes the server is running on `http://localhost:8000`. Change this if your host/port differs.
- **Embedding Dependencies**: The search endpoints rely on the `jet` libraries for embedding. If these are not available in your environment, the `JavVideoService` in `services/jav_video_service.py` has a mock fallback that generates random vectors for testing purposes.
- **Pagination**: The API uses cursor-based pagination. Always use the `next_offset` provided in the response for the subsequent request to ensure consistency and performance.
- **MMR**: Maximal Marginal Relevance (MMR) is best used with `dense` or `hybrid` modes. It requires a `candidates_limit` higher than the final `limit` to effectively rerank for diversity.

Here are sample `curl` commands to interact with the FastAPI backend we designed. These commands cover searching, faceting, and administrative tasks based on the logic found in your provided scripts.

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

---

### 3. Admin & Migration Endpoints

**Create Collection**
Initializes the `jav_videos` collection with the correct vector and payload indexes.

```bash
curl -X 'POST' \
  'http://localhost:8000/admin/create-collection?recreate=false'
```

**Recreate Collection**
Deletes the existing collection and creates a fresh one (use with caution).

```bash
curl -X 'POST' \
  'http://localhost:8000/admin/create-collection?recreate=true'
```

**Trigger Migration**
Starts the background migration process. It will fetch codes from the endpoint defined in the service (defaulting to `http://localhost:9001/facets/codes...`) and begin indexing.

```bash
curl -X 'POST' \
  'http://localhost:8000/admin/migrate' \
  -H 'Content-Type: application/json' \
  -d '{
    "recreate": false
  }'
```

**Trigger Migration with Specific Codes**
If you want to migrate only specific codes instead of fetching from the endpoint.

```bash
curl -X 'POST' \
  'http://localhost:8000/admin/migrate' \
  -H 'Content-Type: application/json' \
  -d '{
    "codes": ["siro-001", "heyzo-1234"]
  }'
```

### Notes:

- **Base URL**: Assumes the server is running on `http://localhost:8000`. Change this if your host/port differs.
- **Embedding Dependencies**: The search endpoints rely on the `jet` libraries for embedding. If these are not available in your environment, the `JavVideoService` in `services/jav_video_service.py` has a mock fallback that generates random vectors for testing purposes.
- **Migration**: The migration endpoint triggers a background task. It will return immediately with an "accepted" status. Check your server logs for progress updates.
